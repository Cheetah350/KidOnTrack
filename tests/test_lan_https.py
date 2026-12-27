"""Private LAN admission, connection card, issuer and one-use invitation contracts."""
import base64
from datetime import datetime, timedelta, timezone
from pathlib import Path
import runpy
import secrets

import pytest
from cryptography import x509

from kidontrack import lan_https as lan

ORIGIN = 'https://192.168.9.4:8443'
DSM = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'packaging/synology/service.py'))


def test_private_only_selection():
    links = {'lo': '127.0.0.1', 'eth0': '192.168.9.4', 'docker0': '172.17.0.1', 'tun0': '10.0.0.2'}
    assert DSM['choose_address'](links, set()) == '192.168.9.4'
    links['eth1'] = '10.23.3.4'
    assert DSM['choose_address'](links, {'eth1'}) == links['eth1']
    for routes in (set(), {'tun0'}, {'eth0', 'eth1'}):
        with pytest.raises(ValueError):
            DSM['choose_address'](links, routes)
    with pytest.raises(ValueError):
        DSM['choose_address']({'eth0': '203.0.113.1'}, set())


@pytest.mark.parametrize('bad', [
    'http://192.168.9.4:8443', 'https://10.2.3.1', 'https://10.2.3.1:443', 'https://10.2.3.1:99999',
    'https://127.0.0.1:8443', 'https://172.32.0.1:8443', 'https://169.254.1.1:8443',
    'https://example.invalid:8443', ORIGIN + '/', ORIGIN + '#pair', ORIGIN + '?', ORIGIN + '@test'])
def test_private_only_endpoint(bad):
    with pytest.raises(ValueError):
        lan.endpoint(bad)


def test_rollover_same_issuer_no_ca_key(tmp_path):
    folder = tmp_path / 'tls'
    now = datetime.now(timezone.utc)
    lan.provision(folder, ORIGIN)
    der = (folder / 'trust.cer').read_bytes()
    issuer = x509.load_der_x509_certificate(der)
    assert len(list(folder.iterdir())) == lan.PERIODS * 2 + 1
    keys = set()
    for index in range(lan.PERIODS):
        chain, key, leaf = lan.identity(folder, ORIGIN, now + timedelta(days=index*300))
        assert chain.name == f'chain-{index}.pem' and key.stat().st_mode & 0o777 == 0o600
        leaf.verify_directly_issued_by(issuer)
        keys.add(leaf.public_key().public_numbers())
        if index:
            assert previous.not_valid_after_utc - leaf.not_valid_before_utc >= timedelta(days=59)
        previous = leaf
    assert len(keys) == lan.PERIODS and issuer.public_key().public_numbers() not in keys
    with pytest.raises(ValueError):
        lan.identity(folder, ORIGIN, previous.not_valid_after_utc)
    with pytest.raises(FileExistsError):
        lan.provision(folder, ORIGIN)
    with pytest.raises(ValueError):
        lan.identity(folder, 'https://192.168.9.5:8443')
    (folder / 'key-0.pem').chmod(0o644)
    with pytest.raises(ValueError):
        lan.identity(folder, ORIGIN)


def test_card_public_and_bound_to_address(tmp_path, monkeypatch):
    folder, share = tmp_path / 'tls', tmp_path / 'shared'
    share.mkdir()
    lan.provision(folder, ORIGIN)
    der = (folder / 'trust.cer').read_bytes()
    lan.export(share, ORIGIN, der)
    assert {p.name for p in share.iterdir()} == {'trust.cer', 'KidOnTrack.html'}
    text = (share / 'KidOnTrack.html').read_text()
    raw = lan.qr_text(ORIGIN, der)
    assert raw in text and 'PRIVATE KEY' not in text and '<script' not in text
    assert raw == 'KOT1|' + ORIGIN + '|' + base64.b64encode(der).decode() + '|'
    token = secrets.token_urlsafe(32)
    monkeypatch.delenv('KOT_LAN_TRUST', raising=False)
    assert lan.invitation(ORIGIN, token) == ORIGIN + '/#pair=' + token
    monkeypatch.setenv('KOT_LAN_TRUST', '')
    lan.enable_qr(ORIGIN, folder / 'trust.cer')
    assert lan.invitation(ORIGIN, token) == raw + token
    with pytest.raises(ValueError):
        lan.invitation('https://192.168.9.5:8443', token)
    with pytest.raises(ValueError):
        lan.invitation(ORIGIN, token + '|')
    (share / 'KidOnTrack.html').unlink()
    (share / 'KidOnTrack.html').symlink_to(folder / 'key-0.pem')
    with pytest.raises(ValueError):
        lan.export(share, ORIGIN, der)
    linked = tmp_path / 'link'
    linked.symlink_to(share)
    with pytest.raises(ValueError):
        lan.export(linked, ORIGIN, der)
