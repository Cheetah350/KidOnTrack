import os,tempfile,sqlite3
from datetime import date,timedelta
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from kidontrack import db
from kidontrack import app as module

@pytest.fixture
def clients(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'DATA',tmp_path);monkeypatch.setattr(db,'DB',tmp_path/'app.sqlite3');monkeypatch.setattr(module,'SECURE',False);module.attempts.clear()
    db.init()
    with db.tx(True) as c:
        c.execute('INSERT INTO users(username,name,role,password_hash,created_at) VALUES(?,?,?,?,?)',('admin','Parent','parent',db.PH.hash('parent-secret-123'),db.now()))
    with TestClient(module.app,headers={'X-MyRoutine':'1'}) as p:
        assert p.post('/api/login',json={'username':'admin','password':'parent-secret-123'}).status_code==200
        yield p

def create_child(p,name):
    r=p.post('/api/users',json={'username':name.lower(),'name':name,'password':'child-secret-123'});assert r.status_code==200,r.text;return r.json()['id']

def child(name):
    c=TestClient(module.app,headers={'X-MyRoutine':'1'});assert c.post('/api/login',json={'username':name.lower(),'password':'child-secret-123'}).status_code==200;return c

def make_task(p,ids,**kw):
    d=dict(routine_id=p.get('/api/routines').json()[0]['id'],title='Cartable',start_date=db.today(),user_ids=ids,due_time='18:00');d.update(kw);r=p.post('/api/tasks',json=d);assert r.status_code==200,r.text;return r.json()['id'],d

def items(c,**params): return c.get('/api/occurrences',params=params).json()['items']

def test_auth_and_permissions(clients):
    p=clients; a=create_child(p,'Alex'); b=create_child(p,'Casey'); s=child('Alex'); l=child('Casey')
    assert s.get('/api/users').status_code==403
    tid,_=make_task(p,[a]); o=items(p)[0]
    assert len(items(s))==1 and not items(l)
    assert len(items(s,user_id=b))==1
    assert l.put('/api/occurrences/'+str(o['id']),json={'completed':True}).status_code==403
    assert s.post('/api/tasks',json={}).status_code==403
    assert s.put('/api/occurrences/'+str(o['id']),json={'completed':True}).status_code==200
    assert items(p)[0]['completed_by']==a
    assert s.put('/api/occurrences/'+str(o['id']),json={'completed':False}).status_code==200
    assert not items(p)[0]['completed_at']
    assert p.delete('/api/tasks/'+str(tid),headers={'X-MyRoutine':'0'}).status_code==403
    assert p.delete('/api/tasks/'+str(tid),headers={'Origin':'https://evil.invalid'}).status_code==403
    assert p.post('/api/logout').status_code==200 and p.get('/api/me').status_code==401

def test_shared_rotation_history(clients):
    p=clients;a=create_child(p,'Alex');b=create_child(p,'Casey');s=child('Alex');l=child('Casey')
    tid,d=make_task(p,[a,b],mode='shared'); o=items(s)[0];assert items(l)[0]['id']==o['id']
    assert s.put('/api/occurrences/'+str(o['id']),json={'completed':True}).status_code==200
    assert items(l)[0]['completed_at'];assert l.put('/api/occurrences/'+str(o['id']),json={'completed':False}).status_code==403
    d['title']='Nouveau titre';assert p.put('/api/tasks/'+str(tid),json=d).status_code==200;assert items(s)[0]['title']=='Cartable'
    assert p.delete('/api/tasks/'+str(tid)).status_code==200;assert items(s)[0]['completed_at']
    rot,_=make_task(p,[a,b],title='Table',mode='rotation');today=db.today();tom=(date.fromisoformat(today)+timedelta(days=1)).isoformat()
    with db.tx(True) as c:
        db.sync_day(c,tom)
        rows=c.execute('SELECT o.day,u.user_id FROM occurrences o JOIN occurrence_users u ON u.occurrence_id=o.id WHERE o.task_id=? ORDER BY o.day',(rot,)).fetchall()
        assert len(rows)==2 and rows[0]['user_id']!=rows[1]['user_id']

def test_recurrence_edit_personal(clients):
    p=clients;a=create_child(p,'Alex');s=child('Alex');tid,d=make_task(p,[a],recurrence='weekly',days=[date.fromisoformat(db.today()).weekday()]);o=items(s)[0]
    d['title']='Gym';d['due_time']='20:00';assert p.put('/api/tasks/'+str(tid),json=d).status_code==200;assert items(s)[0]['title']=='Gym';assert items(s)[0]['id']==o['id']
    assert p.delete('/api/tasks/'+str(tid)).status_code==200;assert not items(s)
    assert s.post('/api/personal',json={'title':'Interro','routine_id':d['routine_id'],'day':db.today()}).status_code==200;assert items(s)[0]['title']=='Interro'
    assert s.get('/api/occurrences',params={'day':'2099-01-01'}).status_code==400

def test_backup_reset(clients,tmp_path):
    p=clients;a=create_child(p,'Alex');s=child('Alex');make_task(p,[a]);r=p.post('/api/backup');assert r.status_code==200
    b=tmp_path/'copy.sqlite3';b.write_bytes(r.content)
    c=sqlite3.connect(b);assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok';assert c.execute('SELECT count(*) FROM sessions').fetchone()[0]==0;assert c.execute('SELECT count(*) FROM tasks').fetchone()[0]==1;c.close()
    u=next(x for x in p.get('/api/users').json() if x['id']==a);u['password']='different-secret';assert p.put('/api/users/'+str(a),json=u).status_code==200;assert s.get('/api/me').status_code==401

def test_weekly_rotation_math():
    t={'start_date':'2026-11-30','end_date':None,'recurrence':'weekly','days':'0,2,4'}
    assert db.rotation_index(t,date(2026,12,4))==2
    assert db.rotation_index(t,date(2026,12,7))==3
    assert not db.eligible(t,date(2026,12,1))

def test_static_and_health(clients):
    p=clients
    for path in ['/','/static/app.js','/static/style.css','/manifest.webmanifest','/sw.js','/static/icon-192.png','/static/icon-512.png']:
        r=p.get(path);assert r.status_code==200,path;assert r.headers['X-Content-Type-Options']=='nosniff'
    health=p.get('/api/health').json()
    assert health['application']=='KidOnTrack' and health['status']=='ok' and health['version']==module.__version__
    assert p.get('/api/me').headers['Cache-Control']=='no-store'

def test_restore_and_reopen(clients,tmp_path,monkeypatch):
    from kidontrack import cli
    import sys
    p=clients;a=create_child(p,'Alex');make_task(p,[a]);b=tmp_path/'restore.sqlite3';b.write_bytes(p.post('/api/backup').content)
    make_task(p,[a],title='Après sauvegarde');assert len(items(p))==2
    monkeypatch.setattr(sys,'argv',['cli','restore',str(b)]);cli.main()
    assert p.get('/api/me').status_code==401
    assert p.post('/api/login',json={'username':'admin','password':'parent-secret-123'}).status_code==200
    assert len(items(p))==1
    db.init();assert len(items(p))==1

def test_pairing_permissions_expiration_and_revocation(clients,monkeypatch):
    p=clients; a=create_child(p,'Alex'); b=create_child(p,'Casey'); s=child('Alex')
    assert p.post('/api/pairing',json={'user_id':a}).status_code==409
    monkeypatch.setattr(module,'SECURE',True);monkeypatch.setenv('MYROUTINE_ORIGIN','https://testserver')
    assert s.post('/api/pairing',json={'user_id':a}).status_code==403
    assert p.post('/api/pairing',json={'user_id':1}).status_code==404
    r=p.post('/api/pairing',json={'user_id':a});assert r.status_code==200,r.text
    token=r.json()['token'];assert r.json()['qr'].startswith('data:image/svg+xml;base64,')
    assert r.json()['url']=='https://testserver/#pair='+token
    with db.tx() as c:
        assert c.execute('SELECT token_hash FROM pairing_tokens').fetchone()[0]==db.digest(token)
    with TestClient(module.app,base_url='https://testserver',headers={'X-KidOnTrack':'1'}) as paired:
        r=paired.post('/api/pairing/redeem',json={'token':token,'device_name':'Tablet'});assert r.status_code==200,r.text
        assert 'Secure' in r.headers['set-cookie'] and 'HttpOnly' in r.headers['set-cookie']
        assert paired.get('/api/me').json()['user']['id']==a
        assert paired.get('/api/users').status_code==403
        assert paired.post('/api/pairing/redeem',json={'token':token}).status_code==400
        ds=paired.get('/api/devices').json();assert all(d['user_id']==a for d in ds)
        assert all('token_hash' not in d for d in ds)
        device=next(d['device_id'] for d in ds if d['device_name']=='Tablet')
        l=child('Casey') if not module.SECURE else TestClient(module.app,base_url='https://testserver',headers={'X-KidOnTrack':'1'})
        assert l.post('/api/login',json={'username':'casey','password':'child-secret-123'}).status_code==200
        assert l.delete('/api/devices/'+device).status_code==403
        assert p.delete('/api/devices/'+device).status_code==200
        assert paired.get('/api/me').status_code==401
    token=p.post('/api/pairing',json={'user_id':b}).json()['token']
    with db.tx(True) as c:c.execute("UPDATE pairing_tokens SET expires_at='2000-01-01T00:00:00+00:00'")
    assert p.post('/api/pairing/redeem',json={'token':token}).status_code==400
    token=p.post('/api/pairing',json={'user_id':b}).json()['token']
    assert p.delete('/api/pairing/'+str(b)).status_code==200
    assert p.post('/api/pairing/redeem',json={'token':token}).status_code==400

def test_preferences_preserve_tasks(clients):
    p=clients;a=create_child(p,'Alex');s=child('Alex');make_task(p,[a],title='Aujourd’hui');oid=items(s)[0]['id']
    assert s.put('/api/preferences',json={'language':'nl'}).status_code==200
    assert s.get('/api/me').json()['user']['language']=='nl'
    assert p.get('/api/me').json()['user']['language']=='fr'
    assert items(s)[0]['title']=='Aujourd’hui' and items(s)[0]['id']==oid
    assert s.put('/api/preferences',json={'language':'xx'}).status_code==422
    for lang in ['fr','nl','en','de']: assert p.get('/static/locales/'+lang+'.json').status_code==200

def test_migrate_real_v1(tmp_path,monkeypatch):
    import importlib.util,sys
    # Original schema fixture extracted unmodified from the previous release.
    monkeypatch.setattr(db,'DATA',tmp_path);monkeypatch.setattr(db,'DB',tmp_path/'myroutine.sqlite3')
    with db.tx(True) as c:
        c.executescript((Path(__file__).parent/'schema-v1.sql').read_text())
        c.execute("INSERT INTO users(id,username,name,role,password_hash,created_at) VALUES(7,'admin','Parent','parent','hash',?)",(db.now(),))
        c.execute("INSERT INTO users(id,username,name,role,password_hash,created_at) VALUES(8,'alex','Alex','child','hash',?)",(db.now(),))
        c.execute("INSERT INTO routines(id,name) VALUES(12,'Matin personnalisé')")
        c.execute("INSERT INTO tasks(id,routine_id,title,recurrence,start_date,mode) VALUES(15,12,'Cartable','daily',?,'individual')",(db.today(),))
        c.execute('INSERT INTO assignments VALUES(15,8)');db.sync_day(c,db.today())
        c.execute('UPDATE occurrences SET completed_at=?,completed_by=8',(db.now(),))
        c.execute("INSERT INTO sessions VALUES('abc',8,'2099-01-01')")
        c.execute('PRAGMA user_version=1')
    db.init();db.init()
    with db.tx() as c:
        assert c.execute('PRAGMA user_version').fetchone()[0] == 21
        assert c.execute('SELECT COUNT(*) FROM material_catalog').fetchone()[0] == 0
        assert c.execute('SELECT COUNT(*) FROM structured_packing_models').fetchone()[0] == 0
        assert c.execute('SELECT COUNT(*) FROM structured_packing_lines').fetchone()[0] == 0
        assert c.execute('SELECT count(*) FROM weather_homes').fetchone()[0] == 0
        assert c.execute('SELECT count(*) FROM weather_cache').fetchone()[0] == 0
        assert c.execute('SELECT language FROM users WHERE id=8').fetchone()[0]=='fr'
        assert c.execute('SELECT title,completed_by FROM occurrences').fetchone()[:]==('Cartable',8)
        assert c.execute('SELECT name FROM routines WHERE id=12').fetchone()[0]=='Matin personnalisé'
        assert c.execute('SELECT device_id FROM sessions').fetchone()[0]
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchall()

def test_locales_keys_and_no_user_translation():
    import json,re
    root=Path(__file__).parents[1]/'kidontrack/static';manifest=json.loads((root/'locales/manifest.json').read_text());ds=[json.loads((root/'locales'/f"{l['code']}.json").read_text()) for l in manifest['languages']]
    assert all(d.keys()==ds[0].keys() for d in ds)
    assert all(v.strip() for d in ds for v in d.values())
    keys=set(re.findall(r'''tr\((?:"([^"]+)"|'([^']+)')\)''',(root/'app.js').read_text()))
    assert all((a or b) in ds[0] for a,b in keys)

def test_passwordless_permanent_child_association(clients,monkeypatch):
    p=clients
    r=p.post('/api/users',json={'username':'nopass','name':'No Password','role':'child'})
    assert r.status_code==200,r.text
    uid=r.json()['id']
    assert p.post('/api/users',json={'username':'parent2','name':'Parent 2','role':'parent'}).status_code==400
    stranger=TestClient(module.app,headers={'X-KidOnTrack':'1'})
    assert stranger.post('/api/login',json={'username':'nopass','password':'nopass'}).status_code==401
    monkeypatch.setattr(module,'SECURE',True);monkeypatch.setenv('MYROUTINE_ORIGIN','https://testserver')
    invite=p.post('/api/pairing',json={'user_id':uid}).json()
    paired=TestClient(module.app,base_url='https://testserver',headers={'X-KidOnTrack':'1'})
    response=paired.post('/api/pairing/redeem',json={'token':invite['token'],'device_name':'Tablet'})
    assert response.status_code==200,response.text
    assert response.json()['paired'] is True
    assert 'Max-Age=31536000' in response.headers['set-cookie']
    token=paired.cookies.get(module.COOKIE)
    with db.tx() as c:
        row=c.execute('SELECT paired,expires_at FROM sessions WHERE token_hash=?',(db.digest(token),)).fetchone()
        assert row[:]==(1,module.PAIRED_EXP)
    module.tick();db.init()
    response=paired.get('/api/me')
    assert response.status_code==200 and response.json()['paired'] is True
    assert 'Max-Age=31536000' in response.headers['set-cookie']
    ds=paired.get('/api/devices').json(); assert ds[0]['paired']==1
    assert p.delete('/api/devices/'+ds[0]['device_id']).status_code==200
    assert paired.get('/api/me').status_code==401
    # Re-pair without recreating the child profile.
    invite=p.post('/api/pairing',json={'user_id':uid}).json()
    assert paired.post('/api/pairing/redeem',json={'token':invite['token']}).status_code==200
    assert paired.get('/api/me').json()['user']['id']==uid


def test_multilingual_catalog_snapshots(clients):
    p=clients;uid=create_child(p,'Alex')
    t,body=make_task(p,[uid],title='Vider le lave-vaisselle',catalog_key='dishwasher')
    occurrence=items(p)[0]
    assert occurrence['catalog_key']=='dishwasher'
    assert p.put('/api/occurrences/'+str(occurrence['id']),json={'completed':True}).status_code==200
    body.update(title='Nouvelle tâche personnelle',catalog_key=None)
    assert p.put('/api/tasks/'+str(t),json=body).status_code==200
    assert items(p)[0]['catalog_key']=='dishwasher' and items(p)[0]['title']=='Vider le lave-vaisselle'
    body.update(title='Custom',catalog_key='invalid')
    assert p.put('/api/tasks/'+str(t),json=body).status_code==422
    data=p.get('/static/catalog.json').json()
    assert len(data['tasks'])==60 and len(data['courses'])==26
    for item in data['tasks']+data['courses']:
        assert set(item['labels'])=={x['code'] for x in p.get('/static/locales/manifest.json').json()['languages']}
        assert (module.STATIC/'icons'/(item['svg']+'.svg')).is_file()

def test_disable_legacy_password_keeps_paired_device(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');old=child('Alex')
    monkeypatch.setattr(module,'SECURE',True);monkeypatch.setenv('MYROUTINE_ORIGIN','https://testserver')
    token=p.post('/api/pairing',json={'user_id':uid}).json()['token']
    paired=TestClient(module.app,base_url='https://testserver',headers={'X-KidOnTrack':'1'})
    assert paired.post('/api/pairing/redeem',json={'token':token}).status_code==200
    u=next(x for x in p.get('/api/users').json() if x['id']==uid);u['password_login']=False
    assert p.put('/api/users/'+str(uid),json=u).status_code==200
    assert old.get('/api/me').status_code==401
    assert paired.get('/api/me').status_code==200
    assert old.post('/api/login',json={'username':'alex','password':'child-secret-123'}).status_code==401
    u['password_login']=True
    assert p.put('/api/users/'+str(uid),json=u).status_code==400


@pytest.mark.parametrize('stage',['copy','sanitize','response','success'])
def test_web_backup_private_directory_cleanup(clients,tmp_path,monkeypatch,stage):
    root=db.DB.parent/module.backup_staging.NAME
    assert root.is_dir()
    def fail(*args,**kwargs): raise RuntimeError('synthetic backup failure')
    if stage=='copy': monkeypatch.setattr(db,'backup_to',fail)
    if stage=='sanitize': monkeypatch.setattr(db,'invalidate_credentials',fail)
    if stage=='response': monkeypatch.setattr(module.backup_export,'OwnedBackupResponse',fail)
    if stage=='success':
        assert clients.post('/api/backup').status_code==200
    else:
        with pytest.raises(RuntimeError,match='synthetic backup failure'):
            clients.post('/api/backup')
    assert {p.name for p in root.iterdir()}=={'.owner-lock'}


def test_rotation_member_skips_unavailable_without_changing_phase():
    task={'start_date':'2026-11-30','recurrence':'daily'}
    assert db.rotation_member(task,date(2026,11,30),None,[1,2,3],[2,3])==2
    assert db.rotation_member(task,date(2026,12,1),None,[1,2,3],[1,3])==3
    assert db.rotation_member(task,date(2026,12,2),None,[1,2,3],[1,2])==1
    assert db.rotation_member(task,date(2026,12,3),None,[1,2,3],[]) is None


def test_v15_structured_material_migration_preserves_legacy(clients):
    p=clients
    uid=create_child(p,'Alex')
    template=p.post('/api/family/packing-templates',json={'name':'Legacy','items':['Bottle']}).json()
    with db.tx(True) as c:
        # Reconstruct the pre-V16 schema on this isolated synthetic database.
        c.execute('DROP TABLE event_checklist_history')
        c.execute('DROP TABLE event_checklist_lines')
        c.execute('DROP TABLE event_checklists')
        c.execute('DROP TABLE transfer_checklist_history')
        c.execute('DROP TABLE transfer_checklist_lines')
        c.execute('DROP TABLE transfer_checklists')
        c.execute('DROP TABLE structured_packing_lines')
        c.execute('DROP TABLE structured_packing_models')
        c.execute('DROP TABLE material_catalog')
        c.execute('PRAGMA user_version=15')
        before=[tuple(r) for r in c.execute('SELECT * FROM users ORDER BY id')]
    db.init();db.init()
    with db.tx(snapshot=True) as c:
        assert c.execute('PRAGMA user_version').fetchone()[0]==21
        assert [tuple(r) for r in c.execute('SELECT * FROM users ORDER BY id')]==before
        assert c.execute('SELECT COUNT(*) FROM material_catalog').fetchone()[0]==0
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
    assert p.get('/api/family/packing-templates').json()==[template]
    assert p.get('/api/family/structured-packing/materials').json()==[]
    assert p.get('/api/family/structured-packing/models').json()==[]


def test_v16_to_v17_keeps_structured_models(clients):
    p=clients
    base='/api/family/structured-packing'
    item=p.post(base+'/materials',json={'name':'Bottle','category':'Sport'}).json()
    model=p.post(base+'/models',json={'name':'Camp','lines':[
        {'material_id':item['id'],'material_revision':item['revision'],'quantity':2}]}).json()
    with db.tx(True) as c:
        c.execute('DROP TABLE event_checklist_history')
        c.execute('DROP TABLE event_checklist_lines')
        c.execute('DROP TABLE event_checklists')
        c.execute('DROP TABLE transfer_checklist_history')
        c.execute('DROP TABLE transfer_checklist_lines')
        c.execute('DROP TABLE transfer_checklists')
        c.execute('PRAGMA user_version=16')
    db.init();db.init()
    with db.tx(snapshot=True) as c:
        assert c.execute('PRAGMA user_version').fetchone()[0]==21
        assert c.execute('SELECT COUNT(*) FROM transfer_checklists').fetchone()[0]==0
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
    assert p.get(base+'/models/'+str(model['id'])).json()==model


def test_v17_to_v18_keeps_structured_models_and_legacy_templates(clients):
    p=clients
    base='/api/family/structured-packing'
    item=p.post(base+'/materials',json={'name':'Bottle','category':'Sport'}).json()
    model=p.post(base+'/models',json={'name':'Camp','lines':[
        {'material_id':item['id'],'material_revision':item['revision'],'quantity':2}]}).json()
    legacy=p.post('/api/family/packing-templates',json={'name':'Legacy','items':['Bottle']}).json()
    with db.tx(True) as c:
        c.execute('DROP TABLE event_checklist_history')
        c.execute('DROP TABLE event_checklist_lines')
        c.execute('DROP TABLE event_checklists')
        c.execute('PRAGMA user_version=17')
    db.init();db.init()
    with db.tx(snapshot=True) as c:
        assert c.execute('PRAGMA user_version').fetchone()[0]==21
        assert c.execute('SELECT COUNT(*) FROM event_checklists').fetchone()[0]==0
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
    assert p.get(base+'/models/'+str(model['id'])).json()==model
    assert p.get('/api/family/packing-templates').json()==[legacy]


def test_v18_to_v19_restore_keeps_structured_model_and_snapshot(clients,tmp_path,monkeypatch):
    from kidontrack import cli
    import sys
    p=clients
    base='/api/family/structured-packing'
    item=p.post(base+'/materials',json={'name':'Bottle','category':'Sport'}).json()
    model=p.post(base+'/models',json={'name':'Camp','lines':[
        {'material_id':item['id'],'material_revision':item['revision'],'quantity':2}]}).json()
    uid=create_child(p,'Migration')
    from datetime import datetime,timezone,timedelta
    from kidontrack.transfer_checklists import stamp
    at=stamp(datetime.now(timezone.utc)+timedelta(days=2))
    home_ids=[]
    for name in ('A','B'):
        response=p.post('/api/planner/homes',json={'child_id':uid,'name':name})
        assert response.status_code==200,response.text
        home_ids.append(response.json()['id'])
    with db.tx(True) as c:
        sid=c.execute("""INSERT INTO transfer_checklists(child_id,at,from_home_id,to_home_id,from_name,to_name,
            model_id,model_revision,model_name,created,context_revision)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(uid,at,*home_ids,'A','B',model['id'],model['revision'],model['name'],at,0)).lastrowid
        c.execute("""INSERT INTO transfer_checklist_lines(checklist_id,material_id,position,name,category,quantity,checked)
            VALUES(?,?,?,?,?,?,?)""",(sid,item['id'],0,item['name'],item['category'],2,1))
        c.execute('ALTER TABLE transfer_checklists DROP COLUMN context_revision')
        c.execute('PRAGMA user_version=18')
    db.init();db.init()
    with db.tx(snapshot=True) as c:
        assert c.execute('PRAGMA user_version').fetchone()[0]==21
        assert 'context_revision' in {row[1] for row in c.execute('PRAGMA table_info(transfer_checklists)')}
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
    backup=tmp_path/'current.sqlite3'
    response=p.post('/api/backup');assert response.status_code==200,response.text
    backup.write_bytes(response.content)
    monkeypatch.setattr(sys,'argv',['cli','restore',str(backup)]);cli.main()
    assert p.get('/api/me').status_code==401
    assert p.post('/api/login',json={'username':'admin','password':'parent-secret-123'}).status_code==200
    assert p.get(base+'/models/'+str(model['id'])).json()==model
    with db.tx(snapshot=True) as c:
        row=c.execute('SELECT context_revision FROM transfer_checklists WHERE id=?',(sid,)).fetchone()
        assert row[0] is None
        assert tuple(c.execute('SELECT quantity,checked FROM transfer_checklist_lines WHERE checklist_id=?',(sid,)).fetchone())==(2,1)
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchall()

def test_v19_to_v20_policies_preserve_existing_data_and_restore(clients,tmp_path,monkeypatch):
    from kidontrack import cli, transfer_rules, annual_policies
    import sys,json
    p=clients;uid=create_child(p,'Migration')
    homes=[p.post('/api/planner/homes',json={'child_id':uid,'name':name}).json()['id'] for name in ('A','B')]
    with db.tx(True) as c:
        c.execute('DROP TABLE annual_policies')
        c.execute('DROP TABLE transfer_rules')
        c.execute('PRAGMA user_version=19')
    db.init();db.init()
    with db.tx(True) as c:
        assert c.execute('PRAGMA user_version').fetchone()[0]==21
        assert c.execute('SELECT name FROM users WHERE id=?',(uid,)).fetchone()[0]=='Migration'
        c.execute('INSERT INTO transfer_rules(child_id,from_home_id,to_home_id,data) VALUES(?,?,?,NULL)',(uid,*homes))
        c.execute("INSERT INTO annual_policies(child_id,title,source,data,enabled) VALUES(?,'Break','[]',?,0)",(uid,json.dumps({'home_a':homes[0],'home_b':homes[1]})))
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
    backup=tmp_path/'v20.sqlite3'
    response=p.post('/api/backup');assert response.status_code==200,response.text
    backup.write_bytes(response.content)
    monkeypatch.setattr(sys,'argv',['cli','restore',str(backup)]);cli.main()
    assert p.get('/api/me').status_code==401
    with db.tx(snapshot=True) as c:
        assert c.execute('PRAGMA user_version').fetchone()[0]==21
        assert c.execute('SELECT COUNT(*) FROM transfer_rules WHERE child_id=?',(uid,)).fetchone()[0]==1
        assert c.execute('SELECT COUNT(*) FROM annual_policies WHERE child_id=? AND enabled=0',(uid,)).fetchone()[0]==1
        assert not c.execute('PRAGMA foreign_key_check').fetchall()

def test_v20_to_v21_migration_and_restore_preserve_history_and_checks(clients,tmp_path,monkeypatch):
    from kidontrack import cli, custody_history, planner
    from datetime import datetime, time, timezone
    import sys
    p=clients;uid=create_child(p,'Migration21')
    retained_locale=create_child(p,'Locale21')
    base='/api/family/structured-packing'
    item=p.post(base+'/materials',json={'name':'Bottle','category':'Sport'}).json()
    model=p.post(base+'/models',json={'name':'Camp','lines':[
        {'material_id':item['id'],'material_revision':item['revision'],'quantity':2}]}).json()
    day=date.fromisoformat(db.today())+timedelta(days=2)
    at=planner.local(day,time(12),db.TZ).astimezone(timezone.utc).isoformat(timespec='microseconds')
    homes=[p.post('/api/planner/homes',json={'child_id':uid,'name':name}).json()['id'] for name in ('A','B')]
    event={'child_id':uid,'title':'Training','kind':'activity','repeat':{'start':day.isoformat()},
           'start_time':'12:00','end_time':'13:00','end_day_offset':0}
    response=p.post('/api/planner/series',json=event);assert response.status_code==200,response.text
    eid=response.json()['id']
    rule={'child_id':uid,'home_id':homes[0],'repeat':{'start':day.isoformat()},
          'start_time':'07:00','end_time':'18:00','end_day_offset':0}
    response=p.post('/api/planner/custody',json=rule);assert response.status_code==200,response.text
    tables=('material_catalog','structured_packing_lines','event_checklist_lines','transfer_checklist_lines')
    with db.tx(True) as c:
        event_id=c.execute("""INSERT INTO event_checklists(event_id,child_id,day,at,title,event_revision,
            model_id,model_revision,model_name,created,revision) VALUES(?,?,?,?,?,?,?,?,?,?,2)""",
            (eid,uid,day.isoformat(),at,'Training','synthetic',model['id'],model['revision'],model['name'],at)).lastrowid
        transfer_id=c.execute("""INSERT INTO transfer_checklists(child_id,at,from_home_id,to_home_id,from_name,to_name,
            model_id,model_revision,model_name,created,context_revision,revision) VALUES(?,?,?,?,?,?,?,?,?,?,?,2)""",
            (uid,at,*homes,'A','B',model['id'],model['revision'],model['name'],at,0)).lastrowid
        for table,sid in (('event',event_id),('transfer',transfer_id)):
            c.execute(f"""INSERT INTO {table}_checklist_lines(checklist_id,material_id,position,name,category,quantity,checked)
                VALUES(?,?,?,?,?,?,1)""",(sid,item['id'],0,item['name'],item['category'],2))
            c.execute(f"""INSERT INTO {table}_checklist_history(checklist_id,material_id,checked,actor_id,changed,revision)
                VALUES(?,?,1,?,?,2)""",(sid,item['id'],uid,at))
        # Reconstruct a populated V20 fixture, removing every V21 addition.
        for table in custody_history.TABLES:
            for action in ('insert','update','delete'):
                c.execute(f'DROP TRIGGER kot_history_{table}_{action}')
        c.execute('DROP TRIGGER kot_history_event_owner')
        c.execute('DROP TABLE custody_versions')
        c.execute('DROP TABLE custody_history_meta')
        for table in tables:c.execute(f'ALTER TABLE {table} DROP COLUMN usage')
        c.execute('UPDATE users SET language=? WHERE id=?',('ga',uid))
        c.execute('UPDATE users SET language=? WHERE id=?',('es',retained_locale))
        c.execute('PRAGMA user_version=20')
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
        original={table:[tuple(row) for row in c.execute(f'SELECT * FROM {table} ORDER BY rowid')]
                  for table in (*tables,'event_checklist_history','transfer_checklist_history','homes','custody','events')}
    db.init()
    def verify(c):
        assert c.execute('PRAGMA user_version').fetchone()[0]==21
        assert c.execute('SELECT language FROM users WHERE id=?',(uid,)).fetchone()[0]=='en'
        assert c.execute('SELECT language FROM users WHERE id=?',(retained_locale,)).fetchone()[0]=='es'
        for table,rows in original.items():
            actual=[tuple(row) for row in c.execute(f'SELECT * FROM {table} ORDER BY rowid')]
            assert actual==([row+('individual',) for row in rows] if table in tables else rows)
        baseline=c.execute('SELECT baseline FROM custody_history_meta WHERE id=1').fetchone()[0]
        versions=[tuple(row) for row in c.execute('SELECT * FROM custody_versions ORDER BY id')]
        assert baseline and versions and all(row[5]==baseline for row in versions)
        assert {row[2] for row in versions} >= {'homes','custody','events'}
        result=custody_history.reconstruct(c,uid,datetime.fromisoformat(at),datetime.fromisoformat(baseline),planner)
        assert result['home_id']==homes[0]
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
        return baseline,versions
    with db.tx(snapshot=True) as c:expected=verify(c)
    db.init()
    with db.tx(snapshot=True) as c:assert verify(c)==expected
    backup=tmp_path/'v21.sqlite3'
    response=p.post('/api/backup');assert response.status_code==200,response.text
    backup.write_bytes(response.content)
    monkeypatch.setattr(sys,'argv',['cli','restore',str(backup)]);cli.main()
    assert p.get('/api/me').status_code==401
    with db.tx(snapshot=True) as c:assert verify(c)==expected

def test_native_backup_chunks_auth_and_restore(clients,tmp_path):
    p=clients
    a=create_child(p,'Alex');make_task(p,[a])
    s=child('Alex')
    assert s.post('/api/backup/native/start').status_code==403
    r=p.post('/api/backup/native/start');assert r.status_code==200,r.text
    meta=r.json();root='/api/backup/native/'+meta['ticket']
    assert s.get(root+'/0').status_code==403
    assert p.get(root+'/1').status_code==416
    from fastapi.testclient import TestClient
    other=TestClient(module.app,headers={'X-MyRoutine':'1'})
    assert other.post('/api/login',json={'username':'admin','password':'parent-secret-123'}).status_code==200
    assert other.get(root+'/0').status_code==404
    assert other.delete(root).status_code==404
    path=tmp_path/'native-copy.sqlite3'
    with path.open('wb') as out:
        for offset in range(0,meta['size'],meta['chunk_size']):
            r=p.get(root+'/'+str(offset));assert r.status_code==200,r.text
            assert len(r.content)==min(meta['chunk_size'],meta['size']-offset)
            out.write(r.content)
    assert p.delete(root).status_code==200
    assert p.get(root+'/0').status_code==404
    with sqlite3.connect(path) as c:
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert c.execute('SELECT count(*) FROM sessions').fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM tasks').fetchone()[0]==1


def test_recovery_credentials_bound_to_existing_account(clients,monkeypatch):
    p=clients; a=create_child(p,'Alex'); b=create_child(p,'Casey')
    # Parent password may recover only the exact full parent.
    other=TestClient(module.app,headers={'X-MyRoutine':'1'})
    assert other.post('/api/login',json={'username':'admin','password':'parent-secret-123','recovery_user_id':a}).status_code==401
    assert other.get('/api/me').status_code==401
    assert other.post('/api/login',json={'username':'admin','password':'parent-secret-123','recovery_user_id':1}).status_code==200
    monkeypatch.setattr(module,'SECURE',True);monkeypatch.setenv('MYROUTINE_ORIGIN','https://testserver')
    invitation=p.post('/api/pairing',json={'user_id':a}).json()['token']
    with TestClient(module.app,base_url='https://testserver',headers={'X-KidOnTrack':'1'}) as recovered:
        assert recovered.post('/api/pairing/redeem',json={'token':invitation,'recovery_user_id':b}).status_code==400
        assert recovered.get('/api/me').status_code==401
        r=recovered.post('/api/pairing/redeem',json={'token':invitation,'recovery_user_id':a})
        assert r.status_code==200,r.text
        assert recovered.get('/api/me').json()['user']['id']==a


def test_direct_native_backup_export_permissions_and_restore(clients,tmp_path):
    p=clients
    a=create_child(p,'Alex');make_task(p,[a])
    s=child('Alex')
    endpoint='/api/backup/export'
    body={'user_id':1}
    assert s.post(endpoint,json={'user_id':a}).status_code==403
    assert s.post(endpoint+'/check',json={'user_id':a}).status_code==403
    assert p.post(endpoint,json={'user_id':a}).status_code==401
    assert p.post(endpoint+'/check',json={'user_id':a}).status_code==401
    assert p.post(endpoint,json={'user_id':True}).status_code==422
    assert p.post(endpoint,json=body,headers={'Range':'bytes=0-100'}).status_code==416
    assert p.post(endpoint,json=body,headers={'X-MyRoutine':'0'}).status_code==403
    r=p.post(endpoint,json=body);assert r.status_code==200,r.text
    assert r.headers['content-type']=='application/octet-stream'
    assert r.headers['cache-control']=='no-store'
    assert int(r.headers['content-length'])==len(r.content)
    path=tmp_path/'direct-native-copy.sqlite3';path.write_bytes(r.content)
    with sqlite3.connect(path) as c:
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert c.execute('SELECT count(*) FROM sessions').fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM secret_store').fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM tasks').fetchone()[0]==1
    assert p.post(endpoint+'/check',json=body).status_code==204
    assert p.post('/api/logout').status_code==200
    assert p.post(endpoint+'/check',json=body).status_code==401


def test_backup_transports_share_build_and_stream_limits(clients,tmp_path,monkeypatch):
    p=clients
    direct='/api/backup/export'
    body={'user_id':1}
    def must_not_build():
        pytest.fail('competing backup must not start a SQLite copy')
    with monkeypatch.context() as m:
        m.setattr(module,'build_backup',must_not_build)
        def while_building():
            assert p.post('/api/backup').status_code==429
            assert p.post(direct,json=body).status_code==429
            assert p.post('/api/backup/native/start').status_code==429
        module.BACKUP_BUILDS.run(while_building)
        with module.BACKUP_EXPORTS._slot:
            assert p.post('/api/backup').status_code==429
            assert p.post(direct,json=body).status_code==429
    assert p.post('/api/backup',headers={'Range':'bytes=0-100'}).status_code==416
    for endpoint,kwargs in [('/api/backup',{}),(direct,{'json':body})]:
        r=p.post(endpoint,**kwargs)
        assert r.status_code==200,r.text
        assert r.headers['accept-ranges']=='none'
        assert int(r.headers['content-length'])==len(r.content)
    r=p.post('/api/backup/native/start');assert r.status_code==200,r.text
    assert p.delete('/api/backup/native/'+r.json()['ticket']).status_code==200


@pytest.mark.parametrize('endpoint',['/api/backup','/api/backup/export','/api/backup/native/start'])
def test_backup_rechecks_authorization_after_snapshot(clients,tmp_path,monkeypatch,endpoint):
    p=clients
    original=module.build_backup
    directories=[]
    def revoked_during_build():
        directory,path=original()
        directories.append(directory)
        with db.tx(True) as c:
            c.execute('DELETE FROM sessions')
        return directory,path
    monkeypatch.setattr(module,'build_backup',revoked_during_build)
    kwargs={'json':{'user_id':1}} if endpoint.endswith('/export') else {}
    r=p.post(endpoint,**kwargs)
    assert r.status_code==401,r.text
    assert len(directories)==1 and not directories[0].exists()
    assert p.get('/api/me').status_code==401


def test_backup_staging_space_rejected(clients,monkeypatch):
    def full(*_args):
        raise module.backup_staging.StagingSpaceError('synthetic full volume')
    monkeypatch.setattr(module.backup_staging,'require_space',full)
    for endpoint,kwargs in [('/api/backup',{}),('/api/backup/export',{'json':{'user_id':1}}),
                            ('/api/backup/native/start',{})]:
        assert clients.post(endpoint,**kwargs).status_code==507
    assert not list((db.DB.parent/module.backup_staging.NAME).glob('snapshot-*'))


def test_stream_live_authorization_query(clients):
    p=clients
    user_id=p.get('/api/me').json()['user']['id']
    token_hash=db.digest(p.cookies.get(module.COOKIE))
    assert module.backup_session_current(user_id,token_hash)
    assert not module.backup_session_current(user_id+1,token_hash)
    assert not module.backup_session_current(user_id,'unrelated')
    assert p.post('/api/logout').status_code==200
    assert not module.backup_session_current(user_id,token_hash)


def test_invalid_qr_configuration_does_not_replace_invitation(clients, monkeypatch):
    origin = 'https://192.168.9.4:8443'
    monkeypatch.setenv('MYROUTINE_ORIGIN', origin)
    monkeypatch.setattr(module, 'SECURE', True)
    uid = create_child(clients, 'Alex')
    monkeypatch.delenv('KOT_LAN_TRUST', raising=False)
    result = clients.post('/api/pairing', json={'user_id': uid})
    assert result.status_code == 200
    monkeypatch.setenv('KOT_LAN_TRUST', 'invalid')
    assert clients.post('/api/pairing', json={'user_id': uid}).status_code == 503
    with db.tx() as c:
        assert c.execute('SELECT token_hash FROM pairing_tokens WHERE user_id=?',
                         (uid,)).fetchone()[0] == db.digest(result.json()['token'])
