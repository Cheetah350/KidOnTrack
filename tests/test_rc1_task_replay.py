"""Cross-participant changes must survive a round trip to the same visible state."""
import pytest
from kidontrack import db
from test_app import clients, create_child, child, make_task, items
from test_offline_window import pair, window
from test_spec_acceptance import home, rule


def current(device, title):
    return next(row for row in window(device)['tasks']
                if row['day'] == db.today() and row['title'] == title)


def submit(device, row, key):
    op = {'id': key, 'grant': row['grant']}
    response = device.post('/api/offline/v1/replay-safe-v1', json={'ops': [op]})
    assert response.status_code == 200
    return response.json()[0]['status']


@pytest.mark.parametrize('mode', ['shared', 'rotation'])
@pytest.mark.parametrize('cause', ['home', 'active'])
def test_other_participant_round_trip(clients, monkeypatch, mode, cause):
    parent = clients
    first = create_child(parent, 'Alex')
    second = create_child(parent, 'Casey')
    tid, _ = make_task(parent, [first, second], mode=mode, title='Team')
    make_task(parent, [first, second], title='Independent')
    if cause == 'home':
        hid = home(parent, first, 'A')
        assert parent.put(f'/api/planner/task-context/{tid}', json={
            'child_id': first, 'home_id': hid}).status_code == 200
    else:
        account = next(x for x in parent.get('/api/users').json() if x['id'] == first)
        assert parent.put(f'/api/users/{first}', json={**account, 'active': False}).status_code == 200
    device = pair(parent, second, monkeypatch)
    before = current(device, 'Team')
    independent = current(device, 'Independent')
    assert before['grant']
    if cause == 'home':
        rid = rule(parent, first, hid, {'start': db.today()}, '00:00', '00:00', 1)
    else:
        assert parent.put(f'/api/users/{first}', json=account).status_code == 200
    assert [x['id'] for x in next(o for o in items(parent) if o['id'] == before['id'])['members']] == (
        [first] if mode == 'rotation' else [first, second])
    if cause == 'home':
        assert parent.delete(f'/api/planner/custody/{rid}').status_code == 200
    else:
        assert parent.put(f'/api/users/{first}', json={**account, 'active': False}).status_code == 200
    after = current(device, 'Team')
    assert after['id'] == before['id']
    assert submit(device, before, 'prior-team-intent') == 'conflict'
    with db.tx() as c:
        assert c.execute('SELECT completed_by FROM occurrences WHERE id=?', (before['id'],)).fetchone()[0] is None
    assert submit(device, independent, 'unchanged-solo-intent') == 'applied'
    assert submit(device, after, 'fresh-team-intent') == 'applied'
    assert submit(device, before, 'prior-team-intent') == 'conflict'


def test_legacy_replay_preserves_shared_completion_owner(clients):
    parent = clients
    first = create_child(parent, 'Alex')
    second = create_child(parent, 'Casey')
    make_task(parent, [first, second], mode='shared')
    with child('Alex') as owner, child('Casey') as peer:
        oid = items(owner)[0]['id']
        assert owner.put(f'/api/occurrences/{oid}', json={'completed': True}).status_code == 200
        done = items(peer)[0]
        op = {'id': 'shared-completion-again', 'occurrence': oid, 'completed': True,
              'expected': done['completed_at'], 'expected_revision': done['revision']}
        for _ in range(2):
            response = peer.post('/api/family/offline/sync', json={'ops': [op]})
            assert response.status_code == 200
            assert response.json()[0]['status'] == 'conflict'
        with db.tx() as c:
            assert tuple(c.execute('SELECT completed_by,completed_at FROM occurrences WHERE id=?',
                                   (oid,)).fetchone()) == (first, done['completed_at'])
        assert peer.put(f'/api/occurrences/{oid}', json={'completed': False}).status_code == 403
        assert owner.put(f'/api/occurrences/{oid}', json={'completed': False}).status_code == 200
