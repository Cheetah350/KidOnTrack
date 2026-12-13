"""Physical H02-01: an occurrence change must not rewrite unrelated tasks."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from threading import Barrier

from kidontrack import db, planner
from test_app import clients, create_child, child, make_task, items
from test_custody_tasks import home, period, enable
from test_offline_window import pair, window, replay


def trace_refresh(monkeypatch):
    calls=[]
    original=db.sync_day
    def recorded(c, day, *, task_id=None):
        calls.append((day,task_id))
        return original(c,day,task_id=task_id)
    monkeypatch.setattr(db,'sync_day',recorded)
    return calls


def test_ordinary_undo_refresh_is_scoped(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey')
    tid,body=make_task(p,[uid]);make_task(p,[other],title='Independent')
    a=child('Alex');row=items(a)[0];route=f"/api/occurrences/{row['id']}"
    assert a.put(route,json={'completed':True}).status_code==200
    assert p.put(f'/api/tasks/{tid}',json={**body,'title':'New title'}).status_code==200
    assert items(a)[0]['title']==row['title']
    with db.tx(True) as c:db.sync_day(c,str(date.fromisoformat(db.today())+timedelta(days=1)))
    calls=trace_refresh(monkeypatch)
    assert a.put(route,json={'completed':False}).status_code==200
    assert items(a)[0]['title']=='New title' and items(a)[0]['id']==row['id']
    assert calls==[(db.today(),tid)]


def test_custody_refresh_is_scoped_and_restores_future(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');peer=create_child(p,'Casey');day=date.fromisoformat(db.today())
    h=home(p,uid,'A');period(p,uid,h,day,4)
    tid,_=make_task(p,[uid]);enable(p,tid);make_task(p,[peer],title='Independent')
    a=child('Alex');row=items(a)[0];route=f"/api/occurrences/{row['id']}"
    future=str(day+timedelta(days=1))
    with db.tx(True) as c:db.sync_day(c,future)
    calls=trace_refresh(monkeypatch)
    assert a.put(route,json={'completed':True}).status_code==200
    with db.tx() as c:assert c.execute('SELECT archived FROM occurrences WHERE task_id=? AND day=?',(tid,future)).fetchone()[0]==1
    assert calls==[(str(day),tid),(future,tid)]
    calls.clear()
    assert a.put(route,json={'completed':False}).status_code==200
    with db.tx() as c:assert c.execute('SELECT archived FROM occurrences WHERE task_id=? AND day=?',(tid,future)).fetchone()[0]==0
    assert calls==[(str(day),tid),(future,tid)]


def test_safe_replay_undo_scopes_refresh_and_preserves_receipt(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');peer=create_child(p,'Casey')
    tid,_=make_task(p,[uid]);make_task(p,[peer],title='Independent')
    dev=pair(p,uid,monkeypatch);w=window(dev);row=w['tasks'][0]
    assert replay(dev,row['grant'],'h02-complete-001')=='applied'
    row=next(x for x in window(dev)['tasks'] if x['day']==db.today())
    calls=trace_refresh(monkeypatch)
    assert replay(dev,row['undo_grant'],'h02-undo-001')=='applied'
    assert calls==[(db.today(),tid)]
    calls.clear()
    assert replay(dev,row['undo_grant'],'h02-undo-001')=='applied'
    assert not calls


def test_concurrent_online_toggles_with_materialized_window(clients,monkeypatch):
    p=clients;actors=[]
    for i in range(10):
        name=f'Child{i}';uid=create_child(p,name)
        for j in range(8):make_task(p,[uid],title=f'Task {j}')
        a=child(name);actors.append((uid,a,items(a)[0]['id']))
    with db.tx(True) as c:
        for i in range(1,30):db.sync_day(c,str(date.fromisoformat(db.today())+timedelta(days=i)))
    calls=trace_refresh(monkeypatch)
    barrier=Barrier(10)
    def toggle(actor):
        uid,a,oid=actor
        for state in (True,False,True,False):
            barrier.wait(timeout=45)
            response=a.put(f'/api/occurrences/{oid}',json={'completed':state})
            assert response.status_code==200,response.text
            row=next(x for x in items(a) if x['id']==oid)
            assert row['completed_by']==(uid if state else None)
    with ThreadPoolExecutor(max_workers=10) as pool:list(pool.map(toggle,actors))
    assert len(calls)==20 and all(day==db.today() and tid is not None for day,tid in calls)
    with db.tx() as c:
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchall()


def test_busy_write_returns_retryable_status_without_committing(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');make_task(p,[uid]);a=child('Alex');row=items(a)[0]
    original=db.connect
    def quick(path=None):
        c=original(path);c.execute('PRAGMA busy_timeout=20');return c
    monkeypatch.setattr(db,'connect',quick)
    with db.tx(True):
        response=a.put(f"/api/occurrences/{row['id']}",json={'completed':True})
        assert response.status_code==503
        assert response.headers['retry-after']=='1'
        assert response.headers['cache-control']=='no-store'
    assert not items(a)[0]['completed_at']
    assert a.put(f"/api/occurrences/{row['id']}",json={'completed':True}).status_code==200


def test_agenda_fixed_bounds_reused_with_identical_projection(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');first=date(2027,3,1);last=first+timedelta(days=89)
    h=home(p,uid,'A');period(p,uid,h,first,7,repeat={'start':str(first),'frequency':'weekly'})
    for i in range(5):
        assert p.post('/api/planner/series',json={'child_id':uid,'kind':'school','title':f'Course {i}',
            'repeat':{'start':str(first),'frequency':'weekly','weekdays':[0,1,2,3,4]},'start_time':f'{8+i:02}:00','end_time':f'{8+i:02}:45','material':['Book']}).status_code==200
    orig=planner.custody_bounds;calls=[]
    def counted(c,rule,day):
        calls.append(day);return orig(c,rule,day)
    monkeypatch.setattr(planner,'custody_bounds',counted)
    with db.tx(snapshot=True) as c:
        result=planner.agenda(c,uid,first,last)
        assert len(result['events'])>300
        assert len(calls)==len(set(calls)) # one rule; a date need only be resolved once
        for event in result['events']:
            assert event['context']==planner.context_at(c,uid,datetime.fromisoformat(event['preparation']))
            assert event['departure_context']==planner.context_at(c,uid,datetime.fromisoformat(event['departure']))


def test_legacy_replay_undo_scopes_refresh(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');peer=create_child(p,'Casey')
    tid,_=make_task(p,[uid]);make_task(p,[peer],title='Independent')
    a=child('Alex');row=items(a)[0];route=f"/api/occurrences/{row['id']}"
    assert a.put(route,json={'completed':True}).status_code==200
    row=items(a)[0]
    op={'id':'h02-legacy-undo-001','occurrence':row['id'],'completed':False,
        'expected':row['completed_at'],'expected_revision':row['revision']}
    calls=trace_refresh(monkeypatch)
    for _ in range(2):
        res=a.post('/api/family/offline/sync',json={'ops':[op]})
        assert res.status_code==200 and res.json()[0]['status']=='applied'
    assert calls==[(db.today(),tid)]
    assert not items(a)[0]['completed_at']


def test_busy_safe_replay_has_no_receipt_and_retries_exact_intent(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');make_task(p,[uid]);dev=pair(p,uid,monkeypatch)
    row=window(dev)['tasks'][0]
    op={'id':'h02-busy-replay-001','grant':row['grant']}
    original=db.connect
    def quick(path=None):
        c=original(path);c.execute('PRAGMA busy_timeout=20');return c
    monkeypatch.setattr(db,'connect',quick)
    with db.tx(True):
        res=dev.post('/api/offline/v1/replay-safe-v1',json={'ops':[op]})
        assert res.status_code==503 and res.headers['retry-after']=='1'
    with db.tx() as c:
        assert not c.execute('SELECT 1 FROM sync_ops WHERE user_id=? AND op_id=?',(uid,'v1:'+op['id'])).fetchone()
        assert c.execute('SELECT completed_by FROM occurrences WHERE id=?',(row['id'],)).fetchone()[0] is None
    for _ in range(2):
        res=dev.post('/api/offline/v1/replay-safe-v1',json={'ops':[op]})
        assert res.status_code==200 and res.json()[0]['status']=='applied'
    with db.tx() as c:
        assert c.execute('SELECT completed_by FROM occurrences WHERE id=?',(row['id'],)).fetchone()[0]==uid
        assert c.execute('SELECT COUNT(*) FROM sync_ops WHERE user_id=? AND op_id=?',(uid,'v1:'+op['id'])).fetchone()[0]==1
