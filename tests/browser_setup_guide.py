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
        expect(page.locator('#f-username')).to_have_value(name.lower())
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
    page.locator('#f-name').fill('Chez moi')
    save()
    expect(page.locator('.setup-copy')).to_contain_text('Chez moi')
    click('custody')
    expect(page.locator('#f-home_id option:checked')).to_have_text('Chez moi')
    page.locator('#cancel').click()
    assert not api(page, 'GET', f'/api/planner/custody?child_id={alex}')
    click('alternate')
    page.locator('#f-start').fill('2027-01-08')
    page.locator('#f-frequency').select_option('1')
    page.locator('#f-leave').fill('2027-01-10')
    page.locator('#f-end_time').fill('18:00')
    expect(page.locator('.stay-summary li').nth(1)).to_contain_text('15 janv.')
    if os.getenv('SCREEN_DIR'):
        page.locator('.stay-summary').click()
        page.locator('#modal').screenshot(path=Path(os.environ['SCREEN_DIR'])/'weekly.png')
    with page.expect_request('**/api/family/custody/create-review') as reviewed:
        page.locator('#editor button[type=submit]').click()
    week=reviewed.value.post_data_json['rule']
    assert week['repeat']['interval']==1 and week['repeat']['weekdays']==[4] and week['end_day_offset']==2
    expect(page.locator('.stay-summary details')).to_be_visible()
    page.locator('#cancel').click()
    click('alternate')
    expect(page.locator('#f-start')).to_have_value('')
    expect(page.locator('#f-start_time')).to_have_value('16:00')
    expect(page.locator('#f-end_time')).to_have_value('08:00')
    page.locator('#f-start').fill('2027-03-22')
    expect(page.locator('.stay-summary li')).to_have_count(3)
    for width in [320,390]:
        page.set_viewport_size({'width':width,'height':844})
        assert page.locator('#modal').evaluate('el => el.scrollWidth <= el.clientWidth')
    if os.getenv('SCREEN_DIR'):
        page.locator('.stay-summary').click()
        page.locator('#modal').screenshot(path=Path(os.environ['SCREEN_DIR'])/'alternate.png')
    endpoint = '**/api/family/custody/create-review'
    with page.expect_response(endpoint) as response:
        page.locator('#editor button[type=submit]').click()
    preview_body = response.value.request.post_data_json
    receipt = response.value.json()
    assert not receipt['confirmed'] and not receipt['changed']
    expect(page.locator('.stay-summary details')).to_be_visible()
    expect(page.locator('#editor-heading')).to_be_focused()
    expect(page.locator('#custody-confirm')).to_contain_text('Vérifie les conflits')
    assert not api(page, 'GET', f'/api/planner/custody?child_id={alex}')
    if os.getenv('SCREEN_DIR'):
        page.locator('#modal').screenshot(path=Path(os.environ['SCREEN_DIR'])/'confirm-stay.png')
    # The phone may have Internet while the private server is unreachable.
    # A browser-wide offline event would also close the entire setup guide.
    page.route('**/api/me', lambda route: route.abort('connectionfailed'))
    expect(page.locator('#editor button[type=submit]')).to_be_disabled(timeout=10000)
    expect(page.locator('#editor-server-status')).to_be_visible()
    page.unroute('**/api/me')
    expect(page.locator('#editor button[type=submit]')).to_be_enabled(timeout=10000)
    expect(page.locator('#editor-server-status')).to_be_hidden()
    assert not api(page, 'GET', f'/api/planner/custody?child_id={alex}')
    # Android WebView may suppress window.confirm. The preview itself must
    # permit explicit approval, with the exact receipt issued by the server.
    page.evaluate('window.confirm = () => false')
    with page.expect_response(endpoint) as confirmed:
        page.locator('#editor button[type=submit]').click()
    assert confirmed.value.request.post_data_json == dict(preview_body, confirm=True, review=receipt['review'])
    assert confirmed.value.json()['confirmed']
    expect(page.locator('#modal')).not_to_be_visible()
    expect(page.locator('#setup-step-title')).to_be_visible()
    page.evaluate('delete window.confirm')
    rule, = api(page,'GET',f'/api/planner/custody?child_id={alex}')
    assert rule['repeat']['weekdays']==[0] and rule['repeat']['interval']==2
    assert rule['repeat']['frequency']=='weekly' and rule['end_day_offset']==7
    assert rule['start_anchor']==rule['end_anchor']=='fixed'
    from datetime import datetime
    from zoneinfo import ZoneInfo
    segments=api(page,'GET',f'/api/family/custody-preview?child_id={alex}&first=2027-03-22&last=2027-04-15')
    def local(value):
        return datetime.fromisoformat(value).astimezone(ZoneInfo('Europe/Brussels')).strftime('%m-%d %H:%M')
    assert [(local(x['start']),local(x['end'])) for x in segments if x['status']=='assigned']==[
        ('03-22 16:00','03-29 08:00'),('04-05 16:00','04-12 08:00')]
    assert all(x['status']=='unassigned' for x in segments if x['status']!='assigned')
    click('next')
    current(2)
    if os.getenv('SCREEN_DIR'):
        expect(page.locator('#toast.show')).to_have_count(0, timeout=6000)
        page.locator('.setup-panel').screenshot(path=Path(os.environ['SCREEN_DIR'])/'holidays.png')
    page.route('**/api/family/holiday-countries?*',lambda route:route.fulfill(json=['BE','FR','DE']))
    page.route('**/api/family/school-profile/preview',lambda route:route.fulfill(json=[
        {'first':'2026-12-21','last':'2027-01-03','title':'Vacances d’hiver'},
        {'first':'2027-02-22','last':'2027-03-07','title':'Congé de détente'},
        {'first':'2027-04-26','last':'2027-05-09','title':'Vacances de printemps'}]))
    click('school_online')
    expect(page.locator('#f-country option[value=DE]')).to_have_text('Allemagne')
    page.route('**/api/family/holiday-groups?*',lambda route:route.fulfill(json=[]))
    page.route('**/api/family/holiday-subdivisions?*',lambda route:route.fulfill(json=[
        {'code':'DE-BY','name':[{'language':'FR','text':'Bavière'}]}]))
    page.locator('#f-country').select_option('DE')
    expect(page.locator('#f-subdivision')).to_be_visible()
    expect(page.locator('.school-result')).to_have_count(0)
    with page.expect_request('**/api/family/school-profile/preview') as preview:
        page.locator('#f-subdivision').select_option(label='Bavière')
    assert preview.value.post_data_json['subdivision']=='DE-BY'
    page.locator('#f-country').select_option('FR')
    with page.expect_request('**/api/family/school-profile/preview') as preview:
        page.locator('#f-group').select_option(label='Lille')
    assert preview.value.post_data_json['group']=='B'
    expect(page.locator('.school-result')).to_contain_text('Zone B')
    if os.getenv('SCREEN_DIR'):
        page.locator('#modal').screenshot(path=Path(os.environ['SCREEN_DIR'])/'france.png')
    page.locator('#f-country').select_option('BE')
    expect(page.locator('.school-result')).to_have_count(0)
    with page.expect_request('**/api/family/school-profile/preview') as preview:
        page.locator('#f-group').select_option('fwb')
    assert preview.value.post_data_json['source']=='fwb'
    expect(page.locator('.school-result li')).to_have_count(3)
    if os.getenv('SCREEN_DIR'):
        page.locator('#modal').screenshot(path=Path(os.environ['SCREEN_DIR'])/'school.png')
    page.locator('#cancel').click()
    assert not api(page,'GET',f'/api/family/school-profiles?child_id={alex}')
    page.route('**/api/family/school-profile/preview',lambda route:route.fulfill(status=502,json={'detail':'Source unavailable or invalid; previous calendar retained'}))
    click('school_online')
    page.locator('#f-country').select_option('BE')
    page.locator('#f-group').select_option('fwb')
    expect(page.locator('.school-feed button')).to_have_count(2)
    assert errors.pop()==(page.evaluate('location.origin')+'/api/family/school-profile/preview',502)
    expect(page.locator('#editor button[type=submit]')).not_to_be_visible()
    page.locator('.school-feed button').last.click()
    expect(page.locator('#editor input:checked')).to_have_count(1)
    page.locator('#cancel').click()
    click('fwb_published')
    expect(page.locator('#f-country,#f-group,#f-timezone,#f-subdivision')).to_have_count(0)
    expect(page.locator(f'[name="mh-child-{alex}"]')).to_be_checked()
    expect(page.locator('#editor input:checked')).to_have_count(1)
    page.locator('#editor button[type=submit]').click()
    expect(page.locator('#modal .manual-preview-list > p')).to_have_count(32)
    page.locator('#cancel').click()
    assert not api(page,'GET',f'/api/school/manual?child_id={alex}')
    click('flanders_published')
    page.locator('#editor button[type=submit]').click()
    expect(page.locator('#modal .manual-preview-list > p')).to_have_count(36)
    save()
    assert len(api(page,'GET',f'/api/school/manual?child_id={alex}'))==36
    mila=next(k['id'] for k in kids if k['id']!=alex)
    assert not api(page,'GET',f'/api/school/manual?child_id={mila}')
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
    # A page render while the guide loads must preserve the initial step choice.
    page.evaluate('''() => {
        const observer = new MutationObserver(() => {
            if (!document.querySelector('#setup-guide [role=status]')) return;
            observer.disconnect();
            SetupGuide.mount();
        });
        observer.observe(document.body, {childList:true, subtree:true});
    }''')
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
