from datetime import date,timedelta
from kidontrack import db
from test_app import clients, create_child, child, make_task, items


def test_future_occurrence_edit_and_archive(clients):
    a=create_child(clients,'Alex')
    tid,body=make_task(clients,[a])
    tomorrow=str(date.fromisoformat(db.today())+timedelta(days=1))
    with db.tx(True) as c:db.sync_day(c,tomorrow)
    assert clients.put(f'/api/tasks/{tid}',json={**body,'due_time':'19:30'}).status_code==200
    with db.tx() as c:
        assert c.execute('SELECT due_time FROM occurrences WHERE task_id=? AND day=?',(tid,tomorrow)).fetchone()[0]=='19:30'
    assert clients.delete(f'/api/tasks/{tid}').status_code==200
    with db.tx() as c:
        assert c.execute('SELECT archived FROM occurrences WHERE task_id=? AND day=?',(tid,tomorrow)).fetchone()[0]==1


def test_offline_revision_and_operation_hash(clients):
    a=create_child(clients,'Alex')
    alex=child('Alex')
    tid,body=make_task(clients,[a])
    old=items(alex)[0]
    op={'id':'independent-stale-op','occurrence':old['id'],'completed':True,'expected':None,'expected_revision':old['revision']}
    assert clients.put(f'/api/tasks/{tid}',json={**body,'title':'Changed'}).status_code==200
    def sync(operation):
        r=alex.post('/api/family/offline/sync',json={'ops':[operation]})
        assert r.status_code==200,r.text
        return r.json()[0]['status']
    assert sync(op)=='conflict'
    fresh={**op,'id':'independent-fresh-op','expected_revision':items(alex)[0]['revision']}
    assert sync(fresh)=='applied'
    assert sync(fresh)=='applied'
    assert sync({**fresh,'completed':False})=='conflict'


def test_linked_task_cannot_be_reassigned_to_other_child(clients):
    a=create_child(clients,'Alex')
    b=create_child(clients,'Casey')
    tid,body=make_task(clients,[a])
    event={'child_id':a,'title':'Training','repeat':{'start':db.today()},'start_time':'18:00','end_time':'19:00','end_day_offset':0}
    r=clients.post('/api/planner/series',json=event)
    assert r.status_code==200,r.text
    assert clients.put(f'/api/family/task-options/{tid}',json={'event_id':r.json()['id']}).status_code==200
    assert clients.put(f'/api/tasks/{tid}',json={**body,'user_ids':[a,b]}).status_code==409
    assert next(t for t in clients.get('/api/tasks').json() if t['id']==tid)['user_ids']==[a]


def test_catalog_override_and_custom_task(clients):
    from kidontrack.catalog import BUILTIN
    a=create_child(clients,'Alex')
    key=next(iter(BUILTIN))
    assert clients.put(f'/api/family/catalog-overrides/{key}',json={'labels':{'fr':'Cartable personnalisé','en':'Custom bag'}}).status_code==200
    tid,_=make_task(clients,[a],title='Cartable personnalisé',catalog_key=key)
    r=clients.post('/api/planner/catalog',json={'kind':'task','labels':{'nl':'Eigen taak','en':'My task'}})
    assert r.status_code==200,r.text
    cid=r.json()['id']
    custom,body=make_task(clients,[a],title='My task',catalog_key=f'custom:{cid}')
    assert clients.post('/api/tasks',json={**body,'title':'Wrong title'}).status_code==422
    assert clients.delete(f'/api/planner/catalog/{cid}').status_code==200
    assert clients.post('/api/tasks',json=body).status_code==422
    assert clients.put(f'/api/tasks/{custom}',json={**body,'due_time':'20:00'}).status_code==200

def push_subscription(client,tag):
    from kidontrack import reminders
    data={'endpoint':'https://fcm.googleapis.com/fcm/send/'+tag,'keys':{'p256dh':reminders.b64(b'\x04'+b'a'*64),'auth':reminders.b64(b'b'*16)}}
    assert client.put('/api/reminders/subscription',json=data).status_code==200


def test_reminder_before_midnight_for_next_day_task(clients):
    from datetime import time
    from kidontrack import planner,reminders
    a=create_child(clients,'Alex')
    alex=child('Alex')
    tomorrow=date.fromisoformat(db.today())+timedelta(days=1)
    tid,_=make_task(clients,[a],start_date=str(tomorrow),due_time='00:15',recurrence='once')
    push_subscription(alex,'midnight-review')
    assert clients.post('/api/reminders/rules',json={'child_id':a,'task_id':tid,'anchor':'due','minutes':30}).status_code==200
    at=planner.local(tomorrow,time(0,15),db.TZ)-timedelta(minutes=30)
    sent=[]
    reminders.tick(lambda *args:sent.append(args) or 201,at)
    assert len(sent)==1
    reminders.tick(lambda *args:sent.append(args) or 201,at+timedelta(seconds=30))
    assert len(sent)==1


def test_parent_notification_preference_cancels_pending_job(clients):
    from datetime import time
    from kidontrack import planner,reminders
    a=create_child(clients,'Alex')
    tid,_=make_task(clients,[a])
    push_subscription(clients,'parent-review')
    body={'child_id':a,'task_id':tid,'anchor':'due','minutes':10,'notify_parent':True}
    rid=clients.post('/api/reminders/rules',json=body).json()['id']
    at=planner.local(date.fromisoformat(db.today()),time(18),db.TZ)-timedelta(minutes=10)
    with db.tx(True) as c:
        c.execute("UPDATE sessions SET expires_at='9999-12-31T23:59:59+00:00' WHERE user_id=(SELECT id FROM users WHERE username='admin')")
        reminders.schedule(c,at)
        assert c.execute('SELECT count(*) FROM push_jobs').fetchone()[0]==1
    assert clients.post('/api/reminders/rules',json={**body,'notify_parent':False}).json()['id']==rid
    sent=[]
    reminders.tick(lambda *args:sent.append(args) or 201,at)
    assert not sent
    with db.tx() as c:assert c.execute('SELECT status FROM push_jobs').fetchone()[0]=='cancelled'


def test_csv_repeated_school_import():
    from kidontrack import planner
    csv='title,date,start,end,frequency,interval,weekdays,until,preparation,travel,material\nMath,2026-12-01,08:00,09:00,weekly,2,1|3,2027-01-31,10,20,Book|Calculator\n'
    e=planner.csv_events(planner.CSVImport(child_id=1,content=csv))[0]
    assert e.repeat.matches(date(2026,12,1)) and e.repeat.matches(date(2026,12,3))
    assert not e.repeat.matches(date(2026,12,8))
    assert e.preparation==10 and e.travel==20 and e.material==['Book','Calculator']


def test_invite_duration_and_session_replacement(clients,monkeypatch):
    from datetime import datetime,timezone
    from kidontrack import app as module
    a=create_child(clients,'Alex')
    alex=child('Alex')
    old=alex.cookies.get(module.COOKIE)
    assert alex.post('/api/login',json={'username':'alex','password':'child-secret-123'}).status_code==200
    with db.tx() as c:assert not c.execute('SELECT 1 FROM sessions WHERE token_hash=?',(db.digest(old),)).fetchone()
    monkeypatch.setattr(module,'SECURE',True)
    monkeypatch.setenv('MYROUTINE_ORIGIN','https://testserver')
    r=clients.post('/api/pairing',json={'user_id':a,'valid_minutes':60})
    assert r.status_code==200,r.text
    assert 3590 <= (datetime.fromisoformat(r.json()['expires_at'])-datetime.now(timezone.utc)).total_seconds() <= 3600
    assert clients.post('/api/pairing',json={'user_id':a,'valid_minutes':1441}).status_code==422

def test_catalog_snapshot_freezes_completed_label(clients):
    import json
    from kidontrack.catalog import BUILTIN
    a=create_child(clients,'Alex')
    key=next(iter(BUILTIN))
    assert clients.put(f'/api/family/catalog-overrides/{key}',json={'labels':{'fr':'Original label'}}).status_code==200
    tid,_=make_task(clients,[a],title='Original label',catalog_key=key)
    occurrence=items(clients)[0]
    assert clients.put(f"/api/occurrences/{occurrence['id']}",json={'completed':True}).status_code==200
    assert clients.put(f'/api/family/catalog-overrides/{key}',json={'labels':{'fr':'New label'}}).status_code==200
    assert json.loads(items(clients)[0]['catalog_snapshot'])['labels']['fr']=='Original label'


def test_schema5_to_consolidated7_preserves_tasks(clients):
    # Synthetic V5-shaped database; does not replace a real old-binary rollback test.
    a=create_child(clients,'Alex')
    tid,_=make_task(clients,[a])
    occurrence=items(clients)[0]
    with db.tx(True) as c:
        c.execute('ALTER TABLE occurrences DROP COLUMN catalog_snapshot')
        c.execute('ALTER TABLE ready_states DROP COLUMN anchor_time')
        c.execute('DROP TABLE materialized_days')
        c.execute('PRAGMA user_version=5')
    db.init()
    db.init()
    with db.tx() as c:
        assert c.execute('PRAGMA user_version').fetchone()[0]==15
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchone()
        assert c.execute('SELECT task_id FROM occurrences WHERE id=?',(occurrence['id'],)).fetchone()[0]==tid
        assert 'anchor_time' in {row['name'] for row in c.execute('PRAGMA table_info(ready_states)')}
