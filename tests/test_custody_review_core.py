"""Real SQLite savepoint/revision contracts with a synthetic planning model."""
from datetime import date, timedelta
import json
import sqlite3
from types import SimpleNamespace

from fastapi import HTTPException
from pydantic import BaseModel
import pytest
from kidontrack.custody_review import CopyBatch, edit, copy_rules
from kidontrack.custody_revision import snapshot

TODAY=date(2026,12,3)


class Repeat(BaseModel):
    start:date


class Custody(BaseModel):
    child_id:int
    home_id:int
    repeat:Repeat


class Planner:
    Custody=Custody

    @staticmethod
    def require_child(c, child):
        if child not in (1,2,3):raise HTTPException(404)

    @staticmethod
    def require_home(c, child, home):
        if home not in (child*10,child*10+1):raise HTTPException(404)

    @staticmethod
    def preview_custody(c, child, first, last):
        homes={row[0] for row in c.execute('SELECT home_id FROM custody WHERE child_id=?',(child,))}
        return [{'start':first.isoformat(),'end':last.isoformat(),
                 'status':'conflict' if len(homes)>1 else 'assigned','homes':sorted(homes)}]


@pytest.fixture
def connection():
    c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
    c.executescript('''CREATE TABLE custody(id INTEGER PRIMARY KEY,child_id INT,home_id INT,data TEXT);
    CREATE TABLE history_log(id INTEGER PRIMARY KEY,entity TEXT,entity_id INT,data TEXT);
    CREATE TRIGGER history BEFORE UPDATE ON custody BEGIN INSERT INTO history_log(entity,entity_id,data) VALUES('custody',OLD.id,OLD.data);END;''')
    c.execute('INSERT INTO custody VALUES(1,1,10,?)',(Custody(child_id=1,home_id=10,repeat={'start':TODAY}).model_dump_json(),));c.commit()
    yield c
    c.close()


def revision(c):return snapshot(c,1)['revision']


def test_edit_preview_never_writes_and_stale_review_refused(connection):
    c=connection;old=revision(c);calls=[]
    body=SimpleNamespace(revision=old,rule=Custody(child_id=1,home_id=11,repeat={'start':TODAY}),confirm=False,review=None)
    with c:
        result=edit(c,1,body,Planner,TODAY,lambda _:calls.append(1))
    assert result['reports'][0]['segments'][0]['homes']==[11]
    assert revision(c)==old and c.execute('SELECT COUNT(*) FROM history_log').fetchone()[0]==0
    assert calls==[]
    body.confirm=True;body.review='0'*64
    with pytest.raises(HTTPException):edit(c,1,body,Planner,TODAY,lambda _:None)
    body.review=result['review']
    with c:assert edit(c,1,body,Planner,TODAY,lambda _:calls.append(1))['ids']==[1]
    assert calls==[1] and revision(c)!=old
    assert c.execute('SELECT COUNT(*) FROM history_log').fetchone()[0]==1
    with pytest.raises(HTTPException):edit(c,1,body,Planner,TODAY,lambda _:None)


def test_noop_edit_has_no_history_or_sync(connection):
    c=connection;old=revision(c);calls=[]
    body=SimpleNamespace(revision=old,rule=Custody.model_validate(snapshot(c,1)['rule']),confirm=False,review=None)
    result=edit(c,1,body,Planner,TODAY,lambda _:calls.append(1))
    body.confirm=True;body.review=result['review']
    result=edit(c,1,body,Planner,TODAY,lambda _:calls.append(1))
    assert result['confirmed'] and not result['changed'] and result['ids']==[1]
    assert not calls and revision(c)==old
    assert c.execute('SELECT COUNT(*) FROM history_log').fetchone()[0]==0


def test_reverted_target_rule_invalidates_copy(connection):
    c=connection
    other=Custody(child_id=2,home_id=20,repeat={'start':date(2026,12,4)})
    c.execute('INSERT INTO custody VALUES(2,2,20,?)',(other.model_dump_json(),))
    body=CopyBatch(revision=revision(c),targets=[{'child_id':2,'home_id':20,'start':TODAY}])
    first=copy_rules(c,1,body,Planner,TODAY,lambda _:None)
    c.execute("UPDATE custody SET data=json_set(data,'$.repeat.start','2026-12-05') WHERE id=2")
    c.execute('UPDATE custody SET data=? WHERE id=2',(other.model_dump_json(),))
    with pytest.raises(HTTPException) as error:
        copy_rules(c,1,body.model_copy(update={'confirm':True,'review':first['review']}),Planner,TODAY,lambda _:None)
    assert error.value.status_code==409
    assert c.execute('SELECT COUNT(*) FROM custody').fetchone()[0]==2


def test_copy_multiple_children_is_atomic_and_does_not_change_source(connection):
    c=connection;old=revision(c);calls=[]
    body=CopyBatch(revision=old,targets=[{'child_id':2,'home_id':20,'start':TODAY}, {'child_id':3,'home_id':30,'start':TODAY}])
    with c:result=copy_rules(c,1,body,Planner,TODAY,lambda _:calls.append(1))
    assert len(result['reports'])==2 and c.execute('SELECT COUNT(*) FROM custody').fetchone()[0]==1
    with c:
        applied=copy_rules(c,1,body.model_copy(update={'confirm':True,'review':result['review']}),Planner,TODAY,lambda _:calls.append(1))
    assert len(applied['ids'])==2 and calls==[1] and revision(c)==old
    assert c.execute('SELECT COUNT(*) FROM custody').fetchone()[0]==3
    with pytest.raises(HTTPException):copy_rules(c,1,body,Planner,TODAY,lambda _:None)


def test_copy_conflicting_home_and_changed_scope(connection):
    c=connection;old=revision(c)
    body=CopyBatch(revision=old,targets=[{'child_id':2,'home_id':20,'start':TODAY}])
    first=copy_rules(c,1,body,Planner,TODAY,lambda _:None)
    c.execute('INSERT INTO custody VALUES(2,2,21,?)',(Custody(child_id=2,home_id=21,repeat={'start':TODAY}).model_dump_json(),))
    with pytest.raises(HTTPException):copy_rules(c,1,body.model_copy(update={'confirm':True,'review':first['review']}),Planner,TODAY,lambda _:None)
    second=copy_rules(c,1,body,Planner,TODAY,lambda _:None)
    assert second['reports'][0]['segments'][0]['status']=='conflict'
    with pytest.raises(HTTPException):copy_rules(c,1,body.model_copy(update={'confirm':True,'review':second['review']}),Planner,TODAY,lambda _:None)
    assert c.execute('SELECT COUNT(*) FROM custody').fetchone()[0]==2


@pytest.mark.parametrize('target',[{'child_id':1,'home_id':10,'start':TODAY}, {'child_id':2,'home_id':10,'start':TODAY}, {'child_id':2,'home_id':20,'start':date(2026,12,2)}])
def test_invalid_copy_target(connection,target):
    with pytest.raises(HTTPException):copy_rules(connection,1,CopyBatch(revision=revision(connection),targets=[target]),Planner,TODAY,lambda _:None)
    assert connection.execute('SELECT COUNT(*) FROM custody').fetchone()[0]==1

def test_review_covers_a_full_year_and_binds_late_conflicts(connection):
    c=connection;old=revision(c)
    class AnnualPlanner(Planner):
        @staticmethod
        def preview_custody(c,child,first,last):
            result=Planner.preview_custody(c,child,first,last)
            # A fixture conflict occurs after the former 93-day review.
            collision=first+timedelta(days=180)
            if first<=collision<=last:
                result.append({'start':collision.isoformat(),'end':last.isoformat(),'status':'conflict','homes':[20,21]})
            return result
    body=CopyBatch(revision=old,targets=[{'child_id':2,'home_id':20,'start':TODAY}])
    result=copy_rules(c,1,body,AnnualPlanner,TODAY,lambda _:None)
    report=result['reports'][0]
    assert (date.fromisoformat(report['last'])-date.fromisoformat(report['first'])).days==365
    assert any(s['status']=='conflict' for s in report['segments'])
    with pytest.raises(HTTPException) as error:
        copy_rules(c,1,body.model_copy(update={'confirm':True,'review':result['review']}),AnnualPlanner,TODAY,lambda _:None)
    assert error.value.status_code==409
    assert c.execute('SELECT COUNT(*) FROM custody').fetchone()[0]==1
