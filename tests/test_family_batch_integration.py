"""Integration acceptance for multi-child packing, overlay and guarded custody."""
from datetime import date,timedelta

from kidontrack import db
from test_app import clients, create_child, child


def test_packing_batch_and_overlay_real_permissions(clients):
    p=clients
    a=create_child(p,'Alex');b=create_child(p,'Casey');s=child('Alex')
    tomorrow=(date.fromisoformat(db.today())+timedelta(days=1)).isoformat()
    ids=[]
    for uid in (a,b):
        event={'child_id':uid,'title':'Camp','kind':'camp','repeat':{'start':tomorrow},
               'start_time':'18:00','end_time':'19:00','end_day_offset':0,'material':['Bottle']}
        result=p.post('/api/planner/series',json=event)
        assert result.status_code==200,result.text
        ids.append(result.json()['id'])
    assert s.put('/api/planner/packing/'+str(ids[0]),json={'day':tomorrow,'item':'Bottle','checked':True}).status_code==200
    template=p.post('/api/family/packing-templates',json={'name':'Camp','items':['Bottle','Shoes']})
    assert template.status_code==200,template.text
    target='/api/family/packing-targets'
    assert s.get(target).status_code==403
    response=p.get(target)
    assert response.status_code==200,response.text
    assert {x['event_id'] for x in response.json()}==set(ids)
    path='/api/family/packing-templates/'+str(template.json()['id'])+'/batch'
    assert s.post(path,json={'event_ids':ids}).status_code==403
    preview=p.post(path,json={'event_ids':ids})
    assert preview.status_code==200,preview.text
    assert not preview.json()['confirmed'] and not preview.json()['changed']
    assert all(x['added']==['Shoes'] for x in preview.json()['targets'])
    body={'event_ids':ids,'confirm':True,'revision':preview.json()['revision']}
    response=p.post(path,json=body)
    assert response.status_code==200,response.text
    assert p.post(path,json=body).status_code==409
    params={'child_id':a,'first':tomorrow,'last':tomorrow}
    agenda=s.get('/api/planner/agenda',params=params).json()
    material=next(x['material'] for x in agenda['events'] if x['id']==ids[0])
    assert material==[{'name':'Bottle','checked':True},{'name':'Shoes','checked':False}]
    overlay='/api/family/agenda-overlay'
    query={'first':tomorrow,'last':tomorrow,'child_ids':f'{a},{b}'}
    assert s.get(overlay,params=query).status_code==403
    result=p.get(overlay,params=query)
    assert result.status_code==200,result.text
    assert {x['child_id'] for x in result.json()}=={a,b}
    assert all('material' not in e for row in result.json() for e in row['events'])
    assert all(row['family_timezone']==db.TZ.key for row in result.json())
    assert all(e['start_home']=={'status':'unassigned','home_id':None} for row in result.json() for e in row['events'])
    assert p.get(overlay,params={**query,'child_ids':f'{a},{a}'}).status_code==422
    assert p.get(overlay,params={**query,'child_ids':a}).json()[0]['child_id']==a


def test_custody_review_and_copy_real_engine(clients):
    p=clients
    a=create_child(p,'Alex');b=create_child(p,'Casey');d=create_child(p,'Taylor')
    tomorrow=(date.fromisoformat(db.today())+timedelta(days=1)).isoformat()
    homes=[]
    for uid in (a,a,b,d):
        result=p.post('/api/planner/homes',json={'child_id':uid,'name':'Home'})
        assert result.status_code==200,result.text
        homes.append(result.json()['id'])
    source=p.post('/api/planner/custody',json={'child_id':a,'home_id':homes[0],'repeat':{'start':tomorrow}})
    assert source.status_code==200,source.text
    path='/api/family/custody/'+str(source.json()['id'])
    current=p.get(path+'/revision').json()
    body={'revision':current['revision'],'rule':{**current['rule'],'home_id':homes[1]}}
    assert child('Alex').post(path+'/review',json=body).status_code==403
    preview=p.post(path+'/review',json=body)
    assert preview.status_code==200,preview.text
    assert p.get(path+'/revision').json()==current
    assert any(x['home_id']==homes[1] for x in preview.json()['reports'][0]['segments'] if x['status']=='assigned')
    applied=p.post(path+'/review',json={**body,'confirm':True,'review':preview.json()['review']})
    assert applied.status_code==200,applied.text
    assert p.post(path+'/review',json={**body,'confirm':True,'review':preview.json()['review']}).status_code==409
    current=p.get(path+'/revision').json()
    targets=[{'child_id':uid,'home_id':home,'start':tomorrow} for uid,home in [(b,homes[2]),(d,homes[3])]]
    copy={'revision':current['revision'],'targets':targets}
    preview=p.post(path+'/copy',json=copy)
    assert preview.status_code==200,preview.text
    assert p.get('/api/planner/custody',params={'child_id':b}).json()==[]
    assert p.post(path+'/copy',json={**copy,'confirm':True,'review':'0'*64}).status_code==409
    result=p.post(path+'/copy',json={**copy,'confirm':True,'review':preview.json()['review']})
    assert result.status_code==200,result.text
    assert len(result.json()['ids'])==2
    assert p.get(path+'/revision').json()==current
    for uid,home in [(b,homes[2]),(d,homes[3])]:
        assert p.get('/api/planner/custody',params={'child_id':uid}).json()[0]['home_id']==home



def test_family_overlay_effective_home_is_child_specific(clients):
    p=clients
    a=create_child(p,'Alex');b=create_child(p,'Casey')
    tomorrow=(date.fromisoformat(db.today())+timedelta(days=1)).isoformat()
    homes=[]
    for uid in (a,b):
        response=p.post('/api/planner/homes',json={'child_id':uid,'name':'Same name'})
        assert response.status_code==200,response.text
        home=response.json()['id'];homes.append(home)
        response=p.post('/api/planner/custody',json={'child_id':uid,'home_id':home,'repeat':{'start':tomorrow}})
        assert response.status_code==200,response.text
        response=p.post('/api/planner/series',json={'child_id':uid,'title':'Activity','repeat':{'start':tomorrow},
                 'start_time':'18:00','end_time':'19:00','end_day_offset':0})
        assert response.status_code==200,response.text
    result=p.get('/api/family/agenda-overlay',params={'first':tomorrow,'last':tomorrow,'child_ids':f'{a},{b}'})
    assert result.status_code==200,result.text
    assert [row['events'][0]['start_home'] for row in result.json()]==[
        {'status':'assigned','home_id':home,'name':'Same name'} for home in homes]


def test_structured_catalogue_real_permissions_and_legacy_independence(clients):
    p=clients
    create_child(p,'Alex');s=child('Alex')
    base='/api/family/structured-packing'
    old=p.post('/api/family/packing-templates',json={'name':'Legacy','items':['Bottle']}).json()
    assert s.get(base+'/materials').status_code==403
    assert s.post(base+'/materials',json={'name':'Bottle'}).status_code==403
    response=p.post(base+'/materials',json={'name':'Bottle','category':'Sport'})
    assert response.status_code==200,response.text
    item=response.json()
    body={'name':'Trip','lines':[{'material_id':item['id'],'material_revision':item['revision'],'quantity':2}]}
    assert s.post(base+'/models',json=body).status_code==403
    response=p.post(base+'/models',json=body)
    assert response.status_code==200,response.text
    model=response.json()
    assert s.get(base+'/models/'+str(model['id'])).status_code==403
    assert p.get('/api/family/packing-templates').json()==[old]
    with db.tx(snapshot=True) as c:
        assert c.execute('PRAGMA user_version').fetchone()[0]==21
        assert not c.execute('PRAGMA foreign_key_check').fetchall()


def test_transfer_checklist_uses_real_custody_boundary_and_child_permissions(clients,monkeypatch):
    p=clients
    uid=create_child(p,'Alex');other=create_child(p,'Casey')
    s=child('Alex');t=child('Casey')
    first=date.fromisoformat(db.today())+timedelta(days=1)
    second=first+timedelta(days=1)
    homes=[]
    for name in ('Home A','Home B'):
        response=p.post('/api/planner/homes',json={'child_id':uid,'name':name})
        assert response.status_code==200,response.text
        homes.append(response.json()['id'])
    for day,home in ((first,homes[0]),(second,homes[1])):
        response=p.post('/api/planner/custody',json={'child_id':uid,'home_id':home,'repeat':{'start':day.isoformat()}})
        assert response.status_code==200,response.text
    # The next school day is at the other home; preparation occurs the prior
    # evening. The activity checklist and actual custody transfer coexist.
    school=p.post('/api/planner/series',json={'child_id':uid,'home_id':homes[1],
        'title':'School tomorrow','kind':'school','repeat':{'start':str(second)},
        'start_time':'08:00','end_time':'15:30','end_day_offset':0,
        'travel':30,'preparation':840,'material':['Bottle']})
    assert school.status_code==200,school.text
    school_id=school.json()['id']
    agenda=s.get('/api/planner/agenda',params={'child_id':uid,'first':str(second),'last':str(second)})
    assert agenda.status_code==200,agenda.text
    event,=agenda.json()['events']
    assert event['id']==school_id
    assert event['context']['home_id']==homes[0] and event['departure_context']['home_id']==homes[1]
    from datetime import datetime
    assert datetime.fromisoformat(event['preparation']).astimezone(db.TZ).date()==first
    assert datetime.fromisoformat(event['departure']).astimezone(db.TZ).date()==second
    tomorrow=s.get('/api/family/tomorrow',params={'child_id':uid,'day':str(second)})
    assert tomorrow.status_code==200,tomorrow.text
    assert tomorrow.json()['items'][0]['name']=='Bottle'
    assert tomorrow.json()['items'][0]['events'][0]['event']==school_id
    assert t.get('/api/family/tomorrow',params={'child_id':uid,'day':str(second)}).status_code==403
    from test_app import make_task
    from test_offline_window import pair,window
    # The task itself, not just the agenda anchor, must exist in the prior home.
    for hid,title in zip(homes,('Pack schoolbag correct home','Pack schoolbag wrong home')):
        tid,_=make_task(p,[uid],title=title)
        assert p.put(f'/api/family/task-options/{tid}',json={'event_id':school_id,'anchor':'preparation','offset':-10}).status_code==200
        assert p.put(f'/api/planner/task-context/{tid}',json={'child_id':uid,'home_id':hid}).status_code==200
    material=p.post('/api/family/structured-packing/materials',json={'name':'Bottle'}).json()
    model=p.post('/api/family/structured-packing/models',json={'name':'Transfer','lines':[
        {'material_id':material['id'],'material_revision':material['revision'],'quantity':2}]}).json()
    base='/api/family/transfer-checklists';body={'model_id':model['id'],'child_ids':[uid],'days':31}
    assert s.post(base+'/candidates',json=body).status_code==403
    response=p.post(base+'/candidates',json=body)
    assert response.status_code==200,response.text
    candidates=response.json()['transfers']
    assert len(candidates)==1 and candidates[0]['from_home_id']==homes[0] and candidates[0]['to_home_id']==homes[1]
    body['transfers']=[candidates[0]['key']]
    preview=p.post(base+'/review',json=body)
    assert preview.status_code==200,preview.text
    response=p.post(base+'/review',json={**body,'confirm':True,'revision':preview.json()['revision']})
    assert response.status_code==200,response.text
    id=response.json()['ids'][0]
    params={'child_id':uid,'first':first.isoformat(),'last':second.isoformat()}
    assert t.get(base,params=params).status_code==403
    response=s.get(base,params=params)
    assert response.status_code==200,response.text
    item=response.json()[0];assert item['editable'] and item['family_timezone']==db.TZ.key
    check={'material_id':material['id'],'revision':item['revision'],'checked':True}
    assert t.put(base+'/'+str(id)+'/check',json=check).status_code==404
    response=s.put(base+'/'+str(id)+'/check',json=check)
    assert response.status_code==200,response.text
    assert response.json()['lines'][0]['checked'] and response.json()['lines'][0]['quantity']==2
    assert t.get(base+'/'+str(id)+'/history').status_code==404
    history=s.get(base+'/'+str(id)+'/history');assert history.status_code==200,history.text
    assert history.json()['entries'][0]['action']=='check' and history.json()['entries'][0]['quantity']==2
    with pair(p,uid,monkeypatch) as associated:
        tasks=window(associated)['tasks']
        preparation=[r for r in tasks if r['title'].startswith('Pack schoolbag')]
        assert len(preparation)==1
        assert preparation[0]['title']=='Pack schoolbag correct home'
        assert preparation[0]['day']==str(first) and preparation[0]['due_time']=='17:20'
        assert preparation[0]['grant']
    with pair(p,other,monkeypatch) as sibling:
        assert not any(r['title'].startswith('Pack schoolbag') for r in window(sibling)['tasks'])


def test_structured_event_checklist_integrated_visibility_and_permissions(clients):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey')
    s=child('Alex');t=child('Casey')
    day=(date.fromisoformat(db.today())+timedelta(days=1)).isoformat()
    raw={'child_id':uid,'title':'Trip','repeat':{'start':day},'start_time':'18:00','end_time':'19:00','end_day_offset':0,'material':['Bottle']}
    response=p.post('/api/planner/series',json=raw);assert response.status_code==200,response.text
    eid=response.json()['id']
    material=p.post('/api/family/structured-packing/materials',json={'name':'Bottle'}).json()
    model=p.post('/api/family/structured-packing/models',json={'name':'Trip','lines':[
        {'material_id':material['id'],'material_revision':material['revision'],'quantity':2}]}).json()
    base='/api/family/event-checklists';body={'model_id':model['id'],'child_ids':[uid]}
    assert s.post(base+'/candidates',json=body).status_code==403
    result=p.post(base+'/candidates',json=body);assert result.status_code==200,result.text
    assert [row['event_id'] for row in result.json()['events']]==[eid]
    body['event_ids']=[eid]
    preview=p.post(base+'/review',json=body);assert preview.status_code==200,preview.text
    response=p.post(base+'/review',json={**body,'confirm':True,'revision':preview.json()['revision']})
    assert response.status_code==200,response.text
    id=response.json()['ids'][0]
    params={'child_id':uid,'first':day,'last':day}
    assert t.get(base,params=params).status_code==403
    response=s.get(base,params=params);assert response.status_code==200,response.text
    row=response.json()[0];assert row['editable'] and row['lines'][0]['quantity']==2
    check={'material_id':material['id'],'revision':row['revision'],'checked':True}
    assert t.put(base+'/'+str(id)+'/check',json=check).status_code==404
    response=s.put(base+'/'+str(id)+'/check',json=check);assert response.status_code==200,response.text
    assert response.json()['lines'][0]['checked']
    agenda=s.get('/api/planner/agenda',params=params);assert agenda.status_code==200,agenda.text
    assert agenda.json()['events'][0]['material']==[{'name':'Bottle','checked':False}]
    assert p.put('/api/planner/series/'+str(eid),json={**raw,'title':'Changed'}).status_code==200
    assert s.get(base,params=params).json()[0]['status']=='conflict'
    assert s.put(base+'/'+str(id)+'/check',json={**check,'revision':2,'checked':False}).status_code==409
    assert t.get(base+'/'+str(id)+'/history').status_code==404
    history=s.get(base+'/'+str(id)+'/history');assert history.status_code==200,history.text
    assert history.json()['entries'][0]['action']=='check' and history.json()['entries'][0]['quantity']==2

def test_edited_recurring_checklist_real_planner(clients):
    p=clients;uid=create_child(p,'Alex');s=child('Alex')
    day=(date.fromisoformat(db.today())+timedelta(days=1)).isoformat()
    raw={'child_id':uid,'title':'Training','repeat':{'start':day,'frequency':'weekly'},'start_time':'18:00','end_time':'19:00','end_day_offset':0}
    response=p.post('/api/planner/series',json=raw);assert response.status_code==200,response.text
    eid=response.json()['id'];occ=f'/api/planner/series/{eid}/occurrence/{day}'
    old=p.get(occ).json()
    response=p.put(occ,json={'revision':old['revision'],'event':{**old['event'],'title':'Moved','start_time':'20:00','end_time':'21:00'}})
    assert response.status_code==200,response.text
    material=p.post('/api/family/structured-packing/materials',json={'name':'Bottle'}).json()
    model=p.post('/api/family/structured-packing/models',json={'name':'Trip','lines':[
        {'material_id':material['id'],'material_revision':material['revision'],'quantity':2}]}).json()
    base='/api/family/event-checklists'
    body={'model_id':model['id'],'child_ids':[uid],'include_recurring':True}
    result=p.post(base+'/candidates',json=body);assert result.status_code==200,result.text
    assert any(r['event_id']==eid and r['day']==day and r['title']=='Moved' for r in result.json()['events'])
    body['occurrences']=[{'event_id':eid,'day':day}]
    result=p.post(base+'/review',json=body);assert result.status_code==200,result.text
    response=p.post(base+'/review',json={**body,'confirm':True,'revision':result.json()['revision']})
    assert response.status_code==200,response.text
    id=response.json()['ids'][0]
    check={'material_id':material['id'],'revision':1,'checked':True}
    assert s.put(base+f'/{id}/check',json=check).status_code==200
    current=p.get(occ).json()
    assert p.delete(occ,params={'revision':current['revision']}).status_code==200
    assert s.put(base+f'/{id}/check',json={**check,'revision':2,'checked':False}).status_code==409

def test_family_overlay_transport_projection_and_account_validation(clients):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey')
    day=(date.fromisoformat(db.today())+timedelta(days=1)).isoformat()
    parent=next(x for x in p.get('/api/users').json() if x['role']=='parent' and x['active'])
    event=p.post('/api/planner/series',json={'child_id':uid,'title':'Trip','repeat':{'start':day},
        'start_time':'18:00','end_time':'19:00','end_day_offset':0,'travel':20,'preparation':10}).json()['id']
    path=f'/api/family/event-options/{event}'
    assert p.put(path,json={'driver_id':other}).status_code==422
    assert p.put(path,json={'driver_id':parent['id'],'pickup_id':parent['id'],'pickup_minutes':25,
                            'driver_trip':'school','pickup_trip':'school-return'}).status_code==200
    assert p.put(path,json={'pickup_minutes':30}).status_code==200
    assert p.put(path,json={'driver_trip':'invalid space'}).status_code==422
    result=p.get('/api/family/agenda-overlay',params={'first':day,'last':day,'child_ids':uid})
    assert result.status_code==200,result.text
    row=result.json()[0]['events'][0]
    assert row['driver_id']==row['pickup_id']==parent['id']
    assert row['driver_trip']=='school' and row['pickup_trip']=='school-return'
    assert row['driver']==row['pickup']==parent['name']
    assert row['departure']<row['start'] and row['preparation']<row['departure'] and row['pickup_minutes']==30
    child_row=child('Alex').get('/api/planner/agenda',params={'child_id':uid,'first':day,'last':day}).json()['events'][0]
    assert 'driver_id' not in child_row and 'pickup_id' not in child_row
    assert 'driver_trip' not in child_row and 'pickup_trip' not in child_row

def test_history_reconstructs_school_anchor_using_recorded_inputs(clients):
    from datetime import datetime,time,timezone
    from kidontrack import planner
    p=clients;uid=create_child(p,'Alex')
    tomorrow=date.fromisoformat(db.today())+timedelta(days=1)
    home=p.post('/api/planner/homes',json={'child_id':uid,'name':'Original'}).json()['id']
    event={'child_id':uid,'title':'School','kind':'school','repeat':{'start':tomorrow.isoformat()},
           'start_time':'08:00','end_time':'12:00','end_day_offset':0}
    response=p.post('/api/planner/series',json=event);assert response.status_code==200,response.text
    eid=response.json()['id']
    rule={'child_id':uid,'home_id':home,'repeat':{'start':tomorrow.isoformat()},
          'start_time':'07:00','end_time':'18:00','end_day_offset':0,'start_anchor':'first_class'}
    response=p.post('/api/planner/custody',json=rule);assert response.status_code==200,response.text
    with db.tx(snapshot=True) as c:
        before=c.execute('SELECT MAX(recorded) FROM custody_versions WHERE child_id=?',(uid,)).fetchone()[0]
        baseline=c.execute('SELECT baseline FROM custody_history_meta WHERE id=1').fetchone()[0]
    at=planner.local(tomorrow,time(9),db.TZ)
    path='/api/family/custody-history-context'
    query={'child_id':uid,'at':at.isoformat(),'as_of':before}
    old=p.get(path,params=query);assert old.status_code==200,old.text
    assert old.json()['home_id']==home
    assert child('Alex').get(path,params=query).status_code==403
    with db.tx(True) as c:
        c.execute('UPDATE events SET data=? WHERE id=?',(planner.Event(**{**event,'start_time':'10:00'}).model_dump_json(),eid))
        c.execute("UPDATE homes SET name='Renamed' WHERE id=?",(home,))
    with db.tx(snapshot=True) as c:
        after=c.execute('SELECT MAX(recorded) FROM custody_versions WHERE child_id=?',(uid,)).fetchone()[0]
    assert p.get(path,params=query).json()==old.json()
    response=p.get(path,params={**query,'as_of':after});assert response.status_code==200,response.text
    assert response.json()['status']=='unassigned'
    assert p.get(path,params={**query,'as_of':(datetime.fromisoformat(baseline)-timedelta(seconds=1)).isoformat()}).json()['status']=='unknown'
