import json
from pathlib import Path
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts import sign_web_bundle as s
from scripts.export_web_shell import export

@pytest.mark.parametrize('bad', [
    '/?x=1', '/manifest.webmanifest?v=1', '/static/app.js?v=a?b',
    '/static/app.js?v=%20', '/static/app.js?v=1+2', '/static/app.js?v=1;2',
    '/static/app.js?v='+'x'*1024, '/static/app.js?', '//static/app.js',
    '/static/./app.js', '/static/../app.js', '/static//app.js',
])
def test_native_incompatible_inventory_refused_before_signature(tmp_path, bad):
    root=tmp_path/'static';root.mkdir()
    (root/'index.html').write_bytes(b'home')
    (root/'app.js').write_bytes(b'script')
    (root/'manifest.webmanifest').write_bytes(b'{}')
    (root/'sw.js').write_bytes(b'worker\n')
    (root/'shell-assets.json').write_text(json.dumps(['/',bad]))
    with pytest.raises(ValueError):
        s.manifest_for(root)

def test_shared_grammar_and_export(tmp_path):
    root=tmp_path/'static';root.mkdir()
    (root/'index.html').write_bytes(b'home')
    (root/'app.js').write_bytes(b'script')
    (root/'manifest.webmanifest').write_bytes(b'{}')
    (root/'sw.js').write_bytes(b'worker\n')
    urls=['/','/manifest.webmanifest','/static/app.js?v=1&build=rc-1']
    (root/'shell-assets.json').write_text(json.dumps(urls))
    manifest=s.manifest_for(root)
    key=Ed25519PrivateKey.generate();pin=s.fingerprint(key.public_key())
    identity=manifest['bundle_id']
    destination=export(root,s.sign(identity,key),key.public_key(),pin,identity,tmp_path/'package')
    assert (destination/'manifest.kot').read_text().splitlines()[6:]==[
        f"{item['bytes']} {item['sha256']} {item['url']}" for item in manifest['assets']]
    for item in manifest['assets']:
        assert (destination/'assets'/s.digest(item['url'].encode('ascii'))).read_bytes()==(root/s.asset_path(item['url'])).read_bytes()
    assert (destination/'worker.js').read_bytes()==b'worker\n'
    assert s.asset_path('/static/app.js?'+'x'*(1024-len('/static/app.js?')))=='app.js'
