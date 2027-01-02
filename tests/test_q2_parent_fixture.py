"""Portable HTTPS and SQLite checks for the native parent qualification fixture."""
from http.cookiejar import CookieJar
from urllib.request import build_opener, HTTPSHandler, HTTPCookieProcessor, ProxyHandler
from urllib.error import HTTPError

import pytest
from kidontrack import app as module, db
from android_q2_associated import call
from q2_desktop_fixture import Family
from q2_parent_fixture import administrative_state, acknowledged, parent_invite, parent_online, switch_invite
from test_q2_https_lifecycle import trust_context


@pytest.fixture
def family(tmp_path, monkeypatch):
    data = tmp_path / 'data'
    monkeypatch.setattr(db, 'DATA', data)
    monkeypatch.setattr(db, 'DB', data / 'app.sqlite3')
    monkeypatch.setattr(module, 'SECURE', True)
    for key in ('MYROUTINE_DATA', 'MYROUTINE_SECURE_COOKIE', 'MYROUTINE_ORIGIN'):
        monkeypatch.setenv(key, '')
    monkeypatch.setattr(module, 'attempts', type(module.attempts)(module.attempts.default_factory))
    result = Family(tmp_path)
    with result.online():
        result.prepare()
    return result


def device(family):
    return build_opener(ProxyHandler({}), HTTPSHandler(context=trust_context(family.identity)), HTTPCookieProcessor(CookieJar()))


def delivery(client, family, role):
    w = call(client, family.origin, 'POST', '/api/offline/v1/' + ('parent-window' if role == 'parent' else 'window'))
    call(client, family.origin, 'POST', '/api/offline/v1/ack', {'delivery_nonce': w['delivery_nonce'], 'request_id': w['request_id']})
    return w


def test_parent_then_explicit_child_switch(family):
    client = device(family)
    unexpected = []
    before = administrative_state(family)
    with parent_online(family, unexpected):
        p = parent_invite(family)
        assert call(client, family.origin, 'POST', '/api/pairing/redeem', {'token': p['token']})['user']['id'] == p['uid']
        window = delivery(client, family, 'parent')
        assert window['role'] == 'parent' and len(window['tasks']) == 60
        assert {t['title'] for t in window['tasks']} == {'Q2 routine', 'Other private routine'}
        assert all(not t.get('grant') and not t.get('undo_grant') and not t.get('checklist_grant') for t in window['tasks'])
        parent_device = acknowledged(family, p['uid'])
        s = switch_invite(family)
        # A new pairing must not replace a live account or consume the invitation.
        with pytest.raises(HTTPError) as rejected:
            call(client, family.origin, 'POST', '/api/pairing/redeem', {'token': s['switch_token']})
        assert rejected.value.code == 409
        assert call(client, family.origin, 'GET', '/api/me')['user']['id'] == p['uid']
        call(client, family.origin, 'POST', '/api/logout')
        assert not any(d['device_id'] == parent_device for d in family.api('GET', '/api/devices'))
        assert call(client, family.origin, 'POST', '/api/pairing/redeem', {'token': s['switch_token']})['user']['id'] == s['switch_uid']
        window = delivery(client, family, 'child')
        assert window['role'] == 'child' and len(window['tasks']) == 30
        assert {t['title'] for t in window['tasks']} == {'Other private routine'}
        acknowledged(family, s['switch_uid'])
    assert administrative_state(family) == before
    assert not unexpected


def test_observer_rejects_even_failed_admin_attempt(family):
    unexpected = []
    with pytest.raises(AssertionError, match='Unexpected administrative or replay request'):
        with parent_online(family, unexpected):
            with pytest.raises(HTTPError) as rejected:
                call(device(family), family.origin, 'POST', '/api/routines', {'name': 'Q2 offline draft sentinel'})
            assert rejected.value.code == 401
    assert unexpected == [True]


def test_android_parent_orchestration_real_https(family, monkeypatch):
    """Only ADB/UI are doubles; all server mutations, grants and ACKs are real."""
    import android_q2_associated as harness
    import json
    client = device(family)
    actions = []
    fixture = {}
    def fake_adb(*args, input=None, **kw):
        assert args[0] == 'shell' and 'kot-q2-fixture.json' in args[1]
        fixture.update(json.loads(input))
    def fake_phase(name):
        actions.append(name)
        if name == 'parentAssociate':
            assert call(client, family.origin, 'POST', '/api/pairing/redeem', {'token': fixture['token']})['user']['id'] == fixture['uid']
            assert len(delivery(client, family, 'parent')['tasks']) == 60
            assert list(harness.phase_http)[-3:] == ['redeem=200', 'parent-window=200', 'ack=200']
        elif name == 'parentSwitch':
            call(client, family.origin, 'POST', '/api/logout')
            assert call(client, family.origin, 'POST', '/api/pairing/redeem', {'token': fixture['switch_token']})['user']['id'] == fixture['switch_uid']
            assert all(t['title'] == 'Other private routine' for t in delivery(client, family, 'child')['tasks'])
        elif name == 'parentReconnect':
            assert call(client, family.origin, 'GET', '/api/me')['user']['role'] == 'parent'
        else:
            family.offline()
    monkeypatch.setattr(harness, 'fresh_parent_profile', lambda: actions.append('reset'))
    monkeypatch.setattr(harness, 'network', lambda enabled: actions.append(enabled))
    monkeypatch.setattr(harness, 'adb', fake_adb)
    monkeypatch.setattr(harness, 'phase', fake_phase)
    harness.parent_lifecycle(family, 'synthetic CA')
    assert actions == ['reset', True, 'parentAssociate', False, 'parentOffline', 'parentPersist',
                       True, 'parentReconnect', 'parentSwitch', False, 'switchedOffline']


def test_ios_parent_controller_real_https(family):
    """The second simulator controller uses real TLS, DB, receipts and auth."""
    from ios_q2_associated import ParentController
    client = device(family)
    controller = ParentController(family)
    try:
        controller.start()
        controller.parent = parent_invite(family)
        controller.switch = switch_invite(family)
        p, s = controller.parent, controller.switch
        assert call(client, family.origin, 'POST', '/api/pairing/redeem', {'token': p['token']})['user']['id'] == p['uid']
        assert len(delivery(client, family, 'parent')['tasks']) == 60
        controller.transition('parentAssociated')
        controller.transition('parentOffline')
        controller.transition('parentPersist')
        controller.transition('parentReconnect')
        assert call(client, family.origin, 'GET', '/api/me')['user']['role'] == 'parent'
        call(client, family.origin, 'POST', '/api/logout')
        assert call(client, family.origin, 'POST', '/api/pairing/redeem', {'token': s['switch_token']})['user']['id'] == s['switch_uid']
        assert len(delivery(client, family, 'child')['tasks']) == 30
        controller.transition('parentSwitched')
        controller.transition('switchedOffline')
        controller.transition('parentFinished')
        assert controller.finished
    finally:
        controller.close()


def test_windows_legacy_migration_orchestration_real_https(family, monkeypatch, tmp_path):
    """Host orchestration and exact server replay; native actions are doubles here."""
    import json
    import windows_q2_migration as migration
    client = device(family)
    profile = tmp_path / 'profile'
    fixture = tmp_path / 'migration-fixture.json'
    signed, legacy = tmp_path / 'signed.dll', tmp_path / 'legacy.dll'
    calls = []
    op = 'synthetic-legacy-migration-op'
    grant = None
    def prepare():
        invite = family.api('POST', '/api/pairing', {'user_id': family.uid})
        return {'origin': family.origin, 'uid': family.uid, 'occurrence': family.oid, 'token': invite['token']}
    def phase(build, path, name):
        nonlocal grant
        assert path == fixture and build == (legacy if name.startswith('legacy') else signed)
        calls.append(name)
        if name == 'legacyAssociate':
            profile.mkdir()
            row = json.loads(path.read_text(encoding='utf-8'))
            call(client, family.origin, 'POST', '/api/pairing/redeem', {'token': row['token']})
            grant = delivery(client, family, 'child')['tasks'][0]['grant']
        elif name == 'legacyOffline':
            family.offline()
            (tmp_path / 'operation.json').write_text(json.dumps(op), encoding='utf-8')
        elif name == 'migrate':
            family.offline()
            assert not (profile / 'native-shell-v1').exists()
            (profile / 'native-shell-v1').write_bytes(b'\x01')
        elif name == 'persist':
            family.offline()
            assert (profile / 'native-shell-v1').read_bytes() == b'\x01'
        elif name == 'reconnect':
            assert call(client, family.origin, 'POST', '/api/offline/v1/replay-safe-v1',
                        {'ops': [{'id': op, 'grant': grant}]}) == [{'id': op, 'status': 'applied'}]
    monkeypatch.setattr(family, 'prepare', prepare)
    monkeypatch.setattr(migration, 'phase', phase)
    migration.exercise(family, fixture, profile, signed, legacy)
    assert calls == ['legacyAssociate', 'legacyOffline', 'migrate', 'persist', 'reconnect']
    family.completed(True, op)
