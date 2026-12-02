"""Deterministic edge cases beyond the regular planning fixtures."""
import base64
import calendar
import random
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone

import pytest
from kidontrack import db, planner, school_sources, manual_holidays
from test_app import clients, create_child, child

@pytest.mark.parametrize('day,zone,expected',[
    ('2027-10-31','Europe/Brussels',25),
    ('2027-03-28','Europe/Brussels',23),
    ('2027-10-03','Australia/Lord_Howe',23.5),
    ('2027-04-04','Australia/Lord_Howe',24.5),
    ('2027-03-14','America/New_York',23),
    ('2027-01-01','Asia/Kathmandu',24),
    ('2027-01-01','Pacific/Chatham',24),
])
def test_civil_day_durations(day,zone,expected):
    d=date.fromisoformat(day)
    span=planner.Span(repeat={'start':day},timezone=zone)
    a,b=span.bounds(d)
    assert (b-a).total_seconds()==expected*3600
    assert a.tzinfo==timezone.utc and b.tzinfo==timezone.utc

def test_missing_and_ambiguous_wall_times():
    assert planner.local(date(2011,12,30),time(12),planner.zone('Pacific/Apia')) is None
    assert planner.local(date(2027,10,3),time(2,15),planner.zone('Australia/Lord_Howe')) is None
    # Current explicit fold=0 policy chooses the earlier instant when clocks repeat.
    assert planner.local(date(2027,10,31),time(2,30),planner.zone('Europe/Brussels'))==datetime(2027,10,31,0,30,tzinfo=timezone.utc)
    assert planner.local(date(2027,1,1),time(8),planner.zone('Asia/Kathmandu'))==datetime(2027,1,1,2,15,tzinfo=timezone.utc)

def test_leap_centuries_and_fifth_weekday():
    r=planner.Repeat(start=date(1996,2,29),frequency='yearly',count=28)
    assert r.matches(date(2000,2,29))
    assert r.matches(date(2108,2,29)) # 28th leap year after skipping 2100
    assert not r.matches(date(2112,2,29))
    fifth=planner.Repeat(start=date(2027,1,1),frequency='monthly',ordinal=5,weekdays=[6])
    assert fifth.matches(date(2027,1,31)) and not fifth.matches(date(2027,2,28))
    last=planner.Repeat(start=date(2027,1,1),frequency='monthly',ordinal=-1,weekdays=[6])
    assert last.matches(date(2027,2,28))

def test_repeat_against_independent_daily_reference():
    rng=random.Random(20261202)
    checked=0
    for _ in range(100):
        start=date(1999,1,1)+timedelta(days=rng.randrange(10000))
        freq=rng.choice(['once','daily','weekly','monthly','yearly'])
        interval=rng.randint(1,5)
        days=sorted(rng.sample(range(7),rng.randint(1,4))) if freq=='weekly' else []
        ordinal=None
        if freq=='monthly' and rng.choice([True,False]):
            ordinal=rng.choice([-1,1,2,3,4,5]);days=[rng.randrange(7)]
        count=rng.randint(1,35)
        until=start+timedelta(days=rng.randint(50,600))
        excluded={start+timedelta(days=rng.randrange(600)) for _ in range(15)}
        r=planner.Repeat(start=start,frequency=freq,interval=interval,weekdays=days,
                         ordinal=ordinal,count=count,until=until,excluded=sorted(excluded))
        seen=0
        for offset in range(650):
            d=start+timedelta(days=offset)
            if freq=='once':match=offset==0
            elif freq=='daily':match=offset%interval==0
            elif freq=='weekly':
                monday=start-timedelta(days=start.weekday())
                match=((d-monday).days//7)%interval==0 and d.weekday() in days
            elif freq=='yearly':match=(d.year-start.year)%interval==0 and (d.month,d.day)==(start.month,start.day)
            else:
                month_index=12*(d.year-start.year)+d.month-start.month
                if ordinal is None:
                    match=month_index%interval==0 and d.day==start.day
                else:
                    _,last_day=calendar.monthrange(d.year,d.month)
                    eligible=[n for n in range(1,last_day+1) if date(d.year,d.month,n).weekday()==days[0]]
                    pos=eligible[-1] if ordinal==-1 else eligible[ordinal-1] if len(eligible)>=ordinal else None
                    match=month_index%interval==0 and d.day==pos
            if match:seen+=1
            expected=match and seen<=count and d<=until and d not in excluded
            assert r.matches(d)==expected,(r,d,seen)
            checked+=1
    assert checked==65000

def wrap(event):
    return ('BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:fixture\r\nSUMMARY:Vacances fixture\r\n'+event+
            '\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n').encode()

@pytest.mark.parametrize('event',[
    'DTSTART;VALUE=DATE:20280229\r\nDTSTART;VALUE=DATE:20280301',
    'DTSTART;VALUE=DATE:20280230',
    'DTSTART;VALUE=DATE:20280229\r\nDTEND;VALUE=DATE:20280229',
    'DTSTART;VALUE=DATE-TIME:20280229',
    'DTSTART;TZID=Europe/Brussels:20280229',
    'DTSTART;VALUE=DATE:20280229\r\nEXRULE:FREQ=DAILY',
    'DTSTART;VALUE=DATE:20280229\r\nDURATION:P1D',
    'DTSTART;VALUE=DATE:20280229\r\nBEGIN:VALARM',
])
def test_malformed_calendar_rejected_by_both_importers(event):
    for source in ('ics','fwb_ics'):
        with pytest.raises(ValueError):manual_holidays.parse_ics(wrap(event),source)

def test_calendar_envelope_and_folded_utf8():
    content=wrap('DTSTART;VALUE=DATE:20280229\r\nDTEND;VALUE=DATE:20280302')
    for source in ('ics','fwb_ics'):
        result=manual_holidays.parse_ics(content,source)
        assert result[0].first==date(2028,2,29) and result[0].last==date(2028,3,1)
        for malformed in (content.replace(b'END:VEVENT\r\n',b''),content.replace(b'END:VCALENDAR\r\n',b''),content+b'BEGIN:VEVENT'):
            with pytest.raises(ValueError):manual_holidays.parse_ics(malformed,source)
        folded=content.replace(b'Vacances fixture', 'Vacances de Noë\r\n l'.encode())
        assert manual_holidays.parse_ics(folded,source)[0].title=='Vacances de Noël'

def test_concurrent_holiday_apply_is_atomic_and_scope_isolated(clients):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey')
    d=date.fromisoformat(db.today())+timedelta(days=30)
    body={'child_ids':[uid],'periods':[{'title':'Synthetic closure','first':str(d),'last':str(d)}]}
    base='/api/school/manual'
    preview=p.post(base+'/preview',json=body).json()
    payload={**body,'revision':preview['revision']}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:p.post(base+'/apply',json=payload),range(2)))
    assert sorted(x.status_code for x in results)==[200,409]
    assert len(p.get(base,params={'child_id':uid}).json())==1
    assert p.get(base,params={'child_id':other}).json()==[]
    assert child('Casey').get(base,params={'child_id':uid}).status_code==403
    q={'child_id':uid,'first':str(d),'last':str(d)}
    assert child('Casey').get('/api/planner/agenda',params=q).status_code==403

def test_published_provenance_cannot_be_forged(clients):
    p=clients;uid=create_child(p,'Alex')
    base='/api/school/manual'
    for source in ('fwb_published','flanders_published'):
        r=p.post(base+'/file',json={'child_ids':[uid],'source':source})
        assert r.status_code==200,r.text
        v=r.json()
        payload={k:v[k] for k in ('child_ids','periods','timezone','source','revision')}
        payload['periods'][0]['title']='False source label'
        assert p.post(base+'/apply',json=payload).status_code==422
        assert p.post(base+'/preview',json=payload).status_code==422
    assert not p.get(base,params={'child_id':uid}).json()
