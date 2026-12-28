from kidontrack import db
from test_app import clients, create_child, make_task, items


def test_standard_routine_identity_and_explicit_custom_name(clients):
    p=clients
    defaults=p.get('/api/routines').json()
    assert [r['system_key'] for r in defaults]==['morning','after_school','evening']
    uid=create_child(p,'Alex')
    make_task(p,[uid])
    before=items(p)[0]
    assert before['routine_system_key']=='morning'
    rid=defaults[0]['id']
    data={'name':'Matin','start_time':'07:30','position':10,'active':True}
    assert p.put('/api/routines/'+str(rid),json=data).status_code==200
    assert p.get('/api/routines').json()[0]['system_key']=='morning'
    assert p.put('/api/occurrences/'+str(before['id']),json={'completed':True}).status_code==200
    assert p.put('/api/routines/'+str(rid),json={**data,'system_key':None}).status_code==200
    assert p.get('/api/routines').json()[0]['system_key'] is None
    assert items(p)[0]['routine_system_key']=='morning'
    custom=p.post('/api/routines',json={'name':'Matin','position':40})
    assert custom.status_code==200,custom.text
    db.init()
    assert next(r for r in p.get('/api/routines').json() if r['id']==custom.json()['id'])['system_key'] is None
    assert p.put('/api/routines/'+str(custom.json()['id']),json={'name':'Morning','position':40,'system_key':'morning'}).status_code==200
    assert next(r for r in p.get('/api/routines').json() if r['id']==custom.json()['id'])['system_key']=='morning'


def test_offline_routines_disambiguate_identical_tasks_without_deadlines(clients, monkeypatch):
    from test_offline_window import pair, window
    uid = create_child(clients, 'Alex')
    custom = 'Club <A> & musique'
    response = clients.post('/api/routines', json={'name': custom, 'position': 40})
    assert response.status_code == 200
    for routine in clients.get('/api/routines').json():
        make_task(clients, [uid], routine_id=routine['id'], title='Même titre', due_time=None)
    saved = window(pair(clients, uid, monkeypatch))
    today = [item for item in saved['tasks'] if item['day'] == saved['first']]
    assert len({item['id'] for item in today}) == 4
    assert {item['title'] for item in today} == {'Même titre'}
    assert {item['due_time'] for item in today} == {None}
    assert [item.get('routine_system_key', item.get('routine_name')) for item in today] == [
        'morning', 'after_school', 'evening', custom]
