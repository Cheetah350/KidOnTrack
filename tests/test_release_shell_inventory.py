"""Release-tree contracts; no production signing material, network or server."""
from html.parser import HTMLParser
import json
from pathlib import Path
import re

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from kidontrack.web_bundle import bundle
from scripts import sign_web_bundle as signer
from scripts.export_web_shell import export

ROOT=Path(__file__).resolve().parents[1]/'kidontrack/static'


class Assets(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.urls=set()
        self.styles=set()
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag in ('script','img') and a.get('src'):
            self.urls.add(a['src'])
        if tag=='link' and a.get('href'):
            self.urls.add(a['href'])
            if 'stylesheet' in a.get('rel','').split():
                self.styles.add(a['href'])


def test_release_inventory_and_oauth_styles():
    inventory=json.loads((ROOT/'shell-assets.json').read_text(encoding='utf-8'))
    urls=set(inventory)
    assert len(urls)==len(inventory)
    assert '/static/ocr-index.kot' in urls
    assert not any(url.startswith('/static/vendor/tesseract/') for url in urls)
    # One exact version per path prevents accidental mixed generations.
    assert len({url.split('?',1)[0] for url in urls})==len(urls)
    main=Assets((ROOT/'index.html').read_text(encoding='utf-8'))
    callback=Assets((ROOT/'calendar-oauth.html').read_text(encoding='utf-8'))
    assert main.styles and callback.styles==main.styles
    assert main.urls<=urls and callback.urls<=urls
    assert {'/static/calendar-oauth.html','/static/calendar-oauth.js','/static/icons/LICENSE.txt'}<=urls
    assert {'/','/manifest.webmanifest','/static/locales/manifest.json'}<=urls
    manifest=json.loads((ROOT/'manifest.webmanifest').read_text(encoding='utf-8'))
    assert {icon['src'] for icon in manifest['icons']}<=urls
    locales=json.loads((ROOT/'locales/manifest.json').read_text(encoding='utf-8'))
    codes={item['code'] for item in locales['languages']}
    assert len(codes)==34 and {'fr','nl','en','de'}<=codes
    assert {f'/static/locales/{code}.json' for code in codes}=={
        url for url in urls if url.startswith('/static/locales/') and url!='/static/locales/manifest.json'}
    assert {f'/static/icons/{p.name}' for p in (ROOT/'icons').glob('*.svg')}<=urls
    app=(ROOT/'app.js').read_text(encoding='utf-8')
    catalog=set(re.findall(r'/static/catalog\.json\?v=[A-Za-z0-9_-]+',app))
    assert len(catalog)==1 and catalog<=urls
    for stylesheet in main.styles:
        css=(ROOT/signer.asset_path(stylesheet)).read_text(encoding='utf-8')
        assert set(re.findall(r'/static/[A-Za-z0-9_./?=&-]+',css))<=urls


def test_actual_release_tree_sign_and_export(tmp_path):
    # The release bytes, not a toy fixture, must match the server identity.
    manifest=signer.manifest_for(ROOT)
    assert manifest==bundle()[0]
    key=Ed25519PrivateKey.generate()
    pin=signer.fingerprint(key.public_key());identity=manifest['bundle_id']
    destination=export(ROOT,signer.sign(identity,key),key.public_key(),pin,identity,tmp_path/'release-shell')
    assert {p.name for p in destination.iterdir()}=={'manifest.kot','worker.js','assets'}
    assert len(list((destination/'assets').iterdir()))==len(manifest['assets'])
    for item in manifest['assets']:
        data=(destination/'assets'/signer.digest(item['url'].encode('ascii'))).read_bytes()
        assert len(data)==item['bytes'] and signer.digest(data)==item['sha256']
    assert signer.digest((destination/'worker.js').read_bytes())==manifest['worker_sha256']
