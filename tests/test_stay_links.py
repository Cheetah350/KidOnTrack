"""RC1 A14/A15: explicit same-child sub-events, history and scoped replay."""
from datetime import date, datetime, time, timedelta, timezone

from kidontrack import db, planner, reminders
from test_app import clients, create_child, child, make_task, items
from test_occurrence_edits import series, state, cancel, restore, agenda, edit
from test_offline_window import pair, window, replay, BASE
from test_spec_acceptance import home, rule
from test_finalization_family import guest


def test_linked_trip_occurrences_and_offline_aba(clients, monkeypatch):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey');day=date.fromisoformat(db.today())
    trip,trip_body=series(p,uid,day,kind='trip',repeat={'start':str(day)},start_time='00:00',end_time='00:00',end_day_offset=2)
    sibling,_=series(p,other,day,kind='trip',repeat={'start':str(day)},start_time='00:00',end_time='00:00',end_day_offset=2)
    eid,body=series(p,uid,day,repeat={'start':str(day)},parent_stay_id=trip,start_time='18:00',end_time='19:00',travel=20,preparation=10,reminder_minutes=[0])
    # A linked appointment uses its own timezone, with real UTC containment.
    shifted,_=series(p,uid,day+timedelta(days=1),repeat={'start':str(day+timedelta(days=1))},parent_stay_id=trip,timezone='America/New_York',start_time='03:00',end_time='04:00')
    tid,_=make_task(p,[uid],title='Linked preparation')
    assert p.put(f'/api/family/task-options/{tid}',json={'event_id':eid,'anchor':'preparation'}).status_code==200
    device=pair(p,uid,monkeypatch)
    def events():return {e['id']:e for e in window(device)['events']}
    def pack(token,op):
        r=device.post(BASE+'/replay-safe-v1',json={'ops':[{'id':op,'grant':token,'checked':True}]})
        assert r.status_code==200,r.text
        return r.json()[0]['status']
    old=events()[eid];old_ready=old['readiness'][0]['grant'];old_pack=old['material'][0]['grant'];revision=state(p,eid,day)['revision']
    assert set(events())=={trip,eid,shifted}
    assert items(device)[0]['task_id']==tid
    q={'child_id':uid,'first':str(day),'last':str(day+timedelta(days=1))}
    assert not p.get('/api/planner/agenda',params=q).json()['conflicts']
    # Explicit same-child parent only, no nested stays or cross-child attachment.
    for link in (sibling,eid):
        assert p.put(f'/api/planner/series/{eid}',json={**body,'parent_stay_id':link}).status_code==409
    assert p.put(f'/api/planner/series/{eid}',json={**body,'repeat':{'start':str(day+timedelta(days=3))}}).status_code==409
    # Queue a real reminder for the child sub-event and then cancel its parent.
    assert device.put('/api/reminders/subscription',json={'endpoint':'https://fcm.googleapis.com/fcm/send/fixture-linked',
        'keys':{'p256dh':reminders.b64(b'\x04'+b'a'*64),'auth':reminders.b64(b'b'*16)}}).status_code==200
    at=planner.local(day,time(17,30),db.TZ)
    with db.tx(True) as c:reminders.schedule(c,at)
    with db.tx() as c:
        jobs=c.execute("SELECT * FROM push_jobs WHERE json_extract(source,'$.event')=?",(eid,)).fetchall()
        assert len(jobs)==1 and reminders.still_valid(c,jobs[0],at)
    cancel(p,trip,day)
    assert not events() and not items(device)
    assert replay(device,old_ready,'linked-ready-before')=='conflict'
    assert pack(old_pack,'linked-pack-before')=='conflict'
    sent=[];reminders.tick(lambda *args:sent.append(args) or 201,at)
    assert not sent
    with db.tx() as c:
        assert c.execute('SELECT status FROM push_jobs WHERE id=?',(jobs[0]['id'],)).fetchone()[0]=='cancelled'
        assert c.execute('SELECT archived FROM events WHERE id=?',(eid,)).fetchone()[0]==0
    restore(p,trip,day)
    assert set(events())=={trip,eid,shifted}
    assert state(p,eid,day)['revision']!=revision
    assert replay(device,old_ready,'linked-ready-after')=='conflict'
    assert pack(old_pack,'linked-pack-after')=='conflict'
    fresh=events()[eid]
    assert replay(device,fresh['readiness'][0]['grant'],'linked-ready-fresh')=='applied'
    assert pack(fresh['material'][0]['grant'],'linked-pack-fresh')=='applied'
    assert p.delete(f'/api/planner/series/{trip}').status_code==200
    assert not events()
    assert agenda(p,other,day,day)[0]['id']==sibling


def test_link_scope_and_legacy_edit_preserves_link(clients):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())+timedelta(days=1)
    h=home(p,uid,'Home A');j=home(p,uid,'Home B')
    rule(p,uid,h,{'start':str(d)},'00:00','00:00',2)
    parent,_=series(p,uid,d,kind='camp',home_id=h,repeat={'start':str(d)},start_time='00:00',end_time='00:00',end_day_offset=2)
    eid,body=series(p,uid,d,home_id=h,repeat={'start':str(d)},parent_stay_id=parent)
    assert p.put(f'/api/planner/series/{eid}',json={**body,'home_id':j}).status_code==409
    legacy={k:v for k,v in body.items() if k!='parent_stay_id'}
    assert p.put(f'/api/planner/series/{eid}',json={**legacy,'title':'Updated'}).status_code==200
    assert state(p,eid,d)['event']['parent_stay_id']==parent
    assert p.put(f'/api/planner/series/{eid}',json={**legacy,'repeat':{'start':str(d),'frequency':'daily'}}).status_code==409
    _,scoped=guest(p,[{'child_id':uid,'home_id':h,'can_edit':True}])
    with scoped:
        q={'child_id':uid,'home_id':h}
        assert [x['id'] for x in scoped.get('/api/family/shared-events',params=q).json()]==[parent]
        assert scoped.put(f'/api/family/shared-events/{eid}',json=legacy).status_code==404
        assert scoped.delete(f'/api/family/shared-events/{eid}',params=q).status_code==404
        assert scoped.post('/api/family/shared-events',json=body).status_code==403
        rows=scoped.get('/api/family/shared',params={'first':str(d),'last':str(d)}).json()[0]['events']
        assert {x['id'] for x in rows}=={parent,eid}
    # An occurrence moving outside its parent is rejected, not detached.
    review=state(p,eid,d)
    assert p.put(f'/api/planner/series/{eid}/occurrence/{d}',json={'revision':review['revision'],'event':{**review['event'],'end_day_offset':3}}).status_code==409
    # Explicit unlinking is possible and visible in the persisted history.
    assert p.put(f'/api/planner/series/{eid}',json={**legacy,'parent_stay_id':None}).status_code==200
    assert state(p,eid,d)['event']['parent_stay_id'] is None


def test_specific_stay_task_cannot_gain_unrelated_participant(clients):
    p=clients;uid=create_child(p,'Alex');peer=create_child(p,'Casey');day=date.fromisoformat(db.today())
    eid,_=series(p,uid,day,kind='stage',start_time='09:00',end_time='16:00')
    normal,_=make_task(p,[uid],title='Morning',due_time='08:00')
    afternoon,_=make_task(p,[uid],title='Afternoon',due_time='13:00')
    evening,_=make_task(p,[uid],title='Evening',due_time='18:00')
    tid,data=make_task(p,[uid],title='Stage only',due_time='13:00')
    shared,_=make_task(p,[uid,peer],title='Shared')
    opts=f'/api/family/task-options/{tid}'
    assert p.put(f'/api/family/task-options/{shared}',json={'stay_event_id':eid}).status_code==400
    assert p.put(opts,json={'stay_event_id':eid}).status_code==200
    assert p.put(f'/api/tasks/{tid}',json={**data,'user_ids':[uid,peer]}).status_code==409
    assert p.put(f'/api/family/event-options/{eid}',json={'routine':'replace'}).status_code==200
    with child('Alex') as a:
        assert {x['task_id'] for x in items(a)}=={normal,evening,tid,shared}
        cancel(p,eid,day)
        assert {x['task_id'] for x in items(a)}=={normal,afternoon,evening,shared}


def test_linked_checklists_and_pending_template_review(clients):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())+timedelta(days=2)
    stay,_=series(p,uid,d,kind='trip',repeat={'start':str(d)},start_time='00:00',end_time='00:00',end_day_offset=2)
    eid,_=series(p,uid,d,repeat={'start':str(d)},parent_stay_id=stay)
    material=p.post('/api/family/structured-packing/materials',json={'name':'Travel bottle'}).json()
    model=p.post('/api/family/structured-packing/models',json={'name':'Travel model','lines':[
        {'material_id':material['id'],'material_revision':material['revision'],'quantity':2}]}).json()
    base='/api/family/event-checklists';body={'model_id':model['id'],'child_ids':[uid],'event_ids':[eid]}
    preview=p.post(base+'/review',json=body);assert preview.status_code==200,preview.text
    result=p.post(base+'/review',json={**body,'confirm':True,'revision':preview.json()['revision']})
    assert result.status_code==200,result.text
    checklist=result.json()['ids'][0]
    template=p.post('/api/family/packing-templates',json={'name':'Trip draft','items':['Water']})
    assert template.status_code==200,template.text
    path=f'/api/family/packing-templates/{template.json()["id"]}/batch'
    request={'event_ids':[eid]}
    draft=p.post(path,json=request);assert draft.status_code==200,draft.text
    q={'child_id':uid,'first':str(d),'last':str(d)}
    with child('Alex') as a:
        row=a.get(base,params=q).json()[0];assert row['id']==checklist and row['editable']
        assert a.put(f'{base}/{checklist}/check',json={'material_id':material['id'],'revision':row['revision'],'checked':True}).status_code==200
        cancel(p,stay,d)
        assert p.post(path,json=request).status_code==409
        assert eid not in {x['event_id'] for x in p.get('/api/family/packing-targets').json()}
        row=a.get(base,params=q).json()[0];assert row['status']=='conflict' and row['lines'][0]['checked'] and not row['editable']
        restore(p,stay,d)
        # Explicit review is required; cancellation/restoration must not revive
        # old confirmation or edit rights to a preserved historical snapshot.
        assert p.post(path,json={**request,'confirm':True,'revision':draft.json()['revision']}).status_code==409
        row=a.get(base,params=q).json()[0];assert row['status']=='conflict' and row['lines'][0]['checked'] and not row['editable']


def test_camp_keeps_custody_and_reactivates_routine_at_end(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())
    h=home(p,uid,'Home A');j=home(p,uid,'Home B')
    rule(p,uid,h,{'start':str(d)},'00:00','00:00',1)
    rule(p,uid,j,{'start':str(d+timedelta(days=1))},'00:00','00:00',2)
    for label,clock in [('Morning','08:00'),('Afternoon','13:00'),('Evening','18:00')]:make_task(p,[uid],title=label,due_time=clock)
    stay,_=series(p,uid,d,kind='camp',repeat={'start':str(d)},start_time='10:00',end_time='16:00',end_day_offset=1)
    assert p.put(f'/api/family/event-options/{stay}',json={'routine':'suspend'}).status_code==200
    device=pair(p,uid,monkeypatch)
    tasks=window(device)['tasks']
    for offset,expected,house in [(0,{'Morning'},h),(1,{'Evening'},j),(2,{'Morning','Afternoon','Evening'},j)]:
        day=d+timedelta(days=offset)
        assert {x['title'] for x in tasks if x['day']==str(day)}==expected
        with db.tx() as c:assert planner.context_at(c,uid,planner.local(day,time(13),db.TZ))['home_id']==house
