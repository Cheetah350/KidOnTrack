"""Package bytes and DSM hook simulations. No Docker daemon or NAS is touched."""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import sqlite3
import socket
import sys
import shlex
import tarfile
import zipfile

import pytest

HERE = Path(__file__).resolve().parents[1] / 'packaging/synology'
spec = importlib.util.spec_from_file_location('syno', HERE / 'build_spk.py')
spk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(spk)
SHA = 'a' * 40
CONFIG = json.dumps({'architecture': 'amd64', 'os': 'linux',
                     'config': {'User': '10001:10001', 'Labels': {'org.opencontainers.image.revision': SHA}}}).encode()
IMAGE = 'sha256:' + hashlib.sha256(CONFIG).hexdigest()
ORIGIN = 'https://family.example.invalid:8443'


def kit(tmp_path, *, change=None):
    extras = {'docker-compose.yml', '.env.example', 'setup.sh', 'licenses/debian-docs.tar',
              'licenses/debian-source.tsv', 'licenses/debian-source-plan.json', 'licenses/http_ece-1.2.1.txt',
              'licenses/mpl-runtime.json', 'licenses/sources/certifi-2026.11.20.tar.gz',
              'licenses/sources/pywebpush-2.5.0.tar.gz', 'licenses/sources/py_vapid-1.9.6-py2.py3-none-any.whl',
              'licenses/sources/py-vapid-1.9.6-upstream.tar.gz'}
    files = {name: b'fixture' for name in spk.REQUIRED | extras}
    files.update({'COMMIT.txt': (SHA + '\n').encode(), 'IMAGE-ID.txt': (IMAGE + '\n').encode()})
    docker = io.BytesIO()
    layer = io.BytesIO()
    payload = {name: b'fixture' for name in [
        'usr/local/bin/python3.13', 'usr/local/lib/libpython3.13.so.1.0',
        'usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2', 'usr/lib/x86_64-linux-gnu/libc.so.6',
        'usr/lib/x86_64-linux-gnu/libsqlite3.so.0', 'etc/ssl/certs/ca-certificates.crt',
        'etc/ssl/openssl.cnf', 'app/kidontrack/app.py']}
    for zone in ('Europe/Brussels', 'UTC'):
        payload['usr/share/zoneinfo/' + zone] = (Path('/usr/share/zoneinfo') / zone).read_bytes()
    spk.pack(layer, payload)
    manifest = [{'RepoTags': ['kidontrack:0.9.0-rc1'], 'Layers': ['layer.tar'], 'Config': 'config.json'}]
    spk.pack(docker, {'manifest.json': json.dumps(manifest).encode(), 'config.json': CONFIG, 'layer.tar': layer.getvalue()})
    files[spk.IMAGE] = docker.getvalue()
    files['SHA256SUMS'] = ''.join(hashlib.sha256(v).hexdigest() + '  ' + k + '\n'
                                  for k, v in files.items()).encode()
    if change:
        change(files)
    source = tmp_path / 'kit.zip'
    with zipfile.ZipFile(source, 'w') as archive:
        for name, value in files.items():
            archive.writestr(name, value)
    return source


def package(tmp_path):
    source = kit(tmp_path)
    output = tmp_path / 'fixture.spk'
    spk.build(source, SHA, spk.digest(source), output, 3)
    return output


def test_reproducible_package(tmp_path):
    first = package(tmp_path)
    alt = tmp_path / 'second'
    alt.mkdir()
    assert first.read_bytes() == package(alt).read_bytes()
    with tarfile.open(first) as tar:
        assert b'version="0.9.0-3"' in tar.extractfile('INFO').read()
        assert json.load(tar.extractfile('conf/privilege')) == {'defaults': {'run-as': 'package'}}
        for hook in spk.HOOKS:
            content = tar.extractfile('scripts/' + hook).read()
            for word in (b'docker', b'chown', b'sudo', b'su ', b'10001', b'/volume'):
                assert word not in content
            assert tar.getmember('scripts/' + hook).mode == 0o755
        for suffix in ('', '_fre'):
            wizard = json.load(tar.extractfile('WIZARD_UIFILES/install_uifile' + suffix))
            assert [i['type'] for i in wizard[0]['items']].count('password') == 2
        with tarfile.open(fileobj=tar.extractfile('package.tgz'), mode='r:gz') as body:
            assert spk.REQUIRED <= set(body.getnames())
            assert not {'.kot-setup', '.env', 'data', 'setup.sh', spk.IMAGE}.intersection(body.getnames())
            for path in spk.RUNTIME['BINS'] | {'python', 'maintenance'}:
                assert body.getmember(path).mode == 0o755
            assert all(f.isfile() and f.mode in (0o755, 0o644) for f in body)
            assert b'8088' in body.extractfile('service.py').read()
    with pytest.raises(FileExistsError):
        package(tmp_path)


@pytest.mark.parametrize('bad', ['kit', 'image', 'commit', 'path', 'architecture'])
def test_bad_kit_fails_before_output(tmp_path, bad):
    def change(files):
        if bad == 'image':
            files[spk.IMAGE] += b'bad'
        if bad == 'path':
            files['SHA256SUMS'] += b'0' * 64 + b'  licenses/../../escaped\n'
        if bad == 'architecture':
            files['kidontrack-v0.9RC1-arm64.tar'] = b'bad'
    source = kit(tmp_path, change=change)
    target = tmp_path / 'bad.spk'
    with pytest.raises(ValueError):
        spk.build(source, '1' * 40 if bad == 'commit' else SHA,
                  '0' * 64 if bad == 'kit' else spk.digest(source), target, 1)
    assert not target.exists() and not (tmp_path / 'escaped').exists()


@pytest.fixture
def dsm(tmp_path):
    # Synthetic Docker layers above have no interpreter. Run the exact manager
    # with this test interpreter on a disposable port. The kit acceptance job
    # separately exercises the packed interpreter and unmodified scripts.
    volume = tmp_path / 'volume1'
    dest = volume / '@appstore/KidOnTrack'
    dest.mkdir(parents=True)
    var = volume / '@appdata/KidOnTrack'
    var.mkdir(parents=True)
    link = tmp_path / 'var'
    link.symlink_to(var, target_is_directory=True)
    root = var / 'family'
    with tarfile.open(package(tmp_path)) as outer:
        outer.extractall(tmp_path, filter='data')
        with tarfile.open(tmp_path / 'package.tgz') as inner:
            inner.extractall(dest, filter='data')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    manager = dest / 'service.py'
    manager.write_text(manager.read_text().replace("('127.0.0.1', 8088)", repr(('127.0.0.1', port))))
    (dest / 'python').write_text('#!/bin/sh\nexport PYTHONPATH=' + shlex.quote(str(HERE.parents[1]))
                                 + '\nexec ' + shlex.quote(sys.executable) + ' -B "$@"\n')
    code = secrets.token_hex(16)

    def run(hook, *args, ok=True, **vars):
        entry = dest / hook if hook == 'maintenance' else tmp_path / 'scripts' / hook
        env = dict(os.environ, SYNOPKG_PKGVAR=str(link), SYNOPKG_PKGDEST=str(dest),
                   wizard_code=code, wizard_repeat=code, wizard_origin=ORIGIN)
        env.update(vars)
        result = subprocess.run([entry, *args], env=env, input='', capture_output=True, text=True, timeout=30)
        assert (result.returncode == 0) == ok, (hook, result.stderr)
        assert code not in result.stdout + result.stderr
        return result.returncode
    run.port = port
    yield run, root, code
    if root.is_dir() and not root.is_symlink() and (root / 'service.lock').exists():
        run('start-stop-status', 'stop')


@pytest.mark.parametrize('origin', ['http://example.invalid', 'https://x@y', 'https://x/', 'https://x:65536', 'https://a..b',
                                     'https://x:443', 'https://01.02.03.04', 'https://127.1', 'https://x.999'])
def test_bad_origins(dsm, origin):
    run, root, _ = dsm
    run('postinst', ok=False, wizard_origin=origin)
    assert not root.exists()


def test_package_lifecycle(dsm, tmp_path):
    run, root, code = dsm
    run('preinst', ok=False, wizard_repeat='bad')
    run('preinst')
    assert not root.exists()
    run('postinst')
    marker = root / 'data/.kot-setup'
    assert marker.read_bytes() == (hashlib.sha256(code.encode()).hexdigest() + '\n').encode()
    assert marker.stat().st_mode & 0o777 == 0o600
    run('postinst', ok=False)
    assert run('start-stop-status', 'status', ok=False) == 3
    with socket.socket() as other:
        other.bind(('127.0.0.1', run.port))
        other.listen()
        run('start-stop-status', 'start', ok=False)
        run('start-stop-status', 'stop')
        assert other.getsockname()[1] == run.port
    run('start-stop-status', 'start')
    run('start-stop-status', 'start')
    run('start-stop-status', 'status')
    run('maintenance', 'setup-code', ok=False)
    run('maintenance', 'restore', marker, 'RESTORE', ok=False)
    run('start-stop-status', 'stop')
    run('start-stop-status', 'stop')
    assert run('start-stop-status', 'status', ok=False) == 3
    original = (root / 'active.json').read_bytes()
    db = root / 'data/myroutine.sqlite3'
    with sqlite3.connect(db) as c:
        c.execute("INSERT INTO users(username,name,role,password_hash,created_at) VALUES('fixture','Camille','parent','fixture','2026')")
        c.execute("INSERT INTO sessions(token_hash,user_id,expires_at) VALUES('sample',1,'2099')")
        with sqlite3.connect(tmp_path / 'backup.sqlite3') as copy:
            c.commit()
            c.backup(copy)
    marker.unlink()
    run('preupgrade')
    db.rename(db.with_suffix('.copy'))
    db.write_bytes(b'broken')
    run('postupgrade', ok=False)
    assert (root / 'active.json').read_bytes() == original
    db.with_suffix('.copy').replace(db)
    run('postupgrade')
    current = (root / 'active.json').read_bytes()
    assert current != original
    current_db = root / json.loads(current)['directory'] / db.name
    with sqlite3.connect(current_db) as c:
        assert c.execute('SELECT name FROM users').fetchone()[0] == 'Camille'
        assert c.execute('SELECT count(*) FROM sessions').fetchone()[0] == 1
    run('maintenance', 'restore', tmp_path / 'backup.sqlite3', 'NO', ok=False)
    bad = tmp_path / 'bad.sqlite3'
    bad.write_bytes(b'broken')
    run('maintenance', 'restore', bad, 'RESTORE', ok=False)
    assert (root / 'active.json').read_bytes() == current
    run('maintenance', 'restore', tmp_path / 'backup.sqlite3', 'RESTORE')
    restored = (root / 'active.json').read_bytes()
    assert restored != current
    with sqlite3.connect(root / json.loads(restored)['directory'] / db.name) as c:
        assert c.execute('SELECT name FROM users').fetchone()[0] == 'Camille'
        assert c.execute('SELECT count(*) FROM sessions').fetchone()[0] == 0
    run('preuninst')
    run('postuninst')
    assert db.is_file() and current_db.is_file()
    run('postinst', wizard_reuse='true', wizard_origin='https://other.invalid', ok=False)
    run('postinst', wizard_reuse='true')
    assert not (root / json.loads((root / 'active.json').read_text())['directory'] / '.kot-setup').exists()


def test_refuse_indirect_or_missing_data(dsm, tmp_path):
    run, root, _ = dsm
    foreign = tmp_path / 'preserve'
    foreign.mkdir()
    root.symlink_to(foreign, target_is_directory=True)
    run('postinst', ok=False)
    run('postinst', wizard_reuse='true', ok=False)
    assert not list(foreign.iterdir())
    root.unlink()
    run('postinst')
    (root / 'data/myroutine.sqlite3').write_bytes(b'')
    run('start-stop-status', 'start', ok=False)


def test_update_does_not_extend_unclaimed_installation(dsm):
    run, root, code = dsm
    run('postinst')
    marker = root / 'data/.kot-setup'
    os.utime(marker, (1000, 1000))
    run('postupgrade')
    migrated = root / json.loads((root / 'active.json').read_text())['directory'] / marker.name
    assert migrated.read_bytes() == marker.read_bytes()
    assert migrated.stat().st_mtime == 1000


@pytest.mark.parametrize('length', [12, 19, 20, 128])
def test_wizard_code_works_once_through_real_api(dsm, monkeypatch, length):
    from fastapi.testclient import TestClient
    from kidontrack import app, db, installation

    run, root, code = dsm
    code = 'é' + secrets.token_urlsafe(100)[:length - 1]
    run('preinst', wizard_code=code, wizard_repeat=code)
    run('postinst', wizard_code=code, wizard_repeat=code)
    data = root / 'data'
    monkeypatch.setattr(db, 'DATA', data)
    monkeypatch.setattr(db, 'DB', data / 'myroutine.sqlite3')
    monkeypatch.setattr(app, 'SECURE', True)
    monkeypatch.setenv('MYROUTINE_ORIGIN', ORIGIN)
    installation._ATTEMPTS.clear()
    with TestClient(app.app, base_url=ORIGIN, headers={'X-KidOnTrack': '1', 'Origin': ORIGIN}) as client:
        assert client.get('/api/installation').json() == {'available': True}
        body = dict(username='camille', name='Camille', language='fr',
                    password=secrets.token_urlsafe(24), code=code)
        assert client.post('/api/installation', json=body).status_code == 201
        assert not (data / '.kot-setup').exists()
        assert client.post('/api/installation', json=body).status_code == 409
        with db.tx() as c:
            assert c.execute("SELECT COUNT(*) FROM users WHERE role='parent'").fetchone()[0] == 1
    installation._ATTEMPTS.clear()


@pytest.mark.parametrize('name,alias,reason', [
    ('app/kidontrack/../../escape', None, 'Unsafe layer path'),
    ('app/kidontrack/app.py', '/etc/passwd', 'Unsupported runtime entry'),
    ('usr/share/zoneinfo/UTC', '../../../etc/passwd', 'Unsafe time zone alias'),
    ('usr/lib/x86_64-linux-gnu/libc.so.6', '/lib/libc.so.6', 'Unsafe library alias'),
    ('usr/share/zoneinfo/UTC', 'UTC', 'Circular alias'),
    ('app/kidontrack/app.py', None, 'Missing runtime component'),
])
def test_bad_runtime_layer(tmp_path, name, alias, reason):
    layer = io.BytesIO()
    with tarfile.open(fileobj=layer, mode='w') as archive:
        info = tarfile.TarInfo(name)
        if alias:
            info.type, info.linkname = tarfile.SYMTYPE, alias
        archive.addfile(info)
    image = tmp_path / 'fixture.tar'
    with image.open('wb') as stream:
        spk.pack(stream, {'manifest.json': b'[{"Layers":["layer.tar"]}]', 'layer.tar': layer.getvalue()})
    with pytest.raises(ValueError, match=reason):
        spk.RUNTIME['stage_runtime'](image, tmp_path / 'runtime-test')
    assert not (tmp_path / 'escape').exists()


def test_private_connection_share_and_no_network_input(tmp_path):
    with tarfile.open(package(tmp_path)) as outer:
        resource = json.load(outer.extractfile('conf/resource'))
        assert resource == {'data-share': {'shares': [
            {'name': 'KidOnTrack-Connect', 'permission': {'rw': ['KidOnTrack']}}]}}
        for suffix in ('', '_fre'):
            wizard = outer.extractfile('WIZARD_UIFILES/install_uifile' + suffix).read()
            assert b'wizard_origin' not in wizard
            assert b'KidOnTrack-Connect' in wizard


@pytest.mark.parametrize('code', ['é' * 11, 'x' * 11, 'a b' * 5, 'x' * 129, 'a' * 12 + '\n'])
def test_invalid_temporary_code_cannot_provision(dsm, code):
    run, root, _ = dsm
    for hook in ('preinst', 'postinst'):
        run(hook, ok=False, wizard_code=code, wizard_repeat=code)
    assert not root.exists()


def test_wizard_explains_temporary_code():
    for french in (True, False):
        wizard = spk.wizard(french).decode()
        assert '12' in wizard and '24' in wizard and 'mobile' in wizard and 'parent' in wizard
        assert 'ASCII' not in wizard
