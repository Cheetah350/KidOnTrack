"""Qualification of mandatory notice provenance and missing/tampered file refusal."""
import hashlib
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_http_ece_notice_matches_upstream():
    m = runpy.run_path(str(ROOT / 'scripts/check-http-ece-notice.py'))
    assert hashlib.sha256((ROOT / 'licenses/http_ece-1.2.1.txt').read_bytes()).hexdigest() == m['NOTICE']


def test_http_ece_notice_survives_windows_autocrlf_checkout(tmp_path):
    import subprocess
    import shutil
    def git(*args):
        subprocess.run(['git', '-C', str(tmp_path), *args], check=True, capture_output=True)
    git('init', '-q')
    git('config', 'core.autocrlf', 'true')
    shutil.copyfile(ROOT / '.gitattributes', tmp_path / '.gitattributes')
    notice = tmp_path / 'licenses/http_ece-1.2.1.txt'
    notice.parent.mkdir()
    shutil.copyfile(ROOT / 'licenses/http_ece-1.2.1.txt', notice)
    git('add', '.gitattributes', 'licenses/http_ece-1.2.1.txt')
    notice.unlink()
    git('checkout-index', '--force', 'licenses/http_ece-1.2.1.txt')
    m = runpy.run_path(str(ROOT / 'scripts/check-http-ece-notice.py'))
    assert hashlib.sha256(notice.read_bytes()).hexdigest() == m['NOTICE']


def test_http_ece_provenance_requires_matching_version_notice_and_code(tmp_path, monkeypatch):
    m = runpy.run_path(str(ROOT / 'scripts/check-http-ece-notice.py'))
    verify = m['verify']
    source = b'synthetic upstream Python code\n'
    code = tmp_path / '__init__.py'
    code.write_bytes(source)
    notice = ROOT / 'licenses/http_ece-1.2.1.txt'
    dist = SimpleNamespace(version='1.2.1', locate_file=lambda name: code)
    blob = hashlib.sha1(b'blob '+str(len(source)).encode()+b'\0'+source, usedforsecurity=False).hexdigest()
    monkeypatch.setitem(verify.__globals__, 'UPSTREAM_CODE', blob)
    proof = verify(dist, notice)
    assert proof['installed_code_sha256'] == hashlib.sha256(source).hexdigest()
    dist.version = '1.2.0'
    with pytest.raises(ValueError, match='version'):
        verify(dist, notice)
    dist.version = '1.2.1'
    bad = tmp_path / 'notice.txt'
    bad.write_text('Wrong notice')
    with pytest.raises(ValueError, match='notice bytes'):
        verify(dist, bad)
    code.write_bytes(source + b'# altered')
    with pytest.raises(ValueError, match='differs'):
        verify(dist, notice)


def test_android_archive_notices_reject_missing_and_tampered_entries(tmp_path):
    import json
    import zipfile
    verify = runpy.run_path(str(ROOT / 'scripts/check-android-notices.py'))['verify']
    apk = tmp_path / 'fixture.apk'
    notice = b'Synthetic dependency notice'
    inventory = [{'component': 'org.bouncycastle:bcprov-jdk15to18:1.87:fixture',
                  'sha256': 'a' * 64, 'notices': [{'file': 'bc.txt', 'sha256': hashlib.sha256(notice).hexdigest()}]}]
    def package(payload):
        with zipfile.ZipFile(apk, 'w') as archive:
            for name in ('LICENSE', 'THIRD-PARTY-NOTICES.md'):
                archive.writestr('assets/kot-notices/' + name, (ROOT / name).read_bytes())
            archive.writestr('assets/kot-notices/runtime-inventory.json', json.dumps(inventory))
            if payload is not None:
                archive.writestr('assets/kot-notices/bc.txt', payload)
    package(notice)
    assert verify(apk)['notice_count'] == 1
    package(b'tampered')
    with pytest.raises(ValueError, match='Dependency notice mismatch'):
        verify(apk)
    package(None)
    with pytest.raises(KeyError):
        verify(apk)


def test_windows_nuget_notice_inventory_from_published_manifest(tmp_path):
    import json
    stage = runpy.run_path(str(ROOT / 'scripts/stage-windows-notices.py'))['stage_nuget']
    deps = tmp_path / 'fixture.deps.json'
    deps.write_text(json.dumps({'libraries': {'Example/1.2.3': {'type': 'package', 'sha512': 'fixture'},
                                            'Missing/1.0': {'type': 'package'},
                                            'Project/1.0': {'type': 'project'}}}))
    package = tmp_path / 'packages' / 'example' / '1.2.3'
    package.mkdir(parents=True)
    (package / 'LICENSE.txt').write_bytes(b'Example license')
    output = tmp_path / 'notices'
    output.mkdir()
    inventory = stage(deps, tmp_path / 'packages', output)
    assert len(inventory) == 2
    notice = inventory[0]['notices'][0]
    assert (output / notice['file']).read_bytes() == b'Example license'
    assert notice['sha256'] == hashlib.sha256(b'Example license').hexdigest()
    assert inventory[1]['cache_present'] is False
    assert inventory[1]['notices'] == []
