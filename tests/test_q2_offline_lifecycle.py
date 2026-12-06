"""Q2: real API/SQLite pairing, server-time boundaries and replay lifecycle.

The clock is controlled; HTTP uses ASGI TestClient, not native TLS or a WebView.
"""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from kidontrack import app as module, db, offline_window
from test_app import clients, create_child, make_task
from test_offline_window import pair, window

BASE = '/api/offline/v1'


@pytest.fixture
def server_clock(monkeypatch):
    # UTC isolates elapsed-time boundaries from civil-day DST shifts.
    monkeypatch.setattr(db, 'TZ', timezone.utc)
    start = datetime.now(timezone.utc).replace(microsecond=0)
    instant = [start]
    monkeypatch.setattr(offline_window, '_now', lambda: instant[0])
    monkeypatch.setattr(db, 'now', lambda: instant[0].isoformat(timespec='seconds'))
    monkeypatch.setattr(db, 'today', lambda: instant[0].astimezone(db.TZ).date().isoformat())

    def advance(delta):
        instant[0] = start + delta
        return instant[0]

    return start, advance


def send(device, *ops, status=200):
    response = device.post(BASE + '/replay-safe-v1', json={'ops': list(ops)})
    assert response.status_code == status, response.text
    if status == 200:
        return response.json()


def operation(row, name):
    assert row['grant']
    return {'id': name, 'grant': row['grant']}


def assert_single_completion(uid, oid, op):
    with db.tx() as c:
        row = c.execute('SELECT completed_by FROM occurrences WHERE id=?', (oid,)).fetchone()
        assert row['completed_by'] == uid
        assert c.execute("SELECT COUNT(*) FROM history_log WHERE entity_id=? AND action='offline:complete'",
                         (oid,)).fetchone()[0] == 1
        assert c.execute('SELECT COUNT(*) FROM sync_ops WHERE user_id=? AND op_id=?',
                         (uid, 'v1:' + op['id'])).fetchone()[0] == 1


@pytest.mark.parametrize('days', [1, 7, 29])
def test_rolling_window_reconnect_preserves_occurrences_and_receipt(clients, monkeypatch, server_clock, days):
    start, advance = server_clock
    uid = create_child(clients, 'Alex')
    make_task(clients, [uid], title='Daily routine')
    with pair(clients, uid, monkeypatch) as device:
        old = window(device)
        assert datetime.fromisoformat(old['expires_at']) == start + timedelta(days=30)
        row = old['tasks'][days]
        op = operation(row, f'q2-day-{days:02d}-operation')
        assert send(device, op) == [{'id': op['id'], 'status': 'not_due'}]
        # No server contact from this device during the simulated gap.
        now = advance(timedelta(days=days))
        db.init()  # reopen the same persisted database, not a fresh fixture
        result = send(device, op)
        assert result == [{'id': op['id'], 'status': 'applied'}]
        db.init()
        assert send(device, op) == result  # retry after a lost response
        assert_single_completion(uid, row['id'], op)
        fresh = window(device)
        assert fresh['first'] == db.today()
        assert datetime.fromisoformat(fresh['expires_at']) == now + timedelta(days=30)
        assert len(fresh['tasks']) == 30
        before = {item['day']: item['id'] for item in old['tasks']}
        after = {item['day']: item['id'] for item in fresh['tasks']}
        assert set(before) & set(after)
        assert all(before[d] == after[d] for d in set(before) & set(after))
        assert fresh['tasks'][0]['completed_by'] == uid


def test_expiry_boundary_rejects_new_mutation_but_retains_existing_receipt(clients, monkeypatch, server_clock):
    start, advance = server_clock
    uid = create_child(clients, 'Alex')
    make_task(clients, [uid])
    with pair(clients, uid, monkeypatch) as device:
        old = window(device)
        accepted = operation(old['tasks'][-2], 'q2-accepted-before-expiry')
        pending = operation(old['tasks'][-1], 'q2-unaccepted-at-expiry')
        advance(timedelta(days=30, seconds=-1))
        receipt = send(device, accepted)
        assert receipt == [{'id': accepted['id'], 'status': 'applied'}]
        advance(timedelta(days=30))
        db.init()
        assert send(device, accepted) == receipt
        assert send(device, pending) == [{'id': pending['id'], 'status': 'conflict'}]
        assert_single_completion(uid, old['tasks'][-2]['id'], accepted)
        with db.tx() as c:
            assert c.execute('SELECT completed_at FROM occurrences WHERE id=?', (old['tasks'][-1]['id'],)).fetchone()[0] is None
        assert datetime.fromisoformat(window(device)['expires_at']) == start + timedelta(days=60)


def test_revoked_device_pending_grant_cannot_be_replayed_by_replacement_or_other_account(clients, monkeypatch):
    uid = create_child(clients, 'Alex')
    other = create_child(clients, 'Casey')
    make_task(clients, [uid], title='Alex private')
    make_task(clients, [other], title='Casey private')
    with pair(clients, uid, monkeypatch) as device, pair(clients, other, monkeypatch) as foreign:
        row = window(device)['tasks'][0]
        pending = operation(row, 'q2-revoked-pending-op')
        current = next(d['device_id'] for d in device.get('/api/devices').json() if d['current'])
        assert clients.delete('/api/devices/' + current).status_code == 200
        db.init()
        assert device.post(BASE + '/window').status_code == 401
        send(device, pending, status=401)
        assert {r['title'] for r in window(foreign)['tasks']} == {'Casey private'}
        assert send(foreign, pending) == [{'id': pending['id'], 'status': 'conflict'}]
        with pair(clients, uid, monkeypatch) as replacement:
            new = window(replacement)['tasks'][0]
            assert new['id'] == row['id'] and not new['completed_at']
            assert send(replacement, pending) == [{'id': pending['id'], 'status': 'conflict'}]
            fresh = operation(new, 'q2-replacement-fresh-op')
            assert send(replacement, fresh) == [{'id': fresh['id'], 'status': 'applied'}]
            assert_single_completion(uid, new['id'], fresh)


def test_paired_parent_window_renews_and_never_issues_child_replay_authority(clients, monkeypatch, server_clock):
    start, advance = server_clock
    uid = create_child(clients, 'Alex')
    make_task(clients, [uid])
    monkeypatch.setattr(module, 'SECURE', True)
    monkeypatch.setenv('MYROUTINE_ORIGIN', 'https://testserver')
    invite = clients.post('/api/pairing/self', json={'password': 'parent-secret-123'})
    assert invite.status_code == 200, invite.text
    with TestClient(module.app, base_url='https://testserver', headers={'X-KidOnTrack': '1'}) as parent:
        redeemed = parent.post('/api/pairing/redeem', json={'token': invite.json()['token']})
        assert redeemed.status_code == 200, redeemed.text
        with pair(clients, uid, monkeypatch) as child:
            op = operation(window(child)['tasks'][0], 'q2-parent-forbidden-op')
        first = parent.post(BASE + '/parent-window')
        assert first.status_code == 200, first.text
        first = first.json()
        assert first['role'] == 'parent' and first['tasks']
        assert datetime.fromisoformat(first['expires_at']) == start + timedelta(days=30)
        assert all(not row.get('grant') and not row.get('checklist_grant') for row in first['tasks'])
        assert parent.post(BASE + '/window').status_code == 403
        send(parent, op, status=403)
        now = advance(timedelta(days=29))
        response = parent.post(BASE + '/parent-window')
        assert response.status_code == 200, response.text
        assert datetime.fromisoformat(response.json()['expires_at']) == now + timedelta(days=30)
        # The old expiry no longer applies after a successful authenticated refresh.
        advance(timedelta(days=30))
        assert parent.get('/api/me').status_code == 200
        # No refresh after day 29; exactly at the new expiry, both routes deny access.
        advance(timedelta(days=59))
        assert parent.get('/api/me').status_code == 401
        assert parent.post(BASE + '/parent-window').status_code == 401
        with db.tx() as c:
            assert c.execute('SELECT completed_at FROM occurrences WHERE id=?', (first['tasks'][0]['id'],)).fetchone()[0] is None
