"""Real ephemeral Ed25519 signatures; no installation or production key."""
import json
from pathlib import Path
import runpy
import subprocess
import zipfile

import pytest

M = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'packaging/rc1/kit_auth.py'))
COMMIT = 'a' * 40


@pytest.fixture
def signed_kit(tmp_path):
    private, public = tmp_path / 'fixture.pem', tmp_path / 'public.pem'
    M['openssl']('genpkey', '-algorithm', 'ED25519', '-out', private)
    M['openssl']('pkey', '-in', private, '-pubout', '-out', public)
    archive, signature = tmp_path / 'kit.zip', tmp_path / 'kit.sig.json'
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('COMMIT.txt', COMMIT + '\n')
        z.writestr('kidontrack-v0.9RC1-amd64.tar', b'synthetic image')
        z.writestr('setup.sh', b'synthetic script')
    fields = M['sign'](archive, signature, private, COMMIT, 'amd64')
    return archive, signature, public, fields['key_sha256']


def test_exact_kit_and_independent_identity(signed_kit):
    archive, signature, public, pin = signed_kit
    result = M['verify'](archive, signature, public, COMMIT, 'amd64', pin)
    assert result['bytes'] == archive.stat().st_size
    assert result['key_sha256'] == M['fingerprint'](public)


@pytest.mark.parametrize('change', ['bytes', 'commit', 'arch', 'pin', 'signature', 'duplicate', 'oversized', 'foreign-key'])
def test_authentication_fails_closed(signed_kit, tmp_path, change):
    archive, signature, public, pin = signed_kit
    commit, arch = COMMIT, 'amd64'
    if change == 'bytes':
        with archive.open('ab') as out:
            out.write(b'changed')
    elif change == 'commit':
        commit = 'b' * 40
    elif change == 'arch':
        arch = 'arm64'
    elif change == 'pin':
        pin = '0' * 64
    elif change == 'signature':
        data = json.loads(signature.read_text())
        data['signature'] = ('A' if data['signature'][0] != 'A' else 'B') + data['signature'][1:]
        signature.write_text(json.dumps(data))
    elif change == 'duplicate':
        signature.write_text(signature.read_text().replace('{', '{"format":"duplicate",', 1))
    elif change == 'oversized':
        signature.write_bytes(b' ' * 4097)
    else:
        foreign = tmp_path / 'foreign.pem'
        M['openssl']('genpkey', '-algorithm', 'ED25519', '-out', foreign)
        M['openssl']('pkey', '-in', foreign, '-pubout', '-out', public)
    with pytest.raises((ValueError, subprocess.SubprocessError)):
        M['verify'](archive, signature, public, commit, arch, pin)


def test_sign_refuses_wrong_internal_metadata(signed_kit, tmp_path):
    archive, _, _, _ = signed_kit
    with pytest.raises(ValueError):
        M['sign'](archive, tmp_path / 'wrong.json', tmp_path / 'fixture.pem', 'b' * 40, 'amd64')
    assert not (tmp_path / 'wrong.json').exists()
