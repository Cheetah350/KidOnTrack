"""Compare tr46 0.0.3's generated table with a versioned upstream Unicode input.

The npm install must use the tracked lock with integrity checks. The upstream
input must come from the official versioned HTTPS URL. No upstream code runs.
This proves the input/table relationship, not inclusion in a minified worker.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

LIMIT = 2 * 1024 * 1024
HEX = re.compile(r'[0-9A-Fa-f]{1,6}')
STATUS = {'valid', 'ignored', 'mapped', 'deviation', 'disallowed',
          'disallowed_STD3_valid', 'disallowed_STD3_mapped'}


def read(path):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= LIMIT:
        raise ValueError('Missing or oversized Unicode input')
    return path.read_bytes()


def codepoint(value):
    if not HEX.fullmatch(value) or int(value, 16) > 0x10FFFF:
        raise ValueError('Invalid Unicode codepoint')
    return int(value, 16)


def generate(raw):
    # Match the exact pinned tr46 scripts/generateMappingTable.js transformation:
    # strip comments, trim fields, convert ranges and mappings, preserve other fields.
    rows = []
    next_start = 0
    for line in raw.decode('utf-8').splitlines():
        cells = [part.strip() for part in line.split('#', 1)[0].split(';')]
        if len(cells) == 1:
            if cells[0]:
                raise ValueError('Unexpected Unicode data line')
            continue
        if len(cells) > 4 or cells[1] not in STATUS:
            raise ValueError('Invalid Unicode mapping record')
        bounds = cells[0].split('..')
        if len(bounds) not in (1, 2):
            raise ValueError('Invalid Unicode range')
        start, end = codepoint(bounds[0]), codepoint(bounds[-1])
        if start != next_start or end < start:
            raise ValueError('Incomplete or unordered Unicode range')
        next_start = end + 1
        cells[0] = [start, end]
        if len(cells) >= 3:
            cells[2] = [codepoint(value) for value in cells[2].split(' ')] if cells[2] else []
        rows.append(cells)
    if next_start != 0x110000:
        raise ValueError('Incomplete Unicode coverage')
    return json.dumps(rows, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def verify(source, mapping, version):
    raw, shipped = read(source), read(mapping)
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version) or (
            f'# IdnaMappingTable-{version}.txt'.encode() not in raw.splitlines()[:5]):
        raise ValueError('Unexpected Unicode source version')
    if generate(raw) != shipped:
        raise ValueError('Unicode source does not generate exact npm mapping bytes')
    return {'version': version, 'source_bytes': len(raw), 'mapping_bytes': len(shipped),
            'source_sha256': hashlib.sha256(raw).hexdigest(),
            'mapping_sha256': hashlib.sha256(shipped).hexdigest(),
            'relation': 'exact-generator-output'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('mapping', type=Path)
    parser.add_argument('--version', required=True)
    args = parser.parse_args()
    try:
        result = verify(args.source, args.mapping, args.version)
    except (OSError, ValueError) as error:
        parser.exit(1, f'Unicode mapping verification failed: {error}\n')
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
