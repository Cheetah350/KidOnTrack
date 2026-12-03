"""Bounded selection of original future event occurrences."""
from datetime import timedelta
from zoneinfo import ZoneInfo


def occurrence_start(series, day, now, end):
    if not series.repeat.matches(day):
        return None
    bounds = series.bounds(day)
    return bounds[0] if bounds and now < bounds[0] < end else None


def candidate_days(series, now, end):
    zone = ZoneInfo(series.timezone)
    day = max(series.repeat.start, now.astimezone(zone).date())
    last = end.astimezone(zone).date()
    while day <= last:
        start = occurrence_start(series, day, now, end)
        if start is not None:
            yield day, start
        day += timedelta(days=1)
