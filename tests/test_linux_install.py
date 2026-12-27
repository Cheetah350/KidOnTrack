"""Debian artifacts and synthetic installer state. Never install packages or invoke system Docker."""
import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tarfile
from types import SimpleNamespace
import zipfile

import pytest

HERE = Path(__file__).resolve().parents[1] / 'packaging/linux'


def module(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f'{name}.py')
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


manager = module('manage')
builder = module('build_deb')
installer = module('installer')
COMMIT = 'c' * 40


def archive(entries):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode='w') as tar:
        for name, value in entries.items():
            item = tarfile.TarInfo(name)
            item.size = len(value)
            tar.addfile(item, io.BytesIO(value))
    return stream.getvalue()


def fixture(tmp_path, arch, *, nested=False):
    image = f'kidontrack-v0.9RC1-{arch}.tar'
    config = json.dumps({'architecture': arch, 'os': 'linux', 'config': {
        'Labels': {'org.opencontainers.image.revision': COMMIT}, 'User': '10001:10001'}}).encode()
    layers = {'app/kidontrack/app.py': b'fixture'}
    if nested:
        layers['app/KidOnTrack-source.zip'] = b'forbidden'
    manifest = json.dumps([{'Config': 'c.json', 'Layers': ['layer.tar'], 'RepoTags': [builder.TAG]}]).encode()
    data = {image: archive({'c.json': config, 'manifest.json': manifest, 'layer.tar': archive(layers)}),
            'IMAGE-ID.txt': ('sha256:' + hashlib.sha256(config).hexdigest() + '\n').encode(),
            'COMMIT.txt': (COMMIT + '\n').encode()}
    for name in ('LICENSE', 'THIRD-PARTY-NOTICES.md', 'docker-compose.yml', 'setup.sh', '.env.example',
                 'licenses/debian-docs.tar', 'licenses/debian-source.tsv', 'licenses/debian-source-plan.json',
                 'licenses/mpl-runtime.json', 'licenses/http_ece-1.2.1.txt', 'KidOnTrack-source.zip',
                 'licenses/sources/certifi-2026.11.20.tar.gz', 'licenses/sources/pywebpush-2.5.0.tar.gz',
                 'licenses/sources/py_vapid-1.9.6-py2.py3-none-any.whl',
                 'licenses/sources/py-vapid-1.9.6-upstream.tar.gz'):
        data[name] = b'synthetic fixture'
    data['SHA256SUMS'] = ''.join(hashlib.sha256(v).hexdigest() + '  ' + k + '\n' for k, v in data.items()).encode()
    path = tmp_path / 'fixture.zip'
    with zipfile.ZipFile(path, 'w') as kit:
        for name, value in data.items():
            kit.writestr(name, value)
    return path


@pytest.mark.skipif(not shutil.which('dpkg-deb'), reason='Requires the Debian packaging tool')
@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_signed_debian_build(tmp_path, monkeypatch, arch):
    kit = fixture(tmp_path, arch)
    private, public = tmp_path / 'fixture.pem', tmp_path / 'public.pem'
    signature = tmp_path / 'fixture.sig'
    builder.AUTH['openssl']('genpkey', '-algorithm', 'ED25519', '-out', private)
    builder.AUTH['openssl']('pkey', '-in', private, '-pubout', '-out', public)
    pin = builder.AUTH['sign'](kit, signature, private, COMMIT, arch)['key_sha256']
    args = SimpleNamespace(kit=kit, signature=signature, public_key=public, expected_key_sha256=pin,
                           ci=False, arch=arch, commit=COMMIT, revision='1', output=tmp_path / 'fixture.deb')
    monkeypatch.setenv('SOURCE_DATE_EPOCH', '1700000000')
    builder.build(args)
    assert subprocess.check_output(['dpkg-deb', '-f', args.output, 'Architecture'], text=True).strip() == arch
    extracted = tmp_path / 'extracted'
    subprocess.run(['dpkg-deb', '-R', args.output, extracted], check=True)
    assert {p.name for p in (extracted / 'DEBIAN').iterdir()} == {'control'}
    assert not list(extracted.rglob('*.pem'))
    assert not list(extracted.rglob('.kot-setup'))
    assert (extracted / 'usr/lib/kidontrack/manage').stat().st_mode & 0o111
    assert (extracted / 'usr/share/applications/kidontrack.desktop').is_file()
    monkeypatch.setattr(manager, 'SHARE', extracted / 'usr/share/kidontrack')
    assert manager.release(arch)['commit'] == COMMIT
    with pytest.raises(manager.Refusal):
        manager.release('arm64' if arch == 'amd64' else 'amd64')
    (manager.SHARE / 'kit/IMAGE-ID.txt').write_text('changed')
    with pytest.raises(manager.Refusal):
        manager.release(arch)
    with pytest.raises(FileExistsError):
        builder.build(args)
    with kit.open('ab') as stream:
        stream.write(b'changed')
    with pytest.raises(ValueError):
        builder.build(args)


def test_refuse_project_archive_inside_docker_layers(tmp_path):
    with pytest.raises(ValueError, match='Project archive'):
        builder.stage_kit(fixture(tmp_path, 'amd64', nested=True), tmp_path / 'stage', 'amd64', COMMIT)


@pytest.mark.parametrize('origin', ['http://192.168.10.10:8088', 'http://localhost:9000', 'https://8.8.8.8:8443',
                                    'https://192.168.10.10', 'https://name:0', 'https://server:77777',
                                    'https://user@server', 'https://server/', 'https://host?q', '--privileged'])
def test_origin_rejected(origin):
    with pytest.raises(manager.Refusal):
        manager.mode(origin)


def test_bindings_and_first_parent(tmp_path, monkeypatch):
    assert manager.binding(manager.LOCAL) == ['127.0.0.1:8088:8080']
    assert manager.binding('https://proxy.example.test') == ['127.0.0.1:8088:8080']
    assert manager.binding('https://192.168.1.25:8443')[0] == '192.168.1.25:8443:8080'
    owners = []
    monkeypatch.setattr(manager.os, 'fchown', lambda fd, uid, gid: owners.append((uid, gid)))
    code = manager.initial_code(tmp_path)
    marker = tmp_path / '.kot-setup'
    assert owners == [(10001, 10001)] and marker.stat().st_mode & 0o777 == 0o600
    assert marker.read_bytes() == hashlib.sha256(code.encode()).hexdigest().encode() + b'\n'
    assert installer.link({'origin': manager.LOCAL, 'code': code}) == 'http://localhost:8088/#setup'
    with pytest.raises(FileExistsError):
        manager.initial_code(tmp_path)


def test_render_does_not_pass_credentials_to_the_helper(monkeypatch, tmp_path):
    calls = []

    def authorize(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(stdout='{"origin":"http://localhost:8088"}', returncode=0)
    monkeypatch.setattr(installer.subprocess, 'run', authorize)
    assert installer.request('install', 'https://example.test/#setup=private', True) == {'error': 'origin'}
    assert installer.request('restore', '/outside/file', False) == {'error': 'backup'}
    installer.request('install', manager.LOCAL, True)
    installer.request('certificate', 'ignored', True)
    assert calls == [['/usr/bin/pkexec', installer.HELPER, 'install', manager.LOCAL],
                     ['/usr/bin/pkexec', installer.HELPER, 'certificate']]
    path = tmp_path / 'trust.cer'
    result = {'certificate': base64.b64encode(b'public fixture').decode()}
    installer.save_certificate(path, result)
    with pytest.raises(FileExistsError):
        installer.save_certificate(path, result)


def test_action_and_snapshot_bounds():
    for action, value in [('restore', '../outside'), ('unknown', ''), ('backup', '/tmp'), ('share', 'http://bad')]:
        with pytest.raises(manager.Refusal):
            manager.execute(action, value)


def test_no_overwrite_on_collision(monkeypatch, tmp_path):
    monkeypatch.setattr(manager, 'ROOT', tmp_path)
    monkeypatch.setattr(manager.platform, 'machine', lambda: 'aarch64')
    monkeypatch.setattr(manager.platform, 'system', lambda: 'Linux')
    monkeypatch.setattr(manager, 'docker', lambda *args: '28.0.0')
    with pytest.raises(manager.Refusal, match='collision'):
        manager.execute('install', manager.LOCAL)
    assert not list(tmp_path.iterdir())


def test_launch_limits_origin_and_image_id(monkeypatch, tmp_path):
    calls = []
    def docker(*args):
        calls.append(args)
        return {'create': 'a'*64, 'start': '', 'inspect': 'healthy'}[args[0]]
    monkeypatch.setattr(manager, 'ROOT', tmp_path)
    monkeypatch.setattr(manager, 'docker', docker)
    info = {'origin': manager.LOCAL, 'image': 'sha256:' + 'e'*64}
    manager.launch(info)
    create = calls[0]
    assert 'MYROUTINE_SECURE_COOKIE=true' in create and 'MYROUTINE_ORIGIN=' + manager.LOCAL in create
    assert '127.0.0.1:8088:8080' in create and '256m' in create and '10001:10001' in create
    assert 'no-new-privileges:true' in create and '--pull=never' in create and create[-1] == info['image']


@pytest.fixture
def local_engine(tmp_path, monkeypatch):
    # Replace Docker process creation only. Run the actual SQLite migration,
    # backup, restore and validation code on disposable local paths.
    from kidontrack import db
    root = tmp_path / 'managed'
    root.mkdir()
    data = root / 'data'
    data.mkdir()
    path = data / 'myroutine.sqlite3'
    db.init(path)
    with db.tx(True, path=path) as connection:
        connection.execute("INSERT INTO users(username,name,role,password_hash,created_at) VALUES('fixture','Alpha','parent','fixture',?)", (db.now(),))
        connection.execute("INSERT INTO sessions(token_hash,user_id,expires_at) VALUES('test',1,'2099')")
    calls = []
    def container(image, *args, mounts):
        import os
        commands = list(args)
        env = dict(os.environ)
        for directory, target in mounts:
            if target == '/app/data':
                env['MYROUTINE_DATA'] = str(directory)
            else:
                commands[-1] = commands[-1].replace(target.split(':')[0], directory.as_posix())
        return subprocess.check_output([sys.executable, *commands], env=env, text=True)
    monkeypatch.setattr(manager, 'ROOT', root)
    monkeypatch.setattr(manager, 'docker', lambda *args: calls.append(args))
    monkeypatch.setattr(manager, 'isolated', container)
    monkeypatch.setattr(manager, 'prepare', lambda path: path.mkdir(mode=0o700))
    monkeypatch.setattr(manager, 'launch', lambda info: info.update(container='b'*64))
    old = dict(container='a'*64, image='sha256:'+'1'*64, origin=manager.LOCAL, revision=1, fixture=True)
    manager.write_receipt(root / 'current.json', old)
    return old, path, calls


def test_backup_restore_and_session_invalidation(local_engine):
    old, path, calls = local_engine
    first = manager.maintain('backup', '', old, None)['backup']
    assert calls[0][0] == 'stop' and calls[-1][0] == 'start'
    with sqlite3.connect(path) as c:
        c.execute("UPDATE users SET name='Beta'")
    result = manager.maintain('restore', first, old, None)
    with sqlite3.connect(path) as c:
        assert c.execute('SELECT name FROM users').fetchone()[0] == 'Alpha'
        assert c.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 0
    before_restore = manager.verified_copy(result['backup'], old['image']) / 'backup.sqlite3'
    with sqlite3.connect(before_restore) as c:
        assert c.execute('SELECT name FROM users').fetchone()[0] == 'Beta'
    before_restore.write_bytes(b'changed')
    with pytest.raises(manager.Refusal, match='backup'):
        manager.verified_copy(result['backup'], old['image'])


@pytest.mark.parametrize('failure', [False, True])
def test_upgrade_preserves_data_and_rolls_back_on_failed_health(local_engine, failure, monkeypatch):
    old, path, calls = local_engine
    info = dict(revision=2, fixture=True, image='sha256:'+'2'*64)
    monkeypatch.setattr(manager, 'load', lambda *args: None)
    if failure:
        def fail(state):
            state['container'] = 'b'*64
            raise manager.Refusal('health')
        monkeypatch.setattr(manager, 'launch', fail)
        with pytest.raises(manager.Refusal, match='health'):
            manager.maintain('update', '', old, info)
        assert calls[-1] == ('start', old['container'])
    else:
        manager.maintain('update', '', old, info)
    with sqlite3.connect(path) as c:
        assert c.execute('SELECT id,name FROM users').fetchall() == [(1, 'Alpha')]
        assert c.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 1
    receipt = json.loads((manager.ROOT / 'current.json').read_text())
    assert receipt['revision'] == (1 if failure else 2)


def test_private_https_identity_survives_upgrade(tmp_path, monkeypatch):
    from kidontrack import db, local_https
    origin = 'https://192.168.10.25:8443'
    data, target = tmp_path / 'data', tmp_path / 'candidate'
    data.mkdir()
    target.mkdir()
    monkeypatch.setattr(db, 'DB', data / 'myroutine.sqlite3')
    monkeypatch.setenv('MYROUTINE_ORIGIN', origin)
    monkeypatch.setenv('MYROUTINE_SECURE_COOKIE', 'true')
    fingerprint = local_https.generate()['sha256']
    script = manager.COPY_TLS.replace('/old/tls', str(data / 'tls')).replace('/app/data/tls', str(target / 'tls'))
    subprocess.run([sys.executable, '-c', script], check=True)
    monkeypatch.setattr(db, 'DB', target / 'myroutine.sqlite3')
    assert hashlib.sha256(local_https.identity()[1]).hexdigest() == fingerprint


def test_setup_digest_matches_enrollment_contract(tmp_path, monkeypatch):
    from kidontrack import db, installation
    monkeypatch.setattr(db, 'DB', tmp_path / 'myroutine.sqlite3')
    monkeypatch.setattr(manager.os, 'fchown', lambda *args: None)
    code = manager.initial_code(tmp_path)
    assert installation.read_marker() == db.digest(code)
    with pytest.raises(FileExistsError):
        manager.initial_code(tmp_path)


def test_rotate_private_certificate_requires_direct_https(local_engine, monkeypatch):
    from kidontrack import db, local_https
    old, path, calls = local_engine
    with pytest.raises(manager.Refusal, match='certificate'):
        manager.maintain('rotate', '', old, None)
    assert not calls
    monkeypatch.setattr(db, 'DB', path)
    old['origin'] = 'https://192.168.10.25:8443'
    monkeypatch.setenv('MYROUTINE_ORIGIN', old['origin'])
    monkeypatch.setenv('MYROUTINE_SECURE_COOKIE', 'true')
    old['certificate'] = local_https.generate()['sha256']

    def generate(info, target):
        with monkeypatch.context() as temp:
            temp.setattr(db, 'DB', target / path.name)
            info['certificate'] = local_https.generate()['sha256']
    monkeypatch.setattr(manager, 'initialize_tls', generate)
    result = manager.maintain('rotate', '', old, None)
    previous = manager.ROOT / result['backup'] / 'previous' / 'tls' / 'trust.cer'
    assert manager.digest(previous) == old['certificate']
    new = json.loads((manager.ROOT / 'current.json').read_text())
    assert new['certificate'] != old['certificate']
    assert hashlib.sha256(local_https.identity()[1]).hexdigest() == new['certificate']
    with sqlite3.connect(path) as c:
        assert c.execute('SELECT name FROM users').fetchall() == [('Alpha',)]


def test_only_suggest_private_physical_adapter_addresses(monkeypatch):
    import fcntl
    import socket
    monkeypatch.setattr(socket, 'if_nameindex', lambda: list(enumerate(['lo', 'docker0', 'eth0', 'wlan0', 'en1'])))
    def address(sock, code, name):
        assert code == 0x8915
        ip = {b'eth0': '192.168.10.25', b'en1': '203.0.113.8', b'wlan0': '10.0.0.22'}[name.rstrip(b'\0')]
        return bytes(20) + socket.inet_aton(ip)
    monkeypatch.setattr(fcntl, 'ioctl', address)
    assert installer.local_addresses() == ['https://10.0.0.22:8443', 'https://192.168.10.25:8443']


@pytest.mark.parametrize('use_index', [True, False])
def test_containerd_image_id_requires_digest_chain(tmp_path, use_index):
    entries = {}
    def store(raw):
        digest = hashlib.sha256(raw).hexdigest()
        entries['blobs/sha256/' + digest] = raw
        return {'digest': 'sha256:' + digest, 'size': len(raw)}

    config = store(json.dumps({'os': 'linux', 'architecture': 'amd64', 'config': {
        'Labels': {'org.opencontainers.image.revision': COMMIT}, 'User': '10001:10001'}}).encode())
    layer = store(archive({'app/kidontrack/app.py': b'fixture'}))
    manifest = store(json.dumps({'config': config, 'layers': [layer]}).encode())
    root = store(json.dumps({'manifests': [manifest]}).encode()) if use_index else manifest
    entries['index.json'] = json.dumps({'manifests': [root]}).encode()
    layers = ['blobs/sha256/' + layer['digest'][7:]]
    entries['manifest.json'] = json.dumps([{'Config': 'blobs/sha256/' + config['digest'][7:],
                                           'RepoTags': ['docker.io/library/' + builder.TAG], 'Layers': layers}]).encode()
    path = tmp_path / 'save.tar'
    path.write_bytes(archive(entries))
    builder.verify_image(path, 'amd64', COMMIT, root['digest'])
    with pytest.raises(ValueError, match='Unreferenced'):
        builder.verify_image(path, 'amd64', COMMIT, 'sha256:' + '3'*64)
    entries[layers[0]] = archive({'app/kidontrack/app.py': b'changed'})
    path.write_bytes(archive(entries))
    with pytest.raises(ValueError, match='Invalid OCI layer'):
        builder.verify_image(path, 'amd64', COMMIT, root['digest'])


def test_display_qr_requires_matching_installer_pin(monkeypatch):
    addr = 'https://192.168.9.4:8443'
    info = {'origin': addr, 'certificate': 'a' * 64, 'image': 'fixture'}
    def fake(*args):
        assert 'none' in args and args[-1] == 'qr'
        return json.dumps({'qr_png': 'fixture', 'sha256': 'a' * 64})
    monkeypatch.setattr(manager, 'docker', fake)
    assert manager.connection(info, {})['qr_png'] == 'fixture'
    info['certificate'] = 'b' * 64
    assert manager.connection(info, {}) == {}
