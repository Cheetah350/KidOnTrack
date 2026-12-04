"""Manual-CI fixture only: never a production signing key or distribution."""
import argparse
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts import sign_web_bundle as signer
from scripts.export_web_shell import export
from kidontrack.web_bundle import bundle

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('assets',type=Path)
    args=parser.parse_args()
    args.assets.mkdir()
    root=Path(__file__).resolve().parents[1]/'kidontrack/static'
    manifest=signer.manifest_for(root)
    if manifest!=bundle()[0]:
        raise RuntimeError('Signing and server bundle identities differ')
    identity=manifest['bundle_id']
    key=Ed25519PrivateKey.generate()
    public=key.public_key()
    pin=signer.fingerprint(public)
    export(root,signer.sign(identity,key),public,pin,identity,args.assets/'kot-shell')
    print(public.public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw).hex())
    print(pin)
    print(identity)

if __name__=='__main__':main()
