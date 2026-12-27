"""Run the native private-CA primitive against a disposable loopback TLS fixture."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import ipaddress
import runpy
import subprocess
import tempfile

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID


def fixtures(directory):
    now = datetime.now(timezone.utc)

    def issue(name, *, issuer=None, ca=False, expired=False, constraint=None, curve=None, ip=False, depth=0):
        key = ec.generate_private_key(curve or ec.SECP256R1())
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
        signing_key, authority = issuer if issuer else (key, None)
        builder = (x509.CertificateBuilder().subject_name(subject)
                   .issuer_name(authority.subject if authority else subject)
                   .public_key(key.public_key()).serial_number(x509.random_serial_number())
                   .not_valid_before(now-timedelta(days=3))
                   .not_valid_after(now-timedelta(days=1) if expired else now+timedelta(days=3))
                   .add_extension(x509.BasicConstraints(ca=ca, path_length=depth if ca else None), critical=True)
                   .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False,
                       key_encipherment=False, data_encipherment=False, key_agreement=False,
                       key_cert_sign=ca, crl_sign=ca, encipher_only=False, decipher_only=False), critical=True))
        if constraint:
            permitted = [x509.IPAddress(ipaddress.ip_network(constraint))]
            builder = builder.add_extension(x509.NameConstraints(permitted, None), critical=True)
        if not ca:
            san = x509.IPAddress(ipaddress.ip_address(name)) if ip else x509.DNSName(name)
            builder = builder.add_extension(x509.SubjectAlternativeName([san]), critical=False)
            builder = builder.add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        return key, builder.sign(signing_key, hashes.SHA256())

    ca = issue('Synthetic CA', ca=True)
    other = issue('Unrelated synthetic CA', ca=True)
    expired = issue('Expired synthetic CA', ca=True, expired=True)
    leaf = issue('fixture.home.arpa', issuer=ca)
    expired_leaf = issue('fixture.home.arpa', issuer=ca, expired=True)
    rotated_leaf = issue('fixture.home.arpa', issuer=other)
    address = '192.168.1.12'
    # Exercise the actual provisioning and card encoder alongside malformed fixtures.
    lan = runpy.run_path(str(Path(__file__).resolve().parents[1]/'kidontrack/lan_https.py'))
    folder = directory/'new-server'
    origin = f'https://{address}:8443'
    lan['provision'](folder, origin)
    der = (folder/'trust.cer').read_bytes()
    (directory/'card.txt').write_text(lan['qr_text'](origin, der), encoding='ascii')
    chain, key, leaf_cert = lan['identity'](folder, origin)
    assert chain.is_file()
    new_server = (serialization.load_pem_private_key(key.read_bytes(), password=None), leaf_cert)
    new_issuer = (None, x509.load_der_x509_certificate(der))
    qr = issue('QR issuer', ca=True, constraint=address)
    for name, pair in [('qr', qr),
                       ('broad', issue('Subnet', ca=True, constraint='192.168.1.0/24')),
                       ('depth', issue('Intermediate', ca=True, constraint=address, depth=1)),
                       ('curve', issue('P384', ca=True, constraint=address, curve=ec.SECP384R1())),
                       ('expired-qr', issue('Expired QR', ca=True, constraint=address, expired=True)),
                       ('ca', ca), ('other', other), ('expired', expired), ('leaf', leaf)]:
        (directory/(name+'.der')).write_bytes(pair[1].public_bytes(serialization.Encoding.DER))
    for name, pair, issuer in [('server', leaf, ca), ('expired-server', expired_leaf, ca),
                               ('rotated-server', rotated_leaf, other),
                               ('card-server', new_server, new_issuer),
                               ('qr-server', issue(address, issuer=qr, ip=True), qr),
                               ('qr-wrong-ip', issue('192.168.1.20', issuer=qr, ip=True), qr),
                               ('qr-dns', issue(address, issuer=qr), qr)]:
        (directory/(name+'.p12')).write_bytes(pkcs12.serialize_key_and_certificates(
            b'fixture', pair[0], pair[1], [issuer[1]], serialization.BestAvailableEncryption(b'fixture')))


def main():
    root = Path(__file__).resolve().parents[1]
    source = root/'mobile/android/app/src/main/java/org/kidontrack/app'
    with tempfile.TemporaryDirectory(prefix='kot-native-ca-') as tmp:
        directory = Path(tmp)
        fixtures(directory)
        subprocess.run(['javac', '--release', '17', '-d', str(directory),
                        str(source/'PrivateOrigin.java'), str(source/'NativePrivateCa.java'), str(source/'NativeEnrollmentQr.java'), str(source/'NativeApiPolicy.java'),
                        str(source/'NativeCookieGate.java'), str(root/'tests/NativeCookieGateContracts.java'),
                        str(root/'tests/NativePrivateCaContracts.java'), str(root/'tests/NativeApiPolicyContracts.java')], check=True, timeout=30)
        subprocess.run(['java', '-cp', str(directory), 'org.kidontrack.app.NativePrivateCaContracts', str(directory)],
                       check=True, timeout=40)
        subprocess.run(['java','-cp',str(directory),'org.kidontrack.app.NativeApiPolicyContracts'],check=True,timeout=40)
        subprocess.run(['java','-cp',str(directory),'org.kidontrack.app.NativeCookieGateContracts'],check=True,timeout=40)


if __name__ == '__main__':
    main()
