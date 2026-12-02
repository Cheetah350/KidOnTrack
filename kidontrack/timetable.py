"""Convert reviewed weekly timetable grids into bounded school event series."""
import re,csv,io,unicodedata
from datetime import date,time,timedelta
from pydantic import BaseModel,Field
from . import planner

DAY_NAMES=[
    ('mon','monday','lun','lundi','ma','maandag','mo','montag'),
    ('tue','tues','tuesday','mar','mardi','di','dinsdag','dienstag'),
    ('wed','wednesday','mer','mercredi','wo','woensdag','mi','mittwoch'),
    ('thu','thur','thurs','thursday','jeu','jeudi','do','donderdag','donnerstag'),
    ('fri','friday','ven','vendredi','vr','vrijdag','fr','freitag'),
    ('sat','saturday','sam','samedi','za','zaterdag','sa','samstag'),
    ('sun','sunday','dim','dimanche','zo','zondag','so','sonntag')]
DAYS={name:i for i,names in enumerate(DAY_NAMES) for name in names}
EMPTY={'','-','—','–','pause','break','pauze','mittagspause','lunch','recreatie','récréation','recreation'}

class Grid(BaseModel):
    child_id:int
    content:str=Field(max_length=100000)
    week_start:date
    until:date
    interval:int=Field(1,ge=1,le=2)
    timezone:str=Field('Europe/Brussels',max_length=64)

def clock(s):
    m=re.fullmatch(r'(\d{1,2})[:hH.](\d{2})',s.strip())
    if not m:raise ValueError('Invalid timetable time')
    return time(int(m[1]),int(m[2]))

def parse(b):
    if b.week_start.weekday()!=0 or not b.week_start<=b.until<=b.week_start+timedelta(days=730):
        planner.err('Choose a Monday and a valid timetable end')
    planner.zone(b.timezone)
    rows=list(csv.reader(io.StringIO(b.content.strip('\r\n')),delimiter='\t'))
    if len(rows)<2 or len(rows)>61:planner.err('Invalid timetable grid')
    head=rows[0]
    if not 3<=len(head)<=9:planner.err('Invalid timetable grid')
    keys=[x.strip().casefold().rstrip('.') for x in head[2:]]
    if any(x not in DAYS for x in keys) or len(set(DAYS[x] for x in keys))!=len(keys):
        planner.err('Unknown or duplicate timetable weekday')
    days=[DAYS[x] for x in keys]
    events=[];periods=[]
    try:
        for i,row in enumerate(rows[1:],2):
            if not any(row):continue
            if len(row)!=len(head):raise ValueError('Invalid timetable grid row')
            a,end=clock(row[0]),clock(row[1])
            if end<=a:raise ValueError('Invalid timetable time')
            for col,title in enumerate(row[2:]):
                title=title.strip()
                if title.casefold() in EMPTY:continue
                if len(title)>120:raise ValueError('Invalid timetable title')
                weekday=days[col];start=b.week_start+timedelta(days=weekday)
                if start>b.until:continue
                if any(day==weekday and a<stop and end>begin for day,begin,stop in periods):
                    raise ValueError('Overlapping timetable rows')
                periods.append((weekday,a,end))
                events.append(planner.Event(child_id=b.child_id,title=title,kind='school',
                    repeat={'start':start,'frequency':'weekly','interval':b.interval,'weekdays':[weekday],'until':b.until},
                    start_time=a,end_time=end,end_day_offset=0,timezone=b.timezone))
        if not events:raise ValueError('No timetable lessons')
    except ValueError as exc:
        planner.err(str(exc) if str(exc) in ('Invalid timetable grid row','Invalid timetable time','Invalid timetable title','Overlapping timetable rows','No timetable lessons') else 'Invalid timetable grid')
    return events
