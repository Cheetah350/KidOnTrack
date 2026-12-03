"""Synthetic weather tests: no real provider access or family locations."""
from datetime import datetime, timezone
from pathlib import Path
import time
import pytest
import requests
from kidontrack import db, weather
from test_app import clients,create_child,child

@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*a,**k):raise AssertionError('Unexpected live weather call')
    monkeypatch.setattr(weather,'request_json',forbidden)
    monkeypatch.setattr(weather,'last_search',None)

def home(p,uid,name):
    return p.post('/api/planner/homes',json={'child_id':uid,'name':name}).json()['id']

def config(p,h,lat=12.3456,**kw):
    body={'label':'Synthetic town','lat':lat,'lon':45.6789,'show_range':True,'advice':True,**kw}
    return p.put(f'/api/weather/settings/{h}',json=body)

def fake(lat,lon):
    return {'temperature':6 if lat<20 else 22,'min':3,'max':9,'icon':'rain','advice':['cold','wet'],
            'day':datetime.now(timezone.utc).date().isoformat(),'timezone':'UTC'}

def test_opt_in_shared_cache_and_isolation(clients,monkeypatch):
    p=clients; a=create_child(p,'Alex'); b=create_child(p,'Casey')
    ha=home(p,a,'Home A');hb=home(p,b,'Home B')
    x=child('Alex');y=child('Casey')
    assert x.get('/api/weather/today').json()=={'weather':None}
    assert p.get('/api/weather/today').status_code==403
    for client in (x,y):
        assert client.get('/api/weather/settings').status_code==403
        assert client.post('/api/weather/search',json={'query':'Fixture'}).status_code==403
        assert config(client,ha).status_code==403
        assert client.delete(f'/api/weather/settings/{ha}').status_code==403
    calls=[]
    def get(lat,lon):calls.append((lat,lon));return fake(lat,lon)
    monkeypatch.setattr(weather,'fetch_forecast',get)
    assert config(p,ha).status_code==200
    assert config(p,hb,show_range=False,advice=False).status_code==200
    result=x.get('/api/weather/today').json()['weather']
    assert result['temperature']==6 and result['min']==3 and result['advice']==['cold','wet']
    assert not {'lat','lon','label','home_id','timezone'}&set(result)
    assert set(y.get('/api/weather/today').json()['weather'])=={'temperature','icon','fetched','stale'}
    assert calls==[(12.35,45.68)]
    assert p.delete(f'/api/weather/settings/{ha}').status_code==200
    assert x.get('/api/weather/today').json()=={'weather':None}
    assert y.get('/api/weather/today').json()['weather']['temperature']==6
    assert p.delete(f'/api/weather/settings/{hb}').status_code==200
    with db.tx() as c:assert c.execute('SELECT count(*) FROM weather_cache').fetchone()[0]==0

def test_custody_switch_and_conflict(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');x=child('Alex')
    a=home(p,uid,'A');b=home(p,uid,'B')
    assert config(p,a).status_code==200
    assert config(p,b,lat=23.456).status_code==200
    monkeypatch.setattr(weather,'fetch_forecast',fake)
    assert x.get('/api/weather/today').json()=={'weather':None}
    rule={'child_id':uid,'home_id':a,'repeat':{'start':db.today()},'start_time':'00:00','end_time':'00:00','end_day_offset':1}
    assert p.post('/api/planner/custody',json=rule).status_code==200
    assert x.get('/api/weather/today').json()['weather']['temperature']==6
    other=p.post('/api/planner/custody',json={**rule,'home_id':b}).json()['id']
    assert x.get('/api/weather/today').json()=={'weather':None}
    assert p.delete(f'/api/planner/custody/{other}').status_code==200
    assert p.post('/api/planner/custody',json={**rule,'home_id':b,'priority':20}).status_code==200
    assert x.get('/api/weather/today').json()['weather']['temperature']==22

def test_failure_backoff_staleness_and_expiry(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');x=child('Alex');h=home(p,uid,'A')
    assert config(p,h).status_code==200
    monkeypatch.setattr(weather,'fetch_forecast',fake)
    assert x.get('/api/weather/today').json()['weather']['stale'] is False
    calls=[]
    def fail(*a):calls.append(a);raise requests.Timeout()
    monkeypatch.setattr(weather,'fetch_forecast',fail)
    with db.tx(True) as c:c.execute('UPDATE weather_cache SET fetched=?,attempted=?',(int(time.time())-1801,int(time.time())-1801))
    # Near UTC midnight stale entries can be from the preceding local day:
    # fixture forecast's day is current, so this tests explicit age separately.
    result=x.get('/api/weather/today').json()['weather']
    assert result['stale'] and 'advice' not in result and 'min' not in result
    assert x.get('/api/weather/today').json()['weather']['stale'] and len(calls)==1
    with db.tx(True) as c:c.execute('UPDATE weather_cache SET fetched=?',(int(time.time())-21601,))
    assert x.get('/api/weather/today').json()=={'weather':None}
    assert len(calls)==1

def test_change_during_fetch_never_displays_old_home(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');h=home(p,uid,'A');x=child('Alex')
    assert config(p,h).status_code==200
    def switched(lat,lon):
        with db.tx(True) as c:c.execute('DELETE FROM weather_homes WHERE home_id=?',(h,))
        return fake(lat,lon)
    monkeypatch.setattr(weather,'fetch_forecast',switched)
    assert x.get('/api/weather/today').json()=={'weather':None}
    with db.tx() as c:assert c.execute('SELECT count(*) FROM weather_cache').fetchone()[0]==0

def test_geocoding_and_validation(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');h=home(p,uid,'A')
    calls=[]
    def mock(url,params):
        calls.append((url,params))
        return {'results':[{'name':'Fixture','admin1':'Region','country':'Country','latitude':12.3456,'longitude':45.6789},{'name':'Invalid','latitude':100,'longitude':0}]}
    monkeypatch.setattr(weather,'request_json',mock)
    response=p.post('/api/weather/search',json={'query':'Fixture','language':'fr'})
    assert response.status_code==200 and len(response.json())==1
    assert response.json()[0]['lat']==12.35 and response.json()[0]['label']=='Fixture, Region, Country'
    assert calls==[(weather.SEARCH_URL,{'name':'Fixture','count':8,'language':'fr','format':'json'})]
    assert p.post('/api/weather/search',json={'query':'Fixture'}).status_code==429
    assert config(p,h,lat=91).status_code==422
    assert config(p,h,label=' ').status_code==422
    assert config(p,999999).status_code==404

def test_provider_parsing_and_daytime_advice(monkeypatch):
    day=datetime.now(timezone.utc).date().isoformat()
    data={'timezone':'UTC','current':{'temperature_2m':6.2,'weather_code':61,'is_day':1,'time':datetime.now(timezone.utc).replace(tzinfo=None,microsecond=0).isoformat()},
          'daily':{'time':[day],'temperature_2m_min':[1],'temperature_2m_max':[12]},
          'hourly':{'time':[day+'T02:00',day+'T08:00',day+'T13:00'],'temperature_2m':[-3,6,12],'precipitation_probability':[0,70,20]}}
    def mock(url,params):
        assert url==weather.FORECAST_URL
        assert set(params)=={'latitude','longitude','current','daily','hourly','timezone','forecast_days'}
        return data
    monkeypatch.setattr(weather,'request_json',mock)
    result=weather.fetch_forecast(12.35,45.68)
    assert result['temperature']==6 and result['icon']=='rain' and result['advice']==['cold','wet']
    data['current']['temperature_2m']=float('nan')
    with pytest.raises(ValueError):weather.fetch_forecast(12.35,45.68)

@pytest.mark.parametrize('code,icon',[(0,'sun'),(1,'partly'),(2,'partly'),(3,'cloud'),(45,'fog'),(56,'rain'),(66,'rain'),(75,'snow'),(82,'rain'),(96,'storm')])
def test_weather_code(code,icon):
    assert weather.condition(code,True)==icon
    assert weather.condition(0,False)=='moon'

def test_migrate_v14_preserves_rows_and_disables_weather(tmp_path):
    path=tmp_path/'fixture.sqlite3';db.init(path)
    with db.tx(True,path=path) as c:
        c.execute('DROP TABLE weather_cache');c.execute('DROP TABLE weather_homes')
        c.execute('PRAGMA user_version=14')
        c.execute("INSERT INTO routines(name,position) VALUES('Fixture',99)")
    db.init(path)
    with db.tx(path=path) as c:
        assert c.execute('PRAGMA user_version').fetchone()[0]==17
        assert c.execute("SELECT name FROM routines WHERE position=99").fetchone()[0]=='Fixture'
        assert c.execute('SELECT count(*) FROM weather_homes').fetchone()[0]==0

def test_disabled_weather_never_expands_custody(clients,monkeypatch):
    uid=create_child(clients,'Alex')
    home(clients,uid,'A')
    def unexpected(*a,**k):raise AssertionError('Disabled weather must not expand custody')
    monkeypatch.setattr(weather.planner,'context_at',unexpected)
    assert child('Alex').get('/api/weather/today').json()=={'weather':None}

def test_geocoding_distinguishes_homonyms_and_deduplicates(monkeypatch):
    a={'name':'Fixture','admin2':'District A','admin1':'Region','country':'Country','latitude':12,'longitude':45}
    b={**a,'admin2':'District B','latitude':13}
    monkeypatch.setattr(weather,'request_json',lambda *args,**kwargs:{'results':[a,b,a,{},'bad',{'name':'','latitude':0,'longitude':0}]})
    result=weather.search('Fixture','en')
    assert [x['label'] for x in result]==['Fixture, District A, Region, Country','Fixture, District B, Region, Country']
    monkeypatch.setattr(weather,'request_json',lambda *a,**k:{'results':{'bad':1}})
    with pytest.raises(ValueError):weather.search('Fixture','en')

def test_same_day_old_weather_is_not_presented_as_current(monkeypatch):
    from datetime import timedelta
    # Fixed clock makes midnight and daylight changes deterministic.
    now=datetime(2027,1,1,15,tzinfo=timezone.utc)
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return now.astimezone(tz)
    monkeypatch.setattr(weather,'datetime',Clock)
    monkeypatch.setattr(weather.time,'time',lambda:now.timestamp())
    day='2027-01-01'
    payload={'timezone':'UTC','current':{'temperature_2m':8,'weather_code':3,'is_day':1,'time':day+'T08:00'},
             'daily':{'time':[day],'temperature_2m_min':[3],'temperature_2m_max':[9]},
             'hourly':{'time':[day+'T08:00'],'temperature_2m':[8],'precipitation_probability':[0]}}
    monkeypatch.setattr(weather,'request_json',lambda *a,**k:payload)
    with pytest.raises(ValueError):weather.fetch_forecast(0,0)
    payload['current']['time']=day+'T14:45'
    assert weather.fetch_forecast(0,0)['temperature']==8
    payload['current']['is_day']=0.5
    with pytest.raises(ValueError):weather.fetch_forecast(0,0)
    payload['current']['is_day']=1
    payload['current']['weather_code']=3.5
    with pytest.raises(ValueError):weather.fetch_forecast(0,0)
