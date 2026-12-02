from datetime import date, timedelta
from fastapi.testclient import TestClient
from kidontrack import app as module, db
from test_app import clients, create_child, child, make_task

BASE = '/api/offline/v1'


def pair(parent, uid, monkeypatch):
    monkeypatch.setattr(module, 'SECURE', True)
    monkeypatch.setenv('MYROUTINE_ORIGIN', 'https://testserver')
    invitation = parent.post('/api/pairing', json={'user_id': uid})
    assert invitation.status_code == 200, invitation.text
    device = TestClient(module.app, base_url='https://testserver', headers={'X-KidOnTrack': '1'})
    result = device.post('/api/pairing/redeem', json={'token': invitation.json()['token']})
    assert result.status_code == 200, result.text
    return device


def window(device):
    response = device.post(BASE + '/window')
    assert response.status_code == 200, response.text
    return response.json()


def replay(device, token, op='offline-window-op-001'):
    response = device.post(BASE + '/replay', json={'ops': [{'id': op, 'grant': token}]})
    assert response.status_code == 200, response.text
    return response.json()[0]['status']


def test_window_is_scoped_bounded_and_device_bound(clients, monkeypatch):
    p = clients
    a = create_child(p, 'Alex')
    b = create_child(p, 'Casey')
    make_task(p, [a], title='Alex daily')
    make_task(p, [b], title='Private Casey daily')
    assert p.post(BASE + '/window').status_code == 403
    assert child('Alex').post(BASE + '/window').status_code == 403
    device = pair(p, a, monkeypatch)
    second = pair(p, a, monkeypatch)
    result = window(device)
    assert (date.fromisoformat(result['last']) - date.fromisoformat(result['first'])).days == 29
    assert len(result['tasks']) == 30
    assert {row['title'] for row in result['tasks']} == {'Alex daily'}
    token = result['tasks'][0]['grant']
    assert token
    assert replay(second, token) == 'conflict'
    assert replay(device, token, 'offline-window-op-002') == 'applied'
    assert replay(device, token, 'offline-window-op-002') == 'applied'
    device_id = device.get('/api/devices').json()
    current = next(d['device_id'] for d in device_id if d['current'])
    assert p.delete('/api/devices/' + current).status_code == 200
    assert device.post(BASE + '/window').status_code == 401


def test_future_completion_and_deferred_history(clients, monkeypatch):
    p = clients
    a = create_child(p, 'Alex')
    make_task(p, [a], title='Daily')
    device = pair(p, a, monkeypatch)
    result = window(device)
    tomorrow = str(date.fromisoformat(result['first']) + timedelta(days=1))
    row = next(item for item in result['tasks'] if item['day'] == tomorrow)
    assert replay(device, row['grant']) == 'not_due'
    later = str(date.fromisoformat(tomorrow) + timedelta(days=1))
    monkeypatch.setattr(db, 'today', lambda: later)
    assert replay(device, row['grant']) == 'applied'
    assert replay(device, row['grant']) == 'applied'
    with db.tx() as c:
        completed = c.execute('SELECT * FROM occurrences WHERE id=?', (row['id'],)).fetchone()
        assert completed['day'] == tomorrow and completed['completed_by'] == a
        assert c.execute("SELECT COUNT(*) FROM history_log WHERE entity_id=? AND action='offline:complete'",
                         (row['id'],)).fetchone()[0] == 1
    # The normal online history API stays read-only.
    assert device.put('/api/occurrences/' + str(row['id']), json={'completed': False}).status_code == 409


def test_changed_revision_rejected_and_pending_steps_read_only(clients, monkeypatch):
    p = clients
    a = create_child(p, 'Alex')
    tid, body = make_task(p, [a], title='Original')
    checklist, _ = make_task(p, [a], title='Checklist')
    assert p.put('/api/family/task-options/' + str(checklist), json={'steps': ['Pencil']}).status_code == 200
    device = pair(p, a, monkeypatch)
    result = window(device)
    row = next(item for item in result['tasks'] if item['title'] == 'Original')
    assert all(item['grant'] is None for item in result['tasks'] if item['title'] == 'Checklist')
    body['title'] = 'Changed'
    assert p.put('/api/tasks/' + str(tid), json=body).status_code == 200
    assert replay(device, row['grant']) == 'conflict'
    assert replay(device, row['grant'][:-1] + '!', 'offline-window-op-003') == 'conflict'
