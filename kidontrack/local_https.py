"""Opt-in container TLS for a specific private IPv4 address. Never installs trust."""
import argparse
import http.client
import ipaddress
import json
import os
from pathlib import Path
import socket
import ssl
import stat
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes

from . import db, lan_https


def endpoint():
    origin = os.environ.get('MYROUTINE_ORIGIN', '')
    parsed = urlsplit(origin)
    address = ipaddress.IPv4Address(parsed.hostname or '')
    networks = ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')
    if (not any(address in ipaddress.ip_network(n) for n in networks)
            or origin != f'https://{address}:8443'
            or os.environ.get('MYROUTINE_SECURE_COOKIE', 'true').lower() != 'true'):
        raise ValueError('Private IPv4 HTTPS on port 8443 and secure cookies required')
    return origin, str(address)


def generate():
    origin, bind = endpoint()
    target = db.DB.parent / 'tls'
    if os.path.lexists(target):
        raise ValueError('Existing identity, refusing to replace it')
    import tempfile
    db.DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=db.DB.parent) as tmp:
        folder = Path(tmp) / 'tls'
        lan_https.provision(folder, origin)
        _, _, leaf = lan_https.identity(folder, origin)
        root = x509.load_der_x509_certificate((folder / 'trust.cer').read_bytes())
        folder.rename(target)
    return {'sha256': root.fingerprint(hashes.SHA256()).hex(),
            'expires': leaf.not_valid_after_utc.isoformat()}


def identity():
    _, bind = endpoint()
    directory = db.DB.parent / 'tls'
    if os.path.lexists(directory / 'chain-0.pem'):
        _, _, cert = lan_https.identity(directory, endpoint()[0])
        der = (directory / 'trust.cer').read_bytes()
        return directory, der, cert, x509.load_der_x509_certificate(der)
    for name in ('', 'server.pem', 'server-key.pem', 'trust.cer'):
        meta = (directory / name).lstat()
        if (meta.st_uid != os.geteuid() or meta.st_mode & 0o077
                or not (stat.S_ISDIR(meta.st_mode) if not name else
                        stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1)):
            raise ValueError('Invalid identity file or permissions')
    der = (directory / 'trust.cer').read_bytes()
    cert = x509.load_pem_x509_certificate((directory / 'server.pem').read_bytes())
    issuer = x509.load_der_x509_certificate(der)
    cert.verify_directly_issued_by(issuer)
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    if san.get_values_for_type(x509.IPAddress) != [ipaddress.ip_address(bind)]:
        raise ValueError('Origin does not match the existing identity')
    return directory, der, cert, issuer


def check():
    # Probe loopback inside the container with real TLS chain and IP checks.
    # No DNS, private network request, proxy or unverified fallback.
    _, bind = endpoint()
    _, der, _, _ = identity()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cadata=der)
    with socket.create_connection(('127.0.0.1', 8080), timeout=5) as raw:
        with context.wrap_socket(raw, server_hostname=bind) as conn:
            conn.sendall(f'GET /api/health HTTP/1.1\r\nHost: {bind}:8443\r\nConnection: close\r\n\r\n'.encode('ascii'))
            with http.client.HTTPResponse(conn) as response:
                response.begin()
                if response.status != 200 or json.loads(response.read(4096)).get('status') != 'ok':
                    raise RuntimeError('Unhealthy')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('init', 'info', 'serve', 'check', 'qr'))
    command = parser.parse_args().action
    if command == 'init':
        print(json.dumps(generate()))
    elif command == 'qr':
        directory, der, _, issuer = identity()
        result = {'sha256': issuer.fingerprint(hashes.SHA256()).hex()}
        if (directory / 'chain-0.pem').exists():
            result['qr_png'] = lan_https.qr_png(endpoint()[0], der)
        print(json.dumps(result))
    elif command == 'info':
        _, _, cert, issuer = identity()
        print(json.dumps({'sha256': issuer.fingerprint(hashes.SHA256()).hex(),
                          'expires': cert.not_valid_after_utc.isoformat()}))
    elif command == 'check':
        check()
    elif command == 'serve':
        import uvicorn
        os.environ['KOT_MANAGED_TLS'] = '1'
        directory, _, _, _ = identity()
        if (directory / 'chain-0.pem').exists():
            lan_https.rotating_server('kidontrack.app:app', endpoint()[0], directory,
                                      '0.0.0.0', 8080).run()  # nosec B104: container namespace
            return
        uvicorn.run('kidontrack.app:app', host='0.0.0.0', port=8080, workers=1,  # nosec B104: container namespace
                    ssl_certfile=str(directory / 'server.pem'), ssl_keyfile=str(directory / 'server-key.pem'),
                    proxy_headers=False, access_log=False)


if __name__ == '__main__':
    main()
