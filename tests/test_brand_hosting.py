"""Structural regression checks; real local ARM64 smoke runs separately."""
import json
import struct
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
def png_size(path):
    raw=path.read_bytes()
    assert raw[:8]==b'\x89PNG\r\n\x1a\n'
    assert raw[12:16]==b'IHDR'
    w,h=struct.unpack('>II',raw[16:24])
    assert raw[25]==2  # RGB, no alpha in the iOS icon
    return w,h

def test_pwa_and_native_icon_sizes():
    static=ROOT/'kidontrack/static'
    manifest=json.loads((static/'manifest.webmanifest').read_text())
    for i in manifest['icons']:
        n=int(i['sizes'].split('x')[0])
        assert png_size(ROOT/'kidontrack'/i['src'].lstrip('/'))==(n,n)
    assert any(i['purpose']=='maskable' for i in manifest['icons'])
    assert png_size(static/'apple-touch-icon.png')==(180,180)
    assert png_size(ROOT/'mobile/android/app/src/main/res/drawable-nodpi/kot_launcher.png')==(512,512)
    cat=ROOT/'mobile/ios/App/Assets.xcassets/AppIcon.appiconset'
    assert png_size(cat/'AppIcon.png')==(1024,1024)
    assert json.loads((cat/'Contents.json').read_text())['images'][0]['filename']=='AppIcon.png'
    android=ET.parse(ROOT/'mobile/android/app/src/main/AndroidManifest.xml').getroot()
    assert android.find('application').get('{http://schemas.android.com/apk/res/android}icon')=='@drawable/kot_launcher'
    assert 'ASSETCATALOG_COMPILER_APPICON_NAME: AppIcon' in (ROOT/'mobile/ios/project.yml').read_text()

def test_local_runtime_stays_unprivileged_without_cloud_target():
    docker=(ROOT/'Dockerfile').read_text()
    assert docker.rstrip().endswith('FROM runtime AS default')
    assert 'USER 10001:10001' in docker
    assert 'USER 0:0' not in docker
    assert 'AS fly' not in docker
    assert not (ROOT/'packaging/fly').exists()
    assert not (ROOT/'docs/INSTALL-FLY.md').exists()
    assert 'fly-image:' not in (ROOT/'.github/workflows/rc1-hosting.yml').read_text()
