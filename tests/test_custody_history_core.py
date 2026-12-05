"""V21 journal contracts with real SQLite, synthetic planner projection."""
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
import sqlite3,json
import pytest
from fastapi import HTTPException
from kidontrack import custody_history as core

START=datetime(2026,12,3,8,tzinfo=timezone.utc)

@pytest.fixture
def fixture():
    c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
    c.executescript("""CREATE TABLE users(id INTEGER PRIMARY KEY,created_at TEXT);
        CREATE TABLE homes(id INTEGER PRIMARY KEY,child_id INT,name TEXT,color TEXT,archived INT);
        CREATE TABLE custody(id INTEGER PRIMARY KEY,child_id INT,home_id INT,data TEXT);
        CREATE TABLE events(id INTEGER PRIMARY KEY,child_id INT,data TEXT,archived INT);
        CREATE TABLE event_overrides(event_id INT,day TEXT,data TEXT,PRIMARY KEY(event_id,day));
        CREATE TABLE event_options(event_id INT PRIMARY KEY,data TEXT);""")
    c.executemany('INSERT INTO users VALUES(?,?)',[(1,(START-timedelta(days=1)).isoformat()),(2,START.isoformat())])
    c.executemany('INSERT INTO homes VALUES(?,?,?,\'#111111\',0)',[(1,1,'A'),(2,1,'B'),(3,2,'Other')])
    c.execute("INSERT INTO custody VALUES(1,1,1,'{}')")
    c.execute("INSERT INTO events VALUES(1,1,'{\"kind\":\"school\",\"material\":[\"private\"]}',0)")
    c.execute("INSERT INTO event_options VALUES(1,'{\"school_during_holidays\":false,\"driver\":\"private\"}')")
    core.migrate(c);core.finalize(c,START);c.commit()
    def context(s,uid,at):
        row=s.execute('SELECT h.name FROM custody r JOIN homes h ON r.home_id=h.id WHERE r.child_id=? AND h.archived=0',(uid,)).fetchone()
        options=s.execute('SELECT data FROM event_options WHERE event_id=1').fetchone()
        event=s.execute('SELECT data FROM events WHERE id=1').fetchone()
        override=s.execute('SELECT data FROM event_overrides WHERE event_id=1').fetchone()
        return {'status':'assigned' if row else 'unassigned','name':row[0] if row else None,
                'options':json.loads(options[0]) if options else None,'event':json.loads(event[0]) if event else None,
                'exception':('absent' if not override else json.loads(override[0]) if override[0] else None)}
    planner=SimpleNamespace(require_child=lambda c,uid:None,context_at=context)
    yield c,planner
    c.close()

def test_baseline_atomic_versions_rollback_and_old_home(fixture):
    c,p=fixture
    assert core.reconstruct(c,1,START,START-timedelta(seconds=1),p)['status']=='unknown'
    old=core.reconstruct(c,1,START,START,p)
    assert old['name']=='A' and old['options']=={'school_during_holidays':0} and old['event']=={'kind':'school'}
    c.execute('SAVEPOINT preview');c.execute('UPDATE custody SET home_id=2')
    c.execute('ROLLBACK TO preview');c.execute('RELEASE preview')
    assert c.execute('SELECT COUNT(*) FROM custody_versions WHERE recorded IS NULL').fetchone()[0]==0
    c.execute('UPDATE custody SET home_id=2')
    c.execute("UPDATE homes SET name='New B' WHERE id=2")
    c.execute("UPDATE event_options SET data='{\"school_during_holidays\":true}'")
    c.execute("INSERT INTO event_overrides VALUES(1,'2026-12-03',NULL)")
    assert core.reconstruct(c,1,START,START,p)['status']=='unknown'
    later=START+timedelta(seconds=1);core.finalize(c,later);c.commit()
    new=core.reconstruct(c,1,START,later,p)
    assert new['name']=='New B' and new['options']=={'school_during_holidays':1} and new['exception'] is None
    assert core.reconstruct(c,1,START,START,p)==old
    assert c.execute('SELECT COUNT(DISTINCT recorded) FROM custody_versions').fetchone()[0]==2
    count=c.execute('SELECT COUNT(*) FROM custody_versions').fetchone()[0]
    core.migrate(c);core.finalize(c,later);assert c.execute('SELECT COUNT(*) FROM custody_versions').fetchone()[0]==count
    c.execute("UPDATE event_options SET data='{\"school_during_holidays\":true,\"driver\":\"irrelevant\"}'")
    assert c.execute('SELECT COUNT(*) FROM custody_versions').fetchone()[0]==count

def test_deletion_and_scope_bounds(fixture,monkeypatch):
    c,p=fixture
    c.execute('DELETE FROM custody WHERE id=1')
    core.finalize(c,START+timedelta(seconds=1));c.commit()
    assert core.reconstruct(c,1,START,START,p)['name']=='A'
    assert core.reconstruct(c,1,START,START+timedelta(seconds=1),p)['status']=='unassigned'
    assert core.reconstruct(c,2,START,START,p)['event'] is None
    monkeypatch.setattr(core,'MAX_ROWS',1)
    with pytest.raises(HTTPException) as exc:core.reconstruct(c,1,START,START,p)
    assert exc.value.status_code==413
    with pytest.raises(HTTPException):core.timestamp(datetime(2026,12,3))


def test_sql_identifiers_closed_and_record_values_are_data(fixture):
    c,p=fixture
    hostile="x'); DROP TABLE homes; --"
    with pytest.raises(KeyError):core.parts('homes',hostile)
    with pytest.raises(KeyError):core.parts(hostile,'r')
    with pytest.raises(TypeError):core.TABLES[hostile]=('id',)
    c.execute('UPDATE homes SET name=? WHERE id=1',(hostile,))
    later=START+timedelta(seconds=1);core.finalize(c,later);c.commit()
    assert core.reconstruct(c,1,START,later,p)['name']==hostile
    c.execute('INSERT INTO custody_versions(child_id,entity,row_id,day,recorded,data) VALUES(?,?,?,?,?,?)',
              (1,hostile,999,'',core.timestamp(later),'{}'))
    c.commit()
    with pytest.raises(KeyError):core.reconstruct(c,1,START,later,p)
    assert c.execute('SELECT name FROM homes WHERE id=1').fetchone()[0]==hostile
