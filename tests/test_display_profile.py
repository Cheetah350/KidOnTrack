"""Presentation is an optional parent choice, independent of permissions and age data."""
from contextlib import closing, contextmanager
import secrets
import sqlite3

from fastapi.testclient import TestClient
import pytest

from kidontrack import app as module, db
from test_app import clients, create_child, make_task, items
from test_offline_window import BASE, pair, replay, window


def account(parent, uid):
    return next(row for row in parent.get('/api/users').json() if row['id'] == uid)


def test_parent_choice_survives_login_pairing_and_legacy_edits(clients, monkeypatch):
    parent = clients
    body = {'username': 'alex', 'name': 'Alex', 'display_profile': '5-7'}
    password = secrets.token_urlsafe(24)
    result = parent.post('/api/users', json={**body, 'password': password})
    assert result.status_code == 200
    user = result.json()
    assert user['display_profile'] == '5-7'
    uid = user['id']
    assert user == account(parent, uid)
    assert parent.get('/api/me').json()['user']['display_profile'] == 'default'
    with TestClient(module.app, headers={'X-KidOnTrack': '1'}) as actor:
        login = actor.post('/api/login', json={'username': 'alex', 'password': password})
        assert login.json()['user']['display_profile'] == '5-7'
        assert actor.get('/api/me').json()['user'] == user

    monkeypatch.setattr(module, 'SECURE', True)
    monkeypatch.setenv('MYROUTINE_ORIGIN', 'https://testserver')
    invitation = parent.post('/api/pairing', json={'user_id': uid})
    device = TestClient(module.app, base_url='https://testserver', headers={'X-KidOnTrack': '1'})
    paired = device.post('/api/pairing/redeem', json={'token': invitation.json()['token']})
    assert paired.json()['user'] == user
    route = f'/api/users/{uid}'
    for choice in ['8-11', '12-15', '16-18', 'default']:
        update = parent.put(route, json={**body, 'display_profile': choice})
        assert update.status_code == 200 and update.json()['display_profile'] == choice
        assert device.get(BASE+'/status').json()['request_id']
        assert device.get('/api/me').json()['user']['display_profile'] == choice
        assert window(device)['display_profile'] == choice
        assert device.get('/api/occurrences').json()['display_profile'] == choice
        legacy = parent.put(route, json={'name': 'Alex', 'username': 'alex', 'language': 'en'})
        assert legacy.json()['display_profile'] == choice
        assert account(parent, uid)['display_profile'] == choice
        with db.tx() as c:
            assert c.execute('SELECT display_profile FROM users WHERE id=?', (uid,)).fetchone()[0] == choice


def test_isolated_display_choice_does_not_change_permissions_or_pending_work(clients, monkeypatch):
    parent = clients
    uid = create_child(parent, 'Alex')
    other = parent.post('/api/users', json={
        'username': 'casey', 'name': 'Casey', 'display_profile': '16-18'}).json()['id']
    make_task(parent, [uid, other], mode='shared')
    first = pair(parent, uid, monkeypatch)
    second = pair(parent, other, monkeypatch)
    assert window(second)['display_profile'] == '16-18'
    before = window(first)
    assert before['display_profile'] == 'default'
    assert 'users' not in before
    assert all('display_profile' not in member for member in items(first)[0]['members'])
    row = before['tasks'][0]
    assert first.put('/api/family/options', json={
        'palette': 'ocean', 'sound': True, 'display_profile': '8-11'}).status_code == 200
    assert first.get('/api/me').json()['user']['display_profile'] == 'default'
    body = {**account(parent, uid), 'display_profile': '12-15'}
    assert first.put(f'/api/users/{uid}', json=body).status_code == 403
    assert second.put(f'/api/users/{uid}', json=body).status_code == 403
    assert first.get('/api/users').status_code == 403
    assert parent.put(f'/api/users/{uid}', json=body, headers={'X-MyRoutine': '0'}).status_code == 403
    with monkeypatch.context() as scoped:
        def unrelated_refresh(*args, **kwargs):
            pytest.fail('A display preference should not rematerialize tasks')
        scoped.setattr(db, 'sync_pending', unrelated_refresh)
        assert parent.put(f'/api/users/{uid}', json=body).status_code == 200
    after = window(first)
    assert after['display_profile'] == '12-15' and after['appearance']['palette'] == 'ocean'
    assert after['appearance']['sound']
    assert window(second)['display_profile'] == '16-18'
    assert first.get('/api/occurrences', params={'user_id': other}).json()['display_profile'] == '12-15'
    assert 'display_profile' not in parent.get('/api/occurrences').json()
    snapshot = parent.post(BASE+'/parent-window').json()
    assert {u['id']: u['display_profile'] for u in snapshot['users'] if u['role']=='child'} == {
        uid: '12-15', other: '16-18'}
    assert after['tasks'][0]['revision'] == row['revision']
    assert replay(first, row['grant'], 'layout-pending-task') == 'applied'
    assert items(first)[0]['completed_by'] == uid


def test_only_full_parent_may_select_a_valid_child_layout(clients):
    parent = clients
    uid = create_child(parent, 'Alex')
    body = account(parent, uid)
    path = f'/api/users/{uid}'
    for invalid in [None, '', '4-6', 'auto', 7, True, ['5-7'], '2020-03-01']:
        assert parent.put(path, json={**body, 'display_profile': invalid}).status_code == 422
    admin = parent.get('/api/me').json()['user']
    assert parent.put(f"/api/users/{admin['id']}", json={
        **admin, 'display_profile': '12-15'}).status_code == 422
    home = parent.post('/api/planner/homes', json={'child_id': uid, 'name': 'A'}).json()['id']
    assert parent.post('/api/family/coparents', json={
        'username': 'guest', 'name': 'Guest', 'password': 'guest-secret-123',
        'grants': [{'child_id': uid, 'home_id': home, 'can_edit': True}]}).status_code == 200
    with TestClient(module.app, headers={'X-KidOnTrack': '1'}) as guest:
        assert guest.post('/api/login', json={
            'username': 'guest', 'password': 'guest-secret-123'}).json()['user']['scoped']
        assert guest.put(path, json={**body, 'display_profile': '12-15'}).status_code == 403
        assert guest.get('/api/users').status_code == 403
    assert account(parent, uid) == body


def test_additive_existing_v21_and_backup(clients, tmp_path):
    parent = clients
    uid = create_child(parent, 'Alex')
    make_task(parent, [uid])
    oid = items(parent)[0]['id']
    assert parent.put(f'/api/occurrences/{oid}', json={'completed': True}).status_code == 200
    before = items(parent)
    with db.tx(True) as c:
        c.execute('ALTER TABLE users DROP COLUMN display_profile')
    db.init()
    assert account(parent, uid)['display_profile'] == 'default'
    assert parent.put(f'/api/users/{uid}', json={
        **account(parent, uid), 'display_profile': '8-11'}).status_code == 200
    db.init()
    assert items(parent) == before
    assert account(parent, uid)['display_profile'] == '8-11'
    with db.tx() as c:
        assert c.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
        assert c.execute('PRAGMA user_version').fetchone()[0] == 21
    backup = tmp_path / 'copy.sqlite3'
    backup.write_bytes(parent.post('/api/backup').content)
    with closing(sqlite3.connect(backup)) as c:
        assert c.execute('SELECT display_profile FROM users WHERE id=?', (uid,)).fetchone()[0] == '8-11'
        assert not c.execute('SELECT 1 FROM sessions').fetchone()


def test_session_revoked_before_account_write(clients, monkeypatch):
    parent = clients
    uid = create_child(parent, 'Alex')
    body = {**account(parent, uid), 'display_profile': '5-7'}
    original = db.tx

    @contextmanager
    def admission(write=False, **kwargs):
        if write:
            with original(True) as other:
                other.execute('DELETE FROM sessions')
        with original(write, **kwargs) as c:
            yield c

    monkeypatch.setattr(db, 'tx', admission)
    assert parent.put(f'/api/users/{uid}', json=body).status_code == 401
    with original() as c:
        assert c.execute('SELECT display_profile FROM users WHERE id=?', (uid,)).fetchone()[0] == 'default'


def test_offline_delivery_includes_profile_committed_during_admission(clients, monkeypatch):
    parent = clients
    uid = create_child(parent, 'Alex')
    actor = pair(parent, uid, monkeypatch)
    original = db.tx
    changed = False

    @contextmanager
    def admission(write=False, **kwargs):
        nonlocal changed
        if write and not changed:
            changed = True
            with original(True) as other:
                other.execute("UPDATE users SET display_profile='8-11' WHERE id=?", (uid,))
        with original(write, **kwargs) as c:
            yield c

    monkeypatch.setattr(db, 'tx', admission)
    assert window(actor)['display_profile'] == '8-11'
    assert changed
