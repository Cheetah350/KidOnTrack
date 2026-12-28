"""A synthetic family changes layouts through the real account editor."""
import json
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from kidontrack import db
from tests.browser_audit import idle
from tests.browser_wait import wait_for_predicate
from tests.browser_release import ROOT, api, seed_accounts, start_server, reload_preference


def run(browser, url, uid, token, language):
    directory = Path(os.getenv("SCREEN_DIR", "test-artifacts"))
    directory.mkdir(exist_ok=True, parents=True)
    errors = []
    p, c = [browser.new_page(base_url=url, locale=language, reduced_motion='reduce') for _ in range(2)]
    for page in [p, c]:
        page.set_default_timeout(10000)
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('response', lambda r: errors.append((r.url, r.status)) if r.status >= 500 else None)

    def shot(page, name, w=1360, h=884):
        page.set_viewport_size(dict(width=w, height=h))
        expect(page.locator('#toast.show')).to_have_count(0)
        page.mouse.move(1, 1)
        page.evaluate('window.scrollTo(0,0)')
        page.evaluate('Promise.all(Array.from(document.images, i=>i.decode()))')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), name
        page.screenshot(path=directory / f'{name}-{language}.png')

    def route(page, name):
        target = page.locator(f'#nav a[href="#{name}"]')
        target.click()
        expect(target).to_have_attribute('aria-current', 'page')
        idle(page)

    p.goto('/')
    expect(p.locator('#login')).to_be_visible()
    p.locator('#language').select_option(language)
    expect(p.locator('html')).to_have_attribute('lang', language)
    shot(p, 'welcome', 480, 900)
    p.locator('#username').fill('release-parent')
    p.locator('#password').fill('parent-browser-fixture')
    p.locator('#login button').click()
    idle(p)
    reload_preference(p, language)
    c.context.add_cookies([{'name': 'myroutine_session', 'value': token, 'url': url, 'httpOnly': True}])
    c.goto('/')
    idle(c)
    reload_preference(c, language, True)
    p.locator('#nav-more').click()
    expect(p.locator('#nav-more')).to_have_attribute('aria-expanded', 'true')
    p.keyboard.press('Escape')
    expect(p.locator('#nav-more')).to_have_attribute('aria-expanded', 'false')
    p.set_viewport_size(dict(width=1360, height=884))
    route(p, 'settings')
    p.locator('[data-setup-open]').click()
    expect(p.locator('#setup-step-title')).to_be_visible()
    p.locator('[data-setup="step"][data-index="1"]').click()
    expect(p.locator('#setup-child')).to_be_visible()
    shot(p, 'guide')
    p.locator('[data-setup="close"]').click()
    today = api(p, 'GET', '/api/me')['today']
    routines = api(p, 'GET', '/api/routines')
    lou = api(p, 'POST', '/api/users', {'username': 'lou', 'name': 'Lou', 'role': 'child',
                                         'color': '#814488', 'language': language})['id']
    catalog = {x['key']: x for x in json.loads((ROOT / 'kidontrack/static/catalog.json').read_text())['tasks']}
    day = [('bed', uid, 0, '07:15'), ('teeth', lou, 0, '07:30'), ('bag', uid, 0, '07:45'),
           ('bottle', uid, 0, '08:00'), ('homework', uid, 1, '16:15'), ('swim', lou, 1, '16:45'),
           ('desk', uid, 1, '17:00'), ('set_table', uid, 2, '19:00'), ('alarm', uid, 2, '20:00')]
    for index, (key, who, period, when) in enumerate(day):
        api(p, 'POST', '/api/tasks', {'routine_id': routines[period]['id'], 'title': catalog[key]['labels'][language],
            'catalog_key': key, 'start_date': today, 'user_ids': [who], 'position': 10*index, 'due_time': when})
    for i, subject in enumerate(['Mathématiques', 'Musique', 'Anglais'] if language == 'fr' else ['Maths', 'Music', 'English']):
        api(p, 'POST', '/api/planner/series', {'child_id': uid, 'kind': 'school', 'title': subject,
            'repeat': {'start': str(date.fromisoformat(today) + timedelta(days=1+i))},
            'start_time': '09:00', 'end_time': '10:00', 'end_day_offset': 0})
    c.reload()
    expect(c.locator('.day-tasks .task')).to_have_count(7)
    c.locator('.next-task .check').click()
    expect(c.locator('.task.checked')).to_have_count(1)
    route(p, 'today')
    expect(p.locator('.task.checked')).to_have_count(1)
    shot(p, 'family')
    shot(p, 'family-mobile', 430, 910)
    p.set_viewport_size(dict(width=1360, height=884))
    for i, subject in enumerate(['Piano', 'Judo', 'Tennis', 'Danse' if language == 'fr' else 'Dance']):
        api(p, 'POST', '/api/planner/series', {'child_id': lou, 'title': subject,
            'repeat': {'start': str(date.fromisoformat(today) + timedelta(days=i+1))},
            'start_time': '16:00', 'end_time': '17:00', 'end_day_offset': 0})
    route(p, 'extended')
    p.locator('[data-section=family_calendar]').click()
    expect(p.locator('.family-calendar-cell')).to_have_count(7)
    p.locator('.family-calendar-cell').nth(1).click()
    expect(p.locator('#family-calendar-day-detail')).to_contain_text('Piano')
    p.locator('#ext-content').screenshot(path=directory / f'week-{language}.png')
    route(p, 'users')
    for profile in ('5-7', '8-11', '12-15', '16-18', 'default'):
        p.locator('.card').filter(has_text='Alex').locator('[data-action=edit-user]').click()
        p.locator('#f-display_profile').select_option(profile)
        p.locator('#editor button[type=submit]').click()
        expect(p.locator('#modal')).not_to_be_visible()
        idle(p)
        assert next(x for x in api(p, 'GET', '/api/users') if x['id'] == uid)['display_profile'] == profile
        c.reload()
        expect(c.locator('body')).to_have_attribute('data-profile', profile)
        expect(c.locator('.day-tasks .task')).to_have_count(7)
        idle(c)
        expect(c.locator('.task.checked')).to_have_count(1)
        expect(c.locator('.next-task')).to_contain_text(catalog['bag']['labels'][language])
        expect(c.locator('.stage-current')).to_have_count(int(profile in ('5-7', '8-11')))
        for width in (320, 360, 390, 430, 768, 1024, 1280, 1440, 1920):
            c.set_viewport_size(dict(width=width, height=844))
            assert c.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width, profile)
        shot(c, 'age-'+profile, 430, 918)
        if profile == '8-11':
            shot(c, 'day')
        if profile == '12-15':
            c.locator('#theme').click()
            shot(c, 'night', 430, 918)
            c.locator('#theme').click()
        c.locator('[data-action=focus]').click()
        expect(c.locator('.focus .task')).to_have_count(1)
        if profile == '5-7':
            shot(c, 'focus', 430, 918)
        c.locator('[data-action=focus]').click()
        expect(c.locator('.day-tasks .task')).to_have_count(7)
        if profile == '5-7':
            c.locator('.stage-current .check').click()
            expect(c.locator('.stage-done .task')).to_have_count(2)
            expect(c.locator('.next-task')).to_contain_text(catalog['bottle']['labels'][language])
            c.locator('.stage-done .check').last.click()
            expect(c.locator('.stage-done .task')).to_have_count(1)
            expect(c.locator('.next-task')).to_contain_text(catalog['bag']['labels'][language])
        c.set_viewport_size(dict(width=390, height=844))
        c.evaluate("document.documentElement.style.fontSize='200%'")
        assert c.evaluate('document.documentElement.scrollWidth <= innerWidth'), ('zoom', profile)
        if profile == '8-11':
            wait_for_predicate(c, "navigator.serviceWorker.controller && OfflineWindow.get()?.window?.display_profile === '8-11'")
            c.context.set_offline(True)
            c.reload()
            expect(c.locator('#off-focus')).to_be_visible()
            expect(c.locator('body')).to_have_attribute('data-profile', profile)
            shot(c, 'offline', 430, 918)
            c.context.set_offline(False)
            expect(c.locator('.day-tasks .task')).to_have_count(7)
    for page in [p, c]:
        page.close()
    assert not errors, errors
    print('Profile selection, tasks, progress and focus PASS', language, flush=True)


def check_tablet_periods(browser, data):
    """Two identical tasks without times must remain distinct across views."""
    uid, token = seed_accounts(data)
    with db.tx(True) as conn:
        conn.execute("UPDATE users SET display_profile='8-11', language='fr' WHERE id=?", (uid,))
    process, url = start_server(data)
    try:
        p = browser.new_page(base_url=url)
        c = browser.new_page(base_url=url, locale='fr-BE', reduced_motion='reduce', has_touch=True)
        errors = []
        c.on('pageerror', lambda e: errors.append(str(e)))
        api(p, 'POST', '/api/login', {'username': 'release-parent', 'password': 'parent-browser-fixture'})
        today = api(p, 'GET', '/api/me')['today']
        title = 'Me brosser les dents'
        for routine in api(p, 'GET', '/api/routines'):
            if routine['system_key'] in ('morning', 'evening'):
                api(p, 'POST', '/api/tasks', {'routine_id': routine['id'], 'title': title,
                    'catalog_key': 'teeth', 'start_date': today, 'user_ids': [uid]})
        c.context.add_cookies([{'name': 'myroutine_session', 'value': token, 'url': url, 'httpOnly': True}])
        c.goto('/')
        day = c.locator('.day-tasks')
        expect(day.locator('.task h3')).to_have_text([title, title])
        expect(day.locator('.task .tag')).to_have_count(0)
        directory = Path(os.getenv('SCREEN_DIR', 'test-artifacts'))
        directory.mkdir(exist_ok=True, parents=True)
        for width, height in ((800, 1280), (1280, 800), (320, 640)):
            c.set_viewport_size(dict(width=width, height=height))
            expect(day.locator('.task-period')).to_have_text(['Matin', 'Soir'])
            for badge in day.locator('.task-period').all():
                if width == 320:
                    badge.scroll_into_view_if_needed()
                expect(badge).to_be_in_viewport(ratio=1)
                expect(badge.locator('svg')).to_be_visible()
            assert c.evaluate('document.documentElement.scrollWidth <= innerWidth')
            if width > 320:
                day.screenshot(path=directory / f'periods-{width}.png')
        c.set_viewport_size(dict(width=800, height=1280))
        c.locator('[data-action=focus]').tap()
        expect(day.locator('.focus .task-period')).to_have_text('Matin')
        c.locator('[data-action=focus]').tap()
        wait_for_predicate(c, "navigator.serviceWorker.controller && OfflineWindow.get()?.window?.tasks.length >= 2")
        c.context.set_offline(True)
        c.reload()
        expect(c.locator('#off-focus')).to_be_visible()
        expect(c.locator('.task-period')).to_have_text(['Matin', 'Soir'])
        expect(c.locator('[data-off-window]').first).to_have_accessible_name('Matin ' + title)
        c.locator('#off-focus').tap()
        expect(c.locator('.task-period')).to_have_text(['Matin'])
        c.locator('#off-focus').tap()
        expect(c.locator('.task-period')).to_have_text(['Matin', 'Soir'])
        # The same distinction applies before a personal task has a server ID.
        drafts = c.locator('.task:has([data-off-personal-finish]) .task-period')
        for count, period in enumerate(('Matin', 'Soir'), 1):
            c.locator('#off-title').fill(title)
            c.locator('#off-routine').select_option(label=period)
            c.locator('#off-personal button[type=submit]').tap()
            expect(drafts).to_have_count(count)
        expect(drafts).to_have_text(['Matin', 'Soir'])
        c.locator('[data-off-personal-finish]').first.tap()
        expect(c.locator('[data-off-personal-finish]').first).to_be_checked()
        expect(drafts).to_have_text(['Matin', 'Soir'])
        for count in (1, 0):
            c.locator('[data-off-personal-cancel]').first.tap()
            expect(drafts).to_have_count(count)
        c.context.set_offline(False)
        expect(day.locator('.task-period')).to_have_text(['Matin', 'Soir'])
        day.get_by_role('button', name='Terminer : ' + title + ' · Matin', exact=True).tap()
        expect(day.locator('.stage-done .task-period')).to_have_text('Matin')
        expect(day.locator('.stage-current h2')).to_have_text('Prochaine tâche')
        expect(day.locator('.stage-current .task-period')).to_have_text('Soir')
        expect(day.get_by_role('button', name='Terminer : ' + title + ' · Soir', exact=True)).to_have_attribute('aria-pressed', 'false')
        day.screenshot(path=directory / 'periods-completed.png')
        assert not errors, errors
        c.close()
        p.close()
        print('Tablet routine periods PASS', flush=True)
    finally:
        process.terminate()
        process.wait(timeout=10)


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM', '/usr/bin/chromium'))
        with tempfile.TemporaryDirectory() as tmp:
            check_tablet_periods(browser, Path(tmp))
        for lang in ('fr', 'en'):
            with tempfile.TemporaryDirectory() as tmp:
                child_id, session = seed_accounts(Path(tmp))
                process, origin = start_server(Path(tmp))
                try:
                    run(browser, origin, child_id, session, lang)
                finally:
                    process.terminate()
                    process.wait(timeout=10)
        browser.close()
