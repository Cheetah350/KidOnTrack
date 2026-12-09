"""Compare MPL Python modules in trusted local PyInstaller builds to staged sources."""
import argparse
import hashlib
import json
from pathlib import Path
from runpy import run_path
from types import CodeType
import zipfile


def same_code(actual, expected):
    if not isinstance(actual, CodeType) or not isinstance(expected, CodeType):
        return False
    if (actual.replace(co_filename='') != expected.replace(co_filename='')
            or actual.co_linetable != expected.co_linetable
            or actual.co_exceptiontable != expected.co_exceptiontable):
        return False
    return all(same_code(a, b) for a, b in zip(actual.co_consts, expected.co_consts)
               if isinstance(a, CodeType) or isinstance(b, CodeType))


def module_source(name, package, entries):
    tail = name.split('.')[1:]
    path = '/'.join(tail)
    choices = ([path + '.py', path + '/__init__.py'] if path else ['__init__.py'])
    matches = [p for p in choices if p in entries]
    if len(matches) != 1:
        raise ValueError('Missing or ambiguous source for ' + name)
    return matches[0], entries[matches[0]]


def verify(executable, internal, packages, reader=None):
    if reader is None:
        from PyInstaller.archive.readers import CArchiveReader
        reader = CArchiveReader
    outer = reader(str(executable))
    archives = [name for name, entry in outer.toc.items() if entry[-1] == 'z']
    if len(archives) != 1:
        raise ValueError('Expected one PYZ archive')
    pyz = outer.open_embedded_archive(archives[0])
    report = {}
    with zipfile.ZipFile(internal / 'base_library.zip') as library:
        base_names = library.namelist()
    for package, entries in packages.items():
        def belongs(name):
            name = name.replace('\\', '/').casefold()
            return name == package or name.startswith((package + '.', package + '/'))
        if any(belongs(n) for n in [*outer.toc, *base_names]):
            raise ValueError('Unexpected MPL module outside PYZ or external package')
        matched = {}
        for name in sorted(pyz.toc):
            if not belongs(name):
                continue
            relative, raw = module_source(name, package, entries)
            actual = pyz.extract(name)
            optimization = next((level for level in (0, 1, 2) if same_code(
                actual, compile(raw, relative, 'exec', dont_inherit=True, optimize=level))), None)
            if optimization is None:
                raise ValueError('Frozen module differs from source: ' + name)
            matched[name] = {'source': relative, 'sha256': hashlib.sha256(raw).hexdigest(),
                             'optimization': optimization}
        external = {}
        root = internal / package
        if root.exists():
            if root.is_symlink() or not root.is_dir():
                raise ValueError('Redirected MPL data directory')
            for path in sorted(root.rglob('*')):
                if path.is_symlink():
                    raise ValueError('Redirected MPL data')
                if path.is_file():
                    relative = path.relative_to(root).as_posix()
                    if relative not in entries or path.stat().st_size != len(entries[relative]) or path.read_bytes() != entries[relative]:
                        raise ValueError('Frozen data differs from source: ' + relative)
                    external[relative] = hashlib.sha256(entries[relative]).hexdigest()
        report[package] = {'modules': matched, 'external_files': external}
    return report


def report(publish, role):
    helper = run_path(str(Path(__file__).with_name('verify_mpl_runtime.py')))
    sources = publish / 'licenses' / 'sources'
    packages = {package: helper['package_members'](sources / archive, package)
                for _, _, package, archive in helper['PACKAGES']}
    name = {'server': 'KidOnTrack.Backend', 'client': 'KidOnTrack.Discovery'}[role]
    companion = publish / name
    result = verify(companion / (name + '.exe'), companion / '_internal', packages)
    if role == 'server' and any(not item['modules'] for item in result.values()):
        raise ValueError('Expected server MPL modules missing')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('publish', type=Path)
    parser.add_argument('role', choices=('server', 'client'))
    args = parser.parse_args()
    print(json.dumps(report(args.publish, args.role), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
