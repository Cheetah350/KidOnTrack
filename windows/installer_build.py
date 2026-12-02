"""Validate independent Windows publish trees before an explicit local installer build.

No downloads, signing, installation, profile reads or CI invocation.
"""
import argparse
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ROLES = {
    'server': ('KidOnTrack.Server.exe', 'KidOnTrack.Backend/KidOnTrack.Backend.exe'),
    'client': ('KidOnTrack.Client.exe', 'KidOnTrack.Discovery/KidOnTrack.Discovery.exe'),
}
NOTICES = ('LICENSE', 'THIRD-PARTY-NOTICES.md')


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
    root = Path(root)
    if not root.is_dir() or reparse(root) or reparse(root.parent):
        raise ValueError('Publish directory missing or redirected')
    # Explicit directory traversal propagates every access failure and refuses
    # a link/junction before descending into it. pathlib.rglob may hide errors.
    remaining = [root]
    while remaining:
        directory = remaining.pop()
        for path in directory.iterdir():
            if reparse(path):
                raise ValueError('Redirected publish entry')
            name = path.name.lower()
            if (name in {'.env', 'origin.txt', 'erase.pending', 'server-key.pem', 'trust.cer'}
                    or directory == root and name in {'config.json', 'webview', 'data', 'backups', 'profiles'}
                    or name.startswith('.env.') or name.endswith(('.sqlite', '.sqlite3', '.db',
                        '.sqlite-wal', '.sqlite-shm', '.sqlite3-wal', '.sqlite3-shm',
                        '.db-wal', '.db-shm', '.pfx', '.p12', '.key'))):
                raise ValueError('Possible profile data in publish tree')
            if path.is_dir():
                remaining.append(path)
            elif not path.is_file():
                raise ValueError('Unsupported publish entry')
    opposite = 'client' if role == 'server' else 'server'
    for name in ROLES[opposite]:
        if (root / name).exists() or (root / name.split('/')[0]).exists():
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
        if args.compiler:
            if os.name != 'nt' or not args.compiler.is_absolute() or args.compiler.name.lower() != 'iscc.exe' or not args.compiler.is_file():
                raise ValueError('Use an absolute trusted ISCC.exe path on Windows')
            for role in roles:
                subprocess.run([str(args.compiler), '/DValidatedPublish=1',
                                str(ROOT / 'windows' / 'installers' / (role + '.iss'))],
                               cwd=ROOT, check=True)
        print('Independent publish trees validated' + ('; unsigned installers built' if args.compiler else ''))
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print('Installer preparation refused: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
