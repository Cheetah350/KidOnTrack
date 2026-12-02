"""Manual school closures and reviewed local ICS / published-calendar imports.

No network request is performed here. Dates are inclusive in the user interface.
Existing linked provider events are never silently taken over or overwritten.
"""
import base64,binascii,json,re
from datetime import date,datetime,time,timedelta
from typing import Literal
from fastapi import APIRouter,Depends
from pydantic import BaseModel,Field,model_validator
from . import db,planner,school_sources
from .holiday_review import stable

ORIGINS=Literal['manual','fwb_ics','ics','flanders_published','fwb_published']

def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS manual_holiday_meta(
        event_id INTEGER PRIMARY KEY REFERENCES events(id),source TEXT NOT NULL,created TEXT NOT NULL)""")

class Period(BaseModel):
    title:str=Field(min_length=1,max_length=120)
    first:date
    last:date
    kind:Literal['holiday','public_holiday']='holiday'
    @model_validator(mode='after')
    def valid(self):
        if not self.title.strip() or not date(1900,1,1)<=self.first<=self.last<=date(2200,12,30) or (self.last-self.first).days>=366:
            raise ValueError('Invalid school holiday interval')
        return self

class Batch(BaseModel):
    child_ids:list[int]=Field(min_length=1,max_length=20)
    periods:list[Period]=Field(min_length=1,max_length=100)
    timezone:str=Field('Europe/Brussels',max_length=64)
    source:ORIGINS='manual'
    @model_validator(mode='after')
    def valid(self):
        planner.zone(self.timezone)
        if len(set(self.child_ids))!=len(self.child_ids) or len(self.child_ids)*len(self.periods)>500:
            raise ValueError('Too many or duplicate holiday assignments')
        if self.source in ('fwb_published','flanders_published'):
            expected=published_fwb() if self.source=='fwb_published' else published_flanders()
            if self.periods!=expected:raise ValueError('Published calendar dates must match the source snapshot')
        return self

class Apply(Batch):
    revision:str=Field(pattern='^[0-9a-f]{64}$')
    allow_overlap:bool=False

class FilePreview(BaseModel):
    child_ids:list[int]=Field(min_length=1,max_length=20)
    timezone:str=Field('Europe/Brussels',max_length=64)
    source:Literal['fwb_ics','ics','flanders_published','fwb_published']
    content:str=Field('',max_length=700000)

class Edit(BaseModel):
    period:Period
    timezone:str=Field('Europe/Brussels',max_length=64)
    revision:str=Field(pattern='^[0-9a-f]{64}$')
    allow_overlap:bool=False

# Published by Vlaanderen.be, school years 2026–27 through 2029–30.
# Exact factual date pairs, not predictions. Source page checked 2026-12-02.
FLANDERS_URL=school_sources.FL
FLANDERS_YEARS={
  2026:[('2026-11-02','2026-11-08'),('2026-11-11','2026-11-11'),('2026-12-21','2027-01-03'),('2027-02-08','2027-02-14'),('2027-03-29','2027-04-11'),('2027-05-01','2027-05-01'),('2027-05-06','2027-05-07'),('2027-05-17','2027-05-17'),('2027-07-01','2027-08-31')],
  2027:[('2027-11-01','2027-11-07'),('2027-11-11','2027-11-11'),('2027-12-27','2028-01-09'),('2028-02-28','2028-03-05'),('2028-04-03','2028-04-17'),('2028-05-01','2028-05-01'),('2028-05-25','2028-05-26'),('2028-06-05','2028-06-05'),('2028-07-01','2028-08-31')],
  2028:[('2028-10-30','2028-11-05'),('2028-11-11','2028-11-11'),('2028-12-25','2029-01-07'),('2029-02-12','2029-02-18'),('2029-04-02','2029-04-15'),('2029-05-01','2029-05-01'),('2029-05-10','2029-05-11'),('2029-05-21','2029-05-21'),('2029-07-01','2029-08-31')],
  2029:[('2029-10-29','2029-11-04'),('2029-11-11','2029-11-11'),('2029-12-24','2030-01-06'),('2030-03-04','2030-03-10'),('2030-04-08','2030-04-22'),('2030-05-01','2030-05-01'),('2030-05-30','2030-05-31'),('2030-06-10','2030-06-10'),('2030-07-01','2030-08-31')]
}
FLANDERS_NAMES=('Herfstvakantie','Wapenstilstand','Kerstvakantie','Krokusvakantie','Paasvakantie','Dag van de Arbeid','Hemelvaart','Pinkstermaandag','Zomervakantie')
def published_flanders():
    return [Period(title=name,first=a,last=b) for year in sorted(FLANDERS_YEARS) for name,(a,b) in zip(FLANDERS_NAMES,FLANDERS_YEARS[year])]

# Published civil-date markings transcribed from the three FWB compulsory-school
# PDFs supplied on 2026-12-02 (2026-27, 2027-28, 2028-29).
# Summer intervals join consecutive markings across supplied PDFs only.
# No dates after July 31, 2029 or before August 1, 2026 are inferred.
FWB_COVERAGE=('2026-08-01','2029-07-31')
FWB_PERIODS=(
    ('Vacances d’été','2026-08-01','2026-08-23'),
    ('Fête de la Communauté française','2026-09-27','2026-09-27'),
    ('Congé d’automne (Toussaint)','2026-10-19','2026-11-01'),
    ('Fête des morts','2026-11-02','2026-11-02'),
    ('Armistice','2026-11-11','2026-11-11'),
    ('Vacances d’hiver (Noël)','2026-12-21','2027-01-03'),
    ('Mardi Gras','2027-02-09','2027-02-09'),
    ('Congé de détente (Carnaval)','2027-02-22','2027-03-07'),
    ('Lundi de Pâques','2027-03-29','2027-03-29'),
    ('Vacances de printemps','2027-04-26','2027-05-09'),
    ('Lundi de Pentecôte','2027-05-17','2027-05-17'),
    ('Vacances d’été','2027-07-03','2027-08-29'),
    ('Fête de la Communauté française','2027-09-27','2027-09-27'),
    ('Congé d’automne (Toussaint)','2027-10-25','2027-11-07'),
    ('Armistice','2027-11-11','2027-11-11'),
    ('Vacances d’hiver (Noël)','2027-12-27','2028-01-09'),
    ('Congé de détente (Carnaval)','2028-02-28','2028-03-12'),
    ('Lundi de Pâques','2028-04-17','2028-04-17'),
    ('Vacances de printemps','2028-05-01','2028-05-14'),
    ('Ascension','2028-05-25','2028-05-25'),
    ('Lundi de Pentecôte','2028-06-05','2028-06-05'),
    ('Vacances d’été','2028-07-08','2028-08-27'),
    ('Fête de la Communauté française','2028-09-27','2028-09-27'),
    ('Congé d’automne (Toussaint)','2028-10-23','2028-11-05'),
    ('Armistice','2028-11-11','2028-11-11'),
    ('Vacances d’hiver (Noël)','2028-12-25','2029-01-07'),
    ('Mardi Gras','2029-02-13','2029-02-13'),
    ('Congé de détente (Carnaval)','2029-02-26','2029-03-11'),
    ('Lundi de Pâques','2029-04-02','2029-04-02'),
    ('Vacances de printemps','2029-04-30','2029-05-13'),
    ('Lundi de Pentecôte','2029-05-21','2029-05-21'),
    ('Vacances d’été','2029-07-07','2029-07-31'),
)

def published_fwb():
    return [Period(title=name,first=a,last=b) for name,a,b in FWB_PERIODS]

def parse_ics(raw,source):
    if source=='fwb_ics':
        return [Period(title=r['name'][0]['text'],first=r['startDate'],last=r['endDate']) for r in school_sources.fwb_ics(raw)]
    # Same strict calendar envelope and all-day semantics as the official adapter.
    out=[]
    for fields in school_sources.calendar_fields(raw):
        if fields.get('STATUS','').upper()=='CANCELLED':continue
        a,b=school_sources.calendar_dates(fields)
        out.append(Period(title=school_sources.calendar_title(fields),first=a,last=b))
        if len(out)>100:raise ValueError()
    if not out:raise ValueError()
    return out

def event(uid,period,tz):
    return planner.Event(child_id=uid,title=period.title.strip(),kind=period.kind,repeat={'start':period.first},
        start_time=time.min,end_time=time.min,end_day_offset=(period.last-period.first).days+1,timezone=tz,color='#d49b3f')

def holiday_interval(e):
    if e.kind not in ('holiday','public_holiday') or e.home_id is not None or e.repeat.frequency!='once' or not e.repeat.matches(e.repeat.start) or e.start_time!=time.min or e.end_time!=time.min or e.end_day_offset<1:
        return None
    return e.bounds(e.repeat.start)

def holidays(c,uid):
    result=[]
    for r in c.execute("""SELECT e.id,e.data,e.archived,m.source,
         EXISTS(SELECT 1 FROM holiday_links l WHERE l.event_id=e.id) provider,
         EXISTS(SELECT 1 FROM vacation_plans p WHERE p.event_id=e.id) linked
         FROM events e LEFT JOIN manual_holiday_meta m ON m.event_id=e.id
         WHERE e.child_id=? AND e.archived=0 ORDER BY e.id""",(uid,)):
        e=planner.Event.model_validate_json(r['data'])
        if holiday_interval(e):result.append((dict(r),e))
    return result

def row_view(row,e):
    return {'id':row['id'],'child_id':e.child_id,'title':e.title,'first':str(e.repeat.start),
            'last':str(e.repeat.start+timedelta(days=e.end_day_offset-1)),'kind':e.kind,'timezone':e.timezone,
            'source':'provider' if row['provider'] else row['source'] or 'manual','linked':bool(row['linked']),
            'editable':not row['provider'] and e.repeat.start>datetime.now(planner.zone(e.timezone)).date(),
            'revision':db.digest(stable(row))}

def relation(candidates,e,exclude=None):
    a,b=holiday_interval(e);overlaps=[]
    for row,other in candidates:
        if row['id']==exclude or other.kind!=e.kind:continue
        x,y=holiday_interval(other)
        if (a,b)==(x,y):return 'duplicate',[row_view(row,other)]
        if a<y and b>x:overlaps.append(row_view(row,other))
    return ('overlap' if overlaps else 'new'),overlaps

def plan(c,b):
    rows=[];snapshot=[]
    for uid in b.child_ids:
        planner.require_child(c,uid)
        existing=holidays(c,uid);snapshot.extend(r for r,_ in existing)
        for period in b.periods:
            e=event(uid,period,b.timezone)
            status,overlap=relation(existing,e)
            rows.append({'child_id':uid,'period':period.model_dump(mode='json'),'status':status,'overlap':overlap})
            if status!='duplicate':
                existing.append(({'id':-len(rows),'data':e.model_dump_json(),'archived':0,'source':b.source,'provider':0,'linked':0},e))
    revision=db.digest(stable([b.model_dump(mode='json',exclude={'revision','allow_overlap'}),snapshot]))
    return {'revision':revision,'rows':rows,'periods':[x.model_dump(mode='json') for x in b.periods],
            'source':b.source,'timezone':b.timezone,'child_ids':b.child_ids}

def get_manual(c,id,revision):
    r=c.execute('SELECT child_id FROM events WHERE id=? AND archived=0',(id,)).fetchone()
    if not r:planner.err('Not found',404)
    row,e=next(((r,e) for r,e in holidays(c,r['child_id']) if r['id']==id),(None,None))
    if not row or row['provider']:planner.err('Provider holiday requires source review',409)
    if e.repeat.start<=datetime.now(planner.zone(e.timezone)).date():planner.err('Past school holidays are read-only',409)
    if db.digest(stable(row))!=revision:planner.err('School holiday changed; reload',409)
    return row,e

def router(parent):
    r=APIRouter(prefix='/api/school/manual')
    @r.get('')
    def listing(child_id:int,u=Depends(parent)):
        with db.tx() as c:
            planner.require_child(c,child_id)
            return sorted([row_view(row,e) for row,e in holidays(c,child_id)],key=lambda x:(x['first'],x['id']))
    @r.post('/preview')
    def preview(b:Batch,u=Depends(parent)):
        with db.tx() as c:return plan(c,b)
    @r.post('/file')
    def file_preview(b:FilePreview,u=Depends(parent)):
        try:
            if b.source=='flanders_published':
                periods=published_flanders()
            elif b.source=='fwb_published':
                periods=published_fwb()
            else:
                raw=base64.b64decode(b.content,validate=True)
                if len(raw)>500000:raise ValueError()
                periods=parse_ics(raw,b.source)
            batch=Batch(child_ids=b.child_ids,periods=periods,source=b.source,timezone=b.timezone)
        except (ValueError,TypeError,binascii.Error,UnicodeError):planner.err('Invalid all-day school calendar file')
        with db.tx() as c:return plan(c,batch)
    @r.post('/apply')
    def apply(b:Apply,u=Depends(parent)):
        with db.tx(True) as c:
            preview=plan(c,b)
            if b.revision!=preview['revision']:planner.err('School holiday changed; reload',409)
            if any(row['status']=='overlap' for row in preview['rows']) and not b.allow_overlap:
                planner.err('Confirm overlapping holidays explicitly',409)
            inserted=skipped=0
            for row in preview['rows']:
                if row['status']=='duplicate':skipped+=1;continue
                e=event(row['child_id'],Period.model_validate(row['period']),b.timezone)
                id=c.execute('INSERT INTO events(child_id,data) VALUES(?,?)',(e.child_id,e.model_dump_json())).lastrowid
                c.execute('INSERT INTO manual_holiday_meta VALUES(?,?,?)',(id,b.source,db.now()))
                inserted+=1
            if inserted:db.sync_pending(c)
            return {'inserted':inserted,'skipped':skipped}
    @r.put('/{id}')
    def edit(id:int,b:Edit,u=Depends(parent)):
        with db.tx(True) as c:
            row,old=get_manual(c,id,b.revision)
            try:e=event(old.child_id,b.period,b.timezone)
            except ValueError:planner.err('Invalid school holiday interval')
            if e.repeat.start<=datetime.now(planner.zone(e.timezone)).date():planner.err('Past school holidays are read-only',409)
            status,_=relation(holidays(c,old.child_id),e,id)
            if status=='duplicate':planner.err('Identical school holiday already exists',409)
            if status=='overlap' and not b.allow_overlap:planner.err('Confirm overlapping holidays explicitly',409)
            # Retain event ID, existing history and any linked vacation plan.
            # The latter is flagged by its stored event snapshot when dates change.
            return planner.save_event(c,old.model_copy(update={'title':e.title,'kind':e.kind,'repeat':e.repeat,
               'end_day_offset':e.end_day_offset,'timezone':e.timezone}),id)
    @r.delete('/{id}')
    def remove(id:int,revision:str,u=Depends(parent)):
        with db.tx(True) as c:
            row,e=get_manual(c,id,revision)
            c.execute('UPDATE events SET archived=1 WHERE id=?',(id,));db.sync_pending(c)
        return {'ok':True}
    return r
