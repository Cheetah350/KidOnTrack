"""Strict general calendar import; no external data, no silent partial import."""
import base64
from datetime import date,time
import pytest
from kidontrack import family
from test_app import clients,create_child

START='DTSTART;TZID=Europe/Brussels:20271201T080000'
END='DTEND;TZID=Europe/Brussels:20271201T090000'

def envelope(body,metadata=''):
    return ('BEGIN:VCALENDAR\r\nVERSION:2.0\r\n'+metadata+'BEGIN:VEVENT\r\n'+body+'\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n').encode()

def parse(body,metadata=''):
    return family.ics_events(envelope(body,metadata),1,'UTC')

def test_nested_alarm_never_overrides_event_summary_or_start():
    e=parse(START+'\r\n'+END+'\r\nSUMMARY:Real event\r\nBEGIN:VALARM\r\nSUMMARY:Alarm only\r\nDTSTART:20271201T060000Z\r\nTRIGGER:-PT15M\r\nACTION:DISPLAY\r\nEND:VALARM')[0]
    assert e.title=='Real event' and e.start_time==time(8) and e.end_time==time(9)

def test_timezone_metadata_and_case_insensitive_properties():
    zone='BEGIN:VTIMEZONE\r\nTZID:Europe/Brussels\r\nBEGIN:STANDARD\r\nDTSTART:20271031T030000\r\nTZOFFSETFROM:+0200\r\nTZOFFSETTO:+0100\r\nEND:STANDARD\r\nEND:VTIMEZONE\r\n'
    e=parse(START.replace('DTSTART','dtstart')+'\r\n'+END+'\r\nsummary:Folded\r\n line',zone)[0]
    assert e.title=='Foldedline' and e.timezone=='Europe/Brussels'

@pytest.mark.parametrize('bad',[
    START+'\n'+START+'\n'+END,
    START+'\n'+END+'\nSUMMARY:First\nSUMMARY:Second',
    START+'\nDTEND;VALUE=DATE:20271202',
    'DTSTART;VALUE=DATE;TZID=Europe/Brussels:20271201',
    'DTSTART;VALUE=DATE:20271201T080000',
    'DTSTART;TZID=Europe/Brussels:20271201T080000Z',
    'DTSTART;TZID=Europe/Brussels;TZID=UTC:20271201T080000',
    START+'\n'+END+'\nRRULE:FREQ=DAILY;FREQ=WEEKLY',
    START+'\n'+END+'\nRRULE:FREQ=DAILY;UNTIL=20271203',
    START+'\n'+END+'\nSTATUS:CANCELLED',
    START+'\n'+END+'\nBEGIN:VEVENT\nSUMMARY:Nested\nEND:VEVENT',
    START+'\n'+END+'\nBEGIN:VALARM\nTRIGGER:-PT5M',
    START+'\nDTEND;TZID=Europe/Brussels:20271201T070000',
    'DTSTART;TZID=Europe/Brussels:20270328T023000\nDTEND;TZID=Europe/Brussels:20270328T040000',
])
def test_invalid_or_unrepresentable_event_rejected(bad):
    with pytest.raises(ValueError):parse(bad)

@pytest.mark.parametrize('raw',[
    b'BEGIN:VEVENT\nDTSTART:20271201T080000Z\nEND:VEVENT',
    b'BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20271201T080000Z\nEND:VEVENT',
    b'BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20271201T080000Z\nEND:VEVENT\nEND:VCALENDAR\nBEGIN:VCALENDAR\nEND:VCALENDAR',
    b'BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20271201T080000Z\nEND:VEVENT\nEND:VCALENDAR\nSUMMARY:Trailing',
])
def test_bad_calendar_envelope_rejected(raw):
    with pytest.raises(ValueError):family.ics_events(raw,1,'UTC')

def test_date_only_and_multiple_exdates_preserve_civil_dates():
    e=parse('DTSTART;VALUE=DATE:20271201\nDTEND;VALUE=DATE:20271203\nRRULE:FREQ=DAILY;COUNT=4\nEXDATE;VALUE=DATE:20271202\nEXDATE;VALUE=DATE:20271203')[0]
    assert e.end_day_offset==2
    assert e.repeat.excluded==[date(2027,12,2),date(2027,12,3)]

def test_floating_exdate_uses_event_zone_and_utc_exdate_matches():
    e=parse(START+'\n'+END+'\nRRULE:FREQ=DAILY;COUNT=5\nEXDATE:20271202T080000\nEXDATE:20271203T070000Z')[0]
    assert e.repeat.excluded==[date(2027,12,2),date(2027,12,3)]

def test_mixed_valid_invalid_calendar_is_not_partially_imported(clients):
    uid=create_child(clients,'Alex')
    raw=envelope(START+'\n'+END).replace(b'END:VCALENDAR',b'BEGIN:VEVENT\nSUMMARY:Broken\nEND:VEVENT\nEND:VCALENDAR')
    result=clients.post('/api/family/import/preview',json={'child_id':uid,'format':'ics','content':base64.b64encode(raw).decode()})
    assert result.status_code==400
    assert clients.get('/api/planner/series',params={'child_id':uid}).json()==[]
