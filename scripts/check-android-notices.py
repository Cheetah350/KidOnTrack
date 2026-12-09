"""Stage pinned Android runtime notices and verify their actual APK bytes.

A checked-in, version/byte-specific policy is independent of the generated
inventory. A new component or changed artifact must be reviewed before build.
The checks prove coverage and integrity, not a legal review of embedded code.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PREFIX = 'assets/kot-notices/'
POLICY = ROOT / 'licenses/android/runtime-policy.json'
LIMIT = 1024 * 1024
FIXED = {'LICENSE', 'THIRD-PARTY-NOTICES.md', 'runtime-inventory.json', 'runtime-policy.json'}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def text_notice(raw):
    if not 0 < len(raw) <= LIMIT:
        raise ValueError('Invalid notice size')
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeError as error:
        raise ValueError('Dependency notice is not UTF-8 text') from error
    if not text.strip() or any(ord(ch) < 32 and ch not in '\t\r\n' or 127 <= ord(ch) < 160 for ch in text):
        raise ValueError('Dependency notice is not usable text')
    return raw


def notice_name(entry):
    name = PurePosixPath(entry).name.lower()
    return not name.endswith('.class') and bool(re.fullmatch(
        r'(license|licence|notice|copyright|copying)(?:[._-][a-z0-9._-]+)?', name))


def archive_notices(archive, *, nested=False):
    """Preserve original notice bytes, including AAR's embedded JARs."""
    found = []
    with zipfile.ZipFile(archive) as z:
        if len(set(z.namelist())) != len(z.namelist()):
            raise ValueError('Duplicate dependency archive entries')
        for entry in sorted(z.infolist(), key=lambda e:e.filename):
            if entry.is_dir():
                continue
            name = entry.filename
            if notice_name(name):
                if not 0 < entry.file_size <= LIMIT:
                    raise ValueError('Invalid dependency notice size')
                found.append((name, text_notice(z.read(entry))))
            elif nested and (name == 'classes.jar' or re.fullmatch(r'libs/[^/]+\.jar', name)):
                if not 0 < entry.file_size <= 128 * LIMIT:
                    raise ValueError('Invalid embedded JAR size')
                for inner, raw in archive_notices(io.BytesIO(z.read(entry))):
                    found.append((name+'!/'+inner, raw))
            if len(found)>100:
                raise ValueError('Too many dependency notices')
    return found


def load_policy():
    policy = json.loads(POLICY.read_bytes())
    if not policy or len(policy) > 200:
        raise ValueError('Invalid Android license policy')
    return policy


def license_bytes(decision):
    name = decision['license_file']
    if not re.fullmatch(r'[A-Za-z0-9._-]+\.txt',name):
        raise ValueError('Invalid pinned notice path')
    raw = text_notice((POLICY.parent/name).read_bytes())
    if digest(raw) != decision['license_sha256']:
        raise ValueError('Pinned license bytes differ')
    return raw


def stage(resolved, output):
    policy = load_policy()
    if set(resolved) != set(policy):
        raise ValueError('Resolved Android runtime differs from reviewed component set')
    output.mkdir(parents=True,exist_ok=False)
    for name in ('LICENSE','THIRD-PARTY-NOTICES.md'):
        shutil.copyfile(ROOT/name,output/name)
    shutil.copyfile(POLICY,output/'runtime-policy.json')
    inventory = []
    for index,(component,path) in enumerate(sorted(resolved.items())):
        decision = policy[component]
        artifact = Path(path)
        with artifact.open('rb') as stream:
            actual = hashlib.file_digest(stream,'sha256').hexdigest()
        if artifact.name != decision['artifact'] or actual != decision['sha256']:
            raise ValueError('Unreviewed runtime artifact bytes: '+component)
        notices = []
        def add(kind,entry,raw):
            name = f'{index:03d}-{len(notices):03d}.txt'
            (output/name).write_bytes(raw)
            notices.append({'kind':kind,'entry':entry,'file':name,'sha256':digest(raw)})
        add('license','reviewed:'+decision['license_file'],license_bytes(decision))
        for entry,raw in archive_notices(artifact,nested=artifact.suffix=='.aar'):
            add('archive_notice',entry,raw)
        inventory.append({'component':component,'artifact':artifact.name,'sha256':actual,'notices':notices})
    (output/'runtime-inventory.json').write_text(json.dumps(inventory,indent=2)+'\n',encoding='utf-8')
    return inventory


def verify(apk, expected_inventory=None):
    policy = load_policy()
    with zipfile.ZipFile(apk) as z:
        names = z.namelist()
        if len(set(names)) != len(names):
            raise ValueError('Duplicate APK entries')
        def read(name):
            info = z.getinfo(PREFIX + name)
            if not 0 < info.file_size <= LIMIT:
                raise ValueError('Invalid notice size')
            return z.read(info)
        for name in ('LICENSE','THIRD-PARTY-NOTICES.md'):
            if read(name) != (ROOT/name).read_bytes():
                raise ValueError('Project notice mismatch')
        if read('runtime-policy.json') != POLICY.read_bytes():
            raise ValueError('Runtime notice policy mismatch')
        inventory = json.loads(read('runtime-inventory.json'))
        if not isinstance(inventory,list) or len(inventory)!=len(policy) or {i['component'] for i in inventory}!=set(policy):
            raise ValueError('Missing or unexpected runtime component')
        if expected_inventory is not None and inventory!=json.loads(Path(expected_inventory).read_bytes()):
            raise ValueError('APK notice inventory differs from resolved staging inventory')
        expected = set(FIXED)
        for item in inventory:
            decision = policy[item['component']]
            if item['artifact']!=decision['artifact'] or item['sha256']!=decision['sha256']:
                raise ValueError('Unreviewed runtime artifact bytes')
            if not item['notices'] or len(item['notices'])>101:
                raise ValueError('Missing dependency license')
            license_count = 0
            for notice in item['notices']:
                name=notice['file']
                if not re.fullmatch(r'[A-Za-z0-9._-]+\.txt',name) or name in expected:
                    raise ValueError('Invalid notice name')
                expected.add(name)
                raw=text_notice(read(name))
                if digest(raw)!=notice['sha256']:
                    raise ValueError('Dependency notice mismatch')
                if notice['kind']=='license':
                    if notice['entry']!='reviewed:'+decision['license_file'] or raw!=license_bytes(decision):
                        raise ValueError('Dependency license differs from reviewed text')
                    license_count+=1
                elif notice['kind']!='archive_notice' or not notice_name(notice['entry']):
                    raise ValueError('Invalid archive notice provenance')
            if license_count!=1:
                raise ValueError('Missing or duplicate reviewed license')
        if {n[len(PREFIX):] for n in names if n.startswith(PREFIX) and not n.endswith('/')}!=expected:
            raise ValueError('Unexpected notice inventory')
        with apk.open('rb') as stream:
            apk_sha256=hashlib.file_digest(stream,'sha256').hexdigest()
        return {'apk_sha256':apk_sha256,'components':inventory,'notice_count':len(expected)-len(FIXED)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk',type=Path,nargs='?')
    parser.add_argument('--stage',type=Path,help='Resolved component to file mapping from Gradle')
    parser.add_argument('--expected-inventory',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.stage is not None:
        if args.apk is not None or args.expected_inventory is not None:
            parser.error('Stage mode takes only a resolved mapping and output directory')
        stage(json.loads(args.stage.read_bytes()),args.output)
    else:
        if args.apk is None or args.expected_inventory is None:
            parser.error('APK verification requires the separately resolved staging inventory')
        args.output.write_text(json.dumps(verify(args.apk,args.expected_inventory),indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()
