"""Local browser smoke test; uses a temporary DB and real HTTP server."""
import os, tempfile, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

def check_device_revocation(browser, child, errors):
    # Embedded clients can silently dismiss window.confirm. Use the real
    # online API and a second cookie jar to observe loss of access.
    base = 'http://127.0.0.1:18776'
    session = next(d for d in child.request.get(base + '/api/devices').json() if d['current'])
    second = browser.new_context()
    login = second.request.post(base + '/api/login', headers={'X-KidOnTrack': '1'},
                                data={'username': 'alex', 'password': 'child-secret-123',
                                      'device_name': session['device_name']})
    assert login.status == 200
    parent = browser.new_page(locale='fr-BE', viewport={'width': 360, 'height': 740},
                              service_workers='block')
    parent.on('pageerror', lambda e: errors.append(str(e)))
    parent.add_init_script('window.confirm = () => false')
    parent.goto(child.url.split('#')[0])
    parent.locator('#username').fill('admin')
    parent.locator('#password').fill('parent-secret-123')
    parent.locator('#login button').click()
    parent.locator('#nav-more').click()
    parent.get_by_role('link', name='Appareils', exact=True).click()
    siblings = parent.locator('.task.row').filter(has_text='Alex')
    revoke = parent.locator('[data-revoke="' + session['device_id'] + '"]')
    row = siblings.filter(has=revoke)
    revoke.wait_for()
    assert len(set(siblings.locator('h3').all_inner_texts())) == 2
    target = '/api/devices/' + session['device_id']
    writes = []
    parent.on('request', lambda r: writes.append(r.url) if r.method == 'DELETE' else None)
    revoke.click()
    dialog = parent.get_by_role('dialog', name='Révoquer cette session ?')
    dialog.wait_for(timeout=4000)
    assert 'Alex' in dialog.inner_text() and row.locator('h3').inner_text() in dialog.inner_text()
    assert dialog.locator('#cancel').evaluate('(b) => b === document.activeElement')
    assert dialog.evaluate('(d) => d.scrollWidth <= d.clientWidth')
    if os.getenv('SCREEN_DIR'):
        parent.screenshot(path=os.path.join(os.environ['SCREEN_DIR'],'KidOnTrack-revoke.png'))
    dialog.get_by_role('button', name='Annuler').click()
    dialog.wait_for(state='hidden')
    assert not writes
    assert child.request.get(base + '/api/me').status == 200
    revoke.click()
    confirm = dialog.get_by_role('button', name='Révoquer', exact=True)
    # A refused request must not remove the row or report success.
    pending = []
    parent.route('**' + target, lambda route: pending.append(route), times=1)
    with parent.expect_request('**' + target):
        confirm.click()
    assert confirm.is_disabled() and dialog.locator('#cancel').is_disabled()
    parent.keyboard.press('Escape')
    assert dialog.is_visible()
    pending[0].fulfill(status=403, json={'detail': 'Accès interdit'})
    dialog.get_by_text('Accès interdit', exact=True).wait_for()
    assert dialog.locator('#cancel').is_enabled()
    assert row.is_visible() and child.request.get(base + '/api/me').status == 200
    assert writes == [base + target]
    writes.clear()
    confirm.click()
    row.wait_for(state='detached')
    assert writes == [base + target]
    assert child.request.get(base + '/api/me').status == 401
    child.reload()
    child.locator('#login').wait_for()
    assert parent.request.get(base + '/api/me').status == 200
    assert second.request.get(base + '/api/me').status == 200
    second.close()
    parent.locator('.task.row').filter(has_text='Cet appareil').locator('[data-revoke]').click()
    assert 'Cet appareil' in dialog.inner_text()
    confirm.click()
    parent.locator('#login').wait_for()
    assert parent.request.get(base + '/api/me').status == 401
    parent.close()
    print('Mobile device revocation PASS (cancel, refusal, same-name sessions, current device)')


def check_visible_actions(page):
    """Run with browser prompts suppressed, including a review on top of a form."""
    page.evaluate("""() => {
        window.confirm = () => false;
        window.prompt = () => null;
        window.alert = () => {};
    }""")
    trigger = page.locator('[data-action="archive-routine"]').first
    dialog = page.locator('#action-confirm')
    cancel = dialog.locator('#action-cancel')
    accept = dialog.locator('#action-accept')
    muted = []
    page.on('request', lambda r: muted.append(r.method) if r.method == 'DELETE' else None)
    trigger.click()
    expect(cancel).to_be_focused()
    expect(accept).to_be_enabled()
    expect(dialog.locator('#action-message')).to_contain_text('historique')
    if os.getenv('SCREEN_DIR'):
        page.screenshot(path=os.path.join(os.environ['SCREEN_DIR'],'KidOnTrack-confirm.png'))
    page.keyboard.press('Escape')
    expect(dialog).to_have_count(0)
    expect(trigger).to_be_focused()
    trigger.click()
    page.context.set_offline(True)
    expect(accept).to_be_disabled()
    expect(dialog.locator('#action-server-status')).to_be_in_viewport()
    cancel.click()
    page.context.set_offline(False)
    expect(trigger).to_be_enabled()
    assert muted == []
    page.evaluate("""() => {
        window.written=0;
        showForm('Exemple','<input id="draft" value="Test">',async()=>{
            const question='<img src=x> · '+'A'.repeat(90)+'\\n'+'Matin et soir\\n'.repeat(60);
            if(!await confirmAction($('#editor'),question,'Enregistrer'))return false;
            window.written++;return false;
        });
        toast('Vérifie les dates');
    }""")
    expect(page.locator('#modal #form-notice')).to_be_in_viewport()
    page.locator('#draft').fill('Texte à conserver')
    submit = page.locator('#editor [type=submit]')
    for width, height in ((320, 520), (800, 1280), (1280, 800)):
        page.set_viewport_size(dict(width=width, height=height))
        submit.click()
        expect(cancel).to_be_focused()
        expect(dialog.locator('img')).to_have_count(0)
        assert dialog.evaluate('d => d.scrollWidth <= d.clientWidth')
        for button in (cancel, accept):
            expect(button).to_be_in_viewport(ratio=1)
            assert button.evaluate("""b=>{const r=b.getBoundingClientRect();
                return document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===b}""")
        cancel.click()
        expect(submit).to_be_enabled()
        expect(page.locator('#draft')).to_have_value('Texte à conserver')
        assert page.evaluate('window.written') == 0
    submit.click()
    accept.click()
    expect(submit).to_be_enabled()
    assert page.evaluate('window.written') == 1
    submit.click()
    expect(dialog).to_be_visible()
    page.evaluate("showForm('Autre formulaire','',()=>false)")
    expect(dialog).to_have_count(0)
    assert page.evaluate('window.written') == 1
    page.locator('#cancel').click()
    # Simulate the signed native clients that block secondary windows.
    page.evaluate('window.__kotNativeVerifiedShell=true')
    page.evaluate('''() => {
        showForm('Source','<p><a href="https://www.enseignement.be/calendrier-scolaire" target="_blank">Source</a></p>',()=>false);
    }''')
    page.locator('#editor a').click()
    expect(page.locator('#editor input[readonly]')).to_have_value('https://www.enseignement.be/calendrier-scolaire')
    page.locator('#cancel').click()
    page.evaluate('''() => {
        showForm('Licence','<p><a href="/static/icons/LICENSE.txt" target="_blank">Licence</a></p>',()=>false);
    }''')
    page.locator('#editor a').click()
    expect(page.locator('.local-license')).to_contain_text('Font Awesome')
    page.locator('#cancel').click()
    page.evaluate('delete window.__kotNativeVerifiedShell')
    print('Embedded confirmations PASS (dismissal, offline refusal, layered editor, stale preview)')


def main():
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(os.environ,MYROUTINE_DATA=tmp,MYROUTINE_SECURE_COOKIE='false',PYTHONPATH=str(Path(__file__).resolve().parents[1]))
        subprocess.run([sys.executable,'-c',"from kidontrack import db; db.init(); c=db.connect(); c.execute('INSERT INTO users(username,name,role,password_hash,created_at) VALUES(?,?,?,?,?)',('admin','Parent','parent',db.PH.hash('parent-secret-123'),db.now())); c.commit(); c.close()"],env=env,check=True)
        server=subprocess.Popen([sys.executable,'-m','uvicorn','kidontrack.app:app','--host','127.0.0.1','--port','18776','--no-access-log'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for i in range(100):
                try: urllib.request.urlopen('http://127.0.0.1:18776/api/health',timeout=.5).close();break
                except Exception:time.sleep(.1)
            else: raise RuntimeError('server not started')
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
                p=browser.new_page(locale='fr-BE',viewport={'width':1280,'height':900});errors=[];p.on('pageerror',lambda e: errors.append(str(e)))
                p.goto('http://127.0.0.1:18776/');p.get_by_label('Identifiant').fill('admin');p.get_by_label('Mot de passe').fill('parent-secret-123');p.get_by_role('button',name='Se connecter').click();p.get_by_role('heading',name='Tableau de bord').wait_for()
                p.get_by_role('link',name='Comptes').click();p.get_by_role('button',name='+ Nouveau compte').click();p.get_by_label('Prénom / nom').fill('Alex');p.get_by_label('Identifiant').fill('alex');p.get_by_label('Autoriser la connexion par mot de passe').check();p.get_by_label('Mot de passe parent / facultatif enfant').fill('child-secret-123');p.get_by_role('button',name='Enregistrer').click();p.get_by_role('heading',name='Alex',exact=True).wait_for()
                p.get_by_role('link',name='Tâches',exact=True).click();p.get_by_role('button',name='+ Nouvelle tâche').click();p.get_by_label('Choisir un modèle').select_option('bag');p.get_by_label('Heure limite').fill('19:00');p.get_by_label('Alex',exact=True).check();p.get_by_role('button',name='Enregistrer').click();p.get_by_text('Préparer mon cartable',exact=True).wait_for()
                p.get_by_role('link',name='Aujourd’hui').click();p.get_by_role('heading',name='Tableau de bord').wait_for();p.get_by_role('heading',name='Préparer mon cartable').wait_for()
                if os.getenv('SCREEN_DIR'):p.screenshot(path=os.path.join(os.environ['SCREEN_DIR'],'KidOnTrack-admin.png'),full_page=True)
                p.get_by_role('link',name='Agenda',exact=True).click();p.get_by_role('button',name='Nouvel événement').click();p.get_by_label('Titre',exact=True).fill('Football');p.get_by_label('Heure de début',exact=True).fill('18:30');p.get_by_label('Heure de fin',exact=True).fill('19:30');p.get_by_role('button',name='Enregistrer').click();p.get_by_role('heading',name='Football').wait_for()
                if os.getenv('SCREEN_DIR'):p.screenshot(path=os.path.join(os.environ['SCREEN_DIR'],'KidOnTrack-agenda.png'),full_page=True)
                p.get_by_role('link', name='Routines', exact=True).click()
                p.set_viewport_size({'width':320,'height':520})
                p.locator('[data-action="edit-routine"][data-id=""]').click()
                cancel=p.locator('#cancel')
                cancel.wait_for()
                assert cancel.evaluate("""b=>{const r=b.getBoundingClientRect();
                    return r.top>=0 && r.bottom<=innerHeight && r.height>=44 &&
                        document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===b}""")
                cancel.click()
                p.locator('#modal').wait_for(state='hidden')
                assert not p.locator('#editor').count()
                check_visible_actions(p)
                p.set_viewport_size({'width':1280,'height':900})
                p.get_by_role('button',name='Déconnexion').click();p.get_by_label('Identifiant').fill('alex');p.get_by_label('Mot de passe').fill('child-secret-123');p.get_by_role('button',name='Se connecter').click();p.get_by_role('heading',name='Bonjour Alex').wait_for();p.set_viewport_size({'width':390,'height':844});p.get_by_role('heading',name='Préparer mon cartable').wait_for();assert not p.get_by_role('link',name='Comptes').count()
                if os.getenv('SCREEN_DIR'):p.screenshot(path=os.path.join(os.environ['SCREEN_DIR'],'KidOnTrack-enfant.png'),full_page=True)
                p.get_by_role('button',name='Terminer : Préparer mon cartable').click();p.get_by_role('button',name='Annuler : Préparer mon cartable').wait_for();p.reload();p.get_by_role('button',name='Annuler : Préparer mon cartable').wait_for();assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')
                check_device_revocation(browser, p, errors)
                assert not errors,errors;browser.close();print('Browser smoke test: PASS (desktop, mobile, admin CRUD, child completion, reload)')
        finally:server.terminate();server.wait(timeout=10)
if __name__=='__main__':
    main()
    subprocess.run([sys.executable, '-m', 'tests.browser_installation'],
                   cwd=Path(__file__).resolve().parents[1], check=True)
