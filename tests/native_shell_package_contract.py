"""Build and exercise Python-exported synthetic signed packages on a real JDK."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts import sign_web_bundle as signer
from scripts.export_web_shell import export
from kidontrack.web_bundle import bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bcprov', type=Path, required=True,
                        help='Independently verified bcprov-jdk15to18-1.87.jar; no automatic download')
    jar = parser.parse_args().bcprov.resolve(strict=True)
    if not jar.is_file():
        parser.error('Expected a local verified Bouncy Castle JAR')
    root = Path(__file__).resolve().parents[1]
    source = root / 'mobile/android/app/src/main/java/org/kidontrack/app'
    with tempfile.TemporaryDirectory(prefix='kot-shell-package-') as tmp:
        work=Path(tmp);key=Ed25519PrivateKey.generate();public=key.public_key();pin=signer.fingerprint(public)
        packages=[];ids=[]
        for label in ('alpha','beta'):
            static=work/(label+'-static');static.mkdir()
            (static/'index.html').write_text(label)
            (static/'app.js').write_text(label+' script')
            (static/'sw.js').write_text('worker\n')
            (static/'shell-assets.json').write_text(json.dumps(['/', '/static/app.js?v='+label]))
            identity=signer.manifest_for(static)['bundle_id']
            output=export(static,signer.sign(identity,key),public,pin,identity,work/label)
            packages.append(output);ids.append(identity)
        # Also validate the exact candidate inventory using an ephemeral
        # key. This is not a production release signature or deployment.
        static=root/'kidontrack/static'
        actual=signer.manifest_for(static)
        if actual!=bundle()[0]:
            raise RuntimeError('Signing and server bundle identities differ')
        identity=actual['bundle_id']
        package=export(static,signer.sign(identity,key),public,pin,identity,work/'release-shell')
        store=work/'store';store.mkdir();classes=work/'classes';classes.mkdir()
        release_store=work/'release-store';release_store.mkdir()
        subprocess.run(['javac','--release','17','-cp',str(jar),'-d',str(classes),str(source/'ShellVerifier.java'),
                        str(source/'VerifiedShellStore.java'),str(root/'tests/VerifiedShellStoreContracts.java'),
                        str(root/'tests/ShellVerifierContracts.java'),str(root/'tests/ActualShellContracts.java'),
                        str(source/'PrivateOrigin.java'),str(source/'NativeShellRoute.java'),str(source/'NativeShellPackage.java'),
                        str(source/'NativeShellBootstrap.java'),str(root/'tests/NativeShellRouteContracts.java'),
                        str(root/'tests/NativeShellPackageContracts.java')],check=True,timeout=30)
        classpath=os.pathsep.join((str(classes),str(jar)))
        subprocess.run(['java','-cp',classpath,'ShellVerifierContracts'],check=True,timeout=30)
        raw=public.public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw).hex()
        subprocess.run(['java','-cp',classpath,'VerifiedShellStoreContracts',str(store),*map(str,packages),raw,pin,*ids],check=True,timeout=30)
        subprocess.run(['java','-cp',classpath,'org.kidontrack.app.NativeShellRouteContracts'],check=True,timeout=30)
        subprocess.run(['java','-cp',classpath,'org.kidontrack.app.NativeShellPackageContracts'],check=True,timeout=30)
        subprocess.run(['java','-cp',classpath,'org.kidontrack.app.ActualShellContracts',str(release_store),str(package),raw,pin,identity],check=True,timeout=30)


if __name__=='__main__':main()
