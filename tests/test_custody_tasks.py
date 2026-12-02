from datetime import date,timedelta,time
from kidontrack import db,planner
from test_app import clients,create_child,child,make_task,items


def setup_day(monkeypatch,first):
    current=[first]
    monkeypatch.setattr(db,'today',lambda:current[0].isoformat())
    def move(n):
        current[0]=first+timedelta(days=n)
        with db.tx(True) as c:db.sync_pending(c)
    return move

def home(p,uid,name):
    return p.post('/api/planner/homes',json={'child_id':uid,'name':name}).json()['id']

def period(p,uid,h,d,length,**kwargs):
    body={'child_id':uid,'home_id':h,'repeat':{'start':str(d)},
          'start_time':'00:00','end_time':'00:00','end_day_offset':length}
    r=p.post('/api/planner/custody',json={**body,**kwargs})
    assert r.status_code==200,r.text

def enable(p,tid):
    r=p.put(f'/api/family/task-options/{tid}',json={'once_per_custody':True})
    assert r.status_code==200,r.text

def test_once_per_home_period_future_refresh_and_undo(clients,monkeypatch):
    first=date.fromisoformat(db.today());move=setup_day(monkeypatch,first)
    p=clients;uid=create_child(p,'Alex');alex=child('Alex')
    a=home(p,uid,'A');b=home(p,uid,'B')
    period(p,uid,a,first,3)
    period(p,uid,b,first+timedelta(days=3),2)
    period(p,uid,a,first+timedelta(days=5),3)
    tid,body=make_task(p,[uid]);enable(p,tid)
    assert p.put(f'/api/planner/task-context/{tid}',json={'child_id':uid,'home_id':a}).status_code==200
    with db.tx(True) as c:
        db.sync_day(c,str(first+timedelta(days=1)))
        db.sync_day(c,str(first+timedelta(days=5)))
    o=items(alex)[0]
    route=f"/api/occurrences/{o['id']}"
    assert alex.put(route,json={'completed':True}).status_code==200
    with db.tx() as c:
        assert c.execute('SELECT archived FROM occurrences WHERE task_id=? AND day=?',(tid,str(first+timedelta(days=1)))).fetchone()[0]==1
        assert c.execute('SELECT archived FROM occurrences WHERE task_id=? AND day=?',(tid,str(first+timedelta(days=5)))).fetchone()[0]==0
    assert alex.put(route,json={'completed':False}).status_code==200
    with db.tx() as c:
        assert c.execute('SELECT archived FROM occurrences WHERE task_id=? AND day=?',(tid,str(first+timedelta(days=1)))).fetchone()[0]==0
    assert alex.put(route,json={'completed':True}).status_code==200
    move(1);assert not items(alex)
    move(3);assert not items(alex)
    move(5);assert len(items(alex))==1 and not items(alex)[0]['completed_at']
    assert items(alex,day=str(first))[0]['completed_at']

def test_contiguous_rules_and_daily_carry_forward(clients,monkeypatch):
    first=date.fromisoformat(db.today());move=setup_day(monkeypatch,first)
    p=clients;uid=create_child(p,'Alex');alex=child('Alex');a=home(p,uid,'A')
    period(p,uid,a,first,2)
    period(p,uid,a,first+timedelta(days=2),2)
    tid,_=make_task(p,[uid]);enable(p,tid)
    old=items(alex)[0]['id']
    move(1);current=items(alex)[0]
    assert old!=current['id']
    with db.tx() as c:assert c.execute('SELECT archived FROM occurrences WHERE id=?',(old,)).fetchone()[0]==1
    assert alex.put(f"/api/occurrences/{current['id']}",json={'completed':True}).status_code==200
    move(2);assert not items(alex)

def test_conflict_and_validation(clients):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())
    a=home(p,uid,'A');b=home(p,uid,'B')
    period(p,uid,a,d,1);period(p,uid,b,d,1)
    tid,body=make_task(p,[uid]);enable(p,tid)
    assert not items(p)
    assert p.put(f'/api/tasks/{tid}',json={**body,'mode':'shared'}).status_code==409
    other,_=make_task(p,[uid],mode='rotation')
    assert p.put(f'/api/family/task-options/{other}',json={'once_per_custody':True}).status_code==409

def test_period_continuity_across_spring_dst(clients,monkeypatch):
    first=date(2027,3,27);move=setup_day(monkeypatch,first)
    p=clients;uid=create_child(p,'Alex');a=home(p,uid,'A')
    period(p,uid,a,first,3)
    tid,_=make_task(p,[uid]);enable(p,tid)
    alex=child('Alex');o=items(alex)[0]
    assert alex.put(f"/api/occurrences/{o['id']}",json={'completed':True}).status_code==200
    move(1);assert not items(alex)
    move(2);assert not items(alex)
    with db.tx() as c:
        from kidontrack.custody_tasks import same_period
        left=planner.local(first,time(18),db.TZ)
        right=planner.local(first+timedelta(days=2),time(18),db.TZ)
        assert (right-left).total_seconds()==47*3600
        assert same_period(c,uid,a,left,right,{})
