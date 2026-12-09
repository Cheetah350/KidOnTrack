import json
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_ocr_asset_evidence_exact_bytes(tmp_path):
    if not shutil.which('node'):
        pytest.skip('Node unavailable')
    modules = tmp_path / 'node_modules'
    stage = tmp_path / 'stage'
    entries = {
        'tesseract.js': [('tesseract.min.js', 'dist/tesseract.min.js'), ('worker.min.js', 'dist/worker.min.js')],
        'pdfjs-dist': [('pdf/pdf.min.mjs', 'legacy/build/pdf.min.mjs'), ('pdf/pdf.worker.min.mjs', 'legacy/build/pdf.worker.min.mjs')],
        'tesseract.js-core': [('core/tesseract-core.wasm', 'tesseract-core.wasm')],
        **{'@tesseract.js-data/' + lang: [('lang/' + lang + '.traineddata.gz', '4.0.0_best_int/' + lang + '.traineddata.gz')] for lang in ('deu', 'eng', 'fra', 'nld')},
        'fixture-transitive': [],
    }
    packages = {}
    for name, assets in entries.items():
        package = modules / name
        package.mkdir(parents=True)
        (package / 'package.json').write_text(json.dumps({'name': name, 'version': '1.0.0'}))
        (package / 'LICENSE.txt').write_text('Synthetic notice')
        packages['node_modules/' + name] = {'version': '1.0.0', 'integrity': 'sha512-' + 'A' * 86 + '==', 'license': 'MIT'}
        for relative, member in assets:
            for path in (package / member, stage / relative):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'fixture')
    lock = tmp_path / 'package-lock.json'
    lock.write_text(json.dumps({'packages': packages}))
    code = "const h=require(process.argv[1]);const fs=require('node:fs');console.log(JSON.stringify(h.inventory(process.argv[2],process.argv[3],JSON.parse(fs.readFileSync(process.argv[4])))));"
    args = ['node', '-e', code, str(ROOT / 'scripts/ocr/asset-evidence.cjs'), str(modules), str(stage), str(lock)]
    result = json.loads(subprocess.check_output(args, text=True))
    assert len(result['report']['packages']) == 8
    assert len(result['report']['assets']) == 9
    assert any('fixture-transitive' in notice for notice in result['notices'])
    (modules / 'fixture-transitive' / 'LICENSE.txt').unlink()
    result = json.loads(subprocess.check_output(args, text=True))
    assert next(p for p in result['report']['packages'] if p['name'] == 'fixture-transitive')['notice_missing']
    (stage / 'core/tesseract-core.wasm').write_bytes(b'tampered')
    assert subprocess.run(args, capture_output=True).returncode != 0


def test_ocr_core_git_blob_identity(tmp_path):
    if not shutil.which('node'):
        pytest.skip('Node unavailable')
    core = tmp_path / 'core'
    core.mkdir()
    (core / 'fixture.wasm').write_bytes(b'fixture')
    code = "const h=require(process.argv[1]);const fs=require('node:fs');const expected={'fixture.wasm':[7,h.gitBlob(Buffer.from('fixture'))]};h.verifyCore(process.argv[2],expected);fs.writeFileSync(process.argv[2]+'/core/fixture.wasm','changed');try{h.verifyCore(process.argv[2],expected);process.exit(1)}catch(e){if(!e.message.includes('mismatch'))process.exit(2)}"
    subprocess.run(['node', '-e', code, str(ROOT / 'scripts/ocr/asset-evidence.cjs'), str(tmp_path)], check=True)
