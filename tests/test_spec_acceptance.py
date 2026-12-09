"""Direct tests of compound scenarios from SPECIFICATION.md §10."""
from datetime import date, datetime, time, timedelta, timezone
import pytest
from kidontrack import db, planner
from test_app import clients, create_child, child, make_task, items


def home(p,uid,name):
    res=p.post('/api/planner/homes',json={'child_id':uid,'name':name})
    assert res.status_code==200,res.text
    return res.json()['id']


def rule(p,uid,h,repeat,start,end,days,**kwargs):
    res=p.post('/api/planner/custody',json={'child_id':uid,'home_id':h,'repeat':repeat,
        'start_time':start,'end_time':end,'end_day_offset':days,**kwargs})
    assert res.status_code==200,res.text
    return res.json()['id']


def context(p,uid,day,clock):
    at=planner.local(day,time.fromisoformat(clock),db.TZ)
    res=p.get('/api/planner/context',params={'child_id':uid,'at':at.isoformat()})
    assert res.status_code==200,res.text
    return res.json()


def test_a01_monday_school_transfer_two_contextual_tasks(clients,monkeypatch):
    p=clients; day=date(2027,1,11)
    monkeypatch.setattr(db,'today',lambda:day.isoformat())
    uid=create_child(p,'Alex');a=home(p,uid,'A');b=home(p,uid,'B')
    lesson={'child_id':uid,'title':'School fixture','kind':'school','repeat':{'start':'2027-01-04','frequency':'weekly','weekdays':[0]},
            'start_time':'08:30','end_time':'15:30','end_day_offset':0}
    assert p.post('/api/planner/series',json=lesson).status_code==200
    for hid,start in [(a,'2027-01-04'),(b,'2027-01-11')]:
        rule(p,uid,hid,{'start':start,'frequency':'weekly','interval':2},'16:00','08:00',7,
             start_anchor='last_class',end_anchor='first_class')
    assert context(p,uid,day,'08:29')['home_id']==a
    assert context(p,uid,day,'08:30')['status']=='unassigned'
    assert context(p,uid,day,'15:29')['status']=='unassigned'
    assert context(p,uid,day,'15:30')['home_id']==b
    expected=set()
    for title,due,hid,visible in [('Morning A','07:00',a,True),('Morning B','07:00',b,False),
                                  ('Evening A','18:00',a,False),('Evening B','18:00',b,True)]:
        tid,_=make_task(p,[uid],title=title,due_time=due)
        assert p.put(f'/api/planner/task-context/{tid}',json={'child_id':uid,'home_id':hid}).status_code==200
        if visible:expected.add(tid)
    assert {x['task_id'] for x in items(child('Alex'))}==expected


def test_a02_first_third_weekends_distinct_from_alternating(clients):
    p=clients;uid=create_child(p,'Alex');a=home(p,uid,'Ordinal weekends');b=home(p,uid,'Alternating weekends')
    # October 2027 has five Saturdays; the fifth is not the first or third.
    for ordinal in (1,3):
        rule(p,uid,a,{'start':'2027-10-01','frequency':'monthly','weekdays':[5],'ordinal':ordinal},'09:00','18:00',1)
    for n in (2,9,16,23,30):
        d=date(2027,10,n)
        actual=context(p,uid,d,'12:00')
        assert actual['home_id']==(a if n in (2,16) else None)
    rule(p,uid,b,{'start':'2027-10-02','frequency':'weekly','interval':2,'weekdays':[5]},'09:00','18:00',1,priority=10)
    assert context(p,uid,date(2027,10,30),'12:00')['home_id']==b
    assert context(p,uid,date(2027,10,31),'18:00')['status']=='unassigned'


def test_a03_wednesday_to_saturday_exact_boundaries(clients):
    p=clients;uid=create_child(p,'Alex');a=home(p,uid,'Midweek');b=home(p,uid,'Complement')
    rule(p,uid,a,{'start':'2027-01-06','frequency':'weekly','weekdays':[2]},'16:00','11:30',3)
    rule(p,uid,b,{'start':'2027-01-02','frequency':'weekly','weekdays':[5]},'11:30','16:00',4)
    for offset in (0,7,14,21):
        wed=date(2027,1,6)+timedelta(days=offset);sat=wed+timedelta(days=3)
        assert context(p,uid,wed,'15:59')['home_id']==b
        assert context(p,uid,wed,'16:00')['home_id']==a
        assert context(p,uid,sat,'11:29')['home_id']==a
        assert context(p,uid,sat,'11:30')['home_id']==b


def test_a05_activity_change_recalculates_anchors(clients,monkeypatch):
    p=clients;day=date(2027,2,1);monkeypatch.setattr(db,'today',lambda:str(day));uid=create_child(p,'Alex')
    data={'child_id':uid,'title':'Synthetic sport','repeat':{'start':str(day)},
          'start_time':'18:30','end_time':'19:30','end_day_offset':0,'travel':20,'preparation':20,
          'reminder_minutes':[0,10]}
    eid=p.post('/api/planner/series',json=data).json()['id']
    tid,_=make_task(p,[uid],title='Pack fixture')
    assert p.put(f'/api/family/task-options/{tid}',json={'event_id':eid,'anchor':'preparation','offset':-10}).status_code==200
    def current():
        return p.get('/api/planner/agenda',params={'child_id':uid,'first':str(day),'last':str(day)}).json()['events'][0]
    def local(value):return datetime.fromisoformat(value).astimezone(db.TZ).strftime('%H:%M')
    original=current()
    assert [local(original[k]) for k in ('preparation','departure','start')]==['17:50','18:10','18:30']
    assert items(p)[0]['due_time']=='17:40'
    assert p.put(f'/api/planner/series/{eid}',json={**data,'start_time':'19:00','end_time':'20:00'}).status_code==200
    revised=current()
    assert [local(revised[k]) for k in ('preparation','departure','start')]==['18:20','18:40','19:00']
    assert sorted(local(x) for x in revised['reminders'])==['18:10','18:20']
    assert items(p)[0]['due_time']=='18:10'


@pytest.mark.parametrize('size',[1,2,5,10])
def test_family_scale_shared_individual_and_isolation(clients,size):
    p=clients;names=[f'Fixture{i}' for i in range(size)]
    ids=[create_child(p,name) for name in names]
    shared,_=make_task(p,ids,title='Shared fixture',mode='shared')
    individual,_=make_task(p,ids,title='Individual fixture',mode='individual')
    rotation,_=make_task(p,ids,title='Rotation fixture',mode='rotation')
    all_rows=items(p);assert len(all_rows)==size+2
    shared_id=next(x['id'] for x in all_rows if x['task_id']==shared)
    accounts=[child(name) for name in names]
    try:
        private_ids=[]
        for account,uid in zip(accounts,ids):
            own=items(account)
            assert len([x for x in own if x['task_id']==individual])==1
            assert next(x['id'] for x in own if x['task_id']==shared)==shared_id
            private_ids.append(next(x['id'] for x in own if x['task_id']==individual))
            if size>1:
                other=ids[(ids.index(uid)+1)%size]
                q={'child_id':other,'first':db.today(),'last':db.today()}
                assert account.get('/api/planner/agenda',params=q).status_code==403
        assert len(set(private_ids))==size
        assert sum(any(x['task_id']==rotation for x in items(c)) for c in accounts)==1
        if size>1:
            assert accounts[-1].put(f'/api/occurrences/{private_ids[0]}',json={'completed':True}).status_code==403
        assert accounts[0].put(f'/api/occurrences/{shared_id}',json={'completed':True}).status_code==200
        assert all(next(x for x in items(c) if x['id']==shared_id)['completed_by']==ids[0] for c in accounts)
    finally:
        for account in accounts:account.close()

def test_home_edit_and_filter_common_events_and_export(clients,monkeypatch):
    p=clients;day=date(2027,2,1);monkeypatch.setattr(db,'today',lambda:str(day));uid=create_child(p,'Alex');other=create_child(p,'Casey')
    a=home(p,uid,'A');b=home(p,uid,'B');foreign=home(p,other,'Foreign')
    rule(p,uid,a,{'start':str(day)},'00:00','12:00',0)
    rule(p,uid,b,{'start':str(day)},'12:00','00:00',1)
    for title,hid,start,end in [('Shared event',None,'08:00','09:00'),('A event',a,'10:00','11:00'),('B event',b,'14:00','15:00')]:
        assert p.post('/api/planner/series',json={'child_id':uid,'title':title,'home_id':hid,'repeat':{'start':str(day)},'start_time':start,'end_time':end,'end_day_offset':0}).status_code==200
    alex=child('Alex')
    query={'child_id':uid,'first':str(day),'last':str(day)}
    for client in (p,alex):
        assert len(client.get('/api/planner/agenda',params=query).json()['events'])==3
        assert {e['title'] for e in client.get('/api/planner/agenda',params={**query,'home_id':a}).json()['events']}=={'Shared event','A event'}
        text=client.get('/api/planner/export.ics',params={**query,'home_id':b}).text
        assert 'Shared event' in text and 'B event' in text and 'A event' not in text
        assert client.get('/api/planner/agenda',params={**query,'home_id':foreign}).status_code==404
    rename={'child_id':uid,'name':'Renamed A','color':'#223344'}
    assert alex.put(f'/api/planner/homes/{a}',json=rename).status_code==403
    assert p.put(f'/api/planner/homes/{foreign}',json=rename).status_code==404
    assert p.put(f'/api/planner/homes/{a}',json=rename).status_code==200
    assert context(p,uid,day,'10:30')['name']=='Renamed A'
    assert context(p,uid,day,'10:30')['home_id']==a


def test_a13_christmas_annual_policy_crosses_year_and_preserves_normal_custody(clients):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey')
    normal=home(p,uid,'Usual home');a=home(p,uid,'Christmas A');b=home(p,uid,'Christmas B')
    usual=rule(p,uid,normal,{'start':'2090-12-01','frequency':'daily'},'00:00','00:00',1)
    events=[]
    for year in (2090,2091):
        response=p.post('/api/planner/series',json={'child_id':uid,'title':'Christmas fixture','kind':'holiday',
            'repeat':{'start':f'{year}-12-24'},'start_time':'00:00','end_time':'00:00','end_day_offset':9})
        assert response.status_code==200,response.text
        events.append(response.json()['id'])
    path='/api/family/vacation-annual-review'
    body={'child_id':uid,'event_ids':[events[0]],'home_a':a,'home_b':b,'transfer_day':4,
          'transfer_time':'12:00','reference_year':2090,'save_policy':True}
    query={'child_id':uid};before=p.get('/api/planner/custody',params=query).json()
    with child('Alex') as denied:
        assert denied.post(path,json=body).status_code==403
    preview=p.post(path,json=body);assert preview.status_code==200,preview.text
    assert not preview.json()['issues'] and not preview.json()['changed']
    assert p.get('/api/planner/custody',params=query).json()==before
    confirm={**body,'confirm':True,'revision':preview.json()['revision']}
    assert p.post(path,json=confirm).json()['changed']
    policies=p.get('/api/family/vacation-policies',params=query).json()
    assert len(policies)==1 and [e['id'] for e in policies[0]['candidates']]==[events[1]]
    # The proposal cannot change the next year's ordinary schedule by itself.
    assert context(p,uid,date(2091,12,24),'12:00')['home_id']==normal
    follow={**body,'event_ids':[events[1]],'policy_id':policies[0]['id'],'policy_revision':policies[0]['revision']}
    preview=p.post(path,json=follow);assert preview.status_code==200,preview.text
    assert not preview.json()['issues']
    assert p.post(path,json={**follow,'confirm':True,'revision':preview.json()['revision']}).json()['changed']
    for year,first,second in ((2090,a,b),(2091,b,a)):
        for day,clock,expected in [(date(year,12,23),'23:59',normal),(date(year,12,24),'00:00',first),
                                   (date(year,12,28),'11:59',first),(date(year,12,28),'12:00',second),
                                   (date(year+1,1,1),'23:59',second),(date(year+1,1,2),'00:00',normal)]:
            assert context(p,uid,day,clock)['home_id']==expected
    assert any(r['id']==usual for r in p.get('/api/planner/custody',params=query).json())
    assert p.get('/api/planner/custody',params={'child_id':other}).json()==[]


def test_a15_two_children_timezones_checklists_and_cancelled_travel(clients):
    from kidontrack import reminders
    from kidontrack.localization import message
    p=clients;ids=[create_child(p,name) for name in ('Alex','Casey')]
    day=date.fromisoformat(db.today())+timedelta(days=3)
    instant=datetime.combine(day,time(17),tzinfo=timezone.utc)
    entries=[]
    for uid,zone in zip(ids,('Europe/Lisbon','America/New_York')):
        start=instant.astimezone(planner.zone(zone));end=start+timedelta(hours=1)
        raw={'child_id':uid,'title':'Travel fixture','kind':'trip','repeat':{'start':start.date().isoformat()},
             'start_time':start.strftime('%H:%M'),'end_time':end.strftime('%H:%M'),'end_day_offset':0,
             'timezone':zone,'travel':20,'preparation':20,'reminder_minutes':[1440,0]}
        entries.append(raw)
    response=p.post('/api/planner/series/batch',json={'events':entries})
    assert response.status_code==200,response.text
    events=response.json()['ids'];assert len(set(events))==2
    material=p.post('/api/family/structured-packing/materials',json={'name':'Travel bottle'}).json()
    model=p.post('/api/family/structured-packing/models',json={'name':'Travel model','lines':[
        {'material_id':material['id'],'material_revision':material['revision'],'quantity':2}]}).json()
    base='/api/family/event-checklists';body={'model_id':model['id'],'child_ids':ids,'event_ids':events}
    preview=p.post(base+'/review',json=body);assert preview.status_code==200,preview.text
    result=p.post(base+'/review',json={**body,'confirm':True,'revision':preview.json()['revision']})
    assert result.status_code==200,result.text
    assert len(set(result.json()['ids']))==2
    query={'first':str(day),'last':str(day)}
    clients_by_child=[child(name) for name in ('Alex','Casey')]
    try:
        rows=[]
        for i,(uid,c) in enumerate(zip(ids,clients_by_child)):
            q={**query,'child_id':uid};agenda=c.get('/api/planner/agenda',params=q).json()['events']
            assert len(agenda)==1 and agenda[0]['id']==events[i]
            assert datetime.fromisoformat(agenda[0]['start'])==instant
            assert datetime.fromisoformat(agenda[0]['departure'])==instant-timedelta(minutes=20)
            assert set(map(datetime.fromisoformat,agenda[0]['reminders']))=={instant-timedelta(minutes=40),instant-timedelta(days=1,minutes=40)}
            assert c.get(base,params={**query,'child_id':ids[1-i]}).status_code==403
            row=c.get(base,params=q).json()[0];assert row['editable'] and row['lines'][0]['quantity']==2
            rows.append(row)
        check={'material_id':material['id'],'revision':rows[0]['revision'],'checked':True}
        assert clients_by_child[1].put(f'{base}/{rows[0]["id"]}/check',json=check).status_code==404
        assert clients_by_child[0].put(f'{base}/{rows[0]["id"]}/check',json=check).json()['lines'][0]['checked']
        assert not clients_by_child[1].get(base,params={**query,'child_id':ids[1]}).json()[0]['lines'][0]['checked']
        # Queue actual J-1 jobs for both children before cancelling one stay.
        due=instant-timedelta(days=1,minutes=40)
        subscriptions=[]
        for i,(kid,lang,zone) in enumerate(zip(clients_by_child,('fr','nl'),('Europe/Lisbon','America/New_York'))):
            assert kid.put('/api/preferences',json={'language':lang}).status_code==200
            subscription={'endpoint':f'https://fcm.googleapis.com/fcm/send/combined-stay-fixture-{i}',
                          'keys':{'p256dh':reminders.b64(b'\x04'+b'a'*64),'auth':reminders.b64(b'b'*16)},
                          'timezone':zone}
            assert kid.put('/api/reminders/subscription',json=subscription).status_code==200
            subscriptions.append(subscription)
        with db.tx(True) as c:
            reminders.schedule(c,due)
        with db.tx() as c:
            jobs=c.execute("SELECT j.*,p.user_id FROM push_jobs j JOIN push_subscriptions p ON p.id=j.subscription_id WHERE j.status='pending'").fetchall()
            assert len(jobs)==2 and {j['user_id'] for j in jobs}==set(ids)
            assert all(reminders.still_valid(c,j,due) for j in jobs)
        assert p.delete(f'/api/planner/series/{events[0]}').status_code==200
        sent=[]
        reminders.tick(lambda sub,key,payload:sent.append((sub['user_id'],payload)) or 201,due)
        reminders.tick(lambda sub,key,payload:sent.append((sub['user_id'],payload)) or 201,due+timedelta(seconds=1))
        assert len(sent)==1 and sent[0][0]==ids[1]
        assert sent[0][1]['body']==message('nl','push_reminder_text')
        assert set(sent[0][1])=={'title','body','job','snooze'}
        assert 'Travel fixture' not in str(sent[0][1])
        with db.tx() as c:
            statuses=dict(c.execute("SELECT p.user_id,j.status FROM push_jobs j JOIN push_subscriptions p ON p.id=j.subscription_id"))
            assert statuses=={ids[0]:'cancelled',ids[1]:'sent'}
        # The remaining child's same-day preparation falls inside its quiet hours.
        assert clients_by_child[1].put('/api/reminders/subscription',json={**subscriptions[1],
            'quiet_start':'00:00','quiet_end':'23:59'}).status_code==200
        reminders.tick(lambda sub,key,payload:sent.append((sub['user_id'],payload)) or 201,
                       instant-timedelta(minutes=40))
        assert len(sent)==1
        with db.tx() as c:
            assert c.execute("SELECT count(*) FROM push_jobs WHERE status='cancelled'").fetchone()[0]==2
        assert clients_by_child[0].get('/api/planner/agenda',params={**query,'child_id':ids[0]}).json()['events']==[]
        stale=clients_by_child[0].get(base,params={**query,'child_id':ids[0]}).json()[0]
        assert stale['status']=='conflict' and not stale['editable']
        assert clients_by_child[1].get('/api/planner/agenda',params={**query,'child_id':ids[1]}).json()['events'][0]['id']==events[1]
    finally:
        for c in clients_by_child:c.close()


def test_event_batch_atomic_permissions_and_exact_retry(clients,monkeypatch):
    from kidontrack import device_sync
    from test_finalization_family import guest
    from copy import deepcopy
    p=clients;first,second=[create_child(p,name) for name in ('Alex','Casey')]
    h1=home(p,first,'Home A');h2=home(p,second,'Home B')
    date_start=(date.fromisoformat(db.today())+timedelta(days=3)).isoformat()
    base={'title':'Synthetic travel batch','kind':'trip','repeat':{'start':date_start},
          'start_time':'09:00','end_time':'18:00','end_day_offset':0,'timezone':'Europe/Brussels'}
    rows=[{**base,'child_id':first,'home_id':h1},{**base,'child_id':second,'home_id':h2}]
    path='/api/planner/series/batch'
    calls=[]
    original=db.sync_pending
    def refresh(c):
        calls.append('sync');return original(c)
    monkeypatch.setattr(db,'sync_pending',refresh)
    changes=[]
    monkeypatch.setattr(device_sync,'invalidate_family',lambda:changes.append('invalidate'))
    _,scoped=guest(p,[{'child_id':first,'home_id':h1,'can_edit':True}])
    def series(uid):
        return p.get('/api/planner/series',params={'child_id':uid}).json()
    with scoped,child('Alex') as kid:
        calls.clear();changes.clear()
        for actor in (scoped,kid):
            assert actor.post(path,json={'events':rows}).status_code==403
    assert p.post(path,json={'events':[rows[0],rows[0]]}).status_code==422
    assert p.post(path,json={'events':[rows[0]]}).status_code==422
    assert p.post(path,json={'events':[dict(rows[0],child_id=n) for n in range(1,22)]}).status_code==422
    for invalid in ({**rows[1],'home_id':h1},{**rows[1],'child_id':999999,'home_id':None}):
        assert p.post(path,json={'events':[rows[0],invalid]}).status_code==404
    assert series(first)==series(second)==[]
    assert calls==changes==[]
    # Failure after inserts must roll back both children and the refresh.
    def fail(c):raise RuntimeError('synthetic refresh failure')
    with monkeypatch.context() as m:
        m.setattr(db,'sync_pending',fail)
        with pytest.raises(RuntimeError,match='synthetic refresh failure'):
            p.post(path,json={'events':rows})
    assert series(first)==series(second)==[]
    assert calls==changes==[]
    result=p.post(path,json={'events':rows});assert result.status_code==200,result.text
    ids=result.json()['ids'];assert len(set(ids))==2
    assert [series(uid)[0]['id'] for uid in (first,second)]==ids
    assert calls==['sync'] and changes==['invalidate']
    # An explicit retry with identical records cannot duplicate any series.
    retry=p.post(path,json={'events':rows})
    assert retry.status_code==409 and retry.json()['detail']=='batch_duplicate'
    altered=deepcopy(rows);altered[0]['title']='Another synthetic event'
    assert p.post(path,json={'events':altered}).status_code==409
    assert [len(series(uid)) for uid in (first,second)]==[1,1]
    assert calls==['sync'] and changes==['invalidate']


def test_group_stay_archive_review_rollback_and_stale(clients,monkeypatch):
    from kidontrack import device_sync,reminders
    from test_finalization_family import guest
    p=clients;first,second=[create_child(p,name) for name in ('Alex','Casey')]
    h=home(p,first,'Home A')
    day=date.fromisoformat(db.today())+timedelta(days=3)
    instant=datetime.combine(day,time(17),tzinfo=timezone.utc)
    events=[]
    for uid,zone in ((first,'Europe/Lisbon'),(second,'America/New_York')):
        start=instant.astimezone(planner.zone(zone));end=start+timedelta(hours=1)
        events.append({'child_id':uid,'title':'Shared stay','kind':'trip','repeat':{'start':start.date().isoformat()},
                       'start_time':start.strftime('%H:%M'),'end_time':end.strftime('%H:%M'),
                       'end_day_offset':0,'timezone':zone,'reminder_minutes':[1440]})
    result=p.post('/api/planner/series/batch',json={'events':events});assert result.status_code==200,result.text
    ids=result.json()['ids'];path='/api/planner/series/batch-archive';body={'event_ids':ids}
    unrelated=p.post('/api/planner/series',json={**events[0],'kind':'activity','title':'Not a stay','reminder_minutes':[]}).json()['id']
    _,scoped=guest(p,[{'child_id':first,'home_id':h,'can_edit':True}])
    with scoped,child('Alex') as a,child('Casey') as b:
        for actor in (a,scoped):assert actor.post(path,json=body).status_code==403
        for i,kid in enumerate((a,b)):
            data={'endpoint':f'https://fcm.googleapis.com/fcm/send/fixture-{i}',
                  'keys':{'p256dh':reminders.b64(b'\x04'+b'a'*64),'auth':reminders.b64(b'b'*16)}}
            assert kid.put('/api/reminders/subscription',json=data).status_code==200
        due=instant-timedelta(days=1)
        with db.tx(True) as c:reminders.schedule(c,due)
        with db.tx() as c:
            jobs=c.execute("SELECT * FROM push_jobs WHERE status='pending'").fetchall()
            assert len(jobs)==2 and all(reminders.still_valid(c,j,due) for j in jobs)
        refreshes=[];invalidations=[];original=db.sync_pending
        def refresh(c):refreshes.append(True);return original(c)
        monkeypatch.setattr(db,'sync_pending',refresh)
        monkeypatch.setattr(device_sync,'invalidate_family',lambda:invalidations.append(True))
        def snapshot():
            with db.tx(snapshot=True) as c:
                return tuple(tuple(tuple(r) for r in c.execute(q)) for q in (
                    'SELECT * FROM events ORDER BY id','SELECT * FROM series_versions ORDER BY id',
                    'SELECT * FROM push_jobs ORDER BY id'))
        before=snapshot()
        for invalid in ([ids[0]], [ids[0],ids[0]], [ids[0],True], list(range(1,22))):
            assert p.post(path,json={'event_ids':invalid}).status_code==422
        assert p.post(path,json={'event_ids':[ids[0],unrelated]}).status_code==409
        assert p.post(path,json={'event_ids':[ids[0],999999]}).status_code==409
        assert p.post(path,json={**body,'confirm':True}).status_code==422
        preview=p.post(path,json=body);assert preview.status_code==200,preview.text
        review=preview.json();assert not review['changed'] and not review['confirmed']
        assert [x['id'] for x in review['reports']]==ids
        assert snapshot()==before and not refreshes and not invalidations
        # An edit followed by a revert still invalidates the historical review.
        for title in ('Changed stay','Shared stay'):
            assert p.put(f'/api/planner/series/{ids[1]}',json={**events[1],'title':title}).status_code==200
        refreshes.clear();invalidations.clear();before=snapshot()
        confirm={**body,'confirm':True,'revision':review['revision']}
        assert p.post(path,json=confirm).status_code==409
        assert snapshot()==before and not refreshes and not invalidations
        review=p.post(path,json={'event_ids':list(reversed(ids))}).json()
        confirm={**body,'confirm':True,'revision':review['revision']}
        with monkeypatch.context() as m:
            def fail(c):raise RuntimeError('synthetic refresh failure')
            m.setattr(db,'sync_pending',fail)
            with pytest.raises(RuntimeError,match='synthetic refresh failure'):p.post(path,json=confirm)
        assert snapshot()==before and not invalidations
        result=p.post(path,json=confirm);assert result.status_code==200,result.text
        assert result.json()['changed'] and result.json()['confirmed']
        assert refreshes==[True] and invalidations==[True]
        assert p.post(path,json=confirm).status_code==409
        assert refreshes==[True] and invalidations==[True]
        for uid,kid in ((first,a),(second,b)):
            result=kid.get('/api/planner/agenda',params={'child_id':uid,'first':str(day),'last':str(day)}).json()
            assert not any(e['id'] in ids for e in result['events'])
        with db.tx() as c:
            assert c.execute('SELECT archived FROM events WHERE id=?',(unrelated,)).fetchone()[0]==0
            assert all(c.execute('SELECT archived FROM events WHERE id=?',(i,)).fetchone()[0] for i in ids)
            assert all(c.execute('SELECT archived FROM series_versions WHERE event_id=? ORDER BY id DESC LIMIT 1',(i,)).fetchone()[0] for i in ids)
            assert all(not reminders.still_valid(c,j,due) for j in jobs)
        sent=[]
        reminders.tick(lambda *args:sent.append(args) or 201,due)
        assert not sent
        with db.tx() as c:assert c.execute("SELECT COUNT(*) FROM push_jobs WHERE status='cancelled'").fetchone()[0]==2


def test_group_stay_edit_preserves_scope_and_rolls_back(clients,monkeypatch):
    from kidontrack import device_sync,reminders
    from test_finalization_family import guest
    p=clients;first,second=[create_child(p,name) for name in ('Alex','Casey')]
    h1=home(p,first,'Home A');h2=home(p,second,'Home B')
    day=date.fromisoformat(db.today())+timedelta(days=3)
    instant=datetime.combine(day,time(17),tzinfo=timezone.utc)
    for uid,hid in ((first,h1),(second,h2)):
        rule(p,uid,hid,{'start':str(day-timedelta(days=1))},'00:00','00:00',5)
    events=[]
    for uid,hid,zone in ((first,h1,'Europe/Lisbon'),(second,h2,'America/New_York')):
        start=instant.astimezone(planner.zone(zone));end=start+timedelta(hours=1)
        events.append({'child_id':uid,'home_id':hid,'title':'Shared stay','kind':'trip',
                       'repeat':{'start':start.date().isoformat()},'material':['Bottle'],
                       'start_time':start.strftime('%H:%M'),'end_time':end.strftime('%H:%M'),
                       'end_day_offset':0,'timezone':zone,'reminder_minutes':[1440]})
    created=p.post('/api/planner/series/batch',json={'events':events});assert created.status_code==200,created.text
    ids=created.json()['ids'];path='/api/planner/series/batch-edit';body={'event_ids':ids}
    _,scoped=guest(p,[{'child_id':first,'home_id':h1,'can_edit':True}])
    with scoped,child('Alex') as a,child('Casey') as b:
        for actor in (a,scoped):assert actor.post(path,json=body).status_code==403
        for i,kid in enumerate((a,b)):
            data={'endpoint':f'https://fcm.googleapis.com/fcm/send/edit-fixture-{i}',
                  'keys':{'p256dh':reminders.b64(b'\x04'+b'a'*64),'auth':reminders.b64(b'b'*16)}}
            assert kid.put('/api/reminders/subscription',json=data).status_code==200
        due=instant-timedelta(days=1)
        with db.tx(True) as c:reminders.schedule(c,due)
        with db.tx() as c:
            jobs=c.execute("SELECT * FROM push_jobs WHERE status='pending'").fetchall()
            assert len(jobs)==2 and all(reminders.still_valid(c,j,due) for j in jobs)
        sync=[];invalidations=[];original=db.sync_pending
        def refresh(c):sync.append(True);return original(c)
        monkeypatch.setattr(db,'sync_pending',refresh)
        monkeypatch.setattr(device_sync,'invalidate_family',lambda:invalidations.append(True))
        def snapshot():
            with db.tx(snapshot=True) as c:
                return tuple(tuple(tuple(r) for r in c.execute(q)) for q in (
                    'SELECT * FROM events ORDER BY id','SELECT * FROM series_versions ORDER BY id',
                    'SELECT * FROM push_jobs ORDER BY id'))
        before=snapshot()
        preview=p.post(path,json=body);assert preview.status_code==200,preview.text
        review=preview.json();assert not review['changed'] and not review['confirmed']
        assert snapshot()==before and not sync and not invalidations
        originals=[]
        for r in review['reports']:
            event=r['event']
            originals.append({'event_id':r['id'],'title':event['title'],'start':event['repeat']['start'],
                              **{k:event[k] for k in ('start_time','end_time','end_day_offset','timezone')}})
        confirmation={**body,'confirm':True,'revision':review['revision']}
        unchanged=p.post(path,json={**confirmation,'changes':originals})
        assert unchanged.status_code==200 and unchanged.json()['confirmed'] and not unchanged.json()['changed']
        assert snapshot()==before and not sync and not invalidations
        assert p.post('/api/planner/series/batch-archive',json=confirmation).status_code==409
        archive=p.post('/api/planner/series/batch-archive',json=body).json()
        assert archive['revision']!=review['revision']
        assert p.post(path,json={**confirmation,'revision':archive['revision'],'changes':originals}).status_code==409
        changes=[]
        for row in originals:
            zone=planner.zone(row['timezone']);start=(instant+timedelta(hours=2)).astimezone(zone)
            end=start+timedelta(hours=1)
            changes.append({**row,'title':'Revised stay','start':str(start.date()),
                            'start_time':start.strftime('%H:%M'),'end_time':end.strftime('%H:%M')})
        for invalid in ([changes[0],changes[0]],[changes[0],{**changes[1],'event_id':999999}],
                        [changes[0],{**changes[1],'home_id':h1}]):
            assert p.post(path,json={**confirmation,'changes':invalid}).status_code==422
        assert p.post(path,json={**confirmation,'changes':[changes[0],{**changes[1],'timezone':'invalid'}]}).status_code==422
        assert p.post(path,json={**confirmation,'changes':[changes[0],{**changes[1],'end_time':'00:00'}]}).status_code==422
        assert snapshot()==before and not sync and not invalidations
        for title in ('Other title','Shared stay'):
            assert p.put(f'/api/planner/series/{ids[1]}',json={**events[1],'title':title}).status_code==200
        sync.clear();invalidations.clear();before=snapshot()
        assert p.post(path,json={**confirmation,'changes':changes}).status_code==409
        assert snapshot()==before and not sync and not invalidations
        confirmation['revision']=p.post(path,json=body).json()['revision']
        with monkeypatch.context() as m:
            def fail(c):raise RuntimeError('synthetic refresh failure')
            m.setattr(db,'sync_pending',fail)
            with pytest.raises(RuntimeError,match='synthetic refresh failure'):
                p.post(path,json={**confirmation,'changes':changes})
        assert snapshot()==before and not sync and not invalidations
        result=p.post(path,json={**confirmation,'changes':changes});assert result.status_code==200,result.text
        assert result.json()['confirmed'] and result.json()['changed']
        assert sync==[True] and invalidations==[True]
        assert p.post(path,json={**confirmation,'changes':changes}).status_code==409
        for uid,hid,kid,event_id,original_event in zip((first,second),(h1,h2),(a,b),ids,events):
            result=kid.get('/api/planner/agenda',params={'child_id':uid,'first':str(day),'last':str(day)}).json()
            revised,=[event for event in result['events'] if event['id']==event_id]
            assert datetime.fromisoformat(revised['start'])==instant+timedelta(hours=2)
            assert revised['title']=='Revised stay' and revised['home_id']==hid
            assert revised['timezone']==original_event['timezone']
            assert revised['material']==[{'name':'Bottle','checked':False}]
        with db.tx() as c:
            assert all(not reminders.still_valid(c,j,due) for j in jobs)
        sent=[];reminders.tick(lambda *args:sent.append(args) or 201,due)
        assert not sent
        with db.tx() as c:assert c.execute("SELECT COUNT(*) FROM push_jobs WHERE status='cancelled'").fetchone()[0]==2


def test_group_stay_edit_rejects_invalid_civil_time_and_recurrence_reanchor(clients):
    p=clients;first,second=[create_child(p,name) for name in ('Alex','Casey')]
    # The civil spring-forward gap is independent of the test runner clock.
    day='2027-03-28'
    base={'title':'Synthetic stay','kind':'stage','repeat':{'start':day},
          'timezone':'Europe/Brussels','start_time':'09:00','end_time':'10:00','end_day_offset':0}
    events=[{**base,'child_id':first},{**base,'child_id':second,'repeat':{'start':day,'frequency':'daily','count':3}}]
    created=p.post('/api/planner/series/batch',json={'events':events});assert created.status_code==200,created.text
    ids=created.json()['ids'];path='/api/planner/series/batch-edit';body={'event_ids':ids}
    review=p.post(path,json=body).json()
    changes=[]
    for r in review['reports']:
        event=r['event']
        changes.append({'event_id':r['id'],'title':event['title'],'start':event['repeat']['start'],
                        **{k:event[k] for k in ('start_time','end_time','end_day_offset','timezone')}})
    confirmation={**body,'confirm':True,'revision':review['revision']}
    for edits,code in (([{**changes[0],'start_time':'02:30'},changes[1]],422),
                       ([{**changes[0],'title':'Not applied'},{**changes[1],'start':'2027-03-29'}],409)):
        assert p.post(path,json={**confirmation,'changes':edits}).status_code==code
        assert p.post(path,json=body).json()==review
    result=p.post(path,json={**confirmation,'changes':[changes[0],{**changes[1],'title':'Revised stage'}]})
    assert result.status_code==200 and result.json()['changed']
    after=p.post(path,json=body).json()['reports']
    assert after[1]['event']=={**review['reports'][1]['event'],'title':'Revised stage'}


def test_reusable_stay_routine_profiles_respect_kind_home_and_occurrences(clients):
    p=clients;first,second=[create_child(p,name) for name in ('Alex','Casey')]
    day=date.fromisoformat(db.today());tomorrow=day+timedelta(days=1)
    a=home(p,first,'Home A');b=home(p,first,'Home B')
    rule(p,first,a,{'start':str(day),'frequency':'daily'},'00:00','00:00',1)
    normal,_=make_task(p,[first,second],title='Ordinary noon',due_time='12:00')
    retained,_=make_task(p,[first,second],title='Keep',due_time='12:30')
    profile,task=make_task(p,[first,second],title='Stage profile',due_time='13:00')
    morning,_=make_task(p,[first,second],title='Morning',due_time='08:00')
    options=f'/api/family/task-options/{profile}'
    assert p.put(options,json={'stay_kinds':['stage']}).status_code==200
    assert p.put(f'/api/family/task-options/{retained}',json={'during_stay':True}).status_code==200
    assert p.put(options,json={'stay_kinds':['stage','stage']}).status_code==422
    assert p.put(options,json={'stay_kinds':['school']}).status_code==422
    # An older editor must not erase the new profile on an unrelated edit.
    assert p.put(options,json={'steps':['Bottle']}).status_code==200
    assert p.get(options).json()['stay_kinds']==['stage']
    def create(uid,kind,home_id=None,**kw):
        data={'child_id':uid,'home_id':home_id,'title':'Synthetic stay','kind':kind,
              'repeat':{'start':str(day)},'start_time':'09:00','end_time':'16:00','end_day_offset':0,**kw}
        r=p.post('/api/planner/series',json=data);assert r.status_code==200,r.text
        return r.json()['id']
    stage=create(first,'stage',a,repeat={'start':str(day),'frequency':'daily','count':2})
    assert p.put(options,json={'stay_event_id':stage,'stay_kinds':['stage']}).status_code==422
    wrong=create(second,'camp')
    remote=create(first,'stage',b)
    for eid in (wrong,remote):assert p.put(f'/api/family/event-options/{eid}',json={'routine':'replace'}).status_code==200
    with child('Alex') as alex,child('Casey') as casey:
        def tasks(account,**kw):return {x['task_id'] for x in items(account,**kw)}
        assert tasks(alex)=={normal,retained,morning}
        assert tasks(casey)=={retained,morning}
        assert alex.put(options,json={'stay_kinds':['camp']}).status_code==403
        assert p.put(f'/api/family/event-options/{stage}',json={'routine':'suspend'}).status_code==200
        assert tasks(alex)=={retained,morning}
        assert p.put(f'/api/family/event-options/{stage}',json={'routine':'replace'}).status_code==200
        assert tasks(alex)=={retained,profile,morning}
        assert tasks(casey)=={retained,morning}
        def future():
            with db.tx() as c:
                return {r[0] for r in c.execute('SELECT o.task_id FROM occurrences o JOIN occurrence_users m ON m.occurrence_id=o.id WHERE o.day=? AND o.archived=0 AND m.user_id=?',(str(tomorrow),first))}
        with db.tx(True) as c:db.sync_day(c,str(tomorrow))
        assert future()=={retained,profile,morning}
        from test_occurrence_edits import cancel,restore
        cancel(p,stage,day)
        assert tasks(alex)=={normal,retained,morning}
        assert future()=={retained,profile,morning}
        restore(p,stage,day)
        assert tasks(alex)=={retained,profile,morning}
        assert p.delete(f'/api/planner/series/{stage}').status_code==200
        assert tasks(alex)=={normal,retained,morning}
        assert future()=={normal,retained,morning}
        another=create(first,'stage',a)
        assert p.put(f'/api/family/event-options/{another}',json={'routine':'replace'}).status_code==200
        assert tasks(alex)=={retained,profile,morning}
        assert p.get(options).json()['steps']==['Bottle']
        # Task profile survives a reboot/migration pass without new schema.
        db.init()
        assert tasks(alex)=={retained,profile,morning}
        assert p.get(options).json()['stay_kinds']==['stage']
        empty_routine=p.post('/api/routines',json={'name':'No clock'}).json()['id']
        assert p.put(f'/api/tasks/{profile}',json={**task,'routine_id':empty_routine,'due_time':None}).status_code==409
        # Removing the last time anchor via a routine change is also rejected.
        assert p.put(f'/api/tasks/{profile}',json={**task,'routine_id':empty_routine}).status_code==200
        assert p.put(f'/api/routines/{empty_routine}',json={'name':'No clock','start_time':'13:00'}).status_code==200
        assert p.put(f'/api/tasks/{profile}',json={**task,'routine_id':empty_routine,'due_time':None}).status_code==200
        assert p.put(f'/api/routines/{empty_routine}',json={'name':'No clock','start_time':None}).status_code==409


def test_group_stay_review_rejects_occurrence_edit_and_restore(clients):
    from test_occurrence_edits import edit,restore
    p=clients;first,second=[create_child(p,name) for name in ('Alex','Casey')]
    day=date.fromisoformat(db.today())+timedelta(days=3)
    base={'title':'Synthetic stay','kind':'trip','repeat':{'start':str(day)},
          'timezone':'Europe/Brussels','start_time':'09:00','end_time':'10:00','end_day_offset':0}
    result=p.post('/api/planner/series/batch',json={'events':[{**base,'child_id':u} for u in (first,second)]})
    assert result.status_code==200,result.text
    ids=result.json()['ids'];body={'event_ids':ids}
    archive='/api/planner/series/batch-archive';modify='/api/planner/series/batch-edit'
    old_archive=p.post(archive,json=body).json();old_edit=p.post(modify,json=body).json()
    changes=[]
    for r in old_edit['reports']:
        e=r['event'];changes.append({'event_id':r['id'],'title':'Updated stay','start':e['repeat']['start'],
              **{k:e[k] for k in ('start_time','end_time','end_day_offset','timezone')}})
    edit(p,ids[0],day,title='Occurrence revised')
    restore(p,ids[0],day)
    assert p.post(archive,json={**body,'confirm':True,'revision':old_archive['revision']}).status_code==409
    assert p.post(modify,json={**body,'confirm':True,'revision':old_edit['revision'],'changes':changes}).status_code==409
    for uid in (first,second):assert p.get('/api/planner/series',params={'child_id':uid}).json()[0]['title']==base['title']
    fresh=p.post(modify,json=body).json()
    assert p.post(modify,json={**body,'confirm':True,'revision':fresh['revision'],'changes':changes}).json()['changed']


def test_a18_two_languages_same_instant_no_cross_child_or_scoped_delivery(clients):
    from kidontrack import reminders
    from kidontrack.localization import message
    from test_finalization_family import guest
    p=clients;first,second,outsider=[create_child(p,name) for name in ('Alex','Casey','Taylor')]
    h=home(p,first,'Home A');_,scoped=guest(p,[{'child_id':first,'home_id':h,'can_edit':False}])
    # The same instant, in different local clocks and with different preferences.
    day=date.fromisoformat(db.today())+timedelta(days=2)
    at=datetime.combine(day,time(17),tzinfo=timezone.utc)
    for uid,zone in ((first,'Europe/Brussels'),(second,'America/New_York')):
        start=at.astimezone(planner.zone(zone));end=start+timedelta(hours=1)
        body={'child_id':uid,'title':f'Confidential fixture {uid}','repeat':{'start':str(start.date())},
              'start_time':start.strftime('%H:%M'),'end_time':end.strftime('%H:%M'),'end_day_offset':0,
              'timezone':zone,'reminder_minutes':[0]}
        assert p.post('/api/planner/series',json=body).status_code==200
    with child('Alex') as a,child('Casey') as b,child('Taylor') as x,scoped:
        for i,(client,language,zone) in enumerate(((a,'fr','Europe/Brussels'),(b,'nl','America/New_York'),(x,'de','Europe/Berlin'))):
            assert client.put('/api/preferences',json={'language':language}).status_code==200
            body={'endpoint':f'https://fcm.googleapis.com/fcm/send/locale-fixture-{i}',
                  'keys':{'p256dh':reminders.b64(b'\x04'+b'a'*64),'auth':reminders.b64(b'b'*16)},'timezone':zone}
            assert client.put('/api/reminders/subscription',json=body).status_code==200
        denied={'endpoint':'https://fcm.googleapis.com/fcm/send/scoped-fixture',
                'keys':{'p256dh':reminders.b64(b'\x04'+b'a'*64),'auth':reminders.b64(b'b'*16)}}
        assert scoped.put('/api/reminders/subscription',json=denied).status_code==403
        sent=[]
        reminders.tick(lambda sub,key,payload:sent.append((sub['user_id'],payload)) or 201,at)
        reminders.tick(lambda sub,key,payload:sent.append((sub['user_id'],payload)) or 201,at+timedelta(seconds=1))
        assert len(sent)==2
        for uid,lang in ((first,'fr'),(second,'nl')):
            payload,=[p for user,p in sent if user==uid]
            assert payload['body']==message(lang,'push_reminder_text')
            assert payload['snooze']==message(lang,'push_snooze_10')
            assert set(payload)=={'title','body','job','snooze'} and payload['title']=='KidOnTrack'
            assert 'Confidential fixture' not in str(payload)
        with db.tx() as c:
            jobs=c.execute("SELECT j.due,j.status,p.user_id FROM push_jobs j JOIN push_subscriptions p ON p.id=j.subscription_id ORDER BY p.user_id").fetchall()
            assert [(j['due'],j['status'],j['user_id']) for j in jobs]==[(reminders.stamp(at),'sent',first),(reminders.stamp(at),'sent',second)]


def test_a18_two_languages_delivered_at_same_instant_without_private_content(clients):
    from kidontrack import reminders
    p=clients;ids=[create_child(p,name) for name in ('Alex','Casey')]
    instant=datetime.combine(date.fromisoformat(db.today())+timedelta(days=2),time(17),tzinfo=timezone.utc)
    sent=[]
    from contextlib import ExitStack
    with ExitStack() as stack:
        for i,(uid,name,lang,zone) in enumerate(zip(ids,('Alex','Casey'),('fr','nl'),('Europe/Lisbon','America/New_York'))):
            local=instant.astimezone(planner.zone(zone))
            response=p.post('/api/planner/series',json={'child_id':uid,'title':f'Synthetic private event {i}',
                'repeat':{'start':str(local.date())},'start_time':local.strftime('%H:%M'),
                'end_time':(local+timedelta(hours=1)).strftime('%H:%M'),'end_day_offset':0,
                'timezone':zone,'travel':0,'preparation':0,'reminder_minutes':[0]})
            assert response.status_code==200,response.text
            kid=stack.enter_context(child(name))
            assert kid.put('/api/preferences',json={'language':lang}).status_code==200
            assert kid.put('/api/reminders/subscription',json={
                'endpoint':f'https://fcm.googleapis.com/fcm/send/a18-fixture-{i}',
                'keys':{'p256dh':reminders.b64(b'\x04'+b'a'*64),'auth':reminders.b64(b'b'*16)},
                'timezone':zone}).status_code==200
            assert kid.get('/api/planner/agenda',params={'child_id':ids[1-i],
                'first':str(local.date()),'last':str(local.date())}).status_code==403
        reminders.tick(lambda sub,key,payload:sent.append((sub['user_id'],payload)) or 201,instant)
        reminders.tick(lambda sub,key,payload:sent.append((sub['user_id'],payload)) or 201,instant+timedelta(seconds=1))
        assert len(sent)==2
        by_child=dict(sent)
        assert set(by_child)==set(ids)
        assert by_child[ids[0]]['body']=='Un rappel KidOnTrack t’attend.'
        assert by_child[ids[1]]['body']=='Er wacht een KidOnTrack-herinnering.'
        assert by_child[ids[0]]['snooze']=='Dans 10 min'
        assert by_child[ids[1]]['snooze']=='Over 10 min'
        assert all(set(payload)=={'title','body','job','snooze'} and 'Synthetic private' not in str(payload)
                   for payload in by_child.values())
        with db.tx() as c:
            jobs=c.execute("SELECT due,status FROM push_jobs ORDER BY id").fetchall()
            assert len(jobs)==2 and all(r['due']==reminders.stamp(instant) and r['status']=='sent' for r in jobs)
