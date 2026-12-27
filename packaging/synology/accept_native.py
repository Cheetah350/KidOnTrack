"""Exercise the unpacked SPK as an unprivileged user in a disposable Linux container."""
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile

BASE = Path('/spk')
TARGET = BASE / 'target'
HOST = 'family.example.invalid:8443'
ORIGIN = 'https://' + HOST
CONTROL = 'start-stop-status'


def request(path, status, data=None):
    conn = http.client.HTTPConnection('127.0.0.1', 8088, timeout=15)
    try:
        conn.request('GET' if data is None else 'POST', '/api/' + path,
                     None if data is None else json.dumps(data),
                     {'Host': HOST, 'Origin': ORIGIN, 'X-KidOnTrack': '1', 'Content-Type': 'application/json'})
        response = conn.getresponse()
        assert response.status == status, (path, response.status)
        if path == 'login':
            cookie = response.getheader('Set-Cookie', '').lower()
            assert 'secure' in cookie and 'httponly' in cookie
        return json.loads(response.read())
    finally:
        conn.close()


def exercise(var):
    code = secrets.token_hex(32)
    login = dict(username='camille', password=secrets.token_urlsafe(24))

    def run(hook, *args, expected=0):
        env = dict(SYNOPKG_PKGVAR=var, SYNOPKG_PKGDEST=str(TARGET))
        if hook in ('preinst', 'postinst'):
            env.update(wizard_origin=ORIGIN, wizard_code=code, wizard_repeat=code)
        status = subprocess.run([BASE / 'scripts' / hook, *args], env=env, timeout=60).returncode
        assert status == expected, (hook, args, status)

    run('preinst')
    run('postinst')
    run(CONTROL, 'status', expected=3)
    with socket.socket() as other:
        other.bind(('127.0.0.1', 8088))
        other.listen()
        run(CONTROL, 'start', expected=1)
    try:
        run(CONTROL, 'start')
        run(CONTROL, 'status')
        assert request('installation', 200) == {'available': True}
        body = dict(login, name='Camille', language='fr', code=code)
        assert request('installation', 201, body) == {'created': True}
        request('installation', 409, body)
        assert request('login', 200, login)['user']['role'] == 'parent'
        run(CONTROL, 'stop')
        run('preupgrade')
        run('postupgrade')
        run(CONTROL, 'start')
        assert request('installation', 200) == {'available': False}
        assert request('login', 200, login)['user']['role'] == 'parent'
    finally:
        run(CONTROL, 'stop')
    run(CONTROL, 'status', expected=3)


assert os.geteuid() != 0
assert json.loads((BASE / 'conf/privilege').read_text()) == {'defaults': {'run-as': 'package'}}
subprocess.run([TARGET / 'python', '-c', """
import kidontrack.app, pywebpush, sqlite3, ssl, zoneinfo
from pathlib import Path
for module in (kidontrack.app, pywebpush, sqlite3, ssl, zoneinfo):
    assert Path(module.__file__).is_relative_to('/spk/target/runtime')
for zone in ('UTC', 'Europe/Brussels'):
    zoneinfo.ZoneInfo(zone)
assert ssl.create_default_context().get_ca_certs()
for line in Path('/proc/self/maps').read_text().splitlines():
    if '.so' in line:
        assert '/spk/target/runtime/' in line, line
"""], check=True, env={}, timeout=30)
with tempfile.TemporaryDirectory() as var:
    exercise(var)
print('Unsigned SPK runtime and lifecycle passed on isolated Linux. DSM acceptance pending.')
