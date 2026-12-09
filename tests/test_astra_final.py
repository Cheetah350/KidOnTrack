"""Independent gate findings G01/G02/G03/G05, synthetic API and SQLite."""
import json
from datetime import date
from kidontrack import db, offline_window, task_text
from test_app import clients, create_child, make_task
from test_offline_window import pair, window, replay, BASE
from test_occurrence_edits import series
from test_spec_acceptance import home, rule


def packing(device, grant, op, checked=True):
    r = device.post(BASE+'/replay-safe-v1', json={'ops':[{'id':op,'grant':grant,'checked':checked}]})
    assert r.status_code == 200, r.text
    return r.json()[0]['status']


def test_g01_packing_custody_aba_receipt_and_sibling(clients,monkeypatch):
    p=clients; uid=create_child(p,'Alex'); peer=create_child(p,'Casey'); today=db.today()
    a=home(p,uid,'A'); b=home(p,uid,'B'); ph=home(p,peer,'Peer')
    rule(p,uid,a,{'start':today},'00:00','00:00',1)
    rule(p,peer,ph,{'start':today},'00:00','00:00',1)
    eid,_=series(p,uid,today,home_id=a,material=['Boots','Coat'])
    pid,_=series(p,peer,today,home_id=ph)
    device=pair(p,uid,monkeypatch); sibling=pair(p,peer,monkeypatch)
    def grants(dev,event):
        return {x['name']:x['grant'] for row in window(dev)['events'] if row['id']==event and row['day']==today for x in row['material']}
    old=grants(device,eid); peer_token=grants(sibling,pid)['Boots']
    # Pre-upgrade scoped grants lack custody freshness: refuse safely even
    # if current visibility matches. Already received operations stay idempotent.
    from kidontrack.event_occurrences import visible
    from kidontrack.series_history import occurrence_revision
    with db.tx() as c:
        event=visible(c,uid,eid,date.fromisoformat(today))
        fields=[event[k] for k in ('id','day','title','start','end','departure','preparation','home_id')]
        fields += [[m['name'] for m in event['material']],occurrence_revision(c,eid,today)]
        old_revision=db.digest(json.dumps(fields,ensure_ascii=False,separators=(',',':')))
        expires=json.loads(offline_window._decode(old['Boots'].split('.')[0]))[-1]
        session=c.execute('SELECT token_hash FROM sessions WHERE user_id=? AND paired=1',(uid,)).fetchone()[0]
        material=next(m for m in event['material'] if m['name']=='Boots')
        legacy=offline_window._packing_grant(offline_window._key(c),session,event,material,expires,old_revision)
    assert packing(device,old['Coat'],'g01-receipt-original')=='applied'
    switch=rule(p,uid,b,{'start':today},'00:00','00:00',1,priority=20)
    assert packing(device,old['Boots'],'g01-away-conflict')=='conflict'
    assert p.delete(f'/api/planner/custody/{switch}').status_code==200
    assert packing(device,old['Boots'],'g01-return-conflict')=='conflict'
    assert packing(device,legacy,'g01-preupgrade-conflict')=='conflict'
    assert packing(device,old['Coat'],'g01-receipt-original')=='applied'
    assert packing(sibling,peer_token,'g01-sibling-applied')=='applied'
    assert packing(device,grants(device,eid)['Boots'],'g01-fresh-applied')=='applied'
    with db.tx() as c:
        assert c.execute('SELECT count(*) FROM packing_checks WHERE event_id=? AND checked=1',(eid,)).fetchone()[0]==2


def test_g02_text_revision_never_reuses_old_editor(clients):
    p=clients; uid=create_child(p,'Alex'); tid,body=make_task(p,[uid]); path=f'/api/family/task-text/{tid}'
    initial=p.get(path).json()['revision']
    def edit(rev,title=''):
        return p.put(path+'/fr',json={'revision':rev,'title':title})
    assert edit(initial,'French').status_code==200
    current=p.get(path).json()['revision']
    assert edit(current).status_code==200
    assert edit(initial,'Stale').status_code==409
    before=p.get(path).json()['revision']
    assert p.put(f'/api/tasks/{tid}',json={**body,'title':'Other source'}).status_code==200
    assert p.put(f'/api/tasks/{tid}',json=body).status_code==200
    assert edit(before,'Stale source').status_code==409
    before=p.get(path).json()['revision']
    assert p.put(f'/api/family/task-options/{tid}',json={'steps':['One']}).status_code==200
    assert p.put(f'/api/family/task-options/{tid}',json={'steps':[]}).status_code==200
    assert edit(before,'Stale steps').status_code==409
    assert edit(p.get(path).json()['revision'],'Fresh').status_code==200


def test_g03_translation_only_completion_and_checklist(clients,monkeypatch):
    p=clients; uid=create_child(p,'Alex'); peer=create_child(p,'Casey')
    ids={}
    for title in ('Plain','Checklist','Removed','Changed steps','Changed member','Changed original'):
        ids[title]=make_task(p,[uid],title=title)[0]
    for title in ('Checklist','Changed steps'):
        assert p.put(f'/api/family/task-options/{ids[title]}',json={'steps':['One']}).status_code==200
    def edit(title,translation):
        path=f'/api/family/task-text/{ids[title]}'
        r=p.put(path+'/de',json={'revision':p.get(path).json()['revision'],'title':translation})
        assert r.status_code==200,r.text
    edit('Removed','Vorher')
    device=pair(p,uid,monkeypatch); today=db.today()
    rows={r['title']:r for r in window(device)['tasks'] if r['day']==today}
    edit('Plain','Neu');edit('Checklist','Liste');edit('Removed','')
    edit('Changed steps','Liste');edit('Changed member','Neu');edit('Changed original','Neu')
    assert p.put(f'/api/family/task-options/{ids["Changed steps"]}',json={'steps':['Two']}).status_code==200
    def change(title,**changes):
        row=next(x for x in p.get('/api/tasks').json() if x['id']==ids[title])
        return p.put(f'/api/tasks/{ids[title]}',json={**row,**changes})
    assert change('Changed member',user_ids=[peer]).status_code==200
    assert change('Changed original',description='Changed').status_code==200
    def check(title,op):
        r=device.post(BASE+'/replay-safe-v1',json={'ops':[{'id':op,'grant':rows[title]['checklist_grant'],'steps':[True],'finish':True}]})
        assert r.status_code==200,r.text
        return r.json()[0]['status']
    for title in ('Plain','Removed'):
        token=rows[title]['grant']; op='g03-complete-'+title.lower()
        assert replay(device,token,op)=='applied'
        assert replay(device,token,op)=='applied'
        assert replay(device,token,op+'-new')=='conflict'
    assert check('Checklist','g03-checklist-001')=='applied'
    assert check('Changed steps','g03-steps-conflict')=='conflict'
    assert replay(device,rows['Changed member']['grant'],'g03-member-conflict')=='conflict'
    assert replay(device,rows['Changed original']['grant'],'g03-source-conflict')=='conflict'


def test_g03_custody_completion_and_undo_ignore_manual_text(clients,monkeypatch):
    from test_custody_tasks import period,enable
    p=clients; uid=create_child(p,'Alex'); today=date.fromisoformat(db.today())
    a=home(p,uid,'Home');period(p,uid,a,today,3)
    tid,_=make_task(p,[uid],title='Once per stay');enable(p,tid)
    device=pair(p,uid,monkeypatch); row=window(device)['tasks'][0];path=f'/api/family/task-text/{tid}'
    def edit(title):
        assert p.put(path+'/de',json={'revision':p.get(path).json()['revision'],'title':title}).status_code==200
    edit('Neu');assert replay(device,row['grant'],'g03-custody-001')=='applied'
    done=window(device)['tasks'][0]
    edit('');assert replay(device,done['undo_grant'],'g03-undo-001')=='applied'


def test_g03_raw_snapshot_compatibility_requires_freshness(clients,monkeypatch):
    p=clients; uid=create_child(p,'Alex'); tid,_=make_task(p,[uid]); path=f'/api/family/task-text/{tid}'
    assert p.put(path+'/nl',json={'revision':p.get(path).json()['revision'],'title':'Tas'}).status_code==200
    device=pair(p,uid,monkeypatch); row=window(device)['tasks'][0]
    # Raw presentation compatibility is retained only with proven policy freshness.
    raw=offline_window._decode(row['grant'].split('.')[0]); version,oid,day,_,expires=json.loads(raw)
    with db.tx() as c:
        session=c.execute('SELECT token_hash FROM sessions WHERE user_id=? AND paired=1',(uid,)).fetchone()[0]
        occurrence=c.execute('SELECT * FROM occurrences WHERE id=?',(oid,)).fetchone()
        raw_bound=offline_window._grant(offline_window._key(c),session,occurrence,db.occurrence_revision(c,occurrence,legacy_text=True),expires,version=version)
        # Reconstruct the genuine pre-generation raw-snapshot hash (base 1b1bc5d).
        fields=('id','task_id','day','slot','title','description','routine_name','start_time',
                'due_time','routine_position','position','mode','completed_at','completed_by','archived','catalog_key','catalog_snapshot','custody_snapshot')
        fields+=tuple(k for k in ('routine_system_key','undo_revision') if occurrence[k] is not None)
        members=[r[0] for r in c.execute('SELECT user_id FROM occurrence_users WHERE occurrence_id=? ORDER BY user_id',(oid,))]
        steps=[list(r) for r in c.execute('SELECT step,done FROM task_steps WHERE occurrence_id=? ORDER BY rowid',(oid,))]
        previous=db.digest(json.dumps([[occurrence[k] for k in fields],members,steps],ensure_ascii=False,separators=(',',':')))
        old=offline_window._grant(offline_window._key(c),session,occurrence,previous,expires,version=version)
    assert raw_bound!=row['grant'] and old!=raw_bound
    assert replay(device,old,'pre-generation')=='conflict'
    assert replay(device,raw_bound,'g03-preupgrade-001')=='applied'


def test_g05_description_original_and_projection_budget(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex'); tid,_=make_task(p,[uid],description='Original instruction')
    device=pair(p,uid,monkeypatch); original=window(device)['tasks'][0]
    assert original['description']=='Original instruction'
    path=f'/api/family/task-text/{tid}'
    assert p.put(path+'/fr',json={'revision':p.get(path).json()['revision'],'description':'Texte français'}).status_code==200
    assert device.put('/api/preferences',json={'language':'nl'}).status_code==200
    full=window(device);fresh=full['tasks'][0]; assert fresh['description']==original['description']
    projected={'role':'child','tasks':[dict(fresh)]};task_text.trim_window(projected)
    trimmed=projected['tasks'][0]
    assert projected['manual_text_limited'] and trimmed['description']==original['description']
    assert trimmed['catalog_snapshot'] is None and trimmed['id']==original['id'] and trimmed['grant']==fresh['grant']
    # Force the actual API window budget between original and expanded text.
    import copy
    reduced=copy.deepcopy(full);task_text.trim_window(reduced)
    budget=len(json.dumps(reduced,ensure_ascii=False).encode())+200
    assert budget<len(json.dumps(full,ensure_ascii=False).encode())
    monkeypatch.setattr(offline_window,'MAX_BYTES',budget)
    bounded=window(device)
    assert bounded['manual_text_limited']
    assert all(x['description']=='Original instruction' and x['catalog_snapshot'] is None for x in bounded['tasks'])
    assert len(json.dumps(bounded,ensure_ascii=False).encode())<=budget
    assert bounded['tasks'][0]['id']==original['id']
