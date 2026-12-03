"""Offline Ed25519 tooling for the RC1 web shell; not a runtime trust policy."""
import argparse
import base64
import getpass
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

FORMAT = 'kidontrack-web-shell-ed25519-v1'
DOMAIN = b'KidOnTrack web shell signature v1\x00'
HEX = re.compile(r'[0-9a-f]{64}')
MAX_BYTES = 8 * 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode('ascii')


def unique_json(data):
    def pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                raise ValueError('Duplicate JSON key')
            out[key] = value
        return out
    return json.loads(data, object_pairs_hook=pairs)


def read_bounded(path, maximum):
    if not path.is_file():
        raise ValueError('Expected regular file')
    with path.open('rb') as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError('File exceeds size limit')
    return data


def local_file(root, relative):
    path = root / relative
    # No redirected asset paths: do not read external files from candidate tree.
    current = root
    for part in Path(relative).parts:
        if part in ('..', '.', ''):
            raise ValueError('Invalid asset path')
        current = current / part
        if current.is_symlink():
            raise ValueError('Redirected asset path')
    if not path.resolve().is_relative_to(root):
        raise ValueError('Asset outside root')
    return path


def asset_path(url):
    if not isinstance(url, str) or not re.fullmatch(r'/[\x21-\x7e]*', url) or url.startswith('//'):
        raise ValueError('Invalid asset URL')
    parsed = urlsplit(url)
    if parsed.scheme or parsed.netloc or parsed.fragment or '\\' in parsed.path or '%' in parsed.path:
        raise ValueError('Invalid asset URL')
    if parsed.path + ('?' + parsed.query if parsed.query else '') != url:
        raise ValueError('Noncanonical asset URL')
    if parsed.path == '/':
        return 'index.html'
    if parsed.path == '/manifest.webmanifest':
        return 'manifest.webmanifest'
    if not parsed.path.startswith('/static/'):
        raise ValueError('Nonpublic asset URL')
    relative = parsed.path.removeprefix('/static/')
    if any(part in ('', '.', '..') for part in relative.split('/')):
        raise ValueError('Invalid asset path')
    return relative


def manifest_for(static_root):
    root = Path(static_root).resolve(strict=True)
    paths = unique_json(read_bounded(local_file(root, 'shell-assets.json'), 64 * 1024))
    if not isinstance(paths, list) or not 1 <= len(paths) <= 256:
        raise ValueError('Invalid shell inventory')
    entries, seen, total = [], set(), 0
    for url in paths:
        relative = asset_path(url)
        if url in seen:
            raise ValueError('Duplicate asset URL')
        seen.add(url)
        data = read_bounded(local_file(root, relative), MAX_BYTES - total)
        total += len(data)
        entries.append({'url': url, 'bytes': len(data), 'sha256': digest(data)})
    if '/' not in seen:
        raise ValueError('Missing shell root')
    worker = read_bounded(local_file(root, 'sw.js'), MAX_BYTES)
    worker.decode('utf-8')
    if b'\r' in worker:
        raise ValueError('Worker must use LF line endings')
    content = {'protocol': 1, 'assets': entries, 'worker_sha256': digest(worker)}
    return {**content, 'bundle_id': digest(canonical(content))}


def fingerprint(key):
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('Expected Ed25519 public key')
    return digest(key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


def payload(identity):
    if not isinstance(identity, str) or not HEX.fullmatch(identity):
        raise ValueError('Invalid bundle identity')
    return DOMAIN + bytes.fromhex(identity)


def sign(identity, key):
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError('Expected Ed25519 private key')
    return {'format': FORMAT, 'bundle_id': identity, 'key_sha256': fingerprint(key.public_key()),
            'signature': base64.b64encode(key.sign(payload(identity))).decode('ascii')}


def verify(identity, envelope, key, expected_key, expected_bundle):
    if not isinstance(envelope, dict) or set(envelope) != {'format', 'bundle_id', 'key_sha256', 'signature'}:
        raise ValueError('Invalid signature envelope')
    payload(identity)
    if identity != expected_bundle or envelope['bundle_id'] != identity or envelope['format'] != FORMAT:
        raise ValueError('Unexpected bundle identity or format')
    if fingerprint(key) != expected_key or envelope['key_sha256'] != expected_key:
        raise ValueError('Unexpected signing key')
    if not isinstance(envelope['signature'], str) or len(envelope['signature']) != 88:
        raise ValueError('Invalid signature encoding')
    raw = base64.b64decode(envelope['signature'], validate=True)
    if len(raw) != 64 or base64.b64encode(raw).decode('ascii') != envelope['signature']:
        raise ValueError('Invalid signature encoding')
    key.verify(raw, payload(identity))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for command in ('sign', 'verify'):
        p = sub.add_parser(command)
        p.add_argument('--static-root', type=Path, required=True)
        p.add_argument('--signature', type=Path, required=True)
        if command == 'sign':
            p.add_argument('--private-key', type=Path, required=True)
            p.add_argument('--ask-passphrase', action='store_true')
        else:
            p.add_argument('--public-key', type=Path, required=True)
            p.add_argument('--expected-key-sha256', required=True)
            p.add_argument('--expected-bundle-id', required=True)
    args = parser.parse_args(argv)
    try:
        identity = manifest_for(args.static_root)['bundle_id']
        if args.command == 'sign':
            key_path = args.private_key.resolve(strict=True)
            repo = Path(__file__).resolve().parents[1]
            if key_path.is_relative_to(repo) or key_path.is_relative_to(args.static_root.resolve().parent):
                raise ValueError('Private key must be outside source and candidate trees')
            password = getpass.getpass('Signing key passphrase: ').encode() if args.ask_passphrase else None
            key = serialization.load_pem_private_key(read_bounded(key_path, 16384), password=password)
            envelope = sign(identity, key)
            with args.signature.open('xb') as stream:
                stream.write(canonical(envelope) + b'\n')
            print('Bundle:', identity, '\nSigning key SHA-256:', envelope['key_sha256'])
        else:
            key = serialization.load_pem_public_key(read_bounded(args.public_key, 16384))
            envelope = unique_json(read_bounded(args.signature, 4096))
            verify(identity, envelope, key, args.expected_key_sha256, args.expected_bundle_id)
            print('Verified bundle:', identity)
        return 0
    except (ValueError, TypeError, OSError, InvalidSignature):
        print('Web shell signing/verification failed; check files, trust pins and exact bundle.')
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
