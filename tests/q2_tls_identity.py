"""Synthetic negative TLS identity only. No issuer key is persisted."""
from datetime import timedelta
import os
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


def expired_identity(directory, now, host="localhost"):
    """Independent valid issuer, deliberately expired local DNS leaf."""
    directory.mkdir(mode=0o700)
    root_key = ec.generate_private_key(ec.SECP256R1())
    leaf_key = ec.generate_private_key(ec.SECP256R1())
    root_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Q2 synthetic issuer')])
    leaf_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)])

    def builder(subject, issuer, key, expiry):
        return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(days=3)).not_valid_after(expiry)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False))

    ca = (builder(root_name, root_name, root_key, now + timedelta(days=3))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
          .add_extension(x509.NameConstraints(permitted_subtrees=[x509.DNSName(host)], excluded_subtrees=None), critical=True)
          .sign(root_key, hashes.SHA256()))
    leaf = (builder(leaf_name, root_name, leaf_key, now - timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(True, False, False, False, False, False, False, False, False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(root_key.public_key()), critical=False)
            .sign(root_key, hashes.SHA256()))
    paths = {k: directory / name for k, name in [('trust', 'ca.der'), ('certificate', 'leaf.pem'), ('key', 'leaf.key')]}
    paths['trust'].write_bytes(ca.public_bytes(serialization.Encoding.DER))
    paths['certificate'].write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
    # Synthetic key, temporary private directory and never part of a public artifact.
    fd = os.open(paths['key'], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(leaf_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return {**{k: str(v) for k, v in paths.items()}, 'sha256': ca.fingerprint(hashes.SHA256()).hex()}

