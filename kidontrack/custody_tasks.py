"""One completion per continuous effective household period.

Each day's pending item is a stable dated occurrence. Earlier uncompleted items
in the same period are superseded (archived, not deleted); completed snapshots
are immutable. No home or an unresolved custody conflict means not eligible.
"""
import json
from datetime import datetime,timedelta,time
from collections import OrderedDict
from threading import Lock
from . import db,planner

_verified=OrderedDict()
_lock=Lock()
_LIMIT=256

def enabled(c,task_id):
    row=c.execute('SELECT data FROM task_options WHERE task_id=?',(task_id,)).fetchone()
    return bool(row and json.loads(row['data']).get('once_per_custody'))

def schedule_revision(c,uid,memo):
    key=('schedule',uid)
    if key not in memo:
        rows=[]
        for sql in (
            'SELECT id,home_id,data FROM custody WHERE child_id=? ORDER BY id',
            'SELECT id,archived FROM homes WHERE child_id=? ORDER BY id',
            """SELECT id,archived,data FROM events WHERE child_id=?
               AND json_extract(data,'$.kind') IN ('school','holiday','public_holiday') ORDER BY id""",
            """SELECT o.event_id,o.day,o.data FROM event_overrides o JOIN events e ON e.id=o.event_id
               WHERE e.child_id=? AND json_extract(e.data,'$.kind') IN ('school','holiday','public_holiday')
               ORDER BY o.event_id,o.day""",
        ):
            rows.append([list(r) for r in c.execute(sql,(uid,))])
        memo[key]=db.digest(json.dumps(rows,ensure_ascii=False))
    return memo[key]

def same_period(c,uid,home,before,after,memo):
    if before>after:return False
    # Positive proofs are reusable only for the exact same effective planning input.
    key=(str(db.DB),str(db.TZ),uid,home,before.isoformat(),schedule_revision(c,uid,memo))
    with _lock:
        verified=_verified.get(key)
        if verified is not None:_verified.move_to_end(key)
    if verified is not None and after<=verified:return True
    left=verified or before
    right=after+timedelta(seconds=1)
    # Work backwards so a normal alternating cycle fails quickly even if the
    # previous completion was a long time ago. Bound each sweep to 32 days.
    while right>left:
        chunk=max(left,right-timedelta(days=30))
        first=chunk.astimezone(db.TZ).date()
        last=(right-timedelta(microseconds=1)).astimezone(db.TZ).date()
        segments=planner.preview_custody(c,uid,first,last)
        if not segments:return False
        for segment in segments:
            a=datetime.fromisoformat(segment['start'])
            b=datetime.fromisoformat(segment['end'])
            if max(a,chunk)<min(b,right) and (segment['status']!='assigned' or segment['home_id']!=home):
                return False
        right=chunk
    with _lock:
        _verified[key]=max(after,_verified.get(key,after))
        _verified.move_to_end(key)
        while len(_verified)>_LIMIT:_verified.popitem(last=False)
    return True

def candidate(c,t,uid,day,memo):
    raw=t['due_time'] or t['start_time']
    if not raw:return None
    at=planner.local(day,time.fromisoformat(raw),db.TZ)
    if at is None:return None
    key=('context',uid,at)
    if key not in memo:memo[key]=planner.context_at(c,uid,at)
    context=memo[key]
    if context['status']!='assigned':return None
    home=context['home_id']
    previous=c.execute("""SELECT custody_snapshot FROM occurrences
        WHERE task_id=? AND slot=? AND day<? AND completed_at IS NOT NULL AND custody_snapshot IS NOT NULL
        ORDER BY day DESC LIMIT 1""",(t['id'],uid,str(day))).fetchone()
    if previous:
        snap=json.loads(previous['custody_snapshot'])
        if snap['home_id']==home and same_period(c,uid,home,datetime.fromisoformat(snap['anchor']),at,memo):
            return None
    return {'home_id':home,'anchor':at.isoformat()}

def supersede_pending(c,task_id,uid,day,snapshot,memo):
    if str(day)!=db.today():return
    at=datetime.fromisoformat(snapshot['anchor'])
    home=snapshot['home_id']
    rows=c.execute("""SELECT id,custody_snapshot FROM occurrences
        WHERE task_id=? AND slot=? AND day<? AND archived=0 AND completed_at IS NULL
          AND custody_snapshot IS NOT NULL ORDER BY day DESC""",(task_id,uid,str(day))).fetchall()
    has_marker='custody_superseded' in {r['name'] for r in c.execute('PRAGMA table_info(occurrences)')}
    for row in rows:
        old=json.loads(row['custody_snapshot'])
        if old['home_id']!=home or not same_period(c,uid,home,datetime.fromisoformat(old['anchor']),at,memo):
            break
        c.execute('UPDATE occurrences SET archived=1 WHERE id=?',(row['id'],))
        if has_marker:
            c.execute('UPDATE occurrences SET custody_superseded=1 WHERE id=?',(row['id'],))
