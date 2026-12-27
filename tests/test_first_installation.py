"""One-time first parent on a disposable Linux/Synology profile."""
from concurrent.futures import ThreadPoolExecutor
import os
import secrets
import time

from fastapi.testclient import TestClient
import pytest

from kidontrack import app as mod, db, installation as first, local_https
from test_app import clients, create_child

SITE = 'https://family.home.arpa'


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB', tmp_path / 'myroutine.sqlite3')
    monkeypatch.setattr(db, 'DATA', tmp_path)
    monkeypatch.setenv('MYROUTINE_ORIGIN', SITE)
    monkeypatch.setattr(mod, 'SECURE', True)
    first._ATTEMPTS.clear()
    mod.attempts.clear()
    data = dict(name='Camille', username='camille', language='fr',
                password=secrets.token_urlsafe(24), code=secrets.token_hex(32))
    with TestClient(mod.app, base_url=SITE, headers={'X-KidOnTrack': '1', 'Origin': SITE}) as page:
        assert page.get('/api/installation').json() == {'available': False}
        first.marker().write_text(db.digest(data['code'])+'\n')
        first.marker().chmod(0o600)
        yield page, data
    first._ATTEMPTS.clear()


def test_single_parent_and_no_replay(fresh):
    page, data = fresh
    assert page.get('/api/installation').json() == {'available': True}
    response = page.post('/api/installation', json=data)
    assert response.status_code == 201 and response.json() == {'created': True}
    assert response.headers['cache-control'] == 'no-store'
    assert not first.marker().exists()
    assert page.get('/api/me').status_code == 401
    first.marker().write_text(db.digest(data['code'])+'\n')
    first.marker().chmod(0o600)
    assert not page.get('/api/installation').json()['available']
    assert page.post('/api/installation', json=data).status_code == 409
    with pytest.raises(ValueError):
        first.renew(secrets.token_hex(32))
    login = page.post('/api/login', json={k: data[k] for k in ('username', 'password')})
    assert login.status_code == 200 and login.json()['user']['role'] == 'parent'
    report = page.get('/api/maintenance')
    assert report.status_code == 200
    assert report.json()['pairing'] and report.json()['free_bytes'] > 0
    assert report.json()['paired'] == 0
    assert 'camille' not in report.text and str(db.DB.parent) not in report.text


def test_synchronized_signup_has_one_winner(fresh):
    page, data = fresh
    def submit(n):
        return page.post('/api/installation', json=dict(data, username='parent'+str(n))).status_code
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sorted(pool.map(submit, range(4))) == [201,409,409,409]
    with db.tx() as c:
        assert c.execute('SELECT count(*) FROM users').fetchone()[0] == 1


def test_first_parent_checks_and_budget(fresh, monkeypatch):
    page, data = fresh
    for headers in ({'Origin':'null'}, {'Origin':'https://elsewhere.test'}, {'Sec-Fetch-Site':'cross-site'},
                    {'X-KidOnTrack':'0'}):
        assert page.post('/api/installation', json=data, headers=headers).status_code == 403
    for item in (dict(data, role='child'), dict(data, password=data['code']),
                 dict(data, username='?'), dict(data, language='bad')):
        r=page.post('/api/installation',json=item)
        assert r.status_code == 422 and data['code'] not in r.text and data['password'] not in r.text
    monkeypatch.setattr(mod, 'SECURE', False)
    assert page.post('/api/installation', json=data).status_code == 403
    monkeypatch.setattr(mod, 'SECURE', True)
    for _ in range(8):
        assert page.post('/api/installation', json=dict(data,code=secrets.token_hex(32))).status_code == 403
    assert page.post('/api/installation',json=data).status_code == 429
    with db.tx() as c:
        assert not c.execute('SELECT 1 FROM users').fetchone()


def test_marker_protection_and_renewal(fresh):
    page, data = fresh
    marker=first.marker()
    marker.chmod(0o644)
    assert first.read_marker() is None
    marker.chmod(0o600)
    os.utime(marker, (time.time()-90000,)*2)
    assert page.post('/api/installation', json=data).status_code == 409
    code=secrets.token_hex(32)
    first.renew(code)
    assert first.read_marker() == db.digest(code)
    assert page.post('/api/installation', json=data).status_code == 403
    real=marker.rename(marker.with_suffix('.copy'))
    marker.symlink_to(real)
    assert not first.read_marker()
    assert page.post('/api/installation',json=dict(data,code=code)).status_code == 409


def test_maintenance_private(clients):
    create_child(clients,'Lou')
    with TestClient(mod.app, headers={'X-KidOnTrack':'1'}) as page:
        assert page.get('/api/maintenance').status_code == 401
        from test_app import child
        c=child('Lou')
        try:
            assert c.get('/api/maintenance').status_code == 403
        finally:
            c.close()


def test_managed_https_on_lan(fresh, monkeypatch):
    for origin in ('https://8.8.8.8:8443', SITE, 'http://10.0.0.1:8443','https://127.0.0.1:8443'):
        monkeypatch.setenv('MYROUTINE_ORIGIN',origin)
        with pytest.raises(ValueError):
            local_https.generate()
    monkeypatch.setenv('MYROUTINE_ORIGIN','https://192.168.10.8:8443')
    info=local_https.generate()
    assert set(info)=={'expires','sha256'}
    directory,der,_,issuer=local_https.identity()
    assert (directory/'trust.cer').read_bytes()==der
    assert info['sha256']==issuer.fingerprint(local_https.hashes.SHA256()).hex()
    with pytest.raises(ValueError):
        local_https.generate()
    monkeypatch.setenv('MYROUTINE_ORIGIN','https://192.168.10.9:8443')
    with pytest.raises(ValueError):
        local_https.identity()
