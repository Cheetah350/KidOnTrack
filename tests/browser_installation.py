"""One-time setup on the Linux launcher's exact localhost origin type."""
import os
from pathlib import Path
import secrets
import tempfile

from playwright.sync_api import expect, sync_playwright

from kidontrack import db
from tests.browser_release import catalog, start_server


def capture(page, name):
    for width in (320, 390, 768, 1280, 1920):
        page.set_viewport_size({'width': width, 'height': 850})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width, name)
        if os.getenv('SCREEN_DIR') and width in (390, 1280):
            page.evaluate('window.scrollTo(0,0)')
            page.screenshot(full_page=True, path=Path(os.environ['SCREEN_DIR']) / f'{name}-{width}.png')
    page.set_viewport_size({'width': 390, 'height': 850})


def exercise(browser, origin, code):
    errors = []
    context = browser.new_context(base_url=origin, locale='fr-BE')
    page = context.new_page()
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: errors.append('code in URL') if code in request.url else None)
    page.goto('/')
    expect(page.locator('#first-install')).to_be_visible()
    page.locator('#first-install').click()
    expect(page.locator('#first-parent')).to_be_visible()
    page.locator('#install-back').click()
    expect(page.locator('#login')).to_be_visible()
    page.goto('/#setup')
    page.reload()
    expect(page.locator('#first-parent')).to_be_visible()
    locales = [row['code'] for row in catalog('manifest')['languages']]
    assert len(locales) == 34
    page.set_viewport_size({'width': 320, 'height': 850})
    page.locator('#f-setup-name').fill('Camille')
    for locale in [code for code in locales if code != 'fr'] + ['fr']:
        page.locator('#language').select_option(locale)
        expect(page.locator('html')).to_have_attribute('lang', locale)
        expect(page.locator('#first-parent')).to_be_visible()
        expect(page.locator('#f-setup-name')).to_have_value('Camille')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), locale
        if locale in ('en', 'de', 'nl', 'fr'):
            page.locator('#f-setup-name').clear()
            capture(page, 'first-parent-' + locale)
            page.set_viewport_size({'width': 320, 'height': 850})
            page.locator('#f-setup-name').fill('Camille')
    password = secrets.token_hex(18)
    for name, value in (('code', secrets.token_hex(24)), ('name', 'Camille'), ('user', 'guide-parent'),
                        ('password', password), ('confirm', password + '1')):
        page.locator('#f-setup-' + name).fill(value)
    submit = page.locator('#first-parent button')
    submit.click()
    expect(page.locator('#install-error')).to_contain_text('différents')
    page.locator('#f-setup-confirm').fill(password)
    submit.click()
    expect(page.locator('#install-error')).to_contain_text('code')
    page.locator('#f-setup-code').fill(code)
    submit.click()
    expect(page.locator('#setup-guide')).to_be_visible(timeout=10000)
    assert any(cookie['secure'] and cookie['httpOnly'] for cookie in context.cookies())
    assert code not in str(context.storage_state()) and password not in str(context.storage_state())
    page.goto('/#settings')
    page.reload()
    expect(page.locator('#install-status dl')).to_be_visible()
    page.locator('#check-install').click()
    expect(page.locator('#install-status dl')).to_be_visible()
    expect(page.locator('#install-status a')).to_have_count(0)
    capture(page, 'maintenance')
    guest = browser.new_page(base_url=origin, locale='fr-FR')
    guest.goto('/#setup')
    expect(guest.locator('.install-sheet [role=alert]')).to_be_visible()
    expect(guest.locator('#first-parent')).to_have_count(0)
    guest.locator('#install-back').click()
    expect(guest.locator('#login')).to_be_visible()
    assert not errors, errors


def main():
    with tempfile.TemporaryDirectory() as tmp:
        code = secrets.token_urlsafe(9)
        marker = Path(tmp) / '.kot-setup'
        marker.write_text(db.digest(code) + '\n')
        marker.chmod(0o600)
        process, origin = start_server(tmp, secure_local=True)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM', '/usr/bin/chromium'))
                exercise(browser, origin, code)
                browser.close()
            assert not marker.exists()
        finally:
            process.terminate()
            process.wait(timeout=10)
    print('Chromium first installation PASS')


if __name__ == '__main__':
    main()
