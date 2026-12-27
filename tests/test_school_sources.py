from datetime import date,timedelta
import pytest
from kidontrack import school_sources as s,db
from test_app import clients,create_child

def test_flemish_ranges_and_cross_year():
    raw=b'<h2>Schoolvakanties 2026-2027</h2><ul><li>Kerstvakantie: van maandag 21 december 2026 tot en met zondag 3 januari 2027</li><li>Krokusvakantie: van maandag 8 tot en met zondag 14 februari 2027</li><li>Hemelvaart: donderdag 6 en vrijdag 7 mei 2027 (uitzondering)</li></ul>'
    rows=s.flanders(raw)
    assert [(r['startDate'],r['endDate']) for r in rows]==[('2026-12-21','2027-01-03'),('2027-02-08','2027-02-14'),('2027-05-06','2027-05-07')]

def test_german_table_and_fwb_ics():
    raw=b'<table><tr><th>Feiertag</th><th>2026-2027</th><th>2027-2028</th></tr><tr><td>Weihnachtsferien</td><td>Mo, 21.12.- Sa, 02.01.</td><td>Mo, 27.12.- Sa, 08.01.</td></tr></table>'
    rows=s.ostbelgien(raw)
    assert rows[0]['startDate']=='2026-12-21' and rows[0]['endDate']=='2027-01-02'
    ics=b'BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:one\nSUMMARY:Vacances\nDTSTART;VALUE=DATE:20261221\nDTEND;VALUE=DATE:20270104\nEND:VEVENT\nEND:VCALENDAR'
    assert s.fwb_ics(ics)[0]['endDate']=='2027-01-03'
    assert s.fwb_ics(ics.replace(b'20270104',b'20270105'))[0]['id']==s.fwb_ics(ics)[0]['id']

def test_fwb_link_restricted(monkeypatch):
    fetched=[]
    monkeypatch.setattr(s,'download',lambda url:fetched.append(url) or b'BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:one\nSUMMARY:Vacances\nDTSTART;VALUE=DATE:20261221\nEND:VEVENT\nEND:VCALENDAR')
    with pytest.raises(ValueError):s.fwb(b'<a href="https://attacker.invalid/holiday.ics">enseignement obligatoire</a>')
    assert not fetched
    assert s.fwb(b'<a href="/calendar.ics">enseignement obligatoire</a>')
    assert fetched==['https://www.enseignement.be/calendar.ics']

def test_official_profile_refresh_and_source_switch_safety(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())+timedelta(days=10)
    calls=[]
    def mock(q):
        calls.append(q.source);return [s.entry('flanders','fixture','Holiday',d,d+timedelta(days=4),'NL')]
    monkeypatch.setattr(s,'fetch',mock)
    body={'child_id':uid,'country':'BE','group':'BE-NL','source':'flanders','first':str(d),'last':str(d+timedelta(days=30))}
    preview=p.post('/api/family/school-profile/preview',json=body)
    assert preview.json()==[{'title':'Holiday','first':str(d),'last':str(d+timedelta(days=4))}]
    assert not p.get('/api/family/school-profiles',params={'child_id':uid}).json()
    assert not p.get('/api/planner/series',params={'child_id':uid}).json()
    r=p.put('/api/family/school-profile',json=body);assert r.status_code==200,r.text
    base=f"/api/family/school-profile/{r.json()['id']}"
    r=p.post(base+'/sync');assert r.json()['error'] is None,r.text
    assert calls==['flanders']
    assert p.get('/api/planner/series',params={'child_id':uid}).json()[0]['title']=='Holiday'
    assert p.put('/api/family/school-profile',json={**body,'source':'openholidays'}).status_code==409
    assert p.put('/api/family/school-profile',json={**body,'source':'fwb'}).status_code==422

def test_france_official_api_zone_and_exclusive_end(monkeypatch):
    from types import SimpleNamespace
    from urllib.parse import urlsplit,parse_qs
    import json
    calls=[]
    def download(url):
        q=parse_qs(urlsplit(url).query)
        calls.append(q)
        assert url.startswith(s.FR+'?') and "zones = 'Zone B'" in q['where'][0]
        if "2026-2027" not in q['where'][0]:return b'{"total_count":0,"results":[]}'
        row={'description':'Vacances de Noël','zones':'Zone B','annee_scolaire':'2026-2027','population':'-','start_date':'2026-12-19T23:00:00+00:00','end_date':'2027-01-03T23:00:00+00:00'}
        return json.dumps({'total_count':2,'results':[row,row]}).encode()
    monkeypatch.setattr(s,'download',download)
    q=SimpleNamespace(source='france',country='FR',kind='holiday',group='B',first=date(2026,12,1),last=date(2027,1,31))
    result=s.fetch(q)
    assert len(result)==1 and result[0]['startDate']=='2026-12-20' and result[0]['endDate']=='2027-01-03'
    assert all('child_id' not in x for x in calls)

def test_flemish_parenthesized_weekday_does_not_discard_dates():
    rows=s.flanders(b'<h2>Schoolvakanties 2026-2027</h2><ul><li>Herfstvakantie: van maandag 2 november tot en met zondag 8 november 2026</li><li>Hemelvaart: donderdag 6 en vrijdag 7 mei 2027 (alleen donderdag voor andere scholen)</li></ul><p>Schooljaar 2023-2024</p><ul><li>Wapenstilstand: (zaterdag) 11 november 2023</li></ul>')
    assert [(r['startDate'],r['endDate']) for r in rows]==[('2026-11-02','2026-11-08'),('2027-05-06','2027-05-07'),('2023-11-11','2023-11-11')]


def test_fwb_published_ics_mardi_gras_and_rentree():
    # Minimal reproduction of the supplied 2026-27 calendar entries.
    raw=b'BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:20260824T000000Z-001@lx\nSUMMARY:Rentr\xc3\xa9e scolaire\nDTSTART;VALUE=DATE:20260824\nDTEND;VALUE=DATE:20260825\nEND:VEVENT\nBEGIN:VEVENT\nUID:20270209T000000Z-007@lx\nSUMMARY:Mardi Gras\nDTSTART;VALUE=DATE:20270209\nDTEND;VALUE=DATE:20270210\nEND:VEVENT\nEND:VCALENDAR'
    rows=s.fwb_ics(raw)
    assert len(rows)==1 and rows[0]['name'][0]['text']=='Mardi Gras'
    assert rows[0]['startDate']==rows[0]['endDate']=='2027-02-09'


def test_school_choices_query_only_the_public_region_and_language(clients,monkeypatch):
    from kidontrack import planner
    calls=[]
    def lookup(path,params):
        calls.append((path,params))
        return []
    monkeypatch.setattr(planner,'fetch_holidays',lookup)
    for resource in ('groups','subdivisions'):
        url='/api/family/holiday-'+resource
        assert clients.get(url, params={'country':'BE','language':'FR'}).json()==[]
        assert clients.get(url, params={'country':'000'}).status_code==400
        assert clients.get(url, params={'country':'BE','language':'XX'}).status_code==422
    assert calls==[(name,{'countryIsoCode':'BE','languageIsoCode':'FR'}) for name in ('Groups','Subdivisions')]


def test_online_country_list_and_failed_school_preview(clients,monkeypatch):
    from kidontrack import planner
    child=create_child(clients,'Test')
    calls=[]
    def lookup(path,params):
        calls.append((path,params))
        if path=='Countries':
            return [{'isoCode':'DE'},{'isoCode':'DE'},{'isoCode':'invalid'}]
        raise OSError()
    monkeypatch.setattr(planner,'fetch_holidays',lookup)
    assert clients.get('/api/family/holiday-countries?language=FR').json()==['DE']
    assert calls==[('Countries',{'languageIsoCode':'FR'})]
    body={'child_id':child,'first':'2027-01-01','last':'2027-12-31','country':'DE','subdivision':'DE-BY','language':'FR'}
    assert clients.post('/api/family/school-profile/preview',json=body).status_code==502
    assert set(calls[-1][1])=={'countryIsoCode','languageIsoCode','validFrom','validTo','subdivisionCode'}
    assert not clients.get('/api/family/school-profiles',params={'child_id':child}).json()
