import sqlite3
from datetime import date
from zoneinfo import ZoneInfo

import pytest
from kidontrack.offline_readiness import apply, describe, migrate, reset_occurrence, set_ready

ZONE = ZoneInfo('Europe/Brussels')
TODAY = date(2026, 12, 2)
EVENT = dict(id=1, day='2026-12-03', title='Training', kind='sport',
             start='2026-12-02T23:15:00+00:00', end='2026-12-03T00:15:00+00:00',
             preparation='2026-12-02T22:30:00+00:00', departure='2026-12-02T23:00:00+00:00',
             home_id=None)


@pytest.fixture
def c():
    with sqlite3.connect(':memory:') as conn:
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('CREATE TABLE events(id INTEGER PRIMARY KEY,child_id INTEGER NOT NULL DEFAULT 1,data TEXT,archived INTEGER NOT NULL DEFAULT 0)')
        conn.execute("INSERT INTO events(id,data) VALUES(1,'{}')")
        conn.execute('CREATE TABLE event_overrides(event_id INTEGER,day TEXT,data TEXT)')
        conn.execute('CREATE TABLE history_log(id INTEGER PRIMARY KEY,entity TEXT,entity_id INTEGER)')
        conn.execute('CREATE TABLE custody(child_id INTEGER,data TEXT)')
        conn.execute('CREATE TABLE custody_versions(id INTEGER PRIMARY KEY,child_id INTEGER,entity TEXT)')
        from kidontrack.series_history import migrate as migrate_series
        migrate_series(conn)
        conn.execute('''CREATE TABLE ready_states(event_id INTEGER, day TEXT, anchor TEXT,
            anchor_time TEXT, PRIMARY KEY(event_id,day,anchor))''')
        migrate(conn)
        migrate(conn)
        yield conn


def test_preparation_can_precede_event_civil_date(c):
    prep = describe(c, EVENT, 'preparation', ZONE)
    go = describe(c, EVENT, 'departure', ZONE)
    assert prep['day'] == '2026-12-02'
    assert go['day'] == '2026-12-03'
    assert apply(c, EVENT, 'departure', go['revision'], TODAY, ZONE, 30) == 'not_due'
    assert apply(c, EVENT, 'preparation', prep['revision'], TODAY, ZONE, 30) == 'applied'
    assert describe(c, EVENT, 'preparation', ZONE)['ready']
    assert not describe(c, EVENT, 'departure', ZONE)['ready']
    assert apply(c, EVENT, 'departure', go['revision'], date(2026,12,3), ZONE, 30) == 'applied'


def test_clear_invalidates_old_confirmation_even_if_already_clear(c):
    state = describe(c, EVENT, 'preparation', ZONE)
    set_ready(c, 1, EVENT['day'], 'preparation')
    assert apply(c, EVENT, 'preparation', state['revision'], TODAY, ZONE, 30) == 'conflict'
    state = describe(c, EVENT, 'preparation', ZONE)
    assert apply(c, EVENT, 'preparation', state['revision'], TODAY, ZONE, 30) == 'applied'
    assert apply(c, EVENT, 'preparation', state['revision'], TODAY, ZONE, 30) == 'conflict'
    set_ready(c, 1, EVENT['day'], 'preparation')
    assert not describe(c, EVENT, 'preparation', ZONE)['ready']


def test_event_change_and_restore_invalidates_grant(c):
    state = describe(c, EVENT, 'preparation', ZONE)
    assert apply(c, {**EVENT,'title':'Changed'}, 'preparation', state['revision'], TODAY, ZONE, 30) == 'conflict'
    reset_occurrence(c, 1, EVENT['day'])
    assert apply(c, EVENT, 'preparation', state['revision'], TODAY, ZONE, 30) == 'conflict'
    assert apply(c, None, 'preparation', state['revision'], TODAY, ZONE, 30) == 'conflict'


def test_old_confirmation_rejected_and_non_events_excluded(c):
    state = describe(c, EVENT, 'preparation', ZONE)
    assert apply(c, EVENT, 'preparation', state['revision'], date(2027,1,3), ZONE, 30) == 'conflict'
    assert describe(c, {**EVENT,'kind':'holiday'}, 'preparation', ZONE) is None
    assert describe(c, {**EVENT,'context':{'status':'conflict'}}, 'preparation', ZONE) is None
    assert describe(c, EVENT, 'start', ZONE) is None


def test_legacy_readiness_and_stale_anchor(c):
    c.execute('INSERT INTO ready_states VALUES(1,?,?,?)', (EVENT['day'],'preparation',EVENT['preparation']))
    assert describe(c, EVENT, 'preparation', ZONE)['ready']
    changed = {**EVENT,'preparation':'2026-12-02T22:00:00+00:00'}
    state = describe(c, changed, 'preparation', ZONE)
    assert not state['ready']
    assert apply(c, changed, 'preparation', state['revision'], TODAY, ZONE, 30) == 'applied'
    assert describe(c, changed, 'preparation', ZONE)['ready']


def test_reset_and_cascade(c):
    set_ready(c, 1, EVENT['day'], 'departure', EVENT['departure'])
    reset_occurrence(c, 1, EVENT['day'])
    assert not describe(c, EVENT, 'departure', ZONE)['ready']
    assert c.execute('SELECT COUNT(*) FROM ready_revisions').fetchone()[0] == 2
    # Production retains series history and archives events. Remove the test
    # history explicitly to exercise the readiness foreign-key cascade.
    c.execute('DELETE FROM series_versions WHERE event_id=1')
    c.execute('DELETE FROM events WHERE id=1')
    assert c.execute('SELECT COUNT(*) FROM ready_revisions').fetchone()[0] == 0
