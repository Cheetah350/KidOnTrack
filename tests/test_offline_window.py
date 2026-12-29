from datetime import date, timedelta
from fastapi.testclient import TestClient
from kidontrack import app as module, db
from test_app import clients, create_child, child, make_task

BASE = '/api/offline/v1'


def pair(parent, uid, monkeypatch):
    monkeypatch.setattr(module, 'SECURE', True)
    monkeypatch.setenv('MYROUTINE_ORIGIN', 'https://testserver')
    invitation = parent.post('/api/pairing', json={'user_id': uid})
    assert invitation.status_code == 200, invitation.text
    device = TestClient(module.app, base_url='https://testserver', headers={'X-KidOnTrack': '1'})
    result = device.post('/api/pairing/redeem', json={'token': invitation.json()['token']})
    assert result.status_code == 200, result.text
    return device


def window(device):
    response = device.post(BASE + '/window')
    assert response.status_code == 200, response.text
    return response.json()


def replay(device, token, op='offline-window-op-001'):
    response = device.post(BASE + '/replay', json={'ops': [{'id': op, 'grant': token}]})
    assert response.status_code == 200, response.text
    return response.json()[0]['status']


def test_window_is_scoped_bounded_and_device_bound(clients, monkeypatch):
    p = clients
    a = create_child(p, 'Alex')
    b = create_child(p, 'Casey')
    make_task(p, [a], title='Alex daily')
    make_task(p, [b], title='Private Casey daily')
    assert p.post(BASE + '/window').status_code == 403
    assert child('Alex').post(BASE + '/window').status_code == 403
    device = pair(p, a, monkeypatch)
    second = pair(p, a, monkeypatch)
    result = window(device)
    assert (date.fromisoformat(result['last']) - date.fromisoformat(result['first'])).days == 29
    assert len(result['tasks']) == 30
    assert {row['title'] for row in result['tasks']} == {'Alex daily'}
    token = result['tasks'][0]['grant']
    assert token
    assert replay(second, token) == 'conflict'
    assert replay(device, token, 'offline-window-op-002') == 'applied'
    assert replay(device, token, 'offline-window-op-002') == 'applied'
    device_id = device.get('/api/devices').json()
    current = next(d['device_id'] for d in device_id if d['current'])
    assert p.delete('/api/devices/' + current).status_code == 200
    assert device.post(BASE + '/window').status_code == 401


def test_future_completion_and_deferred_history(clients, monkeypatch):
    p = clients
    a = create_child(p, 'Alex')
    make_task(p, [a], title='Daily')
    device = pair(p, a, monkeypatch)
    result = window(device)
    tomorrow = str(date.fromisoformat(result['first']) + timedelta(days=1))
    row = next(item for item in result['tasks'] if item['day'] == tomorrow)
    assert replay(device, row['grant']) == 'not_due'
    later = str(date.fromisoformat(tomorrow) + timedelta(days=1))
    monkeypatch.setattr(db, 'today', lambda: later)
    assert replay(device, row['grant']) == 'applied'
    assert replay(device, row['grant']) == 'applied'
    with db.tx() as c:
        completed = c.execute('SELECT * FROM occurrences WHERE id=?', (row['id'],)).fetchone()
        assert completed['day'] == tomorrow and completed['completed_by'] == a
        assert c.execute("SELECT COUNT(*) FROM history_log WHERE entity_id=? AND action='offline:complete'",
                         (row['id'],)).fetchone()[0] == 1
    # The normal online history API stays read-only.
    assert device.put('/api/occurrences/' + str(row['id']), json={'completed': False}).status_code == 409


def test_changed_revision_rejected_and_pending_steps_read_only(clients, monkeypatch):
    p = clients
    a = create_child(p, 'Alex')
    tid, body = make_task(p, [a], title='Original')
    checklist, _ = make_task(p, [a], title='Checklist')
    assert p.put('/api/family/task-options/' + str(checklist), json={'steps': ['Pencil']}).status_code == 200
    device = pair(p, a, monkeypatch)
    result = window(device)
    row = next(item for item in result['tasks'] if item['title'] == 'Original')
    assert all(item['grant'] is None for item in result['tasks'] if item['title'] == 'Checklist')
    body['title'] = 'Changed'
    assert p.put('/api/tasks/' + str(tid), json=body).status_code == 200
    assert replay(device, row['grant']) == 'conflict'
    assert replay(device, row['grant'][:-1] + '!', 'offline-window-op-003') == 'conflict'


def test_offline_checklist_atomic_replay_and_conflict(clients,monkeypatch):
    p=clients
    uid=create_child(p,'Alex')
    tid,_=make_task(p,[uid],title='Pack schoolbag')
    assert p.put('/api/family/task-options/'+str(tid),json={'steps':['Pencil','Notebook']}).status_code==200
    device=pair(p,uid,monkeypatch)
    second=pair(p,uid,monkeypatch)
    row=window(device)['tasks'][0]
    other=window(second)['tasks'][0]
    assert row['grant'] is None and row['checklist_grant']
    assert [s['done'] for s in row['steps']]==[False,False]
    def send(client,grant,steps,finish,op):
        res=client.post(BASE+'/replay',json={'ops':[{'id':op,'grant':grant,'steps':steps,'finish':finish}]})
        assert res.status_code==200,res.text
        return res.json()[0]['status']
    assert send(device,row['checklist_grant'],[True,False],True,'checklist-bad-001')=='conflict'
    assert send(second,row['checklist_grant'],[True,True],True,'checklist-foreign-001')=='conflict'
    assert send(device,row['checklist_grant'],[True,False],False,'checklist-part-001')=='applied'
    assert send(device,row['checklist_grant'],[True,False],False,'checklist-part-001')=='applied'
    assert send(device,row['checklist_grant'],[True,True],True,'checklist-part-001')=='conflict'
    assert send(second,other['checklist_grant'],[True,True],True,'checklist-stale-001')=='conflict'
    next_row=window(device)['tasks'][0]
    assert [s['done'] for s in next_row['steps']]==[True,False]
    assert send(device,next_row['checklist_grant'],[True,True],True,'checklist-done-001')=='applied'
    with db.tx() as c:
        assert c.execute('SELECT completed_by FROM occurrences WHERE id=?',(row['id'],)).fetchone()[0]==uid
        assert c.execute("SELECT COUNT(*) FROM history_log WHERE entity_id=? AND action='offline:checklist'",(row['id'],)).fetchone()[0]==2



def test_offline_reward_requests_require_live_progress_and_unchanged_goal(clients,monkeypatch):
    p=clients
    uid=create_child(p,'Alex')
    make_task(p,[uid])
    goal={'child_id':uid,'title':'Milestone','reward':'Choose a book','target':1,'start_day':db.today()}
    gid=p.post('/api/rewards',json=goal).json()['id']
    device=pair(p,uid,monkeypatch)
    snapshot=window(device)
    assert snapshot['rewards'][0]['request_grant'] is None
    provisional=snapshot['rewards'][0]['projected_request_grant']
    assert provisional
    assert replay(device,provisional,'reward-too-early-001')=='conflict'
    row=snapshot['tasks'][0]
    assert replay(device,row['grant'],'reward-progress-001')=='applied'
    token=window(device)['rewards'][0]['request_grant']
    assert token
    other=pair(p,uid,monkeypatch)
    assert replay(other,token,'reward-other-001')=='conflict'
    assert p.put('/api/rewards/'+str(gid),json={**goal,'reward':'Choose a game'}).status_code==200
    assert replay(device,token,'reward-stale-001')=='conflict'
    token=window(device)['rewards'][0]['request_grant']
    assert replay(device,token,'reward-request-001')=='applied'
    assert replay(device,token,'reward-request-001')=='applied'
    current=p.get('/api/rewards',params={'child_id':uid}).json()[0]
    assert current['requested'] and not current['granted']


def test_offline_personal_creation_is_scoped_idempotent_and_not_backdated(clients,monkeypatch):
    p=clients
    uid=create_child(p,'Alex')
    other_uid=create_child(p,'Casey')
    device=pair(p,uid,monkeypatch)
    other=pair(p,other_uid,monkeypatch)
    w=window(device)
    routine=w['personal_routines'][0]
    draft={'title':'Read chapter','day':w['first'],'due_time':'16:00'}
    token=routine['personal_grant']
    def send(client,grant,draft,op):
        res=client.post(BASE+'/replay',json={'ops':[{'id':op,'grant':grant,'personal':draft}]})
        assert res.status_code==200,res.text
        return res.json()[0]['status']
    assert replay(device,token,'personal-old-client')=='upgrade_required'
    assert send(other,token,draft,'personal-other-001')=='conflict'
    assert send(device,token,draft,'personal-old-client')=='applied'
    assert send(device,token,draft,'personal-old-client')=='applied'
    assert send(device,token,{**draft,'title':'Changed'},'personal-old-client')=='conflict'
    assert send(device,token,{**draft,'day':str(date.fromisoformat(w['first'])-timedelta(days=1))},'personal-past-001')=='conflict'
    assert send(device,token,{**draft,'day':str(date.fromisoformat(w['last'])+timedelta(days=1))},'personal-future-001')=='conflict'
    with db.tx() as c:
        rows=c.execute('SELECT * FROM tasks WHERE personal_owner IS NOT NULL').fetchall()
        assert len(rows)==1 and rows[0]['personal_owner']==uid
        assert c.execute('SELECT user_id FROM assignments WHERE task_id=?',(rows[0]['id'],)).fetchone()[0]==uid
    assert any(x['title']=='Read chapter' for x in window(device)['tasks'])
    assert not window(other)['tasks']
    assert p.delete('/api/routines/'+str(routine['id'])).status_code==200
    assert send(device,token,draft,'personal-archived-001')=='conflict'


def test_old_client_missing_checklist_payload_does_not_consume_receipt(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex')
    tid,_=make_task(p,[uid])
    assert p.put('/api/family/task-options/'+str(tid),json={'steps':['Pencil']}).status_code==200
    device=pair(p,uid,monkeypatch)
    token=window(device)['tasks'][0]['checklist_grant']
    assert replay(device,token,'checklist-upgrade-001')=='upgrade_required'
    response=device.post(BASE+'/replay',json={'ops':[{'id':'checklist-upgrade-001','grant':token,'steps':[True],'finish':True}]})
    assert response.status_code==200 and response.json()[0]['status']=='applied'


def test_offline_custody_carry_forward_reconciles_without_duplicate(clients,monkeypatch):
    from test_custody_tasks import setup_day,home,period,enable
    p=clients;first=date.fromisoformat(db.today());move=setup_day(monkeypatch,first)
    uid=create_child(p,'Alex');a=home(p,uid,'A');b=home(p,uid,'B')
    period(p,uid,a,first,3)
    period(p,uid,b,first+timedelta(days=3),2)
    tid,_=make_task(p,[uid]);enable(p,tid)
    device=pair(p,uid,monkeypatch)
    rows=window(device)['tasks']
    old=next(x for x in rows if x['day']==str(first))
    tomorrow=next(x for x in rows if x['day']==str(first+timedelta(days=1)))
    assert old['grant'] and old['custody_period']
    assert old['custody_group']==tomorrow['custody_group']
    assert next(x for x in rows if x['day']==str(first+timedelta(days=3)))['custody_group']!=old['custody_group']
    move(1)
    with db.tx() as c:
        saved=c.execute('SELECT archived,custody_superseded FROM occurrences WHERE id=?',(old['id'],)).fetchone()
        assert tuple(saved)==(1,1)
    assert replay(device,old['grant'],'custody-historical-001')=='applied'
    assert replay(device,old['grant'],'custody-historical-001')=='applied'
    assert replay(device,tomorrow['grant'],'custody-duplicate-001')=='conflict'
    with db.tx() as c:
        row=c.execute('SELECT archived,completed_by FROM occurrences WHERE id=?',(old['id'],)).fetchone()
        assert tuple(row)==(0,uid)
        assert c.execute('SELECT COUNT(*) FROM occurrences WHERE task_id=? AND completed_at IS NOT NULL',(tid,)).fetchone()[0]==1
        assert c.execute('SELECT archived FROM occurrences WHERE id=?',(tomorrow['id'],)).fetchone()[0]==1
    move(3)
    current=next(x for x in window(device)['tasks'] if x['day']==db.today())
    assert replay(device,current['grant'],'custody-new-period-001')=='applied'


def test_offline_custody_rejects_later_completion_and_changed_policy(clients,monkeypatch):
    from test_custody_tasks import setup_day,home,period,enable
    p=clients;first=date.fromisoformat(db.today());move=setup_day(monkeypatch,first)
    uid=create_child(p,'Alex');a=home(p,uid,'A');period(p,uid,a,first,4)
    tid,body=make_task(p,[uid]);enable(p,tid)
    device=pair(p,uid,monkeypatch)
    old=window(device)['tasks'][0]
    move(1)
    current=next(x for x in window(device)['tasks'] if x['day']==db.today())
    assert replay(device,current['grant'],'custody-later-001')=='applied'
    assert replay(device,old['grant'],'custody-earlier-001')=='conflict'
    tid2,body2=make_task(p,[uid],title='Another task');enable(p,tid2)
    token=next(x['grant'] for x in window(device)['tasks'] if x['title']=='Another task' and x['day']==db.today())
    assert p.put('/api/tasks/'+str(tid2),json={**body2,'title':'Changed'}).status_code==200
    assert replay(device,token,'custody-stale-001')=='conflict'


def test_offline_preparation_departure_and_peer_revocation(clients,monkeypatch):
    p=clients
    uid=create_child(p,'Alex')
    today=db.today()
    event={'child_id':uid,'title':'Training','kind':'activity','repeat':{'start':today},
           'start_time':'18:00','end_time':'19:00','end_day_offset':0,'travel':20,'preparation':10}
    eid=p.post('/api/planner/series',json=event).json()['id']
    device=pair(p,uid,monkeypatch)
    other=pair(p,uid,monkeypatch)
    def states(client):
        row=next(x for x in window(client)['events'] if x['id']==eid)
        return {x['anchor']:x for x in row['readiness']}
    first=states(device)
    assert all(x['grant'] and not x['ready'] for x in first.values())
    assert replay(other,first['preparation']['grant'],'ready-foreign-001')=='conflict'
    assert replay(device,first['preparation']['grant'],'ready-confirm-001')=='applied'
    assert replay(device,first['preparation']['grant'],'ready-confirm-001')=='applied'
    assert states(device)['preparation']['ready']
    assert not states(device)['departure']['ready']
    assert p.put('/api/reminders/ready/'+str(eid),json={'day':today,'anchor':'departure','ready':False}).status_code==200
    assert replay(device,first['departure']['grant'],'ready-cleared-001')=='conflict'
    fresh=states(device)['departure']['grant']
    assert replay(device,fresh,'ready-departed-001')=='applied'
    assert states(device)['departure']['ready']


def test_offline_readiness_future_and_changed_event(clients,monkeypatch):
    p=clients
    uid=create_child(p,'Alex')
    tomorrow=str(date.fromisoformat(db.today())+timedelta(days=1))
    event={'child_id':uid,'title':'Training','kind':'activity','repeat':{'start':tomorrow},
           'start_time':'18:00','end_time':'19:00','end_day_offset':0,'travel':20,'preparation':10}
    eid=p.post('/api/planner/series',json=event).json()['id']
    device=pair(p,uid,monkeypatch)
    token=next(x for x in window(device)['events'] if x['id']==eid)['readiness'][0]['grant']
    assert replay(device,token,'ready-future-001')=='not_due'
    assert p.put('/api/planner/series/'+str(eid),json={**event,'title':'Changed'}).status_code==200
    monkeypatch.setattr(db,'today',lambda:tomorrow)
    assert replay(device,token,'ready-future-001')=='conflict'



def test_offline_undo_current_completion_and_stale_grants(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex')
    make_task(p,[uid],title='Daily undo')
    device=pair(p,uid,monkeypatch);second=pair(p,uid,monkeypatch)
    # Force same-second timestamps: the revision nonce must prevent ABA.
    fixed=db.now();monkeypatch.setattr(db,'now',lambda:fixed)
    row=window(device)['tasks'][0]
    assert not row.get('undo_grant')
    assert replay(device,row['grant'],'undo-complete-001')=='applied'
    done=window(device)['tasks'][0]
    assert done['undo_grant'] and done['completed_by']==uid
    assert replay(second,done['undo_grant'],'undo-foreign-001')=='conflict'
    assert replay(device,done['undo_grant'],'undo-accept-001')=='applied'
    assert replay(device,done['undo_grant'],'undo-accept-001')=='applied'
    assert replay(device,row['grant'],'undo-old-complete-001')=='conflict'
    reopened=window(device)['tasks'][0]
    assert reopened['grant'] and reopened['grant']!=row['grant'] and not reopened['completed_at']
    assert replay(device,reopened['grant'],'undo-complete-002')=='applied'
    newer=window(device)['tasks'][0]
    assert replay(device,done['undo_grant'],'undo-old-grant-001')=='conflict'
    assert device.put('/api/occurrences/'+str(row['id']),json={'completed':False}).status_code==200
    assert device.put('/api/occurrences/'+str(row['id']),json={'completed':True}).status_code==200
    assert replay(device,newer['undo_grant'],'undo-after-online-001')=='conflict'
    with db.tx() as c:
        assert c.execute('SELECT completed_by FROM occurrences WHERE id=?',(row['id'],)).fetchone()[0]==uid
        assert c.execute("SELECT COUNT(*) FROM history_log WHERE entity_id=? AND action='offline:undo'",(row['id'],)).fetchone()[0]==1


def test_offline_undo_preserves_checklist_and_reopens_custody(clients,monkeypatch):
    from test_custody_tasks import home,period,enable
    p=clients;uid=create_child(p,'Alex');first=date.fromisoformat(db.today())
    a=home(p,uid,'A');period(p,uid,a,first,3)
    tid,_=make_task(p,[uid],title='Custody checklist')
    assert p.put('/api/family/task-options/'+str(tid),json={'once_per_custody':True,'steps':['Pencil']}).status_code==200
    device=pair(p,uid,monkeypatch)
    row=window(device)['tasks'][0]
    response=device.post(BASE+'/replay',json={'ops':[{'id':'undo-custody-finish-001','grant':row['checklist_grant'],'steps':[True],'finish':True}]})
    assert response.status_code==200 and response.json()[0]['status']=='applied'
    done=window(device)['tasks'][0]
    assert done['undo_grant']
    assert replay(device,done['undo_grant'],'undo-custody-001')=='applied'
    current=window(device)['tasks']
    reopened=next(x for x in current if x['day']==str(first))
    assert not reopened['completed_at'] and reopened['steps']==[{'step':'Pencil','done':True}]
    assert reopened['checklist_grant']
    assert any(x['day']==str(first+timedelta(days=1)) for x in current)
    with db.tx() as c:
        assert not c.execute('SELECT 1 FROM occurrences WHERE task_id=? AND completed_at IS NOT NULL',(tid,)).fetchone()


def test_offline_undo_shared_owner_policy_and_date(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey')
    tid,body=make_task(p,[uid,other],mode='shared',title='Shared undo')
    device=pair(p,uid,monkeypatch);peer=pair(p,other,monkeypatch)
    row=window(device)['tasks'][0]
    assert replay(device,row['grant'],'undo-shared-done-001')=='applied'
    done=window(device)['tasks'][0]
    assert done['undo_grant']
    assert not window(peer)['tasks'][0].get('undo_grant')
    assert p.put('/api/tasks/'+str(tid),json={**body,'title':'Changed shared task'}).status_code==200
    assert replay(device,done['undo_grant'],'undo-policy-001')=='conflict'
    refreshed=window(device)['tasks'][0]
    assert refreshed['undo_grant']
    tomorrow=str(date.fromisoformat(db.today())+timedelta(days=1))
    monkeypatch.setattr(db,'today',lambda:tomorrow)
    assert replay(device,refreshed['undo_grant'],'undo-yesterday-001')=='conflict'
    with db.tx() as c:
        assert c.execute('SELECT completed_by FROM occurrences WHERE id=?',(row['id'],)).fetchone()[0]==uid



def test_offline_personal_creation_completion_atomic(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');other_uid=create_child(p,'Casey')
    make_task(p,[uid],title='Existing task')
    device=pair(p,uid,monkeypatch);other=pair(p,other_uid,monkeypatch)
    w=window(device);routine=w['personal_routines'][0]
    draft={'title':'New completed personal task','day':w['first'],'due_time':'16:00'}
    token=routine['personal_complete_grant']
    def send(client,grant,draft,op,finish=True):
        payload={'id':op,'grant':grant,'personal':draft}
        if finish is not None:payload['finish']=finish
        res=client.post(BASE+'/replay',json={'ops':[payload]})
        assert res.status_code==200,res.text
        return res.json()[0]['status']
    assert send(device,token,draft,'personal-finish-001',None)=='upgrade_required'
    assert send(other,token,draft,'personal-finish-foreign')=='conflict'
    assert send(device,routine['personal_grant'],draft,'personal-finish-v5')=='conflict'
    assert send(device,token,{**draft,'day':str(date.fromisoformat(w['first'])+timedelta(days=1))},'personal-finish-future')=='conflict'
    assert send(device,token,draft,'personal-finish-001')=='applied'
    assert send(device,token,draft,'personal-finish-001')=='applied'
    assert send(device,token,draft,'personal-finish-001',None)=='upgrade_required'
    assert send(device,token,{**draft,'title':'Changed'},'personal-finish-001')=='conflict'
    result=window(device)
    row=next(x for x in result['tasks'] if x['title']==draft['title'])
    assert row['completed_by']==uid and row['undo_grant']
    assert any(x['title']=='Existing task' and not x['completed_at'] for x in result['tasks'])
    assert not window(other)['tasks']
    with db.tx() as c:
        assert c.execute('SELECT COUNT(*) FROM tasks WHERE personal_owner=?',(uid,)).fetchone()[0]==1
        assert c.execute("SELECT COUNT(*) FROM history_log WHERE entity_id=? AND action='offline:personal_complete'",(row['id'],)).fetchone()[0]==1
    monkeypatch.setattr(db,'today',lambda:str(date.fromisoformat(w['first'])+timedelta(days=1)))
    assert send(device,token,draft,'personal-finish-past')=='conflict'


def test_offline_personal_completion_rolls_back_if_no_occurrence(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');device=pair(p,uid,monkeypatch)
    w=window(device);routine=w['personal_routines'][0]
    real_sync=db.sync_day
    def no_target(c,day,*,task_id=None):
        if task_id is None:real_sync(c,day)
    monkeypatch.setattr(db,'sync_day',no_target)
    draft={'title':'Unavailable personal task','day':w['first']}
    response=device.post(BASE+'/replay',json={'ops':[{'id':'personal-finish-rollback',
        'grant':routine['personal_complete_grant'],'personal':draft,'finish':True}]})
    assert response.status_code==200 and response.json()[0]['status']=='conflict'
    with db.tx() as c:
        assert not c.execute('SELECT 1 FROM tasks WHERE personal_owner=?',(uid,)).fetchone()
        assert not c.execute("SELECT 1 FROM history_log WHERE action='offline:personal_complete'").fetchone()


def test_offline_reward_achieved_by_queued_completion(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex')
    make_task(p,[uid],title='Daily')
    goal={'child_id':uid,'title':'Milestone','reward':'Book','target':2,'start_day':db.today()}
    p.post('/api/rewards',json=goal)
    device=pair(p,uid,monkeypatch)
    w=window(device)
    token=w['rewards'][0]['projected_request_grant']
    row=w['tasks'][0]
    assert w['reward_projection']==1 and not row['reward_counted']
    assert token and w['rewards'][0]['progress']==0
    routine=w['personal_routines'][0]
    ops=[{'id':'project-daily-001','grant':row['grant']},
         {'id':'project-personal-001','grant':routine['personal_complete_grant'],
          'personal':{'title':'Read','day':w['first']},'finish':True},
         {'id':'project-reward-001','grant':token}]
    reply=device.post(BASE+'/replay',json={'ops':ops})
    assert reply.status_code==200,reply.text
    assert [x['status'] for x in reply.json()]==['applied']*3
    assert device.post(BASE+'/replay',json={'ops':ops}).json()==reply.json()
    next_window=window(device)
    assert next_window['rewards'][0]['progress']==2 and next_window['rewards'][0]['requested']
    assert not next_window['rewards'][0]['granted']
    assert sum(x['reward_counted'] for x in next_window['tasks'])==2


def test_projection_groups_distinguish_same_home_after_gap(clients,monkeypatch):
    from test_custody_tasks import home,period,enable
    p=clients;uid=create_child(p,'Alex');first=date.fromisoformat(db.today())
    a=home(p,uid,'A');b=home(p,uid,'B')
    period(p,uid,a,first,2)
    period(p,uid,a,first+timedelta(days=2),1)
    period(p,uid,b,first+timedelta(days=3),1)
    period(p,uid,a,first+timedelta(days=4),2)
    tid,_=make_task(p,[uid]);enable(p,tid)
    rows=window(pair(p,uid,monkeypatch))['tasks']
    groups={x['day']:x['custody_group'] for x in rows}
    assert groups[str(first)]==groups[str(first+timedelta(days=2))]
    assert groups[str(first)]!=groups[str(first+timedelta(days=4))]
    assert groups[str(first+timedelta(days=3))]!=groups[str(first+timedelta(days=4))]


def test_offline_undo_rotation_uses_current_participant(clients,monkeypatch):
    p=clients;first=date.fromisoformat(db.today())
    uid=create_child(p,'Alex');other=create_child(p,'Casey')
    tid,body=make_task(p,[uid,other],mode='rotation',title='Rotation undo')
    device=pair(p,uid,monkeypatch);peer=pair(p,other,monkeypatch)
    row=next(x for x in window(device)['tasks'] if x['day']==str(first))
    assert replay(device,row['grant'],'rotation-done-001')=='applied'
    done=next(x for x in window(device)['tasks'] if x['id']==row['id'])
    assert done['undo_grant'] and done['completed_by']==uid
    assert replay(peer,done['undo_grant'],'rotation-foreign-001')=='conflict'
    assert replay(device,done['undo_grant'],'rotation-undo-001')=='applied'
    assert replay(device,done['undo_grant'],'rotation-undo-001')=='applied'
    assert replay(device,row['grant'],'rotation-old-done-001')=='conflict'
    reopened=next(x for x in window(device)['tasks'] if x['id']==row['id'])
    assert replay(device,reopened['grant'],'rotation-done-002')=='applied'
    done=next(x for x in window(device)['tasks'] if x['id']==row['id'])
    assert p.put('/api/tasks/'+str(tid),json={**body,'user_ids':[other]}).status_code==200
    assert replay(device,done['undo_grant'],'rotation-changed-001')=='conflict'
    assert not next(x for x in window(device)['tasks'] if x['id']==row['id']).get('undo_grant')
    with db.tx() as c:
        assert c.execute('SELECT completed_by FROM occurrences WHERE id=?',(row['id'],)).fetchone()[0]==uid


def test_offline_undo_rotation_rejects_changed_custody_of_other_participant(clients,monkeypatch):
    from test_custody_tasks import home,period
    p=clients;first=date.fromisoformat(db.today())
    uid=create_child(p,'Alex');other=create_child(p,'Casey')
    h=home(p,uid,'A')
    tid,_=make_task(p,[uid,other],mode='rotation',title='Rotation context')
    assert p.put(f'/api/planner/task-context/{tid}',json={'child_id':uid,'home_id':h}).status_code==200
    device=pair(p,other,monkeypatch)
    row=next(x for x in window(device)['tasks'] if x['day']==str(first))
    assert replay(device,row['grant'],'rotation-fallback-done')=='applied'
    done=next(x for x in window(device)['tasks'] if x['id']==row['id'])
    assert done['undo_grant']
    period(p,uid,h,first,1)
    assert replay(device,done['undo_grant'],'rotation-fallback-stale')=='conflict'
    assert not next(x for x in window(device)['tasks'] if x['id']==row['id']).get('undo_grant')


def test_safe_replay_contract_and_shared_receipts(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');make_task(p,[uid])
    device=pair(p,uid,monkeypatch)
    assert device.get(BASE+'/status').json()['replay_contract']=='safe-v1'
    snapshot=window(device)
    assert snapshot['replay_contract']=='safe-v1'
    row=snapshot['tasks'][0]
    op={'id':'safe-contract-001','grant':row['grant']}
    assert p.post(BASE+'/replay-safe-v1',json={'ops':[op]}).status_code==403
    response=device.post(BASE+'/replay-safe-v1',json={'ops':[op]})
    assert response.status_code==200,response.text
    assert response.json()==[{'id':op['id'],'status':'applied'}]
    assert device.post(BASE+'/replay',json={'ops':[op]}).json()==response.json()
    with db.tx() as c:
        assert c.execute("SELECT COUNT(*) FROM sync_ops WHERE user_id=? AND op_id=?",(uid,'v1:'+op['id'])).fetchone()[0]==1
        assert c.execute("SELECT COUNT(*) FROM history_log WHERE entity_id=? AND action='offline:complete'",(row['id'],)).fetchone()[0]==1


def test_partial_checklist_payload_does_not_consume_receipt(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');tid,_=make_task(p,[uid])
    assert p.put('/api/family/task-options/'+str(tid),json={'steps':['Pencil']}).status_code==200
    device=pair(p,uid,monkeypatch)
    row=window(device)['tasks'][0]
    op={'id':'partial-client-001','grant':row['checklist_grant']}
    for partial in ({'steps':[True]},{'finish':True},{}):
        r=device.post(BASE+'/replay',json={'ops':[{**op,**partial}]})
        assert r.status_code==200,r.text
        assert r.json()[0]['status']=='upgrade_required'
    with db.tx() as c:
        assert not c.execute("SELECT 1 FROM sync_ops WHERE user_id=? AND op_id=?",(uid,'v1:'+op['id'])).fetchone()
    complete=device.post(BASE+'/replay-safe-v1',json={'ops':[{**op,'steps':[True],'finish':True}]})
    assert complete.json()[0]['status']=='applied'


def test_offline_snapshot_contains_only_child_presentation_options(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex')
    device=pair(p,uid,monkeypatch)
    options={'palette':'ocean','sound':True,'animations':False,'large_text':True,'encouragements':False,
             'avatar':'cat','offline':True,'offline_days':7}
    assert device.put('/api/family/options',json=options).status_code==200
    look=window(device)['appearance']
    assert look=={k:options[k] for k in ('palette','sound','animations','large_text','encouragements')}

def test_structured_checklist_grants_scoped_retry_and_independent_lines(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey')
    day=(date.fromisoformat(db.today())+timedelta(days=1)).isoformat()
    raw={'child_id':uid,'title':'Trip','repeat':{'start':day},'start_time':'18:00','end_time':'19:00','end_day_offset':0}
    response=p.post('/api/planner/series',json=raw);assert response.status_code==200,response.text
    eid=response.json()['id']
    base='/api/family/structured-packing'
    materials=[p.post(base+'/materials',json={'name':name}).json() for name in ('Bottle','Boots')]
    model=p.post(base+'/models',json={'name':'Trip','lines':[{'material_id':m['id'],'material_revision':m['revision'],'quantity':2} for m in materials]}).json()
    path='/api/family/event-checklists'
    body={'model_id':model['id'],'child_ids':[uid],'include_recurring':True,'occurrences':[{'event_id':eid,'day':day}]}
    preview=p.post(path+'/review',json=body);assert preview.status_code==200,preview.text
    confirmed=p.post(path+'/review',json={**body,'confirm':True,'revision':preview.json()['revision']})
    assert confirmed.status_code==200,confirmed.text
    sid=confirmed.json()['ids'][0]
    device=pair(p,uid,monkeypatch);second=pair(p,uid,monkeypatch);foreign=pair(p,other,monkeypatch)
    row=next(row for row in window(device)['structured_checklists'] if row['kind']=='event' and row['id']==sid)
    assert row['event_id']==eid and row['event_day']==day
    assert len(row['lines'])==2 and all(line['grant'] for line in row['lines'])
    assert not window(foreign)['structured_checklists']
    readonly=p.post(BASE+'/parent-window');assert readonly.status_code==200,readonly.text
    assert all('grant' not in line for row in readonly.json()['structured_checklists'] for line in row['lines'])
    def send(client,grant,id,checked=True):
        response=client.post(BASE+'/replay-safe-v1',json={'ops':[{'id':id,'grant':grant,'checked':checked}]})
        assert response.status_code==200,response.text
        return response.json()[0]['status']
    first,second_line=[line['grant'] for line in row['lines']]
    assert send(second,first,'structured-foreign-001')=='conflict'
    response=device.post(BASE+'/replay-safe-v1',json={'ops':[{'id':'structured-check-001','grant':first}]})
    assert response.json()[0]['status']=='upgrade_required'
    assert send(device,first,'structured-check-001')=='applied'
    assert send(device,first,'structured-check-001')=='applied'
    assert send(device,first,'structured-check-002',False)=='conflict'
    assert send(device,second_line,'structured-check-003')=='applied'
    with db.tx() as c:
        assert c.execute('SELECT COUNT(*) FROM event_checklist_lines WHERE checklist_id=? AND checked=1',(sid,)).fetchone()[0]==2
        assert c.execute('SELECT COUNT(*) FROM event_checklist_history WHERE checklist_id=?',(sid,)).fetchone()[0]==2
    new=next(row for row in window(device)['structured_checklists'] if row['kind']=='event' and row['id']==sid)
    assert p.post(path+'/'+str(sid)+'/cancel',json={'revision':3}).status_code==200
    assert send(device,new['lines'][0]['grant'],'structured-check-004',False)=='conflict'


def test_offline_readiness_rejects_series_and_options_aba(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');today=db.today()
    event={'child_id':uid,'title':'Training','kind':'activity','repeat':{'start':today,'frequency':'weekly'},
           'start_time':'18:00','end_time':'19:00','end_day_offset':0,'travel':20,'preparation':10}
    eid=p.post('/api/planner/series',json=event).json()['id']
    device=pair(p,uid,monkeypatch)
    def grant(anchor):
        return next(x['grant'] for row in window(device)['events'] if row['id']==eid
                    for x in row['readiness'] if x['anchor']==anchor)
    old=grant('preparation')
    for title in ('Temporary title','Training'):
        assert p.put(f'/api/planner/series/{eid}',json={**event,'title':title}).status_code==200
    assert replay(device,old,'ready-series-aba-001')=='conflict'
    old=grant('departure')
    for travel in (30,0):
        # A home-independent pickup option can change the event context without
        # altering series JSON. The old review must still be invalidated.
        assert p.put(f'/api/family/event-options/{eid}',json={'pickup_minutes':travel}).status_code==200
    assert replay(device,old,'ready-options-aba-001')=='conflict'
    fresh=grant('preparation')
    from test_occurrence_edits import edit
    edit(p,eid,date.fromisoformat(today)+timedelta(days=7),title='Unrelated occurrence')
    assert replay(device,fresh,'ready-series-fresh-001')=='applied'
