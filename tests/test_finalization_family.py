"""RC1 regressions against the real API, SQLite and family permission boundary."""
from datetime import date, timedelta

from fastapi.testclient import TestClient

from kidontrack import app, db, device_sync, family, planner
from test_app import clients, create_child, child

CREATE = '/api/family/custody/create-review'
SHARED = '/api/family/shared'
OVERLAY = '/api/family/agenda-overlay'


def api(p, method, path, body=None, status=200, **kwargs):
    result = p.request(method, path, json=body, **kwargs)
    assert result.status_code == status, (path, result.status_code, result.text)
    return result.json()


def home(p, uid, name):
    return api(p, 'POST', '/api/planner/homes', {'child_id': uid, 'name': name})['id']


def guest(p, grants):
    uid = api(p, 'POST', '/api/family/coparents', {'username': 'fixture-guest', 'name': 'Guest',
              'password': 'synthetic-parent-pass', 'grants': grants})['id']
    client = TestClient(app.app, headers={'X-KidOnTrack': '1'})
    api(client, 'POST', '/api/login', {'username': 'fixture-guest', 'password': 'synthetic-parent-pass'})
    return uid, client


def snapshot(uid):
    with db.tx(snapshot=True) as c:
        return tuple(tuple(tuple(r) for r in c.execute(query, (uid,))) for query in (
            'SELECT * FROM custody WHERE child_id=? ORDER BY id',
            'SELECT * FROM custody_versions WHERE child_id=? ORDER BY id',
            'SELECT * FROM history_log WHERE child_id=? ORDER BY id'))


def test_create_custody_review_no_write_and_stale_after_reverted_change(clients, monkeypatch):
    p = clients
    uid, sibling = [create_child(p, name) for name in ('Alex', 'Casey')]
    h, another = [home(p, uid, name) for name in ('Home A', 'Home B')]
    rule = {'child_id': uid, 'home_id': h, 'repeat': {'start': db.today()},
            'start_time': '09:00', 'end_time': '13:00', 'end_day_offset': 0}
    calls = []
    monkeypatch.setattr(device_sync, 'invalidate_family', lambda: calls.append('refresh'))
    before = snapshot(uid)
    preview = api(p, 'POST', CREATE, {'rule': rule})
    assert not preview['confirmed'] and not preview['changed'] and not preview['ids']
    report, = preview['reports']
    assert report['child_id'] == uid and report['home_id'] == h
    assert (date.fromisoformat(report['last']) - date.fromisoformat(report['first'])).days == 365
    assert {s['status'] for s in report['segments']} == {'assigned', 'unassigned'}
    api(p, 'POST', '/api/planner/custody/preview', rule)
    assert snapshot(uid) == before and not calls
    api(p, 'POST', CREATE, {'rule': rule, 'confirm': True}, status=422)
    api(p, 'POST', CREATE, {'rule': {**rule, 'home_id': another}, 'confirm': True,
                            'review': preview['review']}, status=409)
    assert snapshot(uid) == before and not calls
    for name in ('Temporary change', 'Home A'):
        api(p, 'PUT', f'/api/planner/homes/{h}', {'child_id': uid, 'name': name})
    after_revert = snapshot(uid)
    api(p, 'POST', CREATE, {'rule': rule, 'confirm': True, 'review': preview['review']}, status=409)
    assert snapshot(uid) == after_revert
    fresh = api(p, 'POST', CREATE, {'rule': rule})
    assert fresh['reports'] == preview['reports'] and fresh['review'] != preview['review']
    home(p, sibling, 'Sibling home')
    calls.clear()
    confirmation = {'rule': rule, 'confirm': True, 'review': fresh['review']}
    saved = api(p, 'POST', CREATE, confirmation)
    assert saved['confirmed'] and saved['changed'] and len(saved['ids']) == 1
    api(p, 'POST', CREATE, confirmation, status=409)
    assert calls == ['refresh'] and len(snapshot(uid)[0]) == 1
    conflict = api(p, 'POST', CREATE, {'rule': {**rule, 'home_id': another}})
    assert any(s['status'] == 'conflict' for s in conflict['reports'][0]['segments'])
    assert len(snapshot(uid)[0]) == 1


def test_custody_creation_denies_child_and_scoped_parent(clients):
    p = clients
    uid = create_child(p, 'Alex')
    h = home(p, uid, 'Home A')
    _, scoped = guest(p, [{'child_id': uid, 'home_id': h, 'can_edit': True}])
    rule = {'child_id': uid, 'home_id': h, 'repeat': {'start': db.today()}}
    with scoped, child('Alex') as kid:
        for actor in (scoped, kid):
            api(actor, 'POST', CREATE, {'rule': rule}, status=403)
    assert not snapshot(uid)[0]


def event(p, uid, title, start, end, **kwargs):
    return api(p, 'POST', '/api/planner/series', {
        'child_id': uid, 'title': title, 'repeat': {'start': db.today()},
        'start_time': start, 'end_time': end, 'end_day_offset': 0, **kwargs})['id']


def test_agenda_return_travel_conflict_and_exact_boundary(clients):
    p = clients
    uid, sibling = [create_child(p, name) for name in ('Alex', 'Casey')]
    first = event(p, uid, 'Training', '09:00', '10:00')
    overlap = event(p, uid, 'Lesson', '10:15', '10:20')
    event(p, uid, 'Appointment', '10:30', '11:00')
    event(p, sibling, 'Sibling', '10:10', '10:40')
    day = db.today()
    params = {'first': day, 'last': day}
    query = {**params, 'child_id': uid}
    overlay = {**params, 'child_ids': f'{uid},{sibling}'}
    assert api(p, 'GET', '/api/planner/agenda', params=query)['conflicts'] == []
    api(p, 'PUT', f'/api/family/event-options/{first}', {'pickup_minutes': 30})
    expected = [[f'{first}:{day}', f'{overlap}:{day}']]
    with child('Alex') as kid:
        for actor in (p, kid):
            assert api(actor, 'GET', '/api/planner/agenda', params=query)['conflicts'] == expected
        api(kid, 'GET', OVERLAY, params=overlay, status=403)
    assert [row['conflicts'] for row in api(p, 'GET', OVERLAY, params=overlay)] == [expected, []]
    api(p, 'PUT', f'/api/family/event-options/{first}', {'pickup_minutes': 15})
    assert api(p, 'GET', '/api/planner/agenda', params=query)['conflicts'] == []


def test_conflict_limit_is_explicit_in_full_and_family_agenda(clients):
    p = clients
    uid = create_child(p, 'Alex')
    day = db.today()
    raw = planner.Event(child_id=uid, title='Fixture', repeat={'start': day},
                        start_time='10:00', end_time='11:00', end_day_offset=0).model_dump_json()
    with db.tx(True) as c:
        c.executemany('INSERT INTO events(child_id,data) VALUES(?,?)', [(uid, raw)] * 45)
    params = {'first': day, 'last': day, 'child_id': uid}
    initial = api(p, 'GET', '/api/planner/agenda', params=params)
    assert len(initial['conflicts']) == 990 and not initial.get('conflicts_limited')
    with db.tx(True) as c:
        c.execute('INSERT INTO events(child_id,data) VALUES(?,?)', (uid, raw))
    full = api(p, 'GET', '/api/planner/agenda', params=params)
    assert len(full['events']) == 46 and len(full['conflicts']) == 1000 and full['conflicts_limited']
    row, = api(p, 'GET', OVERLAY, params={'first': day, 'last': day, 'child_ids': uid})
    assert row['conflicts'] == full['conflicts'] and row['conflicts_limited']


def test_scoped_agenda_filters_before_aggregate_limit_and_revocation(clients, monkeypatch):
    p = clients
    uid, sibling = [create_child(p, name) for name in ('Alex', 'Casey')]
    a, b = [home(p, uid, name) for name in ('Granted', 'Private')]
    c = home(p, sibling, 'Sibling home')
    day = db.today()
    api(p, 'POST', '/api/planner/custody', {'child_id': uid, 'home_id': b, 'repeat': {'start': day}})
    event(p, uid, 'Common', '09:00', '10:00', material=['Private material'])
    event(p, uid, 'Private home', '11:00', '12:00', home_id=b)
    event(p, sibling, 'Sibling common', '11:00', '12:00')
    gid, scoped = guest(p, [{'child_id': uid, 'home_id': a}, {'child_id': sibling, 'home_id': c}])
    monkeypatch.setattr(family, 'SHARED_AGENDA_MAX_EVENTS', 2)
    params = {'first': day, 'last': day}
    with scoped:
        rows = api(scoped, 'GET', SHARED, params=params)
        assert {e['title'] for row in rows for e in row['events']} == {'Common', 'Sibling common'}
        assert all(set(e) == {'id', 'title', 'kind', 'start', 'end', 'day'} for row in rows for e in row['events'])
        event(p, sibling, 'Extra common', '13:00', '14:00')
        api(scoped, 'GET', SHARED, params=params, status=413)
        api(p, 'PUT', f'/api/family/coparents/{gid}/grants', {'grants': [{'child_id': uid, 'home_id': a}]})
        row, = api(scoped, 'GET', SHARED, params=params)
        assert [e['title'] for e in row['events']] == ['Common']
        api(p, 'DELETE', f'/api/family/coparents/{gid}')
        api(scoped, 'GET', SHARED, params=params, status=401)


def test_historical_custody_review_retains_original_and_current_windows(clients):
    p = clients
    uid = create_child(p, 'Alex')
    h = home(p, uid, 'Home A')
    start = str(date.fromisoformat(db.today()) - timedelta(days=400))
    rule = {'child_id': uid, 'home_id': h, 'repeat': {'start': start}}
    one = api(p, 'POST', CREATE, {'rule': rule})['reports']
    assert len(one) == 1 and one[0]['first'] == start
    assert any(segment['status'] == 'assigned' for segment in one[0]['segments'])
    rule['repeat']['frequency'] = 'daily'
    current = api(p, 'POST', CREATE, {'rule': rule})['reports']
    assert [report['first'] for report in current] == [start, db.today()]
    assert all(any(segment['status'] == 'assigned' for segment in report['segments']) for report in current)
    assert not snapshot(uid)[0]
