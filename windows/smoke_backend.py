"""Synthetic Windows CI check: actual frozen backend, certificate verified."""
import base64
import datetime
import http.cookiejar
import io
import ipaddress
import json
import os
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


def synthetic_pdf(pages=1, encrypted=False):
    writer = PdfWriter()
    font = DictionaryObject({
        NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'),
        NameObject('/BaseFont'): NameObject('/Helvetica'), NameObject('/Encoding'): NameObject('/WinAnsiEncoding'),
    })
    font_ref = writer._add_object(font)
    for _ in range(pages):
        page = writer.add_blank_page(612, 792)
        page[NameObject('/Resources')] = DictionaryObject({
            NameObject('/Font'): DictionaryObject({NameObject('/F1'): font_ref}),
        })
        stream = DecodedStreamObject()
        stream.set_data(b'BT /F1 20 Tf 50 700 Td <C9636F6C652073796E7468E97469717565> Tj ET')
        page[NameObject('/Contents')] = writer._add_object(stream)
    if encrypted:
        writer.encrypt('fixture-only')
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def check_pdf_import(origin, context, config):
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=context),
                                        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def post(path, value, status=200):
        request = urllib.request.Request(origin + path, data=json.dumps(value).encode(),
                                         headers={'Content-Type': 'application/json',
                                                  'X-KidOnTrack': '1', 'Origin': origin})
        try:
            with opener.open(request, timeout=20) as response:
                assert response.status == status
                return json.load(response)
        except urllib.error.HTTPError as error:
            assert error.code == status, (path, error.code, status)
            return json.load(error)

    post('/api/login', {k: config[k] for k in ('username', 'password')})
    uid = post('/api/users', {'username': 'fixture-child', 'name': 'Fixture child',
                             'password': 'fixture-child-password'})['id']

    def preview(raw, status=200):
        return post('/api/family/import/preview', {'child_id': uid, 'format': 'pdf',
                    'content': base64.b64encode(raw).decode()}, status)

    valid = synthetic_pdf()
    result = preview(valid)
    assert result['text'].strip() == 'École synthétique' and result['requires_review'] and result['events'] == []
    for rejected in (b'not a PDF', synthetic_pdf(31), synthetic_pdf(encrypted=True)):
        preview(rejected, 400)
    assert preview(valid)['text'].strip() == 'École synthétique'
    print('Frozen HTTPS PDF import: valid UTF-8, malformed, page limit, encryption, recovery passed')


def check_windows_worker_limits():
    # Verify actual OS enforcement in a disposable source-mode child; the
    # HTTPS test separately exercises the same limiter in the frozen worker.
    allocation = "from kidontrack.pdf_extract import apply_limits, MEMORY_LIMIT; apply_limits(); bytearray(MEMORY_LIMIT * 2)"
    result = subprocess.run([sys.executable, '-c', allocation], capture_output=True, timeout=15)
    assert result.returncode != 0 and b'MemoryError' in result.stderr, result.stderr
    spin = "from kidontrack.pdf_extract import apply_limits; apply_limits(); print('limited', flush=True)\nwhile True: pass"
    result = subprocess.run([sys.executable, '-c', spin], capture_output=True, timeout=20)
    assert result.returncode != 0 and b'limited' in result.stdout, result.stderr
    print('Windows PDF worker native memory and CPU limits passed')


def main():
    exe = str(Path(sys.argv[1]).resolve())
    check_windows_worker_limits()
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
            check_pdf_import(origin, context, config)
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
