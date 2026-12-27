#!/usr/bin/python3 -I
"""Fixed operations for the system Docker engine. No user paths or shell."""
import base64
import datetime
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import platform
import re
import secrets
import stat
import subprocess
import sys
import time
from urllib.parse import urlsplit

ROOT = Path('/var/lib/kidontrack')
SHARE = Path('/usr/share/kidontrack')
DOCKER = '/usr/bin/docker'
LOCAL = 'http://localhost:8088'
NAME = 'kidontrack'
TAG = NAME + ':0.9.0-rc1'
SNAP = re.compile(r'[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}')
DIGEST = re.compile('[0-9a-f]{64}')
IMAGE = re.compile('sha256:[0-9a-f]{64}')
LIMITS = ['--user', '10001:10001', '--memory', '256m', '--memory-reservation', '128m',
          '--cpu-shares', '256', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true']
# SQLite is parsed only inside a network-isolated, unprivileged container.
VERIFY = """
import sqlite3, sys
c = sqlite3.connect('file:/copy/backup.sqlite3?mode=ro&immutable=1', uri=True)
c.execute("PRAGMA trusted_schema = OFF")
if (c.execute("PRAGMA integrity_check").fetchall() != [('ok',)]
    or c.execute("PRAGMA foreign_key_check").fetchone()
    or not c.execute(
        "SELECT 1 FROM users u WHERE role='parent' AND active=1 AND NOT EXISTS "
        "(SELECT 1 FROM scoped_parents p WHERE p.parent_id=u.id)"
    ).fetchone()):
    sys.exit(1)
"""
# The pre-upgrade copy is a migration input, not a restoration: preserve sessions.
MIGRATE = """
from kidontrack import db
import shutil
shutil.copyfile('/copy/backup.sqlite3', db.DB)
db.DB.chmod(0o600)
db.init()
"""
COPY_TLS = """
from pathlib import Path
import shutil
source = Path('/old/tls')
if source.is_symlink() or any(p.is_symlink() or not p.is_file() for p in source.iterdir()):
    raise ValueError('Invalid local TLS directory')
shutil.copytree(source, '/app/data/tls')
"""


class Refusal(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Refusal(reason)


def mode(origin):
    if origin == LOCAL:
        return 'local'
    try:
        split = urlsplit(origin)
        host = split.hostname
        port = split.port
    except ValueError:
        raise Refusal('origin') from None
    require(host and len(host) <= 253 and origin == 'https://' + host + (f':{port}' if port else '')
            and port != 443 and host != 'localhost', 'origin')
    try:
        address = ipaddress.IPv4Address(host)
    except ValueError:
        labels = host.split('.')
        require(not labels[-1].isdigit() and all(re.fullmatch(
            r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', item) for item in labels), 'origin')
        return 'proxy'
    require(port == 8443 and any(address in ipaddress.ip_network(net)
            for net in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')), 'origin')
    return 'direct'


def digest(path):
    identity = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            identity.update(chunk)
    return identity.hexdigest()


def release(arch):
    info = json.loads((SHARE / 'release.json').read_text())
    kit = SHARE / 'kit'
    require(arch in ('amd64', 'arm64') and info['arch'] == arch, 'arch')
    sums = kit / 'SHA256SUMS'
    require(info['sha256'] == digest(sums), 'integrity')
    for line in sums.read_text(encoding='ascii').splitlines():
        checksum, name = line.split('  ')
        require(not name.startswith('/') and '..' not in name.split('/') and
                DIGEST.fullmatch(checksum) and digest(kit / name) == checksum, 'integrity')
    image = (kit / 'IMAGE-ID.txt').read_text(encoding='ascii').strip()
    require(IMAGE.fullmatch(image) and re.fullmatch('[a-f0-9]{40}', info['commit']) and
            (kit / 'COMMIT.txt').read_text().strip() == info['commit'], 'integrity')
    return dict(info, image=image)


def docker(*args, timeout=300):
    return subprocess.run([DOCKER, '--host=unix:///var/run/docker.sock', *map(str, args)],
                          check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, timeout=timeout, text=True, cwd='/',
                          env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'HOME': '/nonexistent',
                               'DOCKER_CONFIG': '/nonexistent'}).stdout.strip()


def load(info, current=None):
    known = docker('image', 'ls', '-q', '--no-trunc', TAG)
    require(not known or known == info['image'] or
            (current and known == current['image']), 'collision')
    docker('image', 'load', '--input', SHARE / 'kit' / f"kidontrack-v0.9RC1-{info['arch']}.tar")
    actual, = json.loads(docker('image', 'inspect', TAG))
    require(actual['Architecture'] == info['arch'] and actual['Os'] == 'linux' and
            actual['Id'] == info['image'] and actual['Config']['User'] == '10001:10001' and
            actual['Config']['Labels']['org.opencontainers.image.revision'] == info['commit'], 'integrity')


def prepare(data):
    data.mkdir(mode=0o700)
    os.chown(data, 10001, 10001)


def initial_code(data):
    code = secrets.token_hex(32)
    path = data / '.kot-setup'
    with path.open('x', encoding='ascii') as marker:
        os.fchmod(marker.fileno(), 0o600)
        marker.write(hashlib.sha256(code.encode('ascii')).hexdigest() + '\n')
        marker.flush()
        os.fsync(marker.fileno())
        os.fchown(marker.fileno(), 10001, 10001)
    return code


def isolated(image, *args, mounts):
    volumes = [arg for path, target in mounts for arg in ('--volume', f'{path}:{target}')]
    return docker('run', '--pull=never', '--rm', '--network', 'none', '--log-driver', 'none',
                  *LIMITS, *volumes, image, 'python', *args)


def initialize_tls(info, data):
    if mode(info['origin']) == 'direct':
        output = docker('run', '--pull=never', '--rm', '--network', 'none', '--log-driver', 'none',
                        *LIMITS, '--volume', f'{data}:/app/data', '--env', 'MYROUTINE_ORIGIN=' + info['origin'],
                        info['image'], 'python', '-m', 'kidontrack.local_https', 'init')
        info['certificate'] = json.loads(output)['sha256'].replace(':', '').lower()
        require(DIGEST.fullmatch(info['certificate']), 'certificate')


def binding(origin):
    if mode(origin) == 'direct':
        return [urlsplit(origin).hostname + ':8443:8080', '--health-cmd', 'python -m kidontrack.local_https check']
    return ['127.0.0.1:8088:8080']


def launch(info):
    command = ['python', '-m', 'kidontrack.local_https', 'serve'] if mode(info['origin']) == 'direct' else []
    # Create separately so the exact container ID is known even if startup fails.
    instance = docker('create', '--pull=never', '--name', NAME, '--label', 'io.kidontrack.managed=1',
                      '--restart', 'unless-stopped', '--publish', *binding(info['origin']),
                      '--volume', f'{ROOT}/data:/app/data', *LIMITS,
                      '--log-driver', 'json-file', '--log-opt', 'max-size=5m', '--log-opt', 'max-file=3',
                      '--env', 'MYROUTINE_SECURE_COOKIE=true', '--env', 'MYROUTINE_ORIGIN=' + info['origin'],
                      info['image'], *command)
    require(DIGEST.fullmatch(instance), 'engine')
    info['container'] = instance
    docker('start', instance)
    for _ in range(90):
        status = docker('inspect', '--format', '{{.State.Health.Status}}', instance)
        if status == 'healthy':
            return
        time.sleep(1)
    raise Refusal('health')


def current():
    info = json.loads((ROOT / 'current.json').read_text())
    require(DIGEST.fullmatch(info['container']) and IMAGE.fullmatch(info['image']), 'collision')
    mode(info['origin'])
    actual, = json.loads(docker('container', 'inspect', NAME))
    require(actual['Id'] == info['container'] and actual['Image'] == info['image'] and
            actual['Config']['Labels'].get('io.kidontrack.managed') == '1' and
            actual['State']['Running'] and len(actual['Mounts']) == 1 and
            actual['Mounts'][0]['Source'] == str(ROOT / 'data') and
            actual['Mounts'][0]['Destination'] == '/app/data', 'collision')
    data = (ROOT / 'data').lstat()
    require(stat.S_ISDIR(data.st_mode) and data.st_uid == data.st_gid == 10001
            and not data.st_mode & 0o077, 'unsafe')
    return info


def write_receipt(path, info):
    with path.open('x') as out:
        json.dump(info, out)
        out.flush()
        os.fsync(out.fileno())


def snapshot_path(name):
    require(SNAP.fullmatch(name), 'backup')
    return ROOT / name


def verified_copy(name, image):
    folder = snapshot_path(name)
    receipt = json.loads((folder / 'snapshot.json').read_text())
    file = folder / 'copy' / 'backup.sqlite3'
    status = file.lstat()
    require(stat.S_ISREG(status.st_mode) and status.st_nlink == 1 and not status.st_mode & 0o077
            and receipt['digest'] == digest(file), 'backup')
    isolated(image, '-c', VERIFY, mounts=[(file.parent, '/copy:ro')])
    return file.parent


def backup(old, name):
    folder = snapshot_path(name)
    folder.mkdir(mode=0o700)
    copy = folder / 'copy'
    prepare(copy)
    isolated(old['image'], '-m', 'kidontrack.cli', 'backup', '/copy/backup.sqlite3',
             mounts=[(ROOT / 'data', '/app/data'), (copy, '/copy')])
    file = copy / 'backup.sqlite3'
    status = file.lstat()
    require(stat.S_ISREG(status.st_mode) and status.st_nlink == 1, 'unsafe')
    write_receipt(folder / 'snapshot.json', {**old, 'digest': digest(file)})
    return verified_copy(name, old['image'])


def stage(info, old, target, source, restoring, *, rotate=False):
    prepare(target)
    mounts = [(target, '/app/data'), (source, '/copy:ro')]
    if restoring:
        isolated(info['image'], '-m', 'kidontrack.cli', 'restore', '/copy/backup.sqlite3', mounts=mounts)
    else:
        isolated(info['image'], '-c', MIGRATE, mounts=mounts)
    if mode(old['origin']) == 'direct' and not rotate:
        isolated(info['image'], '-c', COPY_TLS, mounts=[(ROOT / 'data', '/old:ro'), (target, '/app/data')])
    else:
        initialize_tls(info, target)


def maintain(action, value, old, info):
    """Stop, check a backup, then switch copies. Never downgrade a migrated DB."""
    if action == 'update':
        require(info['revision'] > old['revision'] and not (info['fixture'] and not old['fixture']), 'version')
        load(info, old)
        info['origin'] = old['origin']
        if 'certificate' in old:
            info['certificate'] = old['certificate']
    else:
        info = {k: v for k, v in old.items() if k != 'container'}
    if action == 'rotate':
        require(mode(old['origin']) == 'direct', 'certificate')
    if action == 'share':
        require(mode(old['origin']) == 'local' and mode(value) != 'local', 'origin')
        info['origin'] = value
    source = verified_copy(value, old['image']) if action == 'restore' else None
    name = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + secrets.token_hex(4)
    folder = snapshot_path(name)
    data = ROOT / 'data'
    target = folder / 'candidate'
    previous = folder / 'previous'
    renamed = False
    docker('stop', '--time', '45', old['container'])
    try:
        if action == 'renew':
            code = isolated(old['image'], '-m', 'kidontrack.cli', 'setup-code', '--generate',
                            mounts=[(data, '/app/data')])
            require(DIGEST.fullmatch(code), 'code')
            return {'origin': old['origin'], 'code': code}
        copy = backup(old, name)
        if action == 'backup':
            return {'origin': old['origin'], 'backup': name}
        stage(info, old, target, source or copy, action == 'restore', rotate=action == 'rotate')
        docker('rename', old['container'], 'kidontrack-previous-' + name)
        renamed = True
        data.rename(previous)
        target.rename(data)
        launch(info)
        write_receipt(folder / 'new.json', info)
        (folder / 'new.json').replace(ROOT / 'current.json')
    except Exception:
        if 'container' in info:
            docker('stop', info['container'])
            docker('rename', info['container'], 'kidontrack-failed-' + name)
        if previous.exists():
            if data.exists():
                data.rename(folder / 'failed')
            previous.rename(data)
        if renamed:
            docker('rename', old['container'], NAME)
            renamed = False
        raise
    finally:
        if not renamed:
            docker('start', old['container'])
    return {'origin': info['origin'], 'backup': name}


def connection(info, result):
    """Offer the public QR only when it matches the persisted installer pin."""
    if mode(info['origin']) == 'direct' and info.get('certificate'):
        try:
            raw = docker('run', '--pull=never', '--rm', '--network', 'none', '--log-driver', 'none',
                         *LIMITS, '--volume', f'{ROOT}/data/tls:/app/data/tls:ro',
                         '--env', 'MYROUTINE_ORIGIN=' + info['origin'], info['image'],
                         'python', '-m', 'kidontrack.local_https', 'qr')
            card = json.loads(raw)
            if (card['sha256'] == info['certificate'] and isinstance(card.get('qr_png'), str)
                    and len(card['qr_png']) < 16000):
                result.update(qr_png=card['qr_png'], fingerprint=info['certificate'])
        except (ValueError, KeyError, TypeError, Refusal, subprocess.SubprocessError):
            # Previous images may lack this optional display command. Preserve
            # the one-time setup code and explicit public-certificate export.
            pass
    return result


def execute(action, value):
    require(action in ('install', 'share', 'update', 'renew', 'backup', 'restore', 'certificate', 'list', 'rotate'), 'action')
    if action in ('install', 'share'):
        mode(value)
    elif action == 'restore':
        snapshot_path(value)
    else:
        require(not value, 'action')
    arch = {'x86_64': 'amd64', 'aarch64': 'arm64', 'arm64': 'arm64'}.get(platform.machine())
    require(arch and platform.system() == 'Linux', 'arch')
    require(int(docker('version', '--format', '{{.Server.Version}}').split('.')[0]) >= 28, 'engine')
    if action == 'install':
        require(not ROOT.exists() and not ROOT.is_symlink() and
                not docker('ps', '-aq', '--filter', 'name=^/kidontrack$'), 'collision')
        info = dict(release(arch), origin=value)
        load(info)
        ROOT.mkdir(mode=0o700)
        data = ROOT / 'data'
        prepare(data)
        code = initial_code(data)
        initialize_tls(info, data)
        try:
            launch(info)
        except Exception:
            if 'container' in info:
                docker('stop', info['container'])
            raise
        write_receipt(ROOT / 'current.json', info)
        return connection(info, {'origin': value, 'code': code})
    status = ROOT.lstat()
    require(stat.S_ISDIR(status.st_mode) and not status.st_uid and not status.st_mode & 0o077, 'unsafe')
    old = current()
    if action == 'list':
        return {'origin': old['origin'], 'backups': sorted(p.name for p in ROOT.iterdir()
                                                       if SNAP.fullmatch(p.name) and (p / 'snapshot.json').is_file())}
    if action == 'certificate':
        require(mode(old['origin']) == 'direct', 'certificate')
        encoded = isolated(old['image'], '-c',
                           "import base64; print(base64.b64encode(open('/app/data/tls/trust.cer','rb').read(16384)).decode())",
                           mounts=[(ROOT / 'data', '/app/data:ro')])
        require(hashlib.sha256(base64.b64decode(encoded, validate=True)).hexdigest() == old['certificate'], 'certificate')
        return {'origin': old['origin'], 'certificate': encoded, 'sha256': old['certificate']}
    result = maintain(action, value, old, release(arch) if action == 'update' else None)
    if action in ('share', 'renew', 'rotate'):
        return connection(current(), result)
    return result


def main():
    os.umask(0o077)
    try:
        require(os.geteuid() == 0 and len(sys.argv) in (2, 3), 'action')
        with open('/run/kidontrack-manager.lock', 'a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = execute(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else '')
        print(json.dumps(result))
        return 0
    except Refusal as exc:
        print(json.dumps({'error': str(exc)}))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        print(json.dumps({'error': 'engine'}))
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
