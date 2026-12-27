"""Private IPv4 TLS. The signing key only exists during first provisioning."""
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import ssl
import stat
import tempfile
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


PRIVATE = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))
PERIODS = 8


def private_ip(value):
    ip = ipaddress.IPv4Address(value)
    if not any(ip in net for net in PRIVATE):
        raise ValueError('Private IPv4 required')
    return ip


def endpoint(origin):
    url = urlsplit(origin)
    address = private_ip(url.hostname)
    if not url.port or url.port < 1024 or origin != f'https://{address}:{url.port}':
        raise ValueError('Canonical private HTTPS origin required')
    return str(address), url.port


def _write(path, value):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())


def _read(path):
    meta = path.lstat()
    if (not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or meta.st_size > 8192
            or (os.name == 'posix' and (meta.st_uid != os.geteuid() or meta.st_mode & 0o077))):
        raise ValueError('Unsafe TLS material')
    return path.read_bytes()


def provision(folder, origin):
    """Issue a fixed sequence of overlapping leaves for ONE IP. No persisted CA key."""
    ip = private_ip(endpoint(origin)[0])
    now = datetime.now(timezone.utc) - timedelta(minutes=5)
    folder.mkdir(mode=0o700)
    signer = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,
        'KidOnTrack local issuer ' + format(x509.random_serial_number(), 'x')[:12])])
    root = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(signer.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now).not_valid_after(now + timedelta(days=PERIODS * 300 + 90))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
            .add_extension(x509.NameConstraints([x509.IPAddress(ipaddress.ip_network(str(ip) + '/32'))], None),
                           critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(signer.public_key()), critical=False)
            .sign(signer, hashes.SHA256()))
    _write(folder / 'trust.cer', root.public_bytes(serialization.Encoding.DER))
    for index in range(PERIODS):
        key = ec.generate_private_key(ec.SECP256R1())
        start = now + timedelta(days=index * 300)
        leaf = (x509.CertificateBuilder()
                .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, str(ip))]))
                .issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(start).not_valid_after(start + timedelta(days=360))
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.KeyUsage(True, False, False, False, False, False, False, False, False), critical=True)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip)]), critical=False)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), critical=False)
                .sign(signer, hashes.SHA256()))
        _write(folder / f'chain-{index}.pem', leaf.public_bytes(serialization.Encoding.PEM) +
               root.public_bytes(serialization.Encoding.PEM))
        _write(folder / f'key-{index}.pem', key.private_bytes(serialization.Encoding.PEM,
               serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))


def identity(folder, origin, now=None):
    """Validate the newest active certificate, without falling back to other roots."""
    ip = private_ip(endpoint(origin)[0])
    meta = folder.lstat()
    if not stat.S_ISDIR(meta.st_mode) or (os.name == 'posix' and (
            meta.st_uid != os.geteuid() or meta.st_mode & 0o077)):
        raise ValueError('Unsafe TLS folder')
    now = now or datetime.now(timezone.utc)
    der = _read(folder / 'trust.cer')
    root = x509.load_der_x509_certificate(der)
    root.verify_directly_issued_by(root)
    if (root.extensions.get_extension_for_class(x509.BasicConstraints).value != x509.BasicConstraints(True, 0)
            or root.extensions.get_extension_for_class(x509.NameConstraints).value.permitted_subtrees != [
                x509.IPAddress(ipaddress.ip_network(str(ip) + '/32'))]
            or not root.not_valid_before_utc <= now < root.not_valid_after_utc):
        raise ValueError('Invalid family issuer')
    for index in reversed(range(PERIODS)):
        chain, key = folder / f'chain-{index}.pem', folder / f'key-{index}.pem'
        leaf, issuer = x509.load_pem_x509_certificates(_read(chain))
        if now < leaf.not_valid_before_utc:
            continue
        leaf.verify_directly_issued_by(root)
        if (issuer != root or now >= leaf.not_valid_after_utc
                or list(leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value)
                != [x509.IPAddress(ip)]):
            raise ValueError('Invalid local identity')
        _read(key)
        check = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        check.load_cert_chain(chain, key)
        return chain, key, leaf
    raise ValueError('No valid local certificate. Check the clock.')


def qr_text(origin, der, token=''):
    """Only public CA material. A blank token grants no account privileges."""
    ip = private_ip(endpoint(origin)[0])
    if token and not re.fullmatch(r'[A-Za-z0-9_-]{43}', token):
        raise ValueError('Invalid invite')
    ca = x509.load_der_x509_certificate(der)
    ca.verify_directly_issued_by(ca)
    constraints = ca.extensions.get_extension_for_class(x509.NameConstraints)
    if (not constraints.critical or constraints.value.permitted_subtrees != [
            x509.IPAddress(ipaddress.ip_network(str(ip) + '/32'))]
            or ca.extensions.get_extension_for_class(x509.BasicConstraints).value != x509.BasicConstraints(True, 0)
            or not isinstance(ca.public_key(), ec.EllipticCurvePublicKey)
            or ca.public_key().curve.name != 'secp256r1' or len(der) > 1600
            or not ca.not_valid_before_utc <= datetime.now(timezone.utc) < ca.not_valid_after_utc):
        raise ValueError('Invalid issuer')
    return 'KOT1|' + origin + '|' + base64.b64encode(der).decode('ascii') + '|' + token


def enable_qr(origin, trust):
    der = _read(trust)
    qr_text(origin, der)
    os.environ['KOT_LAN_TRUST'] = base64.b64encode(der).decode('ascii')


def invitation(origin, token):
    encoded = os.getenv('KOT_LAN_TRUST')
    return qr_text(origin, base64.b64decode(encoded, validate=True), token) if encoded else origin + '/#pair=' + token


def qr_svg(text):
    """Keep the quiet zone opaque and edges sharp even in a resized web view."""
    import qrcode
    from qrcode.image.svg import SvgPathFillImage
    code = qrcode.QRCode(border=4)
    code.add_data(text, optimize=0)
    image = code.make_image(image_factory=SvgPathFillImage)
    svg = image.get_image()
    size = 4 * (code.modules_count + 2 * code.border)
    svg.set('width', str(size))
    svg.set('height', str(size))
    svg.set('shape-rendering', 'crispEdges')
    return base64.b64encode(image.to_string()).decode('ascii'), size // 4


def card(origin, der):
    text = qr_text(origin, der)
    image, modules = qr_svg(text)
    fingerprint = hashlib.sha256(der).hexdigest().upper()
    return f"""<!doctype html><html lang="fr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<title>KidOnTrack · Connexion locale</title>
<style>body{{margin:0 auto;padding:24px;max-width:560px;background:#edf5f4;color:#142e40;font:17px/1.5 system-ui}}
main{{background:white;padding:24px;border-radius:20px}}b,a{{color:#006556}}h1{{line-height:1.13;font-size:1.65rem}}
img{{display:block;margin:auto;max-width:100%;width:round(down,min(100%,440px),{modules}px);height:auto}}code,summary{{overflow-wrap:anywhere}}summary{{cursor:pointer;font-weight:600}}
textarea{{width:98%;height:6em}}details{{margin-top:16px}}small{{color:#415268}}</style>
<main><b>KidOnTrack · Wi-Fi</b><h1>Connecter mon appareil</h1>
Sur le Wi-Fi de la maison, ouvrez l’application KidOnTrack et scannez ce carré.
Vérifiez l’adresse avant de confirmer. Pour le premier parent, choisissez « Première installation » et saisissez le code défini dans DSM.
<img alt="QR KidOnTrack" src="data:image/svg+xml;base64,{image}">
<b>{origin}</b>
<p>Ce QR identifie le serveur. Pour associer un enfant, créez son invitation depuis « Appareils » dans le compte parent.</p>
<details><summary>Sur le même appareil · Copy instead</summary>
<textarea readonly aria-label="KidOnTrack">{text}</textarea></details>
<details><summary>English</summary>On home Wi-Fi, scan this code in KidOnTrack. Confirm the address.
For the first parent, choose First setup and enter your DSM setup code.
For a child, create a separate invitation under Devices in the parent account.</details>
<details><summary>Navigateur · Browser</summary>
<p>Utilisez uniquement une copie de trust.cer provenant du NAS vérifié. Comparez son empreinte avant toute installation.
N’ignorez aucun avertissement HTTPS. Only use the verified NAS certificate. Never bypass a warning.</p>
<code>SHA-256 {fingerprint}</code><p><a download href="trust.cer">trust.cer</a></p>
<p><a href="{origin}/#setup" rel="noreferrer">{origin}/#setup</a></p></details></main></html>""".encode()


def export(folder, origin, der):
    """Only the connection card and public certificate may leave private storage."""
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError('Unsafe card directory')
    exports = [('trust.cer', der), ('KidOnTrack.html', card(origin, der))]
    for name, _ in exports:
        dest = folder / name
        if os.path.lexists(dest) and (dest.is_symlink() or not dest.is_file() or
                (os.name == 'posix' and dest.lstat().st_uid != os.geteuid())):
            raise ValueError('Unsafe card destination')
    for name, value in exports:
        dest = folder / name
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as out:
            out.write(value)
            if os.name == 'posix':
                os.fchmod(out.fileno(), 0o644)
        os.replace(out.name, dest)


def qr_png(origin, der):
    """Public bootstrap QR for system image controls, independent of Pillow."""
    import qrcode
    import struct
    import zlib

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))

    code = qrcode.QRCode(border=4)
    code.add_data(qr_text(origin, der), optimize=0)
    grid = code.get_matrix()
    scale = max(2, 440 // len(grid))
    width = len(grid) * scale
    pixels = bytearray()
    for row in grid:
        line = bytes(0 if dark else 255 for dark in row for _ in range(scale))
        pixels.extend((b'\x00' + line) * scale)
    header = struct.pack('>IIBBBBB', width, width, 8, 0, 0, 0, 0)
    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) +
           chunk(b'IDAT', zlib.compress(bytes(pixels), 9)) + chunk(b'IEND', b''))
    return base64.b64encode(png).decode('ascii')


def rotating_server(app, origin, folder, host, port):
    """Keep the saved issuer when rotating a provisioned server on Windows or Linux."""
    import threading
    import time
    import uvicorn
    chain, key, _ = identity(folder, origin)
    enable_qr(origin, folder / 'trust.cer')
    os.environ['KOT_LAN_IDENTITY'] = str(folder)
    config = uvicorn.Config(app, host=host, port=port, ssl_certfile=str(chain), ssl_keyfile=str(key),
                            workers=1, access_log=False, proxy_headers=False, log_level='warning')
    config.load()
    server = uvicorn.Server(config)

    def rollover():
        while not server.should_exit:
            time.sleep(3600)
            if server.should_exit:
                return
            try:
                new_chain, new_key, _ = identity(folder, origin)
                if str(new_chain) != config.ssl_certfile:
                    config.ssl.load_cert_chain(new_chain, new_key)
                    config.ssl_certfile = str(new_chain)
            except Exception:
                server.should_exit = True
                return

    thread = threading.Thread(target=rollover, daemon=True)
    thread.start()
    return server
