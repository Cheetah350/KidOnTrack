#!/usr/bin/env python3
"""Generate an opt-in Android resource overlay, not a trust-store change."""
import argparse
import hashlib
import hmac
import re
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding


def local_host(value):
    host = value.lower()
    if (len(host) > 253 or not host.endswith(('.local', '.home.arpa'))
            or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', part)
                       for part in host.split('.'))):
        raise ValueError('Use an exact local DNS hostname, not a URL or IP address')
    return host


def verified_ca(path, fingerprint, now=None):
    expected = fingerprint.replace(':', '').lower()
    if not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise ValueError('An independently verified SHA-256 fingerprint is required')
    with Path(path).open('rb') as stream:
        raw = stream.read(65537)
    if len(raw) > 65536 or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), expected):
        raise ValueError('Public CA fingerprint or size mismatch')
    cert = x509.load_der_x509_certificate(raw)
    if cert.public_bytes(Encoding.DER) != raw:
        raise ValueError('Expected exactly one DER public CA certificate')
    now = now or datetime.now(timezone.utc)
    if not cert.not_valid_before_utc <= now < cert.not_valid_after_utc:
        raise ValueError('CA certificate is not currently valid')
    if not cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
        raise ValueError('Certificate is not a CA')
    try:
        usage = cert.extensions.get_extension_for_class(x509.KeyUsage).value
    except x509.ExtensionNotFound:
        usage = None
    if usage is not None and not usage.key_cert_sign:
        raise ValueError('CA cannot sign certificates')
    cert.verify_directly_issued_by(cert)
    return raw


def generate(host, certificate, fingerprint, output):
    host = local_host(host)
    raw = verified_ca(certificate, fingerprint)
    output = Path(output).resolve()
    source = Path(__file__).resolve().parents[1]
    if output == source or source in output.parents:
        raise ValueError('Keep family trust resources outside the source checkout')
    # Never overwrite an existing overlay or install any device/system trust.
    output.mkdir(mode=0o700, exist_ok=False)
    (output / 'xml').mkdir()
    (output / 'raw').mkdir()
    root = ET.Element('network-security-config')
    base = ET.SubElement(root, 'base-config', cleartextTrafficPermitted='false')
    ET.SubElement(ET.SubElement(base, 'trust-anchors'), 'certificates', src='system')
    domain = ET.SubElement(root, 'domain-config', cleartextTrafficPermitted='false')
    ET.SubElement(domain, 'domain', includeSubdomains='false').text = host
    ET.SubElement(ET.SubElement(domain, 'trust-anchors'), 'certificates', src='@raw/kot_private_ca')
    with (output / 'xml' / 'kot_private_trust.xml').open('xb') as stream:
        stream.write(ET.tostring(root, encoding='utf-8', xml_declaration=True))
    with (output / 'raw' / 'kot_private_ca.cer').open('xb') as stream:
        stream.write(raw)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', required=True)
    parser.add_argument('--certificate', type=Path, required=True)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        generate(args.host, args.certificate, args.sha256, args.output)
    except Exception:
        parser.exit(1, 'Trust overlay generation refused; verify the DNS host, public CA, fingerprint and new output directory.\n')
    print('Private trust resources prepared. Verify the signed build on the intended device.')


if __name__ == '__main__':
    main()
