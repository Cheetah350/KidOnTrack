"""Real Chromium release suite and targeted WebKit web/PWA qualification."""

import argparse
import base64
from contextlib import contextmanager, nullcontext
import json
import os
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from tests.browser_wait import wait_for_predicate
from tests.browser_fault import FaultControl, hosted_runner
from tests.browser_origin import LoopbackOrigin, UVICORN_FIXTURE_ARGS
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, EncodedStreamObject, NameObject, NumberObject

from kidontrack import db
from kidontrack.app import PAIRED_EXP
from kidontrack.web_bundle import bundle

ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = ('fr', 'nl', 'en', 'de')
SCREENS = os.getenv('SCREEN_DIR')


@contextmanager
def webkit_trust(data):
    # Only a disposable Linux GitHub-hosted runner may install this temporary,
    # name-constrained, loopback-only synthetic trust anchor.
    if (os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('RUNNER_OS') != 'Linux'
            or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted'
            or not data.resolve().is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve())):
        raise RuntimeError('Disposable hosted runner required for WebKit HTTPS fixture')
    from windows.local_tls import generate
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    origin = f'https://127.0.0.1:{port}'
    identity = generate(data / 'issuer', origin, '127.0.0.1')
    certificate = x509.load_der_x509_certificate(Path(identity['trust']).read_bytes())
    pem = certificate.public_bytes(serialization.Encoding.PEM)
    source = data / 'synthetic-ca.crt'
    source.write_bytes(pem)
    target = Path('/usr/local/share/ca-certificates') / ('kot-webkit-' + identity['sha256'] + '.crt')
    if target.exists():
        raise RuntimeError('Unexpected prior fixture trust')
    previous_node_ca = os.environ.get('NODE_EXTRA_CA_CERTS')
    try:
        subprocess.run(['sudo', 'install', '-m', '0644', str(source), str(target)], check=True, timeout=15)
        subprocess.run(['sudo', 'update-ca-certificates'], check=True, timeout=60)
        # Playwright's Node APIRequestContext has its own trust store.
        # Add only the public ephemeral CA before the driver starts.
        os.environ['NODE_EXTRA_CA_CERTS'] = str(source)
        yield {**identity, 'port': port, 'context': ssl.create_default_context(cadata=pem.decode('ascii'))}
    finally:
        if previous_node_ca is None:
            os.environ.pop('NODE_EXTRA_CA_CERTS', None)
        else:
            os.environ['NODE_EXTRA_CA_CERTS'] = previous_node_ca
        subprocess.run(['sudo', 'rm', '-f', '--', str(target)], check=True, timeout=15)
        subprocess.run(['sudo', 'update-ca-certificates', '--fresh'], check=True, timeout=60)
        assert not target.exists(), 'Fixture CA cleanup failed'


def start_server(data, *, tls=None, inject_fault=False, secure_local=False):
    if tls:
        port = tls['port']
        url = tls['origin']
        env = dict(os.environ, MYROUTINE_DATA=str(data), MYROUTINE_SECURE_COOKIE='true', MYROUTINE_ORIGIN=url)
        env['KOT_BROWSER_FAULT_ROOT'] = str(data)
        app_args = ['tests.browser_fault:create_app', '--factory']
        ssl_args = ['--ssl-certfile', tls['certificate'], '--ssl-keyfile', tls['key'],
                    *UVICORN_FIXTURE_ARGS]
    else:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        url = f'http://localhost:{port}' if secure_local else f'http://127.0.0.1:{port}'
        env = dict(os.environ, MYROUTINE_DATA=str(data), MYROUTINE_SECURE_COOKIE='true' if secure_local else 'false', MYROUTINE_ORIGIN=url)
        app_args = ['kidontrack.app:app']
        ssl_args = []
        if inject_fault:
            env['KOT_BROWSER_FAULT_ROOT'] = str(data)
            app_args = ['tests.browser_fault:create_app', '--factory']
            ssl_args = list(UVICORN_FIXTURE_ARGS)
    process = subprocess.Popen(
        [sys.executable, '-m', 'uvicorn', *app_args, '--host', '127.0.0.1',
         '--port', str(port), '--no-access-log', *ssl_args], env=env, cwd=ROOT, stdout=subprocess.DEVNULL,
    )
    try:
        for _ in range(100):
            try:
                with urllib.request.urlopen(url + '/api/health', timeout=0.5, context=tls['context'] if tls else None) as response:
                    assert json.load(response)['status'] == 'ok'
                return process, url
            except OSError:
                if process.poll() is not None:
                    break
                time.sleep(0.1)
        raise RuntimeError('Synthetic browser release server did not start')
    except BaseException:
        process.terminate()
        process.wait(timeout=10)
        raise


def seed_accounts(data, *, seed_session=True):
    db.DB = data / 'myroutine.sqlite3'
    db.init()
    token = secrets.token_urlsafe(32)
    with db.tx(True) as connection:
        connection.execute("""INSERT INTO users(username,name,role,password_hash,created_at)
            VALUES('release-parent','Camille','parent',?,?)""",
            (db.hash_password('parent-browser-fixture'), db.now()))
        uid = connection.execute("""INSERT INTO users(username,name,role,password_hash,created_at,password_login)
            VALUES('release-alex','Alex','child',?,?,0)""",
            (db.hash_password(secrets.token_urlsafe(32)), db.now())).lastrowid
        if seed_session:
            connection.execute("""INSERT INTO sessions(token_hash,user_id,expires_at,device_id,device_name,created_at,paired)
                VALUES(?,?,?,?,?,?,1)""", (db.digest(token), uid, PAIRED_EXP, 'release-browser', 'Fixture', db.now()))
    return uid, token


def api(page, method, path, body=None):
    response = page.request.fetch(path, method=method, data=body, headers={'X-KidOnTrack': '1'})
    assert response.ok, (path, response.status, response.text())
    return response.json()


def catalog(lang):
    return json.loads((ROOT / 'kidontrack/static/locales' / f'{lang}.json').read_text())


def dashboard(page, locale, child=False):
    heading = f'{locale["Bonjour"]} Alex' if child else locale['Tableau de bord']
    expect(page.get_by_role('heading', name=heading, exact=True)).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')


def settled_dashboard(page, locale, child=False):
    dashboard(page, locale, child)
    wait_for_predicate(page, "!!me && !busy && !pendingRender && !authenticating")


def reload_preference(page, lang, child=False):
    # WebKit can report aborted same-origin loads as access-control errors
    # during document replacement (Playwright #43120). Do not start a second
    # navigation while the first document is still loading its dictionaries.
    current = page.locator('html').get_attribute('lang')
    settled_dashboard(page, catalog(current), child)
    api(page, 'PUT', '/api/preferences', {'language': lang})
    navigation = page.reload()
    assert navigation is not None and navigation.status == 200
    settled_dashboard(page, catalog(lang), child)
    assert page.locator('html').get_attribute('lang') == lang


def attest_shell_json(page, lang):
    # Verify the actual response bytes, not just a translated heading or a
    # fallback dictionary. Expected hashes come from the candidate sources.
    paths = {'/static/locales/manifest.json', '/static/locales/en.json',
             f'/static/locales/{lang}.json'}
    manifest, _ = bundle()
    entries = [entry for entry in manifest['assets']
               if entry['url'] in paths or entry['url'].startswith('/static/catalog.json?')]
    assert len(entries) == len(paths) + 1, 'Missing candidate JSON asset'
    actual = page.evaluate("""async entries => {
        const result = [];
        for (const entry of entries) {
            const response = await fetch(entry.url, {cache:'no-store'});
            if (!response.ok || response.redirected) throw Error('Shell JSON unavailable: '+entry.url);
            const bytes = await response.arrayBuffer();
            const hash = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),
                b=>b.toString(16).padStart(2,'0')).join('');
            result.push({url:entry.url,bytes:bytes.byteLength,sha256:hash});
        }
        return result;
    }""", entries)
    assert actual == entries, 'Shell JSON differs from the candidate manifest'
    assert page.evaluate('catalog.tasks.some(t=>t.key === "dishwasher")'), 'Catalog not loaded'
    assert page.evaluate('tr("Connexion")') == catalog(lang)['Connexion'], 'Incorrect active dictionary'


def screenshot(page, name):
    if SCREENS:
        directory = Path(SCREENS)
        directory.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=directory / f'{name}.png', full_page=True)


def scan_fixture(jpeg):
    import io

    writer = PdfWriter()
    page = writer.add_blank_page(1200, 260)
    image = EncodedStreamObject()
    image._data = jpeg
    image.update({
        NameObject('/Type'): NameObject('/XObject'), NameObject('/Subtype'): NameObject('/Image'),
        NameObject('/Width'): NumberObject(1200), NameObject('/Height'): NumberObject(260),
        NameObject('/ColorSpace'): NameObject('/DeviceRGB'), NameObject('/BitsPerComponent'): NumberObject(8),
        NameObject('/Filter'): NameObject('/DCTDecode'),
    })
    page[NameObject('/Resources')] = DictionaryObject({
        NameObject('/XObject'): DictionaryObject({NameObject('/Scan'): writer._add_object(image)}),
    })
    content = DecodedStreamObject()
    content.set_data(b'q 1200 0 0 260 0 0 cm /Scan Do Q')
    page[NameObject('/Contents')] = writer._add_object(content)
    result = io.BytesIO()
    writer.write(result)
    return result.getvalue()


def offline_identity(page):
    return page.evaluate("""() => ({
        generation: localStorage.getItem('kot-offline-generation'),
        user: OfflineWindow.get()?.user?.id,
        role: OfflineWindow.get()?.user?.role,
        language: document.documentElement.lang
    })""")


def attest_offline(page, origin, identity):
    # The origin must be genuinely unreachable, not just reported offline
    # by navigator.onLine. Never inject a shell or reconstruct its storage.
    origin.assert_stopped()
    wait_for_predicate(page, 'navigator.serviceWorker.controller !== null')
    assert page.evaluate('navigator.onLine'), 'Fixture must retain network connectivity'
    assert page.evaluate("""async () => {
        try {
            await fetch('/api/health', {cache:'no-store'});
            return false;
        } catch { return true; }
    }"""), 'Origin unexpectedly responded to a fresh network request'
    assert identity['generation'] and identity['user'], 'Missing original local identity'
    assert offline_identity(page) == identity, 'Offline identity, generation or language changed'
    attest_shell_json(page, identity['language'])


def run(browser, url, uid, token, *, webkit=False, fault=None, origin=None):
    if webkit != (origin is not None) or (webkit and fault is None):
        raise RuntimeError('WebKit requires the real HTTPS fault and origin fixtures')
    parent_context = browser.new_context(base_url=url, locale='fr-BE', viewport={'width': 1280, 'height': 900})
    parent = parent_context.new_page()
    alex_context = browser.new_context(base_url=url, locale='fr-BE', viewport={'width': 390, 'height': 844})
    alex = alex_context.new_page()
    errors = []
    external = []
    stage = 'parent login and administration'

    def record_error(role, error):
        # Preserve every error; attribute it to a stage without logging URLs
        # containing invitation codes or other credentials.
        errors.append((stage, role, str(error)) if webkit else str(error))

    for page, role in ((parent, 'parent'), (alex, 'child')):
        page.on('pageerror', lambda error, role=role: record_error(role, error))
        page.on('request', lambda request: external.append(request.url)
                if request.url.startswith(('http:', 'https:')) and not request.url.startswith(url + '/') else None)

    parent.goto('/')
    french = catalog('fr')
    parent.get_by_label(french['Identifiant']).fill('release-parent')
    parent.get_by_label(french['Mot de passe']).fill('parent-browser-fixture')
    parent.get_by_role('button', name=french['Se connecter']).click()
    dashboard(parent, french)
    # A running Wi-Fi connection is not proof that the family server is up.
    # No administrative request, queue or draft may be created while unavailable.
    parent.locator('#nav a[href="#routines"]').click()
    parent.locator('[data-action="edit-routine"][data-id=""]').click()
    form = parent.locator('#editor')
    save = form.locator('button[type="submit"]')
    expect(save).to_be_enabled()
    writes = []
    parent.on('request', lambda request: writes.append(request.url)
              if request.method == 'POST' and request.url.endswith('/api/routines') else None)
    # Hosted Chromium and WebKit use a real server 503 and server-side receipts.
    # Route interception can miss worker-owned requests, and a probe started
    # before the outage may still be in flight. Retain the local abort scenario.
    baseline_writes = fault.write_count() if fault else None
    aborted = []
    def abort_probe(route):
        aborted.append(True)
        route.abort('failed')
    if not fault:
        parent.route('**/api/me', abort_probe)
    try:
        with (fault.outage() if fault else nullcontext()):
            if fault:
                assert parent.evaluate('navigator.onLine'), 'Fixture must retain network connectivity'
                # An existing successful probe can be in flight when the
                # outage begins; require a fresh failed network observation.
                wait_for_predicate(parent, 'async()=>!(await AdminConnection.probe())', timeout_ms=15000)
                assert fault.observed.exists(), 'No real server probe encountered the outage'
            else:
                wait_for_predicate(parent, 'async()=>!(await AdminConnection.probe())', timeout_ms=15000)
                assert aborted, 'No intercepted probe encountered the outage'
            expect(save).to_be_disabled()
            expect(parent.locator('#admin-server-status')).to_be_visible()
            form.locator('#f-name').fill('Offline admin fixture')
            form.evaluate("(form) => form.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}))")
            assert not writes
            if fault:
                assert fault.write_count() == baseline_writes, 'Unexpected administrative request'
            assert not any(row['name'] == 'Offline admin fixture' for row in api(parent, 'GET', '/api/routines'))
    finally:
        if not fault:
            parent.unroute('**/api/me')
    wait_for_predicate(parent, 'AdminConnection.probe()', timeout_ms=15000)
    expect(save).to_be_enabled()
    expect(form.locator('#f-name')).to_have_value('Offline admin fixture')
    assert not writes
    save.click()
    expect(form).not_to_be_visible()
    assert len(writes) == 1
    if fault:
        assert fault.write_count() == baseline_writes + 1, 'Expected exactly one explicit save'
        engine = 'WebKit HTTPS' if webkit else 'Chromium HTTP loopback'
        print(f'{engine} outage and exact administrative request count PASS', flush=True)
    assert any(row['name'] == 'Offline admin fixture' for row in api(parent, 'GET', '/api/routines'))
    # Cancel an unsaved form. A new form must not restore its contents.
    parent.locator('[data-action="edit-routine"][data-id=""]').click()
    form.locator('#f-name').fill('Unsaved transient input')
    form.locator('#cancel').click()
    parent.locator('[data-action="edit-routine"][data-id=""]').click()
    expect(form.locator('#f-name')).to_have_value('')
    form.locator('#cancel').click()
    parent.locator('#nav a[href="#today"]').click()
    dashboard(parent, french)
    print('Browser admin connectivity PASS: disabled save, no replay, explicit save after reconnect')
    wait_for_predicate(parent, "OfflineWindow.get()?.user?.role === 'parent'")
    wait_for_predicate(parent, 'navigator.serviceWorker.controller !== null')
    stage = 'parent offline and reconnect'
    if origin:
        settled_dashboard(parent, french)
        # Playwright issue #42775: setOffline(true) can abort a WebKit
        # navigation even when its service worker could serve it locally.
        # Stop the real origin instead, retaining TLS, URL and database.
        parent_identity = offline_identity(parent)
        origin.stop()
        print('WebKit parent origin stopped; TCP refusal attested', flush=True)
    else:
        parent.context.set_offline(True)
    navigation = parent.reload()
    if origin:
        assert navigation is not None and navigation.status == 200
    expect(parent.get_by_role('heading', name=french['offline'], exact=True)).to_be_visible()
    if origin:
        attest_offline(parent, origin, parent_identity)
        print('WebKit parent offline reload and unchanged local identity PASS', flush=True)
    parent.locator('#nav a[href="#routines"]').click()
    parent.locator('[data-action="edit-routine"][data-id=""]').click()
    expect(parent.locator('#editor button[type="submit"]')).to_be_disabled()
    if origin:
        # D05: an unsaved offline administrative edit must not survive the
        # destruction of its renderer, even with the same cached profile.
        form.locator('#f-name').fill('D05 unsaved offline draft')
        expect(form.locator('#f-name')).to_have_value('D05 unsaved offline draft')
        parent.close()
        parent = parent_context.new_page()
        parent.on('pageerror', lambda error: record_error('parent reopened', error))
        parent.on('request', lambda request: external.append(request.url)
                  if request.url.startswith(('http:', 'https:')) and not request.url.startswith(url + '/') else None)
        navigation = parent.goto('/')
        assert navigation is not None and navigation.status == 200
        expect(parent.get_by_role('heading', name=french['offline'], exact=True)).to_be_visible()
        attest_offline(parent, origin, parent_identity)
        parent.locator('#nav a[href="#routines"]').click()
        parent.locator('[data-action="edit-routine"][data-id=""]').click()
        expect(parent.locator('#editor #f-name')).to_have_value('')
        expect(parent.locator('#editor button[type="submit"]')).to_be_disabled()
        assert fault.write_count() == baseline_writes + 1
        print('WebKit D05 parent draft absent after offline renderer restart PASS', flush=True)
    parent.locator('#cancel').click()
    if origin:
        origin.assert_stopped()
        origin.start()
        # A server restart does not generate a Wi-Fi event. Require the real
        # periodic parent connection probe to restore online availability.
        wait_for_predicate(parent, '!offlineMode && AdminConnection.current()', timeout_ms=45000)
        assert fault.write_count() == baseline_writes + 1
        print('WebKit parent automatic recovery after origin restart PASS', flush=True)
    else:
        parent.context.set_offline(False)
    parent.locator('#nav a[href="#today"]').click()
    dashboard(parent,french)
    child_device = 'release-browser'
    stage = 'child invitation and fixture preparation'
    if webkit:
        # A fresh browser context must redeem an actual one-use invitation.
        # Do not inject a cookie or print the synthetic token.
        invitation = api(parent, 'POST', '/api/pairing', {'user_id': uid})
        alex.goto('/')
        alex.locator('#pair-open').click()
        expect(alex.locator('#pair-form')).to_be_visible()
        alex.locator('#pair-token').fill(invitation['token'])
        assert alex.locator('#pair-token').input_value() == invitation['token'], 'Invitation input differs'
        alex.locator('#pair-form button').click()
        wait_for_predicate(alex, f'me?.id === {int(uid)} && paired === true')
        child_lang = api(alex, 'GET', '/api/me')['user']['language']
        settled_dashboard(alex, catalog(child_lang), child=True)
        devices = [d for d in api(parent, 'GET', '/api/devices') if d['user_id'] == uid and d['paired']]
        assert len(devices) == 1, 'Expected exactly one associated child device'
        child_device = devices[0]['device_id']
        print('WebKit real invitation association PASS')
    else:
        alex.context.add_cookies([{'name': 'myroutine_session', 'value': token, 'url': url, 'httpOnly': True}])
    today = api(parent, 'GET', '/api/me')['today']
    tomorrow = str(date.fromisoformat(today) + timedelta(days=1))
    routines = api(parent, 'GET', '/api/routines')
    api(parent, 'POST', '/api/tasks', {
        'routine_id': routines[0]['id'], 'title': 'Vider le lave-vaisselle',
        'catalog_key': 'dishwasher', 'start_date': today, 'user_ids': [uid],
    })
    api(parent, 'POST', '/api/planner/series', {
        'child_id': uid, 'kind': 'activity', 'title': 'Departure fixture', 'repeat': {'start': today},
        'start_time': '18:00', 'end_time': '19:00', 'end_day_offset': 0, 'travel': 20, 'preparation': 10,
    })
    algebra = api(parent, 'POST', '/api/planner/series', {
        'child_id': uid, 'kind': 'school', 'title': 'Algebra', 'repeat': {'start': tomorrow},
        'start_time': '09:00', 'end_time': '10:00', 'end_day_offset': 0, 'material': ['Calculator'],
    })
    later = str(date.fromisoformat(today) + timedelta(days=4))
    api(parent, 'POST', '/api/planner/series', {
        'child_id': uid, 'kind': 'activity', 'title': 'Swimming fixture', 'repeat': {'start': later},
        'start_time': '15:00', 'end_time': '16:00', 'end_day_offset': 0, 'material': ['Swim bag'],
    })
    api(parent, 'POST', '/api/rewards', {
        'child_id': uid, 'title': 'My milestone', 'reward': 'Choose a story', 'target': 1, 'start_day': today,
    })
    api(alex, 'PUT', '/api/family/options', {'offline': True, 'offline_days': 7})

    models = json.loads((ROOT / 'kidontrack/static/catalog.json').read_text())
    labels = next(item['labels'] for item in models['tasks'] if item['key'] == 'dishwasher')
    for lang in LANGUAGES:
        locale = catalog(lang)
        for page, role in ((parent, 'parent'), (alex, 'child')):
            stage = f'{role} locale {lang}'
            if webkit:
                reload_preference(page, lang, child=role == 'child')
            else:
                api(page, 'PUT', '/api/preferences', {'language': lang})
                page.goto('/#today')
                page.reload()
                dashboard(page, locale, role == 'child')
            expect(page.get_by_role('heading', name=labels[lang], exact=True)).to_be_visible()
            expect(page.get_by_role('heading', name={'fr':'Matin','nl':'Ochtend','en':'Morning','de':'Morgen'}[lang], exact=True)).to_be_visible()
            assert page.locator('html').get_attribute('lang') == lang
            screenshot(page, f'{role}-{lang}')
    print('Browser locales PASS (FR / NL / EN / DE, desktop parent and mobile child)')

    english = catalog('en')
    for page, role in ((parent, 'parent'), (alex, 'child')):
        stage = f'{role} final English reload'
        if webkit:
            reload_preference(page, 'en', child=role == 'child')
        else:
            api(page, 'PUT', '/api/preferences', {'language': 'en'})
            page.reload()
    dashboard(alex, english, child=True)
    stage = 'child offline and reconnect'
    wait_for_predicate(alex, 'navigator.serviceWorker.controller !== null')
    wait_for_predicate(alex, "OfflineWindow.get()?.window?.events?.some(e=>e.material.some(m=>m.name==='Calculator'))")
    assert alex.evaluate("localStorage.getItem('kot-offline-v2')") is None
    wait_for_predicate(alex, "OfflineWindow.get()?.window?.tasks?.length > 0")
    if origin:
        child_identity = offline_identity(alex)
        origin.stop()
        print('WebKit child origin stopped; TCP refusal attested', flush=True)
    else:
        alex.context.set_offline(True)
    navigation = alex.reload()
    if origin:
        assert navigation is not None and navigation.status == 200
    expect(alex.get_by_role('heading', name=english['offline'], exact=True)).to_be_visible()
    if origin:
        attest_offline(alex, origin, child_identity)
        print('WebKit child offline reload and unchanged local identity PASS', flush=True)
    expect(alex.get_by_text('Algebra', exact=True)).to_be_visible()
    # After today's departure, tomorrow's Calculator also appears inside
    # the collapsed bag. Only the day selector controls the agenda checklist.
    agenda_items = alex.get_by_role('listitem').filter(has=alex.locator('[data-off-pack]'))
    calculator = agenda_items.get_by_role('checkbox', name='Calculator', exact=True)
    expect(calculator).to_be_visible()
    expect(calculator).to_be_enabled()
    alex.locator('#off-day').select_option(later)
    expect(alex.get_by_text('Swimming fixture', exact=True)).to_be_visible()
    expect(calculator).to_have_count(0)
    swim_bag = agenda_items.get_by_role('checkbox', name='Swim bag', exact=True)
    expect(swim_bag).to_be_visible()
    expect(swim_bag).to_be_disabled()
    screenshot(alex, 'child-offline-later')
    alex.locator('#off-day').select_option(tomorrow)
    expect(calculator).to_be_visible()
    expect(swim_bag).to_have_count(0)
    ready=alex.locator('label').filter(has_text='Departure fixture').locator('[data-off-ready]').first
    expect(ready).to_be_enabled()
    ready.check()
    wait_for_predicate(alex, "OfflineWindow.get()?.queue.some(x=>x.ready_anchor==='preparation')")
    navigation = alex.reload()
    if origin:
        assert navigation is not None and navigation.status == 200
    expect(ready).to_be_checked()
    if origin:
        attest_offline(alex, origin, child_identity)
    ready.uncheck()
    wait_for_predicate(alex, "OfflineWindow.get()?.queue.length === 0")
    checkbox=alex.get_by_role('checkbox', name=english['routine_morning']+' '+labels['en'], exact=True)
    checkbox.check()
    wait_for_predicate(alex, 'OfflineWindow.get()?.queue.length === 1')
    checkbox.uncheck()
    wait_for_predicate(alex, 'OfflineWindow.get()?.queue.length === 0')
    navigation = alex.reload()
    if origin:
        assert navigation is not None and navigation.status == 200
    expect(checkbox).not_to_be_checked()
    if origin:
        attest_offline(alex, origin, child_identity)
    checkbox.check()
    wait_for_predicate(alex, 'OfflineWindow.get()?.queue.length === 1')
    screenshot(alex, 'child-offline')
    alex.locator('#off-clear').click()
    expect(alex.locator('#action-cancel')).to_be_focused()
    expect(alex.locator('#action-accept')).to_be_enabled()
    alex.locator('#action-cancel').click()
    expect(checkbox).to_be_checked()
    # Fresh renderer/document, not merely reload. The same browser profile is
    # kept offline while the only child window closes; preserve the exact queue.
    pending = alex.evaluate("OfflineWindow.get().queue.map(x=>x.id)")
    assert len(pending)==1
    alex.close()
    alex = alex_context.new_page()
    alex.on('pageerror', lambda error: record_error('child reopened', error))
    alex.on('request', lambda request: external.append(request.url)
            if request.url.startswith(('http:', 'https:')) and not request.url.startswith(url + '/') else None)
    navigation = alex.goto('/')
    if origin:
        assert navigation is not None and navigation.status == 200
    expect(alex.get_by_role('heading', name=english['offline'], exact=True)).to_be_visible()
    if origin:
        attest_offline(alex, origin, child_identity)
    wait_for_predicate(alex, "OfflineWindow.get()?.queue.length === 1")
    assert alex.evaluate("OfflineWindow.get().queue.map(x=>x.id)") == pending
    expect(alex.get_by_role('checkbox', name=english['routine_morning']+' '+labels['en'], exact=True)).to_be_checked()
    if origin:
        origin.assert_stopped()
        print('WebKit child fresh offline document and exact pending operation PASS', flush=True)
        origin.start()
        # No manual reload or injected online event: the application's
        # 30-second periodic probe must recover from the absent server.
        expect(alex.get_by_role('heading', name=f'{english["Bonjour"]} Alex', exact=True)).to_be_visible(timeout=45000)
    else:
        alex.context.set_offline(False)
    dashboard(alex, english, child=True)
    expect(alex.get_by_role('button', name=f'{english["Annuler"]} : {labels["en"]}')).to_be_visible()
    if origin:
        wait_for_predicate(alex, 'OfflineWindow.get()?.queue.length === 0', timeout_ms=30000)
        with db.tx() as connection:
            count = connection.execute('SELECT COUNT(*) FROM sync_ops WHERE user_id=? AND op_id=?',
                                       (uid, 'v1:' + pending[0])).fetchone()[0]
            assert count == 1, 'Expected exactly one server replay receipt'
        wait_for_predicate(parent, '!offlineMode && AdminConnection.current()', timeout_ms=45000)
        print('WebKit automatic reconnection and exact server replay receipt PASS', flush=True)
    stage = 'rewards'
    alex.locator('#nav a[href="#extended"]').click()
    alex.get_by_role('button', name=english['rewards'], exact=True).click()
    expect(alex.get_by_role('heading', name='My milestone', exact=True)).to_be_visible()
    alex.get_by_role('button',name=english['reward_request'],exact=True).click()
    expect(alex.locator('#action-cancel')).to_be_focused()
    alex.locator('#action-accept').click()
    expect(alex.get_by_text(english['reward_requested'],exact=False)).to_be_visible()
    screenshot(alex,'child-reward')
    parent.get_by_role('link',name=english['family_tools'],exact=True).click()
    parent.get_by_role('button',name=english['rewards'],exact=True).click()
    expect(parent.get_by_role('heading',name='My milestone',exact=True)).to_be_visible()
    parent.get_by_role('button',name=english['reward_grant'],exact=True).click()
    expect(parent.locator('#action-cancel')).to_be_focused()
    parent.locator('#action-accept').click()
    expect(parent.get_by_text(english['reward_granted'],exact=True)).to_be_visible()
    screenshot(parent,'parent-reward')
    print('Browser rewards PASS (request, grant, private progress)')
    stage = 'revocation'
    if webkit:
        # D05: prepare a new real child intention while the origin is stopped.
        # Keep the existing browser profile; never inject or erase its cache.
        private_title = 'D05 private child task'
        task = api(parent, 'POST', '/api/tasks', {
            'routine_id': routines[0]['id'], 'title': private_title,
            'start_date': today, 'user_ids': [uid], 'recurrence': 'once',
        })
        peer = api(parent, 'POST', '/api/users', {
            'username': 'release-casey', 'name': 'Casey', 'password': 'synthetic-child-fixture',
        })['id']
        alex.locator('#nav a[href="#today"]').click()
        settled_dashboard(alex, english, child=True)
        wait_for_predicate(alex, "OfflineWindow.get()?.window.tasks.some(t=>t.title==='D05 private child task')",
                           timeout_ms=45000)
        child_identity = offline_identity(alex)
        origin.stop()
        navigation = alex.reload()
        assert navigation is not None and navigation.status == 200
        expect(alex.get_by_role('heading', name=english['offline'], exact=True)).to_be_visible()
        attest_offline(alex, origin, child_identity)
        alex.get_by_role('checkbox', name=english['routine_morning']+' '+private_title, exact=True).check()
        wait_for_predicate(alex, 'OfflineWindow.get()?.queue.length === 1')
        pending_id = alex.evaluate('OfflineWindow.get().queue[0].id')
        alex.close()
        # Prevent any background request before the real server revocation.
        alex_context.set_offline(True)
        origin.start()
        api(parent, 'DELETE', '/api/devices/' + child_device)
        alex_context.set_offline(False)

        def reopen_child():
            page = alex_context.new_page()
            page.on('pageerror', lambda error: record_error('child D05 reopened', error))
            page.on('request', lambda request: external.append(request.url)
                    if request.url.startswith(('http:', 'https:')) and not request.url.startswith(url + '/') else None)
            return page

        alex = reopen_child()
        with alex.expect_response(lambda response: response.url == url+'/api/me' and response.status == 401):
            alex.goto('/')
        expect(alex.get_by_role('heading', name=english['Connexion'], exact=True)).to_be_visible()
        wait_for_predicate(alex, 'OfflineWindow.isLocked() && OfflineWindow.get() === null')
        locked_generation = alex.evaluate('OfflineWindow.captureGeneration()')
        assert locked_generation.startswith('revoked:')
        assert alex.evaluate("localStorage.getItem('kot-offline-v2')") is None
        origin.stop()
        alex.close()
        alex = reopen_child()
        navigation = alex.goto('/')
        assert navigation is not None and navigation.status == 200
        expect(alex.get_by_role('heading', name=english['Connexion'], exact=True)).to_be_visible()
        assert alex.evaluate('OfflineWindow.isLocked() && OfflineWindow.get() === null && OfflineParent.get() === null')
        assert alex.evaluate('OfflineWindow.captureGeneration()') == locked_generation
        assert alex.evaluate('OfflineWindow.recoveryOwner()') == {'id': uid, 'role': 'child'}
        expect(alex.locator('#header')).to_be_hidden()
        expect(alex.get_by_text(private_title, exact=True)).to_have_count(0)
        expect(alex.get_by_text('Departure fixture', exact=True)).to_have_count(0)
        # Inspect only the pending operation ID, not private snapshot contents.
        assert alex.evaluate("""async () => {
            const database = await new Promise((resolve,reject)=>{
                const request=indexedDB.open('kot-offline-window-v1',1);
                request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error);
            });
            try {
                return await new Promise((resolve,reject)=>{
                    const request=database.transaction('state','readonly').objectStore('state').get('current');
                    request.onsuccess=()=>resolve(request.result.queue.map(op=>op.id));
                    request.onerror=()=>reject(request.error);
                });
            } finally {database.close();}
        }""") == [pending_id]
        origin.assert_stopped()
        attest_shell_json(alex, 'en')
        print('WebKit D05 revoked profile remains locked after offline renderer restart PASS', flush=True)
        origin.start()

        def submit_invitation(user_id):
            invitation = api(parent, 'POST', '/api/pairing', {'user_id': user_id})
            if not alex.locator('#pair-form').is_visible():
                alex.locator('#pair-open').click()
            alex.locator('#pair-token').fill(invitation['token'])
            alex.locator('#pair-form button').click()

        submit_invitation(peer)
        wait_for_predicate(alex, "!!document.querySelector('#pair-error')?.textContent && !authenticating")
        assert alex.evaluate('OfflineWindow.isLocked() && OfflineWindow.get() === null')
        assert alex.evaluate('OfflineWindow.captureGeneration()') == locked_generation
        submit_invitation(uid)
        wait_for_predicate(alex, f'me?.id === {int(uid)} && paired === true && !authenticating')
        settled_dashboard(alex, english, child=True)
        wait_for_predicate(alex, "OfflineWindow.get()?.conflicts.some(op=>op.id==="+json.dumps(pending_id)+" && !Object.hasOwn(op,'grant'))")
        assert alex.evaluate('!OfflineWindow.isLocked() && OfflineWindow.get().queue.length === 0')
        with db.tx() as connection:
            assert not connection.execute('SELECT 1 FROM sync_ops WHERE user_id=? AND op_id=?',
                                          (uid, 'v1:' + pending_id)).fetchone()
            assert not connection.execute('SELECT 1 FROM occurrences WHERE task_id=? AND completed_at IS NOT NULL',
                                          (task['id'],)).fetchone()
            assert not connection.execute('SELECT 1 FROM sessions WHERE user_id=?',(peer,)).fetchone()
        print('WebKit D05 wrong account refused; same-account intent retained without old replay rights PASS', flush=True)
    else:
        api(parent, 'DELETE', '/api/devices/' + child_device)
        alex.reload()
        expect(alex.get_by_role('heading', name=english['Connexion'], exact=True)).to_be_visible()
        assert alex.evaluate("localStorage.getItem('kot-offline-v2')") is None
    print('Browser offline PASS (agenda, equipment, queued completion, reconnection, revocation lock)')

    if webkit:
        assert not errors, errors
        assert not external, external
        print('WebKit web/PWA qualification PASS (loopback browser, not physical Safari)')
        return

    parent.get_by_role('link', name=english['Agenda'], exact=True).click()
    parent.get_by_role('button', name=english['calendar_year'], exact=True).click()
    expect(parent.locator('[data-calendar-month]')).to_have_count(12)
    parent.locator(f'[data-calendar-month="{tomorrow[:7]}-01"]').click()
    expect(parent.locator(f'[data-calendar-day="{tomorrow}"]')).to_be_visible()
    screenshot(parent, 'parent-calendar')
    parent.locator(f'[data-calendar-day="{tomorrow}"]').click()
    expect(parent.get_by_role('heading', name='Algebra', exact=True)).to_be_visible()
    print('Browser calendar PASS (year grid, month grid and event day)')
    # Exercise the actual occurrence editor, cancellation, and recovery from the series list.
    parent.locator(f'[data-occ-edit="{algebra["id"]}"][data-occ-day="{tomorrow}"]').click()
    expect(parent.locator('#editor')).to_be_visible()
    parent.locator('#f-title').fill('Algebra exception')
    parent.locator('#f-start_time').fill('09:30')
    parent.locator('#f-end_time').fill('10:30')
    parent.locator('#editor button[type=submit]').click()
    expect(parent.get_by_role('heading',name='Algebra exception',exact=True)).to_be_visible()
    screenshot(parent,'parent-occurrence-edited')
    parent.locator(f'[data-occ-text="{algebra["id"]}"][data-occ-day="{tomorrow}"]').click()
    expect(parent.locator('#f-variant_text')).to_be_visible()
    parent.locator('#f-variant_language').select_option('en')
    parent.locator('#f-variant_text').fill('Algebra translated exception')
    parent.locator('#editor button[type=submit]').click()
    expect(parent.get_by_role('heading',name='Algebra translated exception',exact=True)).to_be_visible()
    parent.locator(f'[data-occ-cancel="{algebra["id"]}"][data-occ-day="{tomorrow}"]').click()
    expect(parent.locator('#action-cancel')).to_be_focused()
    parent.locator('#action-accept').click()
    expect(parent.get_by_role('heading',name='Algebra translated exception',exact=True)).to_have_count(0)
    expect(parent.get_by_role('heading',name='Algebra exception',exact=True)).to_have_count(0)
    parent.locator(f'[data-occ-exceptions="{algebra["id"]}"]').click()
    expect(parent.locator('#f-occ_restore')).to_be_visible()
    parent.locator('#editor button[type=submit]').click()
    expect(parent.locator('#action-cancel')).to_be_focused()
    parent.locator('#action-accept').click()
    expect(parent.get_by_role('heading',name='Algebra',exact=True)).to_be_visible()
    print('Browser occurrence exceptions PASS (edit, cancel, restore)')
    parent.locator(f'[data-series-history="{algebra["id"]}"]').click()
    expect(parent.locator('#series-snapshot')).to_contain_text('Algebra')
    expect(parent.locator('#f-history_revision option')).not_to_have_count(1)
    text_revision=parent.locator('#f-history_revision option').filter(has_text=english['task_text_variants'])
    expect(text_revision).to_have_count(1)
    parent.locator('#f-history_revision').select_option(text_revision.get_attribute('value'))
    expect(parent.locator('#series-snapshot')).to_contain_text('Algebra translated exception (Algebra exception)')
    screenshot(parent,'parent-series-history')
    parent.locator('#cancel').click()
    print('Browser series history PASS (reconstructed revisions)')
    # D31-02: many presentation checkpoints share a series ID; the UI must
    # reach older checkpoints without replacing the cursor with that ID.
    text_path=f'/api/family/free-text/event/{algebra["id"]}'
    history_path=f'/api/family/series-history/{algebra["id"]}?presentation=true'
    oldest=None
    for n in range(102):
        previous=api(parent,'GET',text_path)
        api(parent,'PUT',text_path+'/en',{'revision':previous['revision'],'text':f'Algebra history {n:03d}'})
        if oldest is None:oldest=api(parent,'GET',history_path)[0]['presentation_revision']
    parent.locator(f'[data-series-history="{algebra["id"]}"]').click()
    expect(parent.locator('#f-history_revision option')).to_have_count(100)
    expect(parent.locator('#series-snapshot')).to_contain_text('Algebra history 101')
    parent.locator('#series-next').click()
    expect(parent.locator('#series-first')).to_be_visible()
    from re import compile as regex
    older=parent.locator('#f-history_revision option').filter(has_text=regex(r' · #'+str(oldest)+r'$'))
    expect(older).to_have_count(1)
    parent.locator('#f-history_revision').select_option(older.get_attribute('value'))
    expect(parent.locator('#series-snapshot')).to_contain_text('Algebra history 000')
    parent.locator('#series-first').click()
    expect(parent.locator('#f-history_revision option')).to_have_count(100)
    expect(parent.locator('#series-snapshot')).to_contain_text('Algebra history 101')
    parent.locator('#cancel').click()
    previous=api(parent,'GET',text_path)
    api(parent,'PUT',text_path+'/en',{'revision':previous['revision'],'text':''})
    print('Browser presentation history pagination PASS (102 edits, older checkpoint and first page)')
    parent.get_by_role('link',name=english['family_tools'],exact=True).click()
    parent.get_by_role('button',name=english['calendar_sync'],exact=True).click()
    expect(parent.get_by_text(english['calendar_not_configured'],exact=True)).to_be_visible()
    expect(parent.locator('[data-cal-connect="google"]')).to_be_disabled()
    print('Browser OAuth screen PASS (disabled by default without credentials)')

    parent.get_by_role('button', name=english['documents'], exact=True).click()
    fixture = parent.evaluate("""() => {
        const c = document.createElement('canvas');
        c.width = 1200;
        c.height = 260;
        const g = c.getContext('2d');
        g.fillStyle = 'white';
        g.fillRect(0, 0, c.width, c.height);
        g.fillStyle = 'black';
        g.font = 'bold 84px sans-serif';
        g.fillText('SCHOOL TIMETABLE', 48, 155);
        return ['image/png','image/jpeg'].map(type => c.toDataURL(type).split(',')[1]);
    }""")
    parent.locator('#document-file').set_input_files({
        'name': 'synthetic-timetable.png', 'mimeType': 'image/png', 'buffer': base64.b64decode(fixture[0]),
    })
    parent.locator('#ocr-lang').select_option('eng')
    parent.locator('#doc-preview').click()
    expect(parent.locator('#doc-output')).to_have_value('SCHOOL TIMETABLE\n', timeout=60000)
    parent.locator('#document-file').set_input_files({
        'name': 'synthetic-scan.pdf', 'mimeType': 'application/pdf', 'buffer': scan_fixture(base64.b64decode(fixture[1])),
    })
    parent.locator('#doc-scan').click()
    expect(parent.locator('#doc-output')).to_have_value('SCHOOL TIMETABLE\n', timeout=60000)
    screenshot(parent, 'parent-ocr')
    grid = parent.evaluate("""() => {
        const c = document.createElement('canvas');
        c.width=1500;c.height=460;
        const g=c.getContext('2d');
        g.fillStyle='white';g.fillRect(0,0,c.width,c.height);
        g.fillStyle='black';g.font='bold 54px sans-serif';
        g.fillText('Monday',490,90);g.fillText('Tuesday',1000,90);
        g.fillText('08:00',25,240);g.fillText('09:00',220,240);
        g.fillText('Math',520,240);g.fillText('Science',1020,240);
        g.fillText('09:00',25,390);g.fillText('10:00',220,390);
        g.fillText('French',520,390);g.fillText('History',1020,390);
        return c.toDataURL('image/png').split(',')[1];
    }""")
    parent.locator('#document-file').set_input_files({
        'name':'synthetic-grid.png','mimeType':'image/png','buffer':base64.b64decode(grid),
    })
    parent.locator('#doc-grid').click()
    expect(parent.locator('#doc-output')).to_have_value('start\tend\tmon\ttue\n08:00\t09:00\tMath\tScience\n09:00\t10:00\tFrench\tHistory',timeout=60000)
    parent.locator('#doc-grid-preview').click()
    expect(parent.locator('#doc-result')).to_contain_text('Math')
    expect(parent.locator('#doc-result')).to_contain_text('History')
    screenshot(parent,'parent-timetable-grid')
    print('Browser timetable OCR PASS (real image to editable grid and preview)')
    assert not errors, errors
    assert not external, external
    print('Browser OCR PASS (synthetic image and scanned PDF, local worker and model, no external requests)')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--webkit', action='store_true',
                        help='Run targeted WebKit association and offline suite; Chromium remains the full release suite.')
    args = parser.parse_args()
    inject_fault = hosted_runner()
    with tempfile.TemporaryDirectory(dir=os.environ.get('RUNNER_TEMP') if args.webkit or inject_fault else None) as tmp:
        root = Path(tmp)
        uid, token = seed_accounts(root, seed_session=not args.webkit)
        with (webkit_trust(root) if args.webkit else nullcontext()) as tls:
            origin = LoopbackOrigin(tls['origin'], lambda: start_server(root, tls=tls)) if tls else None
            with (origin if origin else nullcontext()):
                process, url = (None, origin.origin) if origin else start_server(root, inject_fault=inject_fault)
                try:
                    with sync_playwright() as playwright:
                        browser = (playwright.webkit.launch() if args.webkit else
                                   playwright.chromium.launch(executable_path=os.getenv('CHROMIUM', '/usr/bin/chromium')))
                        try:
                            run(browser, url, uid, token, webkit=args.webkit,
                                fault=FaultControl(root) if args.webkit or inject_fault else None, origin=origin)
                        finally:
                            browser.close()
                finally:
                    if process is not None:
                        process.terminate()
                        process.wait(timeout=10)


if __name__ == '__main__':
    main()
