"""Exercise the actual bounded Uvicorn shutdown with a stalled HTTPS request."""
import ipaddress
import socket
import ssl
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from tests.browser_origin import LoopbackOrigin, UVICORN_FIXTURE_ARGS


# A request that has reached the ASGI application but never finishes normally.
APP = '''import asyncio
from pathlib import Path

async def app(scope, receive, send):
    if scope['type'] == 'lifespan':
        await receive()
        await send({'type': 'lifespan.startup.complete'})
        await receive()
        await send({'type': 'lifespan.shutdown.complete'})
        return
    if scope['path'] == '/stall':
        Path(__file__).with_suffix('.entered').touch()
        try:
            await asyncio.Event().wait()
        finally:
            Path(__file__).with_suffix('.cancelled').touch()
    else:
        await send({'type': 'http.response.start', 'status': 200, 'headers': []})
        await send({'type': 'http.response.body', 'body': b'ok'})
'''


@pytest.mark.skipif(sys.platform != 'linux', reason='WebKit origin fixture runs on Linux')
def test_uvicorn_shutdown_with_active_https_request(tmp_path):
    source = tmp_path / 'fixture.py'
    source.write_text(APP, encoding='utf-8')
    entered = source.with_suffix('.entered')
    cancelled = source.with_suffix('.cancelled')
    # A disposable, explicitly trusted loopback certificate; no trust bypass.
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, '127.0.0.1')])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1))
            .not_valid_after(now + timedelta(minutes=10))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]), False)
            .sign(key, hashes.SHA256()))
    cert_file, key_file = tmp_path / 'cert.pem', tmp_path / 'key.pem'
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                         serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    trust = ssl.create_default_context(cafile=str(cert_file))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    origin = f'https://127.0.0.1:{port}'
    processes = []

    def connect():
        raw = socket.create_connection(('127.0.0.1', port), timeout=2)
        try:
            return trust.wrap_socket(raw, server_hostname='127.0.0.1')
        except BaseException:
            raw.close()
            raise

    def launch():
        proc = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'fixture:app',
                                 '--app-dir', str(tmp_path), '--host', '127.0.0.1',
                                 '--port', str(port), '--lifespan', 'on',
                                 '--ssl-certfile', str(cert_file), '--ssl-keyfile', str(key_file),
                                 *UVICORN_FIXTURE_ARGS], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        processes.append(proc)
        deadline = time.monotonic() + 8
        try:
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError('Fixture exited early')
                try:
                    with connect():
                        return proc, origin
                except ConnectionRefusedError:
                    time.sleep(.025)
            raise RuntimeError('Fixture did not start')
        except BaseException:
            proc.kill()
            proc.wait(timeout=5)
            raise

    with LoopbackOrigin(origin, launch) as control:
        # Exercise the problematic second shutdown as well as the first.
        for _ in range(2):
            entered.unlink(missing_ok=True)
            cancelled.unlink(missing_ok=True)
            with connect() as pending:
                pending.sendall(b'GET /stall HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n')
                deadline = time.monotonic() + 5
                while not entered.exists() and time.monotonic() < deadline:
                    time.sleep(.025)
                assert entered.exists(), 'No active ASGI request'
                control.stop()
                control.assert_stopped()
                assert cancelled.exists(), 'Stalled request not cancelled by Uvicorn'
                assert processes[-1].poll() is not None
            control.start()
            with connect() as online:
                online.sendall(b'GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n')
                with online.makefile('rb') as response:
                    assert response.readline().startswith(b'HTTP/1.1 200 ')
    assert all(process.poll() is not None for process in processes)
    control.assert_stopped()
