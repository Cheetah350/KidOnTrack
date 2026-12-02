"""Opt-in local HTTPS identity; no automatic trust installation or network I/O."""
import csv
import ipaddress
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


PRIVATE = tuple(ipaddress.ip_network(x) for x in (
    '127.0.0.0/8', '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16',
    '::1/128', 'fc00::/7'))


def endpoint(origin, bind):
    if not isinstance(origin, str) or not isinstance(bind, str):
        raise ValueError('Invalid endpoint')
    if not re.fullmatch(r'https://[A-Za-z0-9.:\[\]-]+', origin):
        raise ValueError('A canonical HTTPS origin without a path is required')
    url = urlsplit(origin)
    if not url.hostname or url.username or url.password or url.path or url.query or url.fragment:
        raise ValueError('A canonical HTTPS origin without a path is required')
    if url.netloc.endswith(':'):
        raise ValueError('Invalid port')
    port = 443 if url.port is None else url.port
    if not 1 <= port <= 65535:
        raise ValueError('Invalid port')
    address = ipaddress.ip_address(bind)
    if not any(address.version == n.version and address in n for n in PRIVATE):
        raise ValueError('Select a private LAN or loopback bind address')
    try:
        host_ip = ipaddress.ip_address(url.hostname)
    except ValueError:
        host_ip = None
    if host_ip is not None and host_ip != address:
        raise ValueError('The HTTPS address must match the selected bind IP')
    if url.hostname == 'localhost' and not address.is_loopback:
        raise ValueError('localhost requires a loopback bind')
    if host_ip is None:
        labels = url.hostname.split('.')
        if len(url.hostname) > 253 or not all(
                re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label)
                for label in labels):
            raise ValueError('Invalid DNS name')
    return url, address, host_ip


def _private_directory(directory):
    """Apply restrictive ACL before writing any key; fail closed on Windows."""
    if os.name == 'nt':
        system = Path(os.environ['SystemRoot']) / 'System32'
        raw = subprocess.check_output(
            [str(system / 'whoami.exe'), '/user', '/fo', 'csv', '/nh'],
            text=True, timeout=10)
        rows = list(csv.reader(raw.splitlines()))
        if len(rows) != 1 or len(rows[0]) != 2 or not re.fullmatch(r'S-1-(?:[0-9]+-)*[0-9]+', rows[0][1]):
            raise RuntimeError('Cannot identify the Windows account')
        sid = rows[0][1]
        subprocess.run(
            [str(system / 'icacls.exe'), str(directory), '/inheritance:r', '/grant:r',
             '*'+sid+':(OI)(CI)F', '*S-1-5-18:(OI)(CI)F'],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    else:
        directory.chmod(0o700)


def _write(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def generate(profile, origin, bind, *, replacement=False):
    """One leaf per ephemeral issuer. Only leaf key and public certs are retained.

    This does NOT establish device trust. The operator must explicitly verify
    the public issuer fingerprint before importing it. Rotation requires
    new enrollment; never replace existing identities or change the origin.
    """
    url, address, host_ip = endpoint(origin, bind)
    if host_ip is None and not (
            url.hostname == 'localhost' or url.hostname.endswith(('.local', '.home.arpa'))):
        raise ValueError('Generated certificates require a private IP or local DNS name')
    profile = Path(profile)
    config_path=profile/'config.json'
    if replacement:
        existing=json.loads(config_path.read_text(encoding='utf-8'))
        if existing['origin']!=origin or ipaddress.ip_address(existing['bind'])!=address:
            raise ValueError('Replacement cannot change the server endpoint')
    elif config_path.exists():
        raise ValueError('Existing server identity: generation refused')
    profile.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix='tls-', dir=profile))
    try:
        _private_directory(directory)
        now = datetime.now(timezone.utc)
        ca_key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        leaf_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,
            'KidOnTrack local issuer ' + format(x509.random_serial_number(), 'x')[:12])])
        leaf_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, url.hostname[:64])])
        san = x509.IPAddress(host_ip) if host_ip is not None else x509.DNSName(url.hostname)
        constraint = (x509.IPAddress(ipaddress.ip_network(str(host_ip), strict=False))
                      if host_ip is not None else x509.DNSName(url.hostname))
        ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name)
              .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
              .not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=397))
              .add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True)
              .add_extension(x509.KeyUsage(False,False,False,False,False,True,True,False,False),critical=True)
              .add_extension(x509.NameConstraints(permitted_subtrees=[constraint],excluded_subtrees=None),critical=True)
              .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),critical=False)
              .sign(ca_key,hashes.SHA256()))
        leaf = (x509.CertificateBuilder().subject_name(leaf_name).issuer_name(ca_name)
                .public_key(leaf_key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=365))
                .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
                .add_extension(x509.KeyUsage(True,False,True,False,False,False,False,False,False),critical=True)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False)
                .add_extension(x509.SubjectAlternativeName([san]),critical=False)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(leaf_key.public_key()),critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),critical=False)
                .sign(ca_key,hashes.SHA256()))
        # The issuer key is never serialized or written to disk. This is not a
        # guarantee of secure erasure from process memory or the OS pagefile.
        del ca_key
        certificate = directory / 'server.pem'
        key = directory / 'server-key.pem'
        trust = directory / 'trust.cer'
        _write(certificate, leaf.public_bytes(serialization.Encoding.PEM))
        _write(key, leaf_key.private_bytes(serialization.Encoding.PEM,
                                           serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        _write(trust, ca.public_bytes(serialization.Encoding.DER))
        return {'origin':origin,'bind':str(address),'certificate':str(certificate),
                'key':str(key),'trust':str(trust),'sha256':ca.fingerprint(hashes.SHA256()).hex(),
                'expires':leaf.not_valid_after_utc.isoformat()}
    except BaseException:
        shutil.rmtree(directory,ignore_errors=True)
        raise
