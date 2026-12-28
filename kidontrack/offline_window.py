"""Bounded offline-first protocol v1: paired child planning and deferred completion.

No client clock is trusted. A server-issued capability binds the device session,
occurrence, date, revision and expiry. It is not a replacement for authentication.
Historical corrections remain forbidden. Deferred custody completions require
an unchanged policy, a signed occurrence and proof of no competing completion.
"""
import base64
import hashlib
import hmac
import json
import secrets
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, StrictBool, field_validator

from . import db, planner, offline_readiness, offline_structured
from .device_sync import deliver, REPLAY_CONTRACT
from .custody_tasks import enabled as custody_enabled

DAYS = 30
MAX_TASKS = 1500
MAX_EVENTS = 3000
MAX_BYTES = 2_000_000
KEY_NAME = 'offline-window-v1'


def _now():
    return datetime.now(timezone.utc)


def _session(c, request, user, cookie):
    raw = request.cookies.get(cookie, '')
    if not raw or len(raw) > 128 or user['role'] != 'child':
        raise HTTPException(403, 'Paired child device required')
    row = c.execute(
        'SELECT s.token_hash FROM sessions s JOIN users u ON u.id=s.user_id '
        'WHERE s.token_hash=? AND s.user_id=? AND s.paired=1 '
        "AND s.expires_at>? AND u.active=1 AND u.role='child'",
        (db.digest(raw), user['id'], db.now()),
    ).fetchone()
    if not row:
        raise HTTPException(403, 'Paired child device required')
    return row['token_hash']


def _key(c):
    row = c.execute('SELECT value FROM secret_store WHERE name=?', (KEY_NAME,)).fetchone()
    if row:
        return bytes.fromhex(row['value'])
    key = secrets.token_bytes(32)
    c.execute('INSERT INTO secret_store(name,value) VALUES(?,?)', (KEY_NAME, key.hex()))
    return key


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def _decode(value):
    return base64.b64decode(value + '=' * (-len(value) % 4), altchars=b'-_', validate=True)


def _sign(key, session, raw):
    return hmac.digest(key, session.encode('ascii') + b':' + raw, 'sha256')


def _grant(key, session, row, revision, expires, version=1):
    raw = json.dumps([version, row['id'], row['day'], revision, expires], separators=(',', ':')).encode()
    return _b64(raw) + '.' + _b64(_sign(key, session, raw))


def _verify(key, session, token, now, expected_version=1, *, allow_expired=False):
    try:
        left, right = token.split('.')
        raw = _decode(left)
        if not hmac.compare_digest(_decode(right), _sign(key, session, raw)):
            return None
        version, occurrence, day, revision, expires = json.loads(raw)
        if version != expected_version or type(occurrence) is not int or type(expires) is not int:
            return None
        if (not allow_expired and expires <= int(now.timestamp())) or not isinstance(revision, str):
            return None
        return occurrence, date.fromisoformat(day), revision
    except (ValueError, TypeError, UnicodeError):
        return None


def _ordinary_pending(row, period):
    return not row['completed_at'] and not row['custody_snapshot'] and not period


def _eligible(c, row):
    return (
        _checklist_eligible(c, row)
        and not c.execute(
            'SELECT 1 FROM task_steps WHERE occurrence_id=? AND done=0', (row['id'],)
        ).fetchone()
    )



def _steps(c, occurrence):
    return [{'step':r['step'],'done':bool(r['done'])} for r in c.execute(
        'SELECT step,done FROM task_steps WHERE occurrence_id=? ORDER BY rowid',(occurrence,))]


def _checklist_eligible(c, row):
    return _ordinary_pending(row,custody_enabled(c,row['task_id']))


def _checklist_apply(c,key,session,op,user,now,current):
    grant=_verify(key,session,op.grant,now,expected_version=3)
    if not grant or op.checked is not None or op.steps is None or op.finish is None:
        return 'conflict'
    occurrence,day,revision=grant
    if day>current:
        return 'not_due'
    if day<current-timedelta(days=DAYS):
        return 'conflict'
    row=c.execute('SELECT o.* FROM occurrences o JOIN occurrence_users m ON m.occurrence_id=o.id '
                  'WHERE o.id=? AND o.day=? AND o.archived=0 AND m.user_id=?',
                  (occurrence,str(day),user['id'])).fetchone()
    if not row or not _checklist_eligible(c,row) or not db.matches_occurrence_revision(c,row,revision):
        return 'conflict'
    steps=_steps(c,occurrence)
    if not steps or len(steps)!=len(op.steps) or (op.finish and not all(op.steps)):
        return 'conflict'
    c.executemany('UPDATE task_steps SET done=? WHERE occurrence_id=? AND step=?',
                  [(int(done),occurrence,step['step']) for step,done in zip(steps,op.steps)])
    received=db.now()
    if op.finish:
        c.execute('UPDATE occurrences SET completed_at=?,completed_by=? WHERE id=?',
                  (received,user['id'],occurrence))
    c.execute('INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES(?,?,?,?,?,?)',
              ('occurrence',occurrence,user['id'],received,
               json.dumps({'day':str(day),'received_at':received,'steps':op.steps,'completed':op.finish}),
               'offline:checklist'))
    return 'applied'


def _policy_digest(c, queries, *, legacy_text=False):
    # Stream rows to avoid materializing a family's entire policy in RAM.
    h=hashlib.sha256()
    for sql,args in queries:
        h.update(b'[')
        for row in c.execute(sql,args):
            if not legacy_text and sql.startswith('SELECT * FROM task_options '):
                from .task_text import operational_options
                raw=operational_options(row['data'])
                if raw is None:continue
                row=(row['task_id'],raw)
            h.update(json.dumps(list(row),ensure_ascii=False,separators=(',',':')).encode())
            h.update(b'\n')
        h.update(b']')
    return h.hexdigest()


def _custody_policy(c, task_id, uid, memo, *, legacy_text=False):
    family=('offline-policy-family',uid)
    if family not in memo:
        from .custody_history import child_revision
        memo[family]=[child_revision(c,uid),_policy_digest(c,[
            ('SELECT * FROM custody WHERE child_id=? ORDER BY id',(uid,)),
            ('SELECT * FROM homes WHERE child_id=? ORDER BY id',(uid,)),
            ('SELECT * FROM events WHERE child_id=? ORDER BY id',(uid,)),
            ('SELECT o.* FROM event_overrides o JOIN events e ON e.id=o.event_id WHERE e.child_id=? ORDER BY o.event_id,o.day',(uid,)),
            ('SELECT o.* FROM event_options o JOIN events e ON e.id=o.event_id WHERE e.child_id=? ORDER BY o.event_id',(uid,)),
        ])]
    task=('offline-policy-task',task_id,uid,legacy_text)
    if task not in memo:
        memo[task]=_policy_digest(c,[
            ('SELECT * FROM tasks WHERE id=?',(task_id,)),
            ('SELECT r.* FROM routines r JOIN tasks t ON t.routine_id=r.id WHERE t.id=?',(task_id,)),
            ('SELECT * FROM task_options WHERE task_id=?',(task_id,)),
            ('SELECT * FROM assignments WHERE task_id=? ORDER BY user_id',(task_id,)),
            ('SELECT * FROM task_context WHERE task_id=? ORDER BY child_id',(task_id,)),
        ], legacy_text=legacy_text)
    return db.digest(json.dumps([str(db.TZ),memo[family],memo[task]],separators=(',',':')))


def _custody_revision(c,row,uid,memo,*,legacy_text=False,freshness_memo=None):
    normalized=dict(row)
    normalized['archived']=0
    return db.digest(json.dumps([db.occurrence_revision(c,normalized,legacy_text=legacy_text,freshness_memo=freshness_memo),
        _custody_policy(c,row['task_id'],uid,memo,legacy_text=legacy_text)],separators=(',',':')))


def _projection_groups(c,rows,uid,first,last):
    """Opaque per-task groups in one authoritative continuous custody interval."""
    from bisect import bisect_right
    candidates=[row for row in rows if row['custody_snapshot']]
    if not candidates:
        return {}
    segments=planner.preview_custody(c,uid,first,last)
    starts=[datetime.fromisoformat(s['start']) for s in segments]
    ends=[datetime.fromisoformat(s['end']) for s in segments]
    result={}
    groups={}
    for row in candidates:
        snapshot=json.loads(row['custody_snapshot'])
        anchor=datetime.fromisoformat(snapshot['anchor'])
        index=bisect_right(starts,anchor)-1
        if (index<0 or anchor>=ends[index] or segments[index]['status']!='assigned'
                or segments[index]['home_id']!=snapshot['home_id']):
            continue
        key=(row['task_id'],index)
        result[row['id']]=groups.setdefault(key,row['id'])
    return result


def _undo_eligible(c,row,uid,day,memo):
    """Only the child's own current-day completion under the live task policy."""
    from .family import task_rule
    from .custody_tasks import candidate
    if (row['day']!=str(day) or row['archived'] or not row['completed_at']
            or row['completed_by']!=uid or row['mode'] not in ('individual','shared','rotation')):
        return False
    task=c.execute('SELECT t.*,r.start_time FROM tasks t JOIN routines r ON r.id=t.routine_id '
                   'JOIN assignments a ON a.task_id=t.id WHERE t.id=? AND t.active=1 AND r.active=1 AND a.user_id=?',
                   (row['task_id'],uid)).fetchone()
    if not task or task['mode']!=row['mode']:
        return False
    rule=task_rule(c,task)
    if not (db.eligible(task,day) if rule is None else rule.matches(day)):
        return False
    task,all_users,users=db.task_participants(c,task,day)
    if uid not in users:
        return False
    if row['mode']=='rotation' and (row['slot']!=0 or db.rotation_member(task,day,rule,all_users,users)!=uid):
        return False
    if row['custody_snapshot'] or custody_enabled(c,row['task_id']):
        return bool(row['custody_snapshot'] and custody_enabled(c,row['task_id'])
                    and row['mode']=='individual' and row['slot']==uid
                    and candidate(c,task,uid,day,memo)==json.loads(row['custody_snapshot']))
    return True


def _undo_revision(c,row,uid,memo,*,legacy_text=False,freshness_memo=None):
    # Completed snapshots are immutable even if a parent changes the live task.
    # Bind the live policy too, not just the occurrence and checklist state.
    return db.digest(json.dumps([db.occurrence_revision(c,row,legacy_text=legacy_text,freshness_memo=freshness_memo),
        _custody_policy(c,row['task_id'],uid,memo,legacy_text=legacy_text)],separators=(',',':')))


def _undo_apply(c,user,grant,op,current,refresh):
    occurrence,day,revision=grant
    if (day!=current or op.checked is not None or op.steps is not None
            or op.finish is not None or op.personal is not None):
        return 'conflict'
    row=c.execute('SELECT o.* FROM occurrences o JOIN occurrence_users m ON m.occurrence_id=o.id '
                  'WHERE o.id=? AND o.day=? AND o.archived=0 AND m.user_id=?',
                  (occurrence,str(day),user['id'])).fetchone()
    memo={}
    if (not row or not _undo_eligible(c,row,user['id'],current,memo)
            or (revision!=_undo_revision(c,row,user['id'],memo)
                and revision!=_undo_revision(c,row,user['id'],memo,legacy_text=True))):
        return 'conflict'
    received=db.now()
    # Keep checklist checks, as in the online undo path. The next fresh
    # snapshot authorizes editing them; a stale completion cannot be replayed.
    db.clear_completion(c,occurrence)
    c.execute('INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES(?,?,?,?,?,?)',
              ('occurrence',occurrence,user['id'],received,
               json.dumps({'day':str(day),'received_at':received,'previous_completed_at':row['completed_at']}),
               'offline:undo'))
    refresh.add(row['task_id'])
    return 'applied'


def _custody_apply(c,user,grant,op,current,checklist,refresh):
    from .custody_tasks import candidate,same_period
    from .family import task_rule,task_permitted,relative_due
    occurrence,day,revision=grant
    if day>current:
        return 'not_due',False
    if day<current-timedelta(days=DAYS) or op.checked is not None or op.personal is not None:
        return 'conflict',False
    if checklist:
        if op.steps is None or op.finish is None:
            return 'conflict',False
    elif op.steps is not None or op.finish is not None:
        return 'conflict',False
    row=c.execute('SELECT o.* FROM occurrences o JOIN occurrence_users m ON m.occurrence_id=o.id '
                  'WHERE o.id=? AND o.day=? AND m.user_id=?',
                  (occurrence,str(day),user['id'])).fetchone()
    uid=user['id']
    if (not row or row['completed_at'] or not row['custody_snapshot'] or row['slot']!=uid
            or row['mode']!='individual' or (row['archived'] and not row['custody_superseded'])
            or not custody_enabled(c,row['task_id'])):
        return 'conflict',False
    memo={}
    if revision!=_custody_revision(c,row,uid,memo) and revision!=_custody_revision(c,row,uid,memo,legacy_text=True):
        return 'conflict',False
    task=c.execute('SELECT t.*,r.start_time FROM tasks t JOIN routines r ON r.id=t.routine_id '
                   'JOIN assignments a ON a.task_id=t.id WHERE t.id=? AND t.active=1 AND r.active=1 AND a.user_id=?',
                   (row['task_id'],uid)).fetchone()
    if not task or task['mode']!='individual':
        return 'conflict',False
    rule=task_rule(c,task)
    if not (db.eligible(task,day) if rule is None else rule.matches(day)):
        return 'conflict',False
    task=dict(task)
    task['due_time']=relative_due(c,task,uid,day)
    if not planner.task_allowed(c,task,uid,day) or not task_permitted(c,task,uid,day):
        return 'conflict',False
    snapshot=json.loads(row['custody_snapshot'])
    if candidate(c,task,uid,day,memo)!=snapshot:
        return 'conflict',False
    anchor=datetime.fromisoformat(snapshot['anchor'])
    home=snapshot['home_id']
    later=c.execute('SELECT day,custody_snapshot FROM occurrences WHERE task_id=? AND slot=? AND day>? '
                    'AND completed_at IS NOT NULL ORDER BY day LIMIT 1',
                    (row['task_id'],uid,str(day))).fetchone()
    if later:
        if not later['custody_snapshot'] or later['day']>str(current):
            return 'conflict',False
        next_snapshot=json.loads(later['custody_snapshot'])
        after=datetime.fromisoformat(next_snapshot['anchor'])
        if after<=anchor or (next_snapshot['home_id']==home and same_period(c,uid,home,anchor,after,memo)):
            return 'conflict',False
    steps=_steps(c,occurrence)
    finish=True
    if checklist:
        finish=op.finish
        if not steps or len(steps)!=len(op.steps) or (finish and not all(op.steps)):
            return 'conflict',False
        # A partial historical checklist cannot be silently transferred to a
        # different day's occurrence. Full completion can be reconciled.
        if not finish and (day!=current or row['archived']):
            return 'conflict',False
        c.executemany('UPDATE task_steps SET done=? WHERE occurrence_id=? AND step=?',
                      [(int(done),occurrence,step['step']) for step,done in zip(steps,op.steps)])
    elif any(not step['done'] for step in steps):
        return 'conflict',False
    received=db.now()
    if finish:
        c.execute('UPDATE occurrences SET completed_at=?,completed_by=?,archived=0,custody_superseded=0 WHERE id=?',
                  (received,uid,occurrence))
        # Reconcile only pending snapshots in the authorized 30-day history,
        # never alter another completed item or a different household period.
        others=c.execute('SELECT id,custody_snapshot FROM occurrences WHERE task_id=? AND slot=? AND id<>? '
                         'AND day BETWEEN ? AND ? AND completed_at IS NULL AND archived=0 AND custody_snapshot IS NOT NULL',
                         (row['task_id'],uid,occurrence,str(current-timedelta(days=DAYS)),str(current))).fetchall()
        for other in others:
            snap=json.loads(other['custody_snapshot'])
            at=datetime.fromisoformat(snap['anchor'])
            if snap['home_id']==home and same_period(c,uid,home,min(anchor,at),max(anchor,at),memo):
                c.execute('UPDATE occurrences SET archived=1,custody_superseded=1 WHERE id=?',(other['id'],))
    c.execute('INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES(?,?,?,?,?,?)',
              ('occurrence',occurrence,uid,received,
               json.dumps({'day':str(day),'received_at':received,'completed':finish,'steps':op.steps}),
               'offline:custody'))
    if finish:refresh.add(row['task_id'])
    return 'applied',finish


def _reward_revision(row):
    return db.digest(json.dumps([row[k] for k in ('id','child_id','title','reward','start_day','target','created')],
                                ensure_ascii=False,separators=(',',':')))


def _reward_apply(c, user, grant):
    from .rewards import goal_progress
    goal_id,day,revision=grant
    row=c.execute('SELECT * FROM reward_goals WHERE id=? AND child_id=? AND archived=0',
                  (goal_id,user['id'])).fetchone()
    if not row or _reward_revision(row)!=revision:
        return 'conflict'
    if row['granted']:
        return 'applied'
    if goal_progress(c,row)<row['target']:
        return 'conflict'
    c.execute('UPDATE reward_goals SET requested=coalesce(requested,?) WHERE id=?',(db.now(),goal_id))
    return 'applied'


def _routine_revision(row):
    return db.digest(json.dumps([row[k] for k in ('id','name','start_time','position','active','system_key')],
                                ensure_ascii=False,separators=(',',':')))


class PersonalDraft(BaseModel):
    title: str = Field(min_length=1,max_length=120)
    day: date
    due_time: str | None = Field(default=None,pattern=r'^(?:[01][0-9]|2[0-3]):[0-5][0-9]$')

    @field_validator('title')
    @classmethod
    def title_ok(cls,value):
        value=value.strip()
        if not value:
            raise ValueError('Empty personal task')
        return value


def _personal_apply(c,user,grant,draft,current,refresh,*,finish=False):
    routine_id,first,revision=grant
    if (not max(first,current)<=draft.day<=first+timedelta(days=DAYS-1)
            or finish and draft.day!=current):
        return 'conflict'
    routine=c.execute('SELECT * FROM routines WHERE id=? AND active=1',(routine_id,)).fetchone()
    if not routine or _routine_revision(routine)!=revision:
        return 'conflict'
    # Match the existing personal-task semantics: one child, one date, no
    # administrative options or reassignment. Bound expansion on legacy hosts.
    if c.execute('SELECT COUNT(*) FROM tasks WHERE active=1').fetchone()[0]>=250:
        return 'conflict'
    if finish:
        c.execute('SAVEPOINT offline_personal_finish')
    tid=c.execute("""INSERT INTO tasks(routine_id,title,due_time,recurrence,start_date,mode,personal_owner)
        VALUES(?,?,?,'once',?,'individual',?)""",
        (routine_id,draft.title,draft.due_time,str(draft.day),user['id'])).lastrowid
    c.execute('INSERT INTO assignments(task_id,user_id) VALUES(?,?)',(tid,user['id']))
    if finish:
        # Use the normal planning rules, scoped to this new task only.
        db.sync_day(c,str(draft.day),task_id=tid)
        occurrence=c.execute('SELECT o.id FROM occurrences o JOIN occurrence_users m ON m.occurrence_id=o.id '
                             'WHERE o.task_id=? AND o.day=? AND o.archived=0 AND o.completed_at IS NULL AND m.user_id=?',
                             (tid,str(draft.day),user['id'])).fetchone()
        if not occurrence:
            c.execute('ROLLBACK TO offline_personal_finish')
            c.execute('RELEASE offline_personal_finish')
            return 'conflict'
        received=db.now()
        c.execute('UPDATE occurrences SET completed_at=?,completed_by=? WHERE id=?',(received,user['id'],occurrence['id']))
        c.execute('INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES(?,?,?,?,?,?)',
                  ('occurrence',occurrence['id'],user['id'],received,
                   json.dumps({'day':str(draft.day),'received_at':received}),'offline:personal_complete'))
        c.execute('RELEASE offline_personal_finish')
    refresh.add(tid)
    return 'applied'


def _event_revision(c,event):
    # Checked flags are mutable independently; the effective occurrence and
    # equipment names must still match the server-issued snapshot.
    fields = [event[k] for k in ('id','day','title','start','end','departure','preparation','home_id')]
    fields.append([m['name'] for m in event['material']])
    from .series_history import occurrence_revision,linked_revision
    fields.append(occurrence_revision(c,event['id'],event['day']))
    if event.get('parent_stay_id') is not None:fields.append(linked_revision(c,event['id']))
    if event.get('home_id') is not None:
        from .custody_history import readiness_revision
        fields.append(readiness_revision(c,event['id']))
    return db.digest(json.dumps(fields,ensure_ascii=False,separators=(',',':')))


def _packing_grant(key,session,event,material,expires,revision):
    raw=json.dumps([2,event['id'],event['day'],material['name'],bool(material['checked']),
                    revision,expires],ensure_ascii=False,separators=(',',':')).encode()
    return _b64(raw)+'.'+_b64(_sign(key,session,raw))


def _packing_apply(c,key,session,op,user,now,current):
    from .event_occurrences import visible
    try:
        left,right=op.grant.split('.')
        raw=_decode(left)
        if not hmac.compare_digest(_decode(right),_sign(key,session,raw)):
            return 'invalid'
        version,event_id,day,item,expected,revision,expires=json.loads(raw)
        if version!=2 or type(event_id) is not int or type(expected) is not bool or type(expires) is not int:
            return 'invalid'
        day=date.fromisoformat(day)
        if expires<=int(now.timestamp()) or day<current-timedelta(days=DAYS):
            return 'conflict'
        if day>current+timedelta(days=1):
            return 'not_due'
        event=visible(c,user['id'],event_id,day)
        if not event or _event_revision(c,event)!=revision:
            return 'conflict'
        material=next((m for m in event['material'] if m['name']==item),None)
        if material is None or bool(material['checked'])!=expected:
            return 'conflict'
        c.execute('INSERT INTO packing_checks(event_id,day,item,checked) VALUES(?,?,?,?) ON CONFLICT(event_id,day,item) DO UPDATE SET checked=excluded.checked',
                  (event_id,str(day),item,int(op.checked)))
        return 'applied'
    except (ValueError,TypeError,UnicodeError):
        return 'invalid'


class DeferredOp(BaseModel):
    id: str = Field(pattern=r'^[a-zA-Z0-9_-]{12,100}$')
    grant: str = Field(min_length=10, max_length=2048)
    checked: bool | None = None
    steps: list[StrictBool] | None = Field(default=None,min_length=1,max_length=30)
    finish: StrictBool | None = None
    personal: PersonalDraft | None = None


class DeferredBatch(BaseModel):
    ops: list[DeferredOp] = Field(min_length=1, max_length=100)


def _missing_replay_payload(key,session,op):
    """Recognize incomplete authenticated capabilities, even after expiry.

    A previous shell may omit just one field, not necessarily every field.
    Do not consume a terminal receipt for a request it could not serialize.
    """
    try:
        left,right=op.grant.split('.')
        raw=_decode(left)
        data=json.loads(raw)
        if not isinstance(data,list) or not data:
            return False
        version=data[0]
        if (version==2 and len(data)==7) or (version in offline_structured.VERSIONS and len(data)==5):
            missing=op.checked is None
        elif len(data)==5 and version in (3,7):
            missing=op.steps is None or op.finish is None
        elif len(data)==5 and version==5:
            missing=op.personal is None
        elif len(data)==5 and version==11:
            missing=op.personal is None or op.finish is None
        else:
            return False
        return missing and hmac.compare_digest(_decode(right),_sign(key,session,raw))
    except (ValueError,TypeError,UnicodeError):
        return False


def router(actor, cookie):
    r = APIRouter(prefix='/api/offline/v1')

    @r.post('/window')
    def window(request: Request, u=Depends(actor)):
        # Materialization is a write; use the existing CSRF-protected POST path.
        first = date.fromisoformat(db.today())
        last = first + timedelta(days=DAYS - 1)
        now = _now()
        expires = int((now + timedelta(days=DAYS)).timestamp())
        with db.tx(True) as c:
            session = _session(c, request, u, cookie)
            # Bound work before expanding all household tasks on a legacy NAS.
            count = c.execute('SELECT COUNT(*) FROM tasks WHERE active=1').fetchone()[0]
            if count > 250:
                raise HTTPException(413, 'Offline window exceeds household task limit')
            existing = {x[0] for x in c.execute(
                'SELECT day FROM materialized_days WHERE day BETWEEN ? AND ?',
                (str(first), str(last)))}
            for offset in range(DAYS):
                day = str(first + timedelta(days=offset))
                if day not in existing:
                    db.sync_day(c, day)
            key = _key(c)
            rows = c.execute(
                'SELECT o.* FROM occurrences o JOIN occurrence_users m ON m.occurrence_id=o.id '
                'WHERE m.user_id=? AND o.archived=0 AND o.day BETWEEN ? AND ? '
                'ORDER BY o.day,o.routine_position,o.position,o.id LIMIT ?',
                (u['id'], str(first), str(last), MAX_TASKS + 1),
            ).fetchall()
            if len(rows) > MAX_TASKS:
                raise HTTPException(413, 'Offline window exceeds device task limit')
            tasks = []
            custody_memo={}
            freshness_memo={}
            projection_groups=_projection_groups(c,rows,u['id'],first,last)
            from . import task_text
            period_tasks={}
            for row,members,steps in db.occurrence_details(c,rows):
                revision = db.occurrence_revision(c,row,members=members,steps=steps,freshness_memo=freshness_memo)
                item = {k: row[k] for k in (
                    'id', 'day', 'title', 'catalog_key', 'catalog_snapshot',
                    'due_time', 'completed_at', 'completed_by', 'description')}
                # Preserve the occurrence snapshot, including renamed or archived routines.
                if row['routine_system_key']:
                    item['routine_system_key'] = row['routine_system_key']
                else:
                    item['routine_name'] = row['routine_name']
                item['revision'] = revision
                # Server reward baseline includes this child's accepted work;
                # parent-attributed completions remain in the immutable baseline.
                item['reward_counted']=bool(row['completed_at'] and row['completed_by']==u['id'] and row['day']<=str(first))
                if row['id'] in projection_groups:
                    item['custody_group']=projection_groups[row['id']]
                # Read only within this transaction. Replay always checks live state.
                tid=row['task_id']
                if tid not in period_tasks:
                    period_tasks[tid]=custody_enabled(c,tid)
                ordinary=_ordinary_pending(row,period_tasks[tid])
                item['steps']=[{'step':name,'done':bool(done)} for name,done in steps]
                item['grant']=(_grant(key,session,row,revision,expires)
                    if ordinary and all(done for _,done in steps) else None)
                item['checklist_grant']=(_grant(key,session,row,revision,expires,version=3)
                    if ordinary and steps else None)
                if row['custody_snapshot'] and not row['completed_at'] and period_tasks[tid]:
                    custody_revision=_custody_revision(c,row,u['id'],custody_memo,freshness_memo=freshness_memo)
                    if item['steps']:
                        item['checklist_grant']=_grant(key,session,row,custody_revision,expires,version=7)
                    else:
                        item['grant']=_grant(key,session,row,custody_revision,expires,version=6)
                    item['custody_period']=True
                if _undo_eligible(c,row,u['id'],first,custody_memo):
                    item['undo_grant']=_grant(key,session,row,_undo_revision(c,row,u['id'],custody_memo,freshness_memo=freshness_memo),expires,version=10)
                tasks.append(item)
            agenda=planner.agenda(c, u['id'], first, last,include_text=True)
            events=agenda['events']
            if len(events) > MAX_EVENTS:
                raise HTTPException(413, 'Offline window exceeds agenda limit')
            from .rewards import view as reward_view
            rewards=[reward_view(c,row) for row in c.execute('SELECT * FROM reward_goals WHERE child_id=? AND archived=0 ORDER BY id DESC LIMIT 100',(u['id'],))]
            for goal in rewards:
                goal['request_grant']=(_grant(key,session,{'id':goal['id'],'day':str(first)},
                    _reward_revision(goal),expires,version=4)
                    if goal['achieved'] and not goal['requested'] and not goal['granted'] else None)
                # Same live progress check on replay, but old clients continue
                # to see the old eligibility field until they refresh their shell.
                goal['projected_request_grant']=(_grant(key,session,{'id':goal['id'],'day':str(first)},
                    _reward_revision(goal),expires,version=4)
                    if not goal['achieved'] and not goal['requested'] and not goal['granted'] else None)
            routines=[]
            for row in c.execute('SELECT * FROM routines WHERE active=1 ORDER BY position,id LIMIT 101'):
                routines.append({'id':row['id'],'name':row['name'],'system_key':row['system_key'],
                    'personal_grant':_grant(key,session,{'id':row['id'],'day':str(first)},
                        _routine_revision(row),expires,version=5),
                    'personal_complete_grant':_grant(key,session,{'id':row['id'],'day':str(first)},
                        _routine_revision(row),expires,version=11)})
            if len(routines)>100:
                raise HTTPException(413,'Too many routines for offline window')
            readiness_memo={}
            for event in events:
                if event['material']:
                    revision=_event_revision(c,event)
                    for material in event['material']:
                        material['grant']=_packing_grant(key,session,event,material,expires,revision)
                event['readiness']=[]
                for anchor,version in offline_readiness.ANCHORS.items():
                    state=offline_readiness.describe(c,event,anchor,db.TZ,custody_memo=readiness_memo)
                    if state and str(first)<=state['day']<=str(last):
                        revision=state.pop('revision')
                        state['grant']=None if state['ready'] else _grant(key,session,event,revision,expires,version)
                        event['readiness'].append(state)
            from .family import Options,opts
            appearance=Options(**opts(c,'user_options','user_id',u['id'])).model_dump(
                include={'palette','sound','animations','large_text','encouragements'})
            # Take the preference and the delivery nonce from the same
            # snapshot, even after waiting for another writer.
            profile=c.execute('SELECT display_profile FROM users WHERE id=?',(u['id'],)).fetchone()[0]
            result = {
                'display_profile':profile,
                'appearance':appearance,'rewards':rewards,'personal_routines':routines,'reward_projection':1,
                'protocol': 1, 'replay_contract': REPLAY_CONTRACT, 'user_id': u['id'], 'role': 'child', 'first': str(first), 'last': str(last),
                **deliver(c, session),
                'timezone': str(db.TZ), 'issued_at': now.isoformat(),
                'expires_at': datetime.fromtimestamp(expires, timezone.utc).isoformat(),
                'tasks': tasks,
                'events': [{**{k: e[k] for k in (
                    'id', 'day', 'title', 'kind', 'start', 'end', 'departure', 'preparation', 'material', 'readiness')},
                    **({'text_variants':e['text_variants']} if 'text_variants' in e else {})}
                    for e in events],
            }
            if agenda.get('manual_text_limited'):result['manual_text_limited']=True
            if len(json.dumps(result, ensure_ascii=False).encode()) > MAX_BYTES:
                task_text.trim_window(result)
            if len(json.dumps(result, ensure_ascii=False).encode()) > MAX_BYTES:
                raise HTTPException(413, 'Offline window exceeds device storage limit')
            from .event_occurrences import visible
            try:
                result['structured_checklists']=offline_structured.snapshot(c,u['id'],first,last,now,db.TZ,planner,
                    lambda c,uid,id,day:visible(c,uid,id,day,compact=True),
                    lambda version,row,revision:_grant(key,session,row,revision,expires,version))
            except HTTPException as error:
                if error.status_code!=413:
                    raise
                result['structured_checklists']=[]
                result['structured_checklists_limited']=True
            # Preserve the essential task/agenda window if the optional
            # structured projection would exceed its existing byte budget.
            if len(json.dumps(result,ensure_ascii=False).encode())>MAX_BYTES:
                result.pop('structured_checklists',None)
                result['structured_checklists_limited']=True
            if len(json.dumps(result,ensure_ascii=False).encode())>MAX_BYTES:
                raise HTTPException(413,'Offline window exceeds device storage limit')
            return result


    @r.post('/parent-window')
    def parent_window(request:Request,u=Depends(actor)):
        # No password hashes, sessions, invitation tokens, integration credentials,
        # backups, or unbounded history are included in the administrative cache.
        if u['role']!='parent' or u.get('scoped'):
            raise HTTPException(403,'Full parent account required')
        from .device_sync import session as live_session, deliver
        from .rewards import view as reward_view
        first=date.fromisoformat(db.today())
        last=first+timedelta(days=DAYS-1)
        now=_now()
        with db.tx(True) as c:
            s=live_session(c,request,u,cookie)
            expires=min(now+timedelta(days=DAYS),datetime.fromisoformat(s['expires_at']))
            if s['paired']:
                # Only explicitly paired parent sessions get rolling 30-day access.
                expires=now+timedelta(days=DAYS)
                c.execute('UPDATE sessions SET expires_at=? WHERE token_hash=?',
                          (expires.isoformat(),s['token_hash']))
            accounts=[db.public_user(row) for row in c.execute(
                'SELECT * FROM users ORDER BY role DESC,name COLLATE NOCASE LIMIT 101')]
            if len(accounts)>100:
                raise HTTPException(413,'Too many accounts for offline window')
            children=[x for x in accounts if x['role']=='child' and x['active']]
            if len(children)>12:
                raise HTTPException(413,'Too many children for offline window')
            definitions=[]
            for row in c.execute('SELECT * FROM tasks ORDER BY active DESC,routine_id,position,id LIMIT 251'):
                item=dict(row)
                item['days']=list(map(int,item['days'].split(','))) if item['days'] else []
                item['user_ids']=[x[0] for x in c.execute('SELECT user_id FROM assignments WHERE task_id=? ORDER BY user_id',(row['id'],))]
                definitions.append(item)
            if len(definitions)>250:
                raise HTTPException(413,'Too many task definitions')
            routines=[dict(x) for x in c.execute('SELECT * FROM routines ORDER BY position,id LIMIT 101')]
            if len(routines)>100:
                raise HTTPException(413,'Too many routines')
            existing={x[0] for x in c.execute('SELECT day FROM materialized_days WHERE day BETWEEN ? AND ?',(str(first),str(last)))}
            for offset in range(DAYS):
                day=str(first+timedelta(days=offset))
                if day not in existing:
                    db.sync_day(c,day)
            tasks=[]
            for row in c.execute('SELECT o.*,u.name completed_by_name FROM occurrences o LEFT JOIN users u ON u.id=o.completed_by WHERE o.archived=0 AND o.day BETWEEN ? AND ? ORDER BY o.day,o.routine_position,o.position,o.id LIMIT 3001',(str(first),str(last))):
                item=dict(row)
                item['members']=[dict(x) for x in c.execute('SELECT u.id,u.name,u.color FROM occurrence_users m JOIN users u ON u.id=m.user_id WHERE m.occurrence_id=? ORDER BY u.id',(row['id'],))]
                tasks.append(item)
            if len(tasks)>3000:
                raise HTTPException(413,'Too many occurrences for offline window')
            from .free_text import Projection
            text_budget=Projection()
            events=[]
            rewards=[]
            for child in children:
                uid=child['id']
                for event in planner.agenda(c,uid,first,last,include_text=True,text_budget=text_budget)['events']:
                    events.append({**event,'child_id':uid})
                    if len(events)>MAX_EVENTS:
                        raise HTTPException(413,'Too many agenda events')
                rewards.extend(reward_view(c,row) for row in c.execute(
                    'SELECT * FROM reward_goals WHERE child_id=? AND archived=0 ORDER BY id DESC LIMIT 100',(uid,)))
            result={'protocol':1,'user_id':u['id'],'role':'parent','first':str(first),'last':str(last),
                    'timezone':str(db.TZ),'issued_at':now.isoformat(),'expires_at':expires.isoformat(),
                    'users':accounts,'routines':routines,'definitions':definitions,
                    'tasks':tasks,'events':events,'rewards':rewards,
                    **deliver(c,s['token_hash'])}
            if text_budget.limited:result['manual_text_limited']=True
            if len(json.dumps(result,ensure_ascii=False).encode())>MAX_BYTES:
                from .task_text import trim_window
                trim_window(result)
            if len(json.dumps(result,ensure_ascii=False).encode())>MAX_BYTES:
                raise HTTPException(413,'Offline window exceeds device storage limit')
            from .event_occurrences import visible
            structured=[]
            try:
                for child in children:
                    rows=offline_structured.snapshot(c,child['id'],first,last,now,db.TZ,planner,
                        lambda c,uid,id,day:visible(c,uid,id,day,compact=True))
                    structured.extend({**row,'child_id':child['id']} for row in rows)
                    if len(structured)>offline_structured.MAX_ROWS or sum(len(row['lines']) for row in structured)>offline_structured.MAX_LINES:
                        raise HTTPException(413,'family_overlay_limit')
                result['structured_checklists']=structured
            except HTTPException as error:
                if error.status_code!=413:
                    raise
                result['structured_checklists_limited']=True
            if len(json.dumps(result,ensure_ascii=False).encode())>MAX_BYTES:
                result.pop('structured_checklists',None)
                result['structured_checklists_limited']=True
            if len(json.dumps(result,ensure_ascii=False).encode())>MAX_BYTES:
                raise HTTPException(413,'Offline window exceeds device storage limit')
            return result

    # Keep the legacy route for older shells; newer clients never fall back
    # to it after a failed contract negotiation.
    @r.post('/replay-safe-v1')
    @r.post('/replay')
    def replay(body: DeferredBatch, request: Request, u=Depends(actor)):
        now = _now()
        current = date.fromisoformat(db.today())
        results = []
        with db.tx(True) as c:
            session = _session(c, request, u, cookie)
            key = _key(c)
            personal_created=set()
            refresh_completions=set()
            changed=False
            for op in body.ops:
                # A namespace separates these receipts from the legacy sync endpoint.
                op_id = 'v1:' + op.id
                fingerprint = hashlib.sha256((session + ':' + op.grant + (':'+str(op.checked) if op.checked is not None else '')).encode()).hexdigest()
                if op.steps is not None or op.finish is not None:
                    fingerprint=hashlib.sha256(json.dumps([session,op.grant,op.checked,op.steps,op.finish],
                        separators=(',',':')).encode()).hexdigest()
                if op.personal is not None:
                    fingerprint=hashlib.sha256(json.dumps([session,op.grant,op.checked,op.steps,op.finish,
                        op.personal.model_dump(mode='json')],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
                # Detect payloads lost by an older client before examining receipts.
                # This path makes no mutation, even when the grant is expired.
                if _missing_replay_payload(key,session,op):
                    results.append({'id':op.id,'status':'upgrade_required'})
                    continue
                existing = c.execute(
                    'SELECT result FROM sync_ops WHERE user_id=? AND op_id=?',
                    (u['id'], op_id)).fetchone()
                if existing:
                    previous = json.loads(existing[0])
                    results.append({'id': op.id, 'status': previous['status']
                        if previous.get('request_hash') == fingerprint else 'conflict'})
                    continue
                # A rolled-back client may omit newer payload fields. Never
                # turn an incomplete but authenticated request into a terminal
                # conflict: the newer client can still send the original payload.
                structured=None
                for version in offline_structured.VERSIONS:
                    structured=_verify(key,session,op.grant,now,expected_version=version)
                    if structured:
                        break
                if structured:
                    from .event_occurrences import visible
                    status=offline_structured.apply(c,version,structured,op,u,now,current,db.TZ,planner,
                        lambda c,uid,id,day:visible(c,uid,id,day,compact=True))
                    if status!='not_due':
                        c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                                  (u['id'],op_id,json.dumps({'status':status,'request_hash':fingerprint}),db.now()))
                    changed |= status=='applied'
                    results.append({'id':op.id,'status':status})
                    continue
                undo_grant=_verify(key,session,op.grant,now,expected_version=10)
                if undo_grant:
                    status=_undo_apply(c,u,undo_grant,op,current,refresh_completions)
                    c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                              (u['id'],op_id,json.dumps({'status':status,'request_hash':fingerprint}),db.now()))
                    changed |= status=='applied'
                    results.append({'id':op.id,'status':status})
                    continue
                ready_grant=None
                for anchor,version in offline_readiness.ANCHORS.items():
                    ready_grant=_verify(key,session,op.grant,now,expected_version=version)
                    if ready_grant:
                        break
                if ready_grant:
                    status='conflict'
                    if op.checked is None and op.steps is None and op.finish is None and op.personal is None:
                        from .event_occurrences import visible
                        eid,day,revision=ready_grant
                        event=visible(c,u['id'],eid,day)
                        status=offline_readiness.apply(c,event,anchor,revision,current,db.TZ,DAYS)
                    if status!='not_due':
                        c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                                  (u['id'],op_id,json.dumps({'status':status,'request_hash':fingerprint}),db.now()))
                    changed |= status=='applied'
                    results.append({'id':op.id,'status':status})
                    continue
                custody_checklist=_verify(key,session,op.grant,now,expected_version=7)
                custody_grant=custody_checklist or _verify(key,session,op.grant,now,expected_version=6)
                if custody_grant:
                    status,_=_custody_apply(c,u,custody_grant,op,current,bool(custody_checklist),refresh_completions)
                    if status!='not_due':
                        c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                                  (u['id'],op_id,json.dumps({'status':status,'request_hash':fingerprint}),db.now()))
                    changed |= status=='applied'
                    results.append({'id':op.id,'status':status})
                    continue
                personal_finish_grant=_verify(key,session,op.grant,now,expected_version=11)
                personal_grant=_verify(key,session,op.grant,now,expected_version=5)
                if personal_grant or personal_finish_grant or op.personal is not None:
                    status='conflict'
                    if op.personal is not None and op.checked is None and op.steps is None:
                        if personal_grant and op.finish is None:
                            status=_personal_apply(c,u,personal_grant,op.personal,current,personal_created)
                        elif personal_finish_grant and op.finish is True:
                            status=_personal_apply(c,u,personal_finish_grant,op.personal,current,personal_created,finish=True)
                    c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                              (u['id'],op_id,json.dumps({'status':status,'request_hash':fingerprint}),db.now()))
                    changed |= status=='applied'
                    results.append({'id':op.id,'status':status})
                    continue
                reward_grant=_verify(key,session,op.grant,now,expected_version=4)
                if reward_grant:
                    status=(_reward_apply(c,u,reward_grant) if op.checked is None and op.steps is None and op.finish is None
                            else 'conflict')
                    c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                              (u['id'],op_id,json.dumps({'status':status,'request_hash':fingerprint}),db.now()))
                    changed |= status=='applied'
                    results.append({'id':op.id,'status':status})
                    continue
                if op.steps is not None or op.finish is not None:
                    status=_checklist_apply(c,key,session,op,u,now,current)
                    if status!='not_due':
                        c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                                  (u['id'],op_id,json.dumps({'status':status,'request_hash':fingerprint}),db.now()))
                    changed |= status=='applied'
                    results.append({'id':op.id,'status':status})
                    continue
                if op.checked is not None:
                    status=_packing_apply(c,key,session,op,u,now,current)
                    if status in ('invalid','not_due'):
                        results.append({'id':op.id,'status':'conflict' if status=='invalid' else status})
                        continue
                    c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                              (u['id'],op_id,json.dumps({'status':status,'request_hash':fingerprint}),db.now()))
                    changed |= status=='applied'
                    results.append({'id':op.id,'status':status})
                    continue
                status = 'conflict'
                grant = _verify(key, session, op.grant, now)
                if not grant:
                    results.append({'id': op.id, 'status': 'conflict'})
                    continue
                if grant:
                    occurrence, day, revision = grant
                    # A future task must never be completed. A signed window is
                    # evidence of authorization, not evidence of the client clock.
                    if day > current:
                        results.append({'id': op.id, 'status': 'not_due'})
                        continue
                    if current - timedelta(days=DAYS) <= day <= current:
                        row = c.execute(
                            'SELECT o.* FROM occurrences o JOIN occurrence_users m ON m.occurrence_id=o.id '
                            'WHERE o.id=? AND o.day=? AND o.archived=0 AND m.user_id=?',
                            (occurrence, str(day), u['id'])).fetchone()
                        if row and _eligible(c, row) and db.matches_occurrence_revision(c,row,revision):
                            received = db.now()
                            c.execute('UPDATE occurrences SET completed_at=?,completed_by=? WHERE id=?',
                                      (received, u['id'], occurrence))
                            c.execute(
                                'INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) '
                                'VALUES(?,?,?,?,?,?)',
                                ('occurrence', occurrence, u['id'], received,
                                 json.dumps({'day': str(day), 'received_at': received}),
                                 'offline:complete'))
                            status = 'applied'
                c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                          (u['id'], op_id, json.dumps({'status': status, 'request_hash': fingerprint}), db.now()))
                changed |= status=='applied'
                results.append({'id': op.id, 'status': status})
            # Preserve batch/receipt atomicity and refresh only changed tasks.
            for task_id in sorted(refresh_completions-personal_created):
                db.sync_completion(c,task_id,undo=True)
            for task_id in sorted(personal_created):
                db.sync_pending(c,task_id=task_id)
            if changed:
                from .device_sync import invalidate
                invalidate(c,exclude_session=session)
            c.execute("DELETE FROM sync_ops WHERE op_id LIKE 'v1:%' AND created<?",
                      ((now - timedelta(days=60)).isoformat(),))
        return results

    return r
