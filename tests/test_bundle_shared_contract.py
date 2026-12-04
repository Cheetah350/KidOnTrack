"""Server and independent signing use exactly the same bounded input contract."""
import hashlib
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from kidontrack import web_bundle as web
from scripts import sign_web_bundle as signer
from scripts.export_web_shell import export


@pytest.fixture
def root(tmp_path, monkeypatch):
    static = tmp_path / 'static'
    static.mkdir()
    (static / 'index.html').write_bytes(b'home')
    (static / 'app.js').write_bytes(b'script')
    (static / 'manifest.webmanifest').write_bytes(b'{}')
    (static / 'sw.js').write_bytes(b'worker\n')
    (static / 'shell-assets.json').write_text(json.dumps(['/', '/static/app.js?v=1']))
    monkeypatch.setattr(web, 'STATIC', static)
    web.bundle.cache_clear()
    yield static
    web.bundle.cache_clear()


def rejected(root):
    for load in (web.bundle, lambda: signer.manifest_for(root)):
        with pytest.raises((ValueError, OSError)):
            load()


@pytest.mark.parametrize('bad', [
    '/?x=1', '/manifest.webmanifest?v=1', '/static/app.js?v=a?b',
    '/static/app.js?v=%20', '/static/app.js?v=1+2', '/static/app.js?v=1;2',
    '/static/app.js?v=' + 'x'*1024, '/static/app.js?', '//static/app.js',
    '/static/./app.js', '/static/../app.js', '/static//app.js',
])
def test_invalid_urls(root, bad):
    (root / 'shell-assets.json').write_text(json.dumps(['/', bad]))
    rejected(root)


@pytest.mark.parametrize('inventory', [[], ['/static/app.js'], ['/', '/'], {'/': 1}, ['/', 3], ['/', '/static/app.js?v=1', '/static/app.js?v=2']])
def test_invalid_inventories(root, inventory):
    (root / 'shell-assets.json').write_text(json.dumps(inventory))
    rejected(root)


@pytest.mark.parametrize('worker', [b'worker\r\n', b'\xff', b'x'*(8*1024*1024+1)], ids=['CRLF','invalid-UTF8','oversize'])
def test_invalid_worker(root, worker):
    (root / 'sw.js').write_bytes(worker)
    rejected(root)


@pytest.mark.parametrize('kind', ['asset', 'worker', 'inventory', 'parent'])
def test_symlinks_refused(root, kind):
    if kind == 'parent':
        (root / 'nested').symlink_to(root, target_is_directory=True)
        (root / 'shell-assets.json').write_text(json.dumps(['/', '/static/nested/app.js']))
    else:
        path = root / {'asset':'app.js','worker':'sw.js','inventory':'shell-assets.json'}[kind]
        dest = root / 'real'
        path.rename(dest)
        path.symlink_to(dest)
    rejected(root)


def test_bounded_inventory(root):
    (root / 'shell-assets.json').write_bytes(b' '*65537)
    rejected(root)


def test_bounded_assets(root):
    with (root / 'app.js').open('wb') as stream:
        stream.truncate(8*1024*1024)
    rejected(root)


def test_exact_identity_and_export(root, tmp_path):
    manifest, worker = web.bundle()
    assert manifest == signer.manifest_for(root)
    content = {key: value for key, value in manifest.items() if key != 'bundle_id'}
    expected = hashlib.sha256(json.dumps(content, sort_keys=True, separators=(',', ':')).encode('ascii')).hexdigest()
    assert manifest['bundle_id'] == expected
    assert worker == 'const BUNDLE_ID="' + expected + '";\nworker\n'
    key = Ed25519PrivateKey.generate()
    output = export(root, signer.sign(expected, key), key.public_key(), signer.fingerprint(key.public_key()), expected, tmp_path/'package')
    for item in manifest['assets']:
        assert (output/'assets'/signer.digest(item['url'].encode('ascii'))).read_bytes() == web.resolve_asset(item['url']).read_bytes()
    assert (output/'worker.js').read_bytes() == b'worker\n'
