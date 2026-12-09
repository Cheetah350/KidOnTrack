"""Bind retained distribution sources to two independently authenticated Linux kits.

Run from the trusted candidate checkout on the distribution build host. No kit
extraction, installation, network access, signing or authorization to publish.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import verify_distribution_sources as retention
import verify_unicode_mapping as unicode_mapping

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging/rc1'))
import kit_auth  # noqa: E402

INVENTORY = 'licenses/debian-source.tsv'
PLAN = 'licenses/debian-source-plan.json'
LIMIT = 1024 * 1024
# Exact source/table evidence from Devel 29, artifact 16344853647. Requalify
# deliberately if the locked tr46 package changes; do not silently reuse it.
TR46_VERSION = '0.0.3'
TR46_INTEGRITY = 'sha512-N3WMsuqV66lT30CrXNbEjx4GEwlow3v6rr4mCcv6prnfwhS01rkgyFdjPNBYd9br7LpXV1+Emh01fHnq2Gdgrw=='
UNICODE_SOURCE = '5e9f5929130b713e698162ac5b60a99ccfb831606686b1c50777cd920b55dee2'
UNICODE_MAPPING = 'b6b39724dca9011113a08d9d6910204062b58169e98952acdfbd19bf2c31bbff'


def member(kit, name):
    info = kit.getinfo(name)
    if info.is_dir() or not 0 < info.file_size <= LIMIT:
        raise ValueError('Missing or oversized signed inventory member')
    return kit.read(info)


def authenticated_inventory(kits, public, commit, pin):
    if set(kits) != set(kit_auth.ARCHES):
        raise ValueError('Both exact Linux architectures are required')
    identities, union = {}, set()
    with tempfile.TemporaryDirectory(prefix='kot-source-inventory-') as tmp:
        path = Path(tmp) / 'inventory.tsv'
        for arch in kit_auth.ARCHES:
            archive, signature = kits[arch]
            # Never open an unverified ZIP. Operator must prevent concurrent
            # writes to the trusted inputs, as with kit_auth itself.
            identities[arch] = kit_auth.verify(archive, signature, public, commit, arch, pin)
            with zipfile.ZipFile(archive) as kit:
                raw, declared = member(kit, INVENTORY), member(kit, PLAN)
            path.write_bytes(raw)
            actual = retention.plan(path)
            if json.loads(declared) != actual:
                raise ValueError('Signed inventory and source plan disagree')
            lines = raw.decode('utf-8').splitlines()
            if any(line.split('\t')[2] not in {arch, 'all'} for line in lines):
                raise ValueError('Unexpected architecture in signed inventory')
            union.update(lines)
        merged = ('\n'.join(sorted(union)) + '\n').encode('utf-8')
        path.write_bytes(merged)
        # Reject conflicting versions for a binary/architecture across kits.
        retention.plan(path)
    return merged, identities


def verify_unicode(output):
    locked = json.loads((ROOT / 'scripts/ocr/package-lock.json').read_text(encoding='utf-8'))
    tr46 = locked['packages']['node_modules/tr46']
    if (tr46['version'], tr46['integrity']) != (TR46_VERSION, TR46_INTEGRITY):
        raise ValueError('Changed tr46 lock: requalify Unicode source')
    data = retention.directory(output / 'unicode')
    report = unicode_mapping.verify(data / 'IdnaMappingTable.txt', data / 'mappingTable.json', '8.0.0')
    if (report['source_sha256'], report['mapping_sha256']) != (UNICODE_SOURCE, UNICODE_MAPPING):
        raise ValueError('Unicode source/table differs from reviewed exact evidence')
    notice = data / 'LICENSE-Unicode-DFS-2015.txt'
    expected = ROOT / 'scripts/ocr/licenses/supplemental/unicode-dfs-2015.txt'
    if retention.sha(notice) != retention.sha(expected):
        raise ValueError('Unicode license differs from reviewed notice')
    return report


def verify_sources(output, merged, identities):
    output = retention.directory(output)
    with tempfile.TemporaryDirectory(prefix='kot-release-sources-') as tmp:
        inventory = Path(tmp) / 'inventory.tsv'
        inventory.write_bytes(merged)
        debian = retention.verify_debian(output, inventory)
    ocr = retention.verify_ocr(output)
    unicode = verify_unicode(output)
    return {'scope': 'retained-source-check-only', 'linux_kits': identities,
            'inventory_sha256': hashlib.sha256(merged).hexdigest(),
            'debian': debian, 'ocr': ocr, 'unicode': unicode}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('inventory', 'verify'))
    for arch in kit_auth.ARCHES:
        parser.add_argument('--' + arch + '-kit', type=Path, required=True)
        parser.add_argument('--' + arch + '-signature', type=Path, required=True)
    parser.add_argument('--public-key', type=Path, required=True)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--expected-key-sha256', required=True)
    parser.add_argument('--sources', type=Path)
    args = parser.parse_args()
    if args.command == 'verify' and args.sources is None:
        parser.error('--sources is required for verify')
    kits = {arch: (getattr(args, arch + '_kit'), getattr(args, arch + '_signature'))
            for arch in kit_auth.ARCHES}
    try:
        merged, identities = authenticated_inventory(kits, args.public_key, args.commit, args.expected_key_sha256)
        if args.command == 'inventory':
            sys.stdout.buffer.write(merged)
        else:
            print(json.dumps(verify_sources(args.sources, merged, identities), indent=2, sort_keys=True))
    except (OSError, ValueError, TypeError, KeyError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
        parser.exit(1, f'Release source check failed: {error}\n')


if __name__ == '__main__':
    main()
