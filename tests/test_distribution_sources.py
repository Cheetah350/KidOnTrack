import hashlib
from pathlib import Path
import runpy
from types import SimpleNamespace
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = runpy.run_path(str(ROOT / 'scripts/debian_sources.py'))
W = runpy.run_path(str(ROOT / 'scripts/verify_windows_mpl.py'))


def test_exact_debian_source_grouping(tmp_path):
    path = tmp_path / 'inventory.tsv'
    path.write_text('libx:amd64\t1:2.0-1+b1\tamd64\tx\t1:2.0-1\nx-bin\t1:2.0-1\tamd64\tx\t1:2.0-1\n')
    rows = D['plan'](path)
    assert len(rows) == 1 and rows[0]['version'] == '1:2.0-1'
    assert len(rows[0]['binaries']) == 2
    path.write_text('x\t1\tamd64\t../x\t1\n')
    with pytest.raises(ValueError):
        D['plan'](path)


def test_debian_dsc_identity_and_bytes(tmp_path):
    raw = b'synthetic source'
    filename = 'x_1.orig.tar.gz'
    (tmp_path / filename).write_bytes(raw)
    dsc = tmp_path / 'x_1.dsc'
    dsc.write_text('Source: x\nVersion: 1\nChecksums-Sha256:\n ' + hashlib.sha256(raw).hexdigest() + f' {len(raw)} {filename}\n')
    assert set(D['verify_set'](tmp_path, 'x', '1')) == {filename, dsc.name}
    with pytest.raises(ValueError, match='version mismatch'):
        D['verify_set'](tmp_path, 'x', '2')
    (tmp_path / filename).write_bytes(b'tampered')
    with pytest.raises(ValueError, match='changed'):
        D['verify_set'](tmp_path, 'x', '1')


def test_frozen_code_and_data_correspondence(tmp_path):
    raw = b'def f():\n    return 17\n'
    sources = {'fixture': {'__init__.py': raw, 'data.txt': b'data'}}
    with zipfile.ZipFile(tmp_path / 'base_library.zip', 'w') as archive:
        archive.writestr('abc.pyc', b'fixture')
    root = tmp_path / 'fixture'
    root.mkdir()
    (root / 'data.txt').write_bytes(b'data')
    pyz = SimpleNamespace(toc={'fixture': (1, 0, 0)}, extract=lambda _: compile(raw, 'build/path.py', 'exec'))
    outer = SimpleNamespace(toc={'PYZ.pyz': (0, 0, 0, 0, 'z')}, open_embedded_archive=lambda _: pyz)
    reader = lambda _: outer
    report = W['verify'](tmp_path / 'fixture.exe', tmp_path, sources, reader)
    assert report['fixture']['modules']['fixture']['source'] == '__init__.py'
    assert 'data.txt' in report['fixture']['external_files']
    pyz.extract = lambda _: compile(b'def f():\n    return 18\n', 'build/path.py', 'exec')
    with pytest.raises(ValueError, match='Frozen module differs'):
        W['verify'](tmp_path / 'fixture.exe', tmp_path, sources, reader)
    pyz.extract = lambda _: compile(raw, 'build/path.py', 'exec')
    (root / 'data.txt').write_bytes(b'changed')
    with pytest.raises(ValueError, match='Frozen data differs'):
        W['verify'](tmp_path / 'fixture.exe', tmp_path, sources, reader)
