"""Bounded, local planning engine. Civil recurrence, UTC comparison, explicit ambiguity."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Annotated, Literal
import calendar, json, csv, io, hashlib
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.parse import urlencode
from urllib.error import HTTPError
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from fastapi import APIRouter, Depends, HTTPException, Response, Request as ASGIRequest
from . import db
from .localization import Language

SCHEMA = '''
CREATE TABLE IF NOT EXISTS homes(id INTEGER PRIMARY KEY, child_id INTEGER NOT NULL REFERENCES users(id), name TEXT NOT NULL, color TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS custody(id INTEGER PRIMARY KEY, child_id INTEGER NOT NULL REFERENCES users(id), home_id INTEGER NOT NULL REFERENCES homes(id), data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS custody_child ON custody(child_id);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, child_id INTEGER NOT NULL REFERENCES users(id), data TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS events_child ON events(child_id,archived);
CREATE TABLE IF NOT EXISTS event_overrides(event_id INTEGER NOT NULL REFERENCES events(id),day TEXT NOT NULL,data TEXT,PRIMARY KEY(event_id,day));
CREATE TABLE IF NOT EXISTS custom_catalog(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, data TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS task_context(task_id INTEGER NOT NULL REFERENCES tasks(id), child_id INTEGER NOT NULL REFERENCES users(id), home_id INTEGER NOT NULL REFERENCES homes(id), PRIMARY KEY(task_id,child_id));
CREATE TABLE IF NOT EXISTS holiday_cache(cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL, fetched_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS packing_checks(event_id INTEGER NOT NULL REFERENCES events(id), day TEXT NOT NULL, item TEXT NOT NULL, checked INTEGER NOT NULL, PRIMARY KEY(event_id,day,item));
'''

def migrate(c):
    for stmt in SCHEMA.split(';'):
        if stmt.strip(): c.execute(stmt)

def err(msg,status=400): raise HTTPException(status,msg)

def zone(name):
    try: return ZoneInfo(name)
    except (ValueError,ZoneInfoNotFoundError): raise ValueError('Invalid timezone')

def local(d,t,z):
    # Reject nonexistent local clock times rather than silently shifting them.
    raw=datetime.combine(d,t); dt=raw.replace(tzinfo=z,fold=0)
    if dt.astimezone(timezone.utc).astimezone(z).replace(tzinfo=None)!=raw: return None
    return dt.astimezone(timezone.utc)


def day_boundary(day, zone):
    return datetime.combine(day, time.min, tzinfo=zone).astimezone(timezone.utc)

class Repeat(BaseModel):
    start:date
    until:date|None=None
    frequency:Literal['once','daily','weekly','monthly','yearly']='once'
    interval:int=Field(1,ge=1,le=366)
    weekdays:list[int]=Field(default_factory=list,max_length=7)
    ordinal:int|None=Field(None,ge=-1,le=5)
    excluded:list[date]=Field(default_factory=list,max_length=366)
    count:int|None=Field(None,ge=1,le=1000)
    @model_validator(mode='after')
    def valid(self):
        if not date(1900,1,1)<=self.start<=date(2200,12,31) or (self.until and not date(1900,1,1)<=self.until<=date(2200,12,31)): raise ValueError('Date outside supported range')
        if self.until and self.until<self.start: raise ValueError('End before start')
        if any(x not in range(7) for x in self.weekdays): raise ValueError('Invalid weekday')
        if self.ordinal is not None and (self.frequency!='monthly' or len(self.weekdays)!=1 or self.ordinal==0): raise ValueError('Ordinal requires one weekday and monthly frequency')
        return self
    def matches(self,d):
        if d<self.start or (self.until and d>self.until) or d in self.excluded:return False
        return self.matches_pattern(d) and (self.count is None or self.count_through(d) <= self.count)

    def matches_pattern(self, d):
        delta=(d-self.start).days
        if self.frequency=='once':return delta==0
        if self.frequency=='daily':return delta%self.interval==0
        if self.frequency=='weekly':
            week=(delta+self.start.weekday())//7
            return week%self.interval==0 and d.weekday() in (self.weekdays or [self.start.weekday()])
        if self.frequency=='yearly':return (d.year-self.start.year)%self.interval==0 and (d.month,d.day)==(self.start.month,self.start.day)
        months=(d.year-self.start.year)*12+d.month-self.start.month
        if months%self.interval:return False
        if self.ordinal is None:return d.day==self.start.day
        return d.weekday()==self.weekdays[0] and ((d.day-1)//7+1==self.ordinal if self.ordinal>0 else d.day+7>calendar.monthrange(d.year,d.month)[1])

    def count_through(self, d):
        """Number of scheduled occurrences through a matching date, before EXDATE."""
        delta = (d - self.start).days
        if self.frequency == 'once':
            return 1
        if self.frequency == 'daily':
            return delta // self.interval + 1
        if self.frequency == 'weekly':
            days = set(self.weekdays or [self.start.weekday()])
            week = (delta + self.start.weekday()) // 7
            if not week:
                return sum(self.start.weekday() <= day <= d.weekday() for day in days)
            return (sum(day >= self.start.weekday() for day in days)
                    + (week // self.interval - 1) * len(days)
                    + sum(day <= d.weekday() for day in days))
        if self.frequency == 'yearly':
            return sum(self.start.day <= calendar.monthrange(year, self.start.month)[1]
                       for year in range(self.start.year, d.year + 1, self.interval))

        total = 0
        start_month = self.start.year * 12 + self.start.month - 1
        last_month = d.year * 12 + d.month - 1
        for offset in range(0, last_month - start_month + 1, self.interval):
            year, month = divmod(start_month + offset, 12)
            first_weekday, length = calendar.monthrange(year, month + 1)
            day = self.start.day
            if self.ordinal is not None:
                weekday = self.weekdays[0]
                if self.ordinal == -1:
                    day = length - (first_weekday + length - 1 - weekday) % 7
                else:
                    day = 1 + (weekday - first_weekday) % 7 + 7 * (self.ordinal - 1)
            if day <= length and (offset or day >= self.start.day):
                total += 1
        return total

class Span(BaseModel):
    repeat:Repeat
    start_time:time=time(0)
    end_time:time=time(0)
    end_day_offset:int=Field(1,ge=0,le=366)
    timezone:str=Field('Europe/Brussels',max_length=64)
    @model_validator(mode='after')
    def valid(self):
        zone(self.timezone)
        if self.start_time.tzinfo or self.end_time.tzinfo:raise ValueError('Use local clock time')
        if self.end_day_offset==0 and self.end_time<=self.start_time:raise ValueError('End must follow start')
        return self
    def bounds(self,d):
        z=zone(self.timezone); a=local(d,self.start_time,z); b=local(d+timedelta(days=self.end_day_offset),self.end_time,z)
        return (a,b) if a and b and a<b else None
    def overlapping(self,start,end):
        z=zone(self.timezone); d=max(self.repeat.start,start.astimezone(z).date()-timedelta(days=self.end_day_offset)); stop=end.astimezone(z).date()
        while d<=stop:
            if self.repeat.matches(d):
                bounds=self.bounds(d)
                if bounds and bounds[0]<end and bounds[1]>start:yield d,*bounds
            d+=timedelta(days=1)

class Home(BaseModel):
    child_id:int
    name:str=Field(min_length=1,max_length=80)
    color:str=Field('#229d78',pattern=r'^#[a-fA-F0-9]{6}$')
class Custody(Span):
    child_id:int
    home_id:int
    priority:Literal[0,10,20]=0 # usual, special, explicit exception
    start_anchor:Literal['fixed','first_class','last_class']='fixed'
    end_anchor:Literal['fixed','first_class','last_class']='fixed'
    start_offset:int=Field(0,ge=-720,le=720)
    end_offset:int=Field(0,ge=-720,le=720)
class Event(Span):
    child_id:int
    title:str=Field(min_length=1,max_length=120)
    kind:Literal['school','activity','appointment','homework','exam','holiday','public_holiday','camp','trip','stage','personal']='activity'
    home_id:int|None=None
    color:str=Field('#4385dc',pattern=r'^#[a-fA-F0-9]{6}$')
    preparation:int=Field(0,ge=0,le=1440)
    travel:int=Field(0,ge=0,le=1440)
    material:list[str]=Field(default_factory=list,max_length=80)
    reminder_minutes:list[int]=Field(default_factory=list,max_length=10)
    parent_stay_id:int|None=Field(None,strict=True,ge=1,le=2**53-1)
    @model_validator(mode='after')
    def fields(self):
        if any(not x.strip() or len(x)>100 for x in self.material):raise ValueError('Invalid material')
        if any(x<0 or x>10080 for x in self.reminder_minutes):raise ValueError('Invalid reminder')
        if self.parent_stay_id is not None and (self.kind not in ('activity','appointment','homework','exam','personal') or
                self.repeat.frequency!='once' and self.repeat.until is None):
            raise ValueError('stay_link_invalid')
        return self
class EventBatch(BaseModel):
    events:list[Event]=Field(min_length=2,max_length=20)
    @model_validator(mode='after')
    def distinct_children(self):
        if len({event.child_id for event in self.events})!=len(self.events):
            raise ValueError('Duplicate child')
        return self

class StayArchive(BaseModel):
    model_config=ConfigDict(extra='forbid')
    event_ids:list[Annotated[int,Field(strict=True,ge=1,le=2**53-1)]]=Field(min_length=2,max_length=20)
    confirm:bool=Field(False,strict=True)
    revision:str|None=Field(None,pattern='^[a-f0-9]{64}$')
    @model_validator(mode='after')
    def valid(self):
        if len(set(self.event_ids))!=len(self.event_ids) or self.confirm!=(self.revision is not None):
            raise ValueError('Distinct series and explicit review required')
        return self

class StaySchedule(BaseModel):
    model_config=ConfigDict(extra='forbid')
    event_id:Annotated[int,Field(strict=True,ge=1,le=2**53-1)]
    title:str=Field(min_length=1,max_length=120)
    start:date
    start_time:time
    end_time:time
    end_day_offset:int=Field(strict=True,ge=0,le=366)
    timezone:str=Field(max_length=64)


class StayEdit(StayArchive):
    changes:list[StaySchedule]|None=Field(None,min_length=2,max_length=20)
    @model_validator(mode='after')
    def exact_selection(self):
        if self.confirm!=(self.changes is not None):
            raise ValueError('Explicit edits required for confirmation')
        if self.changes is not None and (len(self.changes)!=len(self.event_ids) or
                {change.event_id for change in self.changes}!=set(self.event_ids)):
            raise ValueError('Edit exactly the selected series')
        return self


class Catalog(BaseModel):
    kind:Literal['task','subject','activity','material']
    labels:dict[Language,str]=Field(min_length=1,max_length=64)
    color:str=Field('#4385dc',pattern=r'^#[a-fA-F0-9]{6}$')
    icon:str=Field('circle-check',pattern=r'^[a-z0-9-]{1,60}$')
    @model_validator(mode='after')
    def check(self):
        if any(not v.strip() or len(v)>120 for v in self.labels.values()):raise ValueError('Invalid label')
        return self
class TaskContext(BaseModel):
    child_id:int
    home_id:int|None=None
class Pack(BaseModel):
    day:date
    item:str=Field(min_length=1,max_length=100)
    checked:bool

def require_child(c,uid):
    if not c.execute("SELECT 1 FROM users WHERE id=? AND role='child' AND active=1",(uid,)).fetchone():err('Unknown child',404)
def require_home(c,uid,hid):
    if hid is not None and not c.execute('SELECT 1 FROM homes WHERE id=? AND child_id=? AND archived=0',(hid,uid)).fetchone():err('Unknown home',404)
def scope(u,uid):
    if u['role']=='child' and uid!=u['id']:err('Forbidden',403)
    return uid


def school_closures(c,uid,start,end):
    """Effective official/manual closures; no mutation of school series or custody."""
    from .event_occurrences import overlapping
    ranges=[]
    for r in c.execute("""SELECT id,data,EXISTS(SELECT 1 FROM event_overrides o WHERE o.event_id=events.id) has_overrides
            FROM events WHERE child_id=? AND archived=0 AND json_extract(data,'$.kind') IN ('holiday','public_holiday')
            AND json_extract(data,'$.home_id') IS NULL""",(uid,)):
        event=Event.model_validate_json(r['data'])
        ranges.extend((a,b) for _,_,a,b in overlapping(c,r['id'],event,start,end,bool(r['has_overrides'])))
    return ranges

def school_anchor(c,uid,d,z,anchor):
    start=local(d,time.min,z);end=local(d+timedelta(days=1),time.min,z)
    if not start or not end:return None
    from .event_occurrences import overlapping
    from .family import opts
    closures=school_closures(c,uid,start,end)
    schools=[]
    for r in c.execute("""SELECT id,data,EXISTS(SELECT 1 FROM event_overrides o WHERE o.event_id=events.id) has_overrides
        FROM events WHERE child_id=? AND archived=0 AND json_extract(data,'$.kind')='school'""",(uid,)):
        event=Event.model_validate_json(r['data'])
        if event.home_id is not None:continue
        allow=opts(c,'event_options','event_id',r['id']).get('school_during_holidays',False)
        for _,_,a,b in overlapping(c,r['id'],event,start,end,bool(r['has_overrides'])):
            if a>=start and a<end and (allow or not any(a<right and b>left for left,right in closures)):schools.append((a,b))
    if not schools:return None
    return min(a for a,b in schools) if anchor=='first_class' else max(b for a,b in schools)

def custody_bounds(c,rule,d):
    z=zone(rule.timezone);end_day=d+timedelta(days=rule.end_day_offset)
    a=school_anchor(c,rule.child_id,d,z,rule.start_anchor) if rule.start_anchor!='fixed' else None
    b=school_anchor(c,rule.child_id,end_day,z,rule.end_anchor) if rule.end_anchor!='fixed' else None
    a=(a or local(d,rule.start_time,z));b=(b or local(end_day,rule.end_time,z))
    if a:a+=timedelta(minutes=rule.start_offset)
    if b:b+=timedelta(minutes=rule.end_offset)
    return (a,b) if a and b and a<b else None

def custody_overlapping(c,rule,start,end,*,bounds_memo=None):
    z=zone(rule.timezone);d=max(rule.repeat.start,start.astimezone(z).date()-timedelta(days=rule.end_day_offset+1));stop=end.astimezone(z).date()+timedelta(days=1)
    while d<=stop:
        if rule.repeat.matches(d):
            # Fixed bounds depend only on this immutable rule and civil day.
            # Never cache school-relative bounds or share a memo across agendas.
            if bounds_memo is not None and rule.start_anchor==rule.end_anchor=='fixed':
                key=(id(rule),d)
                if key in bounds_memo:v=bounds_memo[key]
                else:
                    v=custody_bounds(c,rule,d)
                    if len(bounds_memo)<4096:bounds_memo[key]=v
            else:v=custody_bounds(c,rule,d)
            if v and v[0]<end and v[1]>start:yield d,*v
        d+=timedelta(days=1)

def context_rules(c,uid):
    return [(Custody.model_validate_json(row['data']),row) for row in c.execute(
        'SELECT r.data,h.id,h.name,h.color FROM custody r JOIN homes h ON r.home_id=h.id WHERE r.child_id=? AND h.archived=0',(uid,))]

def context_at(c,uid,at,*,rules=None,bounds_memo=None):
    found=[]
    for rule,row in (context_rules(c,uid) if rules is None else rules):
        if any(a<=at<b for _,a,b in custody_overlapping(c,rule,at,at+timedelta(seconds=1),bounds_memo=bounds_memo)):found.append((rule.priority,row))
    return choose_context(found)


def choose_context(found):
    if not found:return {'status':'unassigned','home_id':None}
    maxp=max(p for p,r in found); best={r['id']:r for p,r in found if p==maxp}
    if len(best)>1:return {'status':'conflict','home_id':None,'candidates':list(best)}
    r=next(iter(best.values()));return {'status':'assigned','home_id':r['id'],'name':r['name'],'color':r['color']}


def preview_custody(c,uid,first,last,candidate=None):
    if not date(1900,1,1)<=first<=last<=date(2200,12,31) or (last-first).days>366:
        err('Range must be at most 367 days')
    start = day_boundary(first, db.TZ)
    end = day_boundary(last+timedelta(days=1), db.TZ)
    rules = [(Custody.model_validate_json(row['data']),row) for row in c.execute("""
        SELECT r.data,h.id,h.name,h.color FROM custody r JOIN homes h ON r.home_id=h.id
        WHERE r.child_id=? AND h.archived=0""",(uid,))]
    if candidate is not None:
        home = c.execute('SELECT id,name,color FROM homes WHERE id=?',(candidate.home_id,)).fetchone()
        rules.append((candidate,home))
    transitions = {start:[], end:[]}
    homes = {}
    for rule, home in rules:
        key = rule.priority, home['id']
        homes[key] = home
        for _, left, right in custody_overlapping(c,rule,start,end):
            transitions.setdefault(max(start,left),[]).append((key,1))
            transitions.setdefault(min(end,right),[]).append((key,-1))
    points = sorted(transitions)
    counts = {}
    results = []
    for left,right in zip(points,points[1:]):
        for key, delta in transitions[left]:
            counts[key] = counts.get(key,0) + delta
            if not counts[key]:
                del counts[key]
        context = choose_context([(key[0],homes[key]) for key in counts])
        right_iso = right.isoformat()
        if results and all(results[-1].get(key)==value for key,value in context.items()):
            results[-1]['end'] = right_iso
        else:
            results.append({'start':left.isoformat(),'end':right_iso,**context})
    return results

def task_allowed(c,task,uid,d):
    r=c.execute('SELECT home_id FROM task_context WHERE task_id=? AND child_id=?',(task['id'],uid)).fetchone()
    if not r:return True
    raw=task['due_time'] or task['start_time']
    if not raw:return False
    at=local(d,time.fromisoformat(raw),db.TZ)
    return bool(at and context_at(c,uid,at)['home_id']==r[0])

def stay_parent(c,event):
    """Resolve an explicitly linked, continuous one-off stay, not an inferred overlap."""
    if event.parent_stay_id is None:return None
    row=c.execute('SELECT data FROM events WHERE id=? AND child_id=? AND archived=0',
                  (event.parent_stay_id,event.child_id)).fetchone()
    if not row:return None
    parent=Event.model_validate_json(row['data'])
    if (parent.child_id!=event.child_id or parent.kind not in ('camp','trip') or parent.parent_stay_id is not None or
            parent.home_id!=event.home_id or parent.repeat.frequency!='once' or
            not parent.repeat.matches(parent.repeat.start)):
        return None
    day=parent.repeat.start
    override=c.execute('SELECT data FROM event_overrides WHERE event_id=? AND day=?',
                       (event.parent_stay_id,str(day))).fetchone()
    if override is not None:
        if override['data'] is None:return None
        parent=Event.model_validate_json(override['data'])
    bounds=parent.bounds(day)
    if not bounds or parent.child_id!=event.child_id or parent.parent_stay_id is not None or parent.kind not in ('camp','trip') or parent.home_id!=event.home_id:return None
    return day,bounds


def stay_contains(c,event,start,end,*,home_at=None):
    if event.parent_stay_id is None:return True
    parent=stay_parent(c,event)
    if not parent:return False
    _,(left,right)=parent
    if not left<=start<end<=right:return False
    if event.home_id is not None:
        context=home_at(left) if home_at else context_at(c,event.child_id,left)
        if context['home_id']!=event.home_id:return False
    return True


def validate_stay_link(c,event,event_id=None):
    if event.parent_stay_id is None:return
    # Do not require current custody at authoring time; each occurrence is
    # filtered at read time. Recurrence must have an explicit, bounded end;
    # validate every scheduled civil date, including DST and timezone edges.
    parent=stay_parent(c,event)
    first=event.repeat.start
    last=first if event.repeat.frequency=='once' else event.repeat.until
    if event.parent_stay_id==event_id or not parent or last is None or (last-first).days>366:
        err('stay_link_invalid',409)
    left,right=parent[1]
    seen=False
    for offset in range((last-first).days+1):
        day=first+timedelta(days=offset)
        if not event.repeat.matches(day):continue
        bounds=event.bounds(day)
        if not bounds or not left<=bounds[0]<bounds[1]<=right:err('stay_link_invalid',409)
        seen=True
    if not seen:err('stay_link_invalid',409)


def agenda(c,uid,first,last,*,event_id=None,home_id=None,compact=False,max_events=5000,include_text=False,text_budget=None):
    if type(max_events) is not int or not 0<=max_events<=5000:raise ValueError('Invalid event limit')
    if not date(1900,1,1)<=first<=last<=date(2200,12,31) or (last-first).days>366:err('Range must be at most 367 days')
    a=day_boundary(first,db.TZ); b=day_boundary(last+timedelta(days=1),db.TZ); out=[]
    if include_text and text_budget is None:
        from .free_text import Projection
        text_budget=Projection()
    contexts = {}
    bounds_memo = {}
    rules = context_rules(c,uid)

    def at(instant):
        if instant not in contexts:
            contexts[instant] = context_at(c,uid,instant,rules=rules,bounds_memo=bounds_memo)
        return contexts[instant]
    query = 'SELECT id,data,EXISTS(SELECT 1 FROM event_overrides o WHERE o.event_id=events.id) has_overrides FROM events WHERE child_id=? AND archived=0'
    params = (uid,)
    if event_id is not None:
        query += ' AND id=?'
        params += (event_id,)
    from .event_occurrences import overlapping
    closures=school_closures(c,uid,a,b)
    for row in c.execute(query,params):
        series=Event.model_validate_json(row['data'])
        if home_id is not None and series.home_id not in (None,home_id):continue
        from .family import opts
        extra=opts(c,'event_options','event_id',row['id'])
        variants={}
        if include_text:
            from .free_text import latest,event_projection
            _,variants=latest(c,'event_text',row['id'],uid)
        subject=extra.get('subject')
        subject_row=c.execute('SELECT items FROM subject_material WHERE child_id=? AND subject=?',(uid,subject)).fetchone() if subject and not compact else None
        subject_items=json.loads(subject_row[0]) if subject_row else []
        # Batch per series by 32 civil days. Overrides may be returned out of
        # order, so reload the block when necessary instead of assuming sorted
        # occurrences. Keep only a single block in memory for low-RAM targets.
        packing_block=None
        checked_by_day={}
        def checked_items(day):
            nonlocal packing_block,checked_by_day
            block=(day.toordinal()-1)//32
            if block!=packing_block:
                lo=date.fromordinal(block*32+1)
                hi=lo+timedelta(days=31)
                checked_by_day={}
                for item in c.execute('SELECT day,item FROM packing_checks WHERE event_id=? AND day BETWEEN ? AND ? AND checked=1',(row['id'],lo.isoformat(),hi.isoformat())):
                    checked_by_day.setdefault(item['day'],set()).add(item['item'])
                packing_block=block
            return checked_by_day.get(day.isoformat(),set())
        for e,d,start,end in overlapping(c,row['id'],series,a,b,bool(row['has_overrides'])):
            if e.kind=='school' and not extra.get('school_during_holidays',False) and any(start<right and end>left for left,right in closures):continue
            if e.home_id is not None and at(start)['home_id']!=e.home_id:continue
            if not stay_contains(c,e,start,end,home_at=at):continue
            if len(out)>=max_events:err('family_overlay_limit' if compact else 'Too many occurrences; reduce range',413)
            departure=start-timedelta(minutes=e.travel)
            prep=departure-timedelta(minutes=e.preparation)
            departure_context, prep_context = at(departure), at(prep)
            # Each duration uses the household at its own anchor, including when a transfer falls between them.
            for _ in range(3):
                travel = extra.get('travel_by_home',{}).get(str(departure_context['home_id']),e.travel)
                duration = extra.get('preparation_by_home',{}).get(str(prep_context['home_id']),e.preparation)
                new_departure = start-timedelta(minutes=travel)
                new_prep = new_departure-timedelta(minutes=duration)
                if (new_departure,new_prep)==(departure,prep):break
                departure,prep = new_departure,new_prep
                departure_context,prep_context = at(departure),at(prep)
            else:
                departure_context = prep_context = {'status':'conflict','home_id':None}
            if compact:
                # The family filter describes effective custody at event start,
                # not the event's optional home restriction or preparation home.
                context=at(start)
                start_home={'status':context['status'],'home_id':context['home_id']}
                if context['status']=='assigned':start_home['name']=context['name']
                out.append({'id':row['id'],'day':d.isoformat(),'title':e.title,'kind':e.kind,
                            'start':start.isoformat(),'end':end.isoformat(),'driver':extra.get('driver',''),
                            'preparation':prep.isoformat(),'departure':departure.isoformat(),
                            'pickup':extra.get('pickup',''),'pickup_minutes':extra.get('pickup_minutes',0),
                            'driver_id':extra.get('driver_id'),'pickup_id':extra.get('pickup_id'),
                            'driver_trip':extra.get('driver_trip',''),'pickup_trip':extra.get('pickup_trip',''),
                            'start_home':start_home,'_parent_stay':e.parent_stay_id})
                if include_text:
                    text_budget.add(out[-1],event_projection(c,row['id'],uid,e.title,variants,
                                    day=d if e is not series else None))
                continue
            material=e.material+subject_items
            checked=checked_items(d) if material else set()
            out.append({'id':row['id'],'day':d.isoformat(),'home_id':e.home_id,'timezone':e.timezone,'title':e.title,'kind':e.kind,'color':e.color,'start':start.isoformat(),'end':end.isoformat(),'departure':departure.isoformat(),'preparation':prep.isoformat(),'context':prep_context,'departure_context':departure_context,'presence':extra.get('presence',''),'driver':extra.get('driver',''),'pickup':extra.get('pickup',''),'pickup_minutes':extra.get('pickup_minutes',0),'material':[{'name':m,'checked':m in checked} for m in dict.fromkeys(material)],'reminders':[ (prep-timedelta(minutes=n)).isoformat() for n in sorted(set(e.reminder_minutes))], '_parent_stay':e.parent_stay_id})
            if include_text:
                if e is not series:out[-1]['occurrence_modified']=True
                text_budget.add(out[-1],event_projection(c,row['id'],uid,e.title,variants,
                                day=d if e is not series else None))
    out.sort(key=lambda x:x['start']); busy=[x for x in out if x['kind'] not in ('holiday','public_holiday')]; conflicts=[]
    # All agenda timestamps are normalized UTC. Occupancy includes preparation,
    # outbound travel and the configured return/pickup duration. Touching
    # endpoints are not conflicts. The two-day lookahead bounds preparation.
    lookahead=[(datetime.fromisoformat(x['start'])-timedelta(days=2)).isoformat() for x in busy]
    for i,x in enumerate(busy):
        if len(conflicts)>1000:break
        occupied_end=(datetime.fromisoformat(x['end'])+timedelta(minutes=x['pickup_minutes'])).isoformat()
        for j in range(i+1,len(busy)):
            if lookahead[j]>=occupied_end:break
            y=busy[j]
            # Explicit sub-events inside their own stay are expected occupancy.
            # Keep conflicts between siblings and with all unrelated events.
            if x['_parent_stay']==y['id'] or y['_parent_stay']==x['id']:continue
            if y['preparation']<occupied_end:conflicts.append([f"{x['id']}:{x['day']}",f"{y['id']}:{y['day']}"])
            if len(conflicts)>1000:break
    # Never present a truncated conflict report as complete.
    for event in out:
        linked=event.pop('_parent_stay',None)
        if linked is not None:event['parent_stay_id']=linked
    result={'events':out,'conflicts':conflicts[:1000]}
    if len(conflicts)>1000:result['conflicts_limited']=True
    if include_text and text_budget.limited:result['manual_text_limited']=True
    return result

class CSVImport(BaseModel):
    child_id:int
    content:str=Field(max_length=250000)
    timezone:str=Field('Europe/Brussels',max_length=64)
class ImportConfirm(BaseModel):
    child_id:int
    events:list[Event]=Field(max_length=500)
class HolidayQuery(BaseModel):
    child_id:int
    country:str=Field(pattern=r'^[A-Z]{2}$')
    subdivision:str=Field('',max_length=80)
    group:str=Field('',max_length=80)
    language:Literal['FR','EN','NL','DE']='EN'
    first:date
    last:date
    timezone:str=Field('Europe/Brussels',max_length=64)
    kind:Literal['holiday','public_holiday']='holiday'
    @model_validator(mode='after')
    def check(self):
        zone(self.timezone)
        if not date(1900,1,1)<=self.first<=self.last<=date(2200,12,31) or (self.last-self.first).days>730:raise ValueError('Invalid range')
        if self.country=='BE' and self.kind=='holiday' and not self.group:raise ValueError('Belgian school calendar requires an explicit group')
        return self

def canonical(e):return json.dumps(e.model_dump(mode='json'),sort_keys=True,ensure_ascii=False)


def save_event(c,event,event_id=None,*,refresh=True):
    require_child(c,event.child_id)
    require_home(c,event.child_id,event.home_id)
    if event_id is None:
        validate_stay_link(c,event)
        event_id=c.execute('INSERT INTO events(child_id,data) VALUES(?,?)',
                           (event.child_id,event.model_dump_json())).lastrowid
    else:
        existing=c.execute('SELECT data FROM events WHERE id=? AND child_id=? AND archived=0',(event_id,event.child_id)).fetchone()
        if not existing:err('Not found',404)
        original=Event.model_validate_json(existing['data'])
        if 'parent_stay_id' not in event.model_fields_set and original.parent_stay_id is not None:
            try:event=Event.model_validate({**event.model_dump(), 'parent_stay_id':original.parent_stay_id})
            except ValidationError:err('stay_link_invalid',409)
        validate_stay_link(c,event,event_id)
        if c.execute('SELECT 1 FROM event_overrides WHERE event_id=?',(event_id,)).fetchone():
            if (original.home_id,original.kind,original.timezone,original.repeat,original.parent_stay_id)!=(event.home_id,event.kind,event.timezone,event.repeat,event.parent_stay_id):
                err('Restore occurrence exceptions before changing series identity or recurrence',409)
        c.execute('UPDATE events SET data=? WHERE id=?',(event.model_dump_json(),event_id))
    if refresh:db.sync_pending(c)
    return {'id':event_id}


def stay_selection(c,event_ids,action):
    """Explicit selection; never infer shared identity from names or dates."""
    reports=[]; revisions=[]
    for id in sorted(event_ids):
        row=c.execute("""SELECT e.child_id,e.data,e.archived,u.name,u.active,u.role,
            (SELECT MAX(v.id) FROM series_versions v WHERE v.event_id=e.id) version,
            (SELECT MAX(h.id) FROM history_log h WHERE h.entity='event_options' AND h.entity_id=e.id) options_version,
            (SELECT MAX(h.id) FROM history_log h WHERE h.entity='event' AND h.entity_id=e.id AND h.action LIKE 'occurrence:%') occurrence_version,
            (SELECT data FROM event_options o WHERE o.event_id=e.id) options
            FROM events e JOIN users u ON u.id=e.child_id WHERE e.id=?""",(id,)).fetchone()
        if not row or row['archived'] or not row['active'] or row['role']!='child':err('calendar_conflict',409)
        event=Event.model_validate_json(row['data'])
        # Never route a linked official calendar or custody interval through
        # this ordinary stay action, even if its kind was subsequently edited.
        if (event.child_id!=row['child_id'] or event.kind not in ('trip','camp','stage') or
            c.execute('SELECT 1 FROM holiday_links WHERE event_id=?',(id,)).fetchone() or
            c.execute('SELECT 1 FROM manual_holiday_meta WHERE event_id=?',(id,)).fetchone() or
            c.execute('SELECT 1 FROM vacation_plans WHERE event_id=?',(id,)).fetchone() or
            c.execute('SELECT 1 FROM calendar_links WHERE local_id=?',(id,)).fetchone()):
            err('calendar_conflict',409)
        reports.append({'id':id,'child_id':row['child_id'],'child_name':row['name'],
                        'event':event.model_dump(mode='json')})
        revisions.append([id,dict(row)])
    return reports,db.digest(json.dumps([action,revisions],sort_keys=True,ensure_ascii=False))


def review_stay_archive(c,body):
    reports,revision=stay_selection(c,body.event_ids,'archive')
    if body.confirm:
        if body.revision!=revision:err('calendar_conflict',409)
        for id in sorted(body.event_ids):
            if c.execute('UPDATE events SET archived=1 WHERE id=? AND archived=0',(id,)).rowcount!=1:
                err('calendar_conflict',409)
        db.sync_pending(c)
    return {'reports':reports,'revision':revision,'confirmed':body.confirm,'changed':body.confirm}


def review_stay_edit(c,body):
    """Edit explicit series together, preserving their independent ownership and settings."""
    reports,revision=stay_selection(c,body.event_ids,'edit')
    changed=False
    if body.confirm:
        if body.revision!=revision:err('calendar_conflict',409)
        edits={change.event_id:change for change in body.changes}
        candidates=[]
        for report in reports:
            id=report['id'];original=Event.model_validate(report['event']);edit=edits[id]
            # Keep recurring anchors and existing exceptions; moving a whole
            # recurrence is a separate operation in the ordinary series editor.
            if original.repeat.frequency!='once' and edit.start!=original.repeat.start:
                err('calendar_conflict',409)
            payload=original.model_dump(mode='json')
            payload['repeat']['start']=edit.start
            payload.update(edit.model_dump(exclude={'event_id','start'}))
            try:
                event=Event.model_validate(payload)
            except ValidationError:
                err('Vérifie les champs du formulaire.',422)
            if event.repeat.frequency=='once' and (not event.repeat.matches(event.repeat.start) or
                                                   not event.bounds(event.repeat.start)):
                err('Vérifie les champs du formulaire.',422)
            if event!=original:candidates.append((id,event))
        # All checks and writes share the immediate transaction. save_event
        # enforces the existing occurrence-exception and home contracts.
        for id,event in candidates:save_event(c,event,id,refresh=False)
        if candidates:db.sync_pending(c);changed=True
    return {'reports':reports,'revision':revision,'confirmed':body.confirm,'changed':changed}


def csv_events(b):
    required={'title','date','start','end'}
    reader=csv.DictReader(io.StringIO(b.content.lstrip('\ufeff')))
    if not reader.fieldnames or not required.issubset(reader.fieldnames):err('CSV requires title,date,start,end columns')
    events=[]
    for i,r in enumerate(reader,2):
        if len(events)>=500:err('Maximum 500 rows')
        try:
            rep={'start':r['date'],'frequency':r.get('frequency') or 'once','interval':int(r.get('interval') or 1)}
            for key in ('until','count','ordinal'):
                if r.get(key):rep[key]=int(r[key]) if key in ('count','ordinal') else r[key]
            if r.get('weekdays'):rep['weekdays']=[int(x) for x in r['weekdays'].split('|')]
            if r.get('excluded'):rep['excluded']=r['excluded'].split('|')
            events.append(Event(child_id=b.child_id,title=r['title'],repeat=rep,start_time=r['start'],end_time=r['end'],end_day_offset=int(r.get('end_day_offset') or 0),timezone=b.timezone,kind=r.get('kind') or 'school',preparation=int(r.get('preparation') or 0),travel=int(r.get('travel') or 0),material=(r.get('material') or '').split('|') if r.get('material') else []))
        except (ValueError,TypeError):err(f'Invalid CSV row {i}')
    if not events:err('Empty CSV')
    return events

def fetch_holidays(path,params):
    # Fixed endpoint, no supplied URL, no personal data. Bounded response and timeout.
    url='https://openholidaysapi.org/'+path+'?'+urlencode(params)
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            raise HTTPError(req.full_url,code,'Redirect not allowed',headers,fp)
    with build_opener(NoRedirect()).open(Request(url,headers={'Accept':'application/json','User-Agent':'KidOnTrack-preview/0.9'}),timeout=10) as response:
        if response.geturl().split('/')[2]!='openholidaysapi.org':raise ValueError('Unexpected redirect')
        payload=response.read(2_000_001)
    if len(payload)>2_000_000:raise ValueError('Response too large')
    data=json.loads(payload)
    if not isinstance(data,list) or (not data and path not in ('Groups','Subdivisions')) or len(data)>500:raise ValueError('Empty or invalid data')
    return data

def holiday_preview(b):
    params={'countryIsoCode':b.country,'languageIsoCode':b.language,'validFrom':str(b.first),'validTo':str(b.last)}
    if b.subdivision:params['subdivisionCode']=b.subdivision
    if b.group:params['groupCode']=b.group
    path='SchoolHolidays' if b.kind=='holiday' else 'PublicHolidays'
    key=hashlib.sha256(json.dumps([path,params],sort_keys=True).encode()).hexdigest()
    with db.tx() as c:cached=c.execute('SELECT payload,fetched_at FROM holiday_cache WHERE cache_key=?',(key,)).fetchone()
    stale=False
    try:
        if cached and datetime.now(timezone.utc)-datetime.fromisoformat(cached['fetched_at'])<timedelta(days=7):data=json.loads(cached['payload']);fetched=cached['fetched_at']
        else:data=fetch_holidays(path,params);fetched=db.now()
        events=holiday_events(b,data)
        if not cached or fetched!=cached['fetched_at']:
            with db.tx(True) as c:c.execute('INSERT OR REPLACE INTO holiday_cache VALUES(?,?,?)',(key,json.dumps(data),fetched))
    except (OSError,ValueError,KeyError,TypeError):
        if not cached:err('Holiday source unavailable or invalid; no data imported',502)
        try:events=holiday_events(b,json.loads(cached['payload']));fetched=cached['fetched_at'];stale=True
        except (ValueError,KeyError,TypeError):err('Holiday cache invalid',502)
    return {'events':[e.model_dump(mode='json') for e in events],'source':'OpenHolidays API (ODbL)','fetched_at':fetched,'stale':stale,'coverage_confirmed':False}

def holiday_events(b,data):
    events=[]
    for row in data:
        a=date.fromisoformat(row['startDate']);z=date.fromisoformat(row['endDate'])
        if z<a or (z-a).days>=366:raise ValueError('Invalid holiday interval')
        if z<b.first or a>b.last:continue
        names=row['name'];name=next((x['text'] for x in names if x['language']==b.language),names[0]['text'])
        events.append(Event(child_id=b.child_id,title=name,kind=b.kind,repeat={'start':a},end_day_offset=(z-a).days+1,timezone=b.timezone,color='#d49b3f'))
    if not events:raise ValueError('No matching holiday data')
    return events

def router(actor,parent,cookie):
    from .device_sync import session as live_session
    r=APIRouter(prefix='/api/planner')
    @r.post('/import/csv/preview')
    def preview_csv(b:CSVImport,u=Depends(parent)):
        with db.tx() as c:require_child(c,b.child_id)
        return {'events':[e.model_dump(mode='json') for e in csv_events(b)]}
    @r.post('/import/confirm')
    def confirm_import(b:ImportConfirm,u=Depends(parent)):
        inserted=0; skipped=0
        with db.tx(True) as c:
            require_child(c,b.child_id)
            seen={canonical(Event.model_validate_json(x[0])) for x in c.execute('SELECT data FROM events WHERE child_id=? AND archived=0',(b.child_id,))}
            for e in b.events:
                if e.child_id!=b.child_id:err('Child mismatch')
                require_home(c,b.child_id,e.home_id)
                key=canonical(e)
                if key in seen:skipped+=1;continue
                c.execute('INSERT INTO events(child_id,data) VALUES(?,?)',(b.child_id,e.model_dump_json()));seen.add(key);inserted+=1
            if inserted:
                db.sync_pending(c)
        return {'inserted':inserted,'skipped':skipped}
    @r.post('/holidays/preview')
    def preview_holidays(b:HolidayQuery,u=Depends(parent)):
        with db.tx() as c:require_child(c,b.child_id)
        return holiday_preview(b)
    @r.get('/homes')
    def homes(child_id:int,u=Depends(actor)):
        scope(u,child_id)
        with db.tx() as c:return [dict(x) for x in c.execute('SELECT * FROM homes WHERE child_id=? AND archived=0',(child_id,))]
    @r.post('/homes')
    def create_home(b:Home,u=Depends(parent)):
        with db.tx(True) as c:
            require_child(c,b.child_id); i=c.execute('INSERT INTO homes(child_id,name,color) VALUES(?,?,?)',(b.child_id,b.name,b.color)).lastrowid
        return {'id':i}
    @r.put('/homes/{id}')
    def edit_home(id:int,b:Home,u=Depends(parent)):
        with db.tx(True) as c:
            require_child(c,b.child_id)
            require_home(c,b.child_id,id)
            c.execute('UPDATE homes SET name=?,color=? WHERE id=? AND child_id=? AND archived=0',(b.name,b.color,id,b.child_id))
        return {'ok':True}
    @r.get('/custody')
    def custody(child_id:int,u=Depends(parent)):
        with db.tx() as c:return [{'id':x['id'],**json.loads(x['data'])} for x in c.execute('SELECT id,data FROM custody WHERE child_id=?',(child_id,))]
    @r.post('/custody')
    def create_custody(b:Custody,u=Depends(parent)):
        with db.tx(True) as c:
            require_child(c,b.child_id);require_home(c,b.child_id,b.home_id)
            i=c.execute('INSERT INTO custody(child_id,home_id,data) VALUES(?,?,?)',(b.child_id,b.home_id,b.model_dump_json())).lastrowid;db.sync_pending(c)
        return {'id':i}
    @r.post('/custody/preview')
    def preview_rule(b:Custody,request:ASGIRequest,u=Depends(parent)):
        with db.tx(snapshot=True) as c:
            require_child(c,b.child_id)
            require_home(c,b.child_id,b.home_id)
            last = min(b.repeat.start + timedelta(days=92),date(2200,12,31))
            result=preview_custody(c,b.child_id,b.repeat.start,last,b)
        request.state.family_read_only=True
        return result
    @r.delete('/custody/{id}')
    def remove_custody(id:int,u=Depends(parent)):
        with db.tx(True) as c:
            if not c.execute('DELETE FROM custody WHERE id=?',(id,)).rowcount:err('Not found',404)
            db.sync_pending(c)
        return {'ok':True}
    @r.get('/context')
    def context(child_id:int,at:datetime,u=Depends(actor)):
        scope(u,child_id)
        if at.tzinfo is None or not 1900<=at.year<=2200:err('Timezone and supported date required')
        with db.tx() as c:return context_at(c,child_id,at.astimezone(timezone.utc))
    @r.get('/series')
    def series(child_id:int,u=Depends(parent)):
        with db.tx() as c:return [{'id':x['id'],**json.loads(x['data'])} for x in c.execute('SELECT id,data FROM events WHERE child_id=? AND archived=0',(child_id,))]
    @r.post('/series')
    def create_event(b:Event,u=Depends(parent)):
        with db.tx(True) as c:return save_event(c,b)
    @r.post('/series/batch')
    def create_event_batch(b:EventBatch,u=Depends(parent)):
        # One explicit online action, all children or none. Preserve separate
        # series, local clocks, home permissions and existing history IDs.
        with db.tx(True) as c:
            for event in b.events:
                require_child(c,event.child_id)
                require_home(c,event.child_id,event.home_id)
                key=canonical(event)
                # Required title prefilter; compare validated semantic values,
                # including defaults, independently of JSON representation.
                for row in c.execute("""SELECT data FROM events WHERE child_id=? AND archived=0
                    AND json_extract(data,'$.title')=?""",(event.child_id,event.title)):
                    if canonical(Event.model_validate_json(row['data']))==key:
                        err('batch_duplicate',409)
            ids=[save_event(c,event,refresh=False)['id'] for event in b.events]
            db.sync_pending(c)
        return {'ids':ids}
    @r.post('/series/batch-archive')
    def archive_stays(b:StayArchive,request:ASGIRequest,u=Depends(parent)):
        with db.tx(b.confirm,snapshot=not b.confirm) as c:
            result=review_stay_archive(c,b)
        request.state.family_read_only=not result['changed']
        return result
    @r.post('/series/batch-edit')
    def edit_stays(b:StayEdit,request:ASGIRequest,u=Depends(parent)):
        with db.tx(b.confirm,snapshot=not b.confirm) as c:
            result=review_stay_edit(c,b)
        request.state.family_read_only=not result['changed']
        return result
    @r.put('/series/{id}')
    def update_event(id:int,b:Event,u=Depends(parent)):
        with db.tx(True) as c:return save_event(c,b,id)
    @r.delete('/series/{id}')
    def remove_event(id:int,u=Depends(parent)):
        with db.tx(True) as c:
            if not c.execute('UPDATE events SET archived=1 WHERE id=?',(id,)).rowcount:err('Not found',404)
            db.sync_pending(c)
        return {'ok':True}
    @r.get('/agenda')
    def get_agenda(child_id:int,first:date,last:date,home_id:int|None=None,include_departures:bool=False,u=Depends(actor)):
        scope(u,child_id)
        with db.tx(snapshot=True) as c:
            require_home(c,child_id,home_id)
            result=agenda(c,child_id,first,last,home_id=home_id,include_text=True)
            if include_departures:
                from .offline_readiness import stamp
                for event in result['events']:
                    event['departed']=bool(c.execute(
                        "SELECT 1 FROM ready_states WHERE event_id=? AND day=? AND anchor='departure' AND anchor_time=?",
                        (event['id'],event['day'],stamp(event['departure']))).fetchone())
            return result
    from .event_occurrences import register
    register(r,parent)
    @r.put('/packing/{id}')
    def pack(id:int,b:Pack,u=Depends(actor)):
        with db.tx(True) as c:
            row=c.execute('SELECT child_id,data FROM events WHERE id=? AND archived=0',(id,)).fetchone()
            if not row:err('Not found',404)
            scope(u,row['child_id']);e=Event.model_validate_json(row['data'])
            from .event_occurrences import visible
            event=visible(c,row['child_id'],id,b.day)
            if not event or b.item not in [m['name'] for m in event['material']]:err('Invalid occurrence or item')
            c.execute('INSERT INTO packing_checks VALUES(?,?,?,?) ON CONFLICT(event_id,day,item) DO UPDATE SET checked=excluded.checked',(id,b.day.isoformat(),b.item,b.checked))
        return {'ok':True}
    @r.put('/task-context/{id}')
    def set_context(id:int,b:TaskContext,request:ASGIRequest,u=Depends(parent)):
        with db.tx(True) as c:
            live_session(c,request,u,cookie)
            if not c.execute('SELECT 1 FROM assignments WHERE task_id=? AND user_id=?',(id,b.child_id)).fetchone():err('Unknown assignment',404)
            require_home(c,b.child_id,b.home_id)
            if b.home_id is None:
                c.execute('DELETE FROM task_context WHERE task_id=? AND child_id=?',(id,b.child_id))
            else:
                c.execute('INSERT INTO task_context VALUES(?,?,?) ON CONFLICT(task_id,child_id) DO UPDATE SET home_id=excluded.home_id WHERE task_context.home_id IS NOT excluded.home_id',(id,b.child_id,b.home_id))
            db.sync_pending(c,task_id=id)
        return {'ok':True}
    @r.get('/catalog')
    def catalog(u=Depends(actor)):
        with db.tx() as c:return [{'id':x['id'],**json.loads(x['data'])} for x in c.execute('SELECT id,data FROM custom_catalog WHERE archived=0')]
    @r.post('/catalog')
    def add_catalog(b:Catalog,u=Depends(parent)):
        with db.tx(True) as c:return {'id':c.execute('INSERT INTO custom_catalog(kind,data) VALUES(?,?)',(b.kind,b.model_dump_json())).lastrowid}
    @r.put('/catalog/{id}')
    def edit_catalog(id:int,b:Catalog,u=Depends(parent)):
        with db.tx(True) as c:
            row=c.execute('SELECT kind FROM custom_catalog WHERE id=? AND archived=0',(id,)).fetchone()
            if not row:err('Not found',404)
            if row['kind']!=b.kind:err('Create a new model to change kind',409)
            c.execute('UPDATE custom_catalog SET data=? WHERE id=?',(b.model_dump_json(),id))
            db.sync_pending(c)
        return {'ok':True}
    @r.delete('/catalog/{id}')
    def del_catalog(id:int,u=Depends(parent)):
        with db.tx(True) as c:
            if not c.execute('UPDATE custom_catalog SET archived=1 WHERE id=?',(id,)).rowcount:err('Not found',404)
            db.sync_pending(c)
        return {'ok':True}
    @r.get('/stats')
    def stats(child_id:int,first:date,last:date,u=Depends(actor)):
        scope(u,child_id)
        if last<first or (last-first).days>366:err('Invalid range')
        with db.tx() as c:return [dict(x) for x in c.execute('SELECT o.day,count(*) total,sum(CASE WHEN o.completed_at IS NOT NULL THEN 1 ELSE 0 END) completed FROM occurrences o JOIN occurrence_users m ON m.occurrence_id=o.id WHERE m.user_id=? AND o.day BETWEEN ? AND ? AND o.archived=0 GROUP BY o.day ORDER BY o.day',(child_id,first.isoformat(),last.isoformat()))]
    @r.get('/export.ics')
    def export(child_id:int,first:date,last:date,home_id:int|None=None,u=Depends(actor)):
        scope(u,child_id)
        with db.tx() as c:
            require_home(c,child_id,home_id)
            events=agenda(c,child_id,first,last,home_id=home_id)['events']
        def esc(s):return s.replace('\\','\\\\').replace('\r','').replace('\n','\\n').replace(';','\\;').replace(',','\\,')
        def stamp(s):return datetime.fromisoformat(s).strftime('%Y%m%dT%H%M%SZ')
        lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//KidOnTrack//Planner//EN','CALSCALE:GREGORIAN']
        for e in events:lines+=['BEGIN:VEVENT',f"UID:{e['id']}-{e['day']}@kidontrack",'DTSTAMP:'+stamp(db.now()),'DTSTART:'+stamp(e['start']),'DTEND:'+stamp(e['end']),'SUMMARY:'+esc(e['title']),'END:VEVENT']
        return Response('\r\n'.join(lines+['END:VCALENDAR','']),media_type='text/calendar',headers={'Content-Disposition':'attachment; filename="kidontrack.ics"'})
    return r
