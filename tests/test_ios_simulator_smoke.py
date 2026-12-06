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
