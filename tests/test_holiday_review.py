import json
from datetime import date,time,timedelta
from kidontrack import db,planner
from test_app import clients,create_child

def fixture(p,monkeypatch):
    uid=create_child(p,'Alex')
    first=date.fromisoformat(db.today())+timedelta(days=15)
    data=[{'id':'one','startDate':str(first),'endDate':str(first+timedelta(days=4)),
           'name':[{'language':'EN','text':'Winter break'}]},
          {'id':'two','startDate':str(first+timedelta(days=25)),'endDate':str(first+timedelta(days=27)),
           'name':[{'language':'EN','text':'Other break'}]}]
    monkeypatch.setattr(planner,'fetch_holidays',lambda *args:data)
    q={'child_id':uid,'country':'BE','group':'BE-FR','first':str(first-timedelta(days=1)),
       'last':str(first+timedelta(days=40))}
    profile=p.put('/api/family/school-profile',json=q).json()['id']
    base=f'/api/family/school-profile/{profile}'
    def sync():
        r=p.post(base+'/sync?force=true')
        assert r.status_code==200 and r.json()['error'] is None,r.text
    sync()
    return uid,first,data,base,sync

def pending(p,base):
    return [x for x in p.get(base+'/changes').json() if x['ack']==0]

def test_holiday_revision_requires_confirmation_and_preserves_custody(clients,monkeypatch):
    p=clients;uid,first,data,base,sync=fixture(p,monkeypatch)
    h=p.post('/api/planner/homes',json={'child_id':uid,'name':'A'}).json()['id']
    body={'child_id':uid,'home_id':h,'repeat':{'start':str(first)},'end_day_offset':5,'priority':10}
    assert p.post('/api/planner/custody',json=body).status_code==200
    before=p.get('/api/planner/custody',params={'child_id':uid}).json()
    data[0]['endDate']=str(first+timedelta(days=6));sync()
    change=pending(p,base)[0]
    endpoint=base+'/changes/'+str(change['id'])
    preview=p.get(endpoint+'/preview')
    assert preview.status_code==200,preview.text
    result=preview.json()
    assert result['new']['end_day_offset']==7 and result['affected_custody']
    assert p.get('/api/planner/series',params={'child_id':uid}).json()[0]['end_day_offset']==5
    assert p.post(endpoint+'/accept',json={'revision':'0'*64}).status_code==409
    r=p.post(endpoint+'/accept',json={'revision':result['revision']})
    assert r.status_code==200,r.text
    assert r.json()['custody_review_required']
    assert p.get('/api/planner/custody',params={'child_id':uid}).json()==before
    assert p.get('/api/planner/series',params={'child_id':uid}).json()[0]['end_day_offset']==7
    sync();assert not pending(p,base)

def test_stale_holiday_observation_cannot_be_applied(clients,monkeypatch):
    p=clients;uid,first,data,base,sync=fixture(p,monkeypatch)
    data[0]['endDate']=str(first+timedelta(days=5));sync()
    old=pending(p,base)[0]
    endpoint=base+'/changes/'+str(old['id'])
    revision=p.get(endpoint+'/preview').json()['revision']
    data[0]['endDate']=str(first+timedelta(days=8));sync()
    assert p.post(endpoint+'/accept',json={'revision':revision}).status_code==409
    assert len(pending(p,base))==1

def test_missing_holiday_requires_explicit_archive_and_can_reappear(clients,monkeypatch):
    p=clients;uid,first,data,base,sync=fixture(p,monkeypatch)
    removed=data.pop(0);sync()
    change=pending(p,base)[0];endpoint=base+'/changes/'+str(change['id'])
    preview=p.get(endpoint+'/preview').json();assert preview['new'] is None
    assert len(p.get('/api/planner/series',params={'child_id':uid}).json())==2
    assert p.post(endpoint+'/accept',json={'revision':preview['revision']}).status_code==200
    assert len(p.get('/api/planner/series',params={'child_id':uid}).json())==1
    data.append(removed);sync()
    change=pending(p,base)[0];endpoint=base+'/changes/'+str(change['id'])
    preview=p.get(endpoint+'/preview').json()
    assert p.post(endpoint+'/accept',json={'revision':preview['revision']}).status_code==200
    assert len(p.get('/api/planner/series',params={'child_id':uid}).json())==2


def test_vacation_preview_binds_provider_review_and_unrelated_changes(clients,monkeypatch):
    p=clients;uid,first,data,base,sync=fixture(p,monkeypatch)
    homes=[p.post('/api/planner/homes',json={'child_id':uid,'name':name}).json()['id'] for name in ('Home A','Home B')]
    eid=next(e['id'] for e in p.get('/api/planner/series',params={'child_id':uid}).json() if e['title']=='Winter break')
    transfer=planner.local(first+timedelta(days=2),time(12),db.TZ)
    single={'child_id':uid,'event_id':eid,'home_a':homes[0],'home_b':homes[1],'transfer':transfer.isoformat()}
    annual={'child_id':uid,'event_ids':[eid],'home_a':homes[0],'home_b':homes[1],'transfer_day':2,
            'transfer_time':'12:00','reference_year':first.year,'save_policy':True}
    paths=[('/api/family/vacation-split',single),('/api/family/vacation-annual-review',annual)]
    def previews():
        results=[]
        for path,body in paths:
            r=p.post(path,json=body);assert r.status_code==200,r.text
            results.append(r.json()['revision'])
        return results
    old=previews()
    sync();assert previews()==old
    data[1]['endDate']=str(first+timedelta(days=28));sync()
    assert previews()==old # another holiday does not invalidate this review
    data[0]['endDate']=str(first+timedelta(days=6));sync()
    def rejected(revisions):
        for (path,body),revision in zip(paths,revisions):
            assert p.post(path,json={**body,'confirm':True,'revision':revision}).status_code==409
        assert not p.get('/api/planner/custody',params={'child_id':uid}).json()
    rejected(old)
    for path,body in paths:
        r=p.post(path,json=body)
        assert r.status_code==409 and r.json()['detail']=='Provider holiday requires source review'
    change=next(x for x in pending(p,base) if json.loads(x['detail'])['external_id']=='one')
    endpoint=base+'/changes/'+str(change['id'])
    # Explicitly keep the accepted dates; an older review is still invalid.
    assert p.put(endpoint).status_code==200
    rejected(old)
    assert previews()!=old
    data[0]['endDate']=str(first+timedelta(days=7));sync()
    change=next(x for x in pending(p,base) if json.loads(x['detail'])['external_id']=='one')
    endpoint=base+'/changes/'+str(change['id'])
    revision=p.get(endpoint+'/preview').json()['revision']
    assert p.post(endpoint+'/accept',json={'revision':revision}).status_code==200
    rejected(old)
    fresh=previews()
    path,body=paths[1]
    r=p.post(path,json={**body,'confirm':True,'revision':fresh[1]})
    assert r.status_code==200 and r.json()['changed'],r.text
    assert len(p.get('/api/planner/custody',params={'child_id':uid}).json())==2
