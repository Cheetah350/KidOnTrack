"""Regression scenarios for obsolete task grants after policy ABA transitions."""
import pytest
from kidontrack import db
from test_app import clients, create_child, make_task
from test_offline_window import BASE, pair, window, replay
from test_spec_acceptance import home, rule
from test_custody_tasks import enable


def today_row(device,title):
    return next(row for row in window(device)['tasks'] if row['day']==db.today() and row['title']==title)


def replay_case(device,grant,case):
    return replay(device,grant,'scope-case-'+case)


def send(device,row,op,checklist):
    op='scope-case-'+op
    if not checklist:
        return replay(device,row['grant'],op)
    response=device.post(BASE+'/replay-safe-v1',json={'ops':[
        {'id':op,'grant':row['checklist_grant'],'steps':[True],'finish':True}]})
    assert response.status_code==200,response.text
    return response.json()[0]['status']


@pytest.mark.parametrize('checklist',[False,True])
def test_assignment_aba_rejects_first_delivery(clients,monkeypatch,checklist):
    p=clients;uid=create_child(p,'Alex');peer=create_child(p,'Casey')
    tid,body=make_task(p,[uid],title='Assigned')
    make_task(p,[peer],title='Independent')
    if checklist:
        assert p.put(f'/api/family/task-options/{tid}',json={'steps':['One']}).status_code==200
    device=pair(p,uid,monkeypatch);sibling=pair(p,peer,monkeypatch)
    old=today_row(device,'Assigned');other=today_row(sibling,'Independent')
    assert p.put(f'/api/tasks/{tid}',json={**body,'user_ids':[peer]}).status_code==200
    # Exercise both a first delivery after the return and a prior rejected request.
    if checklist:
        assert send(device,old,'away',checklist)=='conflict'
    assert p.put(f'/api/tasks/{tid}',json=body).status_code==200
    assert send(device,old,'return',checklist)=='conflict'
    with db.tx() as c:
        assert c.execute('SELECT completed_at FROM occurrences WHERE id=?',(old['id'],)).fetchone()[0] is None
    fresh=today_row(device,'Assigned')
    assert fresh['id']==old['id']
    # Unchanged save must not rotate a capability.
    assert p.put(f'/api/tasks/{tid}',json=body).status_code==200
    assert send(device,fresh,'fresh',checklist)=='applied'
    assert p.put(f'/api/tasks/{tid}',json={**body,'user_ids':[peer]}).status_code==200
    assert send(device,fresh,'fresh',checklist)=='applied'
    assert replay_case(sibling,other['grant'],'peer')=='applied'


@pytest.mark.parametrize('per_period',[False,True])
def test_custody_aba_rejects_first_delivery(clients,monkeypatch,per_period):
    p=clients;uid=create_child(p,'Alex');peer=create_child(p,'Casey');day=db.today()
    a=home(p,uid,'A');b=home(p,uid,'B');ph=home(p,peer,'Peer')
    rule(p,uid,a,{'start':day},'00:00','00:00',3)
    rule(p,peer,ph,{'start':day},'00:00','00:00',3)
    tid,_=make_task(p,[uid],title='Scoped');other_id,_=make_task(p,[peer],title='Independent')
    if per_period:
        enable(p,tid);enable(p,other_id)
    else:
        assert p.put(f'/api/planner/task-context/{tid}',json={'child_id':uid,'home_id':a}).status_code==200
        assert p.put(f'/api/planner/task-context/{other_id}',json={'child_id':peer,'home_id':ph}).status_code==200
    device=pair(p,uid,monkeypatch);sibling=pair(p,peer,monkeypatch)
    old=today_row(device,'Scoped');other=today_row(sibling,'Independent')
    # For period tasks the old home snapshot no longer matches even if another
    # period is currently eligible. For ordinary tasks the home filter denies it.
    switch=rule(p,uid,b,{'start':day},'00:00','00:00',1,priority=20)
    if not per_period:
        assert replay_case(device,old['grant'],'away')=='conflict'
    assert p.delete(f'/api/planner/custody/{switch}').status_code==200
    assert replay_case(device,old['grant'],'return')=='conflict'
    with db.tx() as c:
        assert c.execute('SELECT completed_at FROM occurrences WHERE id=?',(old['id'],)).fetchone()[0] is None
    fresh=today_row(device,'Scoped')
    assert fresh['id']==old['id']
    assert replay_case(device,fresh['grant'],'fresh')=='applied'
    rule(p,uid,b,{'start':day},'00:00','00:00',1,priority=20)
    assert replay_case(device,fresh['grant'],'fresh')=='applied'
    assert replay_case(sibling,other['grant'],'peer')=='applied'


def test_task_policy_generation_is_transactional_and_text_independent(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');tid,body=make_task(p,[uid],title='Original')
    def version(c):
        return c.execute('SELECT version FROM task_policy_versions WHERE task_id=?',(tid,)).fetchone()[0]
    with db.tx() as c:
        initial=version(c)
    device=pair(p,uid,monkeypatch);row=today_row(device,'Original')
    path=f'/api/family/task-text/{tid}'
    assert p.put(path+'/fr',json={'revision':p.get(path).json()['revision'],'title':'Traduit'}).status_code==200
    with db.tx() as c:
        assert version(c)==initial
    assert p.put(f'/api/tasks/{tid}',json={**body,'title':'Changed'}).status_code==200
    assert p.put(f'/api/tasks/{tid}',json=body).status_code==200
    assert replay_case(device,row['grant'],'old')=='conflict'
    with db.tx() as c:
        changed=version(c)
        assert changed>initial
    with pytest.raises(RuntimeError):
        with db.tx(True) as c:
            c.execute('UPDATE tasks SET title=? WHERE id=?',('Rollback',tid))
            assert version(c)>changed
            raise RuntimeError('Rollback fixture')
    db.init()
    with db.tx() as c:
        assert version(c)==changed
        assert c.execute('SELECT title FROM tasks WHERE id=?',(tid,)).fetchone()[0]=='Original'
    fresh=today_row(device,'Original')
    assert p.put(path+'/fr',json={'revision':p.get(path).json()['revision'],'title':''}).status_code==200
    assert replay_case(device,fresh['grant'],'fresh')=='applied'
