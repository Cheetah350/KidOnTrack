"""Bounded offline-first protocol v1: paired child planning and deferred completion.

No client clock is trusted. A server-issued capability binds the device session,
occurrence, date, revision and expiry. It is not a replacement for authentication.
Historical corrections and historical once-per-custody completions require a
separate conflict-resolution design. Child-only daily actions are versioned.
"""
import base64
import hashlib
import hmac
import json
import secrets
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, StrictBool, field_validator

from . import db, planner
from .device_sync import deliver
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


def _verify(key, session, token, now, expected_version=1):
    try:
        left, right = token.split('.')
        raw = _decode(left)
        if not hmac.compare_digest(_decode(right), _sign(key, session, raw)):
            return None
        version, occurrence, day, revision, expires = json.loads(raw)
        if version != expected_version or type(occurrence) is not int or type(expires) is not int:
            return None
        if expires <= int(now.timestamp()) or not isinstance(revision, str):
            return None
        return occurrence, date.fromisoformat(day), revision
    except (ValueError, TypeError, UnicodeError):
        return None


def _eligible(c, row):
    return (
        not row['completed_at'] and not row['custody_snapshot']
        and not custody_enabled(c, row['task_id'])
        and not c.execute(
            'SELECT 1 FROM task_steps WHERE occurrence_id=? AND done=0', (row['id'],)
        ).fetchone()
    )



def _steps(c, occurrence):
    return [{'step':r['step'],'done':bool(r['done'])} for r in c.execute(
        'SELECT step,done FROM task_steps WHERE occurrence_id=? ORDER BY rowid',(occurrence,))]


def _checklist_eligible(c, row):
    return not row['completed_at'] and not row['custody_snapshot'] and not custody_enabled(c,row['task_id'])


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
    if not row or not _checklist_eligible(c,row) or db.occurrence_revision(c,row)!=revision:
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
    due_time: str | None = Field(default=None,pattern=r'^(?:[01][0-9]|2[0-3]):[0-5][0-9]
    # Checked flags are mutable independently; the effective occurrence and
    # equipment names must still match the server-issued snapshot.
    fields = [event[k] for k in ('id','day','title','start','end','departure','preparation','home_id')]
    fields.append([m['name'] for m in event['material']])
    return db.digest(json.dumps(fields,ensure_ascii=False,separators=(',',':')))


def _packing_grant(key,session,event,material,expires):
    raw=json.dumps([2,event['id'],event['day'],material['name'],bool(material['checked']),
                    _event_revision(event),expires],ensure_ascii=False,separators=(',',':')).encode()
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
        if not event or _event_revision(event)!=revision:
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
            for row in rows:
                revision = db.occurrence_revision(c, row)
                item = {k: row[k] for k in (
                    'id', 'day', 'title', 'catalog_key', 'catalog_snapshot',
                    'due_time', 'completed_at', 'completed_by')}
                item['revision'] = revision
                item['grant'] = _grant(key, session, row, revision, expires) if _eligible(c, row) else None
                item['steps'] = _steps(c,row['id'])
                item['checklist_grant'] = (_grant(key,session,row,revision,expires,version=3)
                    if item['steps'] and _checklist_eligible(c,row) else None)
                tasks.append(item)
            events = planner.agenda(c, u['id'], first, last)['events']
            if len(events) > MAX_EVENTS:
                raise HTTPException(413, 'Offline window exceeds agenda limit')
            from .rewards import view as reward_view
            rewards=[reward_view(c,row) for row in c.execute('SELECT * FROM reward_goals WHERE child_id=? AND archived=0 ORDER BY id DESC LIMIT 100',(u['id'],))]
            for goal in rewards:
                goal['request_grant']=(_grant(key,session,{'id':goal['id'],'day':str(first)},
                    _reward_revision(goal),expires,version=4)
                    if goal['achieved'] and not goal['requested'] and not goal['granted'] else None)
            routines=[]
            for row in c.execute('SELECT * FROM routines WHERE active=1 ORDER BY position,id LIMIT 101'):
                routines.append({'id':row['id'],'name':row['name'],'system_key':row['system_key'],
                    'personal_grant':_grant(key,session,{'id':row['id'],'day':str(first)},
                        _routine_revision(row),expires,version=5)})
            if len(routines)>100:
                raise HTTPException(413,'Too many routines for offline window')
            for event in events:
                for material in event['material']:
                    material['grant']=_packing_grant(key,session,event,material,expires)
            result = {
                'rewards':rewards,'personal_routines':routines,
                'protocol': 1, 'user_id': u['id'], 'role': 'child', 'first': str(first), 'last': str(last),
                **deliver(c, session),
                'timezone': str(db.TZ), 'issued_at': now.isoformat(),
                'expires_at': datetime.fromtimestamp(expires, timezone.utc).isoformat(),
                'tasks': tasks,
                'events': [{k: e[k] for k in (
                    'id', 'day', 'title', 'kind', 'start', 'end', 'departure', 'preparation', 'material')}
                    for e in events],
            }
            if len(json.dumps(result, ensure_ascii=False).encode()) > MAX_BYTES:
                raise HTTPException(413, 'Offline window exceeds device storage limit')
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
            events=[]
            rewards=[]
            for child in children:
                uid=child['id']
                for event in planner.agenda(c,uid,first,last)['events']:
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
            if len(json.dumps(result,ensure_ascii=False).encode())>MAX_BYTES:
                raise HTTPException(413,'Offline window exceeds device storage limit')
            return result

    @r.post('/replay')
    def replay(body: DeferredBatch, request: Request, u=Depends(actor)):
        now = _now()
        current = date.fromisoformat(db.today())
        results = []
        with db.tx(True) as c:
            session = _session(c, request, u, cookie)
            key = _key(c)
            personal_created=False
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
                personal_grant=_verify(key,session,op.grant,now,expected_version=5)
                if personal_grant or op.personal is not None:
                    if personal_grant and op.personal is None and op.checked is None and op.steps is None and op.finish is None:
                        results.append({'id':op.id,'status':'upgrade_required'})
                        continue
                    status='conflict'
                    if personal_grant and op.personal is not None and op.checked is None and op.steps is None and op.finish is None:
                        status=_personal_apply(c,u,personal_grant,op.personal,current)
                        personal_created |= status=='applied'
                    c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                              (u['id'],op_id,json.dumps({'status':status,'request_hash':fingerprint}),db.now()))
                    results.append({'id':op.id,'status':status})
                    continue
                reward_grant=_verify(key,session,op.grant,now,expected_version=4)
                if reward_grant:
                    status=(_reward_apply(c,u,reward_grant) if op.checked is None and op.steps is None and op.finish is None
                            else 'conflict')
                    c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                              (u['id'],op_id,json.dumps({'status':status,'request_hash':fingerprint}),db.now()))
                    results.append({'id':op.id,'status':status})
                    continue
                if op.steps is None and op.finish is None and op.checked is None and _verify(key,session,op.grant,now,expected_version=3):
                    results.append({'id':op.id,'status':'upgrade_required'})
                    continue
                if op.steps is not None or op.finish is not None:
                    status=_checklist_apply(c,key,session,op,u,now,current)
                    if status!='not_due':
                        c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                                  (u['id'],op_id,json.dumps({'status':status,'request_hash':fingerprint}),db.now()))
                    results.append({'id':op.id,'status':status})
                    continue
                if op.checked is not None:
                    status=_packing_apply(c,key,session,op,u,now,current)
                    if status in ('invalid','not_due'):
                        results.append({'id':op.id,'status':'conflict' if status=='invalid' else status})
                        continue
                    c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                              (u['id'],op_id,json.dumps({'status':status,'request_hash':fingerprint}),db.now()))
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
                        if row and _eligible(c, row) and revision == db.occurrence_revision(c, row):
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
                results.append({'id': op.id, 'status': status})
            if personal_created:
                db.sync_pending(c)
            c.execute("DELETE FROM sync_ops WHERE op_id LIKE 'v1:%' AND created<?",
                      ((now - timedelta(days=60)).isoformat(),))
        return results

    return r
)

    @field_validator('title')
    @classmethod
    def title_ok(cls,value):
        value=value.strip()
        if not value:
            raise ValueError('Empty personal task')
        return value


def _personal_apply(c,user,grant,draft,current):
    routine_id,first,revision=grant
    if not max(first,current)<=draft.day<=first+timedelta(days=DAYS-1):
        return 'conflict'
    routine=c.execute('SELECT * FROM routines WHERE id=? AND active=1',(routine_id,)).fetchone()
    if not routine or _routine_revision(routine)!=revision:
        return 'conflict'
    # Match the existing personal-task semantics: one child, one date, no
    # administrative options or reassignment. Bound expansion on legacy hosts.
    if c.execute('SELECT COUNT(*) FROM tasks WHERE active=1').fetchone()[0]>=250:
        return 'conflict'
    tid=c.execute("""INSERT INTO tasks(routine_id,title,due_time,recurrence,start_date,mode,personal_owner)
        VALUES(?,?,?,'once',?,'individual',?)""",
        (routine_id,draft.title,draft.due_time,str(draft.day),user['id'])).lastrowid
    c.execute('INSERT INTO assignments(task_id,user_id) VALUES(?,?)',(tid,user['id']))
    return 'applied'


def _event_revision(event):
    # Checked flags are mutable independently; the effective occurrence and
    # equipment names must still match the server-issued snapshot.
    fields = [event[k] for k in ('id','day','title','start','end','departure','preparation','home_id')]
    fields.append([m['name'] for m in event['material']])
    return db.digest(json.dumps(fields,ensure_ascii=False,separators=(',',':')))


def _packing_grant(key,session,event,material,expires):
    raw=json.dumps([2,event['id'],event['day'],material['name'],bool(material['checked']),
                    _event_revision(event),expires],ensure_ascii=False,separators=(',',':')).encode()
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
        if not event or _event_revision(event)!=revision:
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


class DeferredBatch(BaseModel):
    ops: list[DeferredOp] = Field(min_length=1, max_length=100)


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
            for row in rows:
                revision = db.occurrence_revision(c, row)
                item = {k: row[k] for k in (
                    'id', 'day', 'title', 'catalog_key', 'catalog_snapshot',
                    'due_time', 'completed_at', 'completed_by')}
                item['revision'] = revision
                item['grant'] = _grant(key, session, row, revision, expires) if _eligible(c, row) else None
                item['steps'] = _steps(c,row['id'])
                item['checklist_grant'] = (_grant(key,session,row,revision,expires,version=3)
                    if item['steps'] and _checklist_eligible(c,row) else None)
                tasks.append(item)
            events = planner.agenda(c, u['id'], first, last)['events']
            if len(events) > MAX_EVENTS:
                raise HTTPException(413, 'Offline window exceeds agenda limit')
            from .rewards import view as reward_view
            rewards=[reward_view(c,row) for row in c.execute('SELECT * FROM reward_goals WHERE child_id=? AND archived=0 ORDER BY id DESC LIMIT 100',(u['id'],))]
            for event in events:
                for material in event['material']:
                    material['grant']=_packing_grant(key,session,event,material,expires)
            result = {
                'rewards':rewards,
                'protocol': 1, 'user_id': u['id'], 'role': 'child', 'first': str(first), 'last': str(last),
                **deliver(c, session),
                'timezone': str(db.TZ), 'issued_at': now.isoformat(),
                'expires_at': datetime.fromtimestamp(expires, timezone.utc).isoformat(),
                'tasks': tasks,
                'events': [{k: e[k] for k in (
                    'id', 'day', 'title', 'kind', 'start', 'end', 'departure', 'preparation', 'material')}
                    for e in events],
            }
            if len(json.dumps(result, ensure_ascii=False).encode()) > MAX_BYTES:
                raise HTTPException(413, 'Offline window exceeds device storage limit')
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
            events=[]
            rewards=[]
            for child in children:
                uid=child['id']
                for event in planner.agenda(c,uid,first,last)['events']:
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
            if len(json.dumps(result,ensure_ascii=False).encode())>MAX_BYTES:
                raise HTTPException(413,'Offline window exceeds device storage limit')
            return result

    @r.post('/replay')
    def replay(body: DeferredBatch, request: Request, u=Depends(actor)):
        now = _now()
        current = date.fromisoformat(db.today())
        results = []
        with db.tx(True) as c:
            session = _session(c, request, u, cookie)
            key = _key(c)
            for op in body.ops:
                # A namespace separates these receipts from the legacy sync endpoint.
                op_id = 'v1:' + op.id
                fingerprint = hashlib.sha256((session + ':' + op.grant + (':'+str(op.checked) if op.checked is not None else '')).encode()).hexdigest()
                if op.steps is not None or op.finish is not None:
                    fingerprint=hashlib.sha256(json.dumps([session,op.grant,op.checked,op.steps,op.finish],
                        separators=(',',':')).encode()).hexdigest()
                existing = c.execute(
                    'SELECT result FROM sync_ops WHERE user_id=? AND op_id=?',
                    (u['id'], op_id)).fetchone()
                if existing:
                    previous = json.loads(existing[0])
                    results.append({'id': op.id, 'status': previous['status']
                        if previous.get('request_hash') == fingerprint else 'conflict'})
                    continue
                if op.steps is not None or op.finish is not None:
                    status=_checklist_apply(c,key,session,op,u,now,current)
                    if status!='not_due':
                        c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                                  (u['id'],op_id,json.dumps({'status':status,'request_hash':fingerprint}),db.now()))
                    results.append({'id':op.id,'status':status})
                    continue
                if op.checked is not None:
                    status=_packing_apply(c,key,session,op,u,now,current)
                    if status in ('invalid','not_due'):
                        results.append({'id':op.id,'status':'conflict' if status=='invalid' else status})
                        continue
                    c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',
                              (u['id'],op_id,json.dumps({'status':status,'request_hash':fingerprint}),db.now()))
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
                        if row and _eligible(c, row) and revision == db.occurrence_revision(c, row):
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
                results.append({'id': op.id, 'status': status})
            c.execute("DELETE FROM sync_ops WHERE op_id LIKE 'v1:%' AND created<?",
                      ((now - timedelta(days=60)).isoformat(),))
        return results

    return r
