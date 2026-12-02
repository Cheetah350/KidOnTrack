from datetime import date, datetime, timezone
from kidontrack import db, planner
from test_app import clients, create_child, child, make_task, items

BASE={'start':'2026-11-30','frequency':'weekly','interval':2}
def test_custody_and_exceptions(clients):
    p=clients; a=create_child(p,'Alex'); b=create_child(p,'Casey'); s=child('Alex')
    def home(uid,name):return p.post('/api/planner/homes',json={'child_id':uid,'name':name}).json()['id']
    h=home(a,'Home A'); j=home(a,'Home B'); other=home(b,'Other')
    rule={'child_id':a,'home_id':h,'repeat':BASE,'start_time':'16:00','end_time':'08:00','end_day_offset':7}
    assert p.post('/api/planner/custody',json=rule).status_code==200
    assert p.post('/api/planner/custody',json={**rule,'home_id':other}).status_code==404
    def ctx(at):return p.get('/api/planner/context',params={'child_id':a,'at':at}).json()
    assert ctx('2026-11-30T14:59:59Z')['status']=='unassigned'
    assert ctx('2026-11-30T15:00:00Z')['home_id']==h
    assert ctx('2026-12-07T07:00:00Z')['status']=='unassigned'
    assert p.post('/api/planner/custody',json={**rule,'home_id':j}).status_code==200
    assert ctx('2026-12-01T10:00:00Z')['status']=='conflict'
    assert p.post('/api/planner/custody',json={**rule,'home_id':j,'priority':20,'repeat':{'start':'2026-12-01'},'start_time':'00:00','end_time':'00:00','end_day_offset':1}).status_code==200
    assert ctx('2026-12-01T10:00:00Z')['home_id']==j
    assert s.get('/api/planner/context',params={'child_id':b,'at':'2026-12-01T10:00:00Z'}).status_code==403
    assert s.post('/api/planner/homes',json={'child_id':a,'name':'Denied'}).status_code==403

def test_ordinal_and_dst():
    one=planner.Repeat(start=date(2026,1,1),frequency='monthly',weekdays=[5],ordinal=1)
    three=one.model_copy(update={'ordinal':3})
    assert one.matches(date(2026,1,3)) and not one.matches(date(2026,1,31))
    assert three.matches(date(2026,1,17)) and not three.matches(date(2026,1,24))
    span=planner.Span(repeat={'start':'2026-03-29'},start_time='02:30',end_time='04:00',end_day_offset=0)
    assert span.bounds(date(2026,3,29)) is None
    span=planner.Span(repeat={'start':'2026-03-28'},start_time='12:00',end_time='12:00',end_day_offset=1)
    x,y=span.bounds(date(2026,3,28));assert (y-x).total_seconds()==23*3600

def test_agenda_packing_privacy_and_export(clients):
    p=clients;a=create_child(p,'Alex');b=create_child(p,'Casey');s=child('Alex');t=child('Casey')
    e={'child_id':a,'title':'Football','repeat':{'start':'2026-12-01','frequency':'weekly'},'start_time':'18:30','end_time':'19:30','end_day_offset':0,'travel':20,'preparation':20,'material':['Boots','Water'],'reminder_minutes':[5,15]}
    r=p.post('/api/planner/series',json=e);assert r.status_code==200,r.text;i=r.json()['id']
    q={'child_id':a,'first':'2026-12-01','last':'2026-12-08'}
    def events(c=s):return c.get('/api/planner/agenda',params=q).json()['events']
    x=events()[0];assert x['preparation']=='2026-12-01T16:50:00+00:00';assert x['departure']=='2026-12-01T17:10:00+00:00';assert len(events())==2
    assert t.get('/api/planner/agenda',params=q).status_code==403
    pack={'day':'2026-12-01','item':'Boots','checked':True}
    assert t.put(f'/api/planner/packing/{i}',json=pack).status_code==403
    assert s.put(f'/api/planner/packing/{i}',json=pack).status_code==200
    assert events()[0]['material'][0]['checked'] and not events()[1]['material'][0]['checked']
    assert s.put(f'/api/planner/packing/{i}',json={**pack,'day':'2026-12-02'}).status_code==400
    assert p.post('/api/planner/series',json={**e,'title':'Overlap'}).status_code==200
    assert s.get('/api/planner/agenda',params=q).json()['conflicts']
    assert 'BEGIN:VEVENT' in s.get('/api/planner/export.ics',params=q).text
    assert t.get('/api/planner/export.ics',params=q).status_code==403
    assert s.delete(f'/api/planner/series/{i}').status_code==403

def test_contextual_task_and_catalog(clients):
    p=clients;a=create_child(p,'Alex');s=child('Alex');today=db.today(); tid,_=make_task(p,[a])
    h=p.post('/api/planner/homes',json={'child_id':a,'name':'A'}).json()['id']
    assert p.put(f'/api/planner/task-context/{tid}',json={'child_id':a,'home_id':h}).status_code==200
    assert not items(s)
    assert p.post('/api/planner/custody',json={'child_id':a,'home_id':h,'repeat':{'start':today}}).status_code==200
    assert len(items(s))==1
    r=p.post('/api/planner/catalog',json={'kind':'material','labels':{'fr':'Sac','en':'Bag'}});assert r.status_code==200
    assert s.get('/api/planner/catalog').json()[0]['labels']['en']=='Bag'
    assert s.delete('/api/planner/catalog/'+str(r.json()['id'])).status_code==403
    assert p.delete('/api/planner/catalog/'+str(r.json()['id'])).status_code==200
    assert not s.get('/api/planner/catalog').json()

def test_csv_preview_confirm_dedup(clients):
    p=clients;a=create_child(p,'Alex');s=child('Alex')
    body={'child_id':a,'content':'title,date,start,end,material\nMath,2026-12-01,08:00,09:00,Book|Pen\n'}
    assert s.post('/api/planner/import/csv/preview',json=body).status_code==403
    r=p.post('/api/planner/import/csv/preview',json=body);assert r.status_code==200,r.text
    assert p.get('/api/planner/series',params={'child_id':a}).json()==[]
    confirmed={'child_id':a,'events':r.json()['events']}
    assert p.post('/api/planner/import/confirm',json=confirmed).json()=={'inserted':1,'skipped':0}
    assert p.post('/api/planner/import/confirm',json=confirmed).json()=={'inserted':0,'skipped':1}
    assert p.post('/api/planner/import/csv/preview',json={**body,'content':'title,date,start,end\nBad,2026-13-01,08:00,09:00'}).status_code==400

def test_holidays_preview_cache(clients,monkeypatch):
    p=clients;a=create_child(p,'Alex');calls=[]
    def fake(path,params):
        calls.append((path,params));return [{'id':'fixture','startDate':'2026-12-21','endDate':'2027-01-03','name':[{'language':'FR','text':'Noël'}]}]
    monkeypatch.setattr(planner,'fetch_holidays',fake)
    q={'child_id':a,'country':'BE','group':'fixture-group','language':'FR','first':'2026-12-01','last':'2027-01-31'}
    assert p.post('/api/planner/holidays/preview',json={**q,'group':''}).status_code==422
    r=p.post('/api/planner/holidays/preview',json=q);assert r.status_code==200,r.text
    assert r.json()['events'][0]['end_day_offset']==14
    assert p.post('/api/planner/holidays/preview',json=q).status_code==200 and len(calls)==1
    assert 'child_id' not in calls[0][1] and not p.get('/api/planner/series',params={'child_id':a}).json()
    with db.tx(True) as c:c.execute("UPDATE holiday_cache SET fetched_at='2000-01-01T00:00:00+00:00'")
    def fail(*a):raise OSError('offline')
    monkeypatch.setattr(planner,'fetch_holidays',fail)
    assert p.post('/api/planner/holidays/preview',json=q).json()['stale']

def test_planner_locales():
    import json,re
    from pathlib import Path
    root=Path(__file__).parents[1]/'kidontrack/static'
    source=(root/'planner.js').read_text();keys=set(re.findall(r"P\('([^']+)'\)",source))|set(re.findall(r"plan(?:Input|Select)\('([^']+)'",source))
    for p in (root/'locales').glob('[a-z][a-z].json'):
        d=json.loads(p.read_text());assert keys<=d.keys(),(p,keys-d.keys())
