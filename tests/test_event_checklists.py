"""Real FastAPI and SQLite, synthetic auth and event visibility/model fixtures."""
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta, timezone
import json
import sqlite3
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Header, HTTPException, Depends
from fastapi.testclient import TestClient
from pydantic import BaseModel
import pytest

from kidontrack import material_catalog as catalog, event_checklists as events

ZONE=ZoneInfo('Europe/Brussels')
NOW=datetime(2026,12,3,8,tzinfo=timezone.utc)
BASE='/event-checklists'


class Repeat(BaseModel):
    start:date
    frequency:str='once'
    excluded:list[date]=[]
    until:date|None=None
    def matches(self,day):
        delta=(day-self.start).days
        return (delta>=0 and day not in self.excluded and (self.until is None or day<=self.until)
                and (delta==0 if self.frequency=='once' else delta%7==0 if self.frequency=='weekly' else self.frequency=='daily'))


class Event(BaseModel):
    child_id:int
    title:str
    repeat:Repeat
    kind:str='activity'
    home_id:int|None=None
    start_time:time=time(18)
    timezone:str='Europe/Brussels'
    def bounds(self,day):
        start=datetime.combine(day,self.start_time,tzinfo=ZoneInfo(self.timezone)).astimezone(timezone.utc)
        return start,start+timedelta(hours=1)


def boundary(day,zone):
    return datetime.combine(day,time.min,tzinfo=zone).astimezone(timezone.utc)


def raw(uid=1,day='2026-12-04',**changes):
    return json.dumps({'child_id':uid,'title':'Trip','kind':'activity','repeat':{'start':day,'frequency':'once'},
                       'material':['Bottle'],**changes})


@pytest.fixture
def api(tmp_path):
    path=tmp_path/'fixture.sqlite'
    state={'now':NOW,'hidden':set()}
    @contextmanager
    def tx(write=False):
        c=sqlite3.connect(path);c.row_factory=sqlite3.Row
        try:
            c.execute('PRAGMA foreign_keys=ON');c.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield c;c.commit()
        except BaseException:
            c.rollback();raise
        finally:c.close()
    with tx(True) as c:
        c.execute('CREATE TABLE users(id INTEGER PRIMARY KEY,name TEXT,role TEXT,active INT)')
        c.execute('CREATE TABLE homes(id INTEGER PRIMARY KEY,child_id INT,archived INT)')
        c.execute('CREATE TABLE events(id INTEGER PRIMARY KEY,child_id INT REFERENCES users(id),data TEXT,archived INT)')
        c.execute('CREATE TABLE event_overrides(event_id INT,day TEXT,data TEXT)')
        c.execute('CREATE TABLE history_log(id INTEGER PRIMARY KEY,entity TEXT,entity_id INT,child_id INT,changed TEXT,data TEXT,action TEXT)')
        c.execute('CREATE TABLE event_options(event_id INTEGER PRIMARY KEY REFERENCES events(id),data TEXT NOT NULL)')
        c.execute("CREATE TRIGGER event_history BEFORE UPDATE ON events BEGIN INSERT INTO history_log(entity,entity_id) VALUES('event',OLD.id); END")
        c.execute('CREATE TABLE packing_checks(event_id INT,day TEXT,item TEXT,checked INT)')
        c.executemany('INSERT INTO users VALUES(?,?,?,1)',[(1,'Alex','child'),(2,'Casey','child'),(3,'Parent','parent')])
        c.executemany('INSERT INTO events VALUES(?,?,?,0)',[(1,1,raw()),(2,2,raw(2))])
        c.execute("INSERT INTO packing_checks VALUES(1,'2026-12-04','Bottle',1)")
        catalog.migrate(c);events.migrate(c);events.migrate(c)
    def actor(x_role:str=Header('parent')):
        return {'role':'parent' if x_role in ('parent','scoped') else 'child','id':3 if x_role in ('parent','scoped') else int(x_role),'scoped':x_role=='scoped'}
    def parent(u=Depends(actor)):
        if u['role']!='parent' or u['scoped']:raise HTTPException(403)
        return u
    def child(c,uid):
        if not c.execute("SELECT 1 FROM users WHERE id=? AND role='child' AND active=1",(uid,)).fetchone():raise HTTPException(404)
    def visible(c,uid,id,day):
        return id not in state['hidden']
    planner=SimpleNamespace(require_child=child,Event=Event,day_boundary=boundary)
    state['planner']=planner;state['visible']=visible
    app=FastAPI();app.include_router(catalog.router(parent,tx));app.include_router(events.router(actor,parent,tx,planner,visible,ZONE,lambda:state['now']))
    client=TestClient(app)
    materials=[client.post('/structured-packing/materials',json={'name':'Bottle','category':category}).json() for category in ('Sport','School')]
    model=client.post('/structured-packing/models',json={'name':'Trip','lines':[
        {'material_id':item['id'],'material_revision':item['revision'],'quantity':i+1} for i,item in enumerate(materials)]}).json()
    return client,tx,state,materials,model


def selection(model,children=(1,2)):
    return {'model_id':model['id'],'child_ids':list(children)}


def preview(client,model,ids=(1,2),children=(1,2)):
    body={**selection(model,children),'event_ids':list(ids)}
    response=client.post(BASE+'/review',json=body)
    assert response.status_code==200,response.text
    return body,response.json()


def confirm(client,body,result):
    return client.post(BASE+'/review',json={**body,'confirm':True,'revision':result['revision']})


def listing(client,uid,role='parent'):
    return client.get(BASE,params={'child_id':uid,'first':'2026-12-03','last':'2026-12-10'},headers={'X-Role':role})


def test_distinct_snapshots_and_legacy_checks(api):
    client,tx,state,materials,model=api
    body,result=preview(client,model)
    assert listing(client,1).json()==[]
    assert client.post(BASE+'/review',json={**body,'confirm':True}).status_code==422
    response=confirm(client,body,result);assert response.status_code==200,response.text
    assert len(response.json()['ids'])==2
    assert confirm(client,body,result).status_code==409
    first=listing(client,1,'1').json()[0];second=listing(client,2,'2').json()[0]
    assert first['id']!=second['id'] and first['family_timezone']==ZONE.key
    assert [x['material_id'] for x in first['lines']]==[1,2]
    assert [x['quantity'] for x in first['lines']]==[1,2]
    assert all(x['name']=='Bottle' and not x['checked'] for x in first['lines'])
    client.put('/structured-packing/materials/1',json={'name':'Changed','revision':1})
    assert listing(client,1,'1').json()[0]['lines']==first['lines']
    with tx() as c:
        assert c.execute('SELECT checked FROM packing_checks').fetchone()[0]==1
        assert c.execute('SELECT data FROM events WHERE id=1').fetchone()[0]==raw()
        assert not c.execute('PRAGMA foreign_key_check').fetchall()


def test_permissions_and_history(api):
    client,tx,state,materials,model=api
    body,result=preview(client,model);ids=confirm(client,body,result).json()['ids'];path=BASE+f'/{ids[0]}/check'
    data={'material_id':1,'revision':1,'checked':True}
    assert listing(client,2,'1').status_code==403
    assert listing(client,1,'scoped').status_code==403
    assert client.post(BASE+'/candidates',json=selection(model),headers={'X-Role':'1'}).status_code==403
    assert client.put(path,json=data,headers={'X-Role':'2'}).status_code==404
    assert client.put(path,json=data).status_code==403
    assert client.put(path,json={**data,'material_id':999},headers={'X-Role':'1'}).status_code==422
    checked=client.put(path,json=data,headers={'X-Role':'1'}).json()
    assert checked['revision']==2 and checked['lines'][0]['checked'] and not checked['lines'][1]['checked']
    assert client.put(path,json={**data,'checked':False},headers={'X-Role':'1'}).status_code==409
    assert client.put(path,json={**data,'revision':2},headers={'X-Role':'1'}).json()==checked
    assert client.post(BASE+f'/{ids[0]}/cancel',json={'revision':2},headers={'X-Role':'1'}).status_code==403
    cancelled=client.post(BASE+f'/{ids[0]}/cancel',json={'revision':2}).json()
    assert cancelled['cancelled'] and cancelled['lines'][0]['checked']
    with tx() as c:
        assert [tuple(x) for x in c.execute('SELECT material_id,checked,actor_id,revision FROM event_checklist_history ORDER BY id')]==[(1,1,1,2),(None,None,3,3)]
    body,new=preview(client,model,(1,),(1,));assert new['revision']!=result['revision']
    assert confirm(client,body,new).json()['ids'][0]!=ids[0]


def test_preview_aba_and_hidden_event_reject_entire_batch(api):
    client,tx,state,materials,model=api
    body,result=preview(client,model)
    with tx(True) as c:
        c.execute('UPDATE events SET data=? WHERE id=2',(raw(2,title='Edit'),))
        c.execute('UPDATE events SET data=? WHERE id=2',(raw(2),))
    assert confirm(client,body,result).status_code==409
    assert listing(client,1).json()==[]
    body,result=preview(client,model);state['hidden'].add(2)
    assert confirm(client,body,result).status_code==409
    assert listing(client,1).json()==[]


def test_eligibility_and_family_day(api):
    client,tx,state,materials,model=api
    with tx(True) as c:
        c.executemany('INSERT INTO events VALUES(?,?,?,0)',[(3,1,raw(day='2026-12-03',start_time='07:00')),
            (4,1,raw(kind='holiday')),(5,1,raw(repeat={'start':'2026-12-04','frequency':'weekly'})),
            (6,1,raw()),(7,1,raw(day='2027-01-03')),(8,1,raw(day='2026-12-03',start_time='23:30',timezone='America/New_York')),
            (9,1,raw(repeat={'start':'2026-12-04','frequency':'once','excluded':['2026-12-04']}))])
        c.execute("INSERT INTO event_overrides VALUES(6,'2026-12-04',NULL)")
    result=client.post(BASE+'/candidates',json=selection(model,(1,))).json()
    assert {x['event_id'] for x in result['events']}=={1,8}
    item=next(x for x in result['events'] if x['event_id']==8)
    assert item['day']=='2026-12-03' and item['at'].startswith('2026-12-04T04:30:00')
    assert client.post(BASE+'/review',json={**selection(model,(1,)),'event_ids':[2]}).status_code==409


def test_stale_and_rescheduled_same_day_can_be_replaced(api):
    client,tx,state,materials,model=api
    body,result=preview(client,model,(1,),(1,));id=confirm(client,body,result).json()['ids'][0]
    path=BASE+f'/{id}/check';data={'material_id':1,'revision':1,'checked':True}
    with tx(True) as c:c.execute('UPDATE events SET data=? WHERE id=1',(raw(start_time='20:00'),))
    assert listing(client,1,'1').json()[0]['status']=='conflict'
    assert client.put(path,json=data,headers={'X-Role':'1'}).status_code==409
    state['now']=datetime(2026,12,4,18,tzinfo=timezone.utc)
    stale=listing(client,1,'1').json()[0]
    assert stale['status']=='conflict' and stale['can_cancel'] and not stale['editable']
    assert client.post(BASE+f'/{id}/cancel',json={'revision':1}).status_code==200
    body,result=preview(client,model,(1,),(1,));new=confirm(client,body,result).json()['ids'][0]
    assert new!=id
    state['now']=datetime(2026,12,4,19,tzinfo=timezone.utc)
    assert client.put(BASE+f'/{new}/check',json=data,headers={'X-Role':'1'}).status_code==409
    assert client.post(BASE+f'/{new}/cancel',json={'revision':1}).status_code==409


def test_model_revision_and_visibility_change(api):
    client,tx,state,materials,model=api
    body,result=preview(client,model,(1,),(1,))
    assert client.put('/structured-packing/models/1',json={'name':'Changed','revision':1,'lines':[
        {'material_id':1,'material_revision':1,'quantity':3}]}).status_code==200
    assert confirm(client,body,result).status_code==409
    body,result=preview(client,model,(1,),(1,));id=confirm(client,body,result).json()['ids'][0]
    state['hidden'].add(1)
    assert listing(client,1).json()[0]['status']=='conflict'
    assert client.put(BASE+f'/{id}/check',json={'material_id':1,'revision':1,'checked':True},headers={'X-Role':'1'}).status_code==409


def test_move_to_another_day_preserves_snapshot(api):
    client,tx,state,materials,model=api
    body,result=preview(client,model,(1,),(1,));id=confirm(client,body,result).json()['ids'][0]
    with tx(True) as c:c.execute('UPDATE events SET data=? WHERE id=1',(raw(day='2026-12-05'),))
    body,result=preview(client,model,(1,),(1,));new=confirm(client,body,result).json()['ids'][0]
    rows=listing(client,1).json()
    assert [x['id'] for x in rows]==[id,new]
    assert [x['status'] for x in rows]==['conflict','active']


def test_history_pagination_read_only_and_owner_scope(api):
    client,tx,state,materials,model=api
    body,result=preview(client,model);ids=confirm(client,body,result).json()['ids'];path=BASE+f'/{ids[0]}'
    for revision,checked in [(1,True),(2,False),(3,True),(4,False),(5,True)]:
        response=client.put(path+'/check',json={'material_id':1,'revision':revision,'checked':checked},headers={'X-Role':'1'})
        assert response.status_code==200,response.text
    first=client.get(path+'/history',params={'limit':2},headers={'X-Role':'1'}).json()
    assert first['revision']==6 and first['before_revision']==5
    assert [x['revision'] for x in first['entries']]==[6,5]
    assert [x['action'] for x in first['entries']]==['check','uncheck']
    assert all(x['name']=='Bottle' and x['quantity']==1 and x['material_id']==1 for x in first['entries'])
    assert client.get(path+'/history',headers={'X-Role':'2'}).status_code==404
    assert client.get(path+'/history',headers={'X-Role':'scoped'}).status_code==403
    assert client.get(path+'/history',params={'limit':51}).status_code==422
    assert client.get(path+'/history',params={'before_revision':0}).status_code==422
    assert client.get(BASE+'/0/history').status_code==422
    assert client.post(path+'/cancel',json={'revision':6}).status_code==200
    second=client.get(path+'/history',params={'limit':2,'before_revision':first['before_revision']}).json()
    assert [x['revision'] for x in second['entries']]==[4,3] and second['before_revision']==3
    last=client.get(path+'/history',params={'limit':2,'before_revision':3}).json()
    assert [x['revision'] for x in last['entries']]==[2] and last['before_revision'] is None
    newest=client.get(path+'/history').json()
    assert newest['entries'][0]['action']=='cancel' and 'material_id' not in newest['entries'][0]
    assert all('actor_id' not in x for x in newest['entries'])
    with tx() as c:
        assert c.execute('SELECT COUNT(*) FROM event_checklist_history').fetchone()[0]==6
        assert c.execute('SELECT revision FROM event_checklists WHERE id=?',(ids[0],)).fetchone()[0]==7


def test_event_page_exact_retry_and_option_history(api):
    client,tx,state,materials,model=api
    body,result=preview(client,model);ids=confirm(client,body,result).json()['ids'];id=ids[0]
    path=BASE+f'/{id}/check';data={'material_id':1,'revision':1,'checked':True}
    result=client.put(path,json=data,headers={'X-Role':'1'});assert result.status_code==200
    assert client.put(path,json=data,headers={'X-Role':'1'}).json()==result.json()
    assert client.put(path,json={**data,'material_id':2},headers={'X-Role':'1'}).status_code==409
    with tx(True) as c:
        assert c.execute('SELECT COUNT(*) FROM event_checklist_history WHERE checklist_id=?',(id,)).fetchone()[0]==1
        c.execute("INSERT INTO history_log(entity,entity_id) VALUES('event_options',1)")
    assert client.put(path,json={**data,'revision':2,'checked':False},headers={'X-Role':'1'}).status_code==409
    params={'child_id':1,'first':'2026-12-03','last':'2026-12-10','limit':1}
    response=client.get(BASE+'/page',params=params,headers={'X-Role':'1'})
    assert response.status_code==200,response.text
    assert response.json()['items'][0]['status']=='conflict' and response.json()['after_id'] is None
    assert client.get(BASE+'/page',params={**params,'after_id':ids[1]},headers={'X-Role':'1'}).status_code==422
    assert client.get(BASE+'/page',params={**params,'limit':51},headers={'X-Role':'1'}).status_code==422

def test_recurring_explicit_selection_per_day_and_legacy_compatibility(api):
    client,tx,state,materials,model=api
    with tx(True) as c:
        c.execute('INSERT INTO events VALUES(3,1,?,0)',(raw(repeat={'start':'2026-01-02','frequency':'weekly',
                  'excluded':['2026-12-11'],'until':'2026-12-25'}),))
        c.execute("INSERT INTO event_overrides VALUES(3,'2026-12-25',NULL)")
    old=client.post(BASE+'/candidates',json=selection(model,(1,))).json()
    assert {x['event_id'] for x in old['events']}=={1}
    body={**selection(model,(1,)),'include_recurring':True}
    result=client.post(BASE+'/candidates',json=body)
    assert result.status_code==200,result.text
    rows=result.json()['events']
    assert [(x['event_id'],x['day']) for x in rows]==[(1,'2026-12-04'),(3,'2026-12-04'),(3,'2026-12-18')]
    occurrences=[{'event_id':3,'day':d} for d in ('2026-12-04','2026-12-18')]
    body['occurrences']=occurrences
    for bad in [{**body,'event_ids':[3]},{**body,'occurrences':[occurrences[0]]*2},
                {**body,'occurrences':[{'event_id':3,'day':'2026-02-30'}]},
                {**body,'occurrences':[{'event_id':3,'day':'2026-12-11'}]},
                {**body,'occurrences':[{'event_id':3,'day':'2026-12-25'}]}]:
        assert client.post(BASE+'/review',json=bad).status_code in (409,422)
    preview=client.post(BASE+'/review',json=body)
    assert preview.status_code==200,preview.text
    result=confirm(client,body,preview.json())
    assert result.status_code==200,result.text
    ids=result.json()['ids']
    assert len(set(ids))==2
    params={'child_id':1,'first':'2026-12-03','last':'2026-12-31'}
    assert [x['day'] for x in client.get(BASE,params=params).json()]==['2026-12-04','2026-12-18']
    assert client.put(BASE+f'/{ids[0]}/check',json={'material_id':1,'revision':1,'checked':True},headers={'X-Role':'1'}).status_code==200
    rows=client.get(BASE,params=params).json()
    assert rows[0]['lines'][0]['checked'] and not rows[1]['lines'][0]['checked']
    assert confirm(client,body,preview.json()).status_code==409
    remaining=client.post(BASE+'/candidates',json={**selection(model,(1,)),'include_recurring':True}).json()['events']
    assert [x['event_id'] for x in remaining]==[1]
    with tx(True) as c:
        c.execute("INSERT INTO event_overrides VALUES(3,'2026-12-18',NULL)")
    assert client.put(BASE+f'/{ids[1]}/check',json={'material_id':1,'revision':1,'checked':True},headers={'X-Role':'1'}).status_code==409
    assert client.get(BASE,params=params).json()[1]['status']=='conflict'


def test_recurring_review_atomic_and_bounded(api):
    client,tx,state,materials,model=api
    with tx(True) as c:
        c.execute('INSERT INTO events VALUES(3,1,?,0)',(raw(repeat={'start':'2026-12-04','frequency':'daily'}),))
    body={**selection(model,(1,)),'include_recurring':True,'occurrences':[{'event_id':3,'day':d} for d in ('2026-12-04','2026-12-05')]}
    preview=client.post(BASE+'/review',json=body)
    assert preview.status_code==200,preview.text
    with tx(True) as c:
        c.execute("INSERT INTO event_overrides VALUES(3,'2026-12-05',NULL)")
    assert confirm(client,body,preview.json()).status_code==409
    assert listing(client,1).json()==[]
    with tx(True) as c:
        c.executemany('INSERT INTO events VALUES(?,1,?,0)',[(i,raw(repeat={'start':'2026-12-04','frequency':'daily'})) for i in range(10,30)])
    assert client.post(BASE+'/candidates',json={**selection(model,(1,)),'include_recurring':True}).status_code==413

def test_edited_occurrence_can_be_selected_after_original_start_and_revision_binds_override(api):
    client,tx,state,materials,model=api
    original=raw(day='2026-12-03',start_time='07:00',repeat={'start':'2026-12-03','frequency':'weekly'})
    edited=raw(day='2026-12-03',start_time='20:00',title='Moved')
    with tx(True) as c:
        c.execute('INSERT INTO events VALUES(3,1,?,0)',(original,))
        c.execute("INSERT INTO event_overrides VALUES(3,'2026-12-03',?)",(edited,))
    base={**selection(model,(1,)),'include_recurring':True}
    rows=client.post(BASE+'/candidates',json=base).json()['events']
    selected=next(r for r in rows if r['event_id']==3 and r['day']=='2026-12-03')
    assert selected['title']=='Moved' and selected['at'].startswith('2026-12-03T19:00:00')
    body={**base,'occurrences':[{'event_id':3,'day':'2026-12-03'}]}
    preview=client.post(BASE+'/review',json=body)
    assert preview.status_code==200,preview.text
    with tx(True) as c:
        c.execute("UPDATE event_overrides SET data=? WHERE event_id=3",(raw(day='2026-12-03',start_time='21:00',title='Moved again'),))
    assert confirm(client,body,preview.json()).status_code==409
    preview=client.post(BASE+'/review',json=body)
    response=confirm(client,body,preview.json())
    assert response.status_code==200,response.text
    id=response.json()['ids'][0]
    path=BASE+f'/{id}/check'
    check={'material_id':1,'revision':1,'checked':True}
    assert client.put(path,json=check,headers={'X-Role':'1'}).status_code==200
    with tx(True) as c:
        c.execute("UPDATE event_overrides SET data=NULL WHERE event_id=3")
    assert client.put(path,json={**check,'revision':2,'checked':False},headers={'X-Role':'1'}).status_code==409
    assert listing(client,1).json()[0]['status']=='conflict'


def test_override_cannot_change_snapshot_child_or_home(api):
    client,tx,state,materials,model=api
    with tx(True) as c:
        c.execute("INSERT INTO event_overrides VALUES(1,'2026-12-04',?)",(raw(2),))
    body={**selection(model,(1,)),'include_recurring':True,'occurrences':[{'event_id':1,'day':'2026-12-04'}]}
    assert client.post(BASE+'/review',json=body).status_code==409
    assert not client.post(BASE+'/candidates',json={**selection(model,(1,)),'include_recurring':True}).json()['events']

def test_recurring_rule_is_explicit_idempotent_and_does_not_restore_cancelled(api):
    from kidontrack.series_packing import refill_all
    client,tx,state,materials,model=api
    with tx(True) as c:
        c.execute('INSERT INTO events VALUES(3,1,?,0)',(raw(repeat={'start':'2026-12-04','frequency':'daily'}),))
    path=BASE+'/series/3/rule'
    assert client.get(path,headers={'X-Role':'1'}).status_code==403
    before=client.get(path).json()
    assert before['rule'] is None
    body={'revision':before['revision'],'model_id':model['id'],'model_revision':model['revision']}
    response=client.put(path,json=body)
    assert response.status_code==200,response.text
    result=response.json();assert result['active'] and len(result['ids'])==6
    assert client.put(path,json=body).status_code==409
    unchanged=client.put(path,json={**body,'revision':result['revision']}).json()
    assert unchanged['ids']==[] and not unchanged['changed']
    id=result['ids'][0]
    assert client.post(BASE+f'/{id}/cancel',json={'revision':1}).status_code==200
    state['now']+=timedelta(days=1)
    # Reconfigure with the exact current revision: add the newly entering date,
    # never regenerate the explicitly cancelled checklist.
    with tx(True) as c:
        assert refill_all(c,state['planner'],state['visible'],state['now'],ZONE)==1
        assert refill_all(c,state['planner'],state['visible'],state['now'],ZONE)==0
    with tx() as c:
        assert c.execute("SELECT COUNT(*) FROM event_checklists WHERE event_id=3 AND day='2026-12-04'").fetchone()[0]==1
    with tx(True) as c:
        c.execute('UPDATE events SET data=? WHERE id=3',(raw(title='Edited',repeat={'start':'2026-12-04','frequency':'daily'}),))
    assert not client.get(path).json()['active']
    state['now']+=timedelta(days=1)
    # A stale policy cannot create snapshots until explicit reauthorization.
    stale=client.get(path).json()
    with tx(True) as c:
        assert refill_all(c,state['planner'],state['visible'],state['now'],ZONE)==0
    assert client.put(path,json={'revision':stale['revision']}).json()['rule'] is None
    assert client.get(path).json()['rule'] is None

def test_opt_in_checklist_reminder_suppressed_after_completion_or_rule_change(api):
    from kidontrack import checklist_reminders
    client,tx,state,materials,model=api
    with tx(True) as c:
        c.execute('INSERT INTO events VALUES(3,1,?,0)',(raw(repeat={'start':'2026-12-04','frequency':'weekly'}),))
    path=BASE+'/series/3/rule'
    body={'revision':client.get(path).json()['revision'],'model_id':model['id'],'model_revision':model['revision'],'reminder_minutes':60}
    response=client.put(path,json=body)
    assert response.status_code==200,response.text
    id=response.json()['ids'][0]
    state['now']=datetime(2026,12,4,16,tzinfo=timezone.utc)
    jobs=[]
    stamp=lambda at:at.astimezone(timezone.utc).isoformat(timespec='seconds')
    with tx() as c:
        checklist_reminders.schedule(c,1,99,state['now'],state['planner'],state['visible'],ZONE,
            lambda c,sub,source,due,expiry:jobs.append((source,stamp(due),stamp(expiry))),stamp)
        assert len(jobs)==1 and jobs[0][0]['checklist']==id
        source,due,expiry=jobs[0]
        job={'due':due}
        assert checklist_reminders.still_valid(c,source,1,job,state['planner'],state['visible'],state['now'],ZONE,stamp)
        assert not checklist_reminders.still_valid(c,source,2,job,state['planner'],state['visible'],state['now'],ZONE,stamp)
    for i,material in enumerate(materials,1):
        assert client.put(BASE+f'/{id}/check',json={'material_id':material['id'],'revision':i,'checked':True},headers={'X-Role':'1'}).status_code==200
    with tx() as c:
        assert not checklist_reminders.still_valid(c,source,1,job,state['planner'],state['visible'],state['now'],ZONE,stamp)


def test_departure_bag_scopes_event_filter_to_child_and_dates(api):
    client, tx, state, materials, model = api
    body, result = preview(client, model)
    assert confirm(client, body, result).status_code == 200
    params = dict(child_id=1, first='2026-12-04', last='2026-12-04', event_id=1)
    def get(**changes):
        return client.get(BASE, params={**params, **changes}, headers={'X-Role': '1'})
    assert [row['event_id'] for row in get().json()] == [1]
    assert get(event_id=2).json() == []
    assert get(child_id=2, event_id=2).status_code == 403
    assert get(event_id=0).status_code == 422
    assert get(first='2026-12-05', last='2026-12-05').json() == []
    with tx(True) as c:
        c.execute('UPDATE event_checklists SET cancelled=1 WHERE event_id=1')
    assert get().json() == []
    assert listing(client, 1, '1').json()[0]['cancelled']
