"""Local browser smoke test; uses a temporary DB and real HTTP server."""
import os, tempfile, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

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
                p.set_viewport_size({'width':1280,'height':900})
                p.get_by_role('button',name='Déconnexion').click();p.get_by_label('Identifiant').fill('alex');p.get_by_label('Mot de passe').fill('child-secret-123');p.get_by_role('button',name='Se connecter').click();p.get_by_role('heading',name='Bonjour Alex').wait_for();p.set_viewport_size({'width':390,'height':844});p.get_by_role('heading',name='Préparer mon cartable').wait_for();assert not p.get_by_role('link',name='Comptes').count()
                if os.getenv('SCREEN_DIR'):p.screenshot(path=os.path.join(os.environ['SCREEN_DIR'],'KidOnTrack-enfant.png'),full_page=True)
                p.get_by_role('button',name='Terminer : Préparer mon cartable').click();p.get_by_role('button',name='Annuler : Préparer mon cartable').wait_for();p.reload();p.get_by_role('button',name='Annuler : Préparer mon cartable').wait_for();assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')
                assert not errors,errors;browser.close();print('Browser smoke test: PASS (desktop, mobile, admin CRUD, child completion, reload)')
        finally:server.terminate();server.wait(timeout=10)
if __name__=='__main__':
    main()
    subprocess.run([sys.executable, '-m', 'tests.browser_installation'],
                   cwd=Path(__file__).resolve().parents[1], check=True)
