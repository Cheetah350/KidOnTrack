"""Revision-bound readiness state shared by online and offline actions."""
import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone

ANCHORS = {'preparation': 8, 'departure': 9}


def migrate(c):
    c.execute('''CREATE TABLE IF NOT EXISTS ready_revisions(
        event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
        day TEXT NOT NULL, anchor TEXT NOT NULL, revision TEXT NOT NULL,
        PRIMARY KEY(event_id,day,anchor))''')


def stamp(value):
    return datetime.fromisoformat(value).astimezone(timezone.utc).isoformat(timespec='seconds')


def set_ready(c, event_id, day, anchor, anchor_time=None):
    if anchor not in ANCHORS:
        raise ValueError('Unknown readiness anchor')
    args = (event_id, str(day), anchor)
    c.execute('DELETE FROM ready_states WHERE event_id=? AND day=? AND anchor=?', args)
    if anchor_time is not None:
        c.execute('INSERT INTO ready_states(event_id,day,anchor,anchor_time) VALUES(?,?,?,?)',
                  (*args, stamp(anchor_time)))
    # Explicit clearing, including false -> false, invalidates older grants.
    c.execute('''INSERT INTO ready_revisions(event_id,day,anchor,revision) VALUES(?,?,?,?)
        ON CONFLICT(event_id,day,anchor) DO UPDATE SET revision=excluded.revision''',
              (*args, secrets.token_hex(16)))


def reset_occurrence(c, event_id, day):
    for anchor in ANCHORS:
        set_ready(c, event_id, day, anchor)


def describe(c, event, anchor, zone, *, custody_memo=None):
    if anchor not in ANCHORS or event['kind'] in ('holiday', 'public_holiday'):
        return None
    context = event.get('context' if anchor == 'preparation' else 'departure_context') or {}
    if context.get('status') == 'conflict':
        return None
    at = datetime.fromisoformat(event[anchor])
    if at.tzinfo is None:
        return None
    args = (event['id'], event['day'], anchor)
    row = c.execute('''SELECT s.anchor_time,r.revision FROM (SELECT 1) dummy
        LEFT JOIN ready_states s ON s.event_id=? AND s.day=? AND s.anchor=?
        LEFT JOIN ready_revisions r ON r.event_id=? AND r.day=? AND r.anchor=?''', (*args, *args)).fetchone()
    fields = [event[k] for k in ('id','day','title','kind','start','end','preparation','departure','home_id')]
    from .series_history import occurrence_revision,linked_revision
    from .custody_history import readiness_revision
    # A window can project the same series for both anchors on all 30 days.
    # Replay does not reuse this per-snapshot cache.
    if custody_memo is None:
        custody_memo = {}
    if event['id'] not in custody_memo:
        custody_memo[event['id']] = readiness_revision(c, event['id'])
    fields.extend((anchor, str(zone), context.get('home_id'), row[0], row[1],
                   occurrence_revision(c,event['id'],event['day']),
                   custody_memo[event['id']]))
    if event.get('parent_stay_id') is not None:fields.append(linked_revision(c,event['id']))
    revision = hashlib.sha256(json.dumps(fields, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
    return {'anchor': anchor, 'day': at.astimezone(zone).date().isoformat(),
            'at': at.isoformat(), 'ready': row[0] == stamp(event[anchor]), 'revision': revision}


def apply(c, event, anchor, revision, current, zone, days):
    """Apply a confirmation only for the signed, currently visible occurrence."""
    from datetime import date
    if not event:
        return 'conflict'
    state = describe(c, event, anchor, zone)
    if not state or state['revision'] != revision or state['ready']:
        return 'conflict'
    day = date.fromisoformat(state['day'])
    if day > current:
        return 'not_due'
    if day < current - timedelta(days=days):
        return 'conflict'
    set_ready(c, event['id'], event['day'], anchor, event[anchor])
    return 'applied'
