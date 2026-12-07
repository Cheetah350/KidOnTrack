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
