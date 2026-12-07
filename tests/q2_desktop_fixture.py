"""Synthetic loopback HTTPS family shared by the Windows and iOS native tests."""
from contextlib import contextmanager
from http.cookiejar import CookieJar
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import time
from urllib.request import build_opener, HTTPCookieProcessor, HTTPSHandler, ProxyHandler

from android_q2_associated import server, trace_offline, call, assert_listener_stopped


class Family:
    def __init__(self, root):
        root = Path(root).resolve(strict=True)
        os.environ['MYROUTINE_DATA'] = str(root / 'data')
        os.environ['MYROUTINE_SECURE_COOKIE'] = 'true'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            self.port = sock.getsockname()[1]
        self.origin = f'https://127.0.0.1:{self.port}'
        os.environ['MYROUTINE_ORIGIN'] = self.origin
        from kidontrack import app as module, db
        from windows.local_tls import generate
        from cryptography import x509
        from cryptography.hazmat.primitives import serialization
        if db.DB.parent != root / 'data' or not module.SECURE:
            raise RuntimeError('Unsafe synthetic server configuration')
        self.db = db
        self.app = module.app
        self.identity = generate(root / 'issuer', self.origin, '127.0.0.1')
        cert = x509.load_der_x509_certificate(Path(self.identity['trust']).read_bytes())
        context = ssl.create_default_context(cadata=cert.public_bytes(serialization.Encoding.PEM).decode('ascii'))
        self.parent = build_opener(ProxyHandler({}), HTTPSHandler(context=context), HTTPCookieProcessor(CookieJar()))
        self.password = secrets.token_urlsafe(24)
        db.init()
        with db.tx(True) as c:
            c.execute('INSERT INTO users(username,name,role,password_hash,created_at) VALUES(?,?,?,?,?)',
                      ('q2-parent', 'Synthetic parent', 'parent', db.hash_password(self.password), db.now()))

    def api(self, method, path, body=None):
        return call(self.parent, self.origin, method, path, body)

    @contextmanager
    def online(self):
        with server(trace_offline(self.app), self.port, self.identity):
            yield
        self.offline()

    def offline(self):
        assert_listener_stopped(self.port)

    def prepare(self):
        self.api('POST', '/api/login', {'username': 'q2-parent', 'password': self.password})
        self.uid = self.api('POST', '/api/users', {'username': 'q2-child', 'name': 'Synthetic child', 'password_login': False, 'language': 'en'})['id']
        other = self.api('POST', '/api/users', {'username': 'q2-other', 'name': 'Other child', 'password_login': False, 'language': 'en'})['id']
        routine = self.api('GET', '/api/routines')[0]['id']
        for child, title in [(self.uid, 'Q2 routine'), (other, 'Other private routine')]:
            self.api('POST', '/api/tasks', {'routine_id': routine, 'title': title, 'start_date': self.db.today(), 'recurrence': 'daily', 'user_ids': [child]})
        items = self.api('GET', f'/api/occurrences?user_id={self.uid}')['items']
        assert len(items) == 1 and items[0]['title'] == 'Q2 routine'
        self.oid = items[0]['id']
        invite = self.api('POST', '/api/pairing', {'user_id': self.uid})
        assert invite['url'] == self.origin + '/#pair=' + invite['token']
        return {'origin': self.origin, 'token': invite['token'], 'uid': self.uid, 'occurrence': self.oid}

    def associated_device(self):
        rows = [d for d in self.api('GET', '/api/devices') if d['user_id'] == self.uid and d['paired']]
        assert len(rows) == 1 and rows[0]['synced_at'], 'No committed offline delivery acknowledged'
        return rows[0]['device_id']

    def completed(self, expected=False, op=None):
        """Verify exact one server receipt; never infer replay from a checked UI."""
        with self.db.tx() as c:
            row = c.execute('SELECT completed_by FROM occurrences WHERE id=?', (self.oid,)).fetchone()
            assert row['completed_by'] == (self.uid if expected else None)
            count = c.execute("SELECT COUNT(*) FROM history_log WHERE entity_id=? AND action='offline:complete'", (self.oid,)).fetchone()[0]
            assert count == int(expected)
            assert c.execute("SELECT COUNT(*) FROM history_log WHERE entity_id=? AND action='offline:undo'", (self.oid,)).fetchone()[0] == 0
            ops = [r['op_id'] for r in c.execute('SELECT op_id FROM sync_ops WHERE user_id=?', (self.uid,))]
            if expected:
                assert len(ops) == 1 and re.fullmatch(r'v1:[A-Za-z0-9_-]{16,128}', ops[0])
                if op is not None:
                    assert ops == ['v1:' + op]
                return ops[0][3:]
            assert not ops
            return None

    def refresh_acknowledged(self, device, timeout=70):
        """Require a new explicit server request to be acknowledged by the live client."""
        assert self.api('POST', '/api/offline/v1/request')['requested'] >= 1
        deadline = time.monotonic() + timeout
        while True:
            rows = [d for d in self.api('GET', '/api/devices') if d['device_id'] == device and d['user_id'] == self.uid and d['paired']]
            assert len(rows) == 1
            if rows[0]['synced_at'] and not rows[0]['sync_pending']:
                return
            if time.monotonic() >= deadline:
                raise RuntimeError('Refreshed child window not acknowledged')
            time.sleep(0.5)

    def revoke(self, device):
        self.api('DELETE', '/api/devices/' + device)
