from test_app import clients,create_child,child,make_task,items
from kidontrack import db

def test_individual_reward_milestone_and_immutable_grant(clients):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey')
    alex=child('Alex');casey=child('Casey')
    b={'child_id':uid,'title':'My goal','reward':'Choose a family activity','start_day':db.today(),'target':1}
    r=p.post('/api/rewards',json=b);assert r.status_code==200,r.text
    id=r.json()['id'];path=f'/api/rewards/{id}'
    assert alex.post('/api/rewards',json=b).status_code==403
    assert casey.get('/api/rewards',params={'child_id':uid}).status_code==403
    assert casey.post(path+'/request').status_code==404
    assert alex.post(path+'/request').status_code==409
    assert p.post(path+'/grant').status_code==409
    make_task(p,[uid])
    o=items(alex)[0]
    assert alex.put(f"/api/occurrences/{o['id']}",json={'completed':True}).status_code==200
    assert alex.post(path+'/request').status_code==200
    assert p.post(path+'/grant').status_code==200
    assert p.post(path+'/grant').status_code==200
    assert alex.put(f"/api/occurrences/{o['id']}",json={'completed':False}).status_code==200
    goal=alex.get('/api/rewards',params={'child_id':uid}).json()[0]
    assert goal['achieved'] and goal['granted'] and goal['progress']==1
    assert p.put(path,json={**b,'target':2}).status_code==409
    assert p.delete(path).status_code==409

def test_shared_completion_credits_actual_child_only(clients):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey')
    alex=child('Alex');casey=child('Casey')
    for who in (uid,other):
        assert p.post('/api/rewards',json={'child_id':who,'title':'Goal','reward':'Choose a book','start_day':db.today(),'target':1}).status_code==200
    make_task(p,[uid,other],mode='shared')
    o=items(alex)[0]
    assert alex.put(f"/api/occurrences/{o['id']}",json={'completed':True}).status_code==200
    assert alex.get('/api/rewards',params={'child_id':uid}).json()[0]['progress']==1
    assert casey.get('/api/rewards',params={'child_id':other}).json()[0]['progress']==0
