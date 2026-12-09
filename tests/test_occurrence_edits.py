from datetime import date,datetime,timedelta
from kidontrack import db,planner
from test_app import clients,create_child,child,make_task,items


def series(p,uid,day,**kwargs):
    body={'child_id':uid,'title':'Training','kind':'activity','repeat':{'start':str(day),'frequency':'weekly'},
          'start_time':'18:00','end_time':'19:00','end_day_offset':0,'material':['Boots']}
    body.update(kwargs)
    r=p.post('/api/planner/series',json=body)
    assert r.status_code==200,r.text
    return r.json()['id'],body

def path(id,day):return f'/api/planner/series/{id}/occurrence/{day}'

def state(p,id,day):
    r=p.get(path(id,day))
    assert r.status_code==200,r.text
    return r.json()

def agenda(p,uid,first,last):
    r=p.get('/api/planner/agenda',params={'child_id':uid,'first':str(first),'last':str(last)})
    assert r.status_code==200,r.text
    return r.json()['events']

def edit(p,id,day,**changes):
    old=state(p,id,day)
    r=p.put(path(id,day),json={'revision':old['revision'],'event':{**old['event'],**changes}})
    assert r.status_code==200,r.text
    return r.json()

def cancel(p,id,day):
    old=state(p,id,day)
    r=p.delete(path(id,day),params={'revision':old['revision']})
    assert r.status_code==200,r.text
    return r.json()

def restore(p,id,day):
    old=state(p,id,day)
    r=p.post(path(id,day)+'/restore',params={'revision':old['revision']})
    assert r.status_code==200,r.text
    return r.json()

def test_lifecycle_and_revision_preserves_series(clients):
    p=clients;uid=create_child(p,'Alex');alex=child('Alex')
    d=date.fromisoformat(db.today())+timedelta(days=7)
    eid,body=series(p,uid,d)
    old=state(p,eid,d)
    assert edit(p,eid,d,title='Moved training',start_time='19:00',end_time='20:00',material=['Water'])['status']=='modified'
    assert p.put(path(eid,d),json={'revision':old['revision'],'event':old['event']}).status_code==409
    rows=agenda(alex,uid,d,d+timedelta(days=7))
    assert [(e['id'],e['title']) for e in rows]==[(eid,'Moved training'),(eid,'Training')]
    assert alex.put(f'/api/planner/packing/{eid}',json={'day':str(d),'item':'Boots','checked':True}).status_code==400
    assert alex.put(f'/api/planner/packing/{eid}',json={'day':str(d),'item':'Water','checked':True}).status_code==200
    assert p.put(f'/api/planner/series/{eid}',json={**body,'repeat':{'start':str(d),'frequency':'daily'}}).status_code==409
    assert cancel(p,eid,d)['status']=='cancelled'
    assert len(agenda(alex,uid,d,d+timedelta(days=7)))==1
    assert alex.put(f'/api/reminders/ready/{eid}',json={'day':str(d),'anchor':'preparation','ready':True}).status_code==400
    assert p.get(f'/api/planner/series/{eid}/exceptions').json()[0]['status']=='cancelled'
    assert restore(p,eid,d)['status']=='original'
    assert len(agenda(alex,uid,d,d+timedelta(days=7)))==2
    assert not p.get(f'/api/planner/series/{eid}/exceptions').json()
    assert {x['action'] for x in p.get('/api/family/history',params={'child_id':uid}).json()} >= {'occurrence:edit','occurrence:cancel','occurrence:restore'}
    assert alex.get(path(eid,d)).status_code==403

def test_permissions_and_immutable_scope(clients):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey')
    d=date.fromisoformat(db.today())+timedelta(days=1)
    h=p.post('/api/planner/homes',json={'child_id':uid,'name':'A'}).json()['id']
    j=p.post('/api/planner/homes',json={'child_id':uid,'name':'B'}).json()['id']
    eid,_=series(p,uid,d,home_id=h)
    old=state(p,eid,d)
    for changes in ({'home_id':j},{'child_id':other},{'kind':'school'},{'timezone':'UTC'}):
        assert p.put(path(eid,d),json={'revision':old['revision'],'event':{**old['event'],**changes}}).status_code==409
    assert p.put(path(eid,d),json={'revision':old['revision'],'event':{**old['event'],'repeat':{'start':str(d+timedelta(days=1))}}}).status_code==400
    assert p.post('/api/family/coparents',json={'username':'guest','name':'Guest','password':'guest-secret-123','grants':[{'child_id':uid,'home_id':j,'can_edit':True}]}).status_code==200
    from fastapi.testclient import TestClient
    from kidontrack import app
    guest=TestClient(app.app,headers={'X-MyRoutine':'1'})
    assert guest.post('/api/login',json={'username':'guest','password':'guest-secret-123'}).status_code==200
    assert guest.get(path(eid,d)).status_code==403
    assert guest.delete(path(eid,d),params={'revision':old['revision']}).status_code==403

def test_linked_task_and_school_anchor_follow_exception(clients):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())
    eid,_=series(p,uid,d,kind='school',start_time='09:00',end_time='16:00',travel=20)
    tid,_=make_task(p,[uid])
    assert p.put(f'/api/family/task-options/{tid}',json={'event_id':eid,'anchor':'departure'}).status_code==200
    assert items(p)[0]['due_time']=='08:40'
    edit(p,eid,d,start_time='10:00',end_time='17:00')
    assert items(p)[0]['due_time']=='09:40'
    with db.tx() as c:assert planner.school_anchor(c,uid,d,db.TZ,'last_class')==planner.local(d,datetime.strptime('17:00','%H:%M').time(),db.TZ)
    cancel(p,eid,d)
    assert not items(p)
    with db.tx() as c:assert planner.school_anchor(c,uid,d,db.TZ,'last_class') is None
    restore(p,eid,d)
    assert items(p)[0]['due_time']=='08:40'

def test_stay_cancellation_restores_routine(clients):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())
    eid,_=series(p,uid,d,kind='camp',start_time='00:00',end_time='00:00',end_day_offset=1)
    tid,_=make_task(p,[uid])
    assert p.put(f'/api/family/event-options/{eid}',json={'routine':'suspend'}).status_code==200
    assert not items(p)
    cancel(p,eid,d)
    assert items(p)[0]['task_id']==tid
    restore(p,eid,d)
    assert not items(p)

def test_schema7_migration_preserves_occurrences(clients):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())
    eid,_=series(p,uid,d)
    with db.tx(True) as c:
        c.execute('DROP TABLE event_overrides')
        c.execute('PRAGMA user_version=7')
    db.init();db.init()
    with db.tx() as c:
        assert c.execute('PRAGMA user_version').fetchone()[0] == 21
        assert c.execute('SELECT count(*) FROM weather_homes').fetchone()[0] == 0
        assert c.execute('SELECT count(*) FROM weather_cache').fetchone()[0] == 0
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchone()
    assert state(p,eid,d)['status']=='original'


def test_occurrence_review_rejects_edit_restore_aba(clients):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())+timedelta(days=7)
    eid,body=series(p,uid,d)
    original=state(p,eid,d)
    edit(p,eid,d,title='Temporary edit')
    restore(p,eid,d)
    current=state(p,eid,d)
    assert current['event']==original['event']
    assert p.delete(path(eid,d),params={'revision':original['revision']}).status_code==409
    assert state(p,eid,d)==current
    assert cancel(p,eid,d)['status']=='cancelled'
    restore(p,eid,d)
    # A change on a different civil day does not invalidate this day's review.
    current=state(p,eid,d)
    edit(p,eid,d+timedelta(days=7),title='Other occurrence')
    assert state(p,eid,d)==current
    # A series edit followed by a revert invalidates all its occurrence reviews.
    for title in ('Temporary series edit',body['title']):
        assert p.put(f'/api/planner/series/{eid}',json={**body,'title':title}).status_code==200
    assert p.delete(path(eid,d),params={'revision':current['revision']}).status_code==409


def test_stay_profile_does_not_activate_invisible_home_event(clients):
    from test_spec_acceptance import home,rule
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())
    a,b=home(p,uid,'A'),home(p,uid,'B')
    # At the event start the child belongs to B; transfer to A occurs at noon.
    rule(p,uid,b,{'start':str(d)},'00:00','12:00',0)
    rule(p,uid,a,{'start':str(d)},'12:00','00:00',1)
    eid,_=series(p,uid,d,kind='stage',home_id=a,start_time='09:00',end_time='16:00',material=[])
    normal,_=make_task(p,[uid],title='Ordinary noon',due_time='13:00')
    profile,_=make_task(p,[uid],title='Stage profile',due_time='13:00')
    specific,_=make_task(p,[uid],title='Specific stage',due_time='13:00')
    assert p.put(f'/api/family/task-options/{profile}',json={'stay_kinds':['stage']}).status_code==200
    assert p.put(f'/api/family/task-options/{specific}',json={'stay_event_id':eid}).status_code==200
    assert p.put(f'/api/family/event-options/{eid}',json={'routine':'replace'}).status_code==200
    with child('Alex') as alex:
        assert not agenda(alex,uid,d,d)
        assert {x['task_id'] for x in items(alex)}=={normal}
        # An exception that moves the start into the correct home activates it.
        edit(p,eid,d,start_time='12:30')
        assert len(agenda(alex,uid,d,d))==1
        assert {x['task_id'] for x in items(alex)}=={profile,specific}
        restore(p,eid,d)
        assert not agenda(alex,uid,d,d)
        assert {x['task_id'] for x in items(alex)}=={normal}
