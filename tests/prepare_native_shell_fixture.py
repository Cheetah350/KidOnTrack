"""Manual-CI fixture only: never a production signing key or distribution."""
import argparse
from pathlib import Path
import shutil
import tempfile
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts import sign_web_bundle as signer, prepare_ocr_pack, check_native_release
from scripts.export_web_shell import export
from kidontrack.web_bundle import bundle

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('assets',type=Path)
    parser.add_argument('--ocr',action='store_true',help='Use the real locked vendored OCR tree for a Release configuration fixture')
    args=parser.parse_args()
    args.assets.mkdir()
    source=Path(__file__).resolve().parents[1]/'kidontrack/static'
    if signer.manifest_for(source)!=bundle()[0]:
        raise RuntimeError('Signing and server bundle identities differ')
    with tempfile.TemporaryDirectory(prefix='kot-fixture-') as tmp:
        root=source
        if args.ocr:
            root=Path(tmp)/'static'
            shutil.copytree(source,root)
            prepare_ocr_pack.prepare(root,args.assets/'kot-ocr')
        identity=signer.manifest_for(root)['bundle_id']
        key=Ed25519PrivateKey.generate()
        public=key.public_key()
        pin=signer.fingerprint(public)
        raw=public.public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw).hex()
        export(root,signer.sign(identity,key),public,pin,identity,args.assets/'kot-shell')
        if args.ocr:
            check_native_release.verify_release(args.assets,raw,pin,identity)
    print(raw)
    print(pin)
    print(identity)

if __name__=='__main__':main()
