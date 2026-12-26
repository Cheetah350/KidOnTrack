import base64, json, io, zipfile
from datetime import datetime,timedelta,timezone,date
from fastapi.testclient import TestClient
from kidontrack import db, planner, reminders, family
from kidontrack import app as module
from test_app import clients, create_child, child, make_task, items

def test_scoped_parent_cannot_escape(clients):
    p=clients;a=create_child(p,'Alex');b=create_child(p,'Casey');h=p.post('/api/planner/homes',json={'child_id':a,'name':'A'}).json()['id'];j=p.post('/api/planner/homes',json={'child_id':a,'name':'B'}).json()['id'];
    c=p.post('/api/family/coparents',json={'username':'guest','name':'Guest','password':'guest-secret-123','grants':[{'child_id':a,'home_id':h}]});assert c.status_code==200,c.text
    base={'child_id':a,'title':'Shared school','repeat':{'start':db.today()},'start_time':'09:00','end_time':'10:00','end_day_offset':0}
    for event in [base,{**base,'child_id':b,'title':'Sibling'},{**base,'home_id':j,'title':'Private'}]:assert p.post('/api/planner/series',json=event).status_code==200
    guest=TestClient(module.app,headers={'X-MyRoutine':'1'});assert guest.post('/api/login',json={'username':'guest','password':'guest-secret-123'}).json()['user']['scoped'];assert guest.get('/api/me').json()['user']['scoped']
    for path in ['/api/users','/api/occurrences','/api/tasks','/api/planner/series?child_id='+str(a),'/api/family/notes?child_id='+str(a),'/api/reminders/key','/api/devices']:
        assert guest.get(path).status_code==403,path
    assert guest.post('/api/backup').status_code==403
    r=guest.get('/api/family/shared',params={'first':db.today(),'last':db.today()});assert r.status_code==200;assert [e['title'] for e in r.json()[0]['events']]==['Shared school'];assert p.delete('/api/family/coparents/'+str(c.json()['id'])).status_code==200;assert guest.get('/api/me').status_code==401

def test_subtasks_and_offline_conflicts(clients):
    p=clients;a=create_child(p,'Alex');b=create_child(p,'Casey');s=child('Alex');t=child('Casey');tid,_=make_task(p,[a]);o=items(s)[0]
    assert p.put('/api/family/task-options/'+str(tid),json={'steps':['Pencil','Book']}).status_code==200
    assert s.put('/api/occurrences/'+str(o['id']),json={'completed':True}).status_code==409
    assert t.get('/api/family/steps/'+str(o['id'])).status_code==403
    for step in ['Pencil','Book']:assert s.put('/api/family/steps/'+str(o['id']),json={'step':step,'done':True}).status_code==200
    op={'id':'fixture-operation-1','occurrence':o['id'],'completed':True,'expected':None}
    assert t.post('/api/family/offline/sync',json={'ops':[op]}).json()[0]['status']=='conflict'
    assert s.post('/api/family/offline/sync',json={'ops':[op]}).json()[0]['status']=='applied'
    assert s.post('/api/family/offline/sync',json={'ops':[op]}).json()[0]['status']=='applied'
    assert s.post('/api/family/offline/sync',json={'ops':[{**op,'id':'fixture-operation-2','completed':False}]}).json()[0]['status']=='conflict'
    assert items(s)[0]['completed_at']

def test_reminders_queue_revocation_and_quiet(clients):
    p=clients;a=create_child(p,'Alex');s=child('Alex');tid,_=make_task(p,[a]);o=items(s)[0]
    data={'endpoint':'https://fcm.googleapis.com/fcm/send/fixture','keys':{'p256dh':reminders.b64(b'\x04'+b'a'*64),'auth':reminders.b64(b'b'*16)}}
    assert s.put('/api/reminders/subscription',json={**data,'endpoint':'https://127.0.0.1/private'}).status_code==422
    assert s.put('/api/reminders/subscription',json=data).status_code==200
    assert len(s.get('/api/reminders/key').json()['publicKey'])==87
    at=datetime.now(timezone.utc);sent=[]
    def fake(sub,key,payload):sent.append(payload);return 201
    assert s.post('/api/reminders/test').status_code==200
    reminders.tick(fake,at+timedelta(seconds=2));reminders.tick(fake,at+timedelta(seconds=3));assert len(sent)==1
    assert 'Cartable' not in sent[0]['body']
    rid=p.post('/api/reminders/rules',json={'child_id':a,'task_id':tid,'anchor':'due','minutes':0}).json()['id']
    due=planner.local(date.fromisoformat(db.today()),datetime.strptime(o['due_time'],'%H:%M').time(),db.TZ)
    with db.tx(True) as c:reminders.schedule(c,due)
    assert s.put('/api/occurrences/'+str(o['id']),json={'completed':True}).status_code==200
    reminders.tick(fake,due);assert len(sent)==1
    assert s.post('/api/logout').status_code==200;reminders.tick(fake,due+timedelta(minutes=1))
    with db.tx() as c:assert c.execute('SELECT count(*) FROM push_subscriptions').fetchone()[0]==0

def test_school_profiles_cache_changes_and_subjects(clients,monkeypatch):
    p=clients;a=create_child(p,'Alex');s=child('Alex');raw=[{'id':'one','startDate':'2026-12-21','endDate':'2027-01-03','name':[{'language':'EN','text':'Winter break'}]}];monkeypatch.setattr(planner,'fetch_holidays',lambda *args:raw)
    q={'child_id':a,'country':'BE','group':'fixture','first':'2026-12-01','last':'2027-01-31'}
    r=p.put('/api/family/school-profile',json=q);assert r.status_code==200,r.text;i=r.json()['id']
    assert p.post(f'/api/family/school-profile/{i}/sync').json()['error'] is None
    assert p.post(f'/api/family/school-profile/{i}/sync').json()['error'] is None
    assert len(p.get('/api/planner/series',params={'child_id':a}).json())==1
    raw[0]['endDate']='2027-01-04'
    with db.tx(True) as c:c.execute("UPDATE holiday_cache SET fetched_at='2000-01-01T00:00:00+00:00'")
    assert p.post(f'/api/family/school-profile/{i}/sync').json()['error'] is None
    assert len(p.get(f'/api/family/school-profile/{i}/changes').json())==1
    assert s.get(f'/api/family/school-profile/{i}/changes').status_code==403
    # Keep tomorrow inside the published profile and outside its winter closure.
    monkeypatch.setattr(db,'today',lambda: '2026-12-13')
    d=date.fromisoformat(db.today())+timedelta(days=1)
    e=p.post('/api/planner/series',json={'child_id':a,'title':'Mathematics','kind':'school','repeat':{'start':str(d),'frequency':'weekly'},'start_time':'08:00','end_time':'09:00','end_day_offset':0}).json()['id']
    assert p.put('/api/family/subject-material',json={'child_id':a,'subject':'math','items':['Calculator']}).status_code==200
    assert p.put('/api/family/event-options/'+str(e),json={'subject':'math'}).status_code==200
    r=s.get('/api/family/tomorrow',params={'child_id':a});assert r.status_code==200 and r.json()['items'][0]['name']=='Calculator'
    assert s.get('/api/family/tomorrow',params={'child_id':a,'day':'2026-12-21'}).json()['items']==[]
    assert s.put('/api/planner/packing/'+str(e),json={'day':str(d),'item':'Calculator','checked':True}).status_code==200
    assert s.get('/api/family/tomorrow',params={'child_id':a}).json()['items'][0]['checked']

def test_ics_and_docx_xlsx_import(clients):
    p=clients;a=create_child(p,'Alex');s=child('Alex');ics=b'BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART;TZID=Europe/Brussels:20261201T080000\nDTEND;TZID=Europe/Brussels:20261201T090000\nRRULE:FREQ=WEEKLY;BYDAY=TU;INTERVAL=2\nSUMMARY:Math\nEND:VEVENT\nEND:VCALENDAR'
    def post(fmt,raw):return p.post('/api/family/import/preview',json={'child_id':a,'format':fmt,'content':base64.b64encode(raw).decode()})
    r=post('ics',ics);assert r.status_code==200,r.text;assert r.json()['events'][0]['repeat']['interval']==2
    finite = ics.replace(b'INTERVAL=2', b'INTERVAL=2;COUNT=3').replace(
        b'SUMMARY:', b'EXDATE:20261215T070000Z\nSUMMARY:')
    result = post('ics', finite)
    assert result.status_code == 200, result.text
    repeat = planner.Repeat.model_validate(result.json()['events'][0]['repeat'])
    assert repeat.matches(date(2026, 12, 1))
    assert not repeat.matches(date(2026, 12, 15))
    assert repeat.matches(date(2026, 12, 29))
    assert not repeat.matches(date(2027, 1, 12))
    assert post('ics', ics.replace(b'INTERVAL=2', b'BYSETPOS=1')).status_code == 400
    doc=io.BytesIO()
    with zipfile.ZipFile(doc,'w') as z:z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Class timetable</w:t></w:r></w:p></w:body></w:document>')
    assert post('docx',doc.getvalue()).json()['text']=='Class timetable'
    xlsx=io.BytesIO()
    with zipfile.ZipFile(xlsx,'w') as z:z.writestr('xl/worksheets/sheet1.xml','<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row><c r="A1" t="inlineStr"><is><t>title</t></is></c><c r="B1" t="inlineStr"><is><t>date</t></is></c><c r="C1" t="inlineStr"><is><t>start</t></is></c><c r="D1" t="inlineStr"><is><t>end</t></is></c></row><row><c r="A2" t="inlineStr"><is><t>Math</t></is></c><c r="B2" t="inlineStr"><is><t>2026-12-01</t></is></c><c r="C2" t="inlineStr"><is><t>08:00</t></is></c><c r="D2" t="inlineStr"><is><t>09:00</t></is></c></row></sheetData></worksheet>')
    assert post('xlsx',xlsx.getvalue()).json()['events'][0]['title']=='Math'
    assert s.post('/api/family/import/preview',json={'child_id':a,'format':'ics','content':base64.b64encode(ics).decode()}).status_code==403
    assert not p.get('/api/planner/series',params={'child_id':a}).json()

def test_templates_options_history(clients):
    p=clients;a=create_child(p,'Alex');s=child('Alex');tid,_=make_task(p,[a]);h=p.post('/api/planner/homes',json={'child_id':a,'name':'Home'}).json()['id'];rule={'child_id':a,'home_id':h,'repeat':{'start':db.today()},'start_time':'00:00','end_time':'00:00','end_day_offset':1}
    rid=p.post('/api/planner/custody',json=rule).json()['id'];assert p.put('/api/family/custody/'+str(rid),json={**rule,'priority':20}).status_code==200
    assert len(p.get('/api/family/history',params={'child_id':a}).json())==1
    assert p.get('/api/family/custody-preview',params={'child_id':a,'first':db.today(),'last':db.today()}).json()[0]['home_id']==h
    t=p.post('/api/family/templates',json={'name':'Routine','task_ids':[tid]}).json()['id'];assert p.post('/api/family/templates/'+str(t)+'/apply',json={'child_ids':[a],'start':db.today()}).status_code==200;assert len(items(s))==2
    assert s.put('/api/family/options',json={'palette':'ocean','sound':True}).status_code==200;assert s.get('/api/family/options').json()['sound']
    assert s.post('/api/family/notes',json={'child_id':a,'body':'Need help','kind':'help'}).status_code==200;assert p.get('/api/family/notes',params={'child_id':a}).json()[0]['body']=='Need help'

def test_school_anchor_relative_task_and_vacation_split(clients):
    p=clients;a=create_child(p,'Alex');d=db.today();h=p.post('/api/planner/homes',json={'child_id':a,'name':'A'}).json()['id'];j=p.post('/api/planner/homes',json={'child_id':a,'name':'B'}).json()['id'];
    event={'child_id':a,'title':'School','kind':'school','repeat':{'start':d},'start_time':'08:30','end_time':'15:30','end_day_offset':0,'travel':20,'preparation':10};eid=p.post('/api/planner/series',json=event).json()['id']
    rule={'child_id':a,'home_id':h,'repeat':{'start':d},'start_time':'16:00','end_time':'08:00','end_day_offset':1,'start_anchor':'last_class'};assert p.post('/api/planner/custody',json=rule).status_code==200
    dt=planner.local(date.fromisoformat(d),datetime.strptime('15:45','%H:%M').time(),db.TZ)
    assert p.get('/api/planner/context',params={'child_id':a,'at':dt.isoformat()}).json()['home_id']==h
    tid,_=make_task(p,[a]);assert p.put('/api/family/task-options/'+str(tid),json={'event_id':eid,'anchor':'departure','offset':-10}).status_code==200
    assert items(p)[0]['due_time']=='08:00'
    tomorrow=date.fromisoformat(d)+timedelta(days=1);holiday=p.post('/api/planner/series',json={'child_id':a,'title':'Break','kind':'holiday','repeat':{'start':str(tomorrow)},'end_day_offset':4}).json()['id'];transfer=planner.local(tomorrow+timedelta(days=2),datetime.strptime('12:00','%H:%M').time(),db.TZ)
    data={'child_id':a,'event_id':holiday,'home_a':h,'home_b':j,'transfer':transfer.isoformat()};r=p.post('/api/family/vacation-split',json=data);assert r.status_code==200,r.text;assert len(r.json()['rules'])==2
    assert len(p.get('/api/planner/custody',params={'child_id':a}).json())==1
    assert p.post('/api/family/vacation-split',json={**data,'confirm':True}).status_code==409
    assert p.post('/api/family/vacation-split',json={**data,'confirm':True,'revision':r.json()['revision']}).status_code==200
    assert p.get('/api/planner/context',params={'child_id':a,'at':transfer.isoformat()}).json()['home_id']==j

def test_calendar_feeds_and_scoped_integration(clients,monkeypatch):
    from kidontrack import integrations
    p=clients;a=create_child(p,'Alex');s=child('Alex');make_task(p,[a]);r=p.post('/api/integrations/tokens',json={'child_id':a,'name':'HA'});assert r.status_code==200
    tok=r.json();assert s.get('/api/integrations/tokens').status_code==403
    headers={'Authorization':'Bearer '+tok['token']};assert p.get('/api/integrations/progress',headers=headers).json()['total']==1
    assert p.delete('/api/integrations/tokens/'+tok['id']).status_code==200;assert p.get('/api/integrations/progress',headers=headers).status_code==401
    assert p.post('/api/integrations/feeds',json={'child_id':a,'name':'bad','url':'https://192.168.1.1/calendar.ics'}).status_code==422
    raw=b'BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20261201T080000Z\nDTEND:20261201T090000Z\nSUMMARY:External\nEND:VEVENT\nEND:VCALENDAR'
    monkeypatch.setattr(integrations,'fetch',lambda u:raw)
    r=p.post('/api/integrations/feeds',json={'child_id':a,'name':'School','url':'https://calendar.google.com/calendar/ical/example/private/basic.ics'});assert r.status_code==200
    i=r.json()['id'];assert p.post(f'/api/integrations/feeds/{i}/sync').json()['error'] is None
    assert p.post(f'/api/integrations/feeds/{i}/sync').json()['error'] is None
    assert len(p.get('/api/planner/series',params={'child_id':a}).json())==1
    assert 'url' not in p.get('/api/integrations/feeds').json()[0]


def test_packing_template_application_and_permissions(clients):
    p=clients
    a=create_child(p,'Alex')
    b=create_child(p,'Casey')
    s=child('Alex')
    path='/api/family/packing-templates'
    row=p.post(path,json={'name':'Camp','items':['Bottle','Shoes']})
    assert row.status_code==200,row.text
    template=row.json()
    assert s.get(path).status_code==403
    assert s.post(path,json={'name':'Private','items':['A']}).status_code==403
    h=p.post('/api/planner/homes',json={'child_id':a,'name':'A'}).json()['id']
    guest=p.post('/api/family/coparents',json={'username':'packingguest','name':'Guest','password':'guest-secret-123','grants':[{'child_id':a,'home_id':h,'can_edit':True}]})
    assert guest.status_code==200,guest.text
    other=TestClient(module.app,headers={'X-MyRoutine':'1'})
    assert other.post('/api/login',json={'username':'packingguest','password':'guest-secret-123'}).status_code==200
    assert other.get(path).status_code==403
    day=db.today()
    event={'child_id':a,'title':'Camp','kind':'camp','repeat':{'start':day},'start_time':'09:00','end_time':'16:00','material':template['items']}
    created=p.post('/api/planner/series',json=event)
    assert created.status_code==200,created.text
    eid=created.json()['id']
    assert s.put('/api/planner/packing/'+str(eid),json={'day':day,'item':'Bottle','checked':True}).status_code==200
    edit=p.put(path+'/'+str(template['id']),json={'name':'Camp','items':['Coat'],'revision':1})
    assert edit.status_code==200,edit.text
    assert p.delete(path+'/'+str(template['id']),params={'revision':2}).status_code==200
    db.init()
    assert p.get(path).json()==[]
    agenda=s.get('/api/planner/agenda',params={'child_id':a,'first':day,'last':day}).json()['events']
    assert next(e for e in agenda if e['id']==eid)['material']==[{'name':'Bottle','checked':True},{'name':'Shoes','checked':False}]
    assert s.get('/api/planner/agenda',params={'child_id':b,'first':day,'last':day}).status_code==403
