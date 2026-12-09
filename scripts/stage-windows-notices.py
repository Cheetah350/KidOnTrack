"""Retain resolved dependency evidence in a Windows publish tree.

Python inventory covers the build environment (a superset of frozen imports).
NuGet inventory covers the actual published .deps.json package declarations.
Neither inventory alone establishes third-party redistribution clearance.
"""
import argparse
import hashlib
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import re
import runpy


def copy_notice(path, output, label, index):
    if path.stat().st_size > 2 * 1024 * 1024:
        raise ValueError('Dependency notice exceeds 2 MiB')
    raw = path.read_bytes()
    name = re.sub(r'[^A-Za-z0-9._-]', '_', label) + f'-{index}.txt'
    dest = output / name
    with dest.open('xb') as stream:
        stream.write(raw)
    return {'file': name, 'sha256': hashlib.sha256(raw).hexdigest()}


def stage_nuget(deps, packages, output):
    inventory = []
    for component, item in sorted(json.loads(deps.read_text(encoding='utf-8-sig'))['libraries'].items()):
        if item['type'] != 'package':
            continue
        package, version = component.split('/', 1)
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', package) or not re.fullmatch(r'[A-Za-z0-9_.+-]+', version) or '..' in package or '..' in version:
            raise ValueError('Invalid NuGet package identity')
        directory = packages / package.lower() / version.lower()
        entries = []
        if directory.is_dir():
            for path in sorted(directory.iterdir()):
                if path.is_file() and path.name.lower().startswith(('license','licence','notice','copyright','copying','thirdparty','third-party','third_party')):
                    entries.append({'upstream_file': path.name, **copy_notice(path, output, component, len(entries))})
        inventory.append({'component': component, 'package_hash': item.get('sha512'),
                          'cache_present': directory.is_dir(), 'notices': entries})
    return inventory


def stage(publish, packages):
    output = publish / 'licenses' / 'runtime'
    output.mkdir(parents=True, exist_ok=False)
    audit = runpy.run_path(str(Path(__file__).with_name('audit-python-licenses.py')))['describe']
    python = []
    for dist in sorted(metadata.distributions(), key=lambda d: (d.metadata.get('Name','').lower(), d.version)):
        item = audit(dist)
        copied = []
        for entry in item['notice_files']:
            if 'sha256' not in entry:
                raise ValueError('Unreadable Python dependency notice')
            # Metadata paths are supplied by the isolated build environment.
            path = dist.locate_file(entry['path'])
            proof = copy_notice(path, output, item['name']+'-'+item['version'], len(copied))
            if proof['sha256'] != entry['sha256']:
                raise ValueError('Python notice changed during staging')
            copied.append({'upstream_file': entry['path'], **proof})
        item['copied_notices'] = copied
        python.append(item)
    deps = list(publish.glob('KidOnTrack.*.deps.json'))
    if len(deps) != 1:
        raise ValueError('Expected exactly one native application dependency manifest')
    native = stage_nuget(deps[0], packages, output)
    (output / 'inventory.json').write_text(json.dumps({'python_build_environment':python,
        'published_dotnet_dependencies':native}, indent=2, ensure_ascii=True)+'\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('publish', type=Path)
    args = parser.parse_args()
    stage(args.publish, Path(os.environ.get('NUGET_PACKAGES', Path.home()/'.nuget/packages')))
