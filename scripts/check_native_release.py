"""Verify native Release staging offline before platform packaging.

Uses the same independent Ed25519 pins as the native runtimes. Debug-only
fixtures may omit OCR; Release must include the complete authenticated pack.
No network, signing key, or family data is used.
"""
import argparse
import os
from pathlib import Path
import re
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import prepare_ocr_pack as ocr, sign_web_bundle as signer

INDEX_URL = '/static/ocr-index.kot'
MAX_MANIFEST = 512 * 1024
HEX = re.compile(r'[0-9a-f]{64}')


def require(condition):
    if not condition:
        raise ValueError('Invalid native release staging')


def redirected(path):
    return path.is_symlink() or path.is_junction()


def directory(path):
    require(not redirected(path) and path.is_dir())
    return path


def read(path, maximum):
    require(not redirected(path))
    return signer.read_bounded(path, maximum)


def exact_children(root, expected):
    remaining = set(expected)
    with os.scandir(directory(root)) as entries:
        for entry in entries:
            require(entry.name in remaining)
            remaining.remove(entry.name)
    require(not remaining)


def verify_release(root, raw_key, key_pin, bundle_id, *, expected_lock=None):
    root = directory(Path(root))
    require(all(isinstance(x, str) and HEX.fullmatch(x) for x in (raw_key, key_pin, bundle_id)))
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(raw_key))
    shell = directory(root / 'kot-shell')
    exact_children(shell, {'manifest.kot', 'worker.js', 'assets'})
    assets = directory(shell / 'assets')
    lines = read(shell / 'manifest.kot', MAX_MANIFEST).decode('ascii').split('\n')
    require(len(lines) >= 8 and lines[-1] == '' and lines[0] == 'KOT-SHELL-PACKAGE-1')
    require(lines[1] == bundle_id and lines[2] == key_pin and HEX.fullmatch(lines[4]))
    require(re.fullmatch(r'[1-9][0-9]{0,2}', lines[5]))
    count = int(lines[5])
    require(count <= 256 and len(lines) == count + 7)
    entries, seen, physical, filenames, total = [], set(), set(), set(), 0
    index = None
    for line in lines[6:-1]:
        fields = line.split(' ')
        require(len(fields) == 3)
        size_text, digest, url = fields
        require(re.fullmatch(r'0|[1-9][0-9]{0,7}', size_text) and HEX.fullmatch(digest))
        size = int(size_text)
        relative = signer.asset_path(url)
        require(url not in seen and relative not in physical and size <= signer.MAX_BYTES - total)
        seen.add(url); physical.add(relative); total += size
        entries.append({'url': url, 'bytes': size, 'sha256': digest})
        filenames.add(signer.digest(url.encode('ascii')))
    require('/' in seen and INDEX_URL in seen)
    content = {'protocol': 1, 'assets': entries, 'worker_sha256': lines[4]}
    identity = signer.digest(signer.canonical(content))
    signer.verify(identity, {'format': signer.FORMAT, 'bundle_id': lines[1],
                  'key_sha256': lines[2], 'signature': lines[3]}, key, key_pin, bundle_id)
    exact_children(assets, filenames)
    for entry in entries:
        url = entry['url']
        size = entry['bytes']
        if url == INDEX_URL:
            require(size <= ocr.MAX_INDEX)
        raw = read(assets / signer.digest(url.encode('ascii')), size)
        require(len(raw) == size and signer.digest(raw) == entry['sha256'])
        if url == INDEX_URL:
            index = raw
    worker = read(shell / 'worker.js', signer.MAX_BYTES)
    require(b'\r' not in worker and signer.digest(worker) == lines[4])
    worker.decode('utf-8')
    require(index is not None)
    rows = index.decode('ascii').split('\n')
    require(len(rows) >= 4 and rows[0] == ocr.HEADER and rows[-1] == '')
    require(re.fullmatch(r'[1-9][0-9]?', rows[1]))
    require(int(rows[1]) <= ocr.MAX_FILES and len(rows) == int(rows[1]) + 3)
    parsed = []
    for row in rows[2:-1]:
        fields = row.split(' ')
        require(len(fields) == 3 and re.fullmatch(r'[1-9][0-9]{0,7}', fields[0]))
        parsed.append((fields[2], int(fields[0]), fields[1]))
    # Reuse the canonical inventory grammar, required files and total bounds.
    require(ocr.index_bytes(parsed) == index)
    pack = directory(root / 'kot-ocr')
    groups = {'': set()}
    for name, _, _ in parsed:
        parent, _, child = name.rpartition('/')
        groups.setdefault(parent, set()).add(child)
        if parent:
            groups[''].add(parent)
    for relative, children in groups.items():
        exact_children(pack / relative, children)
    lock = read(Path(expected_lock) if expected_lock is not None else
                Path(__file__).parent / 'ocr' / 'package-lock.json', ocr.MAX_FILE)
    for name, size, digest in parsed:
        raw = read(pack / name, size)
        require(len(raw) == size and signer.digest(raw) == digest)
        if name == 'licenses/dependency-lock.json':
            require(raw == lock)
    return len(parsed)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--assets', type=Path, required=True)
    p.add_argument('--key', required=True)
    p.add_argument('--pin', required=True)
    p.add_argument('--bundle', required=True)
    args = p.parse_args()
    try:
        count = verify_release(args.assets, args.key, args.pin, args.bundle)
    except (ValueError, TypeError, OSError, InvalidSignature):
        p.exit(2, 'Native Release refused: verify the independent pins and complete OCR staging.\n')
    print(f'Native Release staging verified: {count} signed OCR resources')


if __name__ == '__main__':
    main()
