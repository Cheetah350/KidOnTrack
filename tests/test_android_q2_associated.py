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
