"""Extended family services, bounded document imports, explicit scoped co-parent access."""
import base64,csv,io,json,hashlib,zipfile,re,logging,os,calendar
from threading import Lock
from datetime import datetime,date,time,timedelta,timezone
from decimal import Decimal
from pathlib import Path
from typing import Literal
from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException
from pydantic import BaseModel,Field,model_validator
from fastapi import APIRouter,Depends,HTTPException,Request
from . import db,planner,packing_templates,packing_batch,custody_review,material_catalog,transfer_checklists,event_checklists
from .localization import Language
log=logging.getLogger(__name__)
PDF_LOCK = Lock()
IMPORT_LOCK = Lock()
DOCUMENT_TEXT_LIMIT = 500_000
SHARED_AGENDA_MAX_EVENTS = 2000
SCHEMA='''
CREATE TABLE IF NOT EXISTS scoped_parents(parent_id INTEGER PRIMARY KEY REFERENCES users(id));
CREATE TABLE IF NOT EXISTS parent_grants(parent_id INTEGER NOT NULL REFERENCES scoped_parents(parent_id) ON DELETE CASCADE,child_id INTEGER NOT NULL REFERENCES users(id),home_id INTEGER NOT NULL REFERENCES homes(id),PRIMARY KEY(parent_id,child_id,home_id));
CREATE TABLE IF NOT EXISTS parent_edit_grants(parent_id INTEGER NOT NULL,child_id INTEGER NOT NULL,home_id INTEGER NOT NULL,PRIMARY KEY(parent_id,child_id,home_id),FOREIGN KEY(parent_id,child_id,home_id) REFERENCES parent_grants(parent_id,child_id,home_id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS school_profiles(id INTEGER PRIMARY KEY,child_id INTEGER NOT NULL REFERENCES users(id),kind TEXT NOT NULL,data TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 1,last_attempt TEXT,last_success TEXT,error TEXT,UNIQUE(child_id,kind));
CREATE TABLE IF NOT EXISTS holiday_links(profile_id INTEGER NOT NULL REFERENCES school_profiles(id),external_key TEXT NOT NULL,event_id INTEGER NOT NULL REFERENCES events(id),source_data TEXT NOT NULL,PRIMARY KEY(profile_id,external_key));
CREATE TABLE IF NOT EXISTS holiday_changes(id INTEGER PRIMARY KEY,profile_id INTEGER NOT NULL REFERENCES school_profiles(id),created TEXT NOT NULL,detail TEXT NOT NULL,ack INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS holiday_observations(profile_id INTEGER NOT NULL REFERENCES school_profiles(id),external_key TEXT NOT NULL,profile_hash TEXT NOT NULL,source_data TEXT NOT NULL,seen TEXT NOT NULL,PRIMARY KEY(profile_id,external_key));
CREATE TABLE IF NOT EXISTS history_log(id INTEGER PRIMARY KEY,entity TEXT NOT NULL,entity_id INTEGER NOT NULL,child_id INTEGER,changed TEXT NOT NULL,data TEXT NOT NULL,action TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_history_entity ON history_log(entity,entity_id,id);
CREATE INDEX IF NOT EXISTS idx_history_child_id ON history_log(child_id,id);
CREATE TABLE IF NOT EXISTS subject_material(child_id INTEGER NOT NULL REFERENCES users(id),subject TEXT NOT NULL,items TEXT NOT NULL,PRIMARY KEY(child_id,subject));
CREATE TABLE IF NOT EXISTS family_notes(id INTEGER PRIMARY KEY,child_id INTEGER NOT NULL REFERENCES users(id),author INTEGER NOT NULL REFERENCES users(id),body TEXT NOT NULL,kind TEXT NOT NULL,created TEXT NOT NULL,resolved INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS event_options(event_id INTEGER PRIMARY KEY REFERENCES events(id),data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS task_options(task_id INTEGER PRIMARY KEY REFERENCES tasks(id),data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS task_steps(occurrence_id INTEGER NOT NULL REFERENCES occurrences(id),step TEXT NOT NULL,done INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(occurrence_id,step));
CREATE TABLE IF NOT EXISTS user_options(user_id INTEGER PRIMARY KEY REFERENCES users(id),data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS catalog_overrides(key TEXT PRIMARY KEY,data TEXT NOT NULL,archived INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS templates(id INTEGER PRIMARY KEY,name TEXT NOT NULL,data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS transport(event_id INTEGER PRIMARY KEY REFERENCES events(id),driver TEXT NOT NULL,pickup TEXT NOT NULL,minutes INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sync_ops(user_id INTEGER NOT NULL REFERENCES users(id),op_id TEXT NOT NULL,result TEXT NOT NULL,created TEXT NOT NULL,PRIMARY KEY(user_id,op_id));
CREATE TRIGGER IF NOT EXISTS custody_history_update BEFORE UPDATE ON custody BEGIN INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES('custody',OLD.id,OLD.child_id,strftime('%Y-%m-%dT%H:%M:%SZ','now'),OLD.data,'update'); END;
CREATE TRIGGER IF NOT EXISTS custody_history_delete BEFORE DELETE ON custody BEGIN INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES('custody',OLD.id,OLD.child_id,strftime('%Y-%m-%dT%H:%M:%SZ','now'),OLD.data,'delete'); END;
CREATE TRIGGER IF NOT EXISTS event_history_update BEFORE UPDATE ON events WHEN OLD.data<>NEW.data OR OLD.archived<>NEW.archived BEGIN INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES('event',OLD.id,OLD.child_id,strftime('%Y-%m-%dT%H:%M:%SZ','now'),OLD.data,'update'); END;
'''
def migrate(c):
    # sqlite3.complete_statement handles trigger bodies without breaking the caller's transaction.
    acc=''
    for line in SCHEMA.splitlines():
        acc+=line+'\n'
        if sqlite3_complete(acc):
            c.execute(acc);acc=''
    packing_templates.migrate(c)
    material_catalog.migrate(c)
    transfer_checklists.migrate(c)
    event_checklists.migrate(c)
    from . import transfer_rules
    transfer_rules.migrate(c)
    from . import annual_policies
    annual_policies.migrate(c)
def sqlite3_complete(s):
    import sqlite3
    return sqlite3.complete_statement(s)
def err(s,code=400):raise HTTPException(code,s)
# Only these three option stores are supported. All SQL is constant and every
# value is bound; even an accidental future caller cannot inject identifiers.
_OPTION_READ = {
    ('user_options','user_id'): 'SELECT data FROM user_options WHERE user_id=?',
    ('event_options','event_id'): 'SELECT data FROM event_options WHERE event_id=?',
    ('task_options','task_id'): 'SELECT data FROM task_options WHERE task_id=?',
}
_OPTION_WRITE = {
    ('user_options','user_id'): 'INSERT INTO user_options(user_id,data) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET data=excluded.data',
    ('event_options','event_id'): 'INSERT INTO event_options(event_id,data) VALUES(?,?) ON CONFLICT(event_id) DO UPDATE SET data=excluded.data',
    ('task_options','task_id'): 'INSERT INTO task_options(task_id,data) VALUES(?,?) ON CONFLICT(task_id) DO UPDATE SET data=excluded.data',
}
def store(c,table,key,value,data):
    c.execute(_OPTION_WRITE[(table,key)],(value,json.dumps(data,ensure_ascii=False)))
def opts(c,table,key,value):
    r=c.execute(_OPTION_READ[(table,key)],(value,)).fetchone();return json.loads(r[0]) if r else {}
class Profile(planner.HolidayQuery):
    enabled:bool=True
    rolling: bool = False
    source:str=Field('openholidays',pattern='^(openholidays|fwb|flanders|ostbelgien|france)$')

    @model_validator(mode='after')
    def official_source(self):
        from .school_sources import validate
        validate(self)
        return self

    def effective_window(self, today):
        if not self.rolling:
            return self.first, self.last

        def school_start(year):
            month = self.first.month
            return date(year, month, min(self.first.day, calendar.monthrange(year, month)[1]))

        year = today.year - (today < school_start(today.year))
        return school_start(year), school_start(year + 2) - timedelta(days=1)
class Subject(BaseModel):
    child_id:int;subject:str=Field(min_length=1,max_length=120);items:list[str]=Field(max_length=80)
class Note(BaseModel):
    child_id:int;body:str=Field(min_length=1,max_length=1000);kind:str=Field(pattern='^(note|help)$')
class Options(BaseModel):
    offline_days:int=Field(1,ge=1,le=7)
    palette:str=Field('mint',pattern='^(mint|ocean|sunset|lavender|berry|forest)$');avatar:str=Field('person',pattern='^[a-z0-9-]{1,60}$');sound:bool=False;animations:bool=True;large_text:bool=False;offline:bool=False;encouragements:bool=True
class EventOptions(BaseModel):
    school_during_holidays:bool=False
    subject:str=Field('',max_length=120);routine:str=Field('normal',pattern='^(normal|suspend|replace)$');presence:str=Field('',max_length=80);travel_by_home:dict[int,int]=Field(default_factory=dict,max_length=30);preparation_by_home:dict[int,int]=Field(default_factory=dict,max_length=30);driver:str=Field('',max_length=80);pickup:str=Field('',max_length=80);pickup_minutes:int=Field(0,ge=0,le=1440)
    driver_id:int|None=Field(None,strict=True,ge=1,le=2**53-1)
    pickup_id:int|None=Field(None,strict=True,ge=1,le=2**53-1)
    driver_trip:str=Field('',pattern=r'^[A-Za-z0-9_-]{0,40}$')
    pickup_trip:str=Field('',pattern=r'^[A-Za-z0-9_-]{0,40}$')
    @model_validator(mode='after')
    def valid(self):
        if any(not 0<=v<=1440 for v in [*self.travel_by_home.values(),*self.preparation_by_home.values()]):raise ValueError('Invalid travel time')
        return self
class TaskOptions(BaseModel):
    repeat:planner.Repeat|None=None;steps:list[str]=Field(default_factory=list,max_length=30);event_id:int|None=None;anchor:str=Field('preparation',pattern='^(preparation|departure|start|end)$');offset:int=Field(0,ge=-10080,le=10080);during_stay:bool=False
    stay_event_id: int | None = None
    stay_kinds:list[Literal['camp','trip','stage']]=Field(default_factory=list,max_length=3)
    once_per_custody:bool=False
    @model_validator(mode='after')
    def valid(self):
        if any(not x.strip() or len(x)>100 for x in self.steps) or len(set(self.steps))!=len(self.steps):raise ValueError('Invalid steps')
        if len(set(self.stay_kinds))!=len(self.stay_kinds) or (self.stay_kinds and self.stay_event_id is not None):
            raise ValueError('Choose stay types or a single stay')
        return self
class Step(BaseModel):
    step:str=Field(min_length=1,max_length=100);done:bool
class Grant(BaseModel):
    child_id:int;home_id:int;can_edit:bool=False


class GrantList(BaseModel):
    grants:list[Grant]=Field(min_length=1,max_length=30)

    @model_validator(mode='after')
    def unique_homes(self):
        if len({(grant.child_id,grant.home_id) for grant in self.grants}) != len(self.grants):
            raise ValueError('Duplicate home grant')
        return self


class CoParent(GrantList):
    username:str=Field(pattern=r'^[A-Za-z0-9_.-]{3,40}$');name:str=Field(min_length=1,max_length=60);password:str=Field(min_length=12,max_length=128)
class CustodyEdit(planner.Custody):pass
class CustodyRevision(BaseModel):
    revision:str=Field(pattern='^[a-f0-9]{64}$')
    rule:planner.Custody
class CustodyReview(CustodyRevision):
    confirm:bool=False
    review:str|None=Field(None,pattern='^[a-f0-9]{64}$')
class CustodyCreateReview(BaseModel):
    rule:planner.Custody
    confirm:bool=False
    review:str|None=Field(None,pattern='^[a-f0-9]{64}$')
    @model_validator(mode='after')
    def valid(self):
        if self.confirm and self.review is None:raise ValueError('Preview required')
        return self
class VacationSplit(BaseModel):
    child_id:int;event_id:int;home_a:int;home_b:int;transfer:datetime;alternate_year:bool=False;reference_year:int=Field(2026,ge=1900,le=2200);first_home_a:bool=True;confirm:bool=False;revision:str|None=Field(None,pattern='^[a-f0-9]{64}$')

class FileImport(BaseModel):
    child_id:int;format:str=Field(pattern='^(ics|xlsx|docx|pdf|text)$');content:str=Field(max_length=7_000_000);timezone:str='Europe/Brussels'
class OfflineOp(BaseModel):
    id:str=Field(pattern='^[a-zA-Z0-9_-]{12,100}$');occurrence:int;completed:bool;expected:str|None=None;expected_revision:str|None=Field(None,pattern='^[a-f0-9]{64}$')
class OfflineBatch(BaseModel):ops:list[OfflineOp]=Field(max_length=100)
class Reorder(BaseModel):ids:list[int]=Field(min_length=1,max_length=300)
class Template(BaseModel):name:str=Field(min_length=1,max_length=80);task_ids:list[int]=Field(min_length=1,max_length=100)
class ApplyTemplate(BaseModel):child_ids:list[int]=Field(min_length=1,max_length=20);start:date
class Override(BaseModel):labels:dict[Language,str]=Field(min_length=1,max_length=64);color:str=Field('#229d78',pattern=r'^#[a-fA-F0-9]{6}$');svg:str=Field('circle-check',pattern='^[a-z0-9-]{1,60}$');archived:bool=False

def school_rows(profile,force=False):
    """Load public dates only, with identical validation for previews and sync."""
    first, last = profile.effective_window(date.fromisoformat(db.today()))
    q=profile.model_copy(update={'first':first, 'last':last})
    params={'countryIsoCode':q.country,'languageIsoCode':q.language,'validFrom':str(first),'validTo':str(last)}
    if q.group:params['groupCode']=q.group
    if q.subdivision:params['subdivisionCode']=q.subdivision
    path='SchoolHolidays' if q.kind=='holiday' else 'PublicHolidays'
    # Share the cache across children. No identifiers or family data leave the server.
    cachekey=hashlib.sha256(json.dumps([path,params] if q.source=='openholidays' else [path,params,q.source],sort_keys=True).encode()).hexdigest()
    with db.tx() as c:cache=c.execute('SELECT payload,fetched_at FROM holiday_cache WHERE cache_key=?',(cachekey,)).fetchone()
    fresh = not force and cache and datetime.now(timezone.utc)-datetime.fromisoformat(cache['fetched_at'])<timedelta(days=7)
    from .school_sources import fetch as fetch_official
    data = json.loads(cache['payload']) if fresh else (planner.fetch_holidays(path,params) if q.source=='openholidays' else fetch_official(q))
    pairs=[]
    for source in data:
        if not source.get('id'):raise ValueError('Missing source identifier')
        try:e=planner.holiday_events(q,[source])[0]
        except ValueError:
            if date.fromisoformat(source['endDate'])<q.first or date.fromisoformat(source['startDate'])>q.last:continue
            raise
        pairs.append((str(source['id']),e,source))
    if not pairs or len({p[0] for p in pairs})!=len(pairs):raise ValueError('Empty or duplicate provider identifiers')
    return q,pairs,cachekey,data,fresh

def refresh_profile(profile_id,force=False):
    from .holiday_review import observe,stable
    with db.tx(True) as c:
        row=c.execute('SELECT * FROM school_profiles WHERE id=? AND enabled=1',(profile_id,)).fetchone()
        if not row:return
        c.execute('UPDATE school_profiles SET last_attempt=? WHERE id=?',(db.now(),profile_id))
    profile = Profile.model_validate_json(row['data'])
    try:
        q,pairs,cachekey,data,fresh=school_rows(profile,force)
        first,last=q.first,q.last
        with db.tx(True) as c:
            # Abort if profile changed during network fetch.
            current=c.execute('SELECT data,enabled FROM school_profiles WHERE id=?',(profile_id,)).fetchone()
            if not current or current['data']!=row['data'] or not current['enabled']:return
            if not fresh:c.execute('INSERT OR REPLACE INTO holiday_cache VALUES(?,?,?)',(cachekey,json.dumps(data),db.now()))
            present=set()
            inserted = False
            manual_conflict = False
            from .manual_holidays import holidays,relation
            manual = [(r,e) for r,e in holidays(c,q.child_id) if not r['provider']]
            for ext,e,source in pairs:
                present.add(ext);old=c.execute('SELECT * FROM holiday_links WHERE profile_id=? AND external_key=?',(profile_id,ext)).fetchone();raw=json.dumps(source,sort_keys=True,ensure_ascii=False)
                if old:
                    observe(c,profile_id,row['data'],ext,source,old)
                    continue
                if relation(manual,e)[0]!='new':
                    manual_conflict=True
                    continue
                i=c.execute('INSERT INTO events(child_id,data) VALUES(?,?)',(q.child_id,e.model_dump_json())).lastrowid
                c.execute('INSERT INTO holiday_links(profile_id,external_key,event_id,source_data) VALUES(?,?,?,?)',(profile_id,ext,i,stable(source)))
                observe(c,profile_id,row['data'],ext,source,None)
                inserted = True
            for old in c.execute('SELECT * FROM holiday_links WHERE profile_id=?',(profile_id,)).fetchall():
                source=json.loads(old['source_data'])
                in_range=date.fromisoformat(source['endDate'])>=first and date.fromisoformat(source['startDate'])<=last
                if q.source=='openholidays' and in_range and old['external_key'] not in present and not source.get('authority'):
                    observe(c,profile_id,row['data'],old['external_key'],None,old)
            c.execute('UPDATE school_profiles SET last_success=?,error=? WHERE id=?',(db.now(),'Official dates overlap manual holidays; review them' if manual_conflict else None,profile_id))
            if inserted:
                db.sync_pending(c)
    except Exception:
        with db.tx(True) as c:c.execute("UPDATE school_profiles SET error='Source unavailable or invalid; previous calendar retained' WHERE id=? AND data=? AND enabled=1",(profile_id,row['data']))
def refresh_due():
    with db.tx() as c:r=c.execute('SELECT id FROM school_profiles WHERE enabled=1 AND (last_attempt IS NULL OR last_attempt<?) ORDER BY last_attempt LIMIT 1',((datetime.now(timezone.utc)-timedelta(days=7)).isoformat(),)).fetchone()
    if r:refresh_profile(r[0])

def zip_xml(raw):
    z=zipfile.ZipFile(io.BytesIO(raw));files=z.infolist()
    if (len(files)>300 or len({x.filename for x in files})!=len(files)
            or sum(x.file_size for x in files)>25_000_000 or any(x.flag_bits&1 for x in files)):
        z.close()
        raise ValueError('Archive too large, ambiguous or encrypted')
    def read(name):
        if z.getinfo(name).file_size > 5_000_000:
            raise ValueError('Worksheet or document XML too large')
        with z.open(name) as part:
            data=part.read(5_000_001)
        if len(data)>5_000_000:raise ValueError('Worksheet or document XML too large')
        try:
            return ET.fromstring(data,forbid_dtd=True,forbid_entities=True,forbid_external=True)
        except DefusedXmlException:
            # Preserve the import API's stable, non-sensitive validation error.
            raise ValueError('XML entities forbidden') from None
    return z,read


def spreadsheet_value(value, column, date_1904):
    """Translate numeric Excel cells used in the CSV-style timetable columns."""
    if len(value) > 32:
        raise ValueError('Invalid spreadsheet date or time')
    number = Decimal(value)
    if not number.is_finite() or number < 0:
        raise ValueError('Invalid spreadsheet date or time')
    if column == 'date':
        if number >= 150_001:
            raise ValueError('Invalid spreadsheet date')
        serial = int(number)
        if serial in (0, 60) and not date_1904:
            raise ValueError('Invalid spreadsheet date')
        epoch = date(1904, 1, 1) if date_1904 else date(1899, 12, 31)
        return (epoch + timedelta(days=serial - (not date_1904 and serial > 60))).isoformat()
    if number >= 1:
        raise ValueError('Invalid spreadsheet time')
    minutes = min(round(number * 1440), 1439)
    return f'{minutes//60:02}:{minutes%60:02}'

def extract_text(raw,fmt):
    if fmt=='text':return raw.decode('utf-8-sig')
    if fmt in ('xlsx','docx'):
        z,read=zip_xml(raw)
        try:
            if fmt=='docx':
                ns='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}';root=read('word/document.xml');lines=[]
                total=0
                for p in root.iter(ns+'p'):
                    line=''.join(x.text or '' for x in p.iter(ns+'t'))
                    total+=len(line)+1
                    if total>DOCUMENT_TEXT_LIMIT:raise ValueError('Text too large')
                    lines.append(line)
                return '\n'.join(lines)
            ns='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}';shared=[]
            if 'xl/sharedStrings.xml' in z.namelist():shared=[''.join(t.text or '' for t in s.iter(ns+'t')) for s in read('xl/sharedStrings.xml').iter(ns+'si')]
            out=io.StringIO();w=csv.writer(out);sheets=sorted(n for n in z.namelist() if re.fullmatch(r'xl/worksheets/sheet\d+\.xml',n))
            if not sheets:raise ValueError('No worksheet')
            date_1904 = False
            if 'xl/workbook.xml' in z.namelist():
                properties = read('xl/workbook.xml').find(ns+'workbookPr')
                date_1904 = properties is not None and properties.get('date1904') in ('1','true')
            columns = []
            total=0
            for row in read(sheets[0]).iter(ns+'row'):
                values=[]; row_size=0
                for cell in row.iter(ns+'c'):
                    col=re.match(r'([A-Z]+)',cell.attrib.get('r','A'))[1];i=0
                    for ch in col:i=i*26+ord(ch)-64
                    if i>100:raise ValueError('Too many columns')
                    while len(values)<i:values.append('')
                    v=cell.find(ns+'v');value=v.text if v is not None else ''
                    if cell.attrib.get('t')=='s':value=shared[int(value)]
                    elif cell.attrib.get('t')=='inlineStr':value=''.join(t.text or '' for t in cell.iter(ns+'t'))
                    elif value and i <= len(columns) and cell.attrib.get('t','n') == 'n' and columns[i-1] in ('date','start','end'):
                        value = spreadsheet_value(value, columns[i-1], date_1904)
                    # A repeated shared-string reference must not amplify a small sheet
                    # into an enormous in-memory CSV row before the final size check.
                    row_size+=len(value or '')
                    if row_size+total>DOCUMENT_TEXT_LIMIT:raise ValueError('Too many cells')
                    values[i-1]=value
                if not columns and any(values):
                    columns = [(value or '').strip().lower() for value in values]
                w.writerow(values)
                total=out.tell()
                if total>DOCUMENT_TEXT_LIMIT:raise ValueError('Too many cells')
            return out.getvalue()
        finally:z.close()
    if fmt=='pdf':
        import subprocess,sys
        if not PDF_LOCK.acquire(blocking=False):
            raise HTTPException(503, 'Document processing busy')
        try:
            if getattr(sys, 'frozen', False):
                if sys.platform != 'win32':raise RuntimeError('Unsupported frozen PDF worker')
                command=[sys.executable,'pdf-extract']
            else:
                command=[sys.executable,'-m','kidontrack.pdf_extract']
            result=subprocess.run(command,input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=12,check=True)
        finally:
            PDF_LOCK.release()
        return result.stdout.decode('utf-8')
    raise ValueError('Unsupported file')

def ics_components(raw):
    """Bounded calendar envelope; nested alarms/timezone metadata never become event fields."""
    if len(raw)>5_000_000:raise ValueError('Calendar too large')
    text=re.sub(r'\r?\n[ \t]','',raw.decode('utf-8-sig'))
    stack=[];closed=False;current=None
    children={None:{'VCALENDAR'},'VCALENDAR':{'VEVENT','VTIMEZONE'},
              'VEVENT':{'VALARM'},'VTIMEZONE':{'STANDARD','DAYLIGHT'}}
    for line in io.StringIO(text,newline=None):
        line=line.rstrip('\n')
        if not line.strip():continue
        prop,sep,value=line.partition(':')
        if not sep or closed:raise ValueError('Invalid calendar envelope')
        key=prop.split(';',1)[0].upper()
        if key=='BEGIN':
            component=value.upper()
            if prop.upper()!='BEGIN' or component not in children.get(stack[-1] if stack else None,set()):
                raise ValueError('Unsupported or nested calendar component')
            stack.append(component)
            if component=='VEVENT':current=[]
        elif key=='END':
            if prop.upper()!='END' or not stack or value.upper()!=stack[-1]:
                raise ValueError('Mismatched calendar component')
            component=stack.pop()
            if component=='VEVENT':
                yield current
                current=None
            elif component=='VCALENDAR':closed=True
        elif not stack:raise ValueError('Calendar property outside envelope')
        elif stack[-1]=='VEVENT':
            if len(current)>=2048:raise ValueError('Too many event properties')
            current.append(prop.split(';',1)[0].upper()+prop[len(prop.split(';',1)[0]):]+':'+value)
    if stack or not closed:raise ValueError('Incomplete calendar envelope')


def ics_events(raw,uid,tz,kind='school'):
    # Conservative RFC5545 subset; reject unrepresentable recurrence/time semantics.
    events=[]
    def dt(line,default_zone=tz):
        prop,value=line.split(':',1)
        p={}
        for parameter in prop.split(';')[1:]:
            name,sep,parameter_value=parameter.partition('=')
            name=name.upper()
            if not sep or name in p or name not in ('VALUE','TZID'):
                raise ValueError('Unsupported date parameter')
            p[name]=parameter_value
        z=p.get('TZID',default_zone)
        if z.startswith('"') and z.endswith('"'):z=z[1:-1]
        date_only=bool(re.fullmatch(r'\d{8}',value))
        if p.get('VALUE','DATE' if date_only else 'DATE-TIME').upper()!=('DATE' if date_only else 'DATE-TIME'):
            raise ValueError('Date type mismatch')
        if date_only:
            if 'TZID' in p:raise ValueError('DATE must not have TZID')
            parsed=datetime.strptime(value,'%Y%m%d')
        elif re.fullmatch(r'\d{8}T\d{6}Z',value):
            if 'TZID' in p:raise ValueError('UTC must not have TZID')
            parsed=datetime.strptime(value,'%Y%m%dT%H%M%SZ');z='UTC'
        elif re.fullmatch(r'\d{8}T\d{6}',value):
            parsed=datetime.strptime(value,'%Y%m%dT%H%M%S')
        else:raise ValueError('Invalid calendar date')
        instant=planner.local(parsed.date(),parsed.time(),planner.zone(z))
        if instant is None:raise ValueError('Nonexistent calendar local time')
        return instant.astimezone(planner.zone(z)),date_only,z

    unique={'DTSTART','DTEND','SUMMARY','UID','STATUS','RRULE','RDATE','RECURRENCE-ID','DURATION','EXRULE'}
    for current_fields in ics_components(raw):
        fields={}
        for entry in current_fields:
            key=entry.split(':',1)[0].split(';',1)[0]
            if key in unique and key in fields:raise ValueError('Duplicate event property')
            fields[key]=entry
        if set(fields)&{'RECURRENCE-ID','RDATE','DURATION','EXRULE'}:raise ValueError('Unsupported recurrence override or duration')
        if 'DTSTART' not in fields:raise ValueError('Missing event start')
        if fields.get('STATUS','STATUS:').split(':',1)[1].upper()=='CANCELLED':raise ValueError('Cancelled event must be removed at source')
        a,all_day,z=dt(fields['DTSTART'])
        if 'DTEND' in fields:
            b,end_all_day,_=dt(fields['DTEND'],z)
            if end_all_day!=all_day:raise ValueError('Inconsistent event date types')
        else:
            b=a+timedelta(days=1 if all_day else 0,hours=0 if all_day else 1)
        b=b.astimezone(a.tzinfo)
        if not a.astimezone(timezone.utc)<b.astimezone(timezone.utc):
            raise ValueError('Event end must follow start')
        end=planner.local(b.date(),b.time().replace(tzinfo=None),planner.zone(z))
        if end is None or end.astimezone(timezone.utc)!=b.astimezone(timezone.utc):
            raise ValueError('Unrepresentable event end')
        rep={'start':a.date()}
        if 'RRULE' in fields:
            if ';' in fields['RRULE'].split(':',1)[0]:raise ValueError('Unsupported RRULE parameters')
            rr={}
            for part in fields['RRULE'].split(':',1)[1].split(';'):
                key,sep,value=part.partition('=')
                key=key.upper()
                if not sep or key in rr:raise ValueError('Duplicate or malformed RRULE')
                rr[key]=value.upper()
            if set(rr)-{'FREQ','INTERVAL','BYDAY','UNTIL','COUNT'} or rr.get('FREQ') not in ('DAILY','WEEKLY','MONTHLY','YEARLY'):raise ValueError('Unsupported RRULE; expand in source first')
            rep.update(frequency=rr['FREQ'].lower(),interval=int(rr.get('INTERVAL','1')))
            if 'COUNT' in rr:rep['count']=int(rr['COUNT'])
            if 'UNTIL' in rr:
                if 'COUNT' in rr:raise ValueError('RRULE cannot combine COUNT and UNTIL')
                until,date_only,_=dt('UNTIL:'+rr['UNTIL'],z)
                if date_only!=all_day:raise ValueError('UNTIL date type mismatch')
                cutoff=until.astimezone(a.tzinfo)
                rep['until']=cutoff.date()-timedelta(days=not date_only and cutoff.time()<a.time())
            if 'BYDAY' in rr:
                daymap=['MO','TU','WE','TH','FR','SA','SU'];parts=rr['BYDAY'].split(',')
                if len(set(parts))!=len(parts) or any(x[-2:] not in daymap for x in parts):raise ValueError('Invalid BYDAY')
                rep['weekdays']=[daymap.index(x[-2:]) for x in parts]
                if rr['FREQ']=='MONTHLY':
                    if len(parts)!=1 or len(parts[0])==2:raise ValueError('Unsupported monthly BYDAY')
                    rep['ordinal']=int(parts[0][:-2])
                elif rr['FREQ']!='WEEKLY' or any(len(x)!=2 for x in parts):raise ValueError('Unsupported BYDAY')
        excluded=[]
        for entry in current_fields:
            prop,_,values=entry.partition(':')
            if prop.split(';',1)[0]=='EXDATE':
                for value in values.split(','):
                    excluded_at,excluded_all_day,_=dt(f'{prop}:{value}',z)
                    excluded_at=excluded_at.astimezone(a.tzinfo)
                    if excluded_all_day!=all_day or excluded_at.time()!=a.time():raise ValueError('EXDATE does not match the occurrence time')
                    excluded.append(excluded_at.date())
                    if len(excluded)>500:raise ValueError('Too many exclusions')
        if excluded:rep['excluded']=sorted(set(excluded))
        title=re.sub(r'\\([nN,;\\])',lambda m:' ' if m[1] in 'nN' else m[1],fields.get('SUMMARY','SUMMARY:Event').split(':',1)[1])
        events.append(planner.Event(child_id=uid,title=title,kind='personal' if all_day and kind=='school' else kind,repeat=rep,start_time=a.time().replace(tzinfo=None),end_time=b.time().replace(tzinfo=None),end_day_offset=(b.date()-a.date()).days,timezone=z))
        if len(events)>500:raise ValueError('Too many events')
    if not events:raise ValueError('No events')
    return events

def task_rule(c,t):
    o=opts(c,'task_options','task_id',t['id']);rep=o.get('repeat')
    return planner.Repeat.model_validate(rep) if rep else None


def sync_steps(c, occurrence_id, task_id):
    steps = opts(c,'task_options','task_id',task_id).get('steps',[])
    existing = dict(c.execute('SELECT step,done FROM task_steps WHERE occurrence_id=? ORDER BY rowid',
                              (occurrence_id,)))
    if list(existing) == steps:
        return
    c.execute('DELETE FROM task_steps WHERE occurrence_id=?',(occurrence_id,))
    c.executemany('INSERT INTO task_steps VALUES(?,?,?)',
                  ((occurrence_id,step,existing.get(step,0)) for step in steps))

def relative_due(c,t,uid,d):
    o=opts(c,'task_options','task_id',t['id'])
    if not o.get('event_id'):return t['due_time']
    times=[]
    for x in planner.agenda(c,uid,d-timedelta(days=8),d+timedelta(days=8),event_id=o['event_id'])['events']:
        at=(datetime.fromisoformat(x[o['anchor']])+timedelta(minutes=o['offset'])).astimezone(db.TZ)
        if at.date()==d:times.append(at.strftime('%H:%M'))
    return min(times) if times else None

def task_permitted(c,t,uid,d):
    from .event_occurrences import overlapping
    o=opts(c,'task_options','task_id',t['id']);raw=relative_due(c,t,uid,d) if o.get('event_id') else (t['due_time'] or t['start_time'])
    if not raw:return not (o.get('event_id') or o.get('stay_event_id') or o.get('stay_kinds'))
    at=planner.local(d,time.fromisoformat(raw),db.TZ)
    if not at:return False
    # Match the agenda's occurrence-start home admission in addition to the
    # task's own home at its due time. A stay filtered out of the agenda must
    # never activate replacement tasks or suppress an ordinary routine.
    homes={}
    def home_at(instant):
        if instant not in homes:homes[instant]=planner.context_at(c,uid,instant)['home_id']
        return homes[instant]
    def effective_stay(event_id,event):
        if event.kind not in ('camp','trip','stage'):return False
        if event.home_id is not None and home_at(at)!=event.home_id:return False
        return any(effective.kind in ('camp','trip','stage') and left<=at<right
                   and (effective.home_id is None or home_at(left)==effective.home_id)
                   for effective,_,left,right in overlapping(c,event_id,event,at,at+timedelta(seconds=1)))
    if stay_id := o.get('stay_event_id'):
        stay = c.execute('SELECT data FROM events WHERE id=? AND child_id=? AND archived=0',(stay_id,uid)).fetchone()
        if not stay:
            return False
        event = planner.Event.model_validate_json(stay['data'])
        return effective_stay(stay_id,event)
    if kinds := o.get('stay_kinds'):
        # Reusable profile: tasks are enabled only by a matching, effective
        # stay explicitly configured to replace the ordinary routine.
        for row in c.execute("""SELECT e.id,e.data FROM events e JOIN event_options o ON o.event_id=e.id
                WHERE e.child_id=? AND e.archived=0 AND json_extract(o.data,'$.routine')='replace'
                AND json_extract(e.data,'$.kind') IN ('camp','trip','stage')""",(uid,)):
            event=planner.Event.model_validate_json(row['data'])
            if event.kind in kinds and effective_stay(row['id'],event):
                return True
        return False
    if not o.get('during_stay'):
        # Ordinary lessons and activities cannot suspend a routine. Avoid parsing
        # their JSON and fetching an options row for every task on every day.
        for row in c.execute("""SELECT e.id,e.data FROM events e JOIN event_options o ON o.event_id=e.id
                WHERE e.child_id=? AND e.archived=0 AND json_extract(o.data,'$.routine') IN ('suspend','replace')
                AND json_extract(e.data,'$.kind') IN ('camp','trip','stage')""",(uid,)):
            e=planner.Event.model_validate_json(row['data'])
            if effective_stay(row['id'],e):return False
    return True

def router(actor,parent,cookie):
    from .device_sync import session as live_session
    r=APIRouter(prefix='/api/family')
    r.include_router(packing_templates.router(parent,db.tx))
    # Snapshot reads keep model headers and line snapshots consistent.
    r.include_router(material_catalog.router(parent,lambda write=False:db.tx(write,snapshot=not write)))
    r.include_router(transfer_checklists.router(actor,parent,lambda write=False:db.tx(write,snapshot=not write),planner,db.TZ))
    from .event_occurrences import visible
    r.include_router(event_checklists.router(actor,parent,lambda write=False:db.tx(write,snapshot=not write),planner,
        lambda c,uid,id,day:visible(c,uid,id,day,compact=True),db.TZ))
    from . import transfer_rules
    transfer_rules.register(r,parent,lambda write=False:db.tx(write,snapshot=not write),planner,db.TZ,lambda:datetime.now(timezone.utc))
    @r.get('/structured-packing-summary')
    def packing_summary(child_id:int,day:date,u=Depends(actor)):
        transfer_checklists.scope(u,child_id)
        now=datetime.now(timezone.utc)
        first=now.astimezone(db.TZ).date()
        if not first<=day<=first+timedelta(days=30):
            err('family_overlay_limit',422)
        from .packing_summary import summary
        with db.tx(snapshot=True) as c:
            return summary(c,child_id,day,planner,lambda c,uid,id,d:visible(c,uid,id,d,compact=True),now,db.TZ)

    @r.get('/transport-parents')
    def transport_parents(u=Depends(parent)):
        with db.tx() as c:
            return [dict(row) for row in c.execute("SELECT id,name FROM users WHERE role='parent' AND active=1 AND NOT EXISTS(SELECT 1 FROM scoped_parents WHERE parent_id=users.id) ORDER BY name,id")]

    @r.get('/options')
    def get_options(u=Depends(actor)):
        with db.tx() as c:return Options(**opts(c,'user_options','user_id',u['id'])).model_dump()
    @r.put('/options')
    def set_options(b:Options,u=Depends(actor)):
        with db.tx(True) as c:store(c,'user_options','user_id',u['id'],b.model_dump())
        return {'ok':True}

    def replace_grants(c, uid, grants):
        for grant in grants:
            planner.require_child(c,grant.child_id)
            planner.require_home(c,grant.child_id,grant.home_id)
        c.execute('DELETE FROM parent_grants WHERE parent_id=?',(uid,))
        c.executemany('INSERT INTO parent_grants(parent_id,child_id,home_id) VALUES(?,?,?)',
                      ((uid,grant.child_id,grant.home_id) for grant in grants))
        c.executemany('INSERT INTO parent_edit_grants VALUES(?,?,?)',
                      ((uid,grant.child_id,grant.home_id) for grant in grants if grant.can_edit))

    def require_edit_grant(c,u,child_id,home_id):
        if not u.get('scoped') or home_id is None or not c.execute("""SELECT 1 FROM parent_edit_grants
                WHERE parent_id=? AND child_id=? AND home_id=?""",(u['id'],child_id,home_id)).fetchone():
            err('Home event editing is not allowed',403)
        planner.require_child(c,child_id)
        planner.require_home(c,child_id,home_id)

    @r.post('/coparents')
    def coparent(b:CoParent,u=Depends(parent)):
        h=db.hash_password(b.password)
        with db.tx(True) as c:
            if c.execute('SELECT 1 FROM users WHERE username=?',(b.username,)).fetchone():err('Username exists',409)
            uid=c.execute("INSERT INTO users(username,name,role,password_hash,created_at) VALUES(?,?,'parent',?,?)",(b.username,b.name,h,db.now())).lastrowid
            c.execute('INSERT INTO scoped_parents VALUES(?)',(uid,))
            replace_grants(c,uid,b.grants)
        return {'id':uid}
    @r.get('/coparents')
    def coparents(u=Depends(parent)):
        with db.tx() as c:return [dict(x) for x in c.execute("""SELECT p.parent_id,u.name,u.username,u.active,g.child_id,g.home_id,
                edit.parent_id IS NOT NULL can_edit FROM scoped_parents p JOIN users u ON u.id=p.parent_id
                JOIN parent_grants g ON g.parent_id=p.parent_id LEFT JOIN parent_edit_grants edit
                ON edit.parent_id=g.parent_id AND edit.child_id=g.child_id AND edit.home_id=g.home_id""")]
    @r.put('/coparents/{id}/grants')
    def edit_grants(id:int,b:GrantList,u=Depends(parent)):
        with db.tx(True) as c:
            if not c.execute('SELECT 1 FROM scoped_parents WHERE parent_id=?',(id,)).fetchone():
                err('Unknown co-parent',404)
            replace_grants(c,id,b.grants)
        return {'ok':True}
    @r.delete('/coparents/{id}')
    def revoke_coparent(id:int,u=Depends(parent)):
        with db.tx(True) as c:
            if not c.execute('SELECT 1 FROM scoped_parents WHERE parent_id=?',(id,)).fetchone():err('Unknown co-parent',404)
            c.execute('UPDATE users SET active=0 WHERE id=?',(id,));c.execute('DELETE FROM sessions WHERE user_id=?',(id,));c.execute('DELETE FROM parent_grants WHERE parent_id=?',(id,))
        return {'ok':True}
    @r.get('/shared')
    def shared(first:date,last:date,u=Depends(actor)):
        # A single read snapshot for the grants and all projected events.
        with db.tx(snapshot=True) as c:
            grants=c.execute("""SELECT g.*,u.name,h.name home,edit.parent_id IS NOT NULL can_edit
                FROM parent_grants g JOIN users u ON u.id=g.child_id JOIN homes h ON h.id=g.home_id AND h.child_id=g.child_id
                LEFT JOIN parent_edit_grants edit ON edit.parent_id=g.parent_id AND edit.child_id=g.child_id AND edit.home_id=g.home_id
                WHERE g.parent_id=? AND u.active=1 AND u.role='child' AND h.archived=0""",(u['id'],)).fetchall();out=[]
            total=0
            for g in grants:
                # Filter by granted household before materializing occurrences;
                # hidden events cannot consume the shared response budget.
                e=planner.agenda(c,g['child_id'],first,last,home_id=g['home_id'],
                                 max_events=SHARED_AGENDA_MAX_EVENTS-total)['events']
                # No other household location, travel, notes or material in shared read-only view.
                events=[{k:x[k] for k in ('id','title','kind','start','end','day')} for x in e if x['home_id'] in (None,g['home_id'])]
                total+=len(events)
                out.append({'child':g['name'],'home':g['home'],'child_id':g['child_id'],
                            'home_id':g['home_id'],'can_edit':bool(g['can_edit']),'events':events})
            return out
    @r.get('/shared-events')
    def shared_series(child_id:int,home_id:int,u=Depends(actor)):
        with db.tx() as c:
            require_edit_grant(c,u,child_id,home_id)
            return [{'id':row['id'], **json.loads(row['data'])} for row in c.execute("""SELECT id,data FROM events
                        WHERE child_id=? AND archived=0 AND json_extract(data,'$.home_id')=? AND json_extract(data,'$.parent_stay_id') IS NULL AND json_extract(data,'$.kind') NOT IN ('school','holiday','public_holiday')""",(child_id,home_id))]
    @r.post('/shared-events')
    def shared_create(b:planner.Event,u=Depends(actor)):
        with db.tx(True) as c:
            require_edit_grant(c,u,b.child_id,b.home_id)
            if b.parent_stay_id is not None or b.kind in ('school','holiday','public_holiday'):err('Official calendars are administrator-owned',403)
            return planner.save_event(c,b)
    @r.put('/shared-events/{id}')
    def shared_update(id:int,b:planner.Event,u=Depends(actor)):
        with db.tx(True) as c:
            require_edit_grant(c,u,b.child_id,b.home_id)
            if b.parent_stay_id is not None or b.kind in ('school','holiday','public_holiday'):err('Official calendars are administrator-owned',403)
            if not c.execute("""SELECT 1 FROM events WHERE id=? AND child_id=? AND archived=0
                    AND json_extract(data,'$.home_id')=? AND json_extract(data,'$.parent_stay_id') IS NULL AND json_extract(data,'$.kind') NOT IN ('school','holiday','public_holiday')""",(id,b.child_id,b.home_id)).fetchone():
                err('Unknown event',404)
            return planner.save_event(c,b,id)
    @r.delete('/shared-events/{id}')
    def shared_archive(id:int,child_id:int,home_id:int,u=Depends(actor)):
        with db.tx(True) as c:
            require_edit_grant(c,u,child_id,home_id)
            if not c.execute("""UPDATE events SET archived=1 WHERE id=? AND child_id=? AND archived=0
                    AND json_extract(data,'$.home_id')=? AND json_extract(data,'$.parent_stay_id') IS NULL AND json_extract(data,'$.kind') NOT IN ('school','holiday','public_holiday')""",(id,child_id,home_id)).rowcount:
                err('Unknown event',404)
            db.sync_pending(c)
        return {'ok':True}
    @r.get('/packing-targets')
    def packing_targets(days:int=7,u=Depends(parent)):
        with db.tx(snapshot=True) as c:return packing_batch.targets(c,planner.Event,datetime.now(timezone.utc),days)
    @r.post('/packing-templates/{id}/batch')
    def packing_apply(id:int,b:packing_batch.Batch,request:Request,u=Depends(parent)):
        with db.tx(b.confirm,snapshot=True) as c:
            result=packing_batch.apply_batch(c,id,b,planner.Event,datetime.now(timezone.utc),db.sync_pending)
        request.state.family_read_only=not result['changed']
        return result
    @r.get('/agenda')
    def all_agenda(first:date,last:date,u=Depends(parent)):
        with db.tx() as c:return [{'child_id':x['id'],'name':x['name'],**planner.agenda(c,x['id'],first,last)} for x in c.execute("SELECT id,name FROM users WHERE role='child' AND active=1")]
    @r.get('/agenda-overlay')
    def agenda_overlay(first:date,last:date,child_ids:str,u=Depends(parent)):
        # Family calendar projection, independent of the legacy full agenda API.
        if not date(1900,1,1)<=first<=last<=date(2200,12,31) or (last-first).days>30:
            err('family_overlay_limit',422)
        if len(child_ids)>380 or not re.fullmatch(r'[1-9][0-9]{0,17}(?:,[1-9][0-9]{0,17}){0,19}',child_ids):
            err('Vérifie les champs du formulaire.',422)
        ids=[int(x) for x in child_ids.split(',')]
        if len(ids)!=len(set(ids)):err('Vérifie les champs du formulaire.',422)
        from .free_text import Projection
        text_budget=Projection()
        result=[];total=0
        with db.tx(snapshot=True) as c:
            for uid in ids:
                planner.require_child(c,uid)
                name=c.execute('SELECT name FROM users WHERE id=?',(uid,)).fetchone()[0]
                agenda=planner.agenda(c,uid,first,last,compact=True,max_events=2000-total,include_text=True,text_budget=text_budget)
                total+=len(agenda['events'])
                if total>2000:err('family_overlay_limit',413)
                fields=('id','day','title','kind','start','end','driver','start_home','preparation','departure','pickup','pickup_minutes','driver_id','pickup_id','driver_trip','pickup_trip')
                result.append({'child_id':uid,'name':name,'family_timezone':db.TZ.key,'conflicts':agenda['conflicts'],
                               'conflicts_limited':agenda.get('conflicts_limited',False),
                               'events':[{**{key:event[key] for key in fields},**({'text_variants':event['text_variants']} if 'text_variants' in event else {})} for event in agenda['events']]})
                if agenda.get('manual_text_limited'):result[-1]['manual_text_limited']=True
            # Account IDs only appear in the full-parent overlay, never in the
            # shared child/co-parent agenda or offline grants. Revocation or
            # deactivation invalidates the effective responsibility.
            parents={row['id']:row['name'] for row in c.execute("SELECT id,name FROM users WHERE role='parent' AND active=1 AND NOT EXISTS(SELECT 1 FROM scoped_parents WHERE parent_id=users.id)")}
            for family in result:
                for event in family['events']:
                    for key,label in (('driver_id','driver'),('pickup_id','pickup')):
                        assigned=event[key]
                        if assigned in parents:
                            event[label]=parents[assigned]
                        elif assigned is not None:
                            event[key]=None
                            event[label]=''
        return result
    @r.post('/custody/create-review')
    def custody_create_review(b:CustodyCreateReview,request:Request,u=Depends(parent)):
        with db.tx(b.confirm,snapshot=not b.confirm) as c:
            result=custody_review.create_rule(c,b,planner,date.fromisoformat(db.today()),db.sync_pending)
        request.state.family_read_only=not result['changed']
        return result
    @r.put('/custody/{id}')
    def custody_edit(id:int,b:CustodyEdit,u=Depends(parent)):
        with db.tx(True) as c:
            planner.require_home(c,b.child_id,b.home_id)
            if not c.execute('UPDATE custody SET home_id=?,data=? WHERE id=? AND child_id=?',(b.home_id,b.model_dump_json(),id,b.child_id)).rowcount:err('Unknown rule',404)
            db.sync_pending(c)
        return {'ok':True}
    @r.get('/custody/{id}/revision')
    def custody_revision(id:int,u=Depends(parent)):
        from .custody_revision import snapshot
        with db.tx() as c:
            current=snapshot(c,id)
            if current is None:err('Unknown rule',404)
            return current
    @r.put('/custody/{id}/revision')
    def custody_revise(id:int,b:CustodyRevision,u=Depends(parent)):
        from .custody_revision import snapshot
        with db.tx(True) as c:
            current=snapshot(c,id)
            if current is None or current['revision']!=b.revision:err('calendar_conflict',409)
            if current['rule']['child_id']!=b.rule.child_id:err('Unknown rule',404)
            planner.require_child(c,b.rule.child_id)
            planner.require_home(c,b.rule.child_id,b.rule.home_id)
            c.execute('UPDATE custody SET home_id=?,data=? WHERE id=? AND child_id=?',
                      (b.rule.home_id,b.rule.model_dump_json(),id,b.rule.child_id))
            db.sync_pending(c)
        return {'ok':True}
    @r.post('/custody/{id}/review')
    def custody_review_edit(id:int,b:CustodyReview,request:Request,u=Depends(parent)):
        with db.tx(True) as c:
            result=custody_review.edit(c,id,b,planner,date.fromisoformat(db.today()),db.sync_pending)
        request.state.family_read_only=not result['changed']
        return result
    @r.post('/custody/{id}/copy')
    def custody_review_copy(id:int,b:custody_review.CopyBatch,request:Request,u=Depends(parent)):
        with db.tx(True) as c:
            result=custody_review.copy_rules(c,id,b,planner,date.fromisoformat(db.today()),db.sync_pending)
        request.state.family_read_only=not result['changed']
        return result
    @r.get('/custody-preview')
    def custody_preview(child_id:int,first:date,last:date,u=Depends(parent)):
        with db.tx() as c:
            planner.require_child(c,child_id)
            return planner.preview_custody(c,child_id,first,last)
    @r.get('/vacation-plans')
    def vacation_plans(child_id:int,u=Depends(parent)):
        from .vacation_plans import list_plans
        with db.tx() as c:return list_plans(c,child_id)
    @r.post('/vacation-split')
    def vacation_split(b:VacationSplit,request:Request,u=Depends(parent)):
        from .vacation_plans import split
        with db.tx(True) as c:result=split(c,b)
        request.state.family_read_only=not result['changed']
        return result
    from . import annual_policies
    annual_policies.register(r,parent,lambda write=False:db.tx(write,snapshot=not write),planner)
    from .annual_vacations import Annual
    @r.post('/vacation-annual-review')
    def annual_vacation(b:Annual,request:Request,u=Depends(parent)):
        from .annual_vacations import review
        with db.tx(True) as c:
            result=review(c,b,VacationSplit)
        request.state.family_read_only=not result['changed']
        return result

    @r.get('/series-history/{event_id}')
    def series_history(event_id:int,before:int|None=None,presentation:bool=False,before_series:int|None=None,u=Depends(parent)):
        from .series_history import versions
        with db.tx(snapshot=True) as c:
            if presentation:
                if (before is not None and before_series is not None or
                        any(v is not None and not 1<=v<=2**63-1 for v in (before,before_series))):err('Vérifie les champs du formulaire.',422)
                from .event_text_history import versions as presentation_versions
                if not c.execute('SELECT 1 FROM events WHERE id=?',(event_id,)).fetchone():err('Not found',404)
                return presentation_versions(c,event_id,before=before,before_series=before_series)
            if before_series is not None:err('Vérifie les champs du formulaire.',422)
            return versions(c,event_id,before)
    @r.get('/series-history/{event_id}/{revision}')
    def series_snapshot(event_id:int,revision:int,presentation_revision:int|None=None,u=Depends(parent)):
        from .series_history import reconstruct,presentation_snapshot
        with db.tx(snapshot=True) as c:
            if presentation_revision is not None:
                return presentation_snapshot(c,event_id,revision,presentation_revision)
            return reconstruct(c,event_id,revision)
    @r.get('/custody-history-context')
    def historical_context(child_id:int,at:datetime,as_of:datetime|None=None,u=Depends(parent)):
        from .custody_history import reconstruct,timestamp
        now=datetime.now(timezone.utc)
        cutoff=as_of or at
        if timestamp(cutoff)>timestamp(now) or not 1900<=at.year<=2200:
            err('custody_history_time',422)
        with db.tx(snapshot=True) as c:
            return reconstruct(c,child_id,at,cutoff,planner)
    @r.get('/history')
    def history(child_id:int,u=Depends(parent)):
        with db.tx() as c:return [dict(x) for x in c.execute('SELECT * FROM history_log WHERE child_id=? ORDER BY id DESC LIMIT 300',(child_id,))]
    @r.get('/school-profiles')
    def profiles(child_id:int,u=Depends(parent)):
        with db.tx() as c:
            profiles = []
            for row in c.execute('SELECT * FROM school_profiles WHERE child_id=?',(child_id,)):
                profile = Profile.model_validate_json(row['data'])
                first, last = profile.effective_window(date.fromisoformat(db.today()))
                profiles.append({**dict(row), 'data':profile.model_dump(mode='json'),
                                 'window':{'first':first.isoformat(),'last':last.isoformat()}})
            return profiles
    @r.get('/holiday-countries')
    def countries(language:Literal['FR','EN','NL','DE']='EN',u=Depends(parent)):
        try:
            rows=planner.fetch_holidays('Countries',{'languageIsoCode':language})
            return sorted({row['isoCode'] for row in rows
                           if isinstance(row,dict) and re.fullmatch('[A-Z]{2}',str(row.get('isoCode','')))})
        except Exception:
            err('Group source unavailable',502)

    @r.post('/school-profile/preview')
    def preview_school(b:Profile,u=Depends(parent)):
        with db.tx() as c:
            planner.require_child(c,b.child_id)
        try:
            q,pairs,key,data,fresh=school_rows(b)
        except Exception:
            err('Source unavailable or invalid; previous calendar retained',502)
        # Reuse the public feed on confirmation, without creating events or a subscription.
        if not fresh:
            with db.tx(True) as c:
                c.execute('INSERT OR REPLACE INTO holiday_cache VALUES(?,?,?)',(key,json.dumps(data),db.now()))
        return sorted([{'title':e.title,'first':source['startDate'],'last':source['endDate']}
                       for _,e,source in pairs],key=lambda item:item['first'])

    @r.put('/school-profile')
    def profile(b:Profile,u=Depends(parent)):
        with db.tx(True) as c:
            planner.require_child(c,b.child_id)
            previous=c.execute('SELECT id,data FROM school_profiles WHERE child_id=? AND kind=?',(b.child_id,b.kind)).fetchone()
            if previous and c.execute('SELECT 1 FROM holiday_links WHERE profile_id=? LIMIT 1',(previous['id'],)).fetchone():
                old=Profile.model_validate_json(previous['data'])
                if (old.source,old.country,old.group,old.subdivision)!=(b.source,b.country,b.group,b.subdivision):
                    err('Existing calendar source requires manual reconciliation',409)
            c.execute('INSERT INTO school_profiles(child_id,kind,data,enabled) VALUES(?,?,?,?) ON CONFLICT(child_id,kind) DO UPDATE SET data=excluded.data,enabled=excluded.enabled,last_attempt=NULL',(b.child_id,b.kind,b.model_dump_json(),b.enabled));i=c.execute('SELECT id FROM school_profiles WHERE child_id=? AND kind=?',(b.child_id,b.kind)).fetchone()[0]
        return {'id':i}
    @r.post('/school-profile/{id}/sync')
    def sync_profile(id:int,force:bool=False,u=Depends(parent)):
        refresh_profile(id,force=force)
        with db.tx() as c:
            row=c.execute('SELECT last_success,error FROM school_profiles WHERE id=?',(id,)).fetchone()
            if not row:err('Unknown profile',404)
            return dict(row)
    @r.get('/school-profile/{id}/changes')
    def changes(id:int,u=Depends(parent)):
        with db.tx() as c:return [dict(x) for x in c.execute('SELECT * FROM holiday_changes WHERE profile_id=? ORDER BY id DESC',(id,))]
    @r.put('/school-profile/{id}/changes/{change_id}')
    def acknowledge_change(id:int,change_id:int,u=Depends(parent)):
        with db.tx(True) as c:
            if not c.execute('UPDATE holiday_changes SET ack=1 WHERE profile_id=? AND id=? AND ack=0',(id,change_id)).rowcount:
                err('Unknown change',404)
        return {'ok':True}
    from .holiday_review import Acceptance,preview as preview_holiday_change,accept as accept_holiday_change
    @r.get('/school-profile/{id}/changes/{change_id}/preview')
    def holiday_change_preview(id:int,change_id:int,u=Depends(parent)):
        with db.tx() as c:return preview_holiday_change(c,id,change_id)
    @r.post('/school-profile/{id}/changes/{change_id}/accept')
    def holiday_change_accept(id:int,change_id:int,b:Acceptance,u=Depends(parent)):
        with db.tx(True) as c:return accept_holiday_change(c,id,change_id,b.revision)
    def locations(path,country,language):
        if not re.fullmatch('[A-Z]{2}',country):err('Invalid country')
        try:return planner.fetch_holidays(path,{'countryIsoCode':country,'languageIsoCode':language})
        except Exception:err('Group source unavailable',502)
    @r.get('/holiday-groups')
    def groups(country:str,language:Literal['FR','EN','NL','DE']='EN',u=Depends(parent)):
        return locations('Groups',country,language)
    @r.get('/holiday-subdivisions')
    def subdivisions(country:str,language:Literal['FR','EN','NL','DE']='EN',u=Depends(parent)):
        return locations('Subdivisions',country,language)
    @r.put('/subject-material')
    def subject(b:Subject,u=Depends(parent)):
        if any(not x.strip() or len(x)>100 for x in b.items):err('Invalid material')
        with db.tx(True) as c:
            planner.require_child(c,b.child_id);c.execute('INSERT INTO subject_material VALUES(?,?,?) ON CONFLICT(child_id,subject) DO UPDATE SET items=excluded.items',(b.child_id,b.subject,json.dumps(b.items)))
        return {'ok':True}
    from .timetable import Grid,parse as parse_timetable
    @r.post('/timetable/preview')
    def timetable_preview(b:Grid,u=Depends(parent)):
        with db.tx() as c:
            planner.require_child(c,b.child_id)
            events=parse_timetable(b)
            for event in events:
                row=c.execute('SELECT items FROM subject_material WHERE child_id=? AND subject=?',(b.child_id,event.title)).fetchone()
                if row:event.material=json.loads(row[0])
            return {'events':[e.model_dump(mode='json') for e in events]}
    @r.get('/tomorrow')
    def tomorrow(child_id:int,day:date|None=None,u=Depends(actor)):
        planner.scope(u,child_id);d=day or date.fromisoformat(db.today())+timedelta(days=1)
        from .free_text import Projection
        budget=Projection()
        with db.tx(snapshot=True) as c:
            agenda=planner.agenda(c,child_id,d,d,include_text=True);out={}
            for e in agenda['events']:
                for m in e['material']:
                    row={'event':e['id'],'title':e['title'],'day':e['day'],'checked':m['checked']}
                    if 'text_variants' in e:budget.add(row,{'text_variants':e['text_variants']})
                    out.setdefault(m['name'],[]).append(row)
            result={'day':str(d),'items':[{'name':k,'events':v,'checked':all(x['checked'] for x in v)} for k,v in out.items()]}
            if budget.limited or agenda.get('manual_text_limited'):result['manual_text_limited']=True
            return result
    @r.get('/notes')
    def notes(child_id:int,u=Depends(actor)):
        planner.scope(u,child_id)
        from .free_text import latest,project,Projection
        budget=Projection()
        with db.tx(snapshot=True) as c:
            rows=[dict(x) for x in c.execute('SELECT n.*,u.name author_name FROM family_notes n JOIN users u ON u.id=n.author WHERE child_id=? ORDER BY id DESC LIMIT 100',(child_id,))]
            for row in rows:
                _,variants=latest(c,'note_text',row['id'],child_id)
                fields=project(row['body'],variants)
                budget.add(row,fields)
                if fields and 'text_variants' not in row:row['manual_text_limited']=True
            return rows
    @r.post('/notes')
    def note(b:Note,u=Depends(actor)):
        planner.scope(u,b.child_id)
        with db.tx(True) as c:
            planner.require_child(c,b.child_id);return {'id':c.execute('INSERT INTO family_notes(child_id,author,body,kind,created) VALUES(?,?,?,?,?)',(b.child_id,u['id'],b.body,b.kind,db.now())).lastrowid}
    @r.put('/notes/{id}/resolve')
    def resolve_note(id:int,u=Depends(parent)):
        with db.tx(True) as c:c.execute('UPDATE family_notes SET resolved=1 WHERE id=?',(id,))
        return {'ok':True}
    @r.put('/event-options/{id}')
    def event_opts(id:int,b:EventOptions,u=Depends(parent)):
        with db.tx(True) as c:
            e=c.execute('SELECT child_id FROM events WHERE id=? AND archived=0',(id,)).fetchone()
            if not e:err('Unknown event',404)
            for h in set(b.travel_by_home)|set(b.preparation_by_home):planner.require_home(c,e[0],h)
            raw=opts(c,'event_options','event_id',id)
            previous=EventOptions(**raw).model_dump(mode='json')
            # Older clients omit the optional account IDs. Keep their existing
            # assignment rather than silently removing it on an unrelated edit.
            current=b.model_dump(mode='json')
            for key in ('driver_trip','pickup_trip'):
                if key not in b.model_fields_set:
                    current[key]=previous[key]
            for key in ('driver_id','pickup_id'):
                if key not in b.model_fields_set:
                    current[key]=previous[key]
                if current[key] is not None and current[key]!=previous[key]:
                    if not c.execute("SELECT 1 FROM users WHERE id=? AND active=1 AND role='parent' AND NOT EXISTS(SELECT 1 FROM scoped_parents WHERE parent_id=users.id)",(current[key],)).fetchone():
                        err('Vérifie les champs du formulaire.',422)
            # A trip code alone never authorizes or reserves a driver.
            for account,trip in (('driver_id','driver_trip'),('pickup_id','pickup_trip')):
                if current[account] is None or current[account]!=previous[account] and trip not in b.model_fields_set:
                    current[trip]=''
            if current!=previous:
                c.execute("INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES('event_options',?,?,?,?,?)",
                          (id,e[0],db.now(),json.dumps(previous,ensure_ascii=False),'update'))
                # The dedicated series-policy endpoint is the only writer of
                # this internal option. Preserve it across legacy clients.
                from .series_packing import KEY
                if KEY in raw:current[KEY]=raw[KEY]
                store(c,'event_options','event_id',id,current);db.sync_pending(c)
        return {'ok':True}
    @r.get('/event-options/{id}')
    def get_event_opts(id:int,u=Depends(parent)):
        with db.tx() as c:return EventOptions(**opts(c,'event_options','event_id',id)).model_dump()
    @r.put('/task-options/{id}')
    def task_opts(id:int,b:TaskOptions,request:Request,u=Depends(parent)):
        with db.tx(True) as c:
            live_session(c,request,u,cookie)
            task=c.execute('SELECT t.*,r.start_time FROM tasks t JOIN routines r ON r.id=t.routine_id WHERE t.id=? AND t.active=1',(id,)).fetchone()
            if not task:err('Unknown task',404)
            if b.once_per_custody and (task['mode']!='individual' or not (task['due_time'] or task['start_time'] or b.event_id)):
                err('Custody-period tasks require individual mode and a time anchor',409)
            if b.event_id is not None:
                e=c.execute('SELECT child_id FROM events WHERE id=? AND archived=0',(b.event_id,)).fetchone()
                if not e or not c.execute('SELECT 1 FROM assignments WHERE task_id=? AND user_id=?',(id,e[0])).fetchone() or c.execute('SELECT count(*) FROM assignments WHERE task_id=?',(id,)).fetchone()[0]!=1:err('Linked task requires one assigned child')
            if 'stay_kinds' not in b.model_fields_set and b.stay_event_id is None:
                b=b.model_copy(update={'stay_kinds':opts(c,'task_options','task_id',id).get('stay_kinds',[])})
            if b.stay_kinds and not (task['due_time'] or task['start_time'] or b.event_id):
                err('Vérifie les champs du formulaire.',422)
            if b.stay_event_id is not None:
                if not (task['due_time'] or task['start_time'] or b.event_id):err('Choose a stay for an assigned child',409)
                stay = c.execute("""SELECT e.data FROM events e JOIN assignments a ON a.user_id=e.child_id
                    WHERE a.task_id=? AND e.id=? AND e.archived=0""",(id,b.stay_event_id)).fetchone()
                if not stay or planner.Event.model_validate_json(stay['data']).kind not in ('camp','trip','stage') or c.execute('SELECT count(*) FROM assignments WHERE task_id=?',(id,)).fetchone()[0]!=1:
                    err('Choose a stay for an assigned child')
            from .task_text import preserve,bump
            raw=opts(c,'task_options','task_id',id)
            current=b.model_dump(mode='json')
            current=preserve(raw,current)
            if raw.get('steps',[])!=current.get('steps',[]):current=bump(current)
            store(c,'task_options','task_id',id,current);db.sync_pending(c,task_id=id)
        return {'ok':True}
    from . import free_text,task_text
    free_text.register(r,parent)
    @r.get('/task-text/{id}')
    def task_text_state(id:int,u=Depends(parent)):
        with db.tx(snapshot=True) as c:
            task=c.execute('SELECT title,description FROM tasks WHERE id=? AND active=1',(id,)).fetchone()
            if not task:err('Unknown task',404)
            return task_text.state(task,opts(c,'task_options','task_id',id))
    @r.put('/task-text/{id}/{lang}')
    def task_text_edit(id:int,lang:Language,b:task_text.Edit,request:Request,u=Depends(parent)):
        with db.tx(True) as c:
            live_session(c,request,u,cookie)
            task=c.execute('SELECT title,description FROM tasks WHERE id=? AND active=1',(id,)).fetchone()
            if not task:err('Unknown task',404)
            options=task_text.change(task,opts(c,'task_options','task_id',id),lang,b)
            store(c,'task_options','task_id',id,options);db.sync_pending(c,task_id=id)
            return task_text.state(task,options)
    @r.get('/task-options/{id}')
    def get_task_opts(id:int,u=Depends(parent)):
        with db.tx() as c:return TaskOptions(**opts(c,'task_options','task_id',id)).model_dump(mode='json')
    @r.get('/steps/{id}')
    def steps(id:int,u=Depends(actor)):
        with db.tx() as c:
            o=c.execute('SELECT * FROM occurrences WHERE id=? AND archived=0',(id,)).fetchone()
            if not o:err('Unknown task',404)
            if u['role']=='child' and not c.execute('SELECT 1 FROM occurrence_users WHERE occurrence_id=? AND user_id=?',(id,u['id'])).fetchone():err('Forbidden',403)
            return [{'step':row['step'],'done':bool(row['done'])} for row in
                    c.execute('SELECT step,done FROM task_steps WHERE occurrence_id=? ORDER BY rowid',(id,))]
    @r.put('/steps/{id}')
    def step(id:int,b:Step,request:Request,u=Depends(actor)):
        with db.tx(True) as c:
            live_session(c,request,u,cookie)
            o=c.execute('SELECT * FROM occurrences WHERE id=? AND archived=0',(id,)).fetchone()
            if not o or o['day']!=db.today() or o['completed_at']:err('Task not editable',409)
            if u['role']=='child' and not c.execute('SELECT 1 FROM occurrence_users WHERE occurrence_id=? AND user_id=?',(id,u['id'])).fetchone():err('Forbidden',403)
            if not c.execute('UPDATE task_steps SET done=? WHERE occurrence_id=? AND step=?',
                             (b.done,id,b.step)).rowcount:err('Unknown step')
        return {'ok':True}
    @r.post('/import/preview')
    def import_file(b:FileImport,u=Depends(parent)):
        with db.tx() as c:planner.require_child(c,b.child_id)
        if not IMPORT_LOCK.acquire(blocking=False):err('Document processing busy',503)
        try:
            raw=base64.b64decode(b.content,validate=True)
            if len(raw)>5_000_000:raise ValueError('File exceeds 5 MB')
            if b.format=='ics':return {'events':[e.model_dump(mode='json') for e in ics_events(raw,b.child_id,b.timezone)],'text':''}
            text=extract_text(raw,b.format)
            if len(text)>500_000:raise ValueError('Text too large')
            try:events=planner.csv_events(planner.CSVImport(child_id=b.child_id,content=text,timezone=b.timezone))
            except (HTTPException,ValueError):events=[]
            return {'events':[e.model_dump(mode='json') for e in events],'text':text,'requires_review':True}
        except HTTPException:raise
        except ImportError:err('Optional document parser not installed',503)
        except (ValueError,TypeError,KeyError,IndexError,zipfile.BadZipFile,ET.ParseError,UnicodeError):err('Unsupported or invalid document')
        except Exception:err('Document could not be parsed')
        finally:IMPORT_LOCK.release()
    @r.post('/offline/sync')
    def offline(b:OfflineBatch,request:Request,u=Depends(actor)):
        if u['role']!='child':err('Child device only',403)
        results=[]
        with db.tx(True) as c:
            session=live_session(c,request,u,cookie)
            changed=False
            for op in b.ops:
                request_hash=db.digest(op.model_dump_json())
                old=c.execute('SELECT result FROM sync_ops WHERE user_id=? AND op_id=?',(u['id'],op.id)).fetchone()
                if old:
                    previous=json.loads(old[0])
                    results.append({'id':op.id,'status':previous['status'] if previous.get('request_hash')==request_hash else 'conflict'})
                    continue
                o=c.execute('SELECT o.* FROM occurrences o JOIN occurrence_users m ON m.occurrence_id=o.id WHERE o.id=? AND m.user_id=? AND o.archived=0',(op.occurrence,u['id'])).fetchone();res={'id':op.id,'status':'conflict'}
                # Only a receipt can acknowledge the same intention twice.
                # A new op must transition the state and preserve authorship.
                if (o and o['day']==db.today() and o['completed_at']==op.expected
                        and op.completed != bool(o['completed_at'])
                        and (op.completed or o['completed_by']==u['id'])
                        and ((op.expected_revision is None and not o['undo_revision'])
                             or db.matches_occurrence_revision(c,o,op.expected_revision))):
                    incomplete = c.execute('SELECT 1 FROM task_steps WHERE occurrence_id=? AND done=0',(op.occurrence,)).fetchone()
                    if not op.completed or not incomplete:
                        if op.completed:
                            c.execute('UPDATE occurrences SET completed_at=?,completed_by=? WHERE id=?',(db.now(),u['id'],op.occurrence))
                        else:
                            db.clear_completion(c,op.occurrence)
                        res['status']='applied'
                        changed=True
                        db.sync_completion(c,o['task_id'],undo=not op.completed)
                c.execute('INSERT INTO sync_ops(user_id,op_id,result,created) VALUES(?,?,?,?)',(u['id'],op.id,json.dumps({**res,'request_hash':request_hash}),db.now()));results.append(res)
            if changed:
                from .device_sync import invalidate
                invalidate(c,exclude_session=session['token_hash'])
            c.execute("DELETE FROM sync_ops WHERE op_id NOT LIKE 'v1:%' AND created<?",((datetime.now(timezone.utc)-timedelta(days=30)).isoformat(),))
        return results
    @r.put('/reorder')
    def reorder(b:Reorder,request:Request,u=Depends(parent)):
        if len(set(b.ids))!=len(b.ids):err('Duplicate tasks')
        with db.tx(True) as c:
            live_session(c,request,u,cookie)
            for n,id in enumerate(b.ids,1):
                if not c.execute('UPDATE tasks SET position=? WHERE id=? AND active=1',(n*10,id)).rowcount:err('Unknown task')
            db.sync_pending(c)
        return {'ok':True}
    @r.get('/catalog-overrides')
    def overrides(u=Depends(actor)):
        with db.tx() as c:return {x['key']:{**json.loads(x['data']),'archived':bool(x['archived'])} for x in c.execute('SELECT * FROM catalog_overrides')}
    @r.put('/catalog-overrides/{key}')
    def override(key:str,b:Override,u=Depends(parent)):
        if not re.fullmatch('[a-zA-Z0-9_-]{1,100}',key):err('Invalid key')
        if any(len(s)>120 or not s.strip() for s in b.labels.values()):err('Invalid label')
        with db.tx(True) as c:
            c.execute('INSERT INTO catalog_overrides VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET data=excluded.data,archived=excluded.archived',(key,b.model_dump_json(),b.archived))
            db.sync_pending(c)
        return {'ok':True}
    @r.post('/templates')
    def template(b:Template,u=Depends(parent)):
        with db.tx(True) as c:
            rows=[]
            for id in b.task_ids:
                t=c.execute('SELECT * FROM tasks WHERE id=? AND active=1 AND personal_owner IS NULL',(id,)).fetchone()
                if not t:err('Unknown template task')
                row={k:t[k] for k in ('routine_id','title','description','due_time','recurrence','days','mode','position','catalog_key')}
                # Copy the authored checklist and its text variants, never the
                # original child's event/home bindings or completion state.
                options=opts(c,'task_options','task_id',id)
                row['text_options']={k:options[k] for k in ('steps',task_text.KEY) if k in options}
                rows.append(row)
            return {'id':c.execute('INSERT INTO templates(name,data) VALUES(?,?)',(b.name,json.dumps(rows))).lastrowid}
    @r.get('/templates')
    def templates(u=Depends(parent)):
        with db.tx() as c:return [dict(x) for x in c.execute('SELECT id,name FROM templates')]
    @r.post('/templates/{id}/apply')
    def apply_template(id:int,b:ApplyTemplate,u=Depends(parent)):
        with db.tx(True) as c:
            t=c.execute('SELECT data FROM templates WHERE id=?',(id,)).fetchone()
            if not t:err('Unknown template',404)
            for uid in b.child_ids:planner.require_child(c,uid)
            for row in json.loads(t[0]):
                i=c.execute('INSERT INTO tasks(routine_id,title,description,due_time,recurrence,days,mode,position,catalog_key,start_date) VALUES(?,?,?,?,?,?,?,?,?,?)',(*[row[k] for k in ('routine_id','title','description','due_time','recurrence','days','mode','position','catalog_key')],str(b.start))).lastrowid
                c.executemany('INSERT INTO assignments VALUES(?,?)',[(i,uid) for uid in set(b.child_ids)])
                # Legacy templates have no text_options. Keep the same safe
                # default and do not recreate any private source bindings.
                raw=row.get('text_options',{})
                text_options={k:raw[k] for k in ('steps',task_text.KEY) if k in raw}
                if text_options:store(c,'task_options','task_id',i,text_options)
            db.sync_pending(c)
        return {'ok':True}
    return r
