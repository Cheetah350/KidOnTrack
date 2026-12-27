"""Run python -m tests.browser_family_languages for a 320 px Chromium locale sweep."""
import os
from pathlib import Path
import tempfile

from playwright.sync_api import expect, sync_playwright

from kidontrack import db
from tests.browser_release import api, catalog, start_server


def exercise(page):
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto('/')
    page.locator('#username').fill('guide-parent')
    page.locator('#password').fill('parent-browser-fixture')
    page.locator('#login button').click()
    start = page.locator('[data-setup-open]')
    expect(start).to_be_visible()
    profiles = ('default', '5_7', '8_11', '12_15', '16_18')
    locales = catalog('manifest')['languages']
    assert len(locales) == 34
    for row in locales:
        code = row['code']
        text = catalog(code)
        api(page, 'PUT', '/api/preferences', {'language': code})
        assert page.reload().status == 200
        expect(page.locator('html')).to_have_attribute('lang', code)
        expect(start).to_have_text(text['family_start'])
        start.click()
        expect(page.locator('#setup-step-title')).to_have_text(text['Comptes familiaux'])
        expect(page.locator('#setup-guide .setup-copy')).to_contain_text(text['setup_children'])
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), code
        page.locator('#setup-guide button[data-setup=child]').click()
        options = page.locator('#f-display_profile option')
        expect(options).to_have_text([text['display_' + profile] for profile in profiles])
        assert page.locator('#modal').evaluate('el => el.scrollWidth <= el.clientWidth'), code
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), code
        page.locator('#cancel').click()
        expect(page.locator('#modal')).not_to_be_visible()
        page.locator('#setup-guide button[data-setup=close]').click()
        assert not errors, (code, errors)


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
                page = browser.new_page(base_url=origin, viewport={'width': 320, 'height': 650})
                exercise(page)
                browser.close()
        finally:
            process.terminate()
            process.wait(timeout=10)
    print('Chromium setup and day profiles, 34 locales at 320 px PASS')


if __name__ == '__main__':
    main()
