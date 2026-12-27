"""Guided setup through Chromium, loopback HTTP and a disposable SQLite database."""
import os
from pathlib import Path
import tempfile

from playwright.sync_api import expect, sync_playwright

from kidontrack import db
from tests.browser_release import api, start_server


def exercise(page, context):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('response', lambda r: errors.append((r.url, r.status)) if r.status >= 400 and
            not (r.status == 401 and r.url.endswith('/api/me')) else None)

    def click(action):
        page.locator(f'#setup-guide [data-setup="{action}"]').click()

    def save():
        page.locator('#editor button[type=submit]').click()
        expect(page.locator('#modal')).not_to_be_visible()
        expect(page.locator('#setup-step-title')).to_be_visible()

    def current(index):
        expect(page.locator('#setup-guide [aria-current=step]')).to_have_attribute('data-index', str(index))
        expect(page.locator('#setup-step-title')).to_be_visible()

    page.goto('/')
    manifest = page.request.get('/web-bundle.json')
    assert manifest.ok
    assert any(a['url'].split('?')[0] == '/static/setup-guide.js' for a in manifest.json()['assets'])
    page.locator('#username').fill('guide-parent')
    page.locator('#password').fill('parent-browser-fixture')
    page.locator('#login button').click()
    start = page.locator('[data-setup-open]')
    expect(start).to_be_visible()
    expect(page.locator('#setup-guide')).to_have_count(0)
    expect(page.locator('.day-progress, #filter')).to_have_count(0)
    expect(page.locator('.welcome [data-action=edit-user]')).to_be_visible()
    start.press('Enter')
    current(0)
    expect(page.locator('.setup-step')).to_have_count(7)
    for name in ('Alex', 'Mila'):
        click('child')
        page.locator('#f-name').fill(name)
        page.locator('#f-username').fill('guide-' + name.lower())
        page.locator('#f-display_profile').select_option('8-11')
        if name == 'Alex':
            page.locator('#password-option input').check()
            page.locator('#f-password').fill('child-browser-fixture')
        save()
        expect(page.locator('#setup-guide .setup-copy')).to_contain_text(name)
    kids = [u for u in api(page, 'GET', '/api/users') if u['role'] == 'child']
    assert len(kids) == 2 and all(u['display_profile'] == '8-11' for u in kids)
    alex = next(u for u in kids if u['name'] == 'Alex')['id']
    click('next')
    current(1)
    page.locator('#setup-child').select_option(str(alex))
    expect(page.locator('#setup-child')).to_have_value(str(alex))
    for width in (320, 360, 390, 430, 768, 1024, 1280, 1440, 1920):
        page.set_viewport_size({'width': width, 'height': 844})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        if os.getenv('SCREEN_DIR') and width in (390, 1280):
            size = 'mobile' if width == 390 else 'desktop'
            expect(page.locator('#toast.show')).to_have_count(0, timeout=6000)
            page.evaluate('window.scrollTo(0, 0)')
            page.screenshot(full_page=True, path=Path(os.environ['SCREEN_DIR']) / f'setup-guide-{size}.png')
    page.set_viewport_size({'width': 390, 'height': 844})
    click('home')
    page.locator('#f-name').fill('Home A')
    save()
    expect(page.locator('.setup-copy')).to_contain_text('Home A')
    click('custody')
    expect(page.locator('#f-home_id option:checked')).to_have_text('Home A')
    page.locator('#cancel').click()
    assert not api(page, 'GET', f'/api/planner/custody?child_id={alex}')
    click('next')
    current(2)
    click('school_sync')
    expect(page.locator('#mh-add')).to_be_visible()
    expect(page.locator('#ext-child')).to_have_value(str(alex))
    click('resume')
    current(2)
    click('next')
    current(3)
    click('routine')
    page.locator('#f-name').fill('Reading time')
    save()
    expect(page.locator('.setup-copy')).to_contain_text('Reading time')
    click('next')
    current(4)
    click('task')
    expect(page.locator(f'#editor [name="user{alex}"]')).to_be_checked()
    page.locator('#f-template').select_option('bag')
    save()
    expect(page.locator('.setup-step[data-index="4"]')).to_have_class('setup-step secondary is-done')
    tasks = api(page, 'GET', '/api/tasks')
    assert len(tasks) == 1 and tasks[0]['user_ids'] == [alex] and tasks[0]['catalog_key'] == 'bag'
    click('next')
    current(5)
    click('devices')
    expect(page.locator('#nav a[href="#devices"]')).to_have_attribute('aria-current', 'page')
    # The HTTP fixture must never produce a working pairing invitation.
    expect(page.locator('#new-pair')).to_have_count(0)
    click('resume')
    current(5)
    click('next')
    current(6)
    click('family_calendar')
    expect(page.locator('#f-family-calendar-overview')).to_have_value('7')
    expect(page.locator('[data-family-child]:checked')).to_have_count(2)
    click('resume')
    current(6)
    click('finish')
    expect(page.locator('#setup-guide')).to_have_count(0)
    page.goto('/#settings')
    start.click()
    # With one child lacking tasks, reopening targets that child.
    current(4)
    expect(page.locator('#setup-child option:checked')).to_have_text('Mila')
    click('previous')
    current(3)
    click('close')
    expect(start).to_be_focused()
    start.click()
    current(4)
    context.set_offline(True)
    expect(page.locator('#setup-guide')).to_have_count(0)
    expect(start).to_be_disabled()
    context.set_offline(False)
    expect(start).to_be_enabled()
    assert not page.evaluate("""() => [...Object.keys(localStorage),...Object.keys(sessionStorage)]
        .some(k=>k.includes('setup-guide'))""")
    page.set_viewport_size({'width': 1440, 'height': 900})
    page.locator('#logout').click()
    page.locator('#username').fill('guide-alex')
    page.locator('#password').fill('child-browser-fixture')
    page.locator('#login button').click()
    expect(page.locator('#header')).to_be_visible()
    page.goto('/#settings')
    expect(page.locator('#language')).to_be_visible()
    expect(start).to_have_count(0)
    page.evaluate('SetupGuide.open()')
    expect(page.locator('#setup-guide')).to_have_count(0)
    assert not errors, errors


def main():
    with tempfile.TemporaryDirectory() as tmp:
        db.DB = Path(tmp) / 'myroutine.sqlite3'
        db.init()
        with db.tx(True) as connection:
            connection.execute("""INSERT INTO users(username,name,role,password_hash,created_at)
                VALUES('guide-parent','Camille','parent',?,?)""",
                               (db.hash_password('parent-browser-fixture'), db.now()))
        process, origin = start_server(tmp)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM', '/usr/bin/chromium'))
                context = browser.new_context(base_url=origin, locale='fr-BE', viewport={'width': 390, 'height': 844})
                exercise(context.new_page(), context)
                browser.close()
        finally:
            process.terminate()
            process.wait(timeout=10)
    print('Chromium guided setup PASS')


if __name__ == '__main__':
    main()
