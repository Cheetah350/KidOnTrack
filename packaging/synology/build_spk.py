"""Reproducible, unsigned DSM 7 development package from an authenticated RC1 kit."""
import argparse
import gzip
import hashlib
import io
import json
import os
import runpy
from pathlib import Path
import re
import shutil
import tarfile
import tempfile


HERE = Path(__file__).resolve().parent
IMAGE = 'kidontrack-v0.9RC1-amd64.tar'
RUNTIME = runpy.run_path(str(HERE / 'runtime.py'))
REQUIRED = {'COMMIT.txt', 'IMAGE-ID.txt', 'LICENSE', 'THIRD-PARTY-NOTICES.md', 'KidOnTrack-source.zip'}
HOOKS = ('preinst', 'postinst', 'preupgrade', 'postupgrade', 'preuninst', 'postuninst', 'start-stop-status')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def stage(kit, commit, expected, root):
    if not re.fullmatch('[0-9a-f]{40}', commit) or not re.fullmatch('[0-9a-f]{64}', expected):
        raise ValueError('Expected an exact commit and an independent kit SHA-256')
    # Pin a private copy before parsing. Use the same Docker layer, config,
    # revision, source-licence and checksum gate as the Linux installer.
    private = root.parent / 'input.zip'
    shutil.copyfile(kit, private)
    if digest(private) != expected:
        raise ValueError('Unexpected kit digest')
    linux = runpy.run_path(str(HERE.parent / 'linux/build_deb.py'))
    verified = root.parent / 'verified'
    linux['stage_kit'](private, verified, 'amd64', commit)
    root.mkdir()
    for name in REQUIRED | {'licenses'}:
        (verified / name).rename(root / name)
    RUNTIME['stage_runtime'](verified / IMAGE, root)
    (root / 'KIT-SHA256.txt').write_text(expected + '\n', encoding='ascii')


def pack(stream, entries):
    with tarfile.open(fileobj=stream, mode='w|', format=tarfile.GNU_FORMAT) as tar:
        for name, value in sorted(entries.items()):
            info = tarfile.TarInfo(name)
            info.mode = 0o755 if name.startswith('scripts/') or name in {'maintenance', 'python'} | RUNTIME['BINS'] else 0o644
            with (value.open('rb') if isinstance(value, Path) else io.BytesIO(value)) as source:
                info.size = source.seek(0, 2)
                source.seek(0)
                tar.addfile(info, source)


def wizard(fr):
    def field(name, label, password=False):
        item = {'type': 'password' if password else 'textfield', 'subitems': [
            {'key': name, 'desc': label, 'validator': {'allowBlank': False}}]}
        return item
    items = [
        {'type': 'multiselect', 'subitems': [
            {'key': 'wizard_reuse', 'desc': 'Reprendre une installation conservée' if fr
             else 'Reuse retained installation', 'defaultValue': False}]},
        field('wizard_code', 'Code temporaire (12 caractères minimum)' if fr
              else 'Temporary code (at least 12 characters)', True),
        field('wizard_repeat', 'Confirmer ce code' if fr else 'Repeat setup code', True)]
    help_text = ('Ce code sert à créer le premier compte parent dans l’application mobile KidOnTrack. '
                 'Il est valable 24 h et ne sert qu’une fois. Choisissez au moins 12 caractères sans espace. '
                 'N’utilisez pas le mot de passe du NAS. Après installation, ouvrez '
                 'File Station → KidOnTrack-Connect → KidOnTrack.html et scannez le QR code dans l’application.' if fr else
                 'Use this code in the KidOnTrack mobile app to create the first parent account. '
                 'It works once and expires in 24 hours. Choose at least 12 characters without spaces. '
                 'Do not use your NAS password. After installation, open '
                 'File Station → KidOnTrack-Connect → KidOnTrack.html and scan the QR code in the app.')
    return json.dumps([{'step_title': 'KidOnTrack', 'items': [{'type': 'description', 'desc': help_text}, *items]}],
                      ensure_ascii=False, indent=2).encode()


def build(kit, commit, kit_sha256, output, build):
    if not 1 <= build <= 65535:
        raise ValueError('Invalid DSM build number')
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp) / 'payload'
        stage(kit, commit, kit_sha256, root)
        script = (HERE / 'lifecycle.sh').read_bytes()
        (root / 'maintenance').write_bytes(script)
        shutil.copyfile(HERE / 'python.sh', root / 'python')
        shutil.copyfile(HERE / 'service.py', root / 'service.py')
        shutil.copyfile(HERE.parents[1] / 'docs/INSTALL-SYNOLOGY.md', root / 'INSTALL-SYNOLOGY.md')
        with (root / 'SHA256SUMS').open('x') as sums:
            for path in sorted(root.rglob('*')):
                if path.is_file() and path != root / 'SHA256SUMS':
                    name = path.relative_to(root).as_posix()
                    if any(c in name for c in ('\n', '\r', '\\')):
                        raise ValueError('Unsafe checksum path')
                    sums.write(f'{digest(path)}  {name}\n')
        payload = Path(tmp) / 'package.tgz'
        with payload.open('xb') as stream, gzip.GzipFile(filename='', mode='wb', fileobj=stream,
                                                       compresslevel=1, mtime=0) as zipped:
            pack(zipped, {f.relative_to(root).as_posix(): f for f in root.rglob('*') if f.is_file()})
        info = f'''package="KidOnTrack"
version="0.9.0-{build}"
displayname="KidOnTrack RC1"
description="Private family planning. Unsigned development package. Automatic private HTTPS. Open File Station / KidOnTrack-Connect after installation."
description_fre="Planning familial privé. Paquet de développement non signé. HTTPS local automatique. Ouvrez File Station / KidOnTrack-Connect après installation."
arch="x86_64"
maintainer="KidOnTrack"
os_min_ver="7.0-40000"
startable="yes"
thirdparty="yes"
license="AGPL-3.0-only"
'''
        entries = {
            'INFO': info.encode(), 'package.tgz': payload,
            'PACKAGE_ICON.PNG': HERE / 'icon-72.png', 'PACKAGE_ICON_256.PNG': HERE / 'icon-256.png',
            'conf/privilege': b'{"defaults":{"run-as":"package"}}\n',
            'conf/resource': json.dumps({'data-share': {'shares': [
                {'name': 'KidOnTrack-Connect', 'permission': {'rw': ['KidOnTrack']}}]}}).encode(),
            'WIZARD_UIFILES/install_uifile': wizard(False),
            'WIZARD_UIFILES/install_uifile_fre': wizard(True),
            **{'scripts/' + name: script for name in HOOKS}}
        ready = Path(tmp) / 'ready.spk'
        with ready.open('xb') as stream:
            pack(stream, entries)
        os.link(ready, output)
    return digest(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kit', required=True, type=Path)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--kit-sha256', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--build', type=int, default=7)
    args = parser.parse_args()
    print(build(**vars(args)), args.output)
