from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from kidontrack.checklist_occurrences import candidate_days, occurrence_start, scheduled_days

UTC = timezone.utc


def series(start, frequency='weekly', zone='Europe/Brussels', hour=18, excluded=(), count=None):
    z = ZoneInfo(zone)
    def matches(day):
        delta = (day-start).days
        step = 7 if frequency == 'weekly' else 1
        return delta >= 0 and delta % step == 0 and day not in excluded and (count is None or delta//step < count)
    def bounds(day):
        raw = datetime.combine(day, time(hour))
        at = raw.replace(tzinfo=z).astimezone(UTC)
        if at.astimezone(z).replace(tzinfo=None) != raw:
            return None
        return at, at+timedelta(hours=1)
    return SimpleNamespace(timezone=zone, repeat=SimpleNamespace(start=start, matches=matches), bounds=bounds)


def test_old_series_and_exclusion():
    s = series(date(2026,1,2), excluded=(date(2026,12,11),))
    now = datetime(2026,12,3,8,tzinfo=UTC)
    end = datetime(2027,1,3,tzinfo=UTC)
    assert [d.isoformat() for d,_ in candidate_days(s,now,end)] == ['2026-12-04','2026-12-18','2026-12-25','2027-01-01']


def test_strict_bounds_and_count():
    s=series(date(2026,12,3), 'daily', zone='UTC', hour=18,count=3)
    now=datetime(2026,12,3,18,tzinfo=UTC)
    end=datetime(2026,12,5,18,tzinfo=UTC)
    assert [d.isoformat() for d,_ in candidate_days(s,now,end)]==['2026-12-04']
    assert occurrence_start(s,date(2026,12,3),now,end) is None
    assert occurrence_start(s,date(2026,12,5),now,end) is None
    assert occurrence_start(s,date(2026,12,6),now,end+timedelta(days=3)) is None


def test_local_day_can_precede_family_day():
    s=series(date(2026,12,3),'daily',zone='America/New_York',hour=23)
    now=datetime(2026,12,4,0,tzinfo=UTC)
    end=datetime(2026,12,4,23,tzinfo=UTC)
    assert list(candidate_days(s,now,end))==[(date(2026,12,3),datetime(2026,12,4,4,tzinfo=UTC))]


def test_dst_nonexistent_time():
    s=series(date(2027,3,27),'daily',hour=2)
    now=datetime(2027,3,27,0,tzinfo=UTC)
    end=datetime(2027,3,30,0,tzinfo=UTC)
    assert list(candidate_days(s,now,end))==[(date(2027,3,27),datetime(2027,3,27,1,tzinfo=UTC)),(date(2027,3,29),datetime(2027,3,29,0,tzinfo=UTC))]

def test_scheduled_day_survives_original_past_start_and_dst_gap():
    now=datetime(2026,12,3,18,tzinfo=UTC)
    end=datetime(2026,12,4,0,tzinfo=UTC)
    s=series(date(2026,12,3),'daily',zone='UTC',hour=7)
    assert list(candidate_days(s,now,end))==[]
    assert list(scheduled_days(s,now,end))==[date(2026,12,3),date(2026,12,4)]
    s=series(date(2027,3,28),'daily',hour=2)
    now=datetime(2027,3,28,0,tzinfo=UTC)
    end=datetime(2027,3,28,22,tzinfo=UTC)
    assert date(2027,3,28) in list(scheduled_days(s,now,end))
    assert list(candidate_days(s,now,end))==[]
