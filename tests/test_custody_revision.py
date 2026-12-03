import json
import sqlite3

from kidontrack.custody_revision import snapshot
from kidontrack import db
from test_app import clients, create_child, child


def test_revision_token_tracks_history_and_reused_id():
    c=sqlite3.connect(':memory:')
    c.row_factory=sqlite3.Row
    c.executescript('''CREATE TABLE custody(id INTEGER PRIMARY KEY, child_id INTEGER,home_id INTEGER,data TEXT);
    CREATE TABLE history_log(id INTEGER PRIMARY KEY,entity TEXT,entity_id INTEGER);
    CREATE TRIGGER hist_update BEFORE UPDATE ON custody BEGIN INSERT INTO history_log(entity,entity_id) VALUES('custody',OLD.id);END;
    CREATE TRIGGER hist_delete BEFORE DELETE ON custody BEGIN INSERT INTO history_log(entity,entity_id) VALUES('custody',OLD.id);END;''')
    a=json.dumps({'child_id':1,'home_id':2});b=json.dumps({'child_id':1,'home_id':3})
    assert snapshot(c,1) is None
    c.execute('INSERT INTO custody VALUES(1,1,2,?)',(a,))
    s=snapshot(c,1);assert s['rule']==json.loads(a) and len(s['revision'])==64
    assert snapshot(c,1)==s
    c.execute('INSERT INTO custody VALUES(2,2,2,?)',(a,))
    c.execute('UPDATE custody SET data=? WHERE id=2',(b,))
    assert snapshot(c,1)==s
    c.execute('UPDATE custody SET home_id=3,data=? WHERE id=1',(b,))
    t=snapshot(c,1);assert t['revision']!=s['revision']
    c.execute('UPDATE custody SET home_id=2,data=? WHERE id=1',(a,))
    u=snapshot(c,1);assert u['rule']==s['rule'] and u['revision']!=s['revision']
    c.execute('DELETE FROM custody WHERE id=1');assert snapshot(c,1) is None
    c.execute('INSERT INTO custody VALUES(1,1,2,?)',(a,))
    assert snapshot(c,1)['revision']!=u['revision']
    c.close()


def test_guarded_custody_edit_and_stale_revision(clients):
    p=clients
    a=create_child(p,'Alex');b=create_child(p,'Casey')
    h=p.post('/api/planner/homes',json={'child_id':a,'name':'A'}).json()['id']
    j=p.post('/api/planner/homes',json={'child_id':a,'name':'B'}).json()['id']
    rule={'child_id':a,'home_id':h,'repeat':{'start':db.today()}}
    created=p.post('/api/planner/custody',json=rule)
    assert created.status_code==200,created.text
    path='/api/family/custody/'+str(created.json()['id'])+'/revision'
    old=p.get(path).json()
    assert child('Alex').get(path).status_code==403
    assert child('Casey').put(path,json=old).status_code==403
    assert p.put(path,json={**old,'rule':{**old['rule'],'child_id':b}}).status_code==404
    assert p.put(path,json={**old,'rule':{**old['rule'],'home_id':j}}).status_code==200
    assert p.put(path,json=old).status_code==409
    current=p.get(path).json()
    assert current['rule']['home_id']==j and current['revision']!=old['revision']
    history=p.get('/api/family/history',params={'child_id':a}).json()
    assert any(x['entity']=='custody' and json.loads(x['data'])['home_id']==h for x in history)
