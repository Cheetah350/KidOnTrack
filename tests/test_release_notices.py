"""Qualification of mandatory notice provenance and missing/tampered file refusal."""
import hashlib
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_http_ece_notice_matches_upstream():
    m = runpy.run_path(str(ROOT / 'scripts/check-http-ece-notice.py'))
    assert hashlib.sha256((ROOT / 'licenses/http_ece-1.2.1.txt').read_bytes()).hexdigest() == m['NOTICE']


def test_http_ece_notice_survives_windows_autocrlf_checkout(tmp_path):
    import subprocess
    import shutil
    def git(*args):
        subprocess.run(['git', '-C', str(tmp_path), *args], check=True, capture_output=True)
    git('init', '-q')
    git('config', 'core.autocrlf', 'true')
    shutil.copyfile(ROOT / '.gitattributes', tmp_path / '.gitattributes')
    notice = tmp_path / 'licenses/http_ece-1.2.1.txt'
    notice.parent.mkdir()
    shutil.copyfile(ROOT / 'licenses/http_ece-1.2.1.txt', notice)
    git('add', '.gitattributes', 'licenses/http_ece-1.2.1.txt')
    notice.unlink()
    git('checkout-index', '--force', 'licenses/http_ece-1.2.1.txt')
    m = runpy.run_path(str(ROOT / 'scripts/check-http-ece-notice.py'))
    assert hashlib.sha256(notice.read_bytes()).hexdigest() == m['NOTICE']


def test_http_ece_provenance_requires_matching_version_notice_and_code(tmp_path, monkeypatch):
    m = runpy.run_path(str(ROOT / 'scripts/check-http-ece-notice.py'))
    verify = m['verify']
    source = b'synthetic upstream Python code\n'
    code = tmp_path / '__init__.py'
    code.write_bytes(source)
    notice = ROOT / 'licenses/http_ece-1.2.1.txt'
    dist = SimpleNamespace(version='1.2.1', locate_file=lambda name: code)
    blob = hashlib.sha1(b'blob '+str(len(source)).encode()+b'\0'+source, usedforsecurity=False).hexdigest()
    monkeypatch.setitem(verify.__globals__, 'UPSTREAM_CODE', blob)
    proof = verify(dist, notice)
    assert proof['installed_code_sha256'] == hashlib.sha256(source).hexdigest()
    dist.version = '1.2.0'
    with pytest.raises(ValueError, match='version'):
        verify(dist, notice)
    dist.version = '1.2.1'
    bad = tmp_path / 'notice.txt'
    bad.write_text('Wrong notice')
    with pytest.raises(ValueError, match='notice bytes'):
        verify(dist, bad)
    code.write_bytes(source + b'# altered')
    with pytest.raises(ValueError, match='differs'):
        verify(dist, notice)


def test_android_archive_notices_reject_missing_and_tampered_entries(tmp_path):
    import json
    import zipfile
    verify = runpy.run_path(str(ROOT / 'scripts/check-android-notices.py'))['verify']
    policy_path = ROOT / 'licenses/android/runtime-policy.json'
    policy = json.loads(policy_path.read_bytes())
    apk = tmp_path / 'fixture.apk'
    inventory = []
    payload = {}
    for i,(component,decision) in enumerate(policy.items()):
        name = f'{i}.txt'
        raw = (policy_path.parent/decision['license_file']).read_bytes()
        payload[name] = raw
        inventory.append({'component':component,'artifact':decision['artifact'],'sha256':decision['sha256'],
            'notices':[{'kind':'license','entry':'reviewed:'+decision['license_file'],'file':name,'sha256':hashlib.sha256(raw).hexdigest()}]})
    def package(rows,files):
        with zipfile.ZipFile(apk, 'w') as archive:
            for name in ('LICENSE', 'THIRD-PARTY-NOTICES.md'):
                archive.writestr('assets/kot-notices/' + name, (ROOT / name).read_bytes())
            archive.writestr('assets/kot-notices/runtime-policy.json',policy_path.read_bytes())
            archive.writestr('assets/kot-notices/runtime-inventory.json', json.dumps(rows))
            for name,raw in files.items():archive.writestr('assets/kot-notices/'+name,raw)
    package(inventory,payload)
    assert verify(apk)['notice_count']==len(policy)==15
    assert policy["com.google.zxing:core:3.5.3:core::jar"]["license"] == "Apache-2.0"
    name=inventory[0]['notices'][0]['file']
    package(inventory,{**payload,name:b'tampered'})
    with pytest.raises(ValueError,match='Dependency notice mismatch'):verify(apk)
    package(inventory,{k:v for k,v in payload.items() if k!=name})
    with pytest.raises(KeyError):verify(apk)
    package(inventory[1:],{k:v for k,v in payload.items() if k!=name})
    with pytest.raises(ValueError,match='Missing or unexpected runtime component'):verify(apk)
    package([{**inventory[0],'notices':[]},*inventory[1:]],{k:v for k,v in payload.items() if k!=name})
    with pytest.raises(ValueError,match='Missing dependency license'):verify(apk)
    binary=b'\xca\xfe\xba\xbe\x00\x00\x00\x00'
    fake={**inventory[0]['notices'][0],'sha256':hashlib.sha256(binary).hexdigest()}
    package([{**inventory[0],'notices':[fake]},*inventory[1:]],{**payload,name:binary})
    with pytest.raises(ValueError,match='not UTF-8 text'):verify(apk)
    fake={**fake,'sha256':hashlib.sha256(b'Fake license').hexdigest()}
    package([{**inventory[0],'notices':[fake]},*inventory[1:]],{**payload,name:b'Fake license'})
    with pytest.raises(ValueError,match='differs from reviewed text'):verify(apk)
    package(inventory,payload)
    external=tmp_path/'expected.json';external.write_text(json.dumps(inventory[1:]))
    with pytest.raises(ValueError,match='differs from resolved staging'):verify(apk,external)


def test_android_stage_rejects_unreviewed_bytes_and_collects_nested_text(tmp_path,monkeypatch):
    import io,json,zipfile
    m=runpy.run_path(str(ROOT/'scripts/check-android-notices.py'))
    stage=m['stage'];policy_file=tmp_path/'runtime-policy.json'
    monkeypatch.setitem(stage.__globals__,'POLICY',policy_file)
    license_file=tmp_path/'Apache-2.0.txt'
    license_file.write_bytes((ROOT/'licenses/android/Apache-2.0.txt').read_bytes())
    component='fixture:example:1.0:example::aar';artifact=tmp_path/'example.aar'
    jar=io.BytesIO()
    with zipfile.ZipFile(jar,'w') as z:
        z.writestr('org/example/LICENSE.class',b'\xca\xfe\xba\xbe')
        z.writestr('META-INF/NOTICE.txt',b'Example copyright notice')
    with zipfile.ZipFile(artifact,'w') as z:
        z.writestr('classes.jar',jar.getvalue())
        z.writestr('META-INF/LICENSE.txt',b'Example included license')
    policy={component:{'artifact':artifact.name,'sha256':hashlib.sha256(artifact.read_bytes()).hexdigest(),
                      'license':'Apache-2.0','license_file':license_file.name,'license_sha256':hashlib.sha256(license_file.read_bytes()).hexdigest()}}
    policy_file.write_text(json.dumps(policy))
    with pytest.raises(ValueError,match='component set'):stage({},tmp_path/'missing')
    out=tmp_path/'stage'
    rows=stage({component:str(artifact)},out)
    assert len(rows[0]['notices'])==3
    assert {x['entry'] for x in rows[0]['notices']}=={'reviewed:Apache-2.0.txt','META-INF/LICENSE.txt','classes.jar!/META-INF/NOTICE.txt'}
    assert (out/'runtime-policy.json').read_bytes()==policy_file.read_bytes()
    artifact.write_bytes(artifact.read_bytes()+b'tamper')
    with pytest.raises(ValueError,match='Unreviewed runtime artifact bytes'):stage({component:str(artifact)},tmp_path/'bad')


def test_windows_nuget_notice_inventory_from_published_manifest(tmp_path):
    import json
    stage = runpy.run_path(str(ROOT / 'scripts/stage-windows-notices.py'))['stage_nuget']
    deps = tmp_path / 'fixture.deps.json'
    deps.write_text(json.dumps({'libraries': {'Example/1.2.3': {'type': 'package', 'sha512': 'fixture'},
                                            'Missing/1.0': {'type': 'package'},
                                            'Project/1.0': {'type': 'project'}}}))
    package = tmp_path / 'packages' / 'example' / '1.2.3'
    package.mkdir(parents=True)
    (package / 'LICENSE.txt').write_bytes(b'Example license')
    output = tmp_path / 'notices'
    output.mkdir()
    inventory = stage(deps, tmp_path / 'packages', output)
    assert len(inventory) == 2
    notice = inventory[0]['notices'][0]
    assert (output / notice['file']).read_bytes() == b'Example license'
    assert notice['sha256'] == hashlib.sha256(b'Example license').hexdigest()
    assert inventory[1]['cache_present'] is False
    assert inventory[1]['notices'] == []
