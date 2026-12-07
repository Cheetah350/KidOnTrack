"""Exercise the shared fixture against actual HTTPS/SQLite without a native SDK."""
import ssl
import threading
import time
import pytest
from urllib.error import HTTPError
from http.cookiejar import CookieJar
from urllib.request import build_opener, HTTPSHandler, HTTPCookieProcessor, ProxyHandler
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from kidontrack import db, app as module
from android_q2_associated import call
from q2_desktop_fixture import Family


def test_real_fixture_association_and_exact_receipt(tmp_path, monkeypatch):
    data = tmp_path / 'data'
    monkeypatch.setattr(db, 'DATA', data)
    monkeypatch.setattr(db, 'DB', data / 'app.sqlite3')
    monkeypatch.setattr(module, 'SECURE', True)
    monkeypatch.setenv('MYROUTINE_DATA', str(data))
    monkeypatch.setenv('MYROUTINE_SECURE_COOKIE', 'true')
    monkeypatch.setenv('MYROUTINE_ORIGIN', 'https://127.0.0.1')
    monkeypatch.setattr(module, 'attempts', type(module.attempts)(module.attempts.default_factory))
    family = Family(tmp_path)
    cert = x509.load_der_x509_certificate(Path(family.identity['trust']).read_bytes())
    trust = ssl.create_default_context(cadata=cert.public_bytes(serialization.Encoding.PEM).decode('ascii'))
    device = build_opener(ProxyHandler({}), HTTPSHandler(context=trust), HTTPCookieProcessor(CookieJar()))
    with family.online():
        f = family.prepare()
        assert call(device, family.origin, 'POST', '/api/pairing/redeem', {'token': f['token']})['user']['id'] == f['uid']
        w = call(device, family.origin, 'POST', '/api/offline/v1/window')
        assert len(w['tasks']) == 30 and {row['title'] for row in w['tasks']} == {'Q2 routine'}
        call(device, family.origin, 'POST', '/api/offline/v1/ack', {'delivery_nonce': w['delivery_nonce'], 'request_id': w['request_id']})
        device_id = family.associated_device()
        family.completed()
    family.offline()
    operation = {'id': 'desktop-q2-synthetic-op', 'grant': w['tasks'][0]['grant']}
    with family.online():
        assert call(device, family.origin, 'POST', '/api/offline/v1/replay-safe-v1', {'ops': [operation]}) == [{'id': operation['id'], 'status': 'applied'}]
        assert family.completed(True, operation['id']) == operation['id']
        # A repeated delivery must not produce another history row or receipt.
        retry = call(device, family.origin, 'POST', '/api/offline/v1/replay-safe-v1', {'ops': [operation]})
        assert len(retry) == 1 and retry[0]['id'] == operation['id']
        assert family.completed(True, operation['id']) == operation['id']
        result = []
        def refresh():
            try:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    status = call(device, family.origin, 'GET', '/api/offline/v1/status')
                    if status['request_id']:
                        break
                    time.sleep(0.05)
                else:
                    raise RuntimeError('No explicit sync request')
                fresh = call(device, family.origin, 'POST', '/api/offline/v1/window')
                assert fresh['request_id'] == status['request_id']
                row = next(t for t in fresh['tasks'] if t['id'] == f['occurrence'])
                assert row['completed_at'] and row['undo_grant']
                call(device, family.origin, 'POST', '/api/offline/v1/ack', {'delivery_nonce': fresh['delivery_nonce'], 'request_id': fresh['request_id']})
                result.append({'id': 'desktop-q2-pending-undo', 'grant': row['undo_grant']})
            except Exception as error:
                result.append(error)
        worker = threading.Thread(target=refresh, daemon=True)
        worker.start()
        try:
            family.refresh_acknowledged(device_id, timeout=10)
        finally:
            worker.join(15)
        assert not worker.is_alive() and len(result) == 1 and isinstance(result[0], dict)
        family.revoke(device_id)
        with pytest.raises(HTTPError) as rejected:
            call(device, family.origin, 'POST', '/api/offline/v1/replay-safe-v1', {'ops': result})
        assert rejected.value.code == 401
        assert family.completed(True, operation['id']) == operation['id']
    family.offline()


def test_refresh_does_not_accept_old_acknowledgement():
    family = Family.__new__(Family)
    family.uid = 1
    calls = []
    def api(method, path, body=None):
        calls.append((method, path))
        if method == 'POST':
            return {'requested': 1}
        return [{'device_id': 'synthetic', 'user_id': 1, 'paired': True, 'synced_at': 'old', 'sync_pending': True}]
    family.api = api
    with pytest.raises(RuntimeError, match='not acknowledged'):
        family.refresh_acknowledged('synthetic', timeout=0)
    assert calls == [('POST', '/api/offline/v1/request'), ('GET', '/api/devices')]
