import io
from pathlib import Path
import runpy
import tarfile
import zipfile

import pytest

M = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/verify_mpl_runtime.py'))


@pytest.mark.parametrize('kind', ['sdist', 'src', 'wheel'])
def test_exact_package_bytes(tmp_path, kind):
    installed = tmp_path / 'fixture'
    installed.mkdir()
    payload = {'__init__.py': b'# synthetic\n', 'data.txt': b'fixture data'}
    for name, raw in payload.items():
        (installed / name).write_bytes(raw)
    (installed / '__pycache__').mkdir()
    (installed / '__pycache__' / 'fixture.pyc').write_bytes(b'generated')
    if kind == 'wheel':
        archive = tmp_path / 'fixture.whl'
        with zipfile.ZipFile(archive, 'w') as z:
            for name, raw in payload.items():
                z.writestr('fixture/' + name, raw)
    else:
        archive = tmp_path / 'fixture.tar.gz'
        prefix = 'fixture-1.0/' + ('src/' if kind == 'src' else '') + 'fixture/'
        with tarfile.open(archive, 'w:gz') as t:
            for name, raw in {**payload, 'source_only.py': b'# omitted from wheel\n'}.items():
                info = tarfile.TarInfo(prefix + name)
                info.size = len(raw)
                t.addfile(info, io.BytesIO(raw))
    report = M['compare_package'](archive, 'fixture', installed)
    assert report['matched_files'] == {name: M['digest'](raw) for name, raw in payload.items()}
    assert report['source_only_files'] == ([] if kind == 'wheel' else ['source_only.py'])
    (installed / 'data.txt').write_bytes(b'tampered')
    with pytest.raises(ValueError, match='does not match source'):
        M['compare_package'](archive, 'fixture', installed)
    (installed / 'data.txt').write_bytes(payload['data.txt'])
    (installed / 'extra.py').write_bytes(b'extra')
    with pytest.raises(ValueError, match='does not match source'):
        M['compare_package'](archive, 'fixture', installed)
    (installed / 'extra.py').unlink()
    (installed / 'data.txt').unlink()
    if kind == 'wheel':
        with pytest.raises(ValueError, match='missing from installation'):
            M['compare_package'](archive, 'fixture', installed)


@pytest.mark.parametrize('name', ['../escape', '/absolute', 'fixture/../escape', 'fixture\\escape'])
def test_archive_paths_rejected(tmp_path, name):
    archive = tmp_path / 'fixture.whl'
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr(name, b'fixture')
    with pytest.raises(ValueError, match='Unsafe archive member'):
        M['package_members'](archive, 'fixture')


def test_vapid_exact_hash(tmp_path, monkeypatch):
    raw = b'synthetic wheel'
    monkeypatch.setitem(M['verify_wheel'].__globals__, 'VAPID_SHA', M['digest'](raw))
    path = tmp_path / M['VAPID']
    path.write_bytes(raw)
    M['verify_wheel'](tmp_path)
    path.write_bytes(b'wrong')
    with pytest.raises(ValueError, match='checksum mismatch'):
        M['verify_wheel'](tmp_path)


def test_duplicate_members_rejected(tmp_path):
    archive = tmp_path / 'fixture.tar.gz'
    with tarfile.open(archive, 'w:gz') as t:
        for raw in (b'a', b'b'):
            info = tarfile.TarInfo('fixture-1.0/fixture/__init__.py')
            info.size = len(raw)
            t.addfile(info, io.BytesIO(raw))
    with pytest.raises(ValueError, match='Duplicate or oversized'):
        M['package_members'](archive, 'fixture')


def test_missing_source_entry_point_rejected(tmp_path):
    archive = tmp_path / 'fixture.whl'
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('fixture/__init__.py', b'# fixture')
    installed = tmp_path / 'fixture'
    installed.mkdir()
    with pytest.raises(ValueError, match='no source entry point'):
        M['compare_package'](archive, 'fixture', installed)
