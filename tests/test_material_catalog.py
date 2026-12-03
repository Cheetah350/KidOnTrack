"""Isolated real FastAPI/SQLite contracts; synthetic authorization fixture."""
from contextlib import contextmanager
import sqlite3

from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
import pytest

from kidontrack.material_catalog import MAX_MATERIALS, MAX_MODELS, migrate, router


@pytest.fixture
def api(tmp_path):
    path = tmp_path / 'fixture.sqlite'

    @contextmanager
    def tx(write=False):
        c = sqlite3.connect(path)
        c.row_factory = sqlite3.Row
        try:
            c.execute('PRAGMA foreign_keys=ON')
            c.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    with tx(True) as c:
        c.execute('CREATE TABLE packing_templates(id INTEGER PRIMARY KEY,items TEXT)')
        c.execute("INSERT INTO packing_templates VALUES(1,'[\"Bottle\"]')")
        c.execute('CREATE TABLE packing_checks(item TEXT PRIMARY KEY,checked INTEGER)')
        c.execute("INSERT INTO packing_checks VALUES('Bottle',1)")
        migrate(c)
        migrate(c)

    def parent(x_role: str = Header('none')):
        if x_role != 'parent':
            raise HTTPException(403)

    app = FastAPI()
    app.include_router(router(parent,tx))
    return TestClient(app,headers={'X-Role':'parent'}),tx


BASE = '/structured-packing'
MATERIALS = BASE+'/materials'
MODELS = BASE+'/models'


def add(client,name='Bottle',category='Sport'):
    response = client.post(MATERIALS,json={'name':name,'category':category})
    assert response.status_code == 200,response.text
    return response.json()


def line(item,qty=1):
    return {'material_id':item['id'],'material_revision':item['revision'],'quantity':qty}


def draft(*lines):
    return {'name':'Camp','lines':list(lines)}


def test_distinct_ids_and_snapshots(api):
    client,tx = api
    a,b = add(client),add(client)
    assert a['id'] != b['id']
    response = client.post(MODELS,json=draft(line(a,2),line(b,3)))
    assert response.status_code == 200,response.text
    original = response.json()
    path = MODELS+'/'+str(original['id'])
    assert [x['quantity'] for x in original['lines']] == [2,3]
    assert [x['material_id'] for x in original['lines']] == [a['id'],b['id']]
    updated = client.put(MATERIALS+'/'+str(a['id']),json={'name':'New bottle','category':'School','revision':1}).json()
    assert updated['id'] == a['id'] and updated['revision'] == 2
    assert client.get(path).json() == original
    assert client.put(path,json={**draft(line(a,2),line(b,3)),'revision':1}).status_code == 409
    assert client.get(path).json() == original
    saved = client.put(path,json={**draft(line(updated,4),line(b,3)),'revision':1}).json()
    assert saved['revision'] == 2 and saved['lines'][0]['name'] == 'New bottle'
    assert saved['lines'][0]['category'] == 'School' and saved['lines'][0]['quantity'] == 4
    assert client.get(MODELS).json() == [{'id':original['id'],'name':'Camp','revision':2,'archived':False,'item_count':2}]
    assert client.put(path,json={**draft(line(updated,4),line(b,3)),'revision':2}).json() == saved
    with tx() as c:
        assert c.execute('SELECT items FROM packing_templates').fetchone()[0] == '["Bottle"]'
        assert c.execute('SELECT checked FROM packing_checks').fetchone()[0] == 1
        assert not c.execute('PRAGMA foreign_key_check').fetchall()


def test_archive_restore_and_revisions(api):
    client,_ = api
    a = add(client)
    path = MATERIALS+'/'+str(a['id'])
    original = client.post(MODELS,json=draft(line(a))).json()
    model_path = MODELS+'/'+str(original['id'])
    assert client.patch(path+'/archive',json={'revision':1,'archived':True}).json()['revision'] == 2
    assert client.patch(path+'/archive',json={'revision':1,'archived':False}).status_code == 409
    assert client.post(MODELS,json=draft(line(a))).status_code == 409
    assert client.put(path,json={'name':'Change','revision':2}).status_code == 409
    assert client.get(model_path).json() == original
    restored = client.patch(path+'/archive',json={'revision':2,'archived':False}).json()
    assert restored['revision'] == 3 and not restored['archived']
    assert client.post(MODELS,json=draft(line(a))).status_code == 409
    assert client.patch(model_path+'/archive',json={'revision':1,'archived':True}).json()['archived']
    assert client.put(model_path,json={**draft(line(restored)),'revision':2}).status_code == 409
    assert client.patch(model_path+'/archive',json={'revision':2,'archived':False}).json()['revision'] == 3
    assert client.get(model_path).json()['lines'] == original['lines']


@pytest.mark.parametrize('bad',[0,-1,1000,1.5,'2',True,None])
def test_invalid_quantities(api,bad):
    client,_ = api
    a = add(client)
    assert client.post(MODELS,json=draft(line(a,bad))).status_code == 422
    assert client.get(MODELS).json() == []


def test_reject_duplicate_missing_and_stale_atomically(api):
    client,_ = api
    a,b = add(client),add(client,'Shoes')
    original = client.post(MODELS,json=draft(line(a))).json()
    path = MODELS+'/'+str(original['id'])
    for lines,status in [([line(a),line(a)],422),([line(a),{**line(b),'material_id':999}],409),
                         ([line(a),{**line(b),'material_revision':2}],409)]:
        assert client.put(path,json={**draft(*lines),'revision':1}).status_code == status
        assert client.get(path).json() == original
    assert client.put(path,json={**draft(line(b),line(a)),'revision':1}).status_code == 200
    assert client.put(path,json={**draft(line(a)),'revision':1}).status_code == 409


@pytest.mark.parametrize('role',['child','scoped','none'])
def test_all_routes_admin_only(api,role):
    client,_ = api
    a = add(client)
    row = client.post(MODELS,json=draft(line(a))).json()
    for method,path,body in [('GET',MATERIALS,None),('POST',MATERIALS,{'name':'A'}),
        ('PUT',MATERIALS+'/1',{'name':'A','revision':1}),('PATCH',MATERIALS+'/1/archive',{'revision':1,'archived':True}),
        ('GET',MODELS,None),('GET',MODELS+'/'+str(row['id']),None),('POST',MODELS,draft(line(a))),
        ('PUT',MODELS+'/1',{**draft(line(a)),'revision':1}),('PATCH',MODELS+'/1/archive',{'revision':1,'archived':True})]:
        assert client.request(method,path,json=body,headers={'X-Role':role}).status_code == 403


def test_caps_and_validation(api):
    client,tx = api
    for body in [{'name':' '},{'name':'A\nB'},{'name':'A','category':'bad\x00'},{'name':'A','extra':1}]:
        assert client.post(MATERIALS,json=body).status_code == 422
    a = add(client,' Bottle ',' Sport ')
    assert a['name']=='Bottle' and a['category']=='Sport'
    assert client.post(MODELS,json=draft()).status_code == 422
    assert client.post(MODELS,json=draft(*[line(a)]*81)).status_code == 422
    assert client.put(MATERIALS+'/0',json={'name':'A','revision':1}).status_code == 422
    with tx(True) as c:
        c.executemany('INSERT INTO material_catalog(name,category,archived) VALUES(?,?,1)',[('Fixture','')]*(MAX_MATERIALS-1))
        c.executemany('INSERT INTO structured_packing_models(name,archived) VALUES(?,1)',[('Fixture',)]*MAX_MODELS)
    extra=add(client,'Extra')
    saved=client.post(MODELS,json=draft(line(a)))
    assert saved.status_code==200,saved.text
    assert client.get(MATERIALS).status_code==413
    assert client.get(MODELS).status_code==413
    assert {x['id'] for x in client.get(MATERIALS,params={'active_only':True}).json()}=={a['id'],extra['id']}
    assert [x['id'] for x in client.get(MODELS,params={'active_only':True}).json()]==[saved.json()['id']]
    for path,expected in [(MATERIALS,MAX_MATERIALS-1),(MODELS,MAX_MODELS)]:
        seen=[];after=0
        while True:
            response=client.get(path+'/archived',params={'after_id':after,'limit':50})
            assert response.status_code==200,response.text
            page=response.json();seen.extend(x['id'] for x in page['items'])
            assert all(x['archived'] for x in page['items'])
            if page['after_id'] is None:break
            after=page['after_id']
        assert len(seen)==expected and seen==sorted(set(seen))
        assert client.get(path+'/archived',params={'limit':51}).status_code==422
        assert client.get(path+'/archived',headers={'X-Role':'child'}).status_code==403
    with tx(True) as c:
        c.executemany('INSERT INTO material_catalog(name,category) VALUES(?,?)',[('Active','')]*(MAX_MATERIALS-2))
        c.executemany('INSERT INTO structured_packing_models(name) VALUES(?)',[('Active',)]*(MAX_MODELS-1))
    assert client.post(MATERIALS,json={'name':'At limit'}).status_code==409
    assert client.post(MODELS,json=draft(line(a))).status_code==409
    for path in (MATERIALS,MODELS):
        archived=client.get(path+'/archived').json()['items'][0]
        response=client.patch(path+'/'+str(archived['id'])+'/archive',json={'revision':archived['revision'],'archived':False})
        assert response.status_code==409
    assert client.patch(MATERIALS+'/'+str(extra['id'])+'/archive',json={'revision':1,'archived':True}).status_code==200
    archived=client.get(MATERIALS+'/archived').json()['items'][0]
    assert client.patch(MATERIALS+'/'+str(archived['id'])+'/archive',json={'revision':archived['revision'],'archived':False}).status_code==200
    assert client.get(MATERIALS,params={'active_only':True}).json()[0]['archived'] is False


def test_migration_transaction_rolls_back():
    c = sqlite3.connect(':memory:')
    c.execute('CREATE TABLE legacy(id INTEGER PRIMARY KEY)')
    c.execute('INSERT INTO legacy VALUES(1)')
    c.commit()
    c.execute('BEGIN IMMEDIATE')
    migrate(c)
    c.rollback()
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='material_catalog'").fetchone() is None
    assert c.execute('SELECT id FROM legacy').fetchone() == (1,)
