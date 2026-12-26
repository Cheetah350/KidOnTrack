"""A revocation committed during write admission must precede the task change."""
from contextlib import contextmanager
import pytest
from kidontrack import db
from test_app import clients, create_child, make_task, items
from test_offline_window import pair


PARENT_ACTIONS = ['create', 'edit', 'delete', 'steps', 'text', 'context', 'reorder']


@pytest.mark.parametrize('action', ['complete', 'step', 'personal', 'legacy', *PARENT_ACTIONS])
def test_session_revoked_while_waiting_for_task_write(clients, monkeypatch, action):
    parent = clients
    uid = create_child(parent, 'Alex')
    tid, form = make_task(parent, [uid])
    if action == 'step':
        assert parent.put(f'/api/family/task-options/{tid}', json={'steps': ['Water']}).status_code == 200
    actor = pair(parent, uid, monkeypatch)
    row = items(actor)[0]
    oid = row['id']
    original = db.tx
    revoked = False

    @contextmanager
    def admission(write=False, **kwargs):
        nonlocal revoked
        if write and not revoked:
            revoked = True
            with original(True) as other:
                role = 'parent' if action in PARENT_ACTIONS else 'child'
                assert other.execute('DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE role=?)',
                                     (role,)).rowcount == 1
        with original(write, **kwargs) as c:
            yield c

    monkeypatch.setattr(db, 'tx', admission)
    if action == 'complete':
        response = actor.put(f'/api/occurrences/{oid}', json={'completed': True})
    elif action == 'step':
        response = actor.put(f'/api/family/steps/{oid}', json={'step': 'Water', 'done': True})
    elif action == 'legacy':
        response = actor.post('/api/family/offline/sync', json={'ops': [{
            'id': 'revoked-session-op', 'occurrence': oid, 'completed': True, 'expected_revision': row['revision']}]})
    elif action == 'personal':
        response = actor.post('/api/personal', json={'title': 'Extra', 'day': db.today(),
                                                     'routine_id': form['routine_id']})
    elif action == 'create':
        response = parent.post('/api/tasks', json={**form, 'title': 'New'})
    elif action == 'steps':
        response = parent.put(f'/api/family/task-options/{tid}', json={'steps': ['Water']})
    elif action == 'text':
        path = f'/api/family/task-text/{tid}'
        response = parent.put(path+'/fr', json={'title': 'Tâche', 'revision': parent.get(path).json()['revision']})
    elif action == 'context':
        response = parent.put(f'/api/planner/task-context/{tid}', json={'child_id': uid})
    elif action == 'reorder':
        response = parent.put('/api/family/reorder', json={'ids': [tid]})
    elif action == 'edit':
        response = parent.put(f'/api/tasks/{tid}', json={**form, 'title': 'Edited'})
    else:
        response = parent.delete(f'/api/tasks/{tid}')
    assert revoked and response.status_code == 401
    with db.tx() as c:
        assert [tuple(x) for x in c.execute('SELECT title,active FROM tasks')] == [(form['title'], 1)]
        assert not c.execute('SELECT 1 FROM occurrences WHERE completed_at IS NOT NULL').fetchone()
        assert not c.execute('SELECT 1 FROM task_steps WHERE done=1').fetchone()
        assert not c.execute('SELECT 1 FROM sync_ops').fetchone()


def test_legacy_replay_wakes_peers_once(clients, monkeypatch):
    parent = clients
    uid = create_child(parent, 'Alex')
    make_task(parent, [uid])
    actor = pair(parent, uid, monkeypatch)
    peer = pair(parent, uid, monkeypatch)
    row = items(actor)[0]
    op = {'id': 'legacy-sync-peer', 'occurrence': row['id'], 'completed': True, 'expected_revision': row['revision']}
    def pending():
        return peer.get('/api/offline/v1/status').json()['request_id']
    before = pending()
    assert actor.post('/api/family/offline/sync', json={'ops': [op]}).json()[0]['status'] == 'applied'
    after = pending()
    assert after and before != after
    assert actor.post('/api/family/offline/sync', json={'ops': [op]}).json()[0]['status'] == 'applied'
    assert pending() == after
