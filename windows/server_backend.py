"""Windows-only launcher for the unchanged one-worker FastAPI backend.

Configuration uses an explicitly chosen private bind address and a trusted TLS
certificate. No certificate bypass, firewall rules, public binding or router edits.
The tray process sends the initial password on stdin, never on a command line.
"""
import argparse
import json
import os
import re
import ssl
import sys
import threading
import tempfile
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from windows.local_tls import endpoint, generate


def validate_config(value):
    origin = value['origin']
    url, bind, host_ip = endpoint(origin,value['bind'])
    certificate = Path(value['certificate']).resolve(strict=True)
    key = Path(value['key']).resolve(strict=True)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(str(certificate), str(key))
    # Check the leaf certificate before writing an account or configuration.
    # This is not a trust-store validation: clients must independently trust it.
    from cryptography import x509
    leaf = x509.load_pem_x509_certificate(certificate.read_bytes())
    now = datetime.now(timezone.utc)
    if not leaf.not_valid_before_utc <= now < leaf.not_valid_after_utc:
        raise ValueError('TLS certificate is not currently valid')
    try:
        san = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound as exc:
        raise ValueError('TLS certificate requires a matching subject alternative name') from exc
    if host_ip is not None:
        matched = host_ip in san.get_values_for_type(x509.IPAddress)
    else:
        matched = url.hostname.lower() in {n.lower() for n in san.get_values_for_type(x509.DNSName)}
    if not matched:
        raise ValueError('TLS certificate does not match the HTTPS address')
    return {'origin': origin, 'bind': str(bind), 'certificate': str(certificate), 'key': str(key)}


def profile():
    return Path(os.environ['LOCALAPPDATA']) / 'KidOnTrack' / 'Server'


def _saved_config(directory):
    path=directory/'config.json'
    with path.open('rb') as stream:
        raw=stream.read(16385)
    if len(raw)>16384:
        raise ValueError('Configuration too large')
    config=json.loads(raw)
    endpoint(config['origin'],config['bind'])
    return path,raw,config


def _durable_file(directory,prefix,suffix,content):
    fd,name=tempfile.mkstemp(prefix=prefix,suffix=suffix,dir=directory)
    path=Path(name)
    try:
        with os.fdopen(fd,'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        return path
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def replace_certificate(directory,value):
    """Update paths only, preserving the origin and all application data.

    The tray must stop the server first. Existing certificates remain untouched.
    A valid prior pair can be restored by selecting it again in the tray.
    """
    if set(value)!= {'certificate','key'}:
        raise ValueError('Only certificate and key paths may change')
    path,raw,old=_saved_config(directory)
    updated=validate_config({'origin':old['origin'],'bind':old['bind'],**value})
    if updated['certificate']==old['certificate'] and updated['key']==old['key']:
        return {'origin':old['origin'],'changed':'no'}
    temporary=_durable_file(directory,'config-next-','.tmp',
                            json.dumps(updated).encode())
    try:
        if path.read_bytes()!=raw:
            raise ValueError('Configuration changed; retry')
        backup=_durable_file(directory,'config-previous-','.json',raw)
        # Replacing a file does not touch the previous key, DB or device state.
        os.replace(temporary,path)
        return {'origin':updated['origin'],'changed':'yes','previous_config':str(backup)}
    finally:
        temporary.unlink(missing_ok=True)


def identity_info(directory):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    config=validate_config(json.loads((directory/'config.json').read_text(encoding='utf-8')))
    cert_path=Path(config['certificate'])
    result={'origin':config['origin']}
    folder=cert_path.parent
    if (folder.parent==directory.resolve() and folder.name.startswith('tls-')
            and cert_path.name=='server.pem' and Path(config['key'])==folder/'server-key.pem'):
        trust=folder/'trust.cer'
        if trust.is_file() and not trust.is_symlink() and trust.stat().st_size<=16384:
            root=x509.load_der_x509_certificate(trust.read_bytes())
            leaf=x509.load_pem_x509_certificate(cert_path.read_bytes())
            root.verify_directly_issued_by(root)
            leaf.verify_directly_issued_by(root)
            if not root.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
                raise ValueError('Issuer is not a CA')
            result.update(trust=str(trust),sha256=root.fingerprint(hashes.SHA256()).hex(),
                          expires=leaf.not_valid_after_utc.isoformat())
    return result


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
    parser.add_argument('action', choices=['init', 'serve', 'check', 'prepare-tls', 'identity-info', 'prepare-renewal', 'replace-tls', 'announce-lan', 'pdf-extract', 'check-zeroconf'])
    action = parser.parse_args().action
    try:
        if action == 'check-zeroconf':
            from windows.discovery_runtime import report
            print(json.dumps(report()),flush=True)
            return 0
        if action == 'pdf-extract':
            from kidontrack.pdf_extract import main as extract_pdf
            return extract_pdf()
        if action == 'prepare-tls':
            raw = sys.stdin.readline(4097)
            if len(raw) > 4096:
                raise ValueError('Input too long')
            value = json.loads(raw)
            result = generate(profile(),value['origin'],value['bind'])
            print(json.dumps(result),flush=True)
        elif action == 'init':
            raw = sys.stdin.readline(65537)
            if len(raw) > 65536:
                raise ValueError('Input too long')
            initialize(profile(), json.loads(raw))
        elif action == 'prepare-renewal':
            _,_,old=_saved_config(profile())
            print(json.dumps(generate(profile(),old['origin'],old['bind'],replacement=True)),flush=True)
        elif action == 'replace-tls':
            raw=sys.stdin.readline(16385)
            if len(raw)>16384:
                raise ValueError('Input too long')
            print(json.dumps(replace_certificate(profile(),json.loads(raw))),flush=True)
        elif action == 'announce-lan':
            from windows.lan_discovery import announce
            config=validate_config(_saved_config(profile())[2])
            stopped=threading.Event()
            def stop_announcement():
                sys.stdin.readline()
                stopped.set()
            threading.Thread(target=stop_announcement,daemon=True).start()
            announce(config['origin'],config['bind'],stopped)
        elif action == 'identity-info':
            print(json.dumps(identity_info(profile())),flush=True)
        elif action == 'check':
            validate_config(json.loads((profile() / 'config.json').read_text(encoding='utf-8')))
        else:
            serve(profile())
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, ImportError, subprocess.SubprocessError):
        # Do not echo configuration paths, tokens, or the initial password.
        print('KidOnTrack configuration or startup refused.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
