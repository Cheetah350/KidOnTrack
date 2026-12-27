"""One local HTTPS or legacy loopback process under a DSM package account. No system service access."""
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
import ssl
import struct
import errno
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
    publish(root / POINTER, json.dumps({'directory': data.name, 'origin': origin,
                                       'direct': (root / 'tls').exists()}))


def current(root):
    state = json.loads(regular(root / POINTER).read_text())
    name = state['directory']
    require(re.fullmatch('data(-[a-zA-Z0-9_]+)?', name), 'Invalid data reference')
    data = private(root / name)
    regular(data / 'myroutine.sqlite3')
    address = validate(state['origin'])
    require(state.get('direct', False) is os.path.lexists(root / 'tls'), 'Missing TLS identity')
    if state.get('direct'):
        from kidontrack import lan_https
        lan_https.identity(root / 'tls', address)
    return data, address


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


def choose_address(addresses, defaults):
    from kidontrack.lan_https import private_ip
    eligible = {}
    for device, address in addresses.items():
        if device.startswith(('lo', 'docker', 'veth', 'br-', 'tun', 'tap', 'tailscale', 'wg', 'virbr')):
            continue
        try:
            eligible[device] = str(private_ip(address))
        except ValueError:
            continue
    choices = {value for key, value in eligible.items() if not defaults or key in defaults}
    require(len(choices) == 1, 'Expected one private LAN address')
    return choices.pop()


def detect():
    # Kernel interface and route tables only. No DNS, discovery or outside probe.
    addresses = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for _, name in socket.if_nameindex():
            try:
                raw = fcntl.ioctl(sock.fileno(), 0x8915, struct.pack('256s', name.encode()[:15]))
                addresses[name] = socket.inet_ntoa(raw[20:24])
            except OSError:
                continue
    routes = [line.split() for line in Path('/proc/net/route').read_text().splitlines()[1:]]
    return choose_address(addresses, {r[0] for r in routes if len(r) >= 8 and r[1] == r[7] == '00000000'})


def automatic():
    address = detect()
    for port in range(8443, 8453):
        try:
            with socket.socket() as test:
                test.bind((address, port))
                return f'https://{address}:{port}'
        except OSError as error:
            if error.errno != errno.EADDRINUSE:
                raise
    raise ValueError('No free HTTPS port')


def share():
    # DSM creates this resource. Never create or re-permission a NAS share ourselves.
    name = 'KidOnTrack-Connect'
    volume = Path(os.environ.get('KOT_VOLUME') or BASE.parents[1])
    require(volume.is_absolute(), 'Expected DSM volume')
    managed = Path('/var/packages/KidOnTrack/shares') / name
    folder = managed.resolve(strict=True) if managed.is_symlink() else volume / name
    require(folder.name == name and not folder.is_symlink() and folder.is_dir(), 'Missing DSM share')
    return folder


def connect_card(root, address):
    from kidontrack import lan_https
    lan_https.identity(root / 'tls', address)
    lan_https.export(share(), address, (root / 'tls/trust.cer').read_bytes())


def listener(root):
    if (root / 'tls').exists():
        from kidontrack import lan_https
        return lan_https.endpoint(os.environ['MYROUTINE_ORIGIN'])
    return SERVER


def healthy(root):
    host, port = listener(root)
    if (root / 'tls').exists():
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_verify_locations(cadata=(root / 'tls/trust.cer').read_bytes())
        conn = http.client.HTTPSConnection(host, port, context=context, timeout=2)
    else:
        conn = http.client.HTTPConnection(host, port, timeout=1)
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
    host, port = listener(root)
    require(sock.getsockname() == (host, port), 'Unexpected listener')
    tls = {}
    if (root / 'tls').exists():
        from kidontrack import lan_https
        folder = root / 'tls'
        origin = os.environ['MYROUTINE_ORIGIN']
        chain, key, _ = lan_https.identity(folder, origin)
        os.environ['KOT_LAN_IDENTITY'] = str(folder)
        lan_https.enable_qr(origin, folder / 'trust.cer')
        tls = dict(ssl_certfile=str(chain), ssl_keyfile=str(key), ssl_ciphers='ECDHE+AESGCM:ECDHE+CHACHA20')
    with lock(root / 'service.lock'):
        config = uvicorn.Config('kidontrack.app:app', host=host, port=port, workers=1, **tls,
                                access_log=False, proxy_headers=False, log_level='warning')
        config.load()
        server = uvicorn.Server(config)

        def watch():
            last = time.monotonic()
            while not server.should_exit:
                if tls and time.monotonic() - last >= 3600:
                    try:
                        new_chain, new_key, _ = lan_https.identity(folder, origin)
                        config.ssl.load_cert_chain(new_chain, new_key)
                        last = time.monotonic()
                    except Exception:
                        server.should_exit = True
                        return
                if (root / 'stop').exists():
                    server.should_exit = True
                    return
                time.sleep(0.5)
        threading.Thread(target=watch, daemon=True).start()
        server.run(sockets=[sock])


def start(root):
    if running(root):
        require(healthy(root), 'Existing service is unavailable')
        return
    (root / 'stop').unlink(missing_ok=True)
    # Reserve the exact endpoint before spawning. A different HTTP server
    # answering the health check cannot count as a successful launch.
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(listener(root))
        sock.listen(128)
        fd = sock.fileno()
        child = subprocess.Popen([PYTHON, str(BASE / 'service.py'), str(root.parent), 'serve', str(fd)],
                                 pass_fds=(fd,), start_new_session=True, cwd=BASE, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(120):
            require(child.poll() is None, 'Service exited')
            if running(root) and healthy(root) and child.poll() is None:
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
        if origin != 'auto':
            validate(origin)
        require(reuse in ('false', 'true'), 'Invalid reuse choice')
        code = sys.stdin.buffer.read(513)
        if reuse == 'false':
            from kidontrack.setup_code import valid_setup_code
            require(valid_setup_code(code.decode('utf-8')), 'Invalid setup code')
            require(not os.path.lexists(root), 'Existing installation, explicit reuse required')
            stage = Path(tempfile.mkdtemp(dir=parent, prefix='.setup-'))
            if origin == 'auto':
                from kidontrack import lan_https
                origin = automatic()
                lan_https.provision(stage / 'tls', origin)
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
                if (stage / 'tls').exists():
                    connect_card(stage, origin)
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
            if not running(root):
                return 3
            configure(*current(root))
            return 0 if healthy(root) else 3
        data, address = current(root)
        configure(data, address)
        if action == 'start':
            start(root)
            return
        require(not running(root), 'Stop the package before maintenance')
        if action in ('migrate', 'postinst') and (root / 'tls').exists():
            connect_card(root, address)
        if action == 'postinst':
            require(origin in ('auto', address), 'Different HTTPS address')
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
        print('KidOnTrack: operation failed (' + type(error).__name__ + '). Check the private LAN, '
              'package storage, connection folder and service port. Preserve existing files.', file=sys.stderr)
        sys.exit(1)
