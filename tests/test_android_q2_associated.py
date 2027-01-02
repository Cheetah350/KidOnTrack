"""Portable preflight of the Android harness; not a native runtime test."""
from http.cookiejar import CookieJar
from pathlib import Path
import socket
import ssl
from subprocess import CompletedProcess
from urllib.error import URLError
from urllib.request import build_opener, HTTPCookieProcessor, HTTPSHandler, ProxyHandler

import pytest
from fastapi import FastAPI
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from windows.local_tls import generate
import android_q2_associated as harness


@pytest.mark.parametrize('bad', [{}, {'GITHUB_ACTIONS': 'true', 'RUNNER_TEMP': '/tmp'},
    {'GITHUB_ACTIONS': 'false', 'ANDROID_SERIAL': 'emulator-5554', 'RUNNER_TEMP': '/tmp'},
    {'GITHUB_ACTIONS': 'true', 'ANDROID_SERIAL': 'physical-device', 'RUNNER_TEMP': '/tmp'}])
def test_refuse_non_fixture_runner(bad):
    with pytest.raises(RuntimeError, match='Disposable hosted'):
        harness.require_runner(bad)


def test_process_stop_requires_absence(monkeypatch):
    calls = []
    def fake(*args, **kwargs):
        calls.append(args)
        return CompletedProcess(args, 0, '1234\n' if 'pidof' in args else '', '')
    monkeypatch.setattr(harness, 'adb', fake)
    with pytest.raises(RuntimeError, match='process still present'):
        harness.force_stop()
    assert calls == [('shell', 'am', 'force-stop', harness.APP), ('shell', 'pidof', harness.APP)]


@pytest.mark.parametrize('raw,valid', [('OK (1 test)\nINSTRUMENTATION_CODE: -1\n', True),
    ('OK (1 test)\n', False), ('OK (0 tests)\nINSTRUMENTATION_CODE: -1\n', False),
    ('OK (1 test)\nINSTRUMENTATION_CODE: -1\nFAILURES!!!', False)])
def test_each_phase_must_return_exact_native_result(monkeypatch, raw, valid):
    calls = []
    monkeypatch.setattr(harness, 'force_stop', lambda: calls.append('stopped'))
    def fake(*args, **kwargs):
        assert '-r' in args and 'persist' in args and harness.CLASS in args
        calls.append('instrumented')
        return CompletedProcess(args, 0, raw, '')
    monkeypatch.setattr(harness, 'adb', fake)
    if valid:
        harness.phase('persist')
        assert calls == ['stopped', 'instrumented', 'stopped']
    else:
        with pytest.raises(RuntimeError):
            harness.phase('persist')
        assert calls == ['stopped', 'instrumented']


def test_fixture_dns_https_and_real_listener_shutdown(tmp_path):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    origin = f'https://{harness.HOST}:{port}'
    good = generate(tmp_path/'good', origin, '127.0.0.1')
    other = generate(tmp_path/'other', origin, '127.0.0.1')
    def opener(identity):
        pem = x509.load_der_x509_certificate(Path(identity['trust']).read_bytes()).public_bytes(serialization.Encoding.PEM)
        context = ssl.create_default_context(cadata=pem.decode('ascii'))
        assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
        return build_opener(ProxyHandler({}), HTTPSHandler(context=context), HTTPCookieProcessor(CookieJar()))
    app = FastAPI()
    @app.get('/health')
    def health():
        return {'synthetic': True}
    resolver = socket.getaddrinfo
    with harness.host_dns(), harness.server(app, port, good):
        assert harness.call(opener(good), origin, 'GET', '/health') == {'synthetic': True}
        with pytest.raises(URLError):
            harness.call(opener(other), origin, 'GET', '/health')
        with pytest.raises(URLError):
            harness.call(opener(good), f'https://127.0.0.1:{port}', 'GET', '/health')
        with pytest.raises(RuntimeError, match='listening server'):
            harness.assert_listener_stopped(port)
    assert socket.getaddrinfo is resolver
    harness.assert_listener_stopped(port)


def test_trace_reports_structure_without_family_data(capsys):
    from fastapi.testclient import TestClient
    app = FastAPI()

    @app.post('/api/offline/v1/window')
    def window():
        return {'role': 'child', 'replay_contract': 'safe-v1',
                'issued_at': '2026-12-06T16:30:00+00:00', 'expires_at': '2027-01-05T16:30:00+00:00',
                'tasks': [{'title': 'Q2 routine', 'grant': 'synthetic-do-not-log'}],
                'user_id': 12345678, 'delivery_nonce': 'synthetic-secret'}

    @app.get('/unrelated')
    def unrelated():
        return {'ok': True}

    with TestClient(harness.trace_offline(app)) as client:
        response = client.post('/api/offline/v1/window?token=synthetic-query', headers={'Cookie': 'synthetic-cookie'})
        assert response.status_code == 200
        assert response.json()['tasks'][0]['grant'] == 'synthetic-do-not-log'
        assert client.get('/api/offline/v1/status').status_code == 404
        assert client.get('/unrelated').status_code == 200
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2
    assert 'Q2 HTTP POST /api/offline/v1/window' in lines[0]
    assert '"task_count": 1' in lines[0] and '"only_fixture_title": true' in lines[0]
    assert '"status": 404' in lines[1]
    assert not any('synthetic-' in line or '12345678' in line or 'Q2 routine' in line for line in lines)


@pytest.mark.parametrize('bad', ['../worker.js\n', 'x'*101+'\n', 'a'*64+'-'+'a'*36+'\n'])
def test_generation_marker_rejects_malformed(monkeypatch, bad):
    monkeypatch.setattr(harness, 'adb', lambda *args, **kw: CompletedProcess(args, 0, bad, ''))
    with pytest.raises(RuntimeError, match='Invalid native shell generation'):
        harness.shell_generation()


def test_generation_marker_and_worker_digest(monkeypatch):
    generation = 'a'*64+'-12345678-1234-1234-1234-123456789abc'
    def fake(*args, **kw):
        value = generation+'\n' if 'cat' in args else 'b'*64+'  '+args[-1]+'\n'
        return CompletedProcess(args, 0, value, '')
    monkeypatch.setattr(harness, 'adb', fake)
    assert harness.shell_generation() == generation
    assert harness.worker_digest(generation) == 'b'*64
    for root in ('../other', 'no_backup'):
        with pytest.raises(ValueError):
            harness.worker_digest(generation, root)


def test_shell_recovery_preserves_original_faults_and_uses_real_restarts(monkeypatch):
    import hashlib
    first, repaired, restored = ['a'*64+'-12345678-1234-1234-1234-123456789ab'+x for x in 'cde']
    marker = iter([first, first, repaired, restored])
    digest = 'b'*64
    damaged = hashlib.sha256(harness.CORRUPT_WORKER.encode()).hexdigest()
    hashes = iter([digest, digest, damaged, digest, damaged, digest, damaged, digest])
    calls = []
    monkeypatch.setattr(harness, 'force_stop', lambda: calls.append('stopped'))
    monkeypatch.setattr(harness, 'shell_generation', lambda: next(marker))
    monkeypatch.setattr(harness, 'worker_digest', lambda *a: next(hashes))
    monkeypatch.setattr(harness, 'phase', lambda name: calls.append(name))
    def fake(*args, **kw):
        calls.append((args, kw))
        return CompletedProcess(args, 0, '', '')
    monkeypatch.setattr(harness, 'adb', fake)
    harness.recover_shell()
    assert calls[0] == 'stopped'
    assert calls[1][0][-2:] == ('rm', harness.SHELL+'/active')
    assert calls[2] == 'persistMarker'
    assert calls[3][1] == {'input': harness.CORRUPT_WORKER}
    assert calls[4] == 'persistCorrupt'
    assert calls[6][0][-3:] == ('mv', harness.SHELL, harness.SHELL+'-q2-evicted')
    assert calls[7] == 'persistEvicted'


def test_trace_reports_health_without_request_values(capsys):
    from fastapi.testclient import TestClient
    app = FastAPI()
    @app.get('/api/health')
    def health():
        return {'application': 'KidOnTrack', 'status': 'ok', 'fixture': 'synthetic-private-value'}
    with TestClient(harness.trace_offline(app)) as client:
        assert client.get('/api/health?fixture=synthetic-query', headers={'X-Private': 'synthetic-header'}).status_code == 200
    assert capsys.readouterr().out.strip() == 'Q2 HTTP GET /api/health {"complete": true, "status": 200}'


def test_trace_occurrences_reports_only_fixed_route(capsys):
    from fastapi.testclient import TestClient
    app = FastAPI()
    @app.get('/api/occurrences')
    def occurrences():
        return {'items': [{'title': 'synthetic-private-value'}]}
    with TestClient(harness.trace_offline(app)) as client:
        assert client.get('/api/occurrences?user_id=123', headers={'X-Private': 'synthetic-header'}).status_code == 200
    assert capsys.readouterr().out.strip() == 'Q2 HTTP GET /api/occurrences {"complete": true, "status": 200}'


def test_expired_dns_identity_is_exact_and_issuer_key_not_persisted(tmp_path):
    from datetime import datetime, timezone
    from cryptography.hazmat.primitives import hashes
    from q2_tls_identity import expired_identity
    now = datetime.now(timezone.utc)
    identity = expired_identity(tmp_path / 'issuer', now, harness.HOST)
    ca = x509.load_der_x509_certificate(Path(identity['trust']).read_bytes())
    leaf = x509.load_pem_x509_certificate(Path(identity['certificate']).read_bytes())
    assert ca.fingerprint(hashes.SHA256()).hex() == identity['sha256']
    assert ca.not_valid_before_utc < now < ca.not_valid_after_utc
    assert leaf.not_valid_after_utc < now
    leaf.verify_directly_issued_by(ca)
    assert leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName) == [harness.HOST]
    assert {p.name for p in (tmp_path / 'issuer').iterdir()} == {'ca.der', 'leaf.pem', 'leaf.key'}


@pytest.mark.parametrize('hosted,qemu,receipt,valid', [
    (False, True, 'Success', False), (True, False, 'Success', False),
    (True, True, 'Failed', False), (True, True, 'Success', True)])
def test_parent_reset_only_disposable_hosted_emulator(monkeypatch, hosted, qemu, receipt, valid):
    for key, value in {'GITHUB_ACTIONS': 'true', 'ANDROID_SERIAL': 'emulator-5554', 'RUNNER_TEMP': '/tmp',
                       'RUNNER_OS': 'Linux', 'RUNNER_ENVIRONMENT': 'github-hosted' if hosted else 'self-hosted'}.items():
        monkeypatch.setenv(key, value)
    calls = []
    monkeypatch.setattr(harness, 'force_stop', lambda: calls.append('stopped'))
    def fake(*args, **kw):
        if 'getprop' in args:
            return CompletedProcess(args, 0, '1\n' if qemu else '0\n', '')
        assert args == ('shell', 'pm', 'clear', harness.APP)
        calls.append('reset')
        return CompletedProcess(args, 0, receipt+'\n', '')
    monkeypatch.setattr(harness, 'adb', fake)
    if valid:
        harness.fresh_parent_profile()
        assert calls == ['stopped', 'reset', 'stopped']
    else:
        with pytest.raises(RuntimeError):
            harness.fresh_parent_profile()
        assert calls == (['stopped', 'reset'] if hosted and qemu else [])


def test_trace_logout_and_parent_delivery_without_credentials(capsys):
    from fastapi.testclient import TestClient
    app = FastAPI()

    @app.post('/api/logout')
    def logout():
        return {'secret': 'synthetic-response'}

    @app.post('/api/offline/v1/parent-window')
    def parent_window():
        return {'secret': 'synthetic-parent-data'}

    with TestClient(harness.trace_offline(app)) as client:
        for path in ('/api/logout', '/api/offline/v1/parent-window'):
            assert client.post(path+'?token=synthetic-query', headers={'Cookie': 'synthetic-cookie'}, json={'secret': 'synthetic-body'}).status_code == 200
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2
    assert list(harness.phase_http)[-2:] == ['logout=200', 'parent-window=200']
    assert 'Q2 HTTP POST /api/logout' in lines[0]
    assert 'Q2 HTTP POST /api/offline/v1/parent-window' in lines[1]
    assert all('"status": 200' in line and 'synthetic-' not in line for line in lines)


def test_safe_native_failure_receipt(monkeypatch, capsys):
    monkeypatch.setattr(harness, 'force_stop', lambda: None)
    raw = ('INSTRUMENTATION_STATUS: test=testLifecyclePhase\n'
           'junit.framework.AssertionFailedError: private-fixture originStored=true "associated":false "pairVisible":true "pairError":false\n'
           ' at org.kidontrack.app.NativeAssociatedDeviceTest.parentPhase(NativeAssociatedDeviceTest.java:311)')
    monkeypatch.setattr(harness, 'adb', lambda *args, **kwargs: CompletedProcess(args, 0, raw, ''))
    with pytest.raises(RuntimeError):
        harness.phase('parentOffline')
    output = capsys.readouterr().out
    assert '::error::Android parentOffline' in output and 'NativeAssociatedDeviceTest#311' in output
    assert 'pairVisible=true' in output and 'pairError=false' in output
    assert 'originStored=true' in output and 'associated=false' in output and 'private-fixture' not in output


def test_ephemeral_apk_isolated_from_existing_android_profile():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / '.github/workflows/ci.yml').read_text()
    gradle = (root / 'mobile/android/app/build.gradle').read_text()
    assert '-PkotAssistantTest=true' in workflow
    assert "buildTypes.debug.applicationIdSuffix = '.setup7'" in gradle
    label = (root / 'mobile/android/app/src/assistantTest/res/values/strings.xml').read_text()
    assert 'KidOnTrack RC1 · 7' in label
    assert harness.APP == 'org.kidontrack.app.setup7'
    assert harness.CLASS.startswith('org.kidontrack.app.NativeAssociatedDeviceTest')
    assert harness.RUNNER in (root / 'tests/android_emulator_acceptance.sh').read_text()
