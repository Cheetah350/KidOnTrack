import hashlib
from pathlib import Path

import pytest
from scripts import prepare_ocr_pack as pack


@pytest.fixture
def candidate(tmp_path):
    root = tmp_path / 'static'
    vendor = root / 'vendor' / 'tesseract'
    vendor.mkdir(parents=True)
    (root / pack.INDEX).write_bytes(pack.index_bytes([]))
    for name in pack.REQUIRED | {'core/tesseract-core-simd-lstm.wasm', 'core/tesseract-core-simd-lstm.wasm.js'}:
        path = vendor / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())
    lock = tmp_path / 'expected-lock.json'
    lock.write_bytes((vendor / 'licenses/dependency-lock.json').read_bytes())
    return root, vendor, tmp_path / 'kot-ocr', lock


def test_prepare_exact_and_deterministic(candidate):
    root, vendor, target, lock = candidate
    raw = pack.prepare(root, target, expected_lock=lock)
    assert raw == (root / pack.INDEX).read_bytes()
    lines = raw.decode().splitlines()
    names = []
    for line in lines[2:]:
        size, digest, name = line.split(' ')
        data = (target / name).read_bytes()
        assert data == (vendor / name).read_bytes()
        assert len(data) == int(size) and hashlib.sha256(data).hexdigest() == digest
        names.append(name)
    assert int(lines[1]) == len(names) and names == sorted(names)
    assert pack.prepare(root, target.with_name('again'), expected_lock=lock) == raw
    with pytest.raises(ValueError):
        pack.prepare(root, target, expected_lock=lock)
    assert (root / pack.INDEX).read_bytes() == raw


@pytest.mark.parametrize('defect', ['missing', 'extra', 'empty', 'large', 'symlink', 'directory-link', 'lock'])
def test_refuses_bad_vendor_without_publishing(candidate, defect):
    root, vendor, target, lock = candidate
    path = vendor / 'worker.min.js'
    if defect == 'missing': path.unlink()
    elif defect == 'extra': (vendor / 'unexpected.js').write_bytes(b'x')
    elif defect == 'empty': path.write_bytes(b'')
    elif defect == 'large':
        with path.open('wb') as stream: stream.truncate(pack.MAX_FILE + 1)
    elif defect == 'symlink':
        path.unlink(); path.symlink_to(vendor / 'tesseract.min.js')
    elif defect == 'lock': (vendor / 'licenses/dependency-lock.json').write_bytes(b'changed')
    else: (vendor / 'redirected').symlink_to(vendor / 'core', target_is_directory=True)
    with pytest.raises(ValueError):
        pack.prepare(root, target, expected_lock=lock)
    assert not target.exists()
    assert (root / pack.INDEX).read_bytes() == pack.index_bytes([])


def test_total_and_path_bounds():
    digest = 'a' * 64
    entries = [(name, 1, digest) for name in pack.REQUIRED]
    for bad in [('../worker.min.js', 1, digest), ('core/tesseract-core-simd.wasm', 0, digest),
                ('core/tesseract-core-simd.wasm', pack.MAX_FILE + 1, digest), ('worker.min.js', 1, digest)]:
        with pytest.raises(ValueError): pack.index_bytes(entries + [bad])
    with pytest.raises(ValueError): pack.index_bytes([(n, pack.MAX_FILE, d) for n, _, d in entries])


def test_index_is_bound_by_independent_shell_signature(candidate):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from scripts import sign_web_bundle as signer
    from scripts.export_web_shell import export
    root, vendor, target, lock = candidate
    (root / 'index.html').write_bytes(b'fixture')
    (root / 'sw.js').write_bytes(b'worker\n')
    (root / 'shell-assets.json').write_text('["/","/static/ocr-index.kot"]')
    empty = signer.manifest_for(root)['bundle_id']
    index = pack.prepare(root, target, expected_lock=lock)
    manifest = signer.manifest_for(root)
    identity = manifest['bundle_id']
    assert identity != empty
    assert len(manifest['assets']) == 2
    key = Ed25519PrivateKey.generate()
    public = key.public_key()
    pin = signer.fingerprint(public)
    envelope = signer.sign(identity, key)
    destination = export(root, envelope, public, pin, identity, target.with_name('kot-shell'))
    assert (destination / 'assets' / signer.digest(b'/static/ocr-index.kot')).read_bytes() == index
    (root / pack.INDEX).write_bytes(pack.index_bytes([]))
    with pytest.raises(ValueError):
        export(root, envelope, public, pin, identity, target.with_name('tampered'))
