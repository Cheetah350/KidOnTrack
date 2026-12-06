"""Portable tests of the simulator smoke oracle; actual macOS probe runs in CI."""
import subprocess

import pytest

import ios_simulator_smoke as smoke


@pytest.mark.parametrize('output,pid', [('org.kidontrack.app: 11465\n', 11465), ('org.kidontrack.app: 1', 1)])
def test_parse_exact_launch_pid(output, pid):
    assert smoke.launch_pid(output) == pid


@pytest.mark.parametrize('output', ['', 'org.kidontrack.app.widget: 11465', 'org.kidontrack.app: 0', 'org.kidontrack.app: -4', 'org.kidontrack.app: 12\norg.other: 12'])
def test_refuse_invalid_launch_pid(output):
    with pytest.raises(ValueError):
        smoke.launch_pid(output)


@pytest.mark.parametrize('path,state,expected,valid', [
    ('/app/KidOnTrack', 'S', '/app/KidOnTrack', True),
    ('/app/KidOnTrack', 'Z+', '/app/KidOnTrack', False),
    ('/app/KidOnTrack', '', '/app/KidOnTrack', False),
    (None, 'S', '/app/KidOnTrack', False),
    ('/other/KidOnTrack', 'R', '/app/KidOnTrack', False),
])
def test_process_identity_and_state(path, state, expected, valid):
    assert smoke.same_process(path, state, expected) is valid


def test_live_pid_without_launchctl_label(monkeypatch, capsys):
    monkeypatch.setattr(smoke, 'process_path', lambda pid: '/app/KidOnTrack')
    def run(*args, **kw):
        return subprocess.CompletedProcess(args, 0, stdout='S\n' if args[0] == 'ps' else 'PID Status Label\n', stderr='')
    monkeypatch.setattr(smoke, 'run', run)
    smoke.verify_process(11465, '/app/KidOnTrack', 'fixture')
    assert 'matching rows=[]' in capsys.readouterr().out


def test_dead_pid_fails_even_with_launchctl_label(monkeypatch):
    monkeypatch.setattr(smoke, 'process_path', lambda pid: None)
    def run(*args, **kw):
        return subprocess.CompletedProcess(args, 1 if args[0] == 'ps' else 0,
            stdout='' if args[0] == 'ps' else '11465 0 UIKitApplication:org.kidontrack.app\n', stderr='')
    monkeypatch.setattr(smoke, 'run', run)
    with pytest.raises(RuntimeError, match='not the live expected executable'):
        smoke.verify_process(11465, '/app/KidOnTrack', 'fixture')


@pytest.mark.parametrize('kind', ['app', 'data'])
def test_container_query_retries_read_only_timeout(monkeypatch, tmp_path, kind):
    calls, sleeps = [], []
    def run(*args, **kw):
        calls.append((args, kw))
        if len(calls) == 1:
            raise subprocess.TimeoutExpired(args, kw['timeout'])
        return subprocess.CompletedProcess(args, 0, stdout=str(tmp_path)+'\n', stderr='')
    monkeypatch.setattr(smoke, 'run', run)
    monkeypatch.setattr(smoke.time, 'sleep', sleeps.append)
    assert smoke.installed_container('fixture', kind) == tmp_path.resolve()
    assert calls == [(('xcrun', 'simctl', 'get_app_container', 'fixture', smoke.BUNDLE, kind), {'timeout': 60})]*2
    assert sleeps == [2]


def test_container_query_timeout_is_bounded(monkeypatch):
    calls = []
    def run(*args, **kw):
        calls.append(kw['timeout'])
        raise subprocess.TimeoutExpired(args, kw['timeout'])
    monkeypatch.setattr(smoke, 'run', run)
    monkeypatch.setattr(smoke.time, 'sleep', lambda delay: None)
    with pytest.raises(subprocess.TimeoutExpired):
        smoke.installed_container('fixture', 'app')
    assert calls == [60, 60]


@pytest.mark.parametrize('value', ['', 'relative', '/does-not-exist/fixture'])
def test_container_query_rejects_invalid_success_without_retry(monkeypatch, value):
    calls = []
    def run(*args, **kw):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, stdout=value, stderr='')
    monkeypatch.setattr(smoke, 'run', run)
    with pytest.raises(RuntimeError, match='Invalid installed simulator container'):
        smoke.installed_container('fixture', 'app')
    assert len(calls) == 1


def test_container_query_does_not_retry_command_error(monkeypatch):
    calls = []
    def run(*args, **kw):
        calls.append(args)
        raise subprocess.CalledProcessError(1, args)
    monkeypatch.setattr(smoke, 'run', run)
    with pytest.raises(subprocess.CalledProcessError):
        smoke.installed_container('fixture', 'data')
    assert len(calls) == 1
