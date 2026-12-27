"""Validate independent Windows publish trees before an explicit local installer build.

No downloads, signing, installation, profile reads or CI invocation.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
from runpy import run_path
import stat
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ROLES = {
    'server': ('KidOnTrack.Server.exe', 'KidOnTrack.Backend/KidOnTrack.Backend.exe'),
    'client': ('KidOnTrack.Client.exe', 'KidOnTrack.Discovery/KidOnTrack.Discovery.exe'),
}
NOTICES = ('LICENSE', 'THIRD-PARTY-NOTICES.md', 'licenses/http_ece-1.2.1.txt')
RESERVED_NAMES = {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$'} | {
    prefix + digit for prefix in ('COM', 'LPT') for digit in '123456789¹²³'
}


def validate_name(name):
    if (name.endswith((' ', '.')) or name.split('.')[0].rstrip(' ').upper() in RESERVED_NAMES
            or any(ord(char) < 32 or char in '<>:"/\\|?*' for char in name)):
        raise ValueError('Unsafe Windows publish name')


def reparse(path):
    info = path.lstat()
    return path.is_symlink() or bool(getattr(info, 'st_file_attributes', 0)
                                     & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def is_x64_pe(path):
    with path.open('rb') as stream:
        header = stream.read(64)
        if len(header) != 64 or header[:2] != b'MZ':
            return False
        offset = struct.unpack_from('<I', header, 60)[0]
        if not 64 <= offset <= 1024 * 1024:
            return False
        stream.seek(offset)
        return stream.read(6) == b'PE\x00\x00\x64\x86'


def validate_publish(root, role):
    """Refuse mixed roles, obvious profile data, links and incomplete payloads."""
    if role not in ROLES:
        raise ValueError('Unknown package role')
    root = Path(root).absolute()
    if not root.is_dir() or any(reparse(path) for path in (root, *root.parents)):
        raise ValueError('Publish directory missing or redirected')
    # Explicit directory traversal propagates every access failure and refuses
    # a link/junction before descending into it. pathlib.rglob may hide errors.
    remaining = [root]
    seen = set()
    while remaining:
        directory = remaining.pop()
        for path in directory.iterdir():
            if reparse(path):
                raise ValueError('Redirected publish entry')
            validate_name(path.name)
            key = path.relative_to(root).as_posix().casefold()
            if key in seen:
                raise ValueError('Case-insensitive publish collision')
            seen.add(key)
            name = path.name.lower()
            if (name in {'.env', 'origin.txt', 'erase.pending', 'server-key.pem', 'trust.cer'}
                    or directory == root and name in {'config.json', 'webview', 'data', 'backups', 'profiles', 'profile'}
                    or name.startswith('.env.') or name.endswith(('.sqlite', '.sqlite3', '.db',
                        '.sqlite-wal', '.sqlite-shm', '.sqlite3-wal', '.sqlite3-shm',
                        '.db-wal', '.db-shm', '.sqlite-journal', '.sqlite3-journal', '.db-journal', '.pfx', '.p12', '.key'))):
                raise ValueError('Possible profile data in publish tree')
            if path.is_dir():
                remaining.append(path)
            elif not path.is_file():
                raise ValueError('Unsupported publish entry')
    opposite = 'client' if role == 'server' else 'server'
    for name in ROLES[opposite]:
        if name.casefold() in seen or name.split('/')[0].casefold() in seen:
            raise ValueError('Mixed server/client publish tree')
    for name in ROLES[role]:
        executable = root / name
        if not executable.is_file() or not is_x64_pe(executable):
            raise ValueError('Required x64 executable missing or invalid: ' + name)
    for name in NOTICES:
        path = root / name
        if not path.is_file() or path.read_bytes() != (ROOT / name).read_bytes():
            raise ValueError('Missing or mismatched license notice: ' + name)
    return True


def compile_installers(compiler, roles):
    """Compile the two standalone roles before embedding their exact bytes."""
    output = ROOT / 'out' / 'installers'
    output.mkdir(exist_ok=True)
    if reparse(output):
        raise ValueError('Redirected installer directory')
    digests = []
    targets = list(roles)
    if tuple(roles) == tuple(ROLES):
        targets.append('setup')
    for target in targets:
        label = target.title()
        package = output / f'KidOnTrack-{label}-0.9RC1-x64-unsigned.exe'
        if package.is_symlink() or package.exists() and (reparse(package) or not package.is_file()):
            raise ValueError('Invalid installer destination')
        previous = package.stat().st_mtime_ns if package.exists() else None
        defines = digests if target == 'setup' else ['/DValidatedPublish=1']
        subprocess.run([str(compiler), *defines,
                        str(ROOT / 'windows' / 'installers' / (target + '.iss'))],
                       cwd=ROOT, check=True)
        if (not package.is_file() or reparse(package) or not package.stat().st_size
                or package.stat().st_mtime_ns == previous):
            raise ValueError('Missing or unchanged installer output for ' + label)
        if target != 'setup':
            with package.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            digests.append(f'/D{label}Digest={digest}')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--role', choices=(*ROLES, 'both'), default='both')
    parser.add_argument('--compiler', type=Path,
                        help='Explicit path to a locally trusted ISCC.exe; omit for validation only')
    args = parser.parse_args(argv)
    roles = tuple(ROLES) if args.role == 'both' else (args.role,)
    try:
        # Validate all inputs before invoking any external compiler.
        for role in roles:
            validate_publish(ROOT / 'out' / role, role)
        if args.compiler and (os.name != 'nt' or not args.compiler.is_absolute()
                              or args.compiler.name.lower() != 'iscc.exe' or not args.compiler.is_file()):
            raise ValueError('Use an absolute trusted ISCC.exe path on Windows')
        verify_frozen = run_path(str(ROOT / 'scripts' / 'stage-windows-frozen.py'))['verify_staged']
        for role in roles:
            verify_frozen(ROOT / 'out' / role, role)
        verify_sources = run_path(str(ROOT / 'scripts' / 'stage_mpl_sources.py'))['verify']
        mpl = run_path(str(ROOT / 'scripts' / 'verify_mpl_runtime.py'))
        verify_vapid = run_path(str(ROOT / 'scripts' / 'stage_vapid_source.py'))['verify']
        frozen_mpl = run_path(str(ROOT / 'scripts' / 'verify_windows_mpl.py'))['report']
        for role in roles:
            sources = ROOT / 'out' / role / 'licenses' / 'sources'
            verify_sources(sources)
            mpl['verify_wheel'](sources)
            verify_vapid(sources)
            # This proves correspondence of build inputs, not frozen bytecode.
            report = ROOT / 'out' / role / 'licenses' / 'mpl-build-inputs.json'
            if not report.is_file() or report.stat().st_size > 1024 * 1024:
                raise ValueError('Missing or oversized MPL correspondence report')
            if json.loads(report.read_text(encoding='utf-8-sig')) != mpl['compare'](sources):
                raise ValueError('MPL build inputs changed since staging')
            frozen_report = ROOT / 'out' / role / 'licenses' / 'mpl-frozen.json'
            if not frozen_report.is_file() or frozen_report.stat().st_size > 1024 * 1024:
                raise ValueError('Missing or oversized frozen MPL correspondence report')
            if json.loads(frozen_report.read_text(encoding='utf-8-sig')) != frozen_mpl(ROOT / 'out' / role, role):
                raise ValueError('Frozen MPL modules changed since staging')
        if args.compiler:
            compile_installers(args.compiler, roles)
        print('Independent publish trees validated' + ('; unsigned installers built' if args.compiler else ''))
        return 0
    except (OSError, ValueError, ImportError, subprocess.CalledProcessError) as error:
        print('Installer preparation refused: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
