"""Broad real-Chromium acceptance: actual UI, synthetic data, no external services.

This is not blind clicking: mutating actions are given expected postconditions,
unsafe external flows are denied or simulated, and uncovered buttons are reported.
"""
import json
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path
from playwright.sync_api import expect, sync_playwright
from tests.browser_wait import wait_for_predicate
from tests.browser_release import ROOT, seed_accounts, start_server, api, catalog, dashboard, screenshot

REPORT={'locales':[], 'routes':[], 'sections':[], 'clicked':[], 'inventory':[], 'scenarios':[]}
def idle(p):
    wait_for_predicate(p, "() => typeof me !== 'undefined' && me !== null && !busy && !pendingRender")
    assert not p.locator('main [data-action="refresh"]').count(),p.locator('main').inner_text()

def click(p,selector,first=False):
    target=p.locator(selector)
    if first:target=target.first
    target.click()
    REPORT['clicked'].append(selector)

def nav(p,route,role):
    click(p,f'#nav a[href="#{route}"]')
    expect(p.locator(f'#nav a[href="#{route}"]')).to_have_attribute('aria-current','page')
    idle(p)
    REPORT['routes'].append([role,route])

def section(p,name,role):
    click(p,f'[data-section="{name}"]')
    expect(p.locator(f'[data-section="{name}"]')).to_have_attribute('aria-pressed','true')
    idle(p)
    REPORT['sections'].append([role,name])
    inventory(p,role+':'+name)

def inventory(p,screen):
    found=p.locator('main button, #header button, #nav a').evaluate_all("""nodes=>nodes.filter(n=>n.getClientRects().length).map(n=>({
        id:n.id||null, data:Object.fromEntries(Object.entries(n.dataset)), label:(n.innerText||n.getAttribute('aria-label')||n.title||'').trim(), disabled:!!n.disabled
    }))""")
    REPORT['inventory'].append({'screen':screen,'controls':found})

def form(p,selector,first=False):
    click(p,selector,first)
    expect(p.locator('#modal')).to_be_visible()

def cancel(p):
    click(p,'#cancel')
    expect(p.locator('#modal')).not_to_be_visible()

def save(p):
    click(p,'#editor button[type="submit"]')
    expect(p.locator('#modal')).not_to_be_visible()
    idle(p)

def language(p,code,role):
    nav(p,'settings',role)
    expect(p.locator('#language option')).to_have_count(34)
    p.locator('#language').select_option(code)
    expect(p.locator('html')).to_have_attribute('lang',code)
    idle(p)
    assert api(p,'GET','/api/me')['user']['language']==code
    p.reload()
    expect(p.locator('#language')).to_have_value(code)
    idle(p)
    nav(p,'today',role)
    dashboard(p,catalog(code),child=role=='child')
    assert p.evaluate('document.documentElement.scrollWidth <= innerWidth'), (role, code, 'dashboard overflow')
    if code in ('fr', 'nl', 'en', 'de'):
        screenshot(p, f'locale-{role}-{code}')
    REPORT['locales'].append([role,code])

def all_navigation(p,role):
    routes=p.locator('#nav a').evaluate_all("nodes=>nodes.map(a=>a.hash.slice(1))")
    assert set(routes)==({'today','tasks','routines','users','history','settings','planner','extended','catalog','devices'} if role=='parent' else {'today','planner','extended','history','settings','devices'})
    for route in routes:
        nav(p,route,role)
        inventory(p,role+':'+route)
    nav(p,'extended',role)
    sections=p.locator('[data-section]').evaluate_all("nodes=>nodes.map(x=>x.dataset.section)")
    expected={'tomorrow','notes','appearance','push','family_calendar','school_sync','documents','advanced_tasks','event_settings','custody_tools','catalog_edit','templates','coparents','integrations','calendar_sync','rewards'} if role=='parent' else {'tomorrow','notes','appearance','push','timer','rewards'}
    assert set(sections)==expected
    for name in sections:
        section(p,name,role)
    REPORT['scenarios'].append(role+': all navigation buttons and family-tool sections')

def presentation_screenshot(page, name, selector=None):
    """Curated synthetic views, without a sticky header halfway down the image."""
    target=os.getenv('SCREEN_DIR')
    if not target:
        return
    directory=Path(target)
    directory.mkdir(parents=True,exist_ok=True)
    path=directory / f'presentation-{name}.png'
    if selector:
        page.locator(selector).screenshot(path=path,animations='disabled')
    else:
        page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
        wait_for_predicate(page, 'window.scrollY === 0')
        page.screenshot(path=path,full_page=True,animations='disabled')


def transfer_model_review(page, uid, other, today):
    first = date.fromisoformat(today) + timedelta(days=1)
    last = first + timedelta(days=1)
    for name, day in [('A', first), ('B', last)]:
        home = api(page, 'POST', '/api/planner/homes', {'child_id': uid, 'name': name})
        api(page, 'POST', '/api/planner/custody', {
            'child_id': uid, 'home_id': home['id'], 'repeat': {'start': day.isoformat()}})
    base = '/api/family/structured-packing'
    item = api(page, 'POST', base+'/materials', {'name': 'T-shirt'})
    model = api(page, 'POST', base+'/models', {'name': 'Sport', 'lines': [
        {'material_id': item['id'], 'material_revision': item['revision'], 'quantity': 2}]})
    listing = f'/api/family/transfer-checklists?first={first}&last={last}&child_id='
    for lang,confirm in (('fr',False),('en',True)):
        language(page,lang,'parent')
        nav(page,'extended','parent')
        section(page,'templates','parent')
        form(page, f'[data-structured-transfer="{model["id"]}"]')
        page.locator(f'input[name="transfer-child-{other}"]').uncheck()
        page.locator(f'input[name="transfer-child-{uid}"]').check()
        click(page, '#editor button[type="submit"]')
        boundary = page.get_by_label('A → B', exact=False)
        expect(boundary).to_have_count(1)
        boundary.check()
        click(page, '#editor button[type="submit"]')
        expect(page.locator('#editor li')).to_contain_text('2 × T-shirt')
        presentation_screenshot(page,'transfer-'+lang,'#modal')
        assert api(page, 'GET', listing+str(uid)) == []
        if confirm:
            save(page)
        else:
            cancel(page)
    row, = api(page, 'GET', listing+str(uid))
    assert row['lines'][0]['material_id'] == item['id'] and row['lines'][0]['quantity'] == 2
    assert api(page, 'GET', listing+str(other)) == []
    REPORT['scenarios'].append('custody transfer checklist preview, cancel and confirm for one sibling')


def family_overlay_review(page, uid, other, today):
    # Use names shared by FR and EN, with a date outside the other fixtures.
    day = str(date.fromisoformat(today) + timedelta(days=180))
    for child_id, title, start, end in [(uid, 'Piano', '09:00', '10:00'),
                                       (uid, 'Judo', '10:15', '11:00'),
                                       (other, 'Tennis', '10:15', '11:00')]:
        event = api(page, 'POST', '/api/planner/series', {
            'child_id': child_id, 'title': title, 'repeat': {'start': day},
            'start_time': start, 'end_time': end, 'end_day_offset': 0})
        if title == 'Piano':
            api(page, 'PUT', '/api/family/event-options/'+str(event['id']), {'pickup_minutes': 30})
    for lang in ('en', 'fr'):
        language(page, lang, 'parent')
        nav(page, 'extended', 'parent')
        section(page, 'family_calendar', 'parent')
        page.locator('main #f-family-calendar-start').fill(day)
        page.locator('main #f-family-calendar-overview').select_option('1')
        click(page, '#family-calendar-load')
        detail = page.locator('#family-calendar-day-detail')
        piano = detail.locator('article').filter(has_text='Piano')
        judo = detail.locator('article').filter(has_text='Judo')
        tennis = detail.locator('article').filter(has_text='Tennis')
        for item in (piano, judo, tennis):
            expect(item).to_have_count(1)
        locale = catalog(lang)
        for item in (piano, judo):
            expect(item).to_contain_text(locale['conflicts'])
        for item in (judo, tennis):
            expect(item).to_contain_text(locale['family_simultaneous'])
        expect(tennis).not_to_contain_text(locale['conflicts'])
        screenshot(page, 'family-calendar-'+lang)
        presentation_screenshot(page,'family-calendar-'+lang)
        page.locator(f'[data-family-child="{other}"]').uncheck()
        click(page, '#family-calendar-load')
        expect(tennis).to_have_count(0)
        expect(judo).to_have_count(1)
        expect(judo).not_to_contain_text(locale['family_simultaneous'])
        expect(judo).to_contain_text(locale['conflicts'])
    language(page, 'en', 'parent')
    REPORT['scenarios'].append('family calendar two children, return travel conflict, sibling overlap and child filter in EN/FR')


def run(browser,url,uid,token):
    p=browser.new_page(base_url=url,locale='en-GB',viewport={'width':1280,'height':900})
    c=browser.new_page(base_url=url,locale='en-GB',viewport={'width':390,'height':844})
    errors=[];external=[];server_errors=[]
    for page in (p,c):
        page.set_default_timeout(12000)
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('request',lambda q:external.append(q.url) if q.url.startswith(('http:','https:')) and not q.url.startswith(url+'/') else None)
        page.on('response',lambda res:server_errors.append((res.status,res.url)) if res.status>=500 else None)
    p.goto('/')
    expect(p.locator('#login')).to_be_visible()
    # Invalid credentials must leave user on the login screen, without exposing other accounts.
    p.locator('#username').fill('release-parent')
    p.locator('#password').fill('incorrect-fixture-password')
    click(p,'#login button')
    expect(p.locator('#login-error')).not_to_be_empty()
    p.locator('#password').fill('parent-browser-fixture')
    click(p,'#login button')
    idle(p)
    c.context.add_cookies([{'name':'myroutine_session','value':token,'url':url,'httpOnly':True}])
    c.goto('/')
    idle(c)
    today=api(p,'GET','/api/me')['today']
    tomorrow=str(date.fromisoformat(today)+timedelta(days=1))
    routines=api(p,'GET','/api/routines')
    for key in ('dishwasher','bag'):
        models=json.loads((ROOT/'kidontrack/static/catalog.json').read_text())
        model=next(m for m in models['tasks'] if m['key']==key)
        api(p,'POST','/api/tasks',{'routine_id':routines[0]['id'],'title':model['labels']['en'],
             'catalog_key':key,'start_date':today,'user_ids':[uid]})
    api(p,'POST','/api/planner/series',{'child_id':uid,'kind':'school','title':'Synthetic school','repeat':{'start':tomorrow},
        'start_time':'09:00','end_time':'10:00','end_day_offset':0,'material':['Calculator']})
    registry=json.loads((ROOT/'kidontrack/static/locales/manifest.json').read_text())['languages']
    codes=[row['code'] for row in registry]
    assert len(codes)==34 and not set(codes)&{'ga','is','hy','ka','cy','gd','az','be'}
    p.set_viewport_size({'width': 390, 'height': 844})
    c.set_viewport_size({'width': 320, 'height': 844})
    for i,code in enumerate(codes):
        language(p,code,'parent')
        second=codes[(i+7)%len(codes)]
        language(c,second,'child')
        assert api(p,'GET','/api/me')['user']['language']==code
        assert api(c,'GET','/api/me')['user']['language']==second
    language(p,'en','parent');language(c,'en','child')
    REPORT['scenarios'].append('34 languages selected through UI for each independent account, reload and dashboard')
    p.set_viewport_size({'width': 1280, 'height': 900})
    c.set_viewport_size({'width': 390, 'height': 844})
    all_navigation(p,'parent');all_navigation(c,'child')

    # Add a second child via real form, including Unicode; cancel a second form.
    nav(p,'users','parent')
    form(p,'[data-action="edit-user"][data-id=""]')
    p.locator('#f-name').fill('Zoë 李')
    p.locator('#f-username').fill('audit-casey')
    save(p)
    expect(p.get_by_role('heading',name='Zoë 李',exact=True)).to_be_visible()
    second=next(u['id'] for u in api(p,'GET','/api/users') if u['username']=='audit-casey')
    form(p,'[data-action="edit-user"][data-id=""]');cancel(p)
    assert len([u for u in api(p,'GET','/api/users') if u['role']=='child'])==2
    nav(p,'routines','parent')
    form(p,'[data-action="edit-routine"][data-id=""]')
    p.locator('#f-name').fill('Audit routine');save(p)
    expect(p.get_by_role('heading',name='Audit routine',exact=True)).to_be_visible()
    nav(p,'tasks','parent')
    form(p,'[data-action="edit-task"][data-id=""]');cancel(p)
    REPORT['scenarios'].append('Unicode child creation, routine creation, cancel leaves data unchanged')

    # Parent calendar: navigate all calendar modes; open/cancel every primary editor.
    nav(p,'planner','parent')
    for span in (1,7,31,365,7):
        click(p,f'[data-span="{span}"]')
        expect(p.locator(f'[data-span="{span}"]')).to_have_attribute('aria-pressed','true')
        idle(p)
    for selector in ('#plan-add-event','#plan-import','#plan-holidays','#plan-task-context','#plan-catalog'):
        form(p,selector);cancel(p)
    form(p,'#plan-add-event')
    p.locator('#f-title').fill('Overnight test')
    expect(p.locator('#f-until')).not_to_be_visible()
    p.locator('#f-start').fill(today)
    p.locator('#f-finish').fill(tomorrow)
    save(p)
    overnight,=[row for row in api(p,'GET',f'/api/planner/series?child_id={uid}') if row['title']=='Overnight test']
    assert overnight['end_day_offset']==1 and overnight['repeat']['until'] is None
    api(p,'DELETE',f'/api/planner/series/{overnight["id"]}')
    form(p,'[data-series-history]',True)
    expect(p.locator('#series-snapshot h3').first).to_be_visible()
    cancel(p)
    # Multi-child creation uses a single administrative request and creates
    # independent series. Cancel must not persist a draft or any series.
    batch_title='Synthetic shared stay'
    batch_rows=lambda child_id: [row for row in api(p,'GET',f'/api/planner/series?child_id={child_id}')
                                if row['title']==batch_title]
    form(p,'#plan-add-event');p.locator('#f-title').fill(batch_title)
    p.locator('#f-kind').select_option('trip')
    p.locator(f'input[name="batch_child_ids"][value="{second}"]').check()
    cancel(p)
    assert not batch_rows(uid) and not batch_rows(second)
    form(p,'#plan-add-event');p.locator('#f-title').fill(batch_title)
    p.locator('#f-kind').select_option('trip')
    p.locator(f'input[name="batch_child_ids"][value="{second}"]').check()
    with p.expect_response(lambda response: response.url.endswith('/api/planner/series/batch') and response.request.method=='POST') as receipt:
        save(p)
    assert receipt.value.status==200
    first_row,=batch_rows(uid);second_row,=batch_rows(second)
    assert receipt.value.json()['ids']==[first_row['id'],second_row['id']]
    assert first_row['id']!=second_row['id'] and first_row['timezone']==second_row['timezone']
    nav(p,'extended','parent');section(p,'family_calendar','parent')
    # The previously closed event editor may remain in the DOM. Calendar
    # controls must be unique and their labels must target the visible fields.
    expect(p.locator('#modal')).not_to_be_visible()
    for control_id in ('f-family-calendar-start','f-family-calendar-overview'):
        expect(p.locator('#'+control_id)).to_have_count(1)
        expect(p.locator('main #'+control_id)).to_be_visible()
        label=p.locator(f'main label[for="{control_id}"]')
        expect(label).to_have_count(1)
        assert label.evaluate('(label) => label.control?.id')==control_id
    p.locator('main #f-family-calendar-start').fill(first_row['repeat']['start'])
    p.locator('main #f-family-calendar-overview').select_option('1')
    click(p,'#family-calendar-load')
    for row in (first_row,second_row):
        p.locator(f'[data-stay-series="{row["id"]}"]').check()
    form(p,'#family-stay-edit')
    p.locator(f'#editor #f-stay-{first_row["id"]}-title').fill('Unsaved edit')
    cancel(p)
    assert batch_rows(uid)==[first_row] and batch_rows(second)==[second_row]
    form(p,'#family-stay-edit')
    revised_title='Synthetic revised stay'
    for row in (first_row,second_row):
        p.locator(f'#editor #f-stay-{row["id"]}-title').fill(revised_title)
    p.locator(f'#editor #f-stay-{second_row["id"]}-timezone').select_option('Europe/Lisbon')
    with p.expect_response(lambda response: response.url.endswith('/api/planner/series/batch-edit') and response.request.method=='POST') as receipt:
        save(p)
    assert receipt.value.status==200 and receipt.value.json()['confirmed'] and receipt.value.json()['changed']
    assert not batch_rows(uid) and not batch_rows(second)
    batch_title=revised_title
    edited_first,=batch_rows(uid);edited_second,=batch_rows(second)
    assert edited_first=={**first_row,'title':revised_title}
    assert edited_second=={**second_row,'title':revised_title,'timezone':'Europe/Lisbon'}
    p.locator('main #f-family-calendar-start').fill(first_row['repeat']['start'])
    p.locator('main #f-family-calendar-overview').select_option('1')
    click(p,'#family-calendar-load')
    for row in (first_row,second_row):
        p.locator(f'[data-stay-series="{row["id"]}"]').check()
    form(p,'#family-stay-archive')
    expect(p.locator('#editor article')).to_have_count(2)
    cancel(p)
    assert len(batch_rows(uid))==len(batch_rows(second))==1
    form(p,'#family-stay-archive')
    expect(p.locator('#editor article')).to_have_count(2)
    with p.expect_response(lambda response: response.url.endswith('/api/planner/series/batch-archive') and response.request.method=='POST') as receipt:
        save(p)
    assert receipt.value.status==200 and receipt.value.json()['confirmed']
    assert not batch_rows(uid) and not batch_rows(second)
    nav(p,'planner','parent')
    REPORT['scenarios'].append('Atomic multi-child stay creation, group edit, review cancellation and confirmed group archive')
    form(p,'#plan-add-home');p.locator('#f-name').fill('Home A');save(p)
    form(p,'#plan-add-home');p.locator('#f-name').fill('Home B');save(p)
    form(p,'[data-edit-home]',True);p.locator('#f-name').fill('Home A renamed');save(p)
    expect(p.locator('#plan-home-filter option')).to_have_count(3)
    p.locator('#plan-home-filter').select_option(index=1);idle(p)
    assert 'home_id=' in p.locator('a[href*="/api/planner/export.ics"]').get_attribute('href')
    p.locator('#plan-home-filter').select_option('');idle(p)
    for lang,confirm in (('fr',False),('en',True)):
        language(p,lang,'parent')
        nav(p,'planner','parent')
        form(p,'#plan-add-rule')
        expect(p.locator('#f-start')).to_have_value('')
        p.locator('#f-home_id').select_option(index=1)
        p.locator('#f-start').fill(today)
        expect(p.locator('#f-leave')).to_have_value(str(date.fromisoformat(today)+timedelta(days=7)))
        click(p,'#editor button[type="submit"]')
        expect(p.locator('#editor article')).to_have_count(1)
        expect(p.locator('#modal')).to_be_visible()
        assert api(p,'GET',f'/api/planner/custody?child_id={uid}')==[]
        presentation_screenshot(p,'custody-'+lang,'#modal')
        expect(p.locator('#custody-confirm')).to_be_visible()
        if confirm:
            save(p)
        else:
            cancel(p)
    assert len(api(p,'GET',f'/api/planner/custody?child_id={uid}'))==1
    REPORT['scenarios'].append('calendar modes, primary forms, custody preview cancel then commit')

    nav(p,'extended','parent')
    section(p,'school_sync','parent')
    # Simulate provider group discovery at browser boundary; do not contact provider.
    p.route('**/api/family/holiday-groups?*',lambda route:route.fulfill(json=[{'code':'BE-FR','name':[{'language':'EN','text':'French community'}]}]))
    p.route('**/api/family/holiday-subdivisions?*',lambda route:route.fulfill(json=[{'code':'BE-BRU','name':[{'language':'FR','text':'Bruxelles'}]}]))
    form(p,'#profile')
    p.locator('#f-source').select_option('fwb')
    expect(p.locator('#f-country')).not_to_be_visible()
    p.locator('#f-source').select_option('france')
    expect(p.locator('#f-zone option')).to_have_count(5)
    p.locator('#f-source').select_option('openholidays')
    expect(p.locator('#f-country')).to_have_value('BE')
    click(p,'#find-school-groups')
    expect(p.locator('#f-group option[value=BE-FR]')).to_have_text('French community')
    expect(p.locator('#f-subdivision option[value=BE-BRU]')).to_have_text('Bruxelles')
    p.locator('#f-group').select_option('BE-FR')
    p.locator('#f-country').select_option('FR')
    expect(p.locator('#f-group')).to_have_value('')
    expect(p.locator('#f-subdivision option')).to_have_count(1)
    p.unroute('**/api/family/holiday-subdivisions?*')
    cancel(p)
    p.unroute('**/api/family/holiday-groups?*')
    base='/api/school/manual'
    form(p,'#mh-fwb')
    assert not p.locator('#mh-file').count()
    click(p,'#editor button[type="submit"]')
    expect(p.locator('#modal .manual-preview-list > p')).to_have_count(32)
    cancel(p)
    assert api(p,'GET',base+f'?child_id={uid}')==[]
    form(p,'#mh-fwb')
    p.locator(f'input[name="mh-child-{second}"]').check()
    click(p,'#editor button[type="submit"]')
    expect(p.locator('#modal .manual-preview-list > p')).to_have_count(64)
    save(p)
    assert len(api(p,'GET',base+f'?child_id={uid}'))==32
    assert len(api(p,'GET',base+f'?child_id={second}'))==32
    form(p,'#mh-fwb');click(p,'#editor button[type="submit"]')
    expect(p.locator('#modal .manual-preview-list > p')).to_have_count(32)
    save(p)
    assert len(api(p,'GET',base+f'?child_id={uid}'))==32
    form(p,'#mh-flanders');click(p,'#editor button[type="submit"]')
    expect(p.locator('#modal .manual-preview-list > p')).to_have_count(36)
    cancel(p)
    form(p,'#mh-file-add')
    p.locator('#mh-file').set_input_files({'name':'test.ics','mimeType':'text/calendar','buffer':
        b'BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:test\r\nSUMMARY:Vacances fixture\r\nDTSTART;VALUE=DATE:20310201\r\nDTEND;VALUE=DATE:20310203\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n'})
    click(p,'#editor button[type="submit"]')
    expect(p.locator('#modal .manual-preview-list > p')).to_have_count(1)
    cancel(p)
    form(p,'#mh-add')
    p.locator('#f-title').fill('Audit closure')
    p.locator('#f-start').fill('2031-02-01')
    p.locator('#f-manual_last_inclusive').fill('2031-02-03')
    click(p,'#editor button[type="submit"]')
    expect(p.locator('#modal .manual-preview-list > p')).to_have_count(1)
    save(p)
    row=next(x for x in api(p,'GET',base+f'?child_id={uid}') if x['title']=='Audit closure')
    form(p,f'[data-mh-edit="{row["id"]}"]')
    p.locator('#f-title').fill('Revised closure');save(p)
    click(p,f'[data-mh-delete="{row["id"]}"]')
    expect(p.locator('#action-cancel')).to_be_focused()
    click(p,'#action-cancel')
    assert any(x['id']==row['id'] for x in api(p,'GET',base+f'?child_id={uid}'))
    click(p,f'[data-mh-delete="{row["id"]}"]')
    expect(p.locator('#action-cancel')).to_be_focused()
    click(p,'#action-accept')
    expect(p.locator(f'[data-mh-delete="{row["id"]}"]')).to_have_count(0)
    assert not any(x['id']==row['id'] for x in api(p,'GET',base+f'?child_id={uid}'))
    screenshot(p,'audit-school')
    REPORT['scenarios'].append('FWB/Flemish/ICS previews, cancel, multi-child import, duplicate skip, edit and archive')

    # Remaining tools: open/cancel dialogs, run safe local actions.
    for name,selectors in [
        ('push',['#new-rule']),
        ('event_settings',['#subject-material','[data-event-settings]']),
        ('advanced_tasks',['[data-task-options]']),
        ('catalog_edit',['[data-catalog-edit]']),
        ('templates',['#new-template']),
        ('coparents',['#new-coparent']),
        ('integrations',['#new-feed','#new-token']),
        ('rewards',['#reward-add']),
    ]:
        section(p,name,'parent')
        for selector in selectors:
            form(p,selector,first=True);cancel(p)
    section(p,'event_settings','parent')
    form(p,'[data-event-settings]',first=True)
    expect(p.locator('#editor textarea')).to_have_count(0)
    travel=p.locator('#editor input[name^=travel]').first
    home=travel.get_attribute('name')[len('travel'):]
    travel.fill('15')
    with p.expect_response(lambda r:'/api/family/event-options/' in r.url and r.request.method=='PUT') as recorded:
        save(p)
    assert recorded.value.request.post_data_json['travel_by_home']=={home:15}
    form(p,'[data-event-settings]',first=True)
    expect(p.locator('#editor input[name=travel'+home+']')).to_have_value('15')
    cancel(p)
    section(p,'custody_tools','parent')
    click(p,'#preview-custody');expect(p.locator('#custody-report')).not_to_be_empty()
    click(p,'#audit-custody');expect(p.locator('#custody-report')).not_to_be_empty()
    form(p,'#split-vacation');cancel(p)
    # Reusable stay profile: edit, cancel, save, reopen and read the actual API.
    profile=api(p,'POST','/api/tasks',{'routine_id':routines[0]['id'],'title':'Synthetic stay profile',
        'start_date':today,'due_time':'13:00','user_ids':[uid]})['id']
    section(p,'push','parent')
    form(p,'#new-rule')
    p.locator('#f-source').select_option('t'+str(profile))
    expect(p.locator('#f-anchor')).to_have_value('due')
    expect(p.locator('#f-anchor option')).to_have_count(1)
    cancel(p)
    section(p,'advanced_tasks','parent')
    form(p,f'[data-task-options="{profile}"]')
    p.locator('#editor input[name="stay_kind_stage"]').check()
    cancel(p)
    assert api(p,'GET',f'/api/family/task-options/{profile}')['stay_kinds']==[]
    form(p,f'[data-task-options="{profile}"]')
    p.locator('#editor input[name="stay_kind_stage"]').check()
    save(p)
    assert api(p,'GET',f'/api/family/task-options/{profile}')['stay_kinds']==['stage']
    form(p,f'[data-task-options="{profile}"]')
    expect(p.locator('#editor input[name="stay_kind_stage"]')).to_be_checked()
    p.locator('input[name=custom_repeat]').check()
    p.locator('#f-frequency').select_option('daily')
    save(p)
    assert api(p,'GET',f'/api/family/task-options/{profile}')['repeat']['frequency']=='daily'
    api(p,'DELETE',f'/api/tasks/{profile}')
    section(p,'advanced_tasks','parent')
    REPORT['scenarios'].append('Reusable stay task profile saved, cancelled and reopened')
    # Explicit manual variants must not change the original checklist identity.
    variant_task=api(p,'POST','/api/tasks',{'routine_id':routines[0]['id'],'title':'Synthetic source title',
        'description':'Synthetic source description','start_date':today,'user_ids':[uid]})['id']
    api(p,'PUT',f'/api/family/task-options/{variant_task}',{'steps':['Synthetic source step']})
    section(p,'advanced_tasks','parent')
    for commit in (False,True):
        form(p,f'[data-task-text="{variant_task}"]')
        p.locator('#f-variant_language').select_option('nl')
        p.locator('#f-variant_title').fill('Nederlandse testtaak')
        p.locator('#f-variant_description').fill('Nederlandse testuitleg')
        p.locator('#f-variant_step_0').fill('Nederlandse teststap')
        if commit:save(p)
        else:
            cancel(p)
            assert not api(p,'GET',f'/api/family/task-text/{variant_task}')['variants']
    state=api(p,'GET',f'/api/family/task-text/{variant_task}')
    assert state['variants']['nl']['steps']=={'Synthetic source step':'Nederlandse teststap'}
    language(c,'nl','child')
    for label in ('Nederlandse testtaak','Nederlandse testuitleg','Nederlandse teststap'):
        expect(c.get_by_text(label,exact=True)).to_be_visible()
    language(c,'en','child')
    for label in ('Synthetic source title','Synthetic source description','Synthetic source step'):
        expect(c.get_by_text(label,exact=True)).to_be_visible()
    api(p,'DELETE',f'/api/tasks/{variant_task}')
    section(p,'advanced_tasks','parent')
    REPORT['scenarios'].append('Manual task text variants cancelled, saved and displayed by child language')
    click(p,'[data-down]',True)
    click(p,'[data-up]',True)
    click(p,'#save-order')
    section(p,'notes','parent')
    form(p,'#new-note')
    literal='<img src=x onerror=alert(1)> Zoë & 李'
    p.locator('#f-body').fill(literal);save(p)
    expect(p.get_by_text(literal,exact=True)).to_be_visible()
    assert not p.locator('main img[src="x"]').count()
    # Manual free-text variants: actual parent editor and child rendering,
    # including a literal HTML-looking note (never interpreted as markup).
    note=next(n for n in api(p,'GET',f'/api/family/notes?child_id={uid}') if n['body']==literal)
    form(p,f'[data-note-text="{note["id"]}"]')
    p.locator('#f-variant_language').select_option('nl')
    translated_note='<b>Nederlandse testnotitie</b>'
    p.locator('#f-variant_text').fill(translated_note);save(p)
    eid=api(p,'POST','/api/planner/series',{'child_id':uid,'title':'Synthetic source event',
        'kind':'activity','repeat':{'start':today},'start_time':'18:00','end_time':'19:00'})['id']
    section(p,'event_settings','parent')
    for commit in (False,True):
        form(p,f'[data-event-text="{eid}"]')
        p.locator('#f-variant_language').select_option('nl')
        p.locator('#f-variant_text').fill('Nederlandse testactiviteit')
        if commit:save(p)
        else:
            cancel(p)
            assert not api(p,'GET',f'/api/family/free-text/event/{eid}')['variants']
    for lang,event_title,note_body in [('nl','Nederlandse testactiviteit',translated_note),('en','Synthetic source event',literal)]:
        language(c,lang,'child')
        nav(c,'planner','child')
        c.locator('#plan-first').fill(today);idle(c)
        expect(c.locator('.plan-event h2').filter(has_text=event_title)).to_be_visible()
        nav(c,'extended','child');section(c,'notes','child')
        expect(c.get_by_text(note_body,exact=True)).to_be_visible()
        assert not c.locator('main img[src="x"]').count()
        assert not c.locator('main .note p b').count()
    api(p,'DELETE',f'/api/planner/series/{eid}')
    section(p,'notes','parent')
    REPORT['scenarios'].append('Manual event and note variants, selected language, original fallback and escaped text')
    click(p,'[data-resolve]',True)
    expect(p.locator('[data-resolve]')).to_have_count(0)
    section(p,'appearance','parent')
    p.locator('#f-palette').select_option('ocean')
    click(p,'#look button')
    expect(p.locator('html')).to_have_attribute('data-palette','ocean')
    theme=p.locator('html').get_attribute('data-theme')
    click(p,'#theme')
    assert p.locator('html').get_attribute('data-theme')!=theme
    section(p,'calendar_sync','parent')
    expect(p.locator('[data-cal-connect="google"]')).to_be_disabled()
    REPORT['scenarios'].append('tool editors, custody report, reorder, escaped notes, appearance, disabled OAuth')

    # Weather settings and child compact widget; only provider responses are simulated.
    nav(p,'settings','parent')
    p.route('**/api/weather/search',lambda route:route.fulfill(json=[{'label':'Synthetic town','lat':12.35,'lon':45.68}]))
    form(p,'[data-weather-edit]',True)
    p.locator('#f-weather_query').fill('Synthetic town')
    click(p,'#weather-search')
    expect(p.locator('#weather-choice option')).to_have_text('Synthetic town')
    p.locator('[name="weather_advice"]').check()
    save(p)
    settings=api(p,'GET','/api/weather/settings')
    assert sum(h['label']=='Synthetic town' for h in settings)==1
    from time import time
    # The preceding language checks leave the child on Today. Clicking its
    # current hash does not remount the dashboard or request a new forecast.
    nav(c,'settings','child')
    c.route('**/api/weather/today',lambda route:route.fulfill(json={'weather':{'temperature':6,'min':3,'max':9,'icon':'rain','advice':['wet'],'fetched':int(time()),'stale':False}}))
    with c.expect_response(lambda response: response.url == url+'/api/weather/today' and response.status == 200):
        nav(c,'today','child')
    expect(c.locator('#child-weather')).to_contain_text('6 °C')
    expect(c.locator('#child-weather .weather-icon svg')).to_be_visible()
    expect(c.locator('#child-weather .weather-icon')).to_have_attribute('role','img')
    assert c.evaluate('document.documentElement.scrollWidth <= innerWidth')
    expect(c.locator('#child-weather')).to_contain_text('3° / 9°')
    screenshot(c,'audit-child-weather')
    click(p,'[data-weather-disable]')
    expect(p.locator('[data-weather-disable]')).to_have_count(0)
    c.unroute('**/api/weather/today')
    p.unroute('**/api/weather/search')
    REPORT['scenarios'].append('weather town search, save, display, disable; provider responses simulated')

    # Child: personal task plus complete/undo, timer restarted twice with simulated time.
    nav(c,'today','child')
    form(c,'[data-action="personal"]')
    c.locator('#f-title').fill('Audit personal task');save(c)
    expect(c.get_by_role('heading',name='Audit personal task',exact=True)).to_be_visible()
    task=c.locator('.task').filter(has_text='Audit personal task').locator('[data-action="toggle"]')
    task.click();expect(task).to_have_attribute('aria-pressed','true')
    task.click();expect(task).to_have_attribute('aria-pressed','false')
    REPORT['clicked'].extend(['child:task-complete','child:task-undo'])
    nav(c,'extended','child')
    # Install the clock BEFORE mounting the timer so no native timeout survives
    # the switch to virtual timers. Instrument only the sound, not countdown logic.
    c.clock.install()
    c.evaluate("() => {window.auditSoundCount=0; window.soundDone=()=>{window.auditSoundCount++;};}")
    section(c,'timer','child')
    c.locator('#duration').fill('1')
    click(c,'#timer-go')
    c.clock.run_for(1500)
    click(c,'#timer-go')
    c.clock.run_for(1500)
    click(c,'#timer-go')
    c.clock.run_for(62000)
    expect(c.locator('#countdown')).to_have_text('00:00')
    count=c.evaluate('window.auditSoundCount')
    assert count==1,{'sound_count':count,'countdown':c.locator('#countdown').inner_text()}
    REPORT['scenarios'].append('child personal task complete/undo and repeated timer restart ends once')

    # No administrative surfaces for child; independent account remains intact.
    assert not c.locator('#nav a[href="#users"]').count()
    response=c.request.get(base+f'?child_id={uid}',headers={'X-KidOnTrack':'1'})
    assert response.status==403
    transfer_model_review(p, second, uid, today)
    family_overlay_review(p, uid, second, today)
    for page,role,width in [(p,'parent',768),(p,'parent',390),(c,'child',320)]:
        page.set_viewport_size({'width':width,'height':844})
        nav(page,'today',role)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),(role,width)
        if role=='child':
            # All six navigation links are simultaneously visible on a 320px
            # screen; the next departure title is no longer squeezed by its link.
            for link in page.locator('#nav a').all():
                rect=link.bounding_box()
                assert rect and rect['x']>=-1 and rect['x']+rect['width']<=width+1
                assert rect['height']>=44
            summary=page.locator('.child-summary .grow')
            if summary.count():
                assert summary.bounding_box()['width']>=120
            # An ordinary refresh must retain keyboard focus on a nav link.
            page.locator('#nav a[href="#today"]').focus()
            page.evaluate("() => render()")
            idle(page)
            expect(page.locator('#nav a[href="#today"]')).to_be_focused()
        screenshot(page,f'audit-{role}-{width}')
    assert not errors,errors
    assert not external,external
    assert not server_errors,server_errors
    print('Browser audit PASS:',len(REPORT['locales']),'locale checks;',len(REPORT['routes']),
          'route clicks;',len(REPORT['sections']),'section clicks;',len(REPORT['clicked']),'explicit clicks')
    p.close();c.close()

def main():
    try:
        with tempfile.TemporaryDirectory() as tmp:
            uid,token=seed_accounts(Path(tmp))
            process,url=start_server(Path(tmp))
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'))
                    try:run(browser,url,uid,token)
                    finally:browser.close()
            finally:
                process.terminate();process.wait(timeout=10)
    finally:
        if os.getenv('SCREEN_DIR'):
            directory=Path(os.environ['SCREEN_DIR']);directory.mkdir(parents=True,exist_ok=True)
            (directory/'browser-audit.json').write_text(json.dumps(REPORT,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
