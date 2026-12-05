import hashlib
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts import check_native_release as check, prepare_ocr_pack as ocr, sign_web_bundle as signer
from scripts.export_web_shell import export


@pytest.fixture
def staging(tmp_path):
    root = tmp_path / 'static'
    root.mkdir()
    (root / 'index.html').write_bytes(b'fixture')
    (root / 'sw.js').write_bytes(b'worker\n')
    (root / 'shell-assets.json').write_text('["/","/static/ocr-index.kot"]')
    pack = tmp_path / 'kot-ocr'
    pack.mkdir()
    entries = []
    for name in sorted(ocr.REQUIRED):
        file = pack / name
        file.parent.mkdir(parents=True, exist_ok=True)
        raw = name.encode('ascii')
        file.write_bytes(raw)
        entries.append((name, len(raw), hashlib.sha256(raw).hexdigest()))
    index = root / ocr.INDEX
    index.write_bytes(ocr.index_bytes(entries))
    lock = tmp_path / 'lock.json'
    lock.write_bytes((pack / 'licenses/dependency-lock.json').read_bytes())
    key = Ed25519PrivateKey.generate()
    public = key.public_key()
    raw_key = public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    pin = signer.fingerprint(public)

    def signed(name='kot-shell'):
        identity = signer.manifest_for(root)['bundle_id']
        export(root, signer.sign(identity, key), public, pin, identity, tmp_path / name)
        return raw_key, pin, identity

    return tmp_path, root, pack, lock, signed


def test_release_accepts_complete_signed_pack(staging):
    base, _, _, lock, signed = staging
    assert check.verify_release(base, *signed(), expected_lock=lock) == len(ocr.REQUIRED)


@pytest.mark.parametrize('defect', ['empty', 'missing', 'extra', 'tamper', 'truncate', 'oversize', 'lock',
                                    'link-file', 'link-dir', 'index', 'manifest', 'signature',
                                    'core', 'worker', 'key', 'pin', 'identity', 'extra-core'])
def test_release_rejects_bad_staging(staging, defect):
    base, root, pack, lock, signed = staging
    if defect == 'empty':
        (root / ocr.INDEX).write_bytes(ocr.index_bytes([]))
    pins = list(signed())
    shell = base / 'kot-shell'
    file = pack / 'worker.min.js'
    if defect == 'missing': file.unlink()
    elif defect == 'extra': (pack / 'unexpected.js').write_bytes(b'x')
    elif defect == 'tamper': file.write_bytes(b'X' + file.read_bytes()[1:])
    elif defect == 'truncate': file.write_bytes(b'x')
    elif defect == 'oversize':
        with file.open('wb') as stream: stream.truncate(ocr.MAX_FILE + 1)
    elif defect == 'lock': lock.write_bytes(b'wrong lock')
    elif defect == 'link-file':
        file.unlink(); file.symlink_to(pack / 'tesseract.min.js')
    elif defect == 'link-dir':
        (pack / 'lang').rename(base / 'redirected')
        (pack / 'lang').symlink_to(base / 'redirected', target_is_directory=True)
    elif defect == 'index':
        (shell / 'assets' / signer.digest(check.INDEX_URL.encode('ascii'))).write_bytes(b'broken')
    elif defect in ('manifest', 'signature'):
        manifest = shell / 'manifest.kot'
        lines = manifest.read_text().splitlines()
        if defect == 'manifest': lines[6] = lines[6].replace('fixture', 'other') + 'x'
        else: lines[3] = ('A' if lines[3][0] != 'A' else 'B') + lines[3][1:]
        manifest.write_bytes(('\n'.join(lines) + '\n').encode('ascii'))
    elif defect == 'core': (shell / 'assets' / signer.digest(b'/')).write_bytes(b'changed')
    elif defect == 'worker': (shell / 'worker.js').write_bytes(b'changed')
    elif defect == 'key': pins[0] = 'a' * 64
    elif defect == 'pin': pins[1] = 'b' * 64
    elif defect == 'identity': pins[2] = 'c' * 64
    elif defect == 'extra-core': (shell / 'assets' / 'extra').write_bytes(b'x')
    with pytest.raises((ValueError, OSError, InvalidSignature)):
        check.verify_release(base, *pins, expected_lock=lock)
