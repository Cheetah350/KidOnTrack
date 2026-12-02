import pytest
from windows.server_backend import validate_config

@pytest.mark.parametrize('address', ['0.0.0.0', '8.8.8.8', '::', '2001:4860:4860::8888'])
def test_windows_refuses_public_and_wildcard_bind(address):
    with pytest.raises(ValueError, match='private'):
        validate_config(dict(origin='https://localhost:8443', bind=address, certificate='unused', key='unused'))

@pytest.mark.parametrize('origin', ['http://localhost:8080', 'https://user:pass@localhost', 'https://localhost/a', 'https://localhost?x=y'])
def test_windows_refuses_insecure_or_noncanonical_origin(origin):
    with pytest.raises(ValueError, match='canonical HTTPS'):
        validate_config(dict(origin=origin, bind='127.0.0.1', certificate='unused', key='unused'))


def test_windows_refuses_address_mismatch_and_zero_port():
    with pytest.raises(ValueError,match='match'):
        validate_config(dict(origin='https://192.168.10.2:8443',bind='192.168.10.3',certificate='unused',key='unused'))
    with pytest.raises(ValueError,match='port'):
        validate_config(dict(origin='https://localhost:0',bind='127.0.0.1',certificate='unused',key='unused'))


def test_windows_checks_certificate_san_and_validity(tmp_path):
    import datetime, ipaddress
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'localhost')])
    now=datetime.datetime.now(datetime.timezone.utc)
    certfile=tmp_path/'cert.pem'
    keyfile=tmp_path/'key.pem'
    keyfile.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    def write(san, before, after):
        cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
              .serial_number(x509.random_serial_number()).not_valid_before(before).not_valid_after(after)
              .add_extension(x509.SubjectAlternativeName(san),False).sign(key,hashes.SHA256()))
        certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    config=dict(origin='https://localhost:8443',bind='127.0.0.1',certificate=str(certfile),key=str(keyfile))
    write([x509.DNSName('localhost')],now-datetime.timedelta(minutes=1),now+datetime.timedelta(days=1))
    assert validate_config(config)['origin']==config['origin']
    write([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))],now-datetime.timedelta(minutes=1),now+datetime.timedelta(days=1))
    with pytest.raises(ValueError,match='match'):
        validate_config(config)
    write([x509.DNSName('localhost')],now-datetime.timedelta(days=2),now-datetime.timedelta(days=1))
    with pytest.raises(ValueError,match='valid'):
        validate_config(config)
