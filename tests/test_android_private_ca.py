import hashlib
import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

spec = importlib.util.spec_from_file_location('android_private_ca', Path(__file__).resolve().parents[1] / 'scripts/android_private_ca.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def ca_file(tmp_path, *, ca=True, expired=False, wrong_signer=False, sign_usage=True):
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Synthetic fixture')])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(days=2))
        .not_valid_after(now+timedelta(days=-1 if expired else 2))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=0 if ca else None), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False,
            data_encipherment=False, key_agreement=False, key_cert_sign=sign_usage, crl_sign=sign_usage,
            encipher_only=False, decipher_only=False), critical=True)
        .sign(ec.generate_private_key(ec.SECP256R1()) if wrong_signer else key, hashes.SHA256()))
    data = cert.public_bytes(serialization.Encoding.DER)
    path = tmp_path / 'fixture.cer'
    path.write_bytes(data)
    return path, hashlib.sha256(data).hexdigest()


def test_exact_domain_and_only_private_anchor(tmp_path):
    path, digest = ca_file(tmp_path)
    out = mod.generate('Family.Home.Arpa', path, digest, tmp_path/'overlay')
    root = ET.parse(out/'xml/kot_private_trust.xml').getroot()
    assert root.find('base-config').attrib == {'cleartextTrafficPermitted':'false'}
    assert root.find('base-config/trust-anchors/certificates').attrib == {'src':'system'}
    domain = root.find('domain-config/domain')
    assert domain.text == 'family.home.arpa' and domain.attrib == {'includeSubdomains':'false'}
    assert root.find('domain-config/trust-anchors/certificates').attrib == {'src':'@raw/kot_private_ca'}
    assert (out/'raw/kot_private_ca.cer').read_bytes() == path.read_bytes()
    assert len(root.findall('.//certificates')) == 2
    with pytest.raises(FileExistsError):
        mod.generate('family.home.arpa', path, digest, out)


@pytest.mark.parametrize('host', ['192.168.1.2','https://family.local','family.local:443','*.local','evil.example','family..local','-family.local','family.local/'])
def test_refuse_non_exact_local_host(host):
    with pytest.raises(ValueError):
        mod.local_host(host)


@pytest.mark.parametrize('settings', [{'ca':False},{'expired':True},{'wrong_signer':True},{'sign_usage':False}])
def test_refuse_invalid_ca(tmp_path, settings):
    path, digest = ca_file(tmp_path, **settings)
    with pytest.raises(Exception):
        mod.verified_ca(path,digest)


def test_fingerprint_mismatch_and_trailing_data(tmp_path):
    path, digest = ca_file(tmp_path)
    with pytest.raises(ValueError):
        mod.verified_ca(path,'0'*64)
    path.write_bytes(path.read_bytes()+b'extra')
    with pytest.raises(ValueError):
        mod.verified_ca(path,hashlib.sha256(path.read_bytes()).hexdigest())


def test_reject_private_key(tmp_path):
    key = ec.generate_private_key(ec.SECP256R1())
    raw = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    path = tmp_path/'key.der'
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        mod.verified_ca(path,hashlib.sha256(raw).hexdigest())


def test_check_exact_overlay(tmp_path):
    path, digest = ca_file(tmp_path)
    out = mod.generate('family.home.arpa', path, digest, tmp_path/'overlay')
    assert mod.verify_overlay('Family.Home.Arpa', digest, out) == out
    with pytest.raises(ValueError):
        mod.verify_overlay('other.home.arpa', digest, out)
    with pytest.raises(ValueError):
        mod.verify_overlay('family.home.arpa', '0'*64, out)


@pytest.mark.parametrize('replacement', [
    b'<network-security-config><base-config><trust-anchors><certificates src="user"/></trust-anchors></base-config></network-security-config>',
    b'<!DOCTYPE test [<!ENTITY x SYSTEM "file:///synthetic">]><test>&x;</test>',
    b'<network-security-config/>',
])
def test_check_rejects_modified_policy(tmp_path, replacement):
    path, digest = ca_file(tmp_path)
    out = mod.generate('family.home.arpa', path, digest, tmp_path/'overlay')
    (out/'xml/kot_private_trust.xml').write_bytes(replacement)
    with pytest.raises(ValueError, match='policy'):
        mod.verify_overlay('family.home.arpa', digest, out)


@pytest.mark.parametrize('name', ['values/strings.xml', 'raw/extra.cer', 'xml/extra.xml', '.gitkeep'])
def test_check_rejects_extra_resources(tmp_path, name):
    path, digest = ca_file(tmp_path)
    out = mod.generate('family.home.arpa', path, digest, tmp_path/'overlay')
    extra = out/name
    extra.parent.mkdir(exist_ok=True)
    extra.write_bytes(b'synthetic')
    with pytest.raises(ValueError, match='entries'):
        mod.verify_overlay('family.home.arpa', digest, out)


def test_check_refuses_redirected_ca(tmp_path):
    path, digest = ca_file(tmp_path)
    out = mod.generate('family.home.arpa', path, digest, tmp_path/'overlay')
    cert = out/'raw/kot_private_ca.cer'
    cert.unlink()
    try:
        cert.symlink_to(path)
    except OSError:
        pytest.skip('Symlink unavailable on test host')
    with pytest.raises(ValueError, match='Redirected'):
        mod.verify_overlay('family.home.arpa', digest, out)


def test_check_refuses_relative_and_source_path(tmp_path):
    path, digest = ca_file(tmp_path)
    with pytest.raises(ValueError, match='absolute'):
        mod.verify_overlay('family.home.arpa', digest, Path('overlay'))
    with pytest.raises(ValueError, match='outside'):
        mod.verify_overlay('family.home.arpa', digest, Path(mod.__file__).resolve().parents[1])


def test_check_rejects_changed_public_ca(tmp_path):
    path, digest = ca_file(tmp_path)
    out = mod.generate('family.home.arpa', path, digest, tmp_path/'overlay')
    (out/'raw/kot_private_ca.cer').write_bytes(b'changed')
    with pytest.raises(ValueError, match='fingerprint'):
        mod.verify_overlay('family.home.arpa', digest, out)


def test_default_android_policy_is_system_only():
    root = ET.parse(Path(__file__).resolve().parents[1] /
        'mobile/android/app/src/main/res/xml/kot_network_security.xml').getroot()
    assert root.tag == 'network-security-config'
    assert len(root) == 1
    assert root.find('base-config').attrib == {'cleartextTrafficPermitted':'false'}
    assert [x.attrib for x in root.findall('.//certificates')] == [{'src':'system'}]
