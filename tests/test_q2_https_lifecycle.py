"""Q2 real TLS/TCP association, interruption, replay and issuer rotation.

Uses the actual app, SQLite and local certificate generator. No OS trust store
changes, TLS bypass, native WebView, external service or real family data.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import os
import secrets
import socket
import ssl
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from kidontrack import app as module, db
from windows.local_tls import generate

BASE = '/api/offline/v1'


def trust_context(identity):
    ca = x509.load_der_x509_certificate(Path(identity['trust']).read_bytes())
    return ssl.create_default_context(cadata=ca.public_bytes(serialization.Encoding.PEM).decode('ascii'))


def request(client, method, path, body=None, status=200, **kwargs):
    response = client.request(method, path, json=body, **kwargs)
    assert response.status_code == status, (method, path, response.status_code)
    return response


@contextmanager
def running_server(port, identity):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(('127.0.0.1', port))
        listener.listen()
        config = uvicorn.Config(module.app, host='127.0.0.1', port=port,
                                ssl_certfile=identity['certificate'], ssl_keyfile=identity['key'],
                                log_level='critical', access_log=False, ws='none', timeout_graceful_shutdown=5)
        server = uvicorn.Server(config)
        thread = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                assert thread.is_alive() and time.monotonic() < deadline, 'TLS fixture startup failed'
                time.sleep(0.02)
            yield
        finally:
            server.should_exit = True
            thread.join(10)
            assert not thread.is_alive(), 'TLS fixture shutdown failed'


def expired_identity(directory, now):
    """Independent valid issuer, deliberately expired localhost leaf."""
    directory.mkdir(mode=0o700)
    root_key = ec.generate_private_key(ec.SECP256R1())
    leaf_key = ec.generate_private_key(ec.SECP256R1())
    root_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Q2 synthetic issuer')])
    leaf_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'localhost')])

    def builder(subject, issuer, key, expiry):
        return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(days=3)).not_valid_after(expiry)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False))

    ca = (builder(root_name, root_name, root_key, now + timedelta(days=3))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
          .sign(root_key, hashes.SHA256()))
    leaf = (builder(leaf_name, root_name, leaf_key, now - timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(True, False, False, False, False, False, False, False, False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName('localhost')]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(root_key.public_key()), critical=False)
            .sign(root_key, hashes.SHA256()))
    paths = {k: directory / name for k, name in [('trust', 'ca.der'), ('certificate', 'leaf.pem'), ('key', 'leaf.key')]}
    paths['trust'].write_bytes(ca.public_bytes(serialization.Encoding.DER))
    paths['certificate'].write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
    # Synthetic key, temporary private directory and never part of a public artifact.
    fd = os.open(paths['key'], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(leaf_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return {k: str(v) for k, v in paths.items()}


def test_real_https_association_restart_revocation_and_rotation(tmp_path, monkeypatch):
    data = tmp_path / 'data'
    data.mkdir()
    monkeypatch.setattr(db, 'DATA', data)
    monkeypatch.setattr(db, 'DB', data / 'app.sqlite3')
    monkeypatch.setattr(module, 'SECURE', True)
    module.attempts.clear()
    db.init()
    password = secrets.token_urlsafe(24)
    with db.tx(True) as c:
        c.execute('INSERT INTO users(username,name,role,password_hash,created_at) VALUES(?,?,?,?,?)',
                  ('q2-parent', 'Synthetic parent', 'parent', db.hash_password(password), db.now()))
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    origin = f'https://localhost:{port}'
    monkeypatch.setenv('MYROUTINE_ORIGIN', origin)
    original = generate(tmp_path / 'original', origin, '127.0.0.1')
    rotated = generate(tmp_path / 'rotated', origin, '127.0.0.1')
    expired = expired_identity(tmp_path / 'expired', datetime.now(timezone.utc))
    first_trust, new_trust = trust_context(original), trust_context(rotated)

    def client(trust, **kwargs):
        return httpx.Client(base_url=origin, verify=trust, trust_env=False, timeout=5,
                            headers={'X-KidOnTrack': '1', 'Origin': origin}, **kwargs)

    with client(first_trust) as parent, client(first_trust) as child:
        with running_server(port, original):
            # Both negative handshakes must fail without any HTTP response.
            with client(new_trust) as wrong:
                with pytest.raises(httpx.ConnectError, match='CERTIFICATE_VERIFY_FAILED'):
                    wrong.get('/api/health')
            with pytest.raises(httpx.ConnectError, match='CERTIFICATE_VERIFY_FAILED'):
                child.get(f'https://127.0.0.1:{port}/api/health')
            request(parent, 'POST', '/api/login', {'username': 'q2-parent', 'password': password})
            uid = request(parent, 'POST', '/api/users', {'username': 'q2-child', 'name': 'Synthetic child',
                                                        'password_login': False}).json()['id']
            routine = request(parent, 'GET', '/api/routines').json()[0]['id']
            request(parent, 'POST', '/api/tasks', {'routine_id': routine, 'title': 'Q2 fixture task',
                                                  'start_date': db.today(), 'user_ids': [uid]})
            invite = request(parent, 'POST', '/api/pairing', {'user_id': uid}).json()
            assert invite['url'] == origin + '/#pair=' + invite['token']
            response = request(child, 'POST', '/api/pairing/redeem', {'token': invite['token']})
            assert response.json()['user']['id'] == uid
            cookie = response.headers['set-cookie'].lower()
            assert all(flag in cookie for flag in ('secure', 'httponly', 'samesite=strict'))
            with client(first_trust) as reuse:
                request(reuse, 'POST', '/api/pairing/redeem', {'token': invite['token']}, status=400)
            request(child, 'POST', BASE + '/window', status=403, headers={'Origin': 'https://other.invalid'})
            snapshot = request(child, 'POST', BASE + '/window').json()
            op = {'id': 'q2-https-interruption-001', 'grant': snapshot['tasks'][0]['grant']}
            assert op['grant']
            device = next(row['device_id'] for row in request(child, 'GET', '/api/devices').json() if row['current'])
        # Actual TCP listener stopped. No queued operation reaches the server.
        with pytest.raises(httpx.ConnectError):
            child.get('/api/me')
        with running_server(port, original):
            receipt = request(child, 'POST', BASE + '/replay-safe-v1', {'ops': [op]}).json()
            assert receipt == [{'id': op['id'], 'status': 'applied'}]
            assert request(child, 'POST', BASE + '/replay-safe-v1', {'ops': [op]}).json() == receipt
            row = snapshot['tasks'][0]
            assert request(child, 'POST', BASE + '/window').json()['tasks'][0]['id'] == row['id']
            with db.tx() as c:
                assert c.execute("SELECT COUNT(*) FROM history_log WHERE entity_id=? AND action='offline:complete'", (row['id'],)).fetchone()[0] == 1
        with running_server(port, expired):
            with client(trust_context(expired)) as invalid:
                with pytest.raises(httpx.ConnectError, match='certificate has expired'):
                    invalid.get('/api/health')
        with running_server(port, rotated):
            with pytest.raises(httpx.ConnectError, match='CERTIFICATE_VERIFY_FAILED'):
                child.get('/api/me')
            # Only an explicitly replaced trust context enables the same origin.
            with client(new_trust, cookies=parent.cookies) as reauthorized_parent, \
                    client(new_trust, cookies=child.cookies) as reauthorized_child:
                assert request(reauthorized_child, 'GET', '/api/me').json()['user']['id'] == uid
                request(reauthorized_parent, 'DELETE', '/api/devices/' + device)
                request(reauthorized_child, 'GET', '/api/me', status=401)
                request(reauthorized_child, 'POST', BASE + '/replay-safe-v1', {'ops': [op]}, status=401)
