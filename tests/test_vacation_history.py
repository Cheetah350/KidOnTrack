from datetime import date,timedelta,time
from kidontrack import db,planner
from test_app import clients,create_child,child
from test_holiday_review import fixture,pending

def test_linked_split_revised_after_holiday_acceptance(clients,monkeypatch):
    p=clients;uid,d,data,base,sync=fixture(p,monkeypatch)
    eid=p.get('/api/planner/series',params={'child_id':uid}).json()[0]['id']
    homes=[p.post('/api/planner/homes',json={'child_id':uid,'name':x}).json()['id'] for x in ('A','B')]
    transfer=planner.local(d+timedelta(days=2),time(12),db.TZ)
    body={'child_id':uid,'event_id':eid,'home_a':homes[0],'home_b':homes[1],'transfer':transfer.isoformat()}
    url='/api/family/vacation-split'
    first=p.post(url,json=body).json()
    assert p.post(url,json={**body,'confirm':True,'revision':first['revision']}).status_code==200
    before=p.get('/api/planner/custody',params={'child_id':uid}).json()
    data[0]['endDate']=str(d+timedelta(days=6));sync()
    change=pending(p,base)[0];path=base+'/changes/'+str(change['id'])
    prev=p.get(path+'/preview').json()
    assert p.post(path+'/accept',json={'revision':prev['revision']}).status_code==200
    assert p.get('/api/family/vacation-plans',params={'child_id':uid}).json()[0]['needs_review']
    proposed=p.post(url,json=body).json()
    assert len(proposed['replaces'])==2
    assert p.post(url,json={**body,'confirm':True,'revision':first['revision']}).status_code==409
    assert p.post(url,json={**body,'confirm':True,'revision':proposed['revision']}).status_code==200
    after=p.get('/api/planner/custody',params={'child_id':uid}).json()
    assert [r['id'] for r in before]==[r['id'] for r in after]
    assert after[1]['end_day_offset']==5
    assert not p.get('/api/family/vacation-plans',params={'child_id':uid}).json()[0]['needs_review']

def test_history_reconstructs_series_and_exceptions(clients):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())+timedelta(days=3)
    body={'child_id':uid,'title':'Training','repeat':{'start':str(d),'frequency':'weekly'},'start_time':'18:00','end_time':'19:00','end_day_offset':0}
    eid=p.post('/api/planner/series',json=body).json()['id']
    hist=f'/api/family/series-history/{eid}'
    original=p.get(hist).json()[0]['id']
    path=f'/api/planner/series/{eid}/occurrence/{d}'
    state=p.get(path).json()
    assert p.put(path,json={'event':{**state['event'],'title':'Exception'},'revision':state['revision']}).status_code==200
    latest=p.get(hist).json()[0]['id']
    assert p.get(f'{hist}/{original}').json()['exceptions']=={}
    assert p.get(f'{hist}/{latest}').json()['exceptions'][str(d)]['title']=='Exception'
    state=p.get(path).json()
    assert p.delete(path,params={'revision':state['revision']}).status_code==200
    revision=p.get(hist).json()[0]['id']
    assert p.get(f'{hist}/{revision}').json()['exceptions'][str(d)] is None
    assert child('Alex').get(hist).status_code==403
