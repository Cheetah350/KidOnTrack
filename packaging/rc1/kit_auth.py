"""Detached Ed25519 signature of a complete Linux kit, before extraction.

Run from a separately trusted checkout with OpenSSL 3, not from the kit.
No network, installation, key generation or trust-on-first-use.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

FORMAT = 'kidontrack-linux-kit-ed25519-v1'
DOMAIN = b'KidOnTrack Linux install kit v1\x00'
ARCHES = ('amd64', 'arm64')
HEX = re.compile(r'[0-9a-f]{64}')
COMMIT = re.compile(r'[0-9a-f]{40}')
ED25519_SPKI = bytes.fromhex('302a300506032b6570032100')
FIELDS = {'format', 'commit', 'architecture', 'bytes', 'sha256', 'key_sha256'}


def openssl(*args):
    return subprocess.run(['openssl', *map(str, args)], check=True,
                          stdout=subprocess.PIPE, timeout=120).stdout


def fingerprint(key, *, private=False):
    der = openssl('pkey', *([] if private else ['-pubin']), '-in', key,
                  '-pubout', '-outform', 'DER')
    if len(der) != 44 or not der.startswith(ED25519_SPKI):
        raise ValueError('Expected an Ed25519 key')
    return hashlib.sha256(der).hexdigest()


def identity(archive):
    h = hashlib.sha256()
    size = 0
    with archive.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
            size += len(chunk)
    return size, h.hexdigest()


def check_metadata(archive, commit, arch):
    if not COMMIT.fullmatch(commit) or arch not in ARCHES:
        raise ValueError('Invalid expected commit or architecture')
    with zipfile.ZipFile(archive) as kit:
        names = kit.namelist()
        image = 'kidontrack-v0.9RC1-' + arch + '.tar'
        if (len(names) != len(set(names)) or image not in names
                or any(n.startswith('kidontrack-v0.9RC1-') and n.endswith('.tar')
                       and n != image for n in names)
                or kit.getinfo('COMMIT.txt').file_size != 41
                or kit.read('COMMIT.txt') != (commit + '\n').encode()):
            raise ValueError('Kit metadata does not match expected commit/architecture')


def payload(fields):
    return DOMAIN + json.dumps(fields, sort_keys=True, separators=(',', ':')).encode('ascii')


def sign(archive, signature, key, commit, arch):
    if key.resolve(strict=True).is_relative_to(Path(__file__).resolve().parents[2]):
        raise ValueError('Private key must be outside source checkout')
    check_metadata(archive, commit, arch)
    pin = fingerprint(key, private=True)
    size, digest = identity(archive)
    fields = {'format': FORMAT, 'commit': commit, 'architecture': arch,
              'bytes': size, 'sha256': digest, 'key_sha256': pin}
    with tempfile.TemporaryDirectory(prefix='kot-kit-sign-') as tmp:
        data = Path(tmp) / 'payload'
        data.write_bytes(payload(fields))
        raw = openssl('pkeyutl', '-sign', '-rawin', '-inkey', key, '-in', data)
    if len(raw) != 64:
        raise ValueError('Invalid signature length')
    with signature.open('x', encoding='ascii') as out:
        json.dump({**fields, 'signature': base64.b64encode(raw).decode('ascii')},
                  out, sort_keys=True, separators=(',', ':'))
        out.write('\n')
    return fields


def unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('Duplicate signature field')
        out[key] = value
    return out


def verify(archive, signature, key, commit, arch, pin):
    if not COMMIT.fullmatch(commit) or arch not in ARCHES or not HEX.fullmatch(pin):
        raise ValueError('Invalid independent trust inputs')
    with signature.open('rb') as stream:
        raw_envelope = stream.read(4097)
    if len(raw_envelope) > 4096:
        raise ValueError('Oversized signature')
    envelope = json.loads(raw_envelope, object_pairs_hook=unique_pairs)
    if not isinstance(envelope, dict) or set(envelope) != FIELDS | {'signature'}:
        raise ValueError('Invalid signature envelope')
    fields = {k: envelope[k] for k in FIELDS}
    if (fields['format'] != FORMAT or fields['commit'] != commit
            or fields['architecture'] != arch or fields['key_sha256'] != pin
            or type(fields['bytes']) is not int or fields['bytes'] <= 0
            or not isinstance(fields['sha256'], str) or not HEX.fullmatch(fields['sha256'])
            or fingerprint(key) != pin):
        raise ValueError('Unexpected kit identity or signing key')
    encoded = envelope['signature']
    if not isinstance(encoded, str) or len(encoded) != 88:
        raise ValueError('Invalid signature encoding')
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) != 64 or base64.b64encode(raw).decode('ascii') != encoded:
        raise ValueError('Invalid signature encoding')
    with tempfile.TemporaryDirectory(prefix='kot-kit-verify-') as tmp:
        data, sig = Path(tmp) / 'payload', Path(tmp) / 'signature'
        data.write_bytes(payload(fields))
        sig.write_bytes(raw)
        openssl('pkeyutl', '-verify', '-rawin', '-pubin', '-inkey', key,
                '-in', data, '-sigfile', sig)
    if identity(archive) != (fields['bytes'], fields['sha256']):
        raise ValueError('Kit bytes do not match signed identity')
    # Never parse the ZIP before verifying the detached signature and bytes.
    check_metadata(archive, commit, arch)
    return fields


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('fingerprint')
    p.add_argument('--public-key', type=Path, required=True)
    for action in ('sign', 'verify'):
        p = sub.add_parser(action)
        p.add_argument('--archive', type=Path, required=True)
        p.add_argument('--signature', type=Path, required=True)
        p.add_argument('--commit', required=True)
        p.add_argument('--arch', choices=ARCHES, required=True)
        if action == 'sign':
            p.add_argument('--private-key', type=Path, required=True)
        else:
            p.add_argument('--public-key', type=Path, required=True)
            p.add_argument('--expected-key-sha256', required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'fingerprint':
            print(fingerprint(args.public_key))
            return 0
        common = (args.archive, args.signature)
        if args.command == 'sign':
            fields = sign(*common, args.private_key, args.commit, args.arch)
        else:
            fields = verify(*common, args.public_key, args.commit, args.arch,
                            args.expected_key_sha256)
        print(json.dumps(fields, sort_keys=True))
        return 0
    except (OSError, ValueError, TypeError, KeyError, zipfile.BadZipFile, subprocess.SubprocessError):
        print('Kit authentication failed; check trusted key, commit, architecture and exact bytes.')
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
