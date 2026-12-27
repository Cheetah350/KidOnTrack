"""Package bytes and DSM hook simulations. No Docker daemon or NAS is touched."""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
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
    spk.pack(layer, {'app/fixture': b'fixture'})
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
        for hook in spk.HOOKS:
            assert tar.getmember('scripts/' + hook).mode == 0o755
        for suffix in ('', '_fre'):
            wizard = json.load(tar.extractfile('WIZARD_UIFILES/install_uifile' + suffix))
            assert [i['type'] for i in wizard[0]['items']].count('password') == 2
        with tarfile.open(fileobj=tar.extractfile('package.tgz'), mode='r:gz') as body:
            assert spk.REQUIRED <= set(body.getnames())
            assert not {'.kot-setup', '.env', 'data'}.intersection(body.getnames())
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
    volume = tmp_path / 'volume1'
    dest = volume / '@appstore/KidOnTrack'
    dest.mkdir(parents=True)
    root = volume / '@KidOnTrack'
    with tarfile.open(package(tmp_path)) as outer:
        outer.extractall(tmp_path, filter='data')
        with tarfile.open(tmp_path / 'package.tgz') as inner:
            inner.extractall(dest, filter='data')
    tools = tmp_path / 'bin'
    tools.mkdir()
    def shim(name, script):
        path = tools / name
        path.write_text('#!/bin/bash\nset -eu\n' + script)
        path.chmod(0o700)
    shim('id', 'echo 0')
    shim('uname', 'echo x86_64')
    shim('stat', 'if [[ "$3" == */@KidOnTrack ]]; then echo 0:0:700; else echo 10001:10001:700; fi')
    shim('chown', 'echo "$@" >> "$log"')
    shim('docker', r'''
[[ -z ${wizard_code+x} && -z ${wizard_repeat+x} ]]
echo "$*" >> "$log"
[[ "$1" == --host && "$2" == unix:///var/run/docker.sock ]]
shift 2
case "$1" in
    info|exec) exit 0;;
    image)
        case "$2" in
            ls) echo "${foreign:-}";;
            inspect) if [[ "$5" == sha256:* ]]; then echo "$image amd64/linux $sha"; else echo "$image"; fi;;
            load|tag|rm) exit 0;;
            *) exit 54;;
        esac;;
    container) if [[ -s "$state" ]]; then cat "$state"; fi;;
    run)
        if [[ "$2" == -d ]]; then printf '%064d\n' 42 | tee "$state"
        elif [[ -n ${fault:-} ]]; then exit 13
        elif [[ "$*" == *"cli restore"* ]]; then
            for arg in "$@"; do
                if [[ "$arg" == type=bind,src=*,dst=/app/data ]]; then
                    source=${arg#type=bind,src=}
                    echo fixture > "${source%,dst=/app/data}/myroutine.sqlite3"
                fi
            done
        fi;;
    inspect) echo true;;
    stop) : > "$state";;
    *) exit 55;;
esac
''')
    code = secrets.token_hex(16)
    def run(hook, *args, ok=True, **vars):
        entry = dest / hook if hook == 'maintenance' else tmp_path / 'scripts' / hook
        # Redirect only the DSM paths to a disposable volume and doubles.
        rewritten = (HERE / 'lifecycle.sh').read_text().replace(
            'export PATH=', f'export PATH={tools}:').replace('^/volume', f'^{tmp_path}/volume')
        entry.write_text(rewritten)
        env = dict(os.environ, SYNOPKG_PKGDEST_VOL=str(volume), SYNOPKG_PKGDEST=str(dest),
                   wizard_code=code, wizard_repeat=code, wizard_origin=ORIGIN, sha=SHA, image=IMAGE,
                   state=str(tmp_path / 'state'), log=str(tmp_path / 'log'))
        env.update(vars)
        result = subprocess.run(['bash', entry, *args], env=env, capture_output=True, text=True, timeout=8)
        assert (result.returncode == 0) == ok, result.stderr
        assert code not in result.stdout + result.stderr + (tmp_path / 'log').read_text()
        return result.returncode
    return run, root, code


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
    run('postinst', ok=False, foreign='sha256:' + 'c' * 64)
    assert not root.exists()
    run('postinst')
    marker = root / 'data/.kot-setup'
    assert marker.read_bytes() == (hashlib.sha256(code.encode()).hexdigest() + '\n').encode()
    assert marker.stat().st_mode & 0o777 == 0o600
    run('postinst', ok=False)
    run('start-stop-status', 'start')
    run('start-stop-status', 'start')
    run('start-stop-status', 'status')
    run('maintenance', 'setup-code', ok=False)
    record = (tmp_path / 'state').read_text()
    (tmp_path / 'state').write_text('b' * 64)
    run('start-stop-status', 'stop', ok=False)
    (tmp_path / 'state').write_text(record)
    run('start-stop-status', 'stop')
    assert run('start-stop-status', 'status', ok=False) == 3
    run('maintenance', 'setup-code')
    log = (tmp_path / 'log').read_text()
    assert log.count('run -d ') == 1 and '-p 127.0.0.1:8088:8080' in log
    assert '--cap-drop ALL' in log and '--memory 256m' in log and '--user 10001:10001' in log
    assert 'src=/var/run/docker.sock' not in log and '--privileged' not in log
    assert 'MYROUTINE_ORIGIN=' + ORIGIN in log and 'MYROUTINE_SECURE_COOKIE=true' in log
    original = (root / 'active').read_bytes()
    backup = root / 'data/myroutine.sqlite3'
    backup.write_bytes(b'preserved')
    run('preupgrade')
    run('postupgrade', fault='yes', ok=False)
    assert (root / 'active').read_bytes() == original
    run('postupgrade')
    current = (root / 'active').read_bytes()
    assert current != original
    assert (root / current.decode().split()[1] / backup.name).read_bytes() == b'preserved'
    (root / current.decode().split()[1] / backup.name).write_bytes(b'')
    run('start-stop-status', 'start', ok=False)
    run('maintenance', 'restore', backup, 'NO', ok=False)
    run('maintenance', 'restore', backup, 'RESTORE', fault='yes', ok=False)
    assert (root / 'active').read_bytes() == current
    run('maintenance', 'restore', backup, 'RESTORE')
    assert (root / 'active').read_bytes() != current
    run('preuninst')
    run('postuninst')
    assert backup.read_bytes() == b'preserved'
    run('postinst', wizard_reuse='true')
    assert marker.read_bytes() == (hashlib.sha256(code.encode()).hexdigest() + '\n').encode()


def test_wizard_code_works_once_through_real_api(dsm, monkeypatch):
    from fastapi.testclient import TestClient
    from kidontrack import app, db, installation

    run, root, code = dsm
    run('postinst')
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
