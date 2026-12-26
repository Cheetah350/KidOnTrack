"""Synthetic family day, normal HTTP and browser entry points."""
import os, tempfile, time
from pathlib import Path
from statistics import median
from playwright.sync_api import sync_playwright,expect
from tests.browser_audit import idle
from tests.browser_release import seed_accounts,start_server,api
def run(browser,url,uid,token):
    directory=Path(os.getenv("SCREEN_DIR","test-artifacts"))
    directory.mkdir(exist_ok=True,parents=True)
    p=browser.new_page(base_url=url,locale='fr-BE')
    c=browser.new_page(base_url=url,locale='fr-BE')
    errors=[]
    for page in [p,c]:
        page.on('pageerror',lambda e: errors.append(str(e)))
        page.on('response',lambda r: errors.append((r.url,r.status)) if r.status>=500 else None)
        page.set_default_timeout(6000)
    p.goto('/')
    expect(p.locator('#login')).to_be_visible()
    p.screenshot(path=directory/'login.png')
    p.locator('#username').fill('release-parent')
    p.locator('#password').fill('parent-browser-fixture')
    p.locator('#login button').click()
    idle(p)
    today=api(p,'GET','/api/me')['today']
    routines=api(p,'GET','/api/routines')
    second=api(p,'POST','/api/users',{'username':'lou','name':'Lou','role':'child','color':'#8c4ba2'})['id']
    for i,title in enumerate(['Préparer mon cartable','Ranger ma chambre','Mettre la table','Sortir le chien','Lire un chapitre','Brosser mes dents']):
        tid=api(p,'POST','/api/tasks',{'routine_id':routines[i//2]['id'],'title':title,'position':10*i,'due_time':['07:45','08:00','17:00','17:30','19:45','20:00'][i],'start_date':today,'user_ids':[uid,second]})['id']
        if not i:
            api(p,'PUT',f'/api/family/task-options/{tid}',{'steps':['Gourde','Cahier']})
    p.reload()
    expect(p.locator('.family-member')).to_have_count(2)
    idle(p)
    c.context.add_cookies([{'name':'myroutine_session','value':token,'url':url,'httpOnly':True}])
    req=[]
    c.on('request',lambda r:req.append(r.url) if '/family/steps/' in r.url and r.method=='GET' else None)
    timings=[]
    for _ in range(5):
        start=time.perf_counter()
        c.goto('/')
        expect(c.locator('.child-summary')).to_be_visible()
        idle(c)
        timings.append(round((time.perf_counter()-start)*1000))
    print('GET steps',len(req),'navigation to idle ms',timings,median(timings),flush=True)
    assert not req,req
    for page,role in [(c,'child'),(p,'parent')]:
        for w in (320,360,390,430,768,1024,1280,1440,1920):
            for h in (844,360):
                page.set_viewport_size(dict(width=w,height=h))
                if h==844 and w in (320,390,1280):
                    page.screenshot(path=f"{os.environ['SCREEN_DIR']}/{role}-{w}.png",full_page=True)
                if page.evaluate('document.documentElement.scrollWidth>innerWidth'):
                    errors.append((role,w,h,'overflow'))
        page.set_viewport_size(dict(width=390,height=844))
        page.locator('#theme').click()
        page.screenshot(path=f"{os.environ['SCREEN_DIR']}/{role}-dark.png",full_page=True)
        # Emulate doubled root text separately from the mobile viewport.
        page.emulate_media(reduced_motion="reduce")
        page.evaluate("document.documentElement.style.fontSize='200%'")
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),role
        assert page.locator('.progress span').first.evaluate("n=>getComputedStyle(n).transitionDuration")=='0s'
        page.evaluate("document.documentElement.style.fontSize=''")
        page.locator('#theme').click()
    p.locator('.family-member').filter(has_text='Lou').click()
    expect(p.locator('#filter')).to_have_value(str(second))
    idle(p)
    quick=p.locator('[data-action=quick-task]')
    quick.focus()
    p.keyboard.press('Enter')
    dialog=p.get_by_role('dialog',name='Nouvelle tâche')
    expect(dialog).to_be_visible()
    expect(dialog.get_by_label('Lou',exact=True)).to_be_checked()
    expect(dialog.get_by_label('Alex',exact=True)).not_to_be_checked()
    p.screenshot(path=directory/'new-task.png')
    p.keyboard.press('Escape')
    expect(quick).to_be_focused()
    quick.click()
    dialog.locator('#f-title').fill('Préparer le goûter')
    dialog.locator('button[type=submit]').click()
    expect(p.get_by_role('heading',name='Préparer le goûter')).to_be_visible()
    assert not any(row['title']=='Préparer le goûter' for row in api(c,'GET','/api/occurrences')['items'])
    c.locator('[data-action=focus]').click()
    expect(c.locator('.task')).to_have_count(1)
    idle(c)
    toggle=c.locator('.task .check')
    expect(toggle).to_be_disabled()
    for name in ['Gourde','Cahier']:
        step=c.get_by_label(name,exact=True)
        step.check()
        expect(step).to_be_enabled()
    expect(toggle).to_be_enabled()
    toggle.click()
    expect(c.get_by_role('heading',name='Ranger ma chambre')).to_be_visible()
    idle(c)
    c.locator('[data-action=focus]').click()
    expect(c.locator('.task.checked')).to_have_count(1)
    idle(c)
    c.screenshot(path=directory/'completed.png')
    c.locator('.task.checked .check').click()
    expect(c.locator('.next-task h3')).to_have_text('Préparer mon cartable')
    idle(c)
    p.locator('#nav a[href="#planner"]').click()
    start_date=p.locator('#plan-first')
    end_date=p.locator('#plan-last')
    expect(start_date).to_be_visible()
    idle(p)
    start_date.fill('2028-02-29')
    idle(p)
    expect(end_date).to_have_value('2028-02-29')
    for invalid in ['2028-02-28','2029-03-02']:
        end_date.fill(invalid)
        assert not end_date.evaluate('n=>n.validity.valid')
        # A single Tab can move between native date segments without a blur.
        start_date.focus()
        expect(end_date).to_have_value('2028-02-29')
    p.locator('[data-span="31"]').click()
    expect(p.locator('[data-calendar-day]')).to_have_count(29)
    idle(p)
    assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')
    p.screenshot(path=directory/'february.png',full_page=True)
    p.locator('#plan-add-event').click()
    expect(p.locator('#editor')).to_be_visible()
    p.keyboard.press('Escape')
    assert not errors,errors
    print('Daily workspace PASS')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        uid,token=seed_accounts(Path(tmp))
        process,url=start_server(Path(tmp))
        try:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'))
            run(browser,url,uid,token)
            browser.close()
        finally:
            process.terminate()
            process.wait(timeout=10)
