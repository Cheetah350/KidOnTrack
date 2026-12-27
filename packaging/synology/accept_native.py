"""Exercise the unpacked SPK as an unprivileged user in a disposable Linux container."""
import base64
import http.client
import ssl
from urllib.parse import urlsplit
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


def request(path, status, data=None, *, cookie=None):
    if CONTEXT:
        url = urlsplit(ORIGIN)
        conn = http.client.HTTPSConnection(url.hostname, url.port, context=CONTEXT, timeout=15)
    else:
        conn = http.client.HTTPConnection('127.0.0.1', 8088, timeout=15)
    try:
        conn.request('GET' if data is None else 'POST', '/api/' + path,
                     None if data is None else json.dumps(data),
                     {'Host': urlsplit(ORIGIN).netloc, 'Origin': ORIGIN, 'Cookie': cookie or '', 'X-KidOnTrack': '1', 'Content-Type': 'application/json'})
        response = conn.getresponse()
        assert response.status == status, (path, response.status)
        if path == 'login':
            global SESSION
            SESSION = response.getheader('Set-Cookie').split(';')[0]
            cookie = response.getheader('Set-Cookie', '').lower()
            assert 'secure' in cookie and 'httponly' in cookie
        return json.loads(response.read())
    finally:
        conn.close()


def exercise(var, direct):
    global CONTEXT, ORIGIN
    CONTEXT = None
    share = Path(var) / 'KidOnTrack-Connect'
    share.mkdir()
    code = secrets.token_urlsafe(9)
    assert len(code) == 12
    login = dict(username='camille', password=secrets.token_urlsafe(24))

    def run(hook, *args, expected=0):
        env = dict(SYNOPKG_PKGDEST_VOL=var, SYNOPKG_PKGVAR=var, SYNOPKG_PKGDEST=str(TARGET))
        if hook in ('preinst', 'postinst'):
            env.update(wizard_code=code, wizard_repeat=code)
            if not direct:
                env.update(wizard_origin=ORIGIN)
        status = subprocess.run([BASE / 'scripts' / hook, *args], env=env, timeout=60).returncode
        assert status == expected, (hook, args, status)

    run('preinst')
    run('postinst')
    run(CONTROL, 'status', expected=3)
    address = ('127.0.0.1', 8088)
    if direct:
        ORIGIN = json.loads((Path(var) / 'family/active.json').read_text())['origin']
        url = urlsplit(ORIGIN)
        address = (url.hostname, url.port)
        assert 8443 <= url.port < 8453
        assert {file.name for file in share.iterdir()} == {'trust.cer', 'KidOnTrack.html'}
        der = (share / 'trust.cer').read_bytes()
        card = (share / 'KidOnTrack.html').read_text()
        assert code not in card and 'PRIVATE KEY' not in card
        assert 'KOT1|' + ORIGIN + '|' + base64.b64encode(der).decode() + '|</textarea>' in card
        CONTEXT = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        CONTEXT.load_verify_locations(cadata=der)
    with socket.socket() as other:
        other.bind(address)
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
        if direct:
            report = request('maintenance', 200, cookie=SESSION)
            assert report['pairing'] and report['tls_expires']
            invitation = request('pairing/self', 200, {'password': login['password']}, cookie=SESSION)
            assert invitation['qr'].startswith('data:image/svg+xml;base64,')
            pair = {'token': invitation['token'], 'device_name': 'Test'}
            request('pairing/redeem', 200, pair)
            request('pairing/redeem', 400, pair)
        run(CONTROL, 'stop')
        run('preupgrade')
        run('postupgrade')
        if direct:
            assert (share / 'trust.cer').read_bytes() == der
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
for direct in (False, True):
    with tempfile.TemporaryDirectory() as var:
        exercise(var, direct)
print('Unsigned SPK runtime and lifecycle passed on isolated Linux. DSM acceptance pending.')
