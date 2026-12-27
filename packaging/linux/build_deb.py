#!/usr/bin/env python3
"""Package a trusted RC1 Linux kit, without installing anything on the builder."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import shutil
import stat
import subprocess
import tarfile
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
AUTH = runpy.run_path(str(ROOT / 'packaging/rc1/kit_auth.py'))
TAG = 'kidontrack:0.9.0-rc1'


def verify_oci(metadata, entry, image_id, config_id, record):
    """Prove the reported image ID commits to the selected config and every layer."""
    def blob(digest):
        if not re.fullmatch(r'sha256:[a-f0-9]{64}', digest):
            raise ValueError('Invalid OCI digest')
        return 'blobs/sha256/' + digest[7:]

    def descriptor(ref):
        raw = metadata(blob(ref['digest']))
        if len(raw) != ref['size'] or 'sha256:' + hashlib.sha256(raw).hexdigest() != ref['digest']:
            raise ValueError('Invalid OCI descriptor')
        return json.loads(raw)

    if record['Config'] != blob(config_id):
        raise ValueError('Wrong OCI config path')
    index = json.loads(metadata('index.json'))
    roots = [r for r in index['manifests'] if r['digest'] == image_id]
    if len(roots) != 1:
        raise ValueError('Unreferenced OCI image ID')
    current = descriptor(roots[0])
    if 'manifests' in current:
        # A BuildKit index can additionally carry non-runnable attestations.
        matches = [item for ref in current['manifests']
                   if (item := descriptor(ref)).get('config', {}).get('digest') == config_id]
        if len(matches) != 1:
            raise ValueError('Unbound OCI manifest')
        current = matches[0]
    if current['config']['digest'] != config_id:
        raise ValueError('Wrong OCI configuration')
    layers = current['layers']
    if [blob(ref['digest']) for ref in layers] != record['Layers']:
        raise ValueError('Wrong OCI layer inventory')
    for ref, name in zip(layers, record['Layers']):
        checksum = hashlib.sha256()
        size = 0
        with entry(name) as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                checksum.update(block)
                size += len(block)
        if size != ref['size'] or 'sha256:' + checksum.hexdigest() != ref['digest']:
            raise ValueError('Invalid OCI layer')


def verify_image(path, arch, commit, image_id):
    """Read Docker save metadata and layer names. Never unpack image layers as root."""
    with tarfile.open(path) as image:
        members = {item.name: item for item in image}
        if len(members) != len(image.getmembers()):
            raise ValueError('Duplicate Docker save member')

        def entry(name):
            item = members[name]
            if not item.isfile() or item.size > 2**30:
                raise ValueError('Invalid Docker entry')
            return image.extractfile(item)

        def metadata(name):
            with entry(name) as stream:
                raw = stream.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise ValueError('Oversized image metadata')
            return raw

        records = json.loads(metadata('manifest.json'))
        if len(records) != 1:
            raise ValueError('Unexpected Docker manifest count')
        record = records[0]
        if record['RepoTags'] not in ([TAG], ['docker.io/library/' + TAG]):
            raise ValueError('Wrong Docker tag')
        config = metadata(record['Config'])
        config_id = 'sha256:' + hashlib.sha256(config).hexdigest()
        # The classic engine reports the config digest. With the containerd
        # image store, inspect can identify a manifest or its parent index.
        if image_id != config_id:
            verify_oci(metadata, entry, image_id, config_id, record)
        meta = json.loads(config)
        if (meta['architecture'] != arch or meta['os'] != 'linux' or
                meta['config']['User'] != '10001:10001' or
                meta['config']['Labels']['org.opencontainers.image.revision'] != commit):
            raise ValueError('Wrong image identity')
        if not record['Layers']:
            raise ValueError('Empty image')
        for layer in record['Layers']:
            with entry(layer) as stream, tarfile.open(fileobj=stream, mode='r|*') as files:
                for file in files:
                    name = PurePosixPath(file.name).name.lower()
                    if name.startswith('kidontrack') and name.endswith(('.zip', '.tgz', '.tar', '.tar.gz')):
                        raise ValueError('Project archive inside Docker layer')


def stage_kit(archive, target, arch, commit):
    image = f'kidontrack-v0.9RC1-{arch}.tar'
    required = {image, 'IMAGE-ID.txt', 'COMMIT.txt', 'KidOnTrack-source.zip',
                'LICENSE', 'THIRD-PARTY-NOTICES.md', 'licenses/debian-docs.tar',
                'licenses/debian-source.tsv', 'licenses/debian-source-plan.json',
                'licenses/mpl-runtime.json', 'licenses/http_ece-1.2.1.txt',
                'licenses/sources/certifi-2026.11.20.tar.gz',
                'licenses/sources/pywebpush-2.5.0.tar.gz',
                'licenses/sources/py_vapid-1.9.6-py2.py3-none-any.whl',
                'licenses/sources/py-vapid-1.9.6-upstream.tar.gz'}
    AUTH['check_metadata'](archive, commit, arch)
    target.mkdir(parents=True)
    with zipfile.ZipFile(archive) as source:
        if source.getinfo('SHA256SUMS').file_size > 32768:
            raise ValueError('Oversized manifest')
        sums = source.read('SHA256SUMS').decode('ascii')
        found = set()
        for row in sums.splitlines():
            match = re.fullmatch(r'([a-f0-9]{64})  ([a-zA-Z0-9._/-]+)', row)
            if not match:
                raise ValueError('Checksum format')
            digest, name = match.groups()
            if name in found or any(p in ('.', '..', '') for p in name.split('/')):
                raise ValueError('Duplicate or unsafe entry')
            item = source.getinfo(name)
            if stat.S_ISLNK(item.external_attr >> 16) or not 0 < item.file_size <= 2**30:
                raise ValueError('Invalid kit member')
            dest = target / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            result = hashlib.sha256()
            with source.open(item) as src, dest.open('xb') as dst:
                for block in iter(lambda: src.read(1024 * 1024), b''):
                    result.update(block)
                    dst.write(block)
            if result.hexdigest() != digest:
                raise ValueError('Kit checksum mismatch')
            found.add(name)
        if found != required | {'docker-compose.yml', 'setup.sh', '.env.example'}:
            raise ValueError('Unexpected RC1 kit checksum inventory')
        (target / 'SHA256SUMS').write_text(sums, encoding='ascii')
    image_id = (target / 'IMAGE-ID.txt').read_text(encoding='ascii').strip()
    verify_image(target / image, arch, commit, image_id)


def build(args):
    if not re.fullmatch('[1-9][0-9]{0,9}', args.revision):
        raise ValueError('Use a positive decimal revision')
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        # Keep verification and extraction on the same operator-private bytes.
        private = Path(tmp) / 'kit.zip'
        shutil.copyfile(args.kit, private)
        if args.ci:
            if os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted' or os.environ.get('GITHUB_SHA') != args.commit:
                raise ValueError('Only the hosted build may package an unsigned fixture')
        else:
            if not (args.public_key and args.signature and args.expected_key_sha256):
                raise ValueError('Signed kit and independent key pin required')
            AUTH['verify'](private, args.signature, args.public_key, args.commit,
                           args.arch, args.expected_key_sha256)
        tree = Path(tmp) / 'tree'
        kit = tree / 'usr/share/kidontrack/kit'
        stage_kit(private, kit, args.arch, args.commit)
        for folder in ('DEBIAN', 'usr/bin', 'usr/lib/kidontrack', 'usr/share/applications',
                       'usr/share/doc/kidontrack', 'usr/share/icons/hicolor/512x512/apps'):
            (tree / folder).mkdir(parents=True, exist_ok=True)
        for src, dst in [('manage.py', 'usr/lib/kidontrack/manage'), ('installer.py', 'usr/bin/kidontrack-install')]:
            shutil.copyfile(HERE / src, tree / dst)
            (tree / dst).chmod(0o755)
        shutil.copyfile(HERE / 'kidontrack.desktop', tree / 'usr/share/applications/kidontrack.desktop')
        shutil.copyfile(ROOT / 'kidontrack/static/icon-512.png', tree / 'usr/share/icons/hicolor/512x512/apps/kidontrack.png')
        shutil.copyfile(ROOT / 'docs/INSTALL-LINUX.md', tree / 'usr/share/doc/kidontrack/README.md')
        shutil.copyfile(kit / 'LICENSE', tree / 'usr/share/doc/kidontrack/copyright')
        shutil.copyfile(ROOT / 'kidontrack/static/icons/LICENSE.txt', tree / 'usr/share/doc/kidontrack/icons.txt')
        (tree / 'usr/share/kidontrack/release.json').write_text(json.dumps({
            'arch': args.arch, 'commit': args.commit, 'revision': int(args.revision),
            'sha256': AUTH['identity'](kit / 'SHA256SUMS')[1], 'fixture': args.ci}))
        (tree / 'DEBIAN/control').write_text(f"""Package: kidontrack
Version: 0.9.0~rc1-{args.revision}
Architecture: {args.arch}
Maintainer: KidOnTrack <161579501+Cheetah350@users.noreply.github.com>
Section: misc
Priority: optional
Depends: python3 (>= 3.9), docker-ce (>= 28) | docker.io (>= 28), sudo | pkexec | policykit-1
Recommends: python3-tk, pkexec | policykit-1
Description: KidOnTrack family server and offline installer
 Includes the {args.arch} Docker image and a bilingual desktop and terminal guide.
 Installation does not start a server. Run kidontrack-install to configure it.
 Commit {args.commit}. {'CI fixture only.' if args.ci else 'Authenticated kit input.'}
""")
        for directory in (tree, *tree.rglob('*')):
            if directory.is_dir():
                directory.chmod(0o755)
            elif not directory.stat().st_mode & 0o111:
                directory.chmod(0o644)
        out = Path(tmp) / 'result.deb'
        subprocess.run(['dpkg-deb', '--root-owner-group', '-Zgzip', '-z1', '--build', tree, out], check=True)
        os.link(out, args.output)  # Atomic, exclusive, even with concurrent output writers.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kit', type=Path, required=True)
    parser.add_argument('--arch', choices=('amd64', 'arm64'), required=True)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--revision', default='1')
    parser.add_argument('--signature', type=Path)
    parser.add_argument('--public-key', type=Path)
    parser.add_argument('--expected-key-sha256')
    parser.add_argument('--ci', action='store_true', help='Unsigned hosted CI fixture only')
    args = parser.parse_args()
    if subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip() != args.commit:
        parser.error('Package from the exact trusted checkout')
    subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--'], cwd=ROOT, check=True)
    try:
        build(args)
    except Exception as error:
        if args.ci:
            # Operator-visible stage only. Never print kit contents, keys or paths.
            import traceback
            frame = traceback.extract_tb(error.__traceback__)[-1]
            print(f'::error::Debian validation failed at {Path(frame.filename).name} line {frame.lineno} ({type(error).__name__})')
        raise


if __name__ == '__main__':
    main()
