"""Deliver the pinned upstream Python source tree corresponding to py-vapid 1.9.6."""
import argparse
import gzip
import hashlib
import io
from pathlib import Path
from runpy import run_path
import tarfile

UPSTREAM = 'https://github.com/web-push-libs/vapid.git'
COMMIT = 'e6a361e9f91c696b11b7cc58a152eb2d7f85e6e5'
TREE = 'f84db3b0a8924609434bdc116c915df91730ace2'
ARCHIVE = 'py-vapid-1.9.6-upstream.tar.gz'
PREFIX = 'py-vapid-1.9.6/'
LIMIT = 1024 * 1024
FILES = {
    '.coveragerc': '4623533e038fa78d652fbaa6c0378bba483b513e',
    '.gitignore': '973cdb24d19f24e6d83a9717cfecfc452989001d',
    'LICENSE': 'a612ad9813b006ce81d1ee438dd784da99a54007',
    'MANIFEST.in': '2c3249aafe4a88893c07b6228f7c9aa8d7130a3e',
    'README.md': 'ece17a32301d401e6d7764d906e040c8853d514e',
    'README.rst': '37b49ae81e3c330ff4c10f95a1f6e5db3518090b',
    'claims.json': 'a5bc959d4ccc0c6ec9b9e6f4287f620f7e0fa349',
    'py_vapid/__init__.py': '94d1113331c78cf01c06a0f0225258e9d243eb4f',
    'py_vapid/jwt.py': '9fb394a7015826851d35effd08c038eeea6f5b09',
    'py_vapid/main.py': '3111b57b54728bf33e24e3b457248f2d89138e17',
    'py_vapid/tests/test_vapid.py': '59b78ae9bb9bf8b867a2fc66bed9d47572556311',
    'py_vapid/utils.py': 'c996d70eaca5e0d8e99c9dc4687dbe078110576b',
    'pyproject.toml': '56eeec7e7dd01852ff357578362438fabb918c67',
    'requirements.txt': '7aa059c6d560df2bcc060a690c62e467f900c67e',
    'setup.cfg': 'c26315690ced840d5d34eea548e68a2cb36f3c39',
    'test-requirements.txt': 'bfce84f3c93ae092e92065140f5af337847cf399',
    'upload.sh': '86aa144b2c846bf9a4c36374539eefd75d4f9a0e',
}


def blob(raw):
    return hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw, usedforsecurity=False).hexdigest()


def verify_archive(archive, expected=FILES):
    if archive.is_symlink() or not archive.is_file() or archive.stat().st_size > LIMIT:
        raise ValueError('Missing or oversized py-vapid source archive')
    seen = set()
    total = 0
    with tarfile.open(archive, 'r:gz') as source:
        for member in source:
            name = member.name.removeprefix(PREFIX)
            if (not member.name.startswith(PREFIX) or name not in expected or name in seen
                    or not member.isfile() or not 0 <= member.size <= LIMIT - total):
                raise ValueError('Unexpected py-vapid source member')
            with source.extractfile(member) as stream:
                raw = stream.read(member.size + 1)
            if len(raw) != member.size or blob(raw) != expected[name]:
                raise ValueError('py-vapid upstream source bytes differ')
            seen.add(name)
            total += member.size
    if seen != set(expected):
        raise ValueError('Incomplete py-vapid upstream Python tree')


def archive_tree(output, read_blob, expected=FILES):
    with output.open('xb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', filename='', mtime=0) as zipped:
        with tarfile.open(fileobj=zipped, mode='w') as archive:
            for name, identity in sorted(expected.items()):
                content = read_blob(identity)
                if len(content) > LIMIT or blob(content) != identity:
                    raise ValueError('Unexpected upstream Git blob')
                info = tarfile.TarInfo(PREFIX + name)
                info.size = len(content)
                info.mode = 0o644
                archive.addfile(info, io.BytesIO(content))
    verify_archive(output, expected)


def verify(directory):
    helper = run_path(str(Path(__file__).with_name('verify_mpl_runtime.py')))
    helper['verify_wheel'](directory)
    archive = directory / ARCHIVE
    verify_archive(archive)
    source = helper['package_members'](archive, 'py_vapid')
    wheel = helper['package_members'](directory / helper['VAPID'], 'py_vapid')
    if any(source.get(name) != raw for name, raw in wheel.items()):
        raise ValueError('py-vapid wheel package differs from pinned upstream Python source')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    verify(args.directory)
    print('py-vapid pinned upstream Python source and wheel correspondence: PASS')


if __name__ == '__main__':
    main()
