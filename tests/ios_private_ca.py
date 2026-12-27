"""Generate disposable production-format KOT1 envelopes and test native iOS trust.

No Keychain writes, network connections, global roots or persisted private keys.
On macOS this also exercises Security.framework's SSL certificate evaluation.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding

from kidontrack import lan_https


def fixtures(directory):
    origin = 'https://192.168.1.12:8443'
    for name in ('family', 'other'):
        folder = directory / name
        lan_https.provision(folder, origin)
        root = (folder / 'trust.cer').read_bytes()
        (directory / (name + '.qr')).write_text(lan_https.qr_text(origin, root), encoding='ascii')
        for index in (0, 1):
            leaf, issuer = x509.load_pem_x509_certificates((folder / f'chain-{index}.pem').read_bytes())
            assert issuer.public_bytes(Encoding.DER) == root
            (directory / f'{name}-{index}.der').write_bytes(leaf.public_bytes(Encoding.DER))
        if name == 'family':
            invite = lan_https.qr_text(origin, root, 'A' * 43)
            (directory / 'invite.qr').write_text(invite, encoding='ascii')


def main():
    source = Path(__file__).resolve().parents[1] / 'mobile/ios/App'
    with tempfile.TemporaryDirectory(prefix='kot-ios-ca-') as tmp:
        directory = Path(tmp)
        fixtures(directory)
        files = [source / 'PrivateOrigin.swift', source / 'FamilyQR.swift']
        if sys.platform == 'darwin':
            files.append(source / 'FamilyTLS.swift')
        executable = directory / 'contracts'
        subprocess.run(['swiftc', *files, Path(__file__).with_suffix('.swift'), '-o', executable],
                       timeout=120, check=True)
        subprocess.run([executable, directory], timeout=30, check=True)


if __name__ == '__main__':
    main()
