"""Real fixture signatures and source retention, not production release keys."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import verify_release_sources as V

COMMIT = 'a' * 40


@pytest.fixture
def signed_kits(tmp_path):
    private, public = tmp_path / 'fixture.pem', tmp_path / 'public.pem'
    V.kit_auth.openssl('genpkey', '-algorithm', 'ED25519', '-out', private)
    V.kit_auth.openssl('pkey', '-in', private, '-pubout', '-out', public)
    pin = V.kit_auth.fingerprint(public)

    def make(arch, rows=None, declared=None):
        if rows is None:
            rows = f'x\t1\t{arch}\tx\t1\ncommon\t1\tall\tx\t1\n'
        path = tmp_path / 'inventory.tsv'
        path.write_text(rows)
        archive = tmp_path / (arch + '.zip')
        signature = tmp_path / (arch + '.sig.json')
        with zipfile.ZipFile(archive, 'w') as z:
            z.writestr('COMMIT.txt', COMMIT + '\n')
            z.writestr(f'kidontrack-v0.9RC1-{arch}.tar', b'synthetic image')
            z.writestr(V.INVENTORY, rows)
            z.writestr(V.PLAN, json.dumps(V.retention.plan(path) if declared is None else declared))
        V.kit_auth.sign(archive, signature, private, COMMIT, arch)
        return archive, signature

    return make, public, pin


def test_signed_union_and_source_missing_fails(signed_kits, tmp_path):
    make, public, pin = signed_kits
    kits = {arch: make(arch) for arch in V.kit_auth.ARCHES}
    merged, identities = V.authenticated_inventory(kits, public, COMMIT, pin)
    assert merged == b'common\t1\tall\tx\t1\nx\t1\tamd64\tx\t1\nx\t1\tarm64\tx\t1\n'
    assert all(identities[a]['sha256'] == V.retention.sha(kits[a][0]) for a in kits)
    with pytest.raises(ValueError, match='Missing or redirected directory'):
        V.verify_sources(tmp_path / 'missing', merged, identities)
    with pytest.raises(ValueError, match='Both exact'):
        V.authenticated_inventory({'amd64': kits['amd64']}, public, COMMIT, pin)
    with kits['arm64'][0].open('ab') as stream:
        stream.write(b'changed')
    with pytest.raises(ValueError, match='signed identity'):
        V.authenticated_inventory(kits, public, COMMIT, pin)


@pytest.mark.parametrize('bad', ['plan', 'arch', 'common'])
def test_signed_but_inconsistent_inventories_rejected(signed_kits, bad):
    make, public, pin = signed_kits
    amd64 = make('amd64')
    if bad == 'plan':
        arm64 = make('arm64', declared=[])
    elif bad == 'arch':
        arm64 = make('arm64', rows='y\t1\tamd64\ty\t1\n')
    else:
        arm64 = make('arm64', rows='common\t2\tall\tx\t2\n')
    with pytest.raises(ValueError):
        V.authenticated_inventory({'amd64': amd64, 'arm64': arm64}, public, COMMIT, pin)


def test_unicode_pin_and_license_rechecked(tmp_path, monkeypatch):
    data = tmp_path / 'unicode'
    data.mkdir()
    source = b'# IdnaMappingTable-8.0.0.txt\n0000..10FFFF ; valid\n'
    mapping = V.unicode_mapping.generate(source)
    (data / 'IdnaMappingTable.txt').write_bytes(source)
    (data / 'mappingTable.json').write_bytes(mapping)
    with pytest.raises(ValueError, match='reviewed exact evidence'):
        V.verify_unicode(tmp_path)
    monkeypatch.setattr(V, 'UNICODE_SOURCE', hashlib.sha256(source).hexdigest())
    monkeypatch.setattr(V, 'UNICODE_MAPPING', hashlib.sha256(mapping).hexdigest())
    notice = data / 'LICENSE-Unicode-DFS-2015.txt'
    notice.write_bytes(b'changed')
    with pytest.raises(ValueError, match='license differs'):
        V.verify_unicode(tmp_path)
    notice.write_bytes((ROOT / 'scripts/ocr/licenses/supplemental/unicode-dfs-2015.txt').read_bytes())
    assert V.verify_unicode(tmp_path)['relation'] == 'exact-generator-output'


def test_composed_retention_report_requires_actual_sources(signed_kits, tmp_path, monkeypatch):
    make, public, pin = signed_kits
    kits = {arch: make(arch) for arch in V.kit_auth.ARCHES}
    merged, identities = V.authenticated_inventory(kits, public, COMMIT, pin)
    output = tmp_path / 'sources'
    receipts = output / 'receipts'
    receipts.mkdir(parents=True)
    inventory = tmp_path / 'union.tsv'
    inventory.write_bytes(merged)
    target = output / 'debian-sources/0000-x'
    target.mkdir(parents=True)
    raw = b'synthetic source'
    (target / 'x.tar.gz').write_bytes(raw)
    (target / 'x.dsc').write_text('Source: x\nVersion: 1\nChecksums-Sha256:\n '
                                  + hashlib.sha256(raw).hexdigest() + f' {len(raw)} x.tar.gz\n')
    row = {**V.retention.plan(inventory)[0], 'directory': target.name,
           'files': V.retention.verify_set(target, 'x', '1'), 'retrieval': 'apt-download'}
    (receipts / 'debian-current.json').write_text(json.dumps([row]))
    indexes = output / 'source-indexes/current'
    indexes.mkdir(parents=True)
    index = indexes / 'debian_Sources.lz4'
    index.write_bytes(b'index')
    (receipts / 'debian-current-source-indexes.sha256').write_text(V.retention.sha(index) + '  ' + index.name + '\n')
    metadata = receipts / 'debian-current-metadata'
    metadata.mkdir()
    (metadata / 'debian_InRelease').write_text('synthetic metadata')
    (receipts / 'debian-current-metadata.sha256').write_text(V.retention.sha(metadata / 'debian_InRelease') + ' 18 debian_InRelease\n')
    ocr = output / 'ocr-sources'
    ocr.mkdir()
    registry = V.retention.ocr_registry()
    rows = ['name\tupstream\tcommit\ttree\tbytes\tsha256\tstatus']
    for name, (url, commit) in registry.items():
        path = ocr / (name + '.tar.gz')
        path.write_bytes(name.encode())
        rows.append('\t'.join((name, url, commit, 'a' * 40, str(path.stat().st_size), V.retention.sha(path), 'verified-fetch')))
    (receipts / 'ocr-source-archives.tsv').write_text('\n'.join(rows))
    (receipts / 'ocr-gitlinks.tsv').write_text('\n'.join(
        f'tesseract-js-core\t160000 commit {registry[name][1]}\tthird_party/{name}' for name in sorted(V.retention.CORE)))
    data = output / 'unicode'
    data.mkdir()
    source = b'# IdnaMappingTable-8.0.0.txt\n0000..10FFFF ; valid\n'
    mapping = V.unicode_mapping.generate(source)
    (data / 'IdnaMappingTable.txt').write_bytes(source)
    (data / 'mappingTable.json').write_bytes(mapping)
    (data / 'LICENSE-Unicode-DFS-2015.txt').write_bytes((ROOT / 'scripts/ocr/licenses/supplemental/unicode-dfs-2015.txt').read_bytes())
    monkeypatch.setattr(V, 'UNICODE_SOURCE', hashlib.sha256(source).hexdigest())
    monkeypatch.setattr(V, 'UNICODE_MAPPING', hashlib.sha256(mapping).hexdigest())
    report = V.verify_sources(output, merged, identities)
    assert report['scope'] == 'retained-source-check-only'
    assert report['linux_kits'] == identities
    assert report['debian'] == {'source_sets': 1, 'files': 2}
    assert report['ocr']['archives'] == len(registry)
    assert report['unicode']['relation'] == 'exact-generator-output'
    (ocr / 'zlib.tar.gz').unlink()
    with pytest.raises(ValueError):
        V.verify_sources(output, merged, identities)
