"""D31-01: an earlier intention must not revive with a restored stay."""
import pytest
from kidontrack import db
from test_app import clients, create_child, make_task
from test_occurrence_edits import series, cancel, restore
from test_occurrence_text import change
from test_offline_window import pair, window, replay
from test_task_freshness import send


def current(device, title):
    return next((row for row in window(device)['tasks']
                 if row['day']==db.today() and row['title']==title), None)


@pytest.mark.parametrize('kind', ['explicit', 'profile'])
@pytest.mark.parametrize('checklist', [False, True])
def test_first_delivery_after_stay_returns(clients, monkeypatch, kind, checklist):
    p=clients; uid=create_child(p,'Alex'); peer=create_child(p,'Casey'); day=db.today()
    eid,body=series(p,uid,day,kind='stage',start_time='09:00',end_time='16:00',material=[])
    tid,_=make_task(p,[uid],title='Stay task',due_time='13:00')
    make_task(p,[peer],title='Independent')
    options={'stay_event_id':eid} if kind=='explicit' else {'stay_kinds':['stage']}
    if checklist: options['steps']=['One']
    assert p.put(f'/api/family/task-options/{tid}',json=options).status_code==200
    assert p.put(f'/api/family/event-options/{eid}',json={'routine':'replace'}).status_code==200
    device=pair(p,uid,monkeypatch); sibling=pair(p,peer,monkeypatch)
    old=current(device,'Stay task'); other=current(sibling,'Independent')
    assert old is not None
    assert p.put(f'/api/planner/series/{eid}',json={**body,'kind':'activity'}).status_code==200
    assert current(device,'Stay task') is None
    assert p.put(f'/api/planner/series/{eid}',json=body).status_code==200
    db.init()
    fresh=current(device,'Stay task')
    assert fresh['id']==old['id']
    assert send(device,old,'stay-return-001',checklist)=='conflict'
    with db.tx() as c:
        assert c.execute('SELECT completed_by FROM occurrences WHERE id=?',(old['id'],)).fetchone()[0] is None
        assert not c.execute('SELECT 1 FROM task_steps WHERE occurrence_id=? AND done=1',(old['id'],)).fetchone()
    change(p,f'/api/family/free-text/event/{eid}','nl','Stage NL')
    assert replay(sibling,other['grant'],'stay-peer-001')=='applied'
    series(p,peer,day,kind='camp',start_time='09:00',end_time='16:00')
    assert send(device,fresh,'stay-fresh-001',checklist)=='applied'
    assert p.put(f'/api/planner/series/{eid}',json={**body,'kind':'activity'}).status_code==200
    assert send(device,fresh,'stay-fresh-001',checklist)=='applied'


@pytest.mark.parametrize('transition', ['cancel', 'routine', 'ordinary', 'shared'])
def test_other_stay_admission_transitions(clients, monkeypatch, transition):
    p=clients; uid=create_child(p,'Alex'); peer=create_child(p,'Casey'); day=db.today()
    eid,_=series(p,uid,day,kind='stage',start_time='09:00',end_time='16:00',material=[])
    ordinary=transition=='ordinary'
    tid,_=make_task(p,[uid,peer] if transition=='shared' else [uid],title='Task',due_time='13:00',
                    mode='shared' if transition=='shared' else 'individual')
    if not ordinary:
        assert p.put(f'/api/family/task-options/{tid}',json={'stay_kinds':['stage']}).status_code==200
    if not ordinary:
        assert p.put(f'/api/family/event-options/{eid}',json={'routine':'replace'}).status_code==200
    device=pair(p,uid,monkeypatch)
    old=current(device,'Task')
    assert old is not None
    if transition=='cancel':
        from datetime import date
        cancel(p,eid,date.fromisoformat(day))
        assert current(device,'Task') is None
        restore(p,eid,date.fromisoformat(day))
    else:
        away,back=('replace','normal') if ordinary else ('normal','replace')
        assert p.put(f'/api/family/event-options/{eid}',json={'routine':away}).status_code==200
        assert current(device,'Task') is None
        assert p.put(f'/api/family/event-options/{eid}',json={'routine':back}).status_code==200
    db.init()
    assert replay(device,old['grant'],'stay-other-001')=='conflict'
    fresh=current(device,'Task')
    assert fresh['id']==old['id']
    # No-op saves and unrelated activity edits cannot revoke this grant.
    assert p.put(f'/api/family/event-options/{eid}',json={'routine':'normal' if ordinary else 'replace'}).status_code==200
    series(p,uid,day,kind='activity')
    assert replay(device,fresh['grant'],'stay-other-fresh-001')=='applied'


def test_stay_policy_transactional_and_window_memo(clients, monkeypatch):
    from kidontrack import stay_freshness
    p=clients; uid=create_child(p,'Alex'); day=db.today()
    eid,_=series(p,uid,day,kind='stage',start_time='09:00',end_time='16:00')
    make_task(p,[uid],title='One'); make_task(p,[uid],title='Two')
    device=pair(p,uid,monkeypatch)
    with db.tx() as c: before=stay_freshness.revision(c,uid)
    with pytest.raises(RuntimeError):
        with db.tx(True) as c:
            c.execute('UPDATE events SET archived=1 WHERE id=?',(eid,))
            assert stay_freshness.revision(c,uid)!=before
            raise RuntimeError('rollback')
    with db.tx() as c: assert stay_freshness.revision(c,uid)==before
    calls=[]; original=stay_freshness.revision
    def counted(c, child):
        calls.append(child)
        return original(c,child)
    monkeypatch.setattr(stay_freshness,'revision',counted)
    assert len(window(device)['tasks'])==60
    assert calls==[uid]


def test_anchored_task_crosses_stay_boundary_and_returns(clients, monkeypatch):
    p=clients;uid=create_child(p,'Alex');day=db.today()
    eid,_=series(p,uid,day,kind='stage',start_time='09:00',end_time='16:00',material=[])
    anchor,body=series(p,uid,day,kind='activity',start_time='13:00',end_time='14:00',material=[])
    tid,_=make_task(p,[uid],title='Anchored')
    assert p.put(f'/api/family/task-options/{tid}',json={'stay_event_id':eid,'event_id':anchor,'anchor':'start'}).status_code==200
    device=pair(p,uid,monkeypatch);old=current(device,'Anchored')
    assert old is not None
    assert p.put(f'/api/planner/series/{anchor}',json={**body,'start_time':'18:00','end_time':'19:00'}).status_code==200
    assert current(device,'Anchored') is None
    assert p.put(f'/api/planner/series/{anchor}',json=body).status_code==200
    assert replay(device,old['grant'],'stay-anchor-old-001')=='conflict'
    assert replay(device,current(device,'Anchored')['grant'],'stay-anchor-fresh-001')=='applied'


def test_home_scoped_stay_custody_return(clients, monkeypatch):
    from test_spec_acceptance import home, rule
    p=clients;uid=create_child(p,'Alex');day=db.today()
    a=home(p,uid,'A');b=home(p,uid,'B')
    rule(p,uid,a,{'start':day},'00:00','00:00',1)
    eid,_=series(p,uid,day,kind='stage',home_id=a,start_time='09:00',end_time='16:00')
    tid,_=make_task(p,[uid],title='Scoped stay',due_time='13:00')
    assert p.put(f'/api/family/task-options/{tid}',json={'stay_event_id':eid}).status_code==200
    device=pair(p,uid,monkeypatch);old=current(device,'Scoped stay')
    assert old is not None
    switch=rule(p,uid,b,{'start':day},'00:00','00:00',1,priority=20)
    assert current(device,'Scoped stay') is None
    assert p.delete(f'/api/planner/custody/{switch}').status_code==200
    assert replay(device,old['grant'],'stay-home-old-001')=='conflict'
    assert replay(device,current(device,'Scoped stay')['grant'],'stay-home-fresh-001')=='applied'
