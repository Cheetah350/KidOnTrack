from contextlib import contextmanager
import sqlite3
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from kidontrack import material_catalog as core


def test_material_usage_api(tmp_path):
    path=tmp_path/'fixture.sqlite'
    @contextmanager
    def tx(write=False):
        c=sqlite3.connect(path);c.row_factory=sqlite3.Row
        try:
            c.execute('PRAGMA foreign_keys=ON')
            c.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield c
            c.commit()
        except BaseException:
            c.rollback();raise
        finally:c.close()
    with tx(True) as c:core.migrate(c);core.migrate(c)
    def parent(x_role: str=Header('none')):
        if x_role!='parent':raise HTTPException(403)
    app=FastAPI();app.include_router(core.router(parent,tx))
    client=TestClient(app,headers={'X-Role':'parent'})
    base='/structured-packing';mp=base+'/materials';models=base+'/models'
    original=client.post(mp,json={'name':'Bottle','category':'Sport'}).json()
    assert original['usage']=='individual'
    def draft(item):return {'name':'Camp','lines':[{'material_id':item['id'],'material_revision':item['revision'],'quantity':2}]}
    saved=client.post(models,json=draft(original)).json();model_path=models+'/'+str(saved['id'])
    assert 'usage' not in saved['lines'][0]
    assert client.put(model_path,json={**draft(original),'revision':1}).json()==saved
    item_path=mp+'/'+str(original['id'])
    changed=client.put(item_path,json={'name':'Bottle','category':'Sport','revision':1,'usage':'shareable'}).json()
    assert changed['revision']==2 and changed['usage']=='shareable'
    assert client.get(model_path).json()==saved
    updated=client.put(item_path,json={'name':'Bottle 2','category':'Sport','revision':2}).json()
    assert updated['usage']=='shareable' and updated['revision']==3
    assert client.put(model_path,json={**draft(updated),'revision':1}).json()['lines'][0]['usage']=='shareable'
    assert client.post(mp,json={'name':'Invalid','usage':'magic'}).status_code==422
    assert client.put(item_path,json={'name':'New','revision':3},headers={'X-Role':'child'}).status_code==403


def test_v20_material_migration_preserves_default_and_model_identity():
    c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
    c.executescript("""CREATE TABLE material_catalog(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,category TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 1,archived INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE structured_packing_models(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 1,archived INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE structured_packing_lines(model_id INTEGER,material_id INTEGER,position INTEGER,name TEXT,category TEXT,material_revision INTEGER,quantity INTEGER);
        INSERT INTO material_catalog VALUES(7,'Bottle','Sport',3,0);
        INSERT INTO structured_packing_models VALUES(9,'Kit',2,0);
        INSERT INTO structured_packing_lines VALUES(9,7,0,'Bottle','Sport',3,2);""")
    core.migrate(c);core.migrate(c)
    assert core.material(c,7)=={'id':7,'name':'Bottle','category':'Sport','revision':3,'archived':False,'usage':'individual'}
    assert core.model(c,9)=={'id':9,'name':'Kit','revision':2,'archived':False,'lines':[
        {'material_id':7,'material_revision':3,'quantity':2,'name':'Bottle','category':'Sport'}]}
    c.close()
