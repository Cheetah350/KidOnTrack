import json
from pathlib import Path
import runpy
import zipfile
from types import SimpleNamespace

import pytest

M = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/stage-windows-frozen.py'))


@pytest.mark.parametrize('where', ['outer', 'pyz', 'base'])
def test_frozen_inventory_rejects_embedded_zeroconf(tmp_path, where):
    outer = {'PYZ.pyz': (0, 0, 0, 0, 'z')}
    if where == 'outer':
        outer['zeroconf\\_core.pyd'] = (0, 0, 0, 0, 'b')
    modules = {'zeroconf._core': ()} if where == 'pyz' else {'json': ()}
    with zipfile.ZipFile(tmp_path / 'base_library.zip', 'w') as archive:
        archive.writestr('zeroconf/__init__.pyc' if where == 'base' else 'abc.pyc', b'fixture')
    reader = lambda _: SimpleNamespace(toc=outer, open_embedded_archive=lambda _: SimpleNamespace(toc=modules))
    with pytest.raises(ValueError, match='must not be embedded'):
        M['read_archives'](tmp_path / 'app.exe', tmp_path, reader)


def test_frozen_inventory_reads_actual_payload(tmp_path):
    companion = tmp_path / 'KidOnTrack.Backend'
    internal = companion / '_internal'
    package = internal / 'zeroconf'
    package.mkdir(parents=True)
    (package / '__init__.py').write_text('fixture', encoding='utf-8')
    (companion / 'KidOnTrack.Backend.exe').write_bytes(b'executable')
    with zipfile.ZipFile(internal / 'base_library.zip', 'w') as archive:
        archive.writestr('abc.pyc', b'fixture')
    reader = lambda _: SimpleNamespace(toc={'PYZ.pyz': (0, 0, 0, 0, 'z')},
                                        open_embedded_archive=lambda _: SimpleNamespace(toc={'json': ()}))
    report = M['inventory'](companion, reader)
    assert report['pyz_modules'] == ['json']
    assert report['base_library_entries'] == ['abc.pyc']
    assert {row['path'] for row in report['files']} == {
        'KidOnTrack.Backend.exe', '_internal/base_library.zip', '_internal/zeroconf/__init__.py'}
    assert json.loads(json.dumps(report))['files'] == report['files']


@pytest.mark.parametrize('loads_replacement', [True, False])
def test_replacement_restores_original_package(tmp_path, loads_replacement):
    package = tmp_path / 'app' / '_internal' / 'zeroconf'
    package.mkdir(parents=True)
    init = package / '__init__.py'
    original = b'__version__ = "fixture"\n'
    init.write_bytes(original)

    def run(_exe, _action):
        changed = b'+kot-replacement-probe' in init.read_bytes()
        return {'distribution': M['VERSION'], 'library': 'fixture' + (
            '+kot-replacement-probe' if changed and loads_replacement else ''), 'service_info': True}

    if loads_replacement:
        assert M['prove_replacement'](tmp_path / 'app.exe', 'check', package, run)['library'] == 'fixture'
    else:
        with pytest.raises(ValueError, match='did not load replacement'):
            M['prove_replacement'](tmp_path / 'app.exe', 'check', package, run)
    assert init.read_bytes() == original
    assert list((tmp_path / 'app').iterdir()) == [package.parent]


def test_corresponding_source_rejects_wrong_bytes(tmp_path):
    source = tmp_path / M['SOURCE_NAME']
    source.write_bytes(b'wrong source')
    with pytest.raises(ValueError, match='source checksum mismatch'):
        M['stage'](tmp_path, 'server', source)


def test_installer_frozen_evidence_is_bound_to_actual_bytes(tmp_path, monkeypatch):
    publish = tmp_path / 'server'
    companion = publish / 'KidOnTrack.Backend'
    internal = companion / '_internal'
    package = internal / 'zeroconf'
    package.mkdir(parents=True)
    init = package / '__init__.py'
    init.write_bytes(b'fixture')
    (companion / 'KidOnTrack.Backend.exe').write_bytes(b'executable')
    with zipfile.ZipFile(internal / 'base_library.zip', 'w') as archive:
        archive.writestr('abc.pyc', b'fixture')
    reader = lambda _: SimpleNamespace(toc={'PYZ.pyz': (0, 0, 0, 0, 'z')},
                                        open_embedded_archive=lambda _: SimpleNamespace(toc={'json': ()}))
    source = publish / 'licenses' / 'sources' / M['SOURCE_NAME']
    source.parent.mkdir(parents=True)
    source.write_bytes(b'synthetic source')
    checksum = M['digest'](source)
    monkeypatch.setitem(M['verify_staged'].__globals__, 'SOURCE_SHA256', checksum)
    report = {**M['inventory'](companion, reader), 'role': 'server',
              'zeroconf': {'distribution': M['VERSION'], 'library': 'fixture', 'service_info': True},
              'replacement_verified': True,
              'source': {'path': 'licenses/sources/' + M['SOURCE_NAME'], 'sha256': checksum}}
    evidence = publish / 'licenses' / 'runtime' / 'frozen-python.json'
    evidence.parent.mkdir(parents=True)
    evidence.write_text(json.dumps(report), encoding='utf-8')
    assert M['verify_staged'](publish, 'server', reader)
    init.write_bytes(b'altered')
    with pytest.raises(ValueError, match='no longer matches inventory'):
        M['verify_staged'](publish, 'server', reader)
    init.write_bytes(b'fixture')
    source.write_bytes(b'altered')
    with pytest.raises(ValueError, match='corresponding zeroconf source'):
        M['verify_staged'](publish, 'server', reader)
    source.write_bytes(b'synthetic source')
    evidence.unlink()
    with pytest.raises(ValueError, match='frozen Python inventory'):
        M['verify_staged'](publish, 'server', reader)
