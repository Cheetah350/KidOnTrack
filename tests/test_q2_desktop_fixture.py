"""Exercise the shared fixture against actual HTTPS/SQLite without a native SDK."""
import ssl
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
        family.revoke(device_id)
        assert family.completed(True, operation['id']) == operation['id']
    family.offline()
