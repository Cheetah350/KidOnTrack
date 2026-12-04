from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from kidontrack import app as module, db
from test_app import clients, create_child, child, make_task
from test_offline_window import pair, window

BASE='/api/offline/v1'


def test_parent_cache_and_self_pairing(clients,monkeypatch):
    p=clients
    uid=create_child(p,'Alex')
    make_task(p,[uid],title='Daily task')
    ordinary=p.post(BASE+'/parent-window')
    assert ordinary.status_code==200,ordinary.text
    data=ordinary.json()
    assert data['role']=='parent' and len(data['tasks'])==30
    assert {x['title'] for x in data['tasks']}=={'Daily task'}
    assert 'password_hash' not in str(data) and 'token_hash' not in str(data)
    assert datetime.fromisoformat(data['expires_at'])-datetime.now(timezone.utc)<timedelta(days=2)
    assert child('Alex').post(BASE+'/parent-window').status_code==403
    monkeypatch.setattr(module,'SECURE',True)
    monkeypatch.setenv('MYROUTINE_ORIGIN','https://testserver')
    assert p.post('/api/pairing/self',json={'password':'wrong-password'}).status_code==403
    invite=p.post('/api/pairing/self',json={'password':'parent-secret-123'})
    assert invite.status_code==200,invite.text
    device=TestClient(module.app,base_url='https://testserver',headers={'X-KidOnTrack':'1'})
    redeemed=device.post('/api/pairing/redeem',json={'token':invite.json()['token']})
    assert redeemed.status_code==200,redeemed.text
    assert redeemed.json()['user']['role']=='parent'
    assert device.post('/api/pairing/redeem',json={'token':invite.json()['token']}).status_code==400
    fresh=device.post(BASE+'/parent-window').json()
    assert datetime.fromisoformat(fresh['expires_at'])-datetime.now(timezone.utc)>timedelta(days=29)


def test_device_request_ack_and_newer_request(clients,monkeypatch):
    p=clients
    uid=create_child(p,'Alex')
    d=pair(p,uid,monkeypatch)
    assert d.post(BASE+'/request').status_code==403
    assert p.post(BASE+'/request').status_code==200
    requested=d.get(BASE+'/status').json()['request_id']
    assert requested
    delivery=window(d)
    assert delivery['request_id']==requested
    assert p.post(BASE+'/request').status_code==200
    newer=d.get(BASE+'/status').json()['request_id']
    assert newer!=requested
    assert d.post(BASE+'/ack',json={k:delivery[k] for k in ('delivery_nonce','request_id')}).status_code==200
    assert d.get(BASE+'/status').json()['request_id']==newer
    delivery=window(d)
    assert d.post(BASE+'/ack',json={k:delivery[k] for k in ('delivery_nonce','request_id')}).status_code==200
    assert d.get(BASE+'/status').json()['request_id'] is None
    own=next(x for x in d.get('/api/devices').json() if x['current'])
    assert own['synced_at'] and not own['sync_pending']
    assert p.delete('/api/devices/'+own['device_id']).status_code==200
    assert d.get(BASE+'/status').status_code==401


def test_offline_material_is_scoped_and_conflicts_are_detected(clients,monkeypatch):
    p=clients
    uid=create_child(p,'Alex')
    event=p.post('/api/planner/series',json={'child_id':uid,'kind':'school','title':'Algebra',
        'repeat':{'start':db.today()},'start_time':'09:00','end_time':'10:00','material':['Calculator']})
    assert event.status_code==200,event.text
    d=pair(p,uid,monkeypatch)
    other=pair(p,uid,monkeypatch)
    e=next(x for x in window(d)['events'] if x['title']=='Algebra')
    grant=e['material'][0]['grant']
    op={'id':'offline-pack-operation-01','grant':grant,'checked':True}
    missing=d.post(BASE+'/replay',json={'ops':[{'id':op['id'],'grant':grant}]})
    assert missing.status_code==200 and missing.json()[0]['status']=='upgrade_required'
    assert other.post(BASE+'/replay',json={'ops':[op]}).json()[0]['status']=='conflict'
    assert d.post(BASE+'/replay',json={'ops':[op]}).json()[0]['status']=='applied'
    assert d.post(BASE+'/replay',json={'ops':[op]}).json()[0]['status']=='applied'
    assert d.post(BASE+'/replay',json={'ops':[{**op,'id':'offline-pack-operation-02','checked':False}]}).json()[0]['status']=='conflict'
    fresh=next(x for x in window(d)['events'] if x['title']=='Algebra')
    assert fresh['material'][0]['checked'] is True


def test_administrative_change_flags_devices_without_ack_loop(clients,monkeypatch):
    p=clients
    uid=create_child(p,'Alex')
    device=pair(p,uid,monkeypatch)
    assert device.get(BASE+'/status').json()['request_id'] is None
    make_task(p,[uid],title='New task after pairing')
    status=device.get(BASE+'/status').json()
    assert status['request_id']
    delivery=window(device)
    assert delivery['request_id']==status['request_id']
    response=device.post(BASE+'/ack',json={k:delivery[k] for k in ('delivery_nonce','request_id')})
    assert response.status_code==200
    assert device.get(BASE+'/status').json()['request_id'] is None


def test_offline_replay_flags_other_devices_only_once(clients,monkeypatch):
    from test_app import create_child,make_task
    from test_offline_window import pair,window,replay
    p=clients;uid=create_child(p,'Alex');make_task(p,[uid])
    first=pair(p,uid,monkeypatch);second=pair(p,uid,monkeypatch)
    a=window(first);b=window(second)
    for client,w in ((first,a),(second,b)):
        assert client.post('/api/offline/v1/ack',json={
            'delivery_nonce':w['delivery_nonce'],'request_id':w['request_id']}).status_code==200
    token=a['tasks'][0]['grant']
    assert replay(first,token,'notify-other-001')=='applied'
    request=second.get('/api/offline/v1/status').json()['request_id']
    assert request and first.get('/api/offline/v1/status').json()['request_id'] is None
    assert replay(first,token,'notify-other-001')=='applied'
    assert second.get('/api/offline/v1/status').json()['request_id']==request


def test_family_preview_does_not_invalidate_paired_devices(clients,monkeypatch):
    from datetime import date
    p=clients
    uid=create_child(p,'Alex')
    tomorrow=(date.fromisoformat(db.today())+timedelta(days=1)).isoformat()
    event=p.post('/api/planner/series',json={'child_id':uid,'title':'Trip','kind':'camp',
        'repeat':{'start':tomorrow},'start_time':'18:00','end_time':'19:00'}).json()['id']
    template=p.post('/api/family/packing-templates',json={'name':'Trip','items':['Bottle']}).json()['id']
    home=p.post('/api/planner/homes',json={'child_id':uid,'name':'Home'}).json()['id']
    rule=p.post('/api/planner/custody',json={'child_id':uid,'home_id':home,'repeat':{'start':tomorrow}}).json()['id']
    device=pair(p,uid,monkeypatch)
    def pending():
        return device.get(BASE+'/status').json()['request_id']
    assert pending() is None
    path=f'/api/family/packing-templates/{template}/batch'
    preview=p.post(path,json={'event_ids':[event]})
    assert preview.status_code==200,preview.text
    assert pending() is None
    current=p.get(f'/api/family/custody/{rule}/revision').json()
    reviewed=p.post(f'/api/family/custody/{rule}/review',json=current)
    assert reviewed.status_code==200,reviewed.text
    assert pending() is None
    assert p.post(path,json={'event_ids':[event],'confirm':True,'revision':preview.json()['revision']}).status_code==200
    requested=pending()
    assert requested
    delivery=window(device)
    assert device.post(BASE+'/ack',json={k:delivery[k] for k in ('delivery_nonce','request_id')}).status_code==200
    assert pending() is None
    preview=p.post(path,json={'event_ids':[event]}).json()
    assert not preview['changed']
    result=p.post(path,json={'event_ids':[event],'confirm':True,'revision':preview['revision']})
    assert result.status_code==200 and not result.json()['changed']
    assert pending() is None


def test_online_child_changes_refresh_other_devices_and_parent(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');make_task(p,[uid])
    first=pair(p,uid,monkeypatch);second=pair(p,uid,monkeypatch)
    def pending(client):
        return client.get(BASE+'/status').json()['request_id']
    def settle(client,w):
        assert client.post(BASE+'/ack',json={
            'delivery_nonce':w['delivery_nonce'],'request_id':w['request_id']}).status_code==200
        assert pending(client) is None
    a=window(first);settle(first,a)
    settle(second,window(second))
    parent_window=p.post(BASE+'/parent-window')
    assert parent_window.status_code==200,parent_window.text
    settle(p,parent_window.json())
    oid=a['tasks'][0]['id']
    response=first.put('/api/occurrences/'+str(oid),json={'completed':True})
    assert response.status_code==200,response.text
    assert pending(first) and pending(second) and pending(p)
    refreshed=window(second)
    assert next(t for t in refreshed['tasks'] if t['id']==oid)['completed_at']
    settle(second,refreshed)
    # Snapshot acknowledgements and read-only routes must not invalidate again.
    assert first.get('/api/occurrences').status_code==200
    assert pending(second) is None
    response=first.put('/api/occurrences/'+str(oid),json={'completed':False})
    assert response.status_code==200,response.text
    assert pending(second)
    refreshed=window(second)
    assert not next(t for t in refreshed['tasks'] if t['id']==oid)['completed_at']
    settle(second,refreshed)
    assert first.put('/api/occurrences/999999',json={'completed':True}).status_code==404
    assert pending(second) is None

