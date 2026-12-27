"""Repackage the already verified AMD64 runtime. Never unpack arbitrary TAR paths."""
from pathlib import PurePosixPath
import json
import posixpath
import re
import shutil
import tarfile

LIB = 'usr/lib/x86_64-linux-gnu/'
LOADER = 'ld-linux-x86-64.so.2'
PYTHON = 'python3.13'
BINS = {'runtime/bin/' + name for name in (LOADER, PYTHON)}
# Shared libraries needed by CPython, its extensions and the pinned wheels.
LIBRARY = re.compile(r'lib(c|m|dl|util|pthread|resolv|rt|gcc_s|stdc\+\+|atomic|ffi|ssl|crypto|sqlite3|z|bz2|lzma|expat|uuid|readline|tinfo|ncursesw|crypt|nss_files|nss_dns|gdbm|db-5\.3)\.so(?:\.\d+)*')


def destination(name):
    if name == 'usr/local/bin/' + PYTHON or name == LIB + LOADER:
        return 'runtime/bin/' + name.split('/')[-1]
    if name == 'usr/local/lib/libpython3.13.so.1.0':
        return 'runtime/lib/libpython3.13.so.1.0'
    if name.startswith(LIB) and LIBRARY.fullmatch(name[len(LIB):]):
        return 'runtime/lib/' + name[len(LIB):]
    if name.startswith('usr/local/lib/python3.13/') and not name.endswith('.pyc'):
        return 'runtime/' + name[len('usr/local/'):]
    if name.startswith(('app/kidontrack/', 'app/windows/')):
        return 'runtime/lib/python3.13/site-packages/' + name[4:]
    if name.startswith('usr/share/zoneinfo/'):
        return 'runtime/zoneinfo/' + name[len('usr/share/zoneinfo/'):]
    if name == 'etc/ssl/openssl.cnf':
        return 'runtime/openssl.cnf'
    if name == 'etc/ssl/certs/ca-certificates.crt':
        return 'runtime/ca-certificates.crt'


def stage_runtime(image, root):
    # No links, special modes, file ownership or device nodes from the image.
    # Materialize versioned SONAME links only within the selected library set.
    aliases = {}
    total = 0
    with tarfile.open(image) as saved:
        record, = json.load(saved.extractfile('manifest.json'))
        for layer in record['Layers']:
            with saved.extractfile(layer) as stream, tarfile.open(fileobj=stream, mode='r|*') as tar:
                for item in tar:
                    name = item.name.removeprefix('./')
                    if item.isdir():
                        continue
                    if any(part in ('', '.', '..') for part in name.split('/')):
                        raise ValueError('Unsafe layer path')
                    target = destination(name)
                    if not target:
                        continue
                    if PurePosixPath(name).name.startswith('.wh.'):
                        raise ValueError('Unsupported runtime deletion')
                    if item.issym() and name.startswith(LIB) and LIBRARY.fullmatch(name[len(LIB):]):
                        if not LIBRARY.fullmatch(item.linkname):
                            raise ValueError('Unsafe library alias')
                        aliases[target] = 'runtime/lib/' + item.linkname
                        continue
                    if (item.issym() or item.islnk()) and name.startswith('usr/share/zoneinfo/'):
                        if name == 'usr/share/zoneinfo/localtime' and item.linkname == '/etc/localtime':
                            continue  # Never take time zone data from the host.
                        path = posixpath.normpath(posixpath.join(posixpath.dirname(name) if item.issym() else '',
                                                               item.linkname))
                        if not path.startswith('usr/share/zoneinfo/'):
                            raise ValueError('Unsafe time zone alias')
                        aliases[target] = destination(path)
                        continue
                    if not item.isfile():
                        raise ValueError('Unsupported runtime entry')
                    total += item.size
                    if total > 512 * 1024**2:
                        raise ValueError('Oversized runtime')
                    path = root / target
                    path.parent.mkdir(parents=True, exist_ok=True)
                    aliases.pop(target, None)
                    with tar.extractfile(item) as source, path.open('wb') as output:
                        shutil.copyfileobj(source, output, 1024 * 1024)
    for target, real in aliases.items():
        seen = {target}
        while real in aliases:
            if real in seen:
                raise ValueError('Circular alias')
            seen.add(real)
            real = aliases[real]
        if target.startswith('runtime/zoneinfo/') and (root / real).is_dir():
            continue  # POSIX directory aliases are not needed by zoneinfo.
        if not (root / real).is_file():
            raise ValueError('Missing library or time zone: ' + real)
        (root / target).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / real, root / target)
    for path in BINS | {'runtime/lib/libpython3.13.so.1.0', 'runtime/lib/libc.so.6',
                        'runtime/lib/libsqlite3.so.0', 'runtime/ca-certificates.crt',
                        'runtime/zoneinfo/UTC', 'runtime/openssl.cnf',
                        'runtime/zoneinfo/Europe/Brussels', 'runtime/lib/python3.13/site-packages/kidontrack/app.py'}:
        if not (root / path).is_file():
            raise ValueError('Missing runtime component: ' + path)
