"""Synthetic Windows CI check: actual frozen backend, certificate verified."""
import datetime
import ipaddress
import json
import os
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


def main():
    exe = str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        env = dict(os.environ, LOCALAPPDATA=tmp)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, '127.0.0.1')])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now-datetime.timedelta(minutes=1))
                .not_valid_after(now+datetime.timedelta(days=1))
                .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]), False)
                .sign(key, hashes.SHA256()))
        certfile, keyfile = path/'cert.pem', path/'key.pem'
        certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        keyfile.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        origin = f'https://127.0.0.1:{port}'
        config = dict(origin=origin, bind='127.0.0.1', certificate=str(certfile), key=str(keyfile),
                      username='admin', name='Synthetic parent', password='synthetic-test-password')
        run = subprocess.run([exe, 'init'], input=json.dumps(config)+'\n', text=True, env=env, timeout=60)
        assert run.returncode == 0
        assert subprocess.run([exe, 'init'], input=json.dumps(config)+'\n', text=True, env=env, timeout=60).returncode != 0
        proc = subprocess.Popen([exe,'serve'], stdin=subprocess.PIPE, text=True, env=env)
        context = ssl.create_default_context(cafile=str(certfile))
        try:
            for _ in range(60):
                if proc.poll() is not None:
                    raise RuntimeError('Backend exited')
                try:
                    with urllib.request.urlopen(origin+'/api/health', context=context, timeout=2) as response:
                        assert json.load(response)['status'] == 'ok'
                    break
                except (OSError, urllib.error.URLError):
                    time.sleep(.5)
            else:
                raise RuntimeError('HTTPS smoke timed out')
        finally:
            if proc.poll() is None:
                proc.stdin.write('stop\n')
                proc.stdin.flush()
                try:
                    proc.wait(15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise
        assert proc.returncode == 0


if __name__ == '__main__':
    main()
