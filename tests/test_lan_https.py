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
    from kidontrack.app import invitation_response
    response = invitation_response(ORIGIN, token, '')
    assert response['qr_text'] == raw + token
    assert response['qr_modules'] > 0
    assert response['url'] == ORIGIN + '/#pair=' + token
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


def test_windows_tray_public_qr_matches_provisioned_leaf(tmp_path):
    import json
    from windows import server_backend
    result = server_backend.prepare_identity(tmp_path, ORIGIN, '192.168.9.4')
    config = {k: result[k] for k in ('origin', 'bind', 'certificate', 'key')}
    (tmp_path / 'config.json').write_text(json.dumps(config))
    assert server_backend.active_identity(tmp_path)[0] == config
    info = server_backend.identity_info(tmp_path)
    assert set(info) == {'origin', 'sha256', 'expires', 'trust', 'qr_png'}
    assert info['sha256'] == result['sha256']
    assert info['qr_png'] == lan.qr_png(ORIGIN, Path(info['trust']).read_bytes())
    assert len(json.dumps(info)) < 8192
    assert base64.b64decode(info['qr_png'], validate=True).startswith(b'\x89PNG\r\n\x1a\n')
    with pytest.raises(ValueError):
        server_backend.prepare_identity(tmp_path, ORIGIN, '192.168.9.4')


def test_linux_qr_and_legacy_direct_certificate(tmp_path, monkeypatch, capsys):
    import json
    import sys
    from kidontrack import db, local_https
    from windows.local_tls import generate
    monkeypatch.setattr(db, 'DB', tmp_path / 'myroutine.sqlite3')
    monkeypatch.setenv('MYROUTINE_ORIGIN', ORIGIN)
    monkeypatch.setenv('MYROUTINE_SECURE_COOKIE', 'true')
    monkeypatch.setattr(sys, 'argv', ['local_https', 'qr'])
    old = generate(tmp_path, ORIGIN, '192.168.9.4')
    Path(old['trust']).parent.rename(tmp_path / 'tls')
    local_https.main()
    assert json.loads(capsys.readouterr().out) == {'sha256': old['sha256']}
    (tmp_path / 'tls').rename(tmp_path / 'old')
    info = local_https.generate()
    local_https.main()
    qr = json.loads(capsys.readouterr().out)
    assert qr['sha256'] == info['sha256']
    assert qr['qr_png'] == lan.qr_png(ORIGIN, (tmp_path / 'tls/trust.cer').read_bytes())


def test_qr_grid_sizing_for_card_and_invitation(tmp_path):
    import xml.etree.ElementTree as ET
    folder = tmp_path / 'tls'
    lan.provision(folder, ORIGIN)
    der = (folder / 'trust.cer').read_bytes()
    for token in ('', secrets.token_urlsafe(32)):
        encoded, modules = lan.qr_svg(lan.qr_text(ORIGIN, der, token))
        svg = ET.fromstring(base64.b64decode(encoded, validate=True))
        assert svg.get('width') == svg.get('height') == str(4 * modules)
        assert svg.get('viewBox') == f'0 0 {modules} {modules}'
        assert svg.get('shape-rendering') == 'crispEdges'
        assert svg.find('{http://www.w3.org/2000/svg}rect').get('fill') == 'white'
        if not token:
            assert f'width:round(down,min(100%,440px),{modules}px)' in lan.card(ORIGIN, der).decode()
