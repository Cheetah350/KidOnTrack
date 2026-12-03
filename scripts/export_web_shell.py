"""Export only independently signed shell bytes into a strict native package directory."""
import argparse
import os
from pathlib import Path
import re
import shutil
import tempfile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from scripts import sign_web_bundle as signer

HEADER = 'KOT-SHELL-PACKAGE-1'


def safe_url(url):
    if len(url) > 1024 or not re.fullmatch(r'/[A-Za-z0-9_./?=&-]*', url):
        raise ValueError('Unsupported native asset URL')
    path, sep, query = url.partition('?')
    if sep and (not query or '?' in query):
        raise ValueError('Unsupported native asset query')
    if path in ('/', '/manifest.webmanifest') and sep:
        raise ValueError('Unexpected native root query')
    return signer.asset_path(url)


def export(static_root, envelope, public_key, expected_key, expected_bundle, destination):
    root = Path(static_root).resolve(strict=True)
    destination = Path(destination)
    destination = destination.parent.resolve(strict=True) / destination.name
    if destination.is_relative_to(root) or os.path.lexists(destination):
        raise ValueError('Use a new destination outside the static tree')
    manifest = signer.manifest_for(root)
    signer.verify(manifest['bundle_id'], envelope, public_key, expected_key, expected_bundle)
    assets = manifest['assets']
    lines = [HEADER, expected_bundle, expected_key, envelope['signature'], manifest['worker_sha256'], str(len(assets))]
    staged = Path(tempfile.mkdtemp(prefix='.kot-shell-', dir=destination.parent))
    try:
        (staged / 'assets').mkdir()
        for entry in assets:
            url = entry['url']
            raw = signer.read_bounded(signer.local_file(root, safe_url(url)), entry['bytes'])
            if len(raw) != entry['bytes'] or signer.digest(raw) != entry['sha256']:
                raise ValueError('Candidate changed during export')
            with (staged / 'assets' / signer.digest(url.encode('ascii'))).open('xb') as stream:
                stream.write(raw)
            lines.append(f"{entry['bytes']} {entry['sha256']} {url}")
        worker = signer.read_bounded(signer.local_file(root, 'sw.js'), signer.MAX_BYTES)
        if signer.digest(worker) != manifest['worker_sha256']:
            raise ValueError('Worker changed during export')
        (staged / 'worker.js').write_bytes(worker)
        (staged / 'manifest.kot').write_bytes(('\n'.join(lines)+'\n').encode('ascii'))
        # Release staging directory is operator-controlled; no overwrite of a
        # previously exported package. Native installation re-verifies bytes.
        if os.path.lexists(destination):
            raise ValueError('Destination already exists')
        staged.rename(destination)
    finally:
        if staged.exists():
            shutil.rmtree(staged)
    return destination


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--static-root', type=Path, required=True)
    p.add_argument('--signature', type=Path, required=True)
    p.add_argument('--public-key', type=Path, required=True)
    p.add_argument('--expected-key-sha256', required=True)
    p.add_argument('--expected-bundle-id', required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    try:
        envelope = signer.unique_json(signer.read_bounded(args.signature, 4096))
        public_key = serialization.load_pem_public_key(signer.read_bounded(args.public_key, 16384))
        export(args.static_root, envelope, public_key, args.expected_key_sha256, args.expected_bundle_id, args.output)
    except (ValueError, TypeError, OSError, InvalidSignature):
        p.exit(2, 'Signed shell export refused. Check trusted pins and candidate bytes.\n')
    print('Verified native package exported:', args.expected_bundle_id)


if __name__ == '__main__':
    main()
