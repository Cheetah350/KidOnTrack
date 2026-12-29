"""Real SQLite line concurrency with synthetic custody/visibility and decoded grants."""
from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace
import sqlite3
import pytest
from fastapi import HTTPException
from kidontrack import offline_structured as core
from kidontrack.transfer_checklists import stamp

NOW=datetime(2026,12,3,8,tzinfo=timezone.utc)
DAY=NOW.date()
AT=NOW+timedelta(days=1)
USER={'id':1,'role':'child'}


@pytest.fixture
def fixture(monkeypatch):
    c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
    c.executescript("CREATE TABLE users(id INTEGER PRIMARY KEY,active INT,role TEXT);INSERT INTO users VALUES(1,1,'child'),(2,1,'child');")
    for kind,(table,lines,log) in core._TABLES.items():
        c.execute(f'CREATE TABLE {table}(id INTEGER PRIMARY KEY,child_id INT,at TEXT,title TEXT,from_name TEXT,to_name TEXT,model_name TEXT,revision INT,cancelled INT)')
        c.execute(f'CREATE TABLE {lines}(checklist_id INT,material_id INT,position INT,name TEXT,category TEXT,quantity INT,checked INT,PRIMARY KEY(checklist_id,material_id))')
        c.execute(f'CREATE TABLE {log}(checklist_id INT,material_id INT,checked INT,actor_id INT,changed TEXT,revision INT,UNIQUE(checklist_id,revision))')
        c.executemany(f'INSERT INTO {table} VALUES(?,?,?,\'Trip\',\'A\',\'B\',\'Model\',1,0)',[(1,1,stamp(AT)),(2,2,stamp(AT)),(3,1,stamp(AT+timedelta(days=4)))])
        c.executemany(f'INSERT INTO {lines} VALUES(?,?,?,?,\'\',2,0)',[(id,m,m,'Bottle') for id in (1,2,3) for m in (1,2)])
    c.execute('ALTER TABLE event_checklists ADD COLUMN event_id INTEGER')
    c.execute('ALTER TABLE event_checklists ADD COLUMN day TEXT')
    c.execute("UPDATE event_checklists SET event_id=id+10,day='2026-12-03'")
    valid=[True]
    monkeypatch.setattr(core,'effective',lambda *args:valid[0])
    planner=SimpleNamespace(require_child=lambda c,uid:None,day_boundary=lambda day,zone:datetime.combine(day,time.min,zone))
    def snapshot(grant=True):
        signer=lambda version,row,revision:(version,(row['id'],date.fromisoformat(row['day']),revision))
        return core.snapshot(c,1,DAY,DAY+timedelta(days=29),NOW,timezone.utc,planner,None,signer if grant else None)
    def apply(token,checked=True,user=USER,now=NOW,**extra):
        version,cap=token
        return core.apply(c,version,cap,SimpleNamespace(checked=checked,**extra),user,now,now.date(),timezone.utc,planner,None)
    yield c,valid,snapshot,apply
    c.close()


@pytest.mark.parametrize('kind',['event','transfer'])
def test_independent_lines_aba_and_exact_scope(fixture,kind):
    c,valid,snapshot,apply=fixture
    rows=snapshot();assert len(rows)==4 and all(row['id']!=2 for row in rows)
    row=next(row for row in rows if row['kind']==kind and row['id']==1)
    if kind=='event':
        assert row['event_id']==11 and row['day']=='2026-12-04' and row['event_day']=='2026-12-03'
    else:
        assert 'event_id' not in row
    first,second=[line['grant'] for line in row['lines']]
    assert apply(first,user={'id':2,'role':'child'})=='conflict'
    assert apply(first,user={'id':1,'role':'parent'})=='conflict'
    assert apply(first,steps=[True])=='conflict'
    assert apply(first)=='applied' and apply(second)=='applied'
    assert apply(first,False)=='conflict'
    changed=next(row for row in snapshot() if row['kind']==kind and row['id']==1)
    assert all(line['checked'] for line in changed['lines'])
    assert apply(changed['lines'][0]['grant'],False)=='applied'
    assert apply(first)=='conflict' # original value restored, history still changed
    table,lines,log=core._TABLES[kind]
    assert c.execute(f'SELECT COUNT(*) FROM {log} WHERE checklist_id=1').fetchone()[0]==3
    assert c.execute(f'SELECT revision FROM {table} WHERE id=1').fetchone()[0]==4


def test_temporal_and_readonly_guards(fixture,monkeypatch):
    c,valid,snapshot,apply=fixture
    row=next(row for row in snapshot() if row['kind']=='transfer' and row['id']==1)
    token=row['lines'][0]['grant']
    distant=next(row for row in snapshot() if row['kind']=='transfer' and row['id']==3)
    assert apply(distant['lines'][0]['grant'])=='not_due'
    assert apply(token,now=AT)=='conflict'
    valid[0]=False
    assert apply(token)=='conflict'
    assert all(row['status']=='conflict' and all('grant' not in line for line in row['lines']) for row in snapshot())
    valid[0]=True
    assert all('grant' not in line for row in snapshot(False) for line in row['lines'])
    c.execute('UPDATE transfer_checklists SET cancelled=1 WHERE id=1')
    assert apply(token)=='conflict'
    monkeypatch.setattr(core,'MAX_LINES',1)
    with pytest.raises(HTTPException) as error:snapshot()
    assert error.value.status_code==413


def test_literal_queries_reject_identifier_injection_and_bind_values(fixture):
    from kidontrack.checklist_sql import QUERIES
    from kidontrack import checklist_history as history
    c,_,_,_=fixture
    hostile="1 OR 1=1 --"
    for kind in ('event','transfer'):
        assert c.execute(QUERIES[kind]['row'],(1,hostile)).fetchone() is None
        assert c.execute(QUERIES[kind]['row'],(1,1)).fetchone()['child_id']==1
        assert core.last_revision(c,kind,hostile,1)==0
        assert history.list_page(c,kind,hostile,stamp(NOW),stamp(AT+timedelta(days=5)),None,20,dict)['items']==[]
    with pytest.raises(KeyError):core.last_revision(c,hostile,1,1)
    with pytest.raises(TypeError):QUERIES['event']['row']='SELECT 1'


def test_summary_query_keeps_child_and_time_scope(fixture,monkeypatch):
    from zoneinfo import ZoneInfo
    from kidontrack import packing_summary as summary
    c,_,_,_=fixture
    planner=SimpleNamespace(require_child=lambda c,uid:None,day_boundary=lambda day,zone:datetime.combine(day,time.min,zone))
    seen=[]
    def view(c,row,*args):
        seen.append((row['id'],row['child_id']))
        return {'status':'active','lines':[]}
    monkeypatch.setattr(summary.event_checklists,'view',view)
    monkeypatch.setattr(summary.transfer_checklists,'view',view)
    result=summary.summary(c,1,AT.date(),planner,None,NOW,ZoneInfo('UTC'))
    assert seen==[(1,1),(1,1)] and result['groups']==[]
