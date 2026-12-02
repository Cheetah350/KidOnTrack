"""Exercise migration and rollback with the an exact previous source checkout.

Both releases execute in separate processes with synthetic databases; no
production files or services are used. This is a source/runtime rollback test,
not proof of the old container's hardware compatibility.
"""
import argparse
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]


SEED="""
from kidontrack import db,planner
db.init()
with db.tx(True) as c:
    c.execute("INSERT INTO users(id,username,name,role,password_hash,created_at) VALUES(11,'rollback-parent','Parent','parent',?,?)",(db.hash_password('synthetic-parent-pass'),db.now()))
    c.execute("INSERT INTO users(id,username,name,role,password_hash,created_at) VALUES(12,'rollback-child','Child','child',?,?)",(db.hash_password('synthetic-child-pass'),db.now()))
    rid=c.execute('SELECT id FROM routines ORDER BY id LIMIT 1').fetchone()[0]
    c.execute("INSERT INTO tasks(id,routine_id,title,recurrence,start_date,mode,due_time) VALUES(31,?,'Original task','daily',?,'individual','18:00')",(rid,db.today()))
    c.execute('INSERT INTO assignments VALUES(31,12)')
    db.sync_day(c,db.today())
    c.execute("UPDATE occurrences SET completed_at=?,completed_by=12 WHERE task_id=31",(db.now(),))
    e=planner.Event(child_id=12,title='Original training',repeat={'start':db.today()},start_time='18:00',end_time='19:00',end_day_offset=0,material=['Boots'])
    c.execute('INSERT INTO events(id,child_id,data) VALUES(41,12,?)',(e.model_dump_json(),))
    c.execute("INSERT INTO packing_checks VALUES(41,?,'Boots',1)",(db.today(),))
"""

VERIFY_API="""
from fastapi.testclient import TestClient
from kidontrack.app import app
from kidontrack import db
with TestClient(app,headers={'X-KidOnTrack':'1'}) as p:
    r=p.post('/api/login',json={'username':'rollback-parent','password':'synthetic-parent-pass'})
    assert r.status_code==200,r.text
    rows=p.get('/api/occurrences').json()['items']
    assert len(rows)==1 and rows[0]['task_id']==31 and rows[0]['completed_at'],rows
    e=p.get('/api/planner/agenda',params={'child_id':12,'first':db.today(),'last':db.today()}).json()['events']
    assert len(e)==1 and e[0]['id']==41 and e[0]['material'][0]['checked'],e
"""

def run(root,data,*args,ok=True):
    env=dict(os.environ,MYROUTINE_DATA=str(data),MYROUTINE_SECURE_COOKIE='false',TZ='Europe/Brussels',PYTHONPATH=str(root),PYTHONDONTWRITEBYTECODE='1')
    result=subprocess.run([sys.executable,*args],cwd=root,env=env,capture_output=True,text=True,timeout=60)
    if ok and result.returncode:
        raise RuntimeError(result.stdout+'\n'+result.stderr)
    return result

def inspect(path):
    with sqlite3.connect(path) as c:
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchone()
        version=c.execute('PRAGMA user_version').fetchone()[0]
        record=c.execute("SELECT id,task_id,day,completed_at,completed_by FROM occurrences WHERE task_id=31").fetchone()
        event=c.execute('SELECT id,child_id,data FROM events WHERE id=41').fetchone()
        packing=c.execute("SELECT event_id,day,item,checked FROM packing_checks WHERE event_id=41").fetchone()
        return version,(record,event,packing)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("legacy", type=Path)
    parser.add_argument("--schema", type=int, choices=(5, 14), default=5)
    args = parser.parse_args()
    legacy = args.legacy.resolve()
    with tempfile.TemporaryDirectory(prefix='kot-rollback-') as tmp:
        temp=Path(tmp);live=temp/'live';live.mkdir()
        old_backup=temp/f"before-v{args.schema}.sqlite3";new_backup=temp/'after-v15.sqlite3'
        run(legacy,live,'-c',SEED)
        run(legacy,live,'-m','kidontrack.cli','backup',str(old_backup))
        assert inspect(old_backup)[0] == args.schema
        version,original=inspect(live/'myroutine.sqlite3')
        assert version == args.schema
        run(ROOT,live,'-c','from kidontrack import db; db.init(); db.init()')
        assert inspect(live/'myroutine.sqlite3')==(15,original)
        run(ROOT,live,'-m','kidontrack.cli','backup',str(new_backup))
        with sqlite3.connect(live/'myroutine.sqlite3') as c:
            c.execute("UPDATE tasks SET title='Post migration mutation' WHERE id=31")
        run(ROOT,live,'-m','kidontrack.cli','restore',str(new_backup))
        with sqlite3.connect(live/'myroutine.sqlite3') as c:
            assert c.execute('SELECT title FROM tasks WHERE id=31').fetchone()[0]=='Original task'
        assert inspect(live/'myroutine.sqlite3')==(15,original)
        rejected=run(legacy,live,'-c','from kidontrack import db; db.init()',ok=False)
        assert rejected.returncode!=0 and 'Unsupported schema 15' in rejected.stderr,rejected.stderr
        assert inspect(live/'myroutine.sqlite3')==(15,original)
        # Re-open an independent rollback directory, never downgrade the migrated copy.
        restored=temp/'restored';restored.mkdir()
        run(legacy,restored,'-m','kidontrack.cli','restore',str(old_backup))
        assert inspect(restored/'myroutine.sqlite3')==(args.schema,original)
        run(legacy,restored,'-c',VERIFY_API)
        run(ROOT,live,'-c',VERIFY_API)
        print(f'Rollback PASS: V{args.schema} backup -> V15 migration/restore -> old binary rejects downgrade -> V{args.schema} restored API')

if __name__=='__main__':main()
