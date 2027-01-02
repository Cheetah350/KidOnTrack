"""Hosted emulator only: real child association, offline restart, replay, revocation.

Only synthetic data and a signed debug APK. No production trust or session injection.
"""
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import build_opener, HTTPCookieProcessor, HTTPSHandler, ProxyHandler, Request

from android_q2_dns import HOST
from check_android_instrumentation import failure_summary, verify

NAMESPACE = 'org.kidontrack.app'
APP = NAMESPACE + '.setup7'
RUNNER = APP + '.test/androidx.test.runner.AndroidJUnitRunner'
CLASS = NAMESPACE + '.NativeAssociatedDeviceTest#testLifecyclePhase'


def require_runner(env):
    if env.get('GITHUB_ACTIONS') != 'true' or env.get('ANDROID_SERIAL') != 'emulator-5554' or not env.get('RUNNER_TEMP'):
        raise RuntimeError('Disposable hosted Android emulator required')


def adb(*args, input=None, timeout=20, check=True):
    return subprocess.run(['adb', *args], input=input, text=True, capture_output=True,
                          timeout=timeout, check=check)


def force_stop():
    adb('shell', 'am', 'force-stop', APP)
    probe = adb('shell', 'pidof', APP, check=False)
    if probe.returncode != 1 or probe.stdout.strip() or probe.stderr.strip():
        raise RuntimeError('Application process still present or stop not attested')


def phase(name):
    force_stop()
    phase_http.clear()
    result = adb('shell', 'am', 'instrument', '-w', '-r', '-e', 'kotSynthetic', '1',
                 '-e', 'kotPhase', name, '-e', 'class', CLASS, RUNNER, timeout=300 if name in ('associate', 'rotate', 'rejectHostname', 'rejectExpired', 'parentAssociate') else 150, check=False)
    # Report fixed stage names and line numbers. Never print raw device output.
    try:
        if result.returncode:
            raise RuntimeError('Instrumentation command failed')
        verify(result.stdout, 1)
    except RuntimeError:
        stage = name if re.fullmatch('[a-zA-Z]{1,24}', name) else 'unknown'
        flags = ('originStored', 'recordStored', 'pinStored', 'associated', 'locked',
                 'stored', 'fresh', 'onlyFixtureTitle', 'online', 'hidden', 'probeFailed',
                 'pairVisible', 'pairError', 'pairBusy', 'loginVisible')
        output = result.stdout.replace(chr(92) + '"', '"')
        bits = [key + '=' + value for key in flags for value in ('true', 'false')
                if key + '=' + value in output or '"' + key + '":' + value in output]
        print('::error::Android ' + stage + ' / ' + failure_summary(output) + ' / ' + ','.join(bits) +
              ' / HTTP ' + ','.join(phase_http.copy()), flush=True)
        raise
    print('Android associated phase:', name, 'passed', flush=True)
    force_stop()


SHELL = 'no_backup/verified-shell'
GENERATION = re.compile(r'[a-f0-9]{64}-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}')
CORRUPT_WORKER = 'synthetic-q2-corrupt-worker'


def shell_generation():
    marker = adb('shell', 'run-as', APP, 'cat', SHELL + '/active').stdout
    if not marker.endswith('\n') or not GENERATION.fullmatch(marker[:-1]):
        raise RuntimeError('Invalid native shell generation marker')
    return marker[:-1]


def worker_digest(generation, root=SHELL):
    if not GENERATION.fullmatch(generation) or root not in (SHELL, SHELL + '-q2-evicted'):
        raise ValueError('Invalid synthetic generation path')
    path = root + '/' + generation + '/worker.js'
    result = adb('shell', 'run-as', APP, 'sha256sum', path).stdout.strip()
    match = re.fullmatch(r'([a-f0-9]{64})\s+' + re.escape(path), result)
    if not match:
        raise RuntimeError('Cannot attest native worker digest')
    return match[1]


def recover_shell():
    """Faults only in the independently verified executable store, never the profile."""
    import hashlib
    force_stop()
    first = shell_generation()
    digest = worker_digest(first)
    adb('shell', 'run-as', APP, 'rm', SHELL + '/active')
    phase('persistMarker')
    assert shell_generation() == first and worker_digest(first) == digest
    path = SHELL + '/' + first + '/worker.js'
    adb('shell', f"run-as {APP} sh -c 'cat > {path}'", input=CORRUPT_WORKER)
    damaged = hashlib.sha256(CORRUPT_WORKER.encode()).hexdigest()
    assert worker_digest(first) == damaged
    phase('persistCorrupt')
    repaired = shell_generation()
    assert repaired != first and repaired[:64] == first[:64]
    assert worker_digest(repaired) == digest and worker_digest(first) == damaged
    # Move the executable store out of the selected path; do not erase it or
    # any WebView data. Recovery must work with zero reachable shell bytes.
    parked = SHELL + '-q2-evicted'
    probe = adb('shell', 'run-as', APP, 'test', '!', '-e', parked, check=False)
    if probe.returncode != 0:
        raise RuntimeError('Unexpected prior synthetic eviction')
    adb('shell', 'run-as', APP, 'mv', SHELL, parked)
    phase('persistEvicted')
    restored = shell_generation()
    assert restored not in (first, repaired) and restored[:64] == first[:64]
    assert worker_digest(restored) == digest
    assert worker_digest(first, parked) == damaged and worker_digest(repaired, parked) == digest
    print('Android associated shell recovery: marker, corruption and total executable eviction passed', flush=True)


def network(enabled):
    state = 'enable' if enabled else 'disable'
    adb('shell', 'cmd', 'connectivity', 'airplane-mode', 'disable' if enabled else 'enable')
    adb('shell', 'svc', 'wifi', state)
    adb('shell', 'svc', 'data', state)
    expected = '0' if enabled else '1'
    if adb('shell', 'settings', 'get', 'global', 'airplane_mode_on').stdout.strip() != expected:
        raise RuntimeError('Airplane mode state not confirmed')


# Log only fixed route names, statuses and structural metadata from the
# disposable synthetic fixture. Never print headers, cookies, tokens, grants,
# query strings, family names or raw response bodies.
TRACE_ROUTES = {('GET', '/api/health'), ('GET', '/api/me'), ('POST', '/api/pairing/redeem'),
                ('POST', '/api/logout'), ('POST', '/api/offline/v1/parent-window'),
                ('GET', '/api/planner/agenda'), ('GET', '/api/occurrences'), ('GET', '/api/offline/v1/status'),
                ('POST', '/api/offline/v1/window'), ('POST', '/api/offline/v1/ack'),
                ('POST', '/api/offline/v1/replay-safe-v1')}
TRACE_LIMIT = 2_000_000
# Only fixed route names and numeric status codes. Never expose a URL, query,
# headers or response data via Actions annotations.
phase_http = deque(maxlen=12)


def trace_offline(app):
    async def traced(scope, receive, send):
        route = (scope.get('method'), scope.get('path'))
        if scope['type'] != 'http' or route not in TRACE_ROUTES:
            return await app(scope, receive, send)
        status = None
        body = bytearray()
        oversized = False
        complete = False

        async def observe(message):
            nonlocal status, oversized, complete
            await send(message)
            if message['type'] == 'http.response.start':
                status = message['status']
            elif message['type'] == 'http.response.body':
                if route == ('POST', '/api/offline/v1/window') and status == 200 and not oversized:
                    chunk = message.get('body', b'')
                    if len(body) + len(chunk) <= TRACE_LIMIT:
                        body.extend(chunk)
                    else:
                        oversized = True
                        body.clear()
                complete = not message.get('more_body', False)
        try:
            await app(scope, receive, observe)
        finally:
            if type(status) is int and 100 <= status <= 599:
                phase_http.append(route[1].rsplit('/', 1)[-1] + '=' + str(status))
            summary = {'status': status, 'complete': complete}
            if route == ('POST', '/api/offline/v1/window') and status == 200 and complete:
                try:
                    if oversized:
                        raise ValueError()
                    window = json.loads(body)
                    tasks = window['tasks']
                    summary.update(task_count=len(tasks), only_fixture_title=all(t['title'] == 'Q2 routine' for t in tasks),
                                   child_role=window['role'] == 'child', safe_contract=window['replay_contract'] == 'safe-v1',
                                   issued_ms=int(datetime.fromisoformat(window['issued_at']).timestamp()*1000),
                                   expires_ms=int(datetime.fromisoformat(window['expires_at']).timestamp()*1000))
                except (ValueError, KeyError, TypeError, OverflowError):
                    summary['invalid_window_summary'] = True
            print('Q2 HTTP', *route, json.dumps(summary, sort_keys=True), flush=True)
    return traced


@contextmanager
def server(app, port, identity):
    import uvicorn
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(('127.0.0.1', port))
        listener.listen()
        config = uvicorn.Config(app, host='127.0.0.1', port=port,
                                ssl_certfile=identity['certificate'], ssl_keyfile=identity['key'],
                                log_level='critical', access_log=False, ws='none', timeout_graceful_shutdown=5)
        runtime = uvicorn.Server(config)
        thread = threading.Thread(target=lambda: runtime.run(sockets=[listener]), daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 15
            while not runtime.started:
                if not thread.is_alive() or time.monotonic() >= deadline:
                    raise RuntimeError('Synthetic HTTPS startup failed')
                time.sleep(0.05)
            yield
        finally:
            runtime.should_exit = True
            thread.join(10)
            if thread.is_alive():
                raise RuntimeError('Synthetic HTTPS shutdown failed')


@contextmanager
def host_dns():
    # Only the parent fixture process resolves this exact name differently.
    # TLS still validates the original DNS hostname against the real leaf.
    original = socket.getaddrinfo
    def resolve(host, *args, **kwargs):
        return original('127.0.0.1' if host == HOST else host, *args, **kwargs)
    socket.getaddrinfo = resolve
    try:
        yield
    finally:
        socket.getaddrinfo = original


def call(client, origin, method, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    headers = {'X-KidOnTrack': '1', 'Origin': origin}
    if data is not None:
        headers['Content-Type'] = 'application/json'
    with client.open(Request(origin + path, data=data, method=method, headers=headers), timeout=10) as response:
        return json.load(response)


def assert_listener_stopped(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(2)
        if probe.connect_ex(('127.0.0.1', port)) == 0:
            raise RuntimeError('Offline phase still has a listening server')


def require_emulator():
    require_runner(os.environ)
    if not any(adb('shell', 'getprop', prop).stdout.strip() == '1' for prop in ('ro.kernel.qemu', 'ro.boot.qemu')):
        raise RuntimeError('Refusing non-emulated Android device')


def fresh_parent_profile():
    # The complete revoked-child scenario has already finished. Only this
    # disposable emulator is reset; this is fixture isolation, not migration.
    require_emulator()
    if os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted' or os.environ.get('RUNNER_OS') != 'Linux':
        raise RuntimeError('Hosted Linux runner required for synthetic profile reset')
    force_stop()
    result = adb('shell', 'pm', 'clear', APP, timeout=30)
    if result.stdout.strip() != 'Success':
        raise RuntimeError('Synthetic Android profile reset not confirmed')
    force_stop()


def parent_lifecycle(family, pem):
    from q2_parent_fixture import administrative_state, acknowledged, parent_invite, parent_online, switch_invite
    fresh_parent_profile()
    unexpected = []
    baseline = administrative_state(family)
    def fixture(values):
        adb('shell', f"run-as {APP} sh -c 'mkdir -p files && cat > files/kot-q2-fixture.json'", input=json.dumps(values))
    network(True)
    with parent_online(family, unexpected):
        parent = parent_invite(family)
        parent.update(invitation=family.origin + '/#pair=' + parent['token'], pin=family.identity['sha256'], pem=pem)
        fixture(parent)
        phase('parentAssociate')
        device = acknowledged(family, parent['uid'])
    network(False)
    phase('parentOffline')
    phase('parentPersist')
    network(True)
    with parent_online(family, unexpected):
        phase('parentReconnect')
        switch = switch_invite(family)
        fixture({**parent, **switch})
        phase('parentSwitch')
        assert not any(d['device_id'] == device for d in family.api('GET', '/api/devices'))
        acknowledged(family, switch['switch_uid'])
    network(False)
    phase('switchedOffline')
    assert administrative_state(family) == baseline and not unexpected
    print('Android parent lifecycle: six phases passed, read-only cold start, no administrative draft or replay, explicit logout and isolated child switch', flush=True)


def run():
    require_emulator()
    with tempfile.TemporaryDirectory(prefix='kot-q2-', dir=os.environ['RUNNER_TEMP']) as scratch, host_dns():
        root = Path(scratch)
        os.environ['MYROUTINE_DATA'] = str(root / 'data')
        os.environ['MYROUTINE_SECURE_COOKIE'] = 'true'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        origin = f'https://{HOST}:{port}'
        os.environ['MYROUTINE_ORIGIN'] = origin
        from kidontrack import app as module, db
        from windows.local_tls import generate
        from cryptography import x509
        from cryptography.hazmat.primitives import serialization
        if db.DB.parent != root / 'data' or not module.SECURE:
            raise RuntimeError('Unsafe synthetic server configuration')
        identity = generate(root / 'issuer', origin, '127.0.0.1')
        wrong = generate(root / 'other', origin, '127.0.0.1')
        hostname = generate(root / 'hostname', f'https://other.home.arpa:{port}', '127.0.0.1')
        from q2_tls_identity import expired_identity
        expired = expired_identity(root / 'expired', datetime.now(timezone.utc), HOST)
        def pem(cert):
            return x509.load_der_x509_certificate(Path(cert['trust']).read_bytes()).public_bytes(serialization.Encoding.PEM).decode('ascii')
        context = ssl.create_default_context(cadata=pem(identity))
        jar = CookieJar()
        parent = build_opener(ProxyHandler({}), HTTPSHandler(context=context), HTTPCookieProcessor(jar))
        password = secrets.token_urlsafe(24)
        db.init()
        with db.tx(True) as c:
            c.execute('INSERT INTO users(username,name,role,password_hash,created_at) VALUES(?,?,?,?,?)',
                      ('q2-parent', 'Synthetic parent', 'parent', db.hash_password(password), db.now()))
        def api(method, path, body=None):
            return call(parent, origin, method, path, body)
        def completed(uid, oid, op=None):
            with db.tx() as c:
                row = c.execute('SELECT completed_by FROM occurrences WHERE id=?', (oid,)).fetchone()
                assert row['completed_by'] == (uid if op else None)
                count = c.execute("SELECT COUNT(*) FROM history_log WHERE entity_id=? AND action='offline:complete'", (oid,)).fetchone()[0]
                assert count == int(op is not None)
                assert c.execute("SELECT COUNT(*) FROM history_log WHERE entity_id=? AND action='offline:undo'", (oid,)).fetchone()[0] == 0
                assert c.execute('SELECT COUNT(*) FROM sync_ops WHERE user_id=?', (uid,)).fetchone()[0] == int(op is not None)
                if op:
                    assert c.execute('SELECT COUNT(*) FROM sync_ops WHERE user_id=? AND op_id=?', (uid, 'v1:' + op)).fetchone()[0] == 1
        try:
            adb('shell', 'settings', 'put', 'global', 'private_dns_mode', 'off')
            with server(trace_offline(module.app), port, identity):
                api('POST', '/api/login', {'username': 'q2-parent', 'password': password})
                uid = api('POST', '/api/users', {'username': 'q2-child', 'name': 'Synthetic child', 'password_login': False})['id']
                other = api('POST', '/api/users', {'username': 'q2-other', 'name': 'Other child', 'password_login': False})['id']
                routine = api('GET', '/api/routines')[0]['id']
                for child, title in [(uid, 'Q2 routine'), (other, 'Other private routine')]:
                    api('POST', '/api/tasks', {'routine_id': routine, 'title': title, 'start_date': db.today(), 'recurrence': 'daily', 'user_ids': [child]})
                items = api('GET', f'/api/occurrences?user_id={uid}')['items']
                assert len(items) == 1 and items[0]['title'] == 'Q2 routine'
                oid = items[0]['id']
                invite = api('POST', '/api/pairing', {'user_id': uid})
                payload = json.dumps({'origin': origin, 'invitation': invite['url'], 'token': invite['token'],
                                      'pin': identity['sha256'], 'pem': pem(identity), 'otherPin': wrong['sha256'],
                                      'otherPem': pem(wrong), 'hostnamePin': hostname['sha256'], 'hostnamePem': pem(hostname),
                                      'expiredPin': expired['sha256'], 'expiredPem': pem(expired), 'uid': uid, 'occurrence': oid})
                adb('shell', f"run-as {APP} sh -c 'mkdir -p files && cat > files/kot-q2-fixture.json'", input=payload)
                phase('associate')
                device = [d for d in api('GET', '/api/devices') if d['user_id'] == uid and d['paired']]
                assert len(device) == 1
                completed(uid, oid)
            assert_listener_stopped(port)
            network(False)
            phase('offline')
            completed(uid, oid)
            phase('persist')
            completed(uid, oid)
            recover_shell()
            completed(uid, oid)
            op = json.loads(adb('shell', 'run-as', APP, 'cat', 'files/kot-q2-operation.json').stdout)
            assert re.fullmatch(r'[A-Za-z0-9_-]{16,128}', op)
            network(True)
            # A matching pin is necessary but not sufficient. Each failure
            # must leave the pending completion and old trust intact and must
            # reach no HTTP handler, even with the rejected listener alive.
            for bad, name in ((hostname, 'rejectHostname'), (expired, 'rejectExpired'), (wrong, 'rejectRotated')):
                observed = []
                async def rejected_app(scope, receive, send):
                    if scope['type'] == 'http':
                        observed.append(True)
                    await module.app(scope, receive, send)
                with server(rejected_app, port, bad):
                    phase(name)
                    assert not observed, 'Rejected TLS identity reached HTTP'
                    completed(uid, oid)
                assert_listener_stopped(port)
            with server(trace_offline(module.app), port, wrong):
                phase('rotate')
                # Force-stop between phases also verifies persisted new trust.
                phase('reconnect')
                completed(uid, oid, op)
            assert_listener_stopped(port)
            network(False)
            phase('pendingUndo')
            phase('persistUndo')
            completed(uid, oid, op)
            # The parent also needs explicit new trust, not a bypass. Preserve
            # its original cookie jar and verify the same associated session.
            parent = build_opener(ProxyHandler({}), HTTPSHandler(context=ssl.create_default_context(cadata=pem(wrong))), HTTPCookieProcessor(jar))
            with server(trace_offline(module.app), port, wrong):
                api('DELETE', '/api/devices/' + device[0]['device_id'])
                network(True)
                phase('revoked')
                completed(uid, oid, op)
            assert_listener_stopped(port)
            network(False)
            phase('revokedOffline')
            completed(uid, oid, op)
            # Start a separate synthetic parent profile after all original
            # child receipts, including the revoked pending undo, were proven.
            from types import SimpleNamespace
            family = SimpleNamespace(app=module.app, db=db, port=port, identity=wrong,
                                     origin=origin, password=password, uid=uid, oid=oid, api=api,
                                     offline=lambda: assert_listener_stopped(port))
            parent_lifecycle(family, pem(wrong))
            completed(uid, oid, op)
            # A second clean child enrollment, with the rotated valid CA and
            # fresh account/task/invitation. Never retry a failed first phase.
            fresh_parent_profile()
            network(True)
            with server(trace_offline(module.app), port, wrong):
                second_uid = api('POST', '/api/users', {'username': 'q2-fresh-child', 'name': 'Second synthetic child', 'password_login': False})['id']
                api('POST', '/api/tasks', {'routine_id': routine, 'title': 'Q2 routine', 'start_date': db.today(), 'recurrence': 'daily', 'user_ids': [second_uid]})
                second_items = api('GET', f'/api/occurrences?user_id={second_uid}')['items']
                assert len(second_items)==1 and second_items[0]['title']=='Q2 routine'
                second_oid=second_items[0]['id']
                second_invite=api('POST', '/api/pairing', {'user_id': second_uid})
                second_payload=json.loads(payload)
                second_payload.update(invitation=second_invite['url'], token=second_invite['token'], uid=second_uid,
                                      occurrence=second_oid, pin=wrong['sha256'], pem=pem(wrong), otherPin=identity['sha256'], otherPem=pem(identity))
                adb('shell', f"run-as {APP} sh -c 'mkdir -p files && cat > files/kot-q2-fixture.json'", input=json.dumps(second_payload))
                phase('associate')
                second_devices=[d for d in api('GET','/api/devices') if d['user_id']==second_uid and d['paired']]
                assert len(second_devices)==1
                completed(second_uid,second_oid)
            print('Android repeated clean child enrollment passed (first failure not retried)', flush=True)
        finally:
            force_stop()
            network(True)
    print('Android associated lifecycle: six original phases, three shell recovery phases, four TLS rotation phases and two pending undo phases passed, exact receipt and no duplicate completion', flush=True)


if __name__ == '__main__':
    # The parent fixture imports this harness by name. Keep a single status
    # deque for its server and the CLI, including on a failed association.
    sys.modules['android_q2_associated'] = sys.modules[__name__]
    run()
