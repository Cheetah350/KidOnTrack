"""One loopback-only process under a DSM package account. No system service access."""
from contextlib import contextmanager
import fcntl
import hashlib
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
import zoneinfo

BASE = Path(__file__).resolve().parent
SERVER = ('127.0.0.1', 8088)
PYTHON = str(BASE / 'python')
POINTER = 'active.json'


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


def validate(value):
    parsed = urlsplit(value)
    host = parsed.hostname
    port = parsed.port
    require(host and value == 'https://' + host + (f':{port}' if port else '') and
            port != 443 and host != 'localhost' and len(host) <= 253, 'Invalid HTTPS address')
    labels = host.split('.')
    require(all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', item)
                for item in labels), 'Invalid hostname')
    if labels[-1].isdigit():
        address = ipaddress.IPv4Address(host)
        require(any(address in ipaddress.ip_network(net) for net in
                    ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')), 'Private IP required')
    return value


def private(path):
    meta = path.lstat()
    require(stat.S_ISDIR(meta.st_mode) and meta.st_uid == os.geteuid()
            and meta.st_mode & 0o077 == 0, 'Unsafe package data directory')
    return path


def regular(path):
    meta = path.lstat()
    require(stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1 and
            meta.st_uid == os.geteuid() and meta.st_size, 'Unexpected file')
    return path


@contextmanager
def lock(path):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), 'r+b') as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def running(root):
    try:
        with lock(root / 'service.lock'):
            return False
    except BlockingIOError:
        return True


def publish(path, text):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', delete=False) as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def activate(root, data, origin):
    publish(root / POINTER, json.dumps({'directory': data.name, 'origin': origin}))


def current(root):
    state = json.loads(regular(root / POINTER).read_text())
    name = state['directory']
    require(re.fullmatch('data(-[a-zA-Z0-9_]+)?', name), 'Invalid data reference')
    data = private(root / name)
    regular(data / 'myroutine.sqlite3')
    return data, validate(state['origin'])


def configure(data, origin):
    os.environ.update(MYROUTINE_ORIGIN=origin, MYROUTINE_SECURE_COOKIE='true',
                      MYROUTINE_DATA=str(data), HOME=str(data), TMPDIR=str(data))
    tempfile.tempdir = str(data)
    sys.executable = PYTHON  # Keep the isolated PDF subprocess on the same runtime.
    zoneinfo.reset_tzpath([str(BASE / 'runtime/zoneinfo')])


def staged(root, data, origin, backup=None):
    target = Path(tempfile.mkdtemp(prefix='data-', dir=root))
    configure(target, origin)
    if backup is not None:
        require(backup.is_absolute() and not backup.is_symlink() and backup.is_file(),
                'Expected a separate readable SQLite backup')
        subprocess.run([PYTHON, '-m', 'kidontrack.cli', 'restore', str(backup)], check=True)
    else:
        # Keep the source and WAL together. SQLite supplies a consistent snapshot.
        with sqlite3.connect((data / 'myroutine.sqlite3').as_uri() + '?mode=ro', uri=True) as src:
            with sqlite3.connect(target / 'myroutine.sqlite3') as dst:
                src.backup(dst)
        if os.path.lexists(data / '.kot-setup'):
            # Preserve the original deadline, never silently renew a pending code.
            marker = regular(data / '.kot-setup')
            require(marker.stat().st_mode & 0o777 == 0o600, 'Invalid pending code permissions')
            temp = target / marker.name
            temp.write_bytes(marker.read_bytes())
            os.utime(temp, ns=(marker.stat().st_atime_ns, marker.stat().st_mtime_ns))
    from kidontrack import db
    db.init()
    with db.tx() as c:
        require(c.execute('PRAGMA integrity_check').fetchall()[0][0] == 'ok'
                and c.execute('PRAGMA foreign_key_check').fetchone() is None, 'Invalid database')
    activate(root, target, origin)


def healthy():
    conn = http.client.HTTPConnection(*SERVER, timeout=1)
    try:
        conn.request('GET', '/api/health')
        response = conn.getresponse()
        return response.status == 200 and json.loads(response.read(4096)).get('status') == 'ok'
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def serve(root, fd):
    import uvicorn
    sock = socket.socket(fileno=fd)
    require(sock.getsockname() == SERVER, 'Unexpected listener')
    with lock(root / 'service.lock'):
        config = uvicorn.Config('kidontrack.app:app', host=SERVER[0], port=SERVER[1], workers=1,
                                access_log=False, proxy_headers=False, log_level='warning')
        server = uvicorn.Server(config)

        def watch():
            while not server.should_exit:
                if (root / 'stop').exists():
                    server.should_exit = True
                    return
                time.sleep(0.5)
        threading.Thread(target=watch, daemon=True).start()
        server.run(sockets=[sock])


def start(root):
    if running(root):
        require(healthy(), 'Existing service is unavailable')
        return
    (root / 'stop').unlink(missing_ok=True)
    # Reserve the exact endpoint before spawning. A different HTTP server
    # answering the health check cannot count as a successful launch.
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(SERVER)
        sock.listen(128)
        fd = sock.fileno()
        child = subprocess.Popen([PYTHON, str(BASE / 'service.py'), str(root.parent), 'serve', str(fd)],
                                 pass_fds=(fd,), start_new_session=True, cwd=BASE, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(120):
            require(child.poll() is None, 'Service exited')
            if running(root) and healthy() and child.poll() is None:
                return
            time.sleep(0.25)
        raise ValueError('Startup timeout')
    except BaseException:
        child.terminate()
        child.wait(timeout=10)
        raise


def stop(root):
    if running(root):
        # No PID signalling, even after a crash or a recycled process ID.
        publish(root / 'stop', 'stop')
        for _ in range(140):
            if not running(root):
                return
            time.sleep(0.25)
        raise ValueError('Shutdown timeout')


def main(var, action, *args):
    os.umask(0o077)
    require(os.geteuid() != 0, 'Dedicated account required')
    # DSM may use a managed symlink for var. Never follow a link below it.
    parent = Path(var).resolve(strict=True)
    root = parent / 'family'
    if action == 'postinst':
        origin, reuse = args
        validate(origin)
        require(reuse in ('false', 'true'), 'Invalid reuse choice')
        code = sys.stdin.buffer.read(129)
        if reuse == 'false':
            require(re.fullmatch(rb'[!-~]{20,128}', code), 'Invalid setup code')
            require(not os.path.lexists(root), 'Existing installation, explicit reuse required')
            stage = Path(tempfile.mkdtemp(dir=parent, prefix='.setup-'))
            data = stage / 'data'
            data.mkdir(mode=0o700)
            configure(data, origin)
            from kidontrack import db
            db.init()
            publish(data / '.kot-setup', hashlib.sha256(code).hexdigest() + '\n')
            activate(stage, data, origin)
            # Atomic publication. Never replace a previously initialized family,
            # even on simultaneous post-install attempts or an interrupted setup.
            with lock(parent / '.install.lock'):
                require(not os.path.lexists(root), 'Existing installation')
                stage.rename(root)
            return
    private(root)
    if action == 'serve':
        configure(*current(root))
        serve(root, int(args[0]))
        return
    with lock(root / 'management.lock'):
        if action == 'stop':
            stop(root)
            return
        if action == 'status':
            return 0 if running(root) and healthy() else 3
        data, address = current(root)
        configure(data, address)
        if action == 'start':
            start(root)
            return
        require(not running(root), 'Stop the package before maintenance')
        if action == 'postinst':
            require(origin == address, 'Different HTTPS address')
            staged(root, data, address)
        elif action == 'migrate':
            staged(root, data, address)
        elif action == 'setup-code' and not args:
            subprocess.run([PYTHON, '-m', 'kidontrack.cli', 'setup-code'], check=True)
        elif action == 'restore' and len(args) == 2 and args[1] == 'RESTORE':
            staged(root, data, address, Path(args[0]))
        else:
            raise ValueError('Invalid operation')


if __name__ == '__main__':
    try:
        sys.exit(main(*sys.argv[1:]))
    except Exception as error:
        print('KidOnTrack: operation failed (' + type(error).__name__ + '). Check the private HTTPS address, '
              'package storage, service state and local port 8088. Preserve existing files.', file=sys.stderr)
        sys.exit(1)
