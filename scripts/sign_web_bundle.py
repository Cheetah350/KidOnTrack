"""Offline Ed25519 tooling for the RC1 web shell; not a runtime trust policy."""
import argparse
import base64
import getpass
from pathlib import Path
import re
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

FORMAT = 'kidontrack-web-shell-ed25519-v1'
DOMAIN = b'KidOnTrack web shell signature v1\x00'
HEX = re.compile(r'[0-9a-f]{64}')
# Preserve the documented direct-script CLI as well as module imports.
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kidontrack.web_bundle import (MAX_BYTES, asset_path, build_manifest, canonical,
                                 digest, local_file, read_bounded, unique_json)


def manifest_for(static_root):
    return build_manifest(static_root)[0]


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
