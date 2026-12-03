import json
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts import sign_web_bundle as s


@pytest.fixture
def shell(tmp_path):
    root = tmp_path / 'candidate' / 'static'
    root.mkdir(parents=True)
    (root / 'index.html').write_bytes(b'home')
    (root / 'app.js').write_bytes(b'fixture script')
    (root / 'sw.js').write_bytes(b'worker\n')
    (root / 'shell-assets.json').write_text(json.dumps(['/', '/static/app.js?v=1']))
    return root


def test_signature_and_changed_bytes(shell):
    key = Ed25519PrivateKey.generate()
    identity = s.manifest_for(shell)['bundle_id']
    envelope = s.sign(identity, key)
    pin = s.fingerprint(key.public_key())
    s.verify(identity, envelope, key.public_key(), pin, identity)
    (shell / 'app.js').write_bytes(b'changed script')
    with pytest.raises(ValueError):
        s.verify(s.manifest_for(shell)['bundle_id'], envelope, key.public_key(), pin, identity)


def test_wrong_key_tamper_and_downgrade(shell):
    key, other = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    identity = s.manifest_for(shell)['bundle_id']
    envelope = s.sign(identity, key)
    pin = s.fingerprint(key.public_key())
    with pytest.raises(ValueError):
        s.verify(identity, envelope, other.public_key(), pin, identity)
    with pytest.raises(ValueError):
        s.verify(identity, envelope, key.public_key(), pin, '0'*64)
    with pytest.raises(InvalidSignature):
        s.verify(identity, {**envelope, 'signature': s.sign(identity, other)['signature']}, key.public_key(), pin, identity)
    with pytest.raises(ValueError):
        s.verify(identity, {**envelope, 'signature': 'x'}, key.public_key(), pin, identity)
    with pytest.raises(ValueError):
        s.verify(identity, {**envelope, 'extra': True}, key.public_key(), pin, identity)


@pytest.mark.parametrize('bad', ['/api/me', '/static/../secret', '//foreign.invalid/a', '/static/%2e%2e/a', '/static//app.js', '/static/app.js#x', '/static/app.js?'])
def test_refuse_noncanonical_paths(shell, bad):
    (shell / 'shell-assets.json').write_text(json.dumps(['/', bad]))
    with pytest.raises(ValueError):
        s.manifest_for(shell)


def test_symlinks_duplicates_missing_root_and_limits(shell, tmp_path):
    outside = tmp_path / 'outside'
    outside.write_bytes(b'fixture')
    (shell / 'app.js').unlink()
    (shell / 'app.js').symlink_to(outside)
    with pytest.raises(ValueError):
        s.manifest_for(shell)
    (shell / 'app.js').unlink()
    (shell / 'app.js').write_bytes(b'fixture')
    for urls in [['/', '/'], ['/static/app.js'], ['/'] * 257]:
        (shell / 'shell-assets.json').write_text(json.dumps(urls))
        with pytest.raises(ValueError):
            s.manifest_for(shell)
    (shell / 'shell-assets.json').write_text(json.dumps(['/', '/static/app.js']))
    with (shell / 'app.js').open('wb') as f:
        f.truncate(s.MAX_BYTES + 1)
    with pytest.raises(ValueError):
        s.manifest_for(shell)


def test_cli_roundtrip_and_refusal(shell, tmp_path):
    key = Ed25519PrivateKey.generate()
    private, public, sig = (tmp_path / name for name in ('private.pem', 'public.pem', 'signature.json'))
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    common = ['--static-root', str(shell), '--signature', str(sig)]
    assert s.main(['sign', *common, '--private-key', str(private)]) == 0
    original = sig.read_bytes()
    assert s.main(['sign', *common, '--private-key', str(private)]) == 2
    assert sig.read_bytes() == original
    args = ['verify', *common, '--public-key', str(public), '--expected-key-sha256', s.fingerprint(key.public_key()), '--expected-bundle-id', s.manifest_for(shell)['bundle_id']]
    assert s.main(args) == 0
    sig.write_bytes(b'{"format":"a","format":"b"}')
    assert s.main(args) == 2
    sig.write_bytes(original)
    (shell / 'sw.js').write_bytes(b'changed worker\n')
    assert s.main(args) == 2
    inside = shell / 'private.pem'
    inside.write_bytes(private.read_bytes())
    assert s.main(['sign', *common, '--private-key', str(inside)]) == 2


def test_matches_existing_server_manifest(shell, monkeypatch):
    from kidontrack import web_bundle
    monkeypatch.setattr(web_bundle, 'STATIC', shell)
    web_bundle.bundle.cache_clear()
    try:
        expected, worker = web_bundle.bundle()
        assert s.manifest_for(shell) == expected
        assert worker == 'const BUNDLE_ID=' + json.dumps(expected['bundle_id']) + ';\n' + (shell / 'sw.js').read_text()
    finally:
        web_bundle.bundle.cache_clear()
