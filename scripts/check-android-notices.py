"""Check notices in the actual built APK, not only Gradle's staging tree."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PREFIX = 'assets/kot-notices/'


def verify(apk):
    with zipfile.ZipFile(apk) as z:
        names = z.namelist()
        if len(set(names)) != len(names):
            raise ValueError('Duplicate APK entries')
        def read(name):
            info = z.getinfo(PREFIX + name)
            if not 0 < info.file_size <= 1024 * 1024:
                raise ValueError('Invalid notice size')
            return z.read(info)
        for name in ('LICENSE', 'THIRD-PARTY-NOTICES.md'):
            if read(name) != (ROOT / name).read_bytes():
                raise ValueError('Project notice mismatch')
        inventory = json.loads(read('runtime-inventory.json'))
        if not inventory or len(inventory) > 200:
            raise ValueError('Missing runtime inventory')
        expected = {'LICENSE', 'THIRD-PARTY-NOTICES.md', 'runtime-inventory.json'}
        components = set()
        for item in inventory:
            if item['component'] in components or not re.fullmatch('[a-f0-9]{64}',item['sha256']):
                raise ValueError('Invalid runtime component inventory')
            components.add(item['component'])
            for notice in item['notices']:
                name = notice['file']
                if not re.fullmatch('[A-Za-z0-9._-]+[.]txt', name) or name in expected:
                    raise ValueError('Invalid notice name')
                expected.add(name)
                if hashlib.sha256(read(name)).hexdigest() != notice['sha256']:
                    raise ValueError('Dependency notice mismatch')
        if {n[len(PREFIX):] for n in names if n.startswith(PREFIX) and not n.endswith('/')} != expected:
            raise ValueError('Unexpected notice inventory')
        if not any(n.startswith('org.bouncycastle:bcprov-jdk15to18:1.87:') for n in components):
            raise ValueError('Missing expected Bouncy Castle dependency')
        with apk.open('rb') as stream:
            apk_sha256 = hashlib.file_digest(stream, 'sha256').hexdigest()
        return {'apk_sha256':apk_sha256, 'components':inventory,'notice_count':len(expected)-3}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    args.output.write_text(json.dumps(verify(args.apk),indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()
