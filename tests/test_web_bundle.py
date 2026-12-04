import hashlib
from kidontrack.web_bundle import bundle,resolve_asset
from test_app import clients
import pytest


def test_bundle_integrity_and_public_inventory(clients):
    response=clients.get('/web-bundle.json')
    assert response.status_code==200
    assert response.headers['cache-control']=='no-store'
    manifest=response.json()
    assert manifest['protocol']==1
    assert manifest['bundle_id']==bundle()[0]['bundle_id']
    assert '/' in {entry['url'] for entry in manifest['assets']}
    for entry in manifest['assets']:
        path=resolve_asset(entry['url'])
        content=path.read_bytes()
        assert len(content)==entry['bytes']
        assert hashlib.sha256(content).hexdigest()==entry['sha256']
        assert not entry['url'].startswith('/api/')
    worker=clients.get('/sw.js')
    assert worker.status_code==200
    assert worker.text.startswith('const BUNDLE_ID="'+manifest['bundle_id']+'";')
    assert 'no-store' in worker.headers['cache-control']
    # The verified offline document must use the same policy as the live server.
    assert 'const SHELL_CSP="'+clients.get('/').headers['content-security-policy']+'";' in worker.text


@pytest.mark.parametrize('path',['/api/me','/api/backup','https://example.test/a','/static/../db.py','/static/../../.env'])
def test_bundle_refuses_nonpublic_paths(path):
    with pytest.raises((ValueError,FileNotFoundError)):
        resolve_asset(path)
