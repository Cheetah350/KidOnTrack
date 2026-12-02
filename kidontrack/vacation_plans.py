"""Explicit, linked vacation split revisions; never rewrite a past transfer."""
import json
from datetime import datetime,timedelta
from . import planner,db
from .holiday_review import stable

def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS vacation_plans(
        event_id INTEGER PRIMARY KEY REFERENCES events(id),data TEXT NOT NULL,
        rules TEXT NOT NULL,event_snapshot TEXT NOT NULL,changed TEXT NOT NULL)""")

def list_plans(c,uid):
    out=[]
    for row in c.execute("""SELECT p.*,e.data current_event,e.archived FROM vacation_plans p
         JOIN events e ON e.id=p.event_id WHERE e.child_id=? ORDER BY p.event_id""",(uid,)):
        out.append({'event_id':row['event_id'],'plan':json.loads(row['data']),
                    'needs_review':bool(row['archived'] or row['current_event']!=row['event_snapshot']),
                    'rules':json.loads(row['rules'])})
    return out

def split(c,b):
    if b.home_a==b.home_b:planner.err('Choose two different households')
    planner.require_child(c,b.child_id)
    planner.require_home(c,b.child_id,b.home_a);planner.require_home(c,b.child_id,b.home_b)
    row=c.execute('SELECT data,archived FROM events WHERE id=? AND child_id=?',(b.event_id,b.child_id)).fetchone()
    if not row or row['archived']:planner.err('Unknown holiday',404)
    e=planner.Event.model_validate_json(row['data']);z=planner.zone(e.timezone)
    if e.kind!='holiday' or e.repeat.frequency!='once':planner.err('Select one holiday interval')
    bounds=e.bounds(e.repeat.start)
    if not bounds or b.transfer.tzinfo is None or not bounds[0]<b.transfer<bounds[1]:planner.err('Transfer must be inside holiday interval')
    if bounds[0]<=datetime.now(z):planner.err('Past vacation plans are read-only',409)
    first=b.first_home_a != (b.alternate_year and (e.repeat.start.year-b.reference_year)%2==1)
    homes=[b.home_a,b.home_b] if first else [b.home_b,b.home_a]
    rules=[]
    for i,(a,end) in enumerate([(bounds[0],b.transfer),(b.transfer,bounds[1])]):
        a=a.astimezone(z);end=end.astimezone(z)
        rule=planner.Custody(child_id=b.child_id,home_id=homes[i],priority=10,repeat={'start':a.date()},
            start_time=a.time().replace(tzinfo=None),end_time=end.time().replace(tzinfo=None),
            end_day_offset=(end.date()-a.date()).days,timezone=e.timezone)
        # A repeated autumn clock time cannot be represented by the existing fold=0 rule.
        if planner.custody_bounds(c,rule,a.date())!=(a.astimezone(planner.timezone.utc),end.astimezone(planner.timezone.utc)):
            planner.err('Ambiguous vacation transfer time',409)
        rules.append(rule)
    existing=c.execute('SELECT * FROM vacation_plans WHERE event_id=?',(b.event_id,)).fetchone()
    old=json.loads(existing['rules']) if existing else []
    ids=[]
    for rule in old:
        current=c.execute('SELECT data FROM custody WHERE id=? AND child_id=?',(rule['id'],b.child_id)).fetchone()
        if not current or json.loads(current[0])!=rule['data']:planner.err('Vacation rules changed manually; review them first',409)
        parsed=planner.Custody.model_validate(rule['data'])
        span=planner.custody_bounds(c,parsed,parsed.repeat.start)
        if not span or span[0]<=datetime.now(z):planner.err('Past vacation plans are read-only',409)
        ids.append(rule['id'])
    other=[dict(r) for r in c.execute('SELECT id,data FROM custody WHERE child_id=? ORDER BY id',(b.child_id,)) if r['id'] not in ids]
    payload=b.model_dump(mode='json',exclude={'confirm','revision'})
    revision=db.digest(stable([row['data'],payload,old,other]))
    new=[r.model_dump(mode='json') for r in rules]
    # Check proposed effective custody inside a savepoint. Never leave preview writes.
    c.execute('SAVEPOINT vacation_preview')
    try:
        for i in ids:c.execute('DELETE FROM custody WHERE id=?',(i,))
        for r in rules:c.execute('INSERT INTO custody(child_id,home_id,data) VALUES(?,?,?)',(r.child_id,r.home_id,r.model_dump_json()))
        segments=planner.preview_custody(c,b.child_id,e.repeat.start,e.repeat.start+timedelta(days=e.end_day_offset))
        issues=[v for v in segments if v['status']!='assigned' and datetime.fromisoformat(v['start'])<bounds[1] and datetime.fromisoformat(v['end'])>bounds[0]]
    finally:
        c.execute('ROLLBACK TO vacation_preview');c.execute('RELEASE vacation_preview')
    if b.confirm:
        if (existing or b.revision is not None) and b.revision!=revision:planner.err('Vacation preview changed; reload',409)
        if issues:planner.err('Resolve custody conflicts before applying vacation plan',409)
        # Reuse identifiers when revising a linked plan. Old rule snapshots remain in history.
        stored=[]
        for index,r in enumerate(rules):
            if ids:
                i=ids[index]
                c.execute('UPDATE custody SET home_id=?,data=? WHERE id=?',(r.home_id,r.model_dump_json(),i))
            else:
                duplicate=c.execute('SELECT id FROM custody WHERE child_id=? AND data=?',(r.child_id,r.model_dump_json())).fetchone()
                if duplicate:
                    # Do not silently take ownership of an existing manually created rule.
                    planner.err('Matching manual vacation rule exists',409)
                i=c.execute('INSERT INTO custody(child_id,home_id,data) VALUES(?,?,?)',(r.child_id,r.home_id,r.model_dump_json())).lastrowid
            stored.append({'id':i,'data':r.model_dump(mode='json')})
        c.execute("""INSERT INTO vacation_plans VALUES(?,?,?,?,?) ON CONFLICT(event_id) DO UPDATE SET
            data=excluded.data,rules=excluded.rules,event_snapshot=excluded.event_snapshot,changed=excluded.changed""",
                  (b.event_id,stable(payload),stable(stored),row['data'],db.now()))
        db.sync_pending(c)
    return {'rules':new,'confirmed':b.confirm,'revision':revision,'issues':issues,'replaces':ids}
