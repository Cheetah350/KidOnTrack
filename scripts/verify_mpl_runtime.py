"""Build-only correspondence evidence for three pure-Python MPL packages.

Read archives and installed package bytes without importing package code or
extracting upstream files. A wheel is not a complete source-distribution claim.
"""
import argparse
import hashlib
import importlib.metadata as metadata
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tarfile
import tempfile
import zipfile

VAPID = 'py_vapid-1.9.6-py2.py3-none-any.whl'
VAPID_SHA = '06d775951016f63f0d0d6dd8babd333fc2f831f0769fd5db2e1ec8cfbbccc70f'
PACKAGES = (
    ('certifi', '2026.11.20', 'certifi', 'certifi-2026.11.20.tar.gz'),
    ('pywebpush', '2.5.0', 'pywebpush', 'pywebpush-2.5.0.tar.gz'),
    ('py-vapid', '1.9.6', 'py_vapid', VAPID),
)
MAX_ARCHIVE = 1024 * 1024
MAX_TOTAL = 8 * 1024 * 1024
MAX_FILES = 1024


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def bounded(path, limit):
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('File exceeds correspondence limit')
    return raw


def verify_wheel(directory):
    if digest(bounded(directory / VAPID, MAX_ARCHIVE)) != VAPID_SHA:
        raise ValueError('py-vapid wheel checksum mismatch')


def fetch_wheel(directory):
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / VAPID
    if not target.exists():
        with tempfile.TemporaryDirectory(prefix='kot-vapid-') as tmp:
            work = Path(tmp)
            lock = work / 'requirements.txt'
            lock.write_text('py-vapid==1.9.6 --hash=sha256:' + VAPID_SHA + '\n', encoding='ascii')
            subprocess.run([sys.executable, '-m', 'pip', '--isolated', 'download',
                            '--disable-pip-version-check', '--no-cache-dir', '--no-deps',
                            '--only-binary=:all:', '--require-hashes', '--index-url',
                            'https://pypi.org/simple', '--dest', str(work), '-r', str(lock)],
                           check=True, timeout=120)
            verify_wheel(work)
            with target.open('xb') as out:
                out.write(bounded(work / VAPID, MAX_ARCHIVE))
    verify_wheel(directory)


def parts(name):
    path = PurePosixPath(name)
    if (path.is_absolute() or not path.parts or '..' in path.parts
            or '\\' in name or ':' in name or '\x00' in name):
        raise ValueError('Unsafe archive member')
    return path.parts


def package_members(archive, package):
    """Return package-relative bytes; never extract an archive member."""
    bounded(archive, MAX_ARCHIVE)
    entries = {}
    total = 0

    def add(name, size, read):
        nonlocal total
        if name in entries or size < 0 or total + size > MAX_TOTAL or len(entries) >= MAX_FILES:
            raise ValueError('Duplicate or oversized package inventory')
        raw = read(size + 1)
        if len(raw) != size:
            raise ValueError('Truncated or oversized member')
        entries[name] = raw
        total += size

    if archive.suffix == '.whl':
        with zipfile.ZipFile(archive) as z:
            if len(z.infolist()) > MAX_FILES:
                raise ValueError('Too many wheel entries')
            for member in z.infolist():
                p = parts(member.filename)
                if p[0] != package or member.is_dir():
                    continue
                if len(p) < 2 or (member.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError('Unsafe wheel package entry')
                with z.open(member) as stream:
                    add('/'.join(p[1:]), member.file_size, stream.read)
    else:
        with tarfile.open(archive, 'r:gz') as t:
            for index, member in enumerate(t):
                if index >= MAX_FILES:
                    raise ValueError('Too many source entries')
                p = parts(member.name)
                # Standard sdist root, with either flat or src package layout.
                q = p[1:]
                if q[:1] == ('src',):
                    q = q[1:]
                if q[:1] != (package,) or member.isdir():
                    continue
                if len(q) < 2 or not member.isfile():
                    raise ValueError('Unsafe source package entry')
                with t.extractfile(member) as stream:
                    add('/'.join(q[1:]), member.size, stream.read)
    if '__init__.py' not in entries:
        raise ValueError('Expected source package missing')
    return entries


def compare_package(archive, package, installed):
    source = package_members(archive, package)
    if not installed.is_dir() or installed.is_symlink():
        raise ValueError('Installed package missing or redirected')
    actual = {}
    total = 0
    remaining = list(installed.iterdir())
    while remaining:
        path = remaining.pop()
        if path.is_symlink():
            raise ValueError('Redirected installed package entry')
        relative = path.relative_to(installed)
        if path.is_dir():
            remaining.extend(path.iterdir())
            continue
        if '__pycache__' in relative.parts and path.suffix == '.pyc':
            continue
        if not path.is_file() or len(actual) >= MAX_FILES:
            raise ValueError('Unsupported installed package inventory')
        name = relative.as_posix()
        raw = bounded(path, MAX_TOTAL - total)
        total += len(raw)
        if name not in source or raw != source[name]:
            raise ValueError('Installed file does not match source: ' + package + '/' + name)
        actual[name] = digest(raw)
    if '__init__.py' not in actual:
        raise ValueError('Installed package has no source entry point')
    omitted = sorted(source.keys() - actual.keys())
    if archive.suffix == '.whl' and omitted:
        raise ValueError('Wheel package files missing from installation')
    return {'matched_files': dict(sorted(actual.items())), 'source_only_files': omitted,
            'archive_sha256': digest(bounded(archive, MAX_ARCHIVE))}


def compare(directory):
    verify_wheel(directory)
    report = {}
    for name, version, package, archive in PACKAGES:
        dist = metadata.distribution(name)
        if dist.version != version:
            raise ValueError('Unexpected installed package version: ' + name)
        report[name] = {'version': version, 'archive': archive,
                        **compare_package(directory / archive, package, Path(dist.locate_file(package)))}
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('fetch-wheel', 'verify-wheel', 'compare'))
    parser.add_argument('directory', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == 'compare':
            print(json.dumps(compare(args.directory), sort_keys=True, indent=2))
        else:
            (fetch_wheel if args.action == 'fetch-wheel' else verify_wheel)(args.directory)
    except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
        print('MPL correspondence refused: ' + str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
