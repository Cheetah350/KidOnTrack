"""Independent reproductions reconstructed from the 53064e8 audit report."""
import json
from datetime import date, time, timedelta
import sqlite3
from kidontrack import db, planner, reminders, series_history
from test_app import clients, create_child, make_task, items
from test_offline_window import pair, window, replay
from test_spec_acceptance import home, rule
from test_occurrence_edits import series


def test_d01_custody_aba_readiness(clients, monkeypatch):
    p=clients; uid=create_child(p,'Alex'); peer=create_child(p,'Casey'); today=db.today()
    h=home(p,uid,'Home A'); other=home(p,peer,'Home B')
    eid,_=series(p,uid,today,travel=20,preparation=10)
    device=pair(p,uid,monkeypatch)
    def grants():
        row=next(x for x in window(device)['events'] if x['id']==eid and x['day']==today)
        return {x['anchor']:x['grant'] for x in row['readiness']}
    old=grants()
    rid=rule(p,uid,h,{'start':today},'00:00','00:00',1,priority=20)
    for anchor,token in old.items():
        assert replay(device,token,'before-restore-'+anchor)=='conflict'
    assert p.delete(f'/api/planner/custody/{rid}').status_code==200
    for anchor,token in old.items():
        assert replay(device,token,'after-restore-'+anchor)=='conflict'
    fresh=grants()
    rid=rule(p,peer,other,{'start':today},'00:00','00:00',1)
    assert p.delete(f'/api/planner/custody/{rid}').status_code==200
    for anchor,token in fresh.items():
        assert replay(device,token,'fresh-grant-'+anchor)=='applied'


def test_d01_school_anchor_and_home_archive_aba(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');today=db.today();h=home(p,uid,'Home A')
    lesson,body=series(p,uid,today,kind='school',start_time='09:00',end_time='17:00',material=[])
    rule(p,uid,h,{'start':today},'17:00','00:00',1,start_anchor='last_class')
    eid,_=series(p,uid,today,travel=20,preparation=10)
    device=pair(p,uid,monkeypatch)
    def grant():
        return next(x['grant'] for row in window(device)['events'] if row['id']==eid and row['day']==today
                    for x in row['readiness'] if x['anchor']=='preparation')
    old=grant()
    assert p.put(f'/api/planner/series/{lesson}',json={**body,'end_time':'18:30'}).status_code==200
    assert replay(device,old,'school-change-001')=='conflict'
    assert p.put(f'/api/planner/series/{lesson}',json=body).status_code==200
    assert replay(device,old,'school-restore-001')=='conflict'
    old=grant()
    # Exercise the actual journal triggers for an archived/restored home.
    for archived in (1,0):
        with db.tx(True) as c:
            c.execute('UPDATE homes SET archived=? WHERE id=?',(archived,h))
    assert replay(device,old,'home-restore-001')=='conflict'
    assert replay(device,grant(),'school-fresh-001')=='applied'


def test_d02_stay_conversion_and_restore(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');today=db.today()
    eid,body=series(p,uid,today,kind='stage',start_time='09:00',end_time='16:00',material=[])
    normal,_=make_task(p,[uid],title='Ordinary',due_time='13:00')
    specific,_=make_task(p,[uid],title='Specific',due_time='13:00')
    profile,_=make_task(p,[uid],title='Profile',due_time='13:00')
    assert p.put(f'/api/family/task-options/{specific}',json={'stay_event_id':eid}).status_code==200
    assert p.put(f'/api/family/task-options/{profile}',json={'stay_kinds':['stage']}).status_code==200
    assert p.put(f'/api/family/event-options/{eid}',json={'routine':'replace'}).status_code==200
    device=pair(p,uid,monkeypatch)
    def visible(expected):
        assert {x['task_id'] for x in items(device)}==expected
        assert {x['title'] for x in window(device)['tasks'] if x['day']==today}=={names[i] for i in expected}
    names={normal:'Ordinary',specific:'Specific',profile:'Profile'}
    visible({specific,profile})
    # Synthetic local push jobs, no external delivery. Obsolete jobs must fail
    # the real dispatch-time validity check after the ordinary routine returns.
    data={'endpoint':'https://fcm.googleapis.com/fcm/send/fixture-stay',
          'keys':{'p256dh':reminders.b64(b'\x04'+b'a'*64),'auth':reminders.b64(b'b'*16)}}
    assert device.put('/api/reminders/subscription',json=data).status_code==200
    for task in names:
        assert p.post('/api/reminders/rules',json={'child_id':uid,'task_id':task,'anchor':'due','minutes':0}).status_code==200
    due=planner.local(date.fromisoformat(today),time(13),db.TZ)
    with db.tx(True) as c:reminders.schedule(c,due)
    with db.tx() as c:
        jobs=c.execute("SELECT * FROM push_jobs WHERE status='pending'").fetchall()
        assert len(jobs)==2 and all(reminders.still_valid(c,j,due) for j in jobs)
    assert p.put(f'/api/planner/series/{eid}',json={**body,'kind':'activity'}).status_code==200
    visible({normal})
    with db.tx() as c:
        assert all(not reminders.still_valid(c,j,due) for j in jobs)
        assert c.execute('SELECT COUNT(*) FROM tasks WHERE id IN (?,?,?)',(normal,specific,profile)).fetchone()[0]==3
    sent=[]
    reminders.tick(send=lambda *args: sent.append(args) or 201,at=due)
    with db.tx() as c:
        assert all(c.execute('SELECT status FROM push_jobs WHERE id=?',(j['id'],)).fetchone()[0]=='cancelled' for j in jobs)
        assert c.execute("SELECT COUNT(*) FROM push_jobs WHERE status='sent'").fetchone()[0]==1
    assert len(sent)==1
    assert p.put(f'/api/planner/series/{eid}',json=body).status_code==200
    visible({specific,profile})


def test_d04_semantic_duplicate_atomic(clients,tmp_path,monkeypatch):
    p=clients;uid=create_child(p,'Alex');peer=create_child(p,'Casey');today=db.today()
    eid,body=series(p,uid,today,kind='trip')
    with db.tx(True) as c:
        raw=c.execute('SELECT data FROM events WHERE id=?',(eid,)).fetchone()[0]
        encoded=json.dumps(json.loads(raw),sort_keys=True)
        assert encoded!=raw
        c.execute('UPDATE events SET data=? WHERE id=?',(encoded,eid))
    # Restore a real SQLite backup with legacy serialized data, and require
    # reauthentication (the production restore invalidates all sessions).
    from kidontrack import cli
    import sys
    backup=tmp_path/'legacy-json.sqlite3'
    db.backup_to(backup)
    monkeypatch.setattr(sys,'argv',['cli','restore',str(backup)])
    cli.main()
    assert p.get('/api/me').status_code==401
    assert p.post('/api/login',json={'username':'admin','password':'parent-secret-123'}).status_code==200
    batch={'events':[{**body,'child_id':peer},body]}
    response=p.post('/api/planner/series/batch',json=batch)
    assert response.status_code==409,response.text
    with db.tx() as c:
        assert c.execute('SELECT COUNT(*) FROM events').fetchone()[0]==1
    batch['events'][1]['title']='Different trip'
    assert p.post('/api/planner/series/batch',json=batch).status_code==200
    with db.tx() as c:
        assert c.execute('SELECT COUNT(*) FROM events').fetchone()[0]==3


def test_d03_history_lookup_growth_and_identity():
    counts=[]
    for n in (500,1000,2000):
        with sqlite3.connect(':memory:') as c:
            c.execute('CREATE TABLE events(id INTEGER PRIMARY KEY,data TEXT,archived INTEGER)')
            c.execute("INSERT INTO events VALUES(1,'{}',0)")
            c.execute('CREATE TABLE event_overrides(event_id INTEGER,day TEXT,data TEXT)')
            c.execute('CREATE TABLE history_log(id INTEGER PRIMARY KEY,entity TEXT,entity_id INTEGER)')
            c.execute('CREATE INDEX idx_history_entity ON history_log(entity,entity_id,id)')
            series_history.migrate(c)
            days=[(date(2027,1,1)+timedelta(days=i)).isoformat() for i in range(n)]
            c.executemany("INSERT INTO event_overrides VALUES(1,?,'{}')",((day,) for day in days))
            # Add the index to a populated pre-fix database; migration is idempotent.
            c.execute('DROP INDEX IF EXISTS series_versions_event_day')
            series_history.migrate(c)
            series_history.migrate(c)
            c.execute("INSERT INTO history_log VALUES(42,'event_options',1)")
            calls=0
            def progress():
                nonlocal calls
                calls+=1000
                return 0
            c.set_progress_handler(progress,1000)
            try:
                actual=[series_history.occurrence_revision(c,1,day) for day in days]
            finally:
                c.set_progress_handler(None,0)
            counts.append(calls)
            expected=[tuple(c.execute("""SELECT
                (SELECT MAX(id) FROM series_versions WHERE event_id=1 AND (day IS NULL OR day=?)),
                (SELECT MAX(id) FROM history_log WHERE entity='event_options' AND entity_id=1)""",(day,)).fetchone()) for day in days]
            assert actual==expected
            independent=actual[1]
            c.execute('DELETE FROM event_overrides WHERE event_id=1 AND day=?',(days[0],))
            assert series_history.occurrence_revision(c,1,days[0])!=actual[0]
            assert series_history.occurrence_revision(c,1,days[1])==independent
            # Series edit advances all dates, including one without an exception.
            c.execute("UPDATE events SET data=? WHERE id=1", ('{"changed":true}',))
            assert series_history.occurrence_revision(c,1,days[1])!=independent
            assert series_history.occurrence_revision(c,1,'2035-01-01')[0]==c.execute('SELECT MAX(id) FROM series_versions WHERE day IS NULL').fetchone()[0]
    print('D03 SQLite instructions (500, 1000, 2000):',counts)
    # A generous deterministic VM-work envelope, not a wall-clock benchmark.
    assert counts[-1]<250000 and counts[-1]<=5*counts[0]
