"""Portable regression tests; actual Mach-O inspection and launch run on macOS."""
import json
from pathlib import Path
import subprocess
import time

import pytest

import check_ios_bundle as bundle
import ios_simulator_smoke as smoke


def report(pid=123, identifier=smoke.BUNDLE):
    return json.dumps({'bundleID': identifier}) + '\n' + json.dumps({
        'bundleInfo': {'CFBundleIdentifier': identifier}, 'pid': pid,
        'termination': {'namespace': 'DYLD', 'code': 1, 'details': ['Library not loaded: fixture']},
        'unrelated': 'not for publication',
    })


def test_exact_crash_summary():
    summary = smoke.crash_summary(report(), 123)
    assert summary == {'termination': {'namespace': 'DYLD', 'code': 1, 'details': ['Library not loaded: fixture']}}


@pytest.mark.parametrize('text,pid', [(report(124), 123), (report(identifier='org.other'), 123), (report(), None), ('invalid', 123), ('[]\n{}', 123)])
def test_crash_summary_rejects_unrelated_or_invalid(text, pid):
    assert smoke.crash_summary(text, pid) is None


def test_report_scoped_to_app_pid_and_new_files(tmp_path, capsys):
    before = time.time() - 1
    (tmp_path / 'Other.ips').write_text(report())
    (tmp_path / 'KidOnTrack-old.ips').write_text(report(124))
    assert not smoke.report_crash([tmp_path], 123, before)
    (tmp_path / 'KidOnTrack-new.ips').write_text(report())
    assert smoke.report_crash([tmp_path], 123, before)
    output = capsys.readouterr().out
    assert 'Library not loaded: fixture' in output
    assert 'not for publication' not in output


@pytest.mark.parametrize('artifact,dependency,valid', [
    (None, '/usr/lib/libSystem.B.dylib', True),
    ('KidOnTrack.debug.dylib', '/usr/lib/libSystem.B.dylib', False),
    ('__preview.dylib', '/usr/lib/libSystem.B.dylib', False),
    (None, '@rpath/KidOnTrack.debug.dylib', False),
    (None, '@rpath/__preview.dylib', False),
])
def test_linkage_rejects_preview_layout(tmp_path, monkeypatch, artifact, dependency, valid):
    (tmp_path / 'KidOnTrack').touch()
    if artifact:
        (tmp_path / artifact).touch()
    def run(args, **kwargs):
        assert args[0] == 'otool' and Path(args[-1]) == tmp_path / 'KidOnTrack'
        return subprocess.CompletedProcess(args, 0, stdout=dependency if args[1] == '-L' else 'cmd LC_RPATH\ncmdsize 32\npath @executable_path/Frameworks (offset 12)')
    monkeypatch.setattr(subprocess, 'run', run)
    if valid:
        bundle.check_linkage(tmp_path, 'KidOnTrack')
    else:
        with pytest.raises(AssertionError):
            bundle.check_linkage(tmp_path, 'KidOnTrack')
