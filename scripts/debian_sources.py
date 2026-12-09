"""Collect exact Debian source packages on a trusted build host, never install them.

The input is the five-column dpkg-query inventory of the distributed image.
Configure authenticated deb-src indexes separately (including snapshots if needed).
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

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


def collect(rows, destination):
    destination.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink():
        raise ValueError('Redirected source destination')
    results = []
    for i, row in enumerate(rows):
        source, version = row['source'], row['version']
        target = destination / f'{i:04d}-{source}'
        downloaded = not target.exists()
        if downloaded:
            with tempfile.TemporaryDirectory(prefix='.source-', dir=destination) as tmp:
                work = Path(tmp) / 'files'
                work.mkdir()
                subprocess.run(['apt-get', '-o', 'APT::Get::AllowUnauthenticated=false',
                                '-o', 'Acquire::AllowInsecureRepositories=false',
                                '-o', 'Acquire::AllowDowngradeToInsecureRepositories=false',
                                'source', '--download-only', '--only-source', source + '=' + version],
                               cwd=work, check=True, timeout=600, stdout=sys.stderr)
                verify_set(work, source, version)
                work.rename(target)
        results.append({**row, 'directory': target.name, 'files': verify_set(target, source, version),
                        'retrieval': 'apt-download' if downloaded else 'preexisting-checksum-only'})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inventory', type=Path)
    parser.add_argument('--collect', type=Path, help='Explicitly download exact sources using authenticated apt indexes')
    args = parser.parse_args()
    rows = plan(args.inventory)
    print(json.dumps(collect(rows, args.collect) if args.collect else rows, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
