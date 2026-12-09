"""Exercise the actual locked npm vendor tree, never download at pytest import."""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts import prepare_ocr_pack as pack, sign_web_bundle as signer, check_native_release
from cryptography.hazmat.primitives import serialization
from scripts.export_web_shell import export

ROOT = Path(__file__).resolve().parents[1] / 'kidontrack/static'

def main():
    with tempfile.TemporaryDirectory(prefix='kot-real-ocr-') as tmp:
        base = Path(tmp)
        root = base / 'static'
        shutil.copytree(ROOT, root)
        assert (root / 'vendor/tesseract/licenses/dependency-lock.json').is_file()
        index = pack.prepare(root, base / 'kot-ocr')
        manifest = signer.manifest_for(root)
        key = Ed25519PrivateKey.generate()
        identity = manifest['bundle_id']
        shell = export(root, signer.sign(identity, key), key.public_key(),
                       signer.fingerprint(key.public_key()), identity, base / 'kot-shell')
        raw_key = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
        check_native_release.verify_release(base, raw_key, signer.fingerprint(key.public_key()), identity)
        signed_index = (shell / 'assets' / signer.digest(b'/static/ocr-index.kot')).read_bytes()
        assert signed_index == index
        lines = signed_index.decode('ascii').splitlines()
        assert int(lines[1]) == len(lines) - 2
        names = set()
        for line in lines[2:]:
            size, digest, name = line.split(' ')
            raw = (base / 'kot-ocr' / name).read_bytes()
            assert len(raw) == int(size) and hashlib.sha256(raw).hexdigest() == digest
            names.add(name)
        evidence = (base / 'kot-ocr' / 'licenses/tesseract.js.txt').read_text(encoding='utf-8')
        report = json.loads(evidence.split('--- KOT OCR build input evidence ---\n', 1)[1].split('\n--- KOT OCR build input notices ---', 1)[0])
        lock = json.loads((base / 'kot-ocr' / 'licenses/dependency-lock.json').read_text())
        required = {name for name, row in lock['packages'].items() if name and not row.get('optional')}
        assert required <= {row['location'] for row in report['packages']}
        assert set(report['assets']) == {name for name in names if not name.startswith('licenses/')}
        for name, row in report['assets'].items():
            raw = (base / 'kot-ocr' / name).read_bytes()
            assert row['bytes'] == len(raw) and row['sha256'] == hashlib.sha256(raw).hexdigest()
        for lang in ('eng', 'fra', 'nld', 'deu'):
            name = f'lang/{lang}.traineddata.gz'
            notice = (base / 'kot-ocr' / f'licenses/@tesseract.js-data_{lang}.txt').read_text()
            assert name in names and 'Apache-2.0' in notice
            assert hashlib.sha256((base / 'kot-ocr' / name).read_bytes()).hexdigest() in notice
            with gzip.open(base / 'kot-ocr' / name, 'rb') as stream:
                # Read to EOF to validate the compressed model CRC, bounded.
                assert 0 < len(stream.read(64 * 1024 * 1024 + 1)) <= 64 * 1024 * 1024
        # The signed pack must actually carry the exact upstream notice bytes.
        native = sorted((ROOT.parents[1] / 'scripts/ocr/licenses/native').glob('*.txt'))
        assert len(native) == 11
        for notice in native:
            target = 'tesseract.js.txt' if notice.stem == 'tr46' else 'tesseract.js-core.txt'
            assert notice.read_bytes() in (base / 'kot-ocr' / 'licenses' / target).read_bytes(), notice.name
        supplemental = sorted((ROOT.parents[1] / 'scripts/ocr/licenses/supplemental').glob('*.txt'))
        assert len(supplemental) == 9
        for notice in supplemental:
            target = 'tesseract.js.txt' if notice.stem == 'unicode-dfs-2015' else 'tesseract.js-core.txt'
            assert notice.read_bytes() in (base / 'kot-ocr' / 'licenses' / target).read_bytes(), notice.name
        assert 'comments removed' in evidence
        print(f'Actual vendor release: signed index, {len(names)} files, four readable gzip models, 20 pinned notices')

if __name__ == '__main__':
    main()
