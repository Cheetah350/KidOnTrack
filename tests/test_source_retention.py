import hashlib
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import verify_distribution_sources as V


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def test_debian_retention_requires_original_download_and_exact_bytes(tmp_path):
    inventory = tmp_path / 'inventory.tsv'
    inventory.write_text('x\t1\tamd64\tx\t1\n')
    receipts = tmp_path / 'receipts'
    receipts.mkdir()
    target = tmp_path / 'debian-sources/0000-x'
    target.mkdir(parents=True)
    raw = b'source'
    (target / 'x_1.tar.gz').write_bytes(raw)
    dsc = f'Source: x\nVersion: 1\nChecksums-Sha256:\n {digest(raw)} {len(raw)} x_1.tar.gz\n'.encode()
    (target / 'x_1.dsc').write_bytes(dsc)
    row = {**V.plan(inventory)[0], 'directory': target.name,
           'files': {'x_1.tar.gz': digest(raw), 'x_1.dsc': digest(dsc)},
           'retrieval': 'apt-download'}
    for phase in ('current', 'snapshot'):
        index = tmp_path / 'source-indexes' / phase / 'debian_Sources.lz4'
        index.parent.mkdir(parents=True)
        index.write_bytes(b'index')
        (receipts / f'debian-{phase}-source-indexes.sha256').write_text(digest(b'index') + '  ' + index.name + '\n')
        metadata = receipts / f'debian-{phase}-metadata'
        metadata.mkdir()
        (metadata / 'debian_InRelease').write_text('synthetic metadata')
        (receipts / f'debian-{phase}-metadata.sha256').write_text(V.sha(metadata / 'debian_InRelease') + ' 18 debian_InRelease\n')
    current = receipts / 'debian-current.json'
    current.write_text(json.dumps([row]))
    assert V.verify_debian(tmp_path, inventory) == {'source_sets': 1, 'files': 2}
    snapshot = receipts / 'debian-snapshot.json'
    snapshot.write_text(json.dumps([{**row, 'retrieval': 'preexisting-checksum-only'}]))
    assert V.verify_debian(tmp_path, inventory)['files'] == 2
    current.unlink()
    with pytest.raises(ValueError, match='Missing authenticated'):
        V.verify_debian(tmp_path, inventory)
    current.write_text(json.dumps([row]))
    (target / 'x_1.tar.gz').write_bytes(b'changed')
    with pytest.raises(ValueError, match='changed'):
        V.verify_debian(tmp_path, inventory)
    (target / 'x_1.tar.gz').write_bytes(raw)
    (target / 'x_1.dsc').write_bytes(dsc + b'\n')
    with pytest.raises(ValueError, match='differ from acquisition'):
        V.verify_debian(tmp_path, inventory)
    (target / 'x_1.dsc').write_bytes(dsc)
    index = tmp_path / 'source-indexes/current/debian_Sources.lz4'
    index.write_bytes(b'wrong index')
    with pytest.raises(ValueError, match='Changed or invalid Debian source index'):
        V.verify_debian(tmp_path, inventory)
    index.write_bytes(b'index')
    metadata = receipts / 'debian-current-metadata/debian_InRelease'
    for wrong in (b'', b'x' * 18):
        metadata.write_bytes(wrong)
        with pytest.raises(ValueError, match='InRelease metadata'):
            V.verify_debian(tmp_path, inventory)
    metadata.unlink()
    with pytest.raises(ValueError, match='InRelease metadata'):
        V.verify_debian(tmp_path, inventory)
    metadata.write_text('synthetic metadata')
    extra = metadata.parent / 'extra_InRelease'
    extra.write_text('unexpected metadata')
    with pytest.raises(ValueError, match='Incomplete Debian InRelease'):
        V.verify_debian(tmp_path, inventory)
    extra.unlink()
    manifest = receipts / 'debian-current-metadata.sha256'
    original_manifest = manifest.read_text()
    manifest.unlink()
    with pytest.raises(ValueError, match='receipt'):
        V.verify_debian(tmp_path, inventory)
    manifest.write_text(original_manifest)
    assert V.verify_debian(tmp_path, inventory)['files'] == 2
    inventory.write_text('x\t2\tamd64\tx\t2\n')
    with pytest.raises(ValueError, match='inventory mismatch'):
        V.verify_debian(tmp_path, inventory)


def test_ocr_retention_requires_every_archive_and_core_gitlink(tmp_path):
    receipts = tmp_path / 'receipts'
    receipts.mkdir()
    sources = tmp_path / 'ocr-sources'
    sources.mkdir()
    registry = V.ocr_registry()
    rows = ['name\tupstream\tcommit\ttree\tbytes\tsha256\tstatus']
    for name, (url, commit) in registry.items():
        raw = name.encode()
        (sources / (name + '.tar.gz')).write_bytes(raw)
        rows.append('\t'.join((name, url, commit, 'a' * 40, str(len(raw)), digest(raw), 'verified-fetch')))
    archive_receipt = receipts / 'ocr-source-archives.tsv'
    archive_receipt.write_text('\n'.join(rows))
    gitlinks = receipts / 'ocr-gitlinks.tsv'
    lines = [f'tesseract-js-core\t160000 commit {registry[name][1]}\tthird_party/{name}' for name in sorted(V.CORE)]
    gitlinks.write_text('\n'.join(lines))
    result = V.verify_ocr(tmp_path)
    assert result['archives'] == len(registry) and result['core_gitlinks'] == 9
    gitlinks.write_text('\n'.join(lines[:-1]))
    with pytest.raises(ValueError, match='Missing OCR core'):
        V.verify_ocr(tmp_path)
    gitlinks.write_text('\n'.join(lines))
    target = sources / 'zlib.tar.gz'
    target.write_bytes(b'changed')
    with pytest.raises(ValueError, match='differs from acquisition'):
        V.verify_ocr(tmp_path)
    target.unlink()
    with pytest.raises(ValueError, match='regular Debian source file'):
        V.verify_ocr(tmp_path)
