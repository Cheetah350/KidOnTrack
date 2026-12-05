"""Run the actual XcodeGen pre-build shell script without an Apple SDK."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import textwrap

import pytest

PINS = ('KOT_SHELL_KEY_HEX', 'KOT_SHELL_KEY_SHA256', 'KOT_SHELL_BUNDLE_ID')
PROJECT = Path(__file__).resolve().parents[1] / 'mobile/ios/project.yml'


@pytest.fixture
def build(tmp_path):
    shell = shutil.which('sh')
    if shell is None:
        pytest.skip('POSIX shell unavailable')
    script = textwrap.dedent(PROJECT.read_text().split('        script: |\n', 1)[1]
                             .split('    postBuildScripts:', 1)[0])
    source = tmp_path / 'mobile/ios'
    source.mkdir(parents=True)
    shell_dir = source / 'kot-shell'
    shell_dir.mkdir()
    (shell_dir / 'manifest.kot').touch()
    (shell_dir / 'worker.js').touch()
    (shell_dir / 'assets').mkdir()
    # This stub observes the release verifier call; cryptographic verification
    # is independently exercised by test_native_release_preflight.py.
    scripts = tmp_path / 'scripts'
    scripts.mkdir()
    marker = tmp_path / 'release-checked'
    (scripts / 'check_native_release.py').write_text(
        'import sys\nfrom pathlib import Path\n'
        f'Path({str(marker)!r}).write_text("\\n".join(sys.argv[1:]))\n')
    env = {k: v for k, v in os.environ.items() if k not in PINS}
    env.update(SRCROOT=str(source), KOT_RELEASE_PYTHON=sys.executable)

    def run(configuration, pins):
        marker.unlink(missing_ok=True)
        return subprocess.run([shell, '-c', script],
                              env={**env, 'CONFIGURATION': configuration, **pins},
                              capture_output=True, timeout=10)

    return run, shell_dir, marker, source


@pytest.mark.parametrize('pins', [{}, dict.fromkeys(PINS, '')])
def test_unsigned_debug_omitted_or_empty_settings(build, pins):
    run, _, marker, _ = build
    assert run('Debug', pins).returncode == 0
    assert not marker.exists()
    assert run('Release', pins).returncode != 0
    assert not marker.exists()


@pytest.mark.parametrize('configuration', ['Debug', 'Release'])
@pytest.mark.parametrize('pins', [{PINS[0]: 'a' * 64}, dict.fromkeys(PINS, 'x' * 64)])
def test_partial_or_malformed_authorization_rejected(build, configuration, pins):
    run, _, marker, _ = build
    assert run(configuration, pins).returncode != 0
    assert not marker.exists()


def test_full_pins_require_resources_and_release_verifier(build):
    run, shell_dir, marker, source = build
    pins = dict(zip(PINS, ('a' * 64, 'b' * 64, 'c' * 64)))
    assert run('Debug', pins).returncode == 0
    assert not marker.exists()
    assert run('Release', pins).returncode == 0
    assert marker.read_text().splitlines() == ['--assets', str(source), '--key', pins[PINS[0]],
                                                '--pin', pins[PINS[1]], '--bundle', pins[PINS[2]]]
    (shell_dir / 'manifest.kot').unlink()
    for configuration in ('Debug', 'Release'):
        assert run(configuration, pins).returncode != 0
        assert not marker.exists()


def test_generation_creates_empty_resources_without_overwriting_package(tmp_path):
    shell = shutil.which('sh')
    if shell is None:
        pytest.skip('POSIX shell unavailable')
    command = PROJECT.read_text().split('  preGenCommand: ', 1)[1].splitlines()[0]
    subprocess.run([shell, '-ec', command], cwd=tmp_path, check=True, timeout=10)
    for name in ('kot-shell', 'kot-ocr'):
        assert (tmp_path / name).is_dir() and not list((tmp_path / name).iterdir())
    manifest = tmp_path / 'kot-shell/manifest.kot'
    manifest.write_bytes(b'fixture only')
    subprocess.run([shell, '-ec', command], cwd=tmp_path, check=True, timeout=10)
    assert manifest.read_bytes() == b'fixture only'
