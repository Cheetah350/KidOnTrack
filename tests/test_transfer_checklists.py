"""Real API/SQLite contracts with deterministic custody segment and auth doubles."""
from contextlib import contextmanager
from datetime import datetime, date, time, timedelta, timezone
import sqlite3
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Header, HTTPException, Depends
from fastapi.testclient import TestClient
import pytest

from kidontrack import material_catalog as catalog, transfer_checklists as transfer

ZONE=ZoneInfo('Europe/Brussels')
NOW=datetime(2026,12,3,8,tzinfo=timezone.utc)
AT=datetime(2026,12,4,0,tzinfo=ZONE).astimezone(timezone.utc)
BASE='/transfer-checklists'


def boundary(day,zone):
    return datetime.combine(day,time.min,tzinfo=zone).astimezone(timezone.utc)


def segment(start,end,home=None,status='assigned'):
    return {'start':start.isoformat(),'end':end.isoformat(),'status':status,'home_id':home,
            **({'name':f'Home {home}'} if status=='assigned' else {})}


@pytest.fixture
def api(tmp_path):
    file=tmp_path/'fixture.sqlite'
    state={'now':NOW,'segments':{}}
    start=boundary(date(2026,12,2),ZONE);end=boundary(date(2027,1,5),ZONE)
    state['segments']={1:[segment(start,AT,11),segment(AT,end,12)],
                       2:[segment(start,AT,21),segment(AT,end,22)]}

    @contextmanager
    def tx(write=False):
        c=sqlite3.connect(file);c.row_factory=sqlite3.Row
        try:
            c.execute('PRAGMA foreign_keys=ON');c.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield c;c.commit()
        except BaseException:
            c.rollback();raise
        finally:
            c.close()

    with tx(True) as c:
        c.execute('CREATE TABLE users(id INTEGER PRIMARY KEY,name TEXT,role TEXT,active INT)')
        c.execute('CREATE TABLE homes(id INTEGER PRIMARY KEY,child_id INT REFERENCES users(id),name TEXT,archived INT)')
        c.execute('CREATE TABLE history_log(id INTEGER PRIMARY KEY,child_id INT,entity TEXT,entity_id INT,changed TEXT,data TEXT,action TEXT)')
        c.executemany('INSERT INTO users VALUES(?,?,?,1)',[(1,'Alex','child'),(2,'Casey','child'),(3,'Parent','parent')])
        c.executemany('INSERT INTO homes VALUES(?,?,?,0)',[(h,uid,f'Home {h}') for uid in (1,2) for h in (uid*10+1,uid*10+2)])
        catalog.migrate(c);transfer.migrate(c);transfer.migrate(c)
        from kidontrack import transfer_rules
        transfer_rules.migrate(c)

    def actor(x_role:str=Header('parent')):
        return {'role':'parent' if x_role in ('parent','scoped') else 'child',
                'id':3 if x_role in ('parent','scoped') else int(x_role),'scoped':x_role=='scoped'}

    def parent(u=Depends(actor)):
        if u['role']!='parent' or u['scoped']:raise HTTPException(403)
        return u

    def child(c,uid):
        if not c.execute("SELECT 1 FROM users WHERE id=? AND role='child' AND active=1",(uid,)).fetchone():raise HTTPException(404)

    def home(c,uid,hid):
        if not c.execute('SELECT 1 FROM homes WHERE id=? AND child_id=? AND archived=0',(hid,uid)).fetchone():raise HTTPException(404)

    def preview(c,uid,first,last):
        lo,hi=boundary(first,ZONE),boundary(last+timedelta(days=1),ZONE)
        return [{**s,'start':max(lo,datetime.fromisoformat(s['start'])).isoformat(),
                 'end':min(hi,datetime.fromisoformat(s['end'])).isoformat()}
                for s in state['segments'][uid] if datetime.fromisoformat(s['start'])<hi and datetime.fromisoformat(s['end'])>lo]

    def context(c,uid,at):
        return next((s for s in state['segments'][uid] if datetime.fromisoformat(s['start'])<=at<datetime.fromisoformat(s['end'])),
                    {'status':'unassigned','home_id':None})

    planner=SimpleNamespace(require_child=child,require_home=home,day_boundary=boundary,preview_custody=preview,context_at=context)
    state['planner']=planner
    app=FastAPI();app.include_router(catalog.router(parent,tx));app.include_router(transfer.router(actor,parent,tx,planner,ZONE,lambda:state['now']))
    from fastapi import APIRouter
    from kidontrack import transfer_rules
    rules=APIRouter();transfer_rules.register(rules,parent,tx,planner,ZONE,lambda:state['now']);app.include_router(rules)
    client=TestClient(app)
    item=client.post('/structured-packing/materials',json={'name':'Bottle','category':'Sport'}).json()
    model=client.post('/structured-packing/models',json={'name':'Transfer','lines':[{'material_id':item['id'],'material_revision':item['revision'],'quantity':2}]}).json()
    return client,tx,state,item,model


def selected(client,model,children=(1,2)):
    body={'model_id':model['id'],'child_ids':list(children),'days':31}
    response=client.post(BASE+'/candidates',json=body)
    assert response.status_code==200,response.text
    rows=response.json()['transfers']
    return body,rows


def preview(client,model,children=(1,2)):
    body,rows=selected(client,model,children)
    body['transfers']=[x['key'] for x in rows]
    result=client.post(BASE+'/review',json=body)
    assert result.status_code==200,result.text
    return body,result.json()


def confirm(client,body,result):
    return client.post(BASE+'/review',json={**body,'confirm':True,'revision':result['revision']})


def listing(client,uid,role='parent'):
    return client.get(BASE,params={'child_id':uid,'first':'2026-12-03','last':'2026-12-10'},headers={'X-Role':role})


def test_preview_confirm_distinct_children_snapshots_and_permissions(api):
    client,tx,state,item,model=api
    body,result=preview(client,model)
    assert result['family_timezone']==ZONE.key
    assert [r['child_id'] for r in result['transfers']]==[1,2]
    assert all(r['at']==transfer.stamp(AT) for r in result['transfers'])
    assert listing(client,1).json()==[]
    assert client.post(BASE+'/review',json={**body,'confirm':True}).status_code==422
    response=confirm(client,body,result)
    assert response.status_code==200,response.text
    assert len(response.json()['ids'])==2
    assert confirm(client,body,result).status_code==409
    first=listing(client,1,'1').json()[0];second=listing(client,2,'2').json()[0]
    assert first['family_timezone']==second['family_timezone']==ZONE.key
    assert first['id']!=second['id'] and first['lines']==second['lines']==[{'material_id':item['id'],'name':'Bottle','category':'Sport','quantity':2,'checked':False}]
    assert listing(client,2,'1').status_code==403
    assert listing(client,1,'scoped').status_code==403
    assert client.post(BASE+'/candidates',json={k:v for k,v in body.items() if k!='transfers'},headers={'X-Role':'1'}).status_code==403
    assert client.put(BASE+f"/{second['id']}/check",json={'material_id':item['id'],'revision':1,'checked':True},headers={'X-Role':'1'}).status_code==404
    assert client.put(BASE+f"/{first['id']}/check",json={'material_id':item['id'],'revision':1,'checked':True}).status_code==403
    assert client.put('/structured-packing/materials/1',json={'name':'Changed','category':'New','revision':1}).status_code==200
    assert listing(client,1,'1').json()[0]['lines']==first['lines']


def test_stale_preview_and_archive_rejected_atomically(api):
    client,tx,state,item,model=api
    body,result=preview(client,model)
    with tx(True) as c:c.execute("INSERT INTO history_log(child_id,entity) VALUES(2,'custody')")
    assert confirm(client,body,result).status_code==409
    assert listing(client,1).json()==[] and listing(client,2).json()==[]
    body,result=preview(client,model)
    state['segments'][2][1]['start']=(AT+timedelta(minutes=1)).isoformat()
    assert confirm(client,body,result).status_code==409
    assert listing(client,1).json()==[]
    assert client.patch('/structured-packing/materials/1/archive',json={'revision':1,'archived':True}).status_code==200
    assert client.post(BASE+'/candidates',json={'child_ids':[1],'model_id':model['id']}).status_code==409


def test_child_check_revision_history_cancel_and_replacement(api):
    client,tx,state,item,model=api
    body,result=preview(client,model,(1,));response=confirm(client,body,result)
    id=response.json()['ids'][0];path=BASE+f'/{id}/check'
    data={'material_id':item['id'],'revision':1,'checked':True}
    checked=client.put(path,json=data,headers={'X-Role':'1'}).json()
    assert checked['revision']==2 and checked['lines'][0]['checked']
    assert client.put(path,json={**data,'checked':False},headers={'X-Role':'1'}).status_code==409
    assert client.put(path,json={**data,'revision':2},headers={'X-Role':'1'}).json()==checked
    assert client.put(path,json={**data,'revision':2,'material_id':999},headers={'X-Role':'1'}).status_code==422
    assert client.post(BASE+f'/{id}/cancel',json={'revision':1}).status_code==409
    cancelled=client.post(BASE+f'/{id}/cancel',json={'revision':2}).json()
    assert cancelled['cancelled'] and cancelled['lines'][0]['checked'] and cancelled['revision']==3
    assert client.put(path,json={**data,'revision':3,'checked':False},headers={'X-Role':'1'}).status_code==409
    body,new=preview(client,model,(1,))
    assert new['revision']!=result['revision']
    replacement=confirm(client,body,new).json()['ids'][0]
    assert replacement!=id
    with tx() as c:
        assert [tuple(x) for x in c.execute('SELECT material_id,checked,actor_id,revision FROM transfer_checklist_history ORDER BY id')]==[(1,1,1,2),(None,None,3,3)]
        assert not c.execute('PRAGMA foreign_key_check').fetchall()


def test_conflict_gap_and_same_home_not_transfer(api):
    client,tx,state,item,model=api
    start=state['segments'][1][0]['start'];end=state['segments'][1][1]['end']
    start,end=map(datetime.fromisoformat,(start,end))
    middle=AT+timedelta(hours=1)
    for segments in ([segment(start,AT,11),segment(AT,middle,None,'conflict'),segment(middle,end,12)],
                     [segment(start,AT,11),segment(middle,end,12)],
                     [segment(start,AT,11),segment(AT,end,11)]):
        state['segments'][1]=segments
        assert selected(client,model,(1,))[1]==[]


def test_changed_or_past_transfer_is_read_only(api):
    client,tx,state,item,model=api
    body,result=preview(client,model,(1,));id=confirm(client,body,result).json()['ids'][0]
    path=BASE+f'/{id}/check';data={'material_id':item['id'],'revision':1,'checked':True}
    state['segments'][1][1]['home_id']=11
    assert listing(client,1,'1').json()[0]['status']=='conflict'
    assert client.put(path,json=data,headers={'X-Role':'1'}).status_code==409
    state['now']=AT
    assert listing(client,1,'1').json()[0]['status']=='past'
    assert client.put(path,json=data,headers={'X-Role':'1'}).status_code==409
    assert client.post(BASE+f'/{id}/cancel',json={'revision':1}).status_code==409


def test_civil_range_and_dst_boundary(api):
    client,tx,state,item,model=api
    body={'model_id':model['id'],'child_ids':[1],'days':1}
    assert client.post(BASE+'/candidates',json=body).json()['transfers']==[]  # exclusive next midnight
    state['now']=datetime(2027,3,28,0,tzinfo=timezone.utc)
    start=boundary(date(2027,3,27),ZONE);end=boundary(date(2027,3,30),ZONE)
    instant=datetime(2027,3,28,3,30,tzinfo=ZONE).astimezone(timezone.utc)
    state['segments'][1]=[segment(start,instant,11),segment(instant,end,12)]
    result=client.post(BASE+'/candidates',json=body).json()['transfers']
    assert len(result)==1 and result[0]['at']==transfer.stamp(instant)
    assert instant.hour==1
    assert client.post(BASE+'/candidates',json={**body,'child_ids':[1,1]}).status_code==422


def test_catalogue_revision_and_inactive_child(api):
    client,tx,state,item,model=api
    body,result=preview(client,model,(1,))
    assert client.put('/structured-packing/models/1',json={'name':'Updated','revision':1,'lines':[
        {'material_id':item['id'],'material_revision':1,'quantity':3}]}).status_code==200
    assert confirm(client,body,result).status_code==409
    body,result=preview(client,model,(1,));id=confirm(client,body,result).json()['ids'][0]
    with tx(True) as c:c.execute('UPDATE users SET active=0 WHERE id=1')
    assert client.put(BASE+f'/{id}/check',json={'material_id':item['id'],'revision':1,'checked':True},headers={'X-Role':'1'}).status_code==404


def test_history_survives_cancellation_and_checks_scope(api):
    client,tx,state,item,model=api
    body,result=preview(client,model,(1,));id=confirm(client,body,result).json()['ids'][0]
    path=BASE+f'/{id}'
    empty=client.get(path+'/history',headers={'X-Role':'1'}).json()
    assert empty['revision']==1 and empty['entries']==[] and empty['before_revision'] is None
    data={'material_id':item['id'],'revision':1,'checked':True}
    assert client.put(path+'/check',json=data,headers={'X-Role':'1'}).status_code==200
    assert client.post(path+'/cancel',json={'revision':2}).status_code==200
    page=client.get(path+'/history',params={'limit':1},headers={'X-Role':'1'}).json()
    assert page['entries'][0]['action']=='cancel' and page['before_revision']==3
    next_page=client.get(path+'/history',params={'before_revision':3},headers={'X-Role':'1'}).json()
    assert next_page['entries'][0]['action']=='check' and next_page['entries'][0]['quantity']==2
    assert next_page['before_revision'] is None
    assert client.get(path+'/history',headers={'X-Role':'2'}).status_code==404
    assert client.get(path+'/history',headers={'X-Role':'scoped'}).status_code==403
    with tx(True) as c:c.execute('UPDATE users SET active=0 WHERE id=1')
    assert client.get(path+'/history',headers={'X-Role':'1'}).status_code==404
    assert len(client.get(path+'/history').json()['entries'])==2


def test_transfer_revision_survives_edit_revert_and_old_snapshots(api):
    client,tx,state,item,model=api
    body,result=preview(client,model,(1,));id=confirm(client,body,result).json()['ids'][0]
    path=BASE+f'/{id}/check';data={'material_id':item['id'],'revision':1,'checked':True}
    # The fixture returns identical boundaries, but the committed rule history changed.
    with tx(True) as c:c.execute("INSERT INTO history_log(child_id,entity) VALUES(1,'custody'),(1,'custody')")
    assert listing(client,1,'1').json()[0]['status']=='conflict'
    assert client.put(path,json=data,headers={'X-Role':'1'}).status_code==409
    assert client.post(BASE+f'/{id}/cancel',json={'revision':1}).status_code==200
    body,result=preview(client,model,(1,));id=confirm(client,body,result).json()['ids'][0]
    with tx(True) as c:c.execute('UPDATE transfer_checklists SET context_revision=NULL WHERE id=?',(id,))
    assert listing(client,1,'1').json()[-1]['status']=='conflict'


def test_transfer_page_and_exact_retry(api):
    client,tx,state,item,model=api
    body,result=preview(client,model);ids=confirm(client,body,result).json()['ids'];id=ids[0]
    path=BASE+f'/{id}/check';data={'material_id':item['id'],'revision':1,'checked':True}
    result=client.put(path,json=data,headers={'X-Role':'1'});assert result.status_code==200
    assert client.put(path,json=data,headers={'X-Role':'1'}).json()==result.json()
    assert client.put(path,json={**data,'checked':False},headers={'X-Role':'1'}).status_code==409
    with tx(True) as c:
        c.execute('UPDATE transfer_checklists SET cancelled=1 WHERE id=?',(id,))
        c.execute('''INSERT INTO transfer_checklists(child_id,at,from_home_id,to_home_id,from_name,to_name,
            model_id,model_revision,model_name,created,cancelled,context_revision)
            SELECT child_id,at,from_home_id,to_home_id,from_name,to_name,model_id,model_revision,model_name,created,1,context_revision
            FROM transfer_checklists WHERE id=?''',(id,))
        for _ in range(100):
            c.execute('''INSERT INTO transfer_checklists(child_id,at,from_home_id,to_home_id,from_name,to_name,
                model_id,model_revision,model_name,created,cancelled,context_revision)
                SELECT child_id,at,from_home_id,to_home_id,from_name,to_name,model_id,model_revision,model_name,created,1,context_revision
                FROM transfer_checklists WHERE id=?''',(id,))
        assert c.execute('SELECT COUNT(*) FROM transfer_checklist_history WHERE checklist_id=?',(id,)).fetchone()[0]==1
    params={'child_id':1,'first':'2026-12-03','last':'2026-12-10','limit':20}
    page=BASE+'/page';seen=[]
    while True:
        response=client.get(page,params=params,headers={'X-Role':'1'});assert response.status_code==200,response.text
        data=response.json();seen.extend(x['id'] for x in data['items'])
        if data['after_id'] is None:break
        params['after_id']=data['after_id']
    assert len(seen)==102 and len(set(seen))==102 and seen==sorted(seen)
    assert client.get(page,params={**params,'after_id':ids[1]},headers={'X-Role':'1'}).status_code==422
    assert client.get(page,params={**params,'child_id':2},headers={'X-Role':'1'}).status_code==403

def test_directional_transfer_rule_reminder_and_cancelled_snapshot(api):
    from kidontrack import transfer_rules
    client,tx,state,item,model=api
    pair={'child_id':1,'from_home_id':11,'to_home_id':12}
    path='/transfer-rule'
    assert client.get(path,params=pair,headers={'X-Role':'1'}).status_code==403
    assert client.get(path,params={**pair,'to_home_id':22}).status_code==404
    current=client.get(path,params=pair).json()
    body={**pair,'revision':current['revision'],'model_id':model['id'],'model_revision':model['revision'],'reminder_minutes':60}
    response=client.put(path,json=body);assert response.status_code==200,response.text
    rule=response.json();assert rule['active'] and len(rule['ids'])==1
    assert client.put(path,json=body).status_code==409
    assert not client.get(path,params={**pair,'from_home_id':12,'to_home_id':11}).json()['active']
    with tx(True) as c:
        assert transfer_rules.refill_all(c,state['planner'],state['now'],ZONE)==0
        jobs=[]
        due=AT-timedelta(minutes=60)
        transfer_rules.schedule(c,1,1,due,state['planner'],lambda c,sub,source,due,expiry:jobs.append((source,due,expiry)))
        assert len(jobs)==1
        source,when,_=jobs[0]
        stamp=lambda value:value.isoformat()
        assert transfer_rules.still_valid(c,source,1,{'due':stamp(when)},state['planner'],due,stamp)
        assert not transfer_rules.still_valid(c,source,2,{'due':stamp(when)},state['planner'],due,stamp)
    sid=rule['ids'][0]
    assert client.put(BASE+f'/{sid}/check',json={'material_id':item['id'],'revision':1,'checked':True},headers={'X-Role':'1'}).status_code==200
    with tx(True) as c:
        assert not transfer_rules.still_valid(c,source,1,{'due':stamp(when)},state['planner'],due,stamp)
    assert client.post(BASE+f'/{sid}/cancel',json={'revision':2}).status_code==200
    with tx(True) as c:
        assert transfer_rules.refill_all(c,state['planner'],state['now'],ZONE)==0
        c.execute("INSERT INTO history_log(child_id,entity) VALUES(1,'custody')")
    current=client.get(path,params=pair).json()
    assert not current['active']
    assert client.put(path,json={**pair,'revision':current['revision']}).status_code==200
    assert client.get('/transfer-rules',params={'child_id':1}).json()==[]
