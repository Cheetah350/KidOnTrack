"""Windows-only launcher for the unchanged one-worker FastAPI backend.

Configuration uses an explicitly chosen private bind address and a trusted TLS
certificate. No certificate bypass, firewall rules, public binding or router edits.
The tray process sends the initial password on stdin, never on a command line.
"""
import argparse
import ipaddress
import json
import os
import re
import ssl
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit

PRIVATE = tuple(ipaddress.ip_network(x) for x in
                ('127.0.0.0/8', '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16',
                 '::1/128', 'fc00::/7'))


def validate_config(value):
    origin = value['origin']
    url = urlsplit(origin)
    if (url.scheme != 'https' or not url.hostname or url.username or url.password
            or url.path or url.query or url.fragment or origin != origin.strip()):
        raise ValueError('A canonical HTTPS origin without a path is required')
    port = url.port or 443
    if not 1 <= port <= 65535:
        raise ValueError('Invalid port')
    bind = ipaddress.ip_address(value['bind'])
    if not any(bind.version == net.version and bind in net for net in PRIVATE):
        raise ValueError('Select a private LAN or loopback bind address')
    certificate = Path(value['certificate']).resolve(strict=True)
    key = Path(value['key']).resolve(strict=True)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(str(certificate), str(key))
    return {'origin': origin, 'bind': str(bind), 'certificate': str(certificate), 'key': str(key)}


def profile():
    return Path(os.environ['LOCALAPPDATA']) / 'KidOnTrack' / 'Server'


def configure_environment(directory, config):
    os.environ['MYROUTINE_DATA'] = str(directory / 'data')
    os.environ['MYROUTINE_ORIGIN'] = config['origin']
    os.environ['MYROUTINE_SECURE_COOKIE'] = 'true'
    os.environ.setdefault('TZ', 'Europe/Brussels')


def initialize(directory, value):
    config = validate_config(value)
    username, name, password = value['username'], value['name'].strip(), value['password']
    if (not re.fullmatch(r'[A-Za-z0-9_.-]{3,40}', username) or not 1 <= len(name) <= 60
            or not 12 <= len(password) <= 128):
        raise ValueError('Invalid first account')
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / 'config.json').exists() or (directory / 'data' / 'myroutine.sqlite3').exists():
        raise ValueError('Existing profile: initialization refused')
    configure_environment(directory, config)
    from kidontrack import db
    db.init()
    with db.tx(True) as c:
        if c.execute('SELECT 1 FROM users LIMIT 1').fetchone():
            raise ValueError('Existing accounts: initialization refused')
        c.execute('INSERT INTO users(username,name,role,password_hash,created_at) VALUES(?,?,?,?,?)',
                  (username, name, 'parent', db.hash_password(password), db.now()))
    temporary = directory / 'config.tmp'
    temporary.write_text(json.dumps(config), encoding='utf-8')
    temporary.replace(directory / 'config.json')


def serve(directory):
    config = validate_config(json.loads((directory / 'config.json').read_text(encoding='utf-8')))
    configure_environment(directory, config)
    import uvicorn
    from kidontrack.app import app
    server = uvicorn.Server(uvicorn.Config(
        app, host=config['bind'], port=urlsplit(config['origin']).port or 443,
        ssl_certfile=config['certificate'], ssl_keyfile=config['key'],
        workers=1, access_log=False, log_level='warning',
    ))

    def control():
        # Closing the tray's stdin also requests a clean shutdown.
        sys.stdin.readline()
        server.should_exit = True

    threading.Thread(target=control, daemon=True).start()
    server.run()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['init', 'serve', 'check'])
    action = parser.parse_args().action
    try:
        if action == 'init':
            raw = sys.stdin.readline(65537)
            if len(raw) > 65536:
                raise ValueError('Input too long')
            initialize(profile(), json.loads(raw))
        elif action == 'check':
            validate_config(json.loads((profile() / 'config.json').read_text(encoding='utf-8')))
        else:
            serve(profile())
    except (ValueError, KeyError, TypeError, OSError, RuntimeError):
        # Do not echo configuration paths, tokens, or the initial password.
        print('KidOnTrack configuration or startup refused.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
