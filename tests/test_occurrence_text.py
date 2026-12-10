"""A17: date-specific manual variants and historical presentation."""
from datetime import date, timedelta

from kidontrack import db
from test_app import clients, create_child
from test_occurrence_edits import series, state, agenda, edit, cancel, restore
from test_offline_window import pair, window, replay


def change(p,path,lang,text):
    previous=p.get(path)
    assert previous.status_code==200,previous.text
    result=p.put(path+'/'+lang,json={'revision':previous.json()['revision'],'text':text})
    assert result.status_code==200,result.text
    return result.json()


def test_occurrence_text_is_scoped_and_does_not_change_grants(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');peer=create_child(p,'Casey');d=date.fromisoformat(db.today())
    eid,_=series(p,uid,d,title='Training',travel=10,preparation=5)
    day2=d+timedelta(days=7)
    edit(p,eid,d,title='Special training')
    edit(p,eid,day2,title='Special training')
    root=f'/api/family/free-text/event/{eid}'
    path=f'/api/family/free-text/occurrence/{eid}/{d}'
    change(p,root,'nl','Training NL')
    device=pair(p,uid,monkeypatch)
    old=next(e for e in window(device)['events'] if e['id']==eid and e['day']==str(d))
    original=state(p,eid,d)
    first=p.get(path).json()
    updated=change(p,path,'nl','Special NL')
    assert state(p,eid,d)==original
    assert p.put(path+'/fr',json={'revision':first['revision'],'text':'Stale'}).status_code==409
    rows=agenda(device,uid,d,day2)
    assert rows[0]['title']=='Special training' and rows[0]['text_variants']=={'nl':'Special NL'}
    assert 'text_variants' not in rows[1]
    fresh=next(e for e in window(device)['events'] if e['id']==eid and e['day']==str(d))
    assert fresh['text_variants']==rows[0]['text_variants']
    assert replay(device,old['readiness'][0]['grant'],'occ-text-ready-001')=='applied'
    # pair() enables Secure cookies; authenticate the other child over HTTPS too.
    with pair(p,peer,monkeypatch) as sibling:
        identity=sibling.get('/api/me')
        assert identity.status_code==200 and identity.json()['user']['id']==peer
        assert sibling.get(path).status_code==403
        assert sibling.get('/api/planner/agenda',params={'child_id':uid,'first':str(d),'last':str(d)}).status_code==403
    assert device.put(path+'/nl',json={'revision':updated['revision'],'text':'Denied'}).status_code==403
    edit(p,eid,d,title='Different source')
    assert 'text_variants' not in agenda(p,uid,d,d)[0]
    edit(p,eid,d,title='Special training')
    assert p.put(path+'/nl',json={'revision':updated['revision'],'text':'Stale after ABA'}).status_code==409
    assert agenda(p,uid,d,d)[0]['text_variants']=={'nl':'Special NL'}
    cancel(p,eid,d)
    assert p.get(path).status_code==409
    restore(p,eid,d)
    assert p.get(path).status_code==409
    assert agenda(p,uid,d,d)[0]['text_variants']=={'nl':'Training NL'}


def test_presentation_history_retains_exact_prior_variants(clients):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())
    eid,_=series(p,uid,d,title='Training')
    root=f'/api/family/free-text/event/{eid}'
    path=f'/api/family/free-text/occurrence/{eid}/{d}'
    history=f'/api/family/series-history/{eid}'
    change(p,root,'nl','Training NL')
    edit(p,eid,d,title='Special training')
    change(p,path,'nl','First NL')
    def checkpoint():
        return p.get(history+'?presentation=true').json()[0]
    def snapshot(row):
        response=p.get(history+'/'+str(row['id']),params={'presentation_revision':row['presentation_revision']})
        assert response.status_code==200,response.text
        return response.json()
    first=checkpoint()
    assert first['action']=='manual_text' and first['day']==str(d)
    change(p,path,'nl','Second NL')
    second=checkpoint()
    assert second['id']==first['id'] and second['presentation_revision']!=first['presentation_revision']
    assert snapshot(first)['exceptions'][str(d)]['text_variants']=={'nl':'First NL'}
    assert snapshot(second)['exceptions'][str(d)]['text_variants']=={'nl':'Second NL'}
    change(p,path,'nl','')
    assert 'text_variants' not in snapshot(checkpoint())['exceptions'][str(d)]
    restore(p,eid,d)
    assert snapshot(checkpoint())['exceptions']=={}
    assert snapshot(first)['series']['text_variants']=={'nl':'Training NL'}
    assert snapshot(first)['exceptions'][str(d)]['text_variants']=={'nl':'First NL'}
    other,_=series(p,uid,d,title='Other')
    foreign=f'/api/family/series-history/{other}?presentation=true'
    row=p.get(foreign).json()[0]
    assert p.get(history+'/'+str(first['id']),params={'presentation_revision':row['presentation_revision']}).status_code==404

def test_same_title_occurrence_variant_overrides_and_falls_back(clients):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())
    eid,_=series(p,uid,d,title='Training')
    root=f'/api/family/free-text/event/{eid}'
    path=f'/api/family/free-text/occurrence/{eid}/{d}'
    change(p,root,'nl','Series NL')
    change(p,root,'fr','Series FR')
    edit(p,eid,d,start_time='19:00',end_time='20:00')
    change(p,path,'nl','Date NL')
    assert agenda(p,uid,d,d)[0]['text_variants']=={'nl':'Date NL','fr':'Series FR'}
    change(p,path,'nl','')
    assert agenda(p,uid,d,d)[0]['text_variants']=={'nl':'Series NL','fr':'Series FR'}


def test_presentation_history_pages_over_same_series_revision(clients):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())
    eid,_=series(p,uid,d,title='Training')
    root=f'/api/family/free-text/event/{eid}'
    history=f'/api/family/series-history/{eid}'
    for i in range(102):
        change(p,root,'nl',f'Training {i:03d}')
    first=p.get(history,params={'presentation':True}).json()
    assert len(first)==100 and all(r['presentation_revision'] is not None for r in first)
    second=p.get(history,params={'presentation':True,'before':first[-1]['presentation_revision']}).json()
    rows=first+second
    manual=[r for r in rows if r['action']=='manual_text']
    assert len(manual)==102
    assert len({(r['id'],r['presentation_revision']) for r in rows})==len(rows)
    assert len({r['id'] for r in manual})==1
    assert all(r['presentation_revision'] is not None for r in manual)
    oldest=manual[-1]
    result=p.get(history+'/'+str(oldest['id']),params={'presentation_revision':oldest['presentation_revision']})
    assert result.status_code==200 and result.json()['series']['text_variants']=={'nl':'Training 000'}
    assert p.get(history,params={'presentation':True,'before':1,'before_series':1}).status_code==422
    assert p.get(history,params={'before_series':1}).status_code==422
    assert p.get(history,params={'presentation':True,'before':0}).status_code==422
    # The unqualified cursor keeps its existing operational history semantics.
    assert all('presentation_revision' not in r for r in p.get(history,params={'before':first[-1]['id']}).json())
