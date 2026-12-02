import base64
from datetime import date,timedelta
from kidontrack import db,manual_holidays as mh
from test_app import clients,create_child,child

def periods(offset=10):
    a=date.fromisoformat(db.today())+timedelta(days=offset)
    return {'title':'Teacher training','first':str(a),'last':str(a+timedelta(days=2)),'kind':'holiday'}

def test_manual_preview_multi_child_duplicates_edit_archive(clients):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey')
    base='/api/school/manual';body={'child_ids':[uid,other],'periods':[periods()]}
    r=p.post(base+'/preview',json=body);assert r.status_code==200,r.text;v=r.json()
    assert len(v['rows'])==2 and all(x['status']=='new' for x in v['rows'])
    assert not p.get(base,params={'child_id':uid}).json()
    r=p.post(base+'/apply',json={**body,'revision':v['revision']});assert r.json()=={'inserted':2,'skipped':0},r.text
    assert p.post(base+'/apply',json={**body,'revision':v['revision']}).status_code==409
    v=p.post(base+'/preview',json=body).json()
    assert p.post(base+'/apply',json={**body,'revision':v['revision']}).json()['skipped']==2
    row=p.get(base,params={'child_id':uid}).json()[0]
    assert row['last']==periods()['last'] and row['editable']
    changed={**periods(),'title':'Revised closure'}
    r=p.put(base+'/'+str(row['id']),json={'period':changed,'revision':row['revision']});assert r.status_code==200,r.text
    assert p.delete(base+'/'+str(row['id']),params={'revision':row['revision']}).status_code==409
    current=p.get(base,params={'child_id':uid}).json()[0]
    assert p.delete(base+'/'+str(row['id']),params={'revision':current['revision']}).status_code==200
    assert not p.get(base,params={'child_id':uid}).json()
    assert p.get(base,params={'child_id':other}).json()[0]['title']=='Teacher training'
    assert child('Alex').get(base,params={'child_id':uid}).status_code==403

def test_manual_overlap_requires_confirmation_and_school_suppression(clients):
    p=clients;uid=create_child(p,'Alex');base='/api/school/manual'
    a=periods();b=periods(11);data={'child_ids':[uid],'periods':[a,b]}
    r=p.post(base+'/preview',json=data);assert r.status_code==200,r.text
    v=r.json();assert [x['status'] for x in v['rows']]==['new','overlap']
    assert p.post(base+'/apply',json={**data,'revision':v['revision']}).status_code==409
    assert p.post(base+'/apply',json={**data,'revision':v['revision'],'allow_overlap':True}).status_code==200
    r=p.post('/api/planner/series',json={'child_id':uid,'title':'School','kind':'school','repeat':{'start':a['first']},'start_time':'09:00','end_time':'10:00','end_day_offset':0})
    assert r.status_code==200,r.text
    agenda=p.get('/api/planner/agenda',params={'child_id':uid,'first':a['first'],'last':a['first']}).json()
    assert all(x['kind']!='school' for x in agenda['events'])
    eid=r.json()['id']
    assert p.put('/api/family/event-options/'+str(eid),json={'school_during_holidays':True}).status_code==200
    agenda=p.get('/api/planner/agenda',params={'child_id':uid,'first':a['first'],'last':a['first']}).json()
    assert any(x['kind']=='school' for x in agenda['events'])

def test_manual_ics_and_published_flanders(clients):
    p=clients;uid=create_child(p,'Alex');base='/api/school/manual'
    ics=b'BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:one\nSUMMARY:Vacances de test\nDTSTART;VALUE=DATE:20261221\nDTEND;VALUE=DATE:20270104\nEND:VEVENT\nEND:VCALENDAR'
    b={'child_ids':[uid],'source':'fwb_ics','content':base64.b64encode(ics).decode()}
    r=p.post(base+'/file',json=b);assert r.status_code==200,r.text
    assert r.json()['periods'][0]['last']=='2027-01-03'
    r=p.post(base+'/file',json={**b,'source':'ics','content':base64.b64encode(ics.replace(b'20261221',b'20261221T090000')).decode()})
    assert r.status_code==400
    r=p.post(base+'/file',json={'child_ids':[uid],'source':'flanders_published'});assert r.status_code==200,r.text
    assert len(r.json()['periods'])==36
    assert r.json()['periods'][-1]['last']=='2030-08-31'


def test_published_fwb_pdf_boundaries_and_idempotence(clients):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey')
    base='/api/school/manual'
    body={'child_ids':[uid,other],'source':'fwb_published'}
    r=p.post(base+'/file',json=body);assert r.status_code==200,r.text
    v=r.json();periods=v['periods']
    assert len(periods)==32 and len(v['rows'])==64
    intervals=[(date.fromisoformat(x['first']),date.fromisoformat(x['last'])) for x in periods]
    assert all(a<=b for a,b in intervals)
    assert all(b<c for (_,b),(c,_) in zip(intervals,intervals[1:]))
    def closed(day):
        d=date.fromisoformat(day)
        return any(a<=d<=b for a,b in intervals)
    for day in ('2026-11-01','2026-11-02','2027-01-03','2027-02-09','2027-03-07','2027-05-09','2027-07-03','2027-08-29','2028-02-29','2028-07-08','2028-08-27','2029-02-13','2029-07-07','2029-07-31'):
        assert closed(day),day
    for day in ('2026-08-24','2027-01-04','2027-07-02','2027-08-30','2028-07-07','2028-08-28','2029-07-06','2029-08-01'):
        assert not closed(day),day
    payload={k:v[k] for k in ('child_ids','periods','timezone','source','revision')}
    assert p.post(base+'/apply',json=payload).json()=={'inserted':64,'skipped':0}
    assert p.post(base+'/apply',json=payload).status_code==409
    v=p.post(base+'/file',json=body).json()
    assert all(row['status']=='duplicate' for row in v['rows'])
    assert {row['source'] for row in p.get(base,params={'child_id':uid}).json()}=={'fwb_published'}
    assert child('Alex').post(base+'/file',json=body).status_code==403
