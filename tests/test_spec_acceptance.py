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
