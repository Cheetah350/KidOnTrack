"""Recheck retained source bytes against trusted acquisition receipts and exact image inventories.

Run on the distribution build host, not on the family server. This verifies
retention, not publisher authentication, reproducible builds or license clearance.
"""
import argparse
import csv
import json
from pathlib import Path
import re

from debian_sources import plan, sha, verify_set

ROOT = Path(__file__).resolve().parents[1]
HEX40 = re.compile(r'[0-9a-f]{40}')
HEX64 = re.compile(r'[0-9a-f]{64}')
CORE = {'giflib', 'leptonica', 'libjpeg', 'libpng', 'libtiff', 'libwebp',
        'openlibm', 'tesseract', 'zlib'}


def directory(path):
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f'Missing or redirected directory: {path.name}')
    return path


def receipt(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError(f'Missing or invalid receipt: {path.name}')
    return path.read_text(encoding='utf-8')


def verify_debian_indexes(output, phase):
    receipts = output / 'receipts'
    indexes = directory(directory(output / 'source-indexes') / phase)
    metadata = directory(receipts / f'debian-{phase}-metadata')
    # The receipt is trusted acquisition evidence, not a new verification of
    # the Debian archive signature. Refuse even a partially lost receipt set.
    metadata_names = set()
    for line in receipt(receipts / f'debian-{phase}-metadata.sha256').splitlines():
        digest, size, name = line.split()
        if (not HEX64.fullmatch(digest) or not re.fullmatch(r'[1-9][0-9]{0,15}', size)
                or not re.fullmatch(r'[A-Za-z0-9_.%+-]+_InRelease', name) or name in metadata_names):
            raise ValueError('Invalid Debian InRelease receipt')
        member = metadata / name
        if (member.is_symlink() or not member.is_file() or member.stat().st_size != int(size)
                or sha(member) != digest):
            raise ValueError('Changed or missing Debian InRelease metadata')
        metadata_names.add(name)
    if not metadata_names or metadata_names != {p.name for p in metadata.iterdir()}:
        raise ValueError('Incomplete Debian InRelease metadata set')
    names = set()
    for line in receipt(receipts / f'debian-{phase}-source-indexes.sha256').splitlines():
        digest, name = line.split()
        if (not HEX64.fullmatch(digest) or not re.fullmatch(r'[A-Za-z0-9_.%+-]+_Sources[A-Za-z0-9.]*', name)
                or name in names or sha(indexes / name) != digest):
            raise ValueError('Changed or invalid Debian source index')
        names.add(name)
    if not names or names != {p.name for p in indexes.iterdir()}:
        raise ValueError('Incomplete Debian source index set')


def verify_debian(output, inventory):
    rows = plan(inventory)
    expected = {(r['source'], r['version']): r for r in rows}
    receipts = directory(output / 'receipts')
    sources = directory(output / 'debian-sources')
    authenticated = {}
    for phase in ('current', 'snapshot'):
        path = receipts / f'debian-{phase}.json'
        if not path.exists() and not path.is_symlink():
            continue
        seen = set()
        for row in json.loads(receipt(path)):
            identity = (row['source'], row['version'])
            if identity not in expected or identity in seen or row['binaries'] != expected[identity]['binaries']:
                raise ValueError('Debian receipt inventory mismatch')
            seen.add(identity)
            if 'error' in row:
                continue
            if row['retrieval'] == 'apt-download':
                if identity in authenticated and authenticated[identity]['files'] != row['files']:
                    raise ValueError('Conflicting Debian download receipts')
                authenticated[identity] = row
            elif row['retrieval'] != 'preexisting-checksum-only':
                raise ValueError('Unknown Debian retrieval status')
        if seen != set(expected):
            raise ValueError('Incomplete Debian receipt inventory')
        verify_debian_indexes(output, phase)
    if set(authenticated) != set(expected):
        raise ValueError('Missing authenticated Debian download receipt')
    directories = set()
    count = 0
    for i, row in enumerate(rows):
        name = f'{i:04d}-{row["source"]}'
        saved = authenticated[row['source'], row['version']]
        if saved['directory'] != name:
            raise ValueError('Debian source directory mismatch')
        actual = verify_set(sources / name, row['source'], row['version'])
        if actual != saved['files']:
            raise ValueError('Debian source bytes differ from acquisition receipt')
        directories.add(name)
        count += len(actual)
    if {p.name for p in sources.iterdir()} != directories:
        raise ValueError('Unexpected Debian source directory')
    return {'source_sets': len(rows), 'files': count}


def ocr_registry():
    # The collector and verifier share one pinned source policy.
    lines = (ROOT / 'scripts/ocr/source-repositories.tsv').read_text(encoding='utf-8').splitlines()
    expected = {}
    for line in lines:
        name, url, commit = line.split()
        if name in expected or not re.fullmatch(r'[a-z0-9-]+', name) or not HEX40.fullmatch(commit):
            raise ValueError('Invalid OCR source registry')
        expected[name] = (url, commit)
    if not CORE | {'tesseract-js-core', 'tesseract-js', 'pdf-js'} <= set(expected):
        raise ValueError('Incomplete OCR source registry')
    return expected


def verify_ocr(output):
    expected = ocr_registry()
    receipts = directory(output / 'receipts')
    sources = directory(output / 'ocr-sources')
    rows = csv.DictReader(receipt(receipts / 'ocr-source-archives.tsv').splitlines(), delimiter='\t')
    seen = set()
    count = 0
    for row in rows:
        name = row['name']
        if (name not in expected or name in seen or (row['upstream'], row['commit']) != expected[name]
                or row['status'] != 'verified-fetch' or not HEX40.fullmatch(row['tree'])
                or not HEX64.fullmatch(row['sha256'])):
            raise ValueError('OCR receipt identity mismatch')
        archive = sources / (name + '.tar.gz')
        if sha(archive) != row['sha256'] or archive.stat().st_size != int(row['bytes']) or archive.stat().st_size == 0:
            raise ValueError('OCR archive differs from acquisition receipt')
        seen.add(name)
        count += archive.stat().st_size
    if seen != set(expected) or {p.name for p in sources.iterdir()} != {n + '.tar.gz' for n in expected}:
        raise ValueError('Incomplete or unexpected OCR archive set')
    core = {}
    unresolved = []
    for line in receipt(receipts / 'ocr-gitlinks.tsv').splitlines():
        owner, identity, path = line.split('\t')
        mode, kind, commit = identity.split()
        if owner not in expected or (mode, kind) != ('160000', 'commit') or not HEX40.fullmatch(commit):
            raise ValueError('Invalid OCR gitlink receipt')
        if owner == 'tesseract-js-core':
            name = path.removeprefix('third_party/')
            if name not in CORE or name in core or path != 'third_party/' + name or expected[name][1] != commit:
                raise ValueError('Unexpected OCR core gitlink')
            core[name] = commit
        else:
            unresolved.append({'repository': owner, 'path': path, 'commit': commit})
    if set(core) != CORE:
        raise ValueError('Missing OCR core gitlink receipt')
    return {'archives': len(seen), 'bytes': count, 'core_gitlinks': len(core),
            'other_gitlinks_not_verified': unresolved}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind', choices=('debian', 'ocr'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--inventory', type=Path)
    args = parser.parse_args()
    try:
        output = directory(args.output)
        if args.kind == 'debian':
            if args.inventory is None:
                parser.error('--inventory is required for Debian')
            report = verify_debian(output, args.inventory)
        else:
            report = verify_ocr(output)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f'Source retention check failed: {error}\n')
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
