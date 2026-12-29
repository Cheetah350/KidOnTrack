"""Pack the next activity from the child dashboard, with a disposable family."""
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from kidontrack import db
from tests.browser_release import api, seed_accounts, start_server
from tests.browser_wait import wait_for_predicate


def run(browser, url, child, token, profile):
    root = Path(os.environ.get('SCREEN_DIR', 'test-artifacts'))
    if profile != '8-11':
        root = root / profile
    root.mkdir(exist_ok=True, parents=True)
    p = browser.new_page(base_url=url)
    c = browser.new_page(base_url=url, locale='fr-BE', has_touch=True, reduced_motion='reduce',
                         viewport={'width': 800, 'height': 1280})
    errors, ready = [], []
    c.on('pageerror', lambda e: errors.append(str(e)))
    c.on('request', lambda r: ready.append(r.url) if '/reminders/ready/' in r.url else None)
    api(p, 'POST', '/api/login', {'username': 'release-parent', 'password': 'parent-browser-fixture'})
    start = (datetime.now(db.TZ)+timedelta(days=1)).date().isoformat()
    event = {'child_id': child, 'kind': 'activity', 'title': 'Piscine', 'repeat': {'start': start},
             'start_time': '15:30', 'end_time': '16:30', 'travel': 15, 'preparation': 15, 'end_day_offset': 0}
    path = '/api/planner/series'
    event_id = api(p, 'POST', path, {**event, 'material': ['Maillot', 'Lunettes', 'Gourde']})['id']
    api(p, 'POST', path, {**event, 'start_time': '17:00', 'end_time': '18:00', 'material': ['Autre sortie']})
    model_only = api(p, 'POST', path, {**event, 'title': 'Entraînement', 'start_time': '18:15',
                                      'end_time': '18:45', 'travel': 0, 'preparation': 0})['id']
    api(p, 'POST', path, {**event, 'title': 'Promenade', 'start_time': '19:00', 'end_time': '20:00'})
    later = (datetime.now(db.TZ)+timedelta(days=3)).date().isoformat()
    api(p, 'POST', path, {**event, 'repeat': {'start': later}, 'material': ['Chapeau']})
    materials = '/api/family/structured-packing'
    lines = []
    for name, count in [('Serviette', 2), ('Bonnet', 1)]:
        row = api(p, 'POST', materials+'/materials', {'name': name})
        lines.append({'material_id': row['id'], 'material_revision': row['revision'], 'quantity': count})
    model = api(p, 'POST', materials+'/models', {'name': 'Club de natation', 'lines': lines})
    checklists = '/api/family/event-checklists'
    body = {'child_ids': [child], 'model_id': model['id'], 'event_ids': [event_id, model_only]}
    preview = api(p, 'POST', checklists+'/review', body)
    api(p, 'POST', checklists+'/review', {**body, 'revision': preview['revision'], 'confirm': True})
    c.context.add_cookies([{'name': 'myroutine_session', 'value': token, 'url': url, 'httpOnly': True}])
    c.goto('/')
    bag = c.locator('.departure-bag')
    summary = bag.locator('summary')
    count = summary.locator('strong')
    boxes = bag.locator('input')
    pictures = bag.locator('.bag-picture')
    junior = profile == '5-7'
    expect(c.locator('body')).to_have_attribute('data-profile', profile)
    expect(summary).to_contain_text('Préparer mon sac')
    expect(count).to_have_text('0/5')
    expect(boxes.first).to_be_hidden()
    card = c.locator('.child-summary')
    card.screenshot(path=root/'bag-closed.png')
    summary.tap()
    expect(boxes).to_have_count(5)
    expect(bag).not_to_contain_text('Autre sortie')
    expect(bag).to_contain_text('2 × Serviette')
    expect(pictures).to_have_count(5 if junior else 0)
    if junior:
        expect(bag.locator('svg.bag-picture[aria-hidden=true]')).to_have_count(5)
        expect(bag.get_by_role('checkbox', name='2 × Serviette')).to_have_count(1)
        assert pictures.evaluate_all('icons => new Set(icons.map(i=>i.innerHTML)).size') == 5
        assert c.evaluate('''() => [
            packingPicture('Mes lunettes bleues', true), packingPicture('Lunettes de vue', true),
            packingPicture('Bonnet bleu', true), packingPicture('Bonnet en laine', true),
            packingPicture('Maillot de bain', false), packingPicture('2 × Essuies', false),
            packingPicture('Plumier', false), packingPicture('Pencil case', false), packingPicture('Pencil', false),
            packingPicture('Trousse de toilette', false), packingPicture('Objet mystère', false),
            packingPicture('Drinkfles', false), packingPicture('Handtücher', false),
            packingPicture('My water bottle', false), packingPicture('Γυαλιά κολύμβησης', false)
        ]''') == ['goggles', 'glasses', 'swimcap', 'hat', 'swimsuit', 'towel',
                  'pencilcase', 'pencilcase', 'pencil', 'bag', 'bag', 'bottle', 'towel', 'bottle', 'goggles']
        card.screenshot(path=root/'bag-empty.png')
    for index in (0, 3, 4):
        if junior and index == 0:
            pictures.first.tap()
        elif junior and index == 3:
            bag.get_by_text('2 × Serviette', exact=True).tap()
        else:
            boxes.nth(index).tap()
        expect(boxes.nth(index)).to_be_checked()
        expect(bag).not_to_have_attribute('aria-busy', 'true')
    expect(count).to_have_text('3/5')
    c.locator('#theme').tap()
    expect(c.locator('html')).to_have_attribute('data-theme', 'dark')
    card.screenshot(path=root/'bag-dark.png')
    c.locator('#theme').tap()
    for width, height in ((800, 1280), (1280, 800), (320, 640)):
        c.set_viewport_size(dict(width=width, height=height))
        assert c.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert bag.evaluate('b=>b.clientWidth>=b.scrollWidth')
        if junior:
            assert boxes.evaluate_all('items=>items.every(b=>b.offsetWidth>=44 && b.offsetHeight>=44)')
            assert bag.locator('label').evaluate_all('rows=>rows.every(r=>r.offsetHeight>=60)')
        if width == 320:
            # All controls must be reachable above the fixed bottom bar.
            boxes.last.tap()
            expect(count).to_have_text('2/5')
            boxes.last.tap()
            expect(count).to_have_text('3/5')
            c.locator('html').evaluate("e => e.style.fontSize = '150%'")
            assert bag.evaluate('b=>b.clientWidth>=b.scrollWidth')
            c.locator('html').evaluate("e => e.style.removeProperty('font-size')")
            c.set_viewport_size(dict(width=width, height=960))
        card.screenshot(path=root/f'bag-{width}.png')
    c.set_viewport_size(dict(width=800, height=1280))
    assert not ready
    expect(c.locator('#ready-prep')).to_be_enabled()
    expect(c.locator('#ready-go')).to_be_enabled()
    data = api(p, 'GET', f'/api/planner/agenda?child_id={child}&first={start}&last={start}')
    assert [m['checked'] for m in data['events'][0]['material']] == [True, False, False]
    assert not data['events'][1]['material'][0]['checked']
    rows = api(p, 'GET', f'{checklists}?child_id={child}&first={start}&last={start}')
    assert all(line['checked'] for line in rows[0]['lines'])
    assert not any(line['checked'] for line in rows[1]['lines'])
    wait_for_predicate(c, """navigator.serviceWorker.controller &&
        OfflineWindow.get()?.window?.structured_checklists[0]?.lines.every(line=>line.checked) &&
        OfflineWindow.get()?.window?.events[0]?.material[0].checked""")
    c.context.set_offline(True)
    c.reload()
    expect(count).to_have_text('3/5')
    summary.tap()
    expect(pictures).to_have_count(5 if junior else 0)
    if junior:
        pictures.nth(1).tap()
    else:
        boxes.nth(1).tap()
    expect(count).to_have_text('4/5')
    boxes.nth(3).tap()
    expect(count).to_have_text('3/5')
    expect(boxes.nth(3)).not_to_be_checked()
    assert c.evaluate('OfflineWindow.get().queue.length') == 2
    c.reload()
    summary.tap()
    expect(boxes.nth(1)).to_be_checked()
    expect(boxes.nth(3)).not_to_be_checked()
    c.context.set_offline(False)
    expect(card).to_be_visible(timeout=15000)
    wait_for_predicate(c, 'OfflineWindow.get()?.queue.length === 0')
    c.reload()
    expect(count).to_have_text('3/5')
    summary.tap()
    expect(boxes.nth(1)).to_be_checked()
    expect(boxes.nth(3)).not_to_be_checked()
    # A failed load must not prevent use of the basic list or lose the retry.
    c.route('**/api/family/event-checklists?*', lambda r: r.fulfill(status=503, json={}), times=1)
    c.reload()
    retry = card.get_by_role('button', name='Préparer mon sac · Réessayer')
    expect(retry).to_be_visible()
    summary.tap()
    boxes.last.focus()
    boxes.last.press('Space')
    expect(count).to_have_text('3/3')
    expect(boxes.last).to_be_focused()
    expect(retry).to_be_visible()
    retry.tap()
    expect(count).to_have_text('4/5')
    expect(retry).to_have_count(0)
    # A refused write cannot advance the count or silently mark a departure.
    c.route('**/api/planner/packing/*', lambda r: r.fulfill(status=400, json={}), times=1)
    boxes.first.tap()
    expect(bag).not_to_have_attribute('aria-busy', 'true')
    expect(boxes.first).to_be_checked()
    expect(count).to_have_text('4/5')
    assert not ready and not errors, (ready, errors)
    c.locator('#ready-go').tap()
    expect(count).to_have_text('0/1')
    expect(boxes.first).to_be_hidden()
    summary.tap()
    expect(bag).to_contain_text('Autre sortie')
    if junior:
        expect(pictures).to_have_count(1)
        assert c.evaluate("packingPicture('Autre sortie', false)") == 'bag'
    c.locator('#ready-go').tap()
    expect(card).to_contain_text('Entraînement')
    expect(count).to_have_text('0/2')
    summary.tap()
    expect(bag).to_contain_text('Club de natation')
    boxes.last.tap()
    expect(count).to_have_text('1/2')
    c.locator('#ready-go').tap()
    expect(card).to_contain_text('Promenade')
    expect(bag).to_have_count(0)
    c.locator('#ready-go').tap()
    wait_for_predicate(c, '''OfflineWindow.get().window.events.slice(0,4).every(e=>
        e.readiness.some(r=>r.anchor==="departure" && r.ready))''')
    c.context.set_offline(True)
    c.reload()
    summary.tap()
    expect(bag).to_contain_text('Chapeau')
    expect(bag).to_contain_text('aujourd’hui et demain')
    expect(boxes.first).to_be_disabled()
    assert len(ready) == 4 and not errors, (ready, errors)
    c.close()
    p.close()
    print(f'Departure bag PASS ({profile}, tablet, both lists, same title, offline replay, retry, explicit departure, empty list)')


def check_profile(browser, profile):
    with tempfile.TemporaryDirectory() as tmp:
        uid, session = seed_accounts(Path(tmp))
        with db.tx(True) as conn:
            conn.execute("UPDATE users SET display_profile=?, language='fr' WHERE id=?", (profile, uid))
        process, origin = start_server(Path(tmp))
        try:
            run(browser, origin, uid, session, profile)
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM', '/usr/bin/chromium'))
        try:
            for profile in ('5-7', '8-11', '12-15', '16-18', 'default'):
                check_profile(browser, profile)
        finally:
            browser.close()
