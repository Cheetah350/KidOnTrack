"""RC1 linked recurring activities and private, source-bound free text."""
from datetime import date, time, timedelta
import json
from kidontrack import db, planner, reminders, task_text
from test_app import clients, create_child, child
from test_occurrence_edits import series, state, cancel, restore, agenda, edit
from test_offline_window import pair, window, replay, BASE
from test_spec_acceptance import home
from test_finalization_family import guest


def test_recurring_subevents_bounded_and_independent_occurrences(clients, monkeypatch):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())
    stay,_=series(p,uid,d,kind='trip',repeat={'start':str(d)},start_time='00:00',end_time='00:00',end_day_offset=4)
    repeat={'start':str(d),'frequency':'daily','until':str(d+timedelta(days=3)), 'excluded':[str(d+timedelta(days=2))]}
    eid,body=series(p,uid,d,repeat=repeat,parent_stay_id=stay,start_time='18:00',end_time='19:00',travel=10,preparation=5)
    def days():return [e['day'] for e in agenda(p,uid,d,d+timedelta(days=4)) if e['id']==eid]
    assert days()==[str(d+timedelta(days=i)) for i in (0,1,3)]
    for invalid in ({**repeat,'until':str(d+timedelta(days=4))}, {**repeat,'until':str(d+timedelta(days=500))}, {**repeat,'excluded':[str(d+timedelta(days=i)) for i in range(4)]}):
        assert p.put(f'/api/planner/series/{eid}',json={**body,'repeat':invalid}).status_code==409
    assert p.put(f'/api/planner/series/{eid}',json={**body,'repeat':{'start':str(d),'frequency':'daily'}}).status_code==422
    device=pair(p,uid,monkeypatch)
    def grant(anchor):return next(x['grant'] for e in window(device)['events'] if e['id']==eid and e['day']==str(d) for x in e['readiness'] if x['anchor']==anchor)
    old=grant('preparation');first_revision=state(p,eid,d)['revision']
    cancel(p,eid,d+timedelta(days=1))
    assert days()==[str(d),str(d+timedelta(days=3))]
    assert state(p,eid,d)['revision']==first_revision
    assert replay(device,old,'recurring-independent-001')=='applied'
    old_departure=grant('departure')
    cancel(p,stay,d);assert not days()
    restore(p,stay,d);assert days()==[str(d),str(d+timedelta(days=3))]
    assert replay(device,old_departure,'recurring-parent-aba-001')=='conflict'
    restore(p,eid,d+timedelta(days=1));assert days()==[str(d+timedelta(days=i)) for i in (0,1,3)]
    edit(p,stay,d,end_day_offset=2)
    assert days()==[str(d),str(d+timedelta(days=1))]


def test_linked_recurring_dst_and_timezone_validation(clients):
    p=clients;uid=create_child(p,'Alex');d=date(2027,3,27)
    stay,_=series(p,uid,d,kind='camp',repeat={'start':str(d)},timezone='UTC',start_time='00:00',end_time='00:00',end_day_offset=4)
    body={'child_id':uid,'title':'Morning activity','kind':'activity','repeat':{'start':str(d),'frequency':'daily','until':'2027-03-29'},'timezone':'Europe/Brussels','start_time':'02:30','end_time':'04:00','end_day_offset':0,'parent_stay_id':stay}
    assert p.post('/api/planner/series',json=body).status_code==409
    body['repeat']['excluded']=['2027-03-28']
    r=p.post('/api/planner/series',json=body);assert r.status_code==200,r.text
    assert [e['day'] for e in agenda(p,uid,d,d+timedelta(days=3)) if e['id']==r.json()['id']]==['2027-03-27','2027-03-29']


def test_event_variants_preserve_grants_source_scope_and_backup(clients,monkeypatch,tmp_path):
    p=clients;uid=create_child(p,'Alex');peer=create_child(p,'Casey');d=date.fromisoformat(db.today())
    eid,body=series(p,uid,d,repeat={'start':str(d)},title='Original activity',travel=10,preparation=5)
    path=f'/api/family/free-text/event/{eid}'
    device=pair(p,uid,monkeypatch)
    old=next(e for e in window(device)['events'] if e['id']==eid)
    original=p.get(path).json()
    assert p.put(path+'/nl',json={'revision':original['revision'],'text':'Nederlandse activiteit'}).status_code==200
    assert p.put(path+'/fr',json={'revision':original['revision'],'text':'Obsolete review'}).status_code==409
    assert p.put(path+'/zz',json={'revision':p.get(path).json()['revision'],'text':'Invalid'}).status_code==422
    assert device.get(path).status_code==403
    with pair(p,peer,monkeypatch) as other:
        assert other.get(path).status_code==403
        assert other.get('/api/planner/agenda',params={'child_id':uid,'first':str(d),'last':str(d)}).status_code==403
        assert not window(other)['events']
    projected=agenda(device,uid,d,d)[0]
    assert projected['title']==body['title'] and projected['text_variants']=={'nl':'Nederlandse activiteit'}
    assert p.get('/api/family/tomorrow',params={'child_id':uid,'day':str(d)}).json()['items'][0]['events'][0]['text_variants']==projected['text_variants']
    overlay=p.get('/api/family/agenda-overlay',params={'child_ids':str(uid),'first':str(d),'last':str(d)}).json()
    assert overlay[0]['events'][0]['title']==body['title'] and overlay[0]['events'][0]['text_variants']==projected['text_variants']
    fresh=next(e for e in window(device)['events'] if e['id']==eid)
    assert fresh['text_variants']==projected['text_variants']
    assert replay(device,old['readiness'][0]['grant'],'event-variant-ready-001')=='applied'
    r=device.post(BASE+'/replay-safe-v1',json={'ops':[{'id':'event-variant-pack-001','grant':old['material'][0]['grant'],'checked':True}]})
    assert r.status_code==200 and r.json()[0]['status']=='applied'
    record=p.get(path).json();assert p.put(f'/api/planner/series/{eid}',json={**body,'title':'Changed title'}).status_code==200
    assert 'text_variants' not in agenda(device,uid,d,d)[0]
    assert p.get(path).json()['variants']==record['variants']
    assert p.put(path+'/nl',json={'revision':record['revision'],'text':'Stale variant'}).status_code==409
    assert p.put(f'/api/planner/series/{eid}',json=body).status_code==200
    assert p.put(path+'/nl',json={'revision':record['revision'],'text':'ABA stale review'}).status_code==409
    assert agenda(device,uid,d,d)[0]['text_variants']==projected['text_variants']
    from kidontrack import cli
    import sys
    b=tmp_path/'variants.sqlite3';db.backup_to(b)
    monkeypatch.setattr(sys,'argv',['cli','restore',str(b)]);cli.main()
    from kidontrack import app as module
    monkeypatch.setattr(module,'SECURE',False)
    monkeypatch.delenv('MYROUTINE_ORIGIN',raising=False)
    assert p.post('/api/login',json={'username':'admin','password':'parent-secret-123'}).status_code==200
    assert agenda(p,uid,d,d)[0]['text_variants']==projected['text_variants']
    with db.tx() as c:
        assert c.execute("SELECT count(*) FROM history_log WHERE entity='event_text' AND entity_id=?",(eid,)).fetchone()[0]==1


def test_note_variants_are_bounded_versioned_and_private(clients):
    p=clients;uid=create_child(p,'Alex');peer=create_child(p,'Casey');h=home(p,uid,'Home A')
    r=p.post('/api/family/notes',json={'child_id':uid,'body':'Original private note','kind':'note'});assert r.status_code==200,r.text
    nid=r.json()['id'];path=f'/api/family/free-text/note/{nid}'
    s=p.get(path).json();assert p.put(path+'/nl',json={'revision':s['revision'],'text':'<b>Private variant</b>'}).status_code==200
    s=p.get(path).json();assert p.put(path+'/fr',json={'revision':s['revision'],'text':'😀'*1000}).status_code==413
    assert p.get(path).json()==s
    with child('Alex') as a,child('Casey') as b:
        rows=a.get('/api/family/notes',params={'child_id':uid}).json()
        assert rows[0]['body']=='Original private note' and rows[0]['text_variants']=={'nl':'<b>Private variant</b>'}
        assert a.put(path+'/nl',json={'revision':s['revision'],'text':'Unauthorized'}).status_code==403
        assert b.get('/api/family/notes',params={'child_id':uid}).status_code==403
        assert not b.get('/api/family/notes',params={'child_id':peer}).json()
    _,scoped=guest(p,[{'child_id':uid,'home_id':h,'can_edit':True}])
    with scoped:
        assert scoped.get(path).status_code==403
        assert scoped.get('/api/family/notes',params={'child_id':uid}).status_code==403
    assert p.put(f'/api/family/notes/{nid}/resolve').status_code==200
    s=p.get(path).json();assert p.put(path+'/nl',json={'revision':s['revision'],'text':''}).status_code==200
    assert 'text_variants' not in p.get('/api/family/notes',params={'child_id':uid}).json()[0]
    with db.tx() as c:
        versions=c.execute("SELECT data FROM history_log WHERE entity='note_text' AND entity_id=? ORDER BY id",(nid,)).fetchall()
        assert len(versions)==2 and json.loads(versions[0]['data'])['nl']['text']=='<b>Private variant</b>' and json.loads(versions[1]['data'])=={}
        assert c.execute('SELECT body,resolved FROM family_notes WHERE id=?',(nid,)).fetchone()[:]==('Original private note',1)


def test_free_text_optional_window_budget():
    w={'role':'child','tasks':[],'events':[{'id':1,'title':'Original','text_variants':{'nl':'Variant'},'readiness':[{'grant':'unchanged'}]}]}
    task_text.trim_window(w)
    assert w=={'role':'child','tasks':[],'events':[{'id':1,'title':'Original','readiness':[{'grant':'unchanged'}]}],'manual_text_limited':True}


def test_translated_event_push_remains_generic(clients):
    from kidontrack.localization import message
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())+timedelta(days=1)
    eid,_=series(p,uid,d,repeat={'start':str(d)},title='Private original',start_time='18:00',end_time='19:00',reminder_minutes=[0])
    path=f'/api/family/free-text/event/{eid}'
    assert p.put(path+'/nl',json={'revision':p.get(path).json()['revision'],'text':'Private Dutch content'}).status_code==200
    with child('Alex') as a:
        assert a.put('/api/preferences',json={'language':'nl'}).status_code==200
        assert a.put('/api/reminders/subscription',json={'endpoint':'https://fcm.googleapis.com/fcm/send/fixture-text-private','keys':{'p256dh':reminders.b64(b'\x04'+b'a'*64),'auth':reminders.b64(b'b'*16)}}).status_code==200
        at=planner.local(d,time(18),db.TZ);sent=[]
        reminders.tick(lambda sub,key,payload:sent.append(payload) or 201,at)
        assert len(sent)==1
        assert set(sent[0])=={'title','body','job','snooze'} and sent[0]['body']==message('nl','push_reminder_text')
        assert 'Private' not in str(sent[0])


def test_event_projection_budget_keeps_original_and_reports_fallback(clients):
    from kidontrack.free_text import Projection
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())
    eid,_=series(p,uid,d,repeat={'start':str(d)},title='Original')
    path=f'/api/family/free-text/event/{eid}'
    assert p.put(path+'/fr',json={'revision':p.get(path).json()['revision'],'text':'Activité'}).status_code==200
    budget=Projection(0)
    with db.tx(snapshot=True) as c:
        a=planner.agenda(c,uid,d,d,include_text=True,text_budget=budget)
        assert a['manual_text_limited'] and a['events'][0]['title']=='Original'
        assert 'text_variants' not in a['events'][0]
        assert not planner.agenda(c,uid,d,d).get('manual_text_limited')
    row={'title':'Original'};budget.add(row,{'text_variants':{'fr':'Activité'}})
    assert row=={'title':'Original'} and budget.limited


def test_note_projection_has_shared_budget_and_preserves_originals(clients,monkeypatch):
    from kidontrack import free_text
    p=clients;uid=create_child(p,'Alex')
    for body in ('Original one','Original two','Original three'):
        note=p.post('/api/family/notes',json={'child_id':uid,'body':body,'kind':'note'})
        assert note.status_code==200,note.text
        path=f"/api/family/free-text/note/{note.json()['id']}"
        assert p.put(path+'/nl',json={'revision':p.get(path).json()['revision'],'text':'Variant'}).status_code==200
    normal=free_text.Projection
    size=len(json.dumps({'text_variants':{'nl':'Variant'}},ensure_ascii=False).encode())
    monkeypatch.setattr(free_text,'Projection',lambda:normal(size))
    with child('Alex') as kid:
        result=kid.get('/api/family/notes',params={'child_id':uid})
        assert result.status_code==200,result.text
        rows=result.json()
        assert [r['body'] for r in rows]==['Original three','Original two','Original one']
        assert rows[0]['text_variants']=={'nl':'Variant'}
        assert 'manual_text_limited' not in rows[0]
        assert all(r['manual_text_limited'] and 'text_variants' not in r for r in rows[1:])
    monkeypatch.setattr(free_text,'Projection',normal)
    assert all(r['text_variants']=={'nl':'Variant'} for r in p.get('/api/family/notes',params={'child_id':uid}).json())
