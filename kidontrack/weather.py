"""Optional home weather: explicit adult opt-in, no device geolocation."""
import json
import math
import time
from datetime import datetime, timezone
from threading import Lock
from zoneinfo import ZoneInfo

import requests
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from . import db, planner

FORECAST_URL = 'https://api.open-meteo.com/v1/forecast'
SEARCH_URL = 'https://geocoding-api.open-meteo.com/v1/search'
TTL = 1800
STALE = 21600
RETRY = 300
FETCH_LOCK = Lock()
SEARCH_LOCK = Lock()
last_search = None

def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS weather_homes(
        home_id INTEGER PRIMARY KEY REFERENCES homes(id) ON DELETE CASCADE,
        label TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL,
        show_range INTEGER NOT NULL, advice INTEGER NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS weather_cache(
        lat REAL NOT NULL, lon REAL NOT NULL, fetched INTEGER NOT NULL,
        attempted INTEGER NOT NULL, data TEXT, PRIMARY KEY(lat,lon))""")

class PlaceSearch(BaseModel):
    query: str = Field(min_length=2,max_length=80)
    language: str = Field('en',pattern=r'^[a-z]{2}$')

class Settings(BaseModel):
    label: str = Field(min_length=1,max_length=160)
    lat: float = Field(ge=-90,le=90,allow_inf_nan=False)
    lon: float = Field(ge=-180,le=180,allow_inf_nan=False)
    show_range: bool = True
    advice: bool = False

    @model_validator(mode='after')
    def clean(self):
        self.label = self.label.strip()
        if not self.label or any(ord(x)<32 or 0x202a<=ord(x)<=0x202e or 0x2066<=ord(x)<=0x2069 for x in self.label):
            raise ValueError('Invalid weather location')
        self.lat, self.lon = round(self.lat,2), round(self.lon,2)
        return self

def request_json(url,params):
    # Call sites use only the two fixed HTTPS provider URLs. No redirects,
    # credentials, client URLs, precise coordinates or family identifiers.
    with requests.get(url,params=params,timeout=(3,4),allow_redirects=False,stream=True) as response:
        if response.status_code != 200:
            raise ValueError('Provider unavailable')
        data=bytearray()
        deadline=time.monotonic()+5
        for chunk in response.iter_content(8192):
            data.extend(chunk)
            if len(data)>256_000 or time.monotonic()>deadline:
                raise ValueError('Provider response limit')
        value=json.loads(data)
        if not isinstance(value,dict):
            raise ValueError('Invalid provider response')
        return value

def search(query,language):
    result=request_json(SEARCH_URL,{'name':query,'count':8,'language':language,'format':'json'})
    candidates=result.get('results',[])
    if not isinstance(candidates,list):raise ValueError('Invalid geocoding response')
    out=[]
    seen=set()
    for item in candidates[:8]:
        if not isinstance(item,dict) or not isinstance(item.get('name'),str) or not item['name'].strip():continue
        try:
            name=', '.join(dict.fromkeys(item[k].strip() for k in ('name','admin2','admin1','country') if isinstance(item.get(k),str) and item[k].strip()))
            place=Settings(label=name,lat=item['latitude'],lon=item['longitude'])
        except (ValueError,KeyError,TypeError):
            continue
        key=(place.label,place.lat,place.lon)
        if key not in seen:
            seen.add(key)
            out.append(place.model_dump())
    return out

def numeric(value,lower,upper):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not lower<=value<=upper:
        raise ValueError('Invalid weather value')
    return value

def condition(code,day):
    if code==0:return 'sun' if day else 'moon'
    if code in (1,2):return 'partly'
    if code==3:return 'cloud'
    if code in (45,48):return 'fog'
    if code in (51,53,55,56,57,61,63,65,66,67,80,81,82):return 'rain'
    if code in (71,73,75,77,85,86):return 'snow'
    if code in (95,96,99):return 'storm'
    raise ValueError('Unknown weather code')

def fetch_forecast(lat,lon):
    raw=request_json(FORECAST_URL,{'latitude':lat,'longitude':lon,'current':'temperature_2m,weather_code,is_day',
        'daily':'temperature_2m_min,temperature_2m_max,precipitation_probability_max',
        'hourly':'temperature_2m,precipitation_probability','timezone':'auto','forecast_days':1})
    zone=ZoneInfo(raw['timezone'])
    current=raw['current']; daily=raw['daily']; hourly=raw['hourly']
    day=datetime.now(zone).date().isoformat()
    stamp=datetime.fromisoformat(current['time'])
    if stamp.tzinfo is not None or daily['time'][0]!=day or stamp.date().isoformat()!=day:
        raise ValueError('Outdated weather')
    # The current fields describe a local observation/model time, not the
    # HTTP fetch time. Reject wildly stale/future times even on the same day.
    observed=stamp.replace(tzinfo=zone).timestamp()
    if not -1800<=time.time()-observed<=7200:
        # At a fall-back transition, either valid fold may represent the sample.
        observed=stamp.replace(tzinfo=zone,fold=1).timestamp()
        if not -1800<=time.time()-observed<=7200:raise ValueError('Outdated weather')
    temp=numeric(current['temperature_2m'],-100,70)
    lo=numeric(daily['temperature_2m_min'][0],-100,70)
    hi=numeric(daily['temperature_2m_max'][0],-100,70)
    if lo>hi:raise ValueError('Invalid temperature range')
    code=numeric(current['weather_code'],0,99)
    is_day=numeric(current['is_day'],0,1)
    if int(code)!=code or is_day not in (0,1):raise ValueError('Invalid weather code')
    icon=condition(code,is_day==1)
    # Advice is based on the local daytime (07:00–18:00), not nighttime minima.
    temps=[]; rain=[]
    for stamp,t,p in zip(hourly['time'],hourly['temperature_2m'],hourly['precipitation_probability'],strict=True):
        dt=datetime.fromisoformat(stamp)
        if dt.date().isoformat()==day and 7<=dt.hour<=18:
            temps.append(numeric(t,-100,70))
            rain.append(numeric(p,0,100))
    if not temps:raise ValueError('Missing daytime forecast')
    advice=[]
    if min(temps)<=0:advice.append('freeze')
    elif min(temps)<10:advice.append('cold')
    elif min(temps)<17:advice.append('cool')
    elif max(temps)>=25:advice.append('warm')
    if max(temps)>=30:advice.append('hot')
    if max(rain)>=50 or icon in ('rain','storm'):advice.append('wet')
    return {'temperature':round(temp),'min':round(lo),'max':round(hi),'icon':icon,
            'advice':advice,'day':day,'timezone':zone.key,'observed':int(observed)}

def cache_read(lat,lon):
    with db.tx() as c:
        return c.execute('SELECT * FROM weather_cache WHERE lat=? AND lon=?',(lat,lon)).fetchone()

def usable(row,now):
    if not row or not row['data'] or not 0<=now-row['fetched']<STALE:return None
    try:
        data=json.loads(row['data'])
        if datetime.fromtimestamp(now,ZoneInfo(data['timezone'])).date().isoformat()!=data['day']:return None
        # Old cache rows without an observation timestamp are refreshed normally.
        observed=data.get('observed',row['fetched'])
        if not isinstance(observed,(int,float)) or not -1800<=now-observed<STALE:return None
        return {**data,'fetched':row['fetched'],'stale':now-row['fetched']>=TTL or now-observed>=3600}
    except (ValueError,KeyError,TypeError,OverflowError):return None

def forecast(lat,lon):
    now=int(time.time()); row=cache_read(lat,lon); value=usable(row,now)
    if (row and 0<=now-row['fetched']<TTL and value) or (row and 0<=now-row['attempted']<RETRY):return value
    if not FETCH_LOCK.acquire(blocking=False):return value
    try:
        row=cache_read(lat,lon); now=int(time.time()); value=usable(row,now)
        if (row and 0<=now-row['fetched']<TTL and value) or (row and 0<=now-row['attempted']<RETRY):return value
        try:
            data=fetch_forecast(lat,lon)
            fetched=int(time.time())
        except (requests.RequestException,ValueError,KeyError,TypeError,IndexError,OverflowError):
            data=json.loads(row['data']) if row and row['data'] else None
            fetched=row['fetched'] if row else 0
        with db.tx(True) as c:
            # Prune old entries; at most one row per rounded configured location.
            c.execute('DELETE FROM weather_cache WHERE attempted<?',(now-86400,))
            if c.execute('SELECT 1 FROM weather_homes WHERE lat=? AND lon=?',(lat,lon)).fetchone():
                c.execute("""INSERT INTO weather_cache(lat,lon,fetched,attempted,data) VALUES(?,?,?,?,?)
                    ON CONFLICT(lat,lon) DO UPDATE SET fetched=excluded.fetched,attempted=excluded.attempted,data=excluded.data""",
                    (lat,lon,fetched,now,json.dumps(data) if data else None))
        return usable(cache_read(lat,lon),int(time.time()))
    finally:FETCH_LOCK.release()

def selection(c,uid):
    # Disabled by default: skip custody expansion altogether for children
    # with no enabled weather configuration, including archived homes.
    if not c.execute('SELECT 1 FROM weather_homes w JOIN homes h ON h.id=w.home_id WHERE h.child_id=? AND h.archived=0 LIMIT 1',(uid,)).fetchone():return None
    # Never infer a location in a conflict or when multiple homes are unassigned.
    ctx=planner.context_at(c,uid,datetime.now(timezone.utc))
    hid=ctx['home_id']
    if ctx['status']=='unassigned':
        homes=c.execute('SELECT id FROM homes WHERE child_id=? AND archived=0 LIMIT 2',(uid,)).fetchall()
        if len(homes)==1:hid=homes[0]['id']
    if hid is None:return None
    row=c.execute('SELECT * FROM weather_homes WHERE home_id=?',(hid,)).fetchone()
    return dict(row) if row else None

def prune(c):
    c.execute('DELETE FROM weather_cache WHERE NOT EXISTS (SELECT 1 FROM weather_homes h WHERE h.lat=weather_cache.lat AND h.lon=weather_cache.lon)')

def router(actor,parent):
    r=APIRouter(prefix='/api/weather')
    @r.get('/settings')
    def settings(u=Depends(parent)):
        with db.tx() as c:
            return [dict(x) for x in c.execute("""SELECT h.id,h.name,u.name AS child_name,w.label,w.lat,w.lon,w.show_range,w.advice
                FROM homes h JOIN users u ON u.id=h.child_id LEFT JOIN weather_homes w ON w.home_id=h.id
                WHERE h.archived=0 AND u.active=1 ORDER BY u.name,h.name,h.id""")]
    @r.post('/search')
    def locate(b:PlaceSearch,u=Depends(parent)):
        global last_search
        query=b.query.strip()
        if len(query)<2 or any(ord(x)<32 or 0x202a<=ord(x)<=0x202e or 0x2066<=ord(x)<=0x2069 for x in query):raise HTTPException(400,'Invalid weather location')
        if not SEARCH_LOCK.acquire(blocking=False):raise HTTPException(429,'Weather search busy')
        try:
            now=time.monotonic()
            if last_search is not None and now-last_search<3:raise HTTPException(429,'Weather search busy')
            last_search=now
            try:return search(query,b.language)
            except (requests.RequestException,ValueError,KeyError,TypeError,IndexError):raise HTTPException(503,'Weather unavailable') from None
        finally:SEARCH_LOCK.release()
    @r.put('/settings/{hid}')
    def configure(hid:int,b:Settings,u=Depends(parent)):
        with db.tx(True) as c:
            if not c.execute('SELECT 1 FROM homes h JOIN users u ON u.id=h.child_id WHERE h.id=? AND h.archived=0 AND u.active=1',(hid,)).fetchone():
                raise HTTPException(404,'Unknown home')
            c.execute("""INSERT INTO weather_homes VALUES(?,?,?,?,?,?) ON CONFLICT(home_id) DO UPDATE SET
                label=excluded.label,lat=excluded.lat,lon=excluded.lon,show_range=excluded.show_range,advice=excluded.advice""",
                (hid,b.label,b.lat,b.lon,b.show_range,b.advice))
            prune(c)
        return {'ok':True}
    @r.delete('/settings/{hid}')
    def disable(hid:int,u=Depends(parent)):
        with db.tx(True) as c:
            c.execute('DELETE FROM weather_homes WHERE home_id=?',(hid,))
            prune(c)
        return {'ok':True}
    @r.get('/today')
    def today(u=Depends(actor)):
        if u['role']!='child':raise HTTPException(403,'Forbidden')
        with db.tx() as c: setting=selection(c,u['id'])
        if not setting:return {'weather':None}
        data=forecast(setting['lat'],setting['lon'])
        # A parent may change settings or a transfer may occur during the fetch.
        with db.tx() as c:
            if selection(c,u['id'])!=setting:return {'weather':None}
        if not data:return {'weather':None}
        # Do not expose home names, coordinates or the provider's raw response.
        result={k:data[k] for k in ('temperature','icon','fetched','stale')}
        if setting['show_range'] and not data['stale']:result.update(min=data['min'],max=data['max'])
        if setting['advice'] and not data['stale']:result['advice']=data['advice']
        return {'weather':result}
    return r
