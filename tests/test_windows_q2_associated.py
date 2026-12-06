"""Portable checks of orchestration and exact cleanup, not WinForms execution."""
from pathlib import Path
import subprocess
import pytest
from windows.local_tls import generate
import windows_q2_associated as harness


@pytest.mark.parametrize('platform,change', [('linux', {}), ('win32', {'GITHUB_ACTIONS': 'false'}),
    ('win32', {'RUNNER_ENVIRONMENT': 'self-hosted'}), ('win32', {'RUNNER_OS': 'Linux'}), ('win32', {'RUNNER_TEMP': ''})])
def test_refuse_non_hosted_runner(platform, change):
    env = dict(GITHUB_ACTIONS='true', RUNNER_ENVIRONMENT='github-hosted', RUNNER_OS='Windows',
               RUNNER_TEMP='fixture', LOCALAPPDATA='fixture', SystemRoot='fixture')
    with pytest.raises(RuntimeError, match='Disposable hosted Windows'):
        harness.require_runner(dict(env, **change), platform)
    harness.require_runner(env, 'win32')


def test_trust_only_fixture_cert_and_cleanup_on_failure(tmp_path, monkeypatch):
    identity = generate(tmp_path/'issuer', 'https://127.0.0.1:12345', '127.0.0.1')
    commands = []
    present = False
    def fake(name, *args, **kw):
        nonlocal present
        commands.append((name, args))
        if '-addstore' in args:
            assert args == ('-user', '-f', '-addstore', 'Root', identity['trust'])
            present = True
        elif '-delstore' in args:
            assert len(args[-1]) == 40
            present = False
        return subprocess.CompletedProcess(args, 0 if present or '-delstore' in args else 1, '', '')
    monkeypatch.setattr(harness, 'tool', fake)
    with pytest.raises(ValueError, match='synthetic failure'):
        with harness.trusted_issuer(identity):
            assert present
            raise ValueError('synthetic failure')
    assert not present
    assert len([1 for _, args in commands if '-addstore' in args]) == 1
    assert len([1 for _, args in commands if '-delstore' in args]) == 1
    assert all(args[0] == '-user' and 'Root' in args for _, args in commands)
    with pytest.raises(RuntimeError, match='fingerprint mismatch'):
        with harness.trusted_issuer(dict(identity, sha256='0'*64)):
            pytest.fail('must not import')


@pytest.mark.parametrize('result,code,valid', [('Windows associated phase passed: persist; browser=123\n', 0, True),
    ('Windows associated phase passed: offline; browser=123\n', 0, False),
    ('Windows associated phase passed: persist; browser=123\n', 1, False), ('', 0, False)])
def test_phase_requires_exact_receipt_and_browser_exit(monkeypatch, result, code, valid):
    calls = []
    class Process:
        returncode = code
        def communicate(self, timeout):
            return result, ''
    monkeypatch.setattr(harness.subprocess, 'Popen', lambda *a, **k: Process())
    def fake(name, *args, **kw):
        calls.append((name, args))
        return subprocess.CompletedProcess(args, 0, 'INFO: No tasks are running\n', '')
    monkeypatch.setattr(harness, 'tool', fake)
    if valid:
        harness.phase(Path('harness.dll'), Path('fixture.json'), 'persist')
        assert calls == [('tasklist', ('/FI', 'PID eq 123', '/FO', 'CSV', '/NH'))]
    else:
        with pytest.raises(RuntimeError):
            harness.phase(Path('harness.dll'), Path('fixture.json'), 'persist')
        assert not calls


def test_phase_refuses_lingering_browser_process(monkeypatch):
    class Process:
        returncode = 0
        def communicate(self, timeout):
            return 'Windows associated phase passed: persist; browser=123\n', ''
    monkeypatch.setattr(harness.subprocess, 'Popen', lambda *a, **k: Process())
    monkeypatch.setattr(harness, 'tool', lambda *a, **k: subprocess.CompletedProcess(a, 0, '"msedgewebview2.exe","123"\n', ''))
    clock = iter([0, 31])
    monkeypatch.setattr(harness.time, 'monotonic', lambda: next(clock))
    with pytest.raises(RuntimeError, match='browser process did not exit'):
        harness.phase(Path('harness.dll'), Path('fixture.json'), 'persist')
