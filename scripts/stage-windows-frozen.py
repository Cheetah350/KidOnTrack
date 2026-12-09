"""Inspect actual PyInstaller payloads and prove zeroconf can be replaced.

Build/acceptance utility only: no user profiles, signing keys or network I/O.
Attribution from the build environment is evidence, not license clearance.
"""
import argparse
import hashlib
import importlib.metadata as metadata
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

VERSION = '0.154.0'
SOURCE_NAME = 'zeroconf-0.154.0.tar.gz'
SOURCE_SHA256 = '830315497af9bbd75924c2218cd3b64f0bde0e808ee316aabb5d9288836c0c43'
ROLES = {'server': ('KidOnTrack.Backend', 'check-zeroconf'),
         'client': ('KidOnTrack.Discovery', '--check-zeroconf')}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def is_zeroconf(name):
    name = name.replace('\\', '/').casefold()
    return name == 'zeroconf' or name.startswith(('zeroconf.', 'zeroconf/'))


def read_archives(executable, internal, reader=None):
    if reader is None:
        from PyInstaller.archive.readers import CArchiveReader
        reader = CArchiveReader
    archive = reader(str(executable))
    outer = {name: entry[-1] for name, entry in sorted(archive.toc.items())}
    pyz = [name for name, kind in outer.items() if kind == 'z']
    if len(pyz) != 1:
        raise ValueError('Expected exactly one embedded Python archive')
    modules = sorted(archive.open_embedded_archive(pyz[0]).toc)
    with zipfile.ZipFile(internal / 'base_library.zip') as library:
        base = sorted(library.namelist())
    if any(is_zeroconf(name) for name in [*outer, *modules, *base]):
        raise ValueError('zeroconf must not be embedded in frozen archives')
    return {'carchive_entries': outer, 'pyz_modules': modules, 'base_library_entries': base}


def probe(executable, action):
    result = subprocess.run([str(executable), action], cwd=executable.parent,
                            capture_output=True, check=True, timeout=30)
    return json.loads(result.stdout)


def prove_replacement(executable, action, package, run=probe):
    if not (package / '__init__.py').is_file():
        raise ValueError('External zeroconf source package missing')
    original = run(executable, action)
    if original['distribution'] != VERSION or not original['library'] or not original['service_info']:
        raise ValueError('Packaged discovery library failed runtime probe')
    with tempfile.TemporaryDirectory(prefix='kot-relink-', dir=package.parent.parent) as tmp:
        saved = Path(tmp) / 'original'
        package.rename(saved)
        try:
            shutil.copytree(saved, package)
            with (package / '__init__.py').open('ab') as stream:
                stream.write(b'\n__version__ += "+kot-replacement-probe"\n')
            replaced = run(executable, action)
            if replaced != {**original, 'library': original['library'] + '+kot-replacement-probe'}:
                raise ValueError('Frozen executable did not load replacement library')
        finally:
            if package.exists():
                shutil.rmtree(package)
            saved.rename(package)
    if run(executable, action) != original:
        raise ValueError('Original library did not recover after replacement test')
    return original


def inventory(companion, reader=None):
    internal = companion / '_internal'
    executable = companion / (companion.name + '.exe')
    archives = read_archives(executable, internal, reader)
    files = []
    for path in sorted(companion.rglob('*')):
        if path.is_symlink():
            raise ValueError('Unexpected linked frozen payload')
        if path.is_file():
            files.append({'path': path.relative_to(companion).as_posix(),
                          'bytes': path.stat().st_size, 'sha256': digest(path)})
    # Namespace packages and binary/data files may need manual attribution.
    # Preserve exact archive/file evidence separately from metadata candidates.
    mapping = metadata.packages_distributions()
    roots = {name.split('.')[0] for name in archives['pyz_modules']}
    for row in files:
        parts = row['path'].split('/')
        if len(parts) > 1 and parts[0] == '_internal':
            roots.add(parts[1].split('.')[0])
    candidates = {root: sorted({(name, metadata.version(name)) for name in mapping[root]})
                  for root in sorted(roots) if root in mapping}
    return {**archives, 'files': files, 'distribution_candidates': candidates,
            'unmapped_roots': sorted(roots - candidates.keys())}


def verify_staged(publish, role, reader=None):
    """Recheck bytes and actual frozen archives before installer compilation."""
    name, _ = ROLES[role]
    source = publish / 'licenses' / 'sources' / SOURCE_NAME
    if not source.is_file() or digest(source) != SOURCE_SHA256:
        raise ValueError('Missing or mismatched corresponding zeroconf source')
    report_path = publish / 'licenses' / 'runtime' / 'frozen-python.json'
    if not report_path.is_file() or report_path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError('Missing or oversized frozen Python inventory')
    report = json.loads(report_path.read_text(encoding='utf-8'))
    if (not isinstance(report, dict) or report.get('role') != role
            or report.get('replacement_verified') is not True
            or report.get('source') != {'path': 'licenses/sources/' + SOURCE_NAME, 'sha256': SOURCE_SHA256}):
        raise ValueError('Invalid frozen distribution evidence')
    proof = report.get('zeroconf')
    if (not isinstance(proof, dict) or proof.get('distribution') != VERSION
            or not isinstance(proof.get('library'), str) or not proof['library']
            or proof.get('service_info') is not True):
        raise ValueError('Missing zeroconf replacement evidence')
    actual = inventory(publish / name, reader)
    for key in ('carchive_entries', 'pyz_modules', 'base_library_entries', 'files'):
        if report.get(key) != actual[key]:
            raise ValueError('Frozen payload no longer matches inventory: ' + key)
    return True


def stage(publish, role, source):
    if source.name != SOURCE_NAME or digest(source) != SOURCE_SHA256:
        raise ValueError('Corresponding zeroconf source checksum mismatch')
    name, action = ROLES[role]
    companion = publish / name
    executable = companion / (name + '.exe')
    internal = companion / '_internal'
    before = inventory(companion)
    proof = prove_replacement(executable, action, internal / 'zeroconf')
    after = inventory(companion)
    if before != after:
        raise ValueError('Frozen payload changed during replacement test')
    output = publish / 'licenses' / 'runtime'
    sources = publish / 'licenses' / 'sources'
    sources.mkdir(parents=True, exist_ok=True)
    target = sources / SOURCE_NAME
    with target.open('xb') as stream:
        with source.open('rb') as upstream:
            shutil.copyfileobj(upstream, stream)
    if digest(target) != SOURCE_SHA256:
        raise ValueError('Staged source checksum mismatch')
    report = {**after, 'role': role, 'zeroconf': proof,
              'replacement_verified': True,
              'source': {'path': 'licenses/sources/' + SOURCE_NAME, 'sha256': SOURCE_SHA256}}
    with (output / 'frozen-python.json').open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, ensure_ascii=True)
        stream.write('\n')
    print(f'{role}: frozen inventory and zeroconf replacement verified')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('publish', type=Path)
    parser.add_argument('role', choices=ROLES)
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    stage(args.publish.resolve(), args.role, args.source)
