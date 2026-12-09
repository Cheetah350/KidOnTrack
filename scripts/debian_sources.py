"""Collect exact Debian source packages on a trusted build host, never install them.

The input is the five-column dpkg-query inventory of the distributed image.
Configure authenticated deb-src indexes separately (including snapshots if needed).
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

NAME = re.compile(r'[a-z0-9][a-z0-9+.-]*')
VERSION = re.compile(r'[0-9][A-Za-z0-9.+:~\-]*')
FILE = re.compile(r'[A-Za-z0-9][A-Za-z0-9.+_~\-]*')


def plan(inventory):
    groups = {}
    seen = set()
    for line in inventory.read_text(encoding='utf-8').splitlines():
        binary, version, arch, source, revision = line.split('\t')
        if (not NAME.fullmatch(binary.split(':')[0]) or not VERSION.fullmatch(version)
                or not NAME.fullmatch(arch) or not NAME.fullmatch(source)
                or not VERSION.fullmatch(revision) or (binary, arch) in seen):
            raise ValueError('Invalid Debian package identity')
        seen.add((binary, arch))
        groups.setdefault((source, revision), []).append([binary, version, arch])
    if not groups:
        raise ValueError('Empty Debian source inventory')
    return [{'source': s, 'version': v, 'binaries': sorted(groups[s, v])}
            for s, v in sorted(groups)]


def sha(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError('Expected regular Debian source file')
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify_set(directory, source, version):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError('Expected regular Debian source directory')
    dscs = list(directory.glob('*.dsc'))
    if len(dscs) != 1 or dscs[0].is_symlink() or dscs[0].stat().st_size > 1024 * 1024:
        raise ValueError('Expected one bounded DSC')
    fields = {}
    current = None
    for line in dscs[0].read_text(encoding='utf-8').splitlines():
        if line.startswith('-----BEGIN PGP SIGNATURE-----'):
            break
        if line.startswith((' ', '\t')) and current:
            fields[current] += '\n' + line.strip()
        elif re.match(r'^[A-Za-z][A-Za-z0-9-]*:', line):
            current, value = line.split(':', 1)
            if current in fields:
                raise ValueError('Duplicate DSC field')
            fields[current] = value.strip()
        else:
            current = None
    if fields.get('Source') != source or fields.get('Version') != version:
        raise ValueError('DSC source/version mismatch')
    files = {dscs[0].name: sha(dscs[0])}
    for line in fields.get('Checksums-Sha256', '').splitlines():
        if not line:
            continue
        digest, size, name = line.split()
        if not re.fullmatch(r'[0-9a-f]{64}', digest) or not FILE.fullmatch(name) or name in files:
            raise ValueError('Invalid DSC checksum entry')
        path = directory / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size != int(size) or sha(path) != digest:
            raise ValueError('Missing or changed Debian source file')
        files[name] = digest
    if len(files) < 2 or set(files) != {p.name for p in directory.iterdir()}:
        raise ValueError('Incomplete or unexpected Debian source set')
    return dict(sorted(files.items()))


def collect(rows, destination, keep_going=False):
    destination.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink():
        raise ValueError('Redirected source destination')
    results = []
    for i, row in enumerate(rows):
        source, version = row['source'], row['version']
        target = destination / f'{i:04d}-{source}'
        try:
            downloaded = not target.exists()
            uris = []
            if downloaded:
                with tempfile.TemporaryDirectory(prefix='.source-', dir=destination) as tmp:
                    work = Path(tmp) / 'files'
                    work.mkdir()
                    command = ['apt-get', '-o', 'APT::Get::AllowUnauthenticated=false',
                               '-o', 'Acquire::AllowInsecureRepositories=false',
                               '-o', 'Acquire::AllowDowngradeToInsecureRepositories=false',
                               'source', '--download-only', '--only-source', source + '=' + version]
                    # Capture public exact URLs from authenticated indexes. The
                    # actual download and DSC verification remain mandatory.
                    preview = subprocess.check_output([command[0], '--print-uris', *command[1:]],
                                                      cwd=work, timeout=60, text=True)
                    for line in preview.splitlines():
                        if not line.startswith("'https://"):
                            continue
                        parts = shlex.split(line)
                        if len(parts) < 3 or not FILE.fullmatch(parts[1]):
                            continue
                        url = urlsplit(parts[0])
                        if url.scheme == 'https' and url.hostname and not (url.username or url.password or url.query or url.fragment):
                            uris.append({'url': parts[0], 'file': parts[1]})
                    subprocess.run(command, cwd=work, check=True, timeout=600, stdout=sys.stderr)
                    verify_set(work, source, version)
                    work.rename(target)
            results.append({**row, 'directory': target.name, 'files': verify_set(target, source, version),
                            'retrieval': 'apt-download' if downloaded else 'preexisting-checksum-only',
                            'public_source_uris': uris})
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            if not keep_going:
                raise
            results.append({**row, 'error': type(error).__name__})
            print(f'Could not collect {source}={version}: {type(error).__name__}', file=sys.stderr)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inventory', type=Path)
    parser.add_argument('--collect', type=Path, help='Explicitly download exact sources using authenticated apt indexes')
    parser.add_argument('--keep-going', action='store_true', help='Retain successful source sets and report all failures')
    args = parser.parse_args()
    rows = plan(args.inventory)
    result = collect(rows, args.collect, args.keep_going) if args.collect else rows
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1 if any('error' in row for row in result) else 0


if __name__ == '__main__':
    raise SystemExit(main())
