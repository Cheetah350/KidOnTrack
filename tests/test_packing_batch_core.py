"""Real SQLite tests with a small synthetic event model, no family server."""
import json
import sqlite3
from datetime import datetime, date, time, timedelta, timezone

import pytest
from fastapi import HTTPException
from pydantic import BaseModel, Field
from kidontrack.packing_batch import Batch, apply_batch, targets, merge_material

NOW = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)


class Repeat(BaseModel):
    start: date
    frequency: str = 'once'
    excluded: list[date] = Field(default_factory=list)

    def matches(self, day):
        return day == self.start and day not in self.excluded


class Event(BaseModel):
    child_id: int
    title: str
    repeat: Repeat
    material: list[str] = Field(default_factory=list)
    kind: str = 'camp'
    home_id: int | None = None

    def bounds(self, day):
        start = datetime.combine(day, time(18), timezone.utc)
        return start, start + timedelta(hours=1)


@pytest.fixture
def db():
    c = sqlite3.connect(':memory:')
    c.row_factory = sqlite3.Row
    c.executescript('''CREATE TABLE users(id INTEGER PRIMARY KEY,name TEXT,active INT,role TEXT);
    CREATE TABLE homes(id INTEGER PRIMARY KEY,child_id INT,archived INT);
    CREATE TABLE events(id INTEGER PRIMARY KEY,child_id INT,data TEXT,archived INT DEFAULT 0);
    CREATE TABLE event_overrides(event_id INT,day TEXT,data TEXT);
    CREATE TABLE packing_templates(id INTEGER PRIMARY KEY,name TEXT,items TEXT,revision INT);
    CREATE TABLE packing_checks(event_id INT,item TEXT,checked INT);
    CREATE TABLE history_log(id INTEGER PRIMARY KEY,entity TEXT,entity_id INT,data TEXT);
    CREATE TRIGGER history BEFORE UPDATE ON events WHEN OLD.data<>NEW.data OR OLD.archived<>NEW.archived
    BEGIN INSERT INTO history_log(entity,entity_id,data) VALUES('event',OLD.id,OLD.data);END;
    INSERT INTO users VALUES(1,'Alex',1,'child'),(2,'Casey',1,'child'),(3,'Archived',0,'child');
    INSERT INTO homes VALUES(1,1,1);
    INSERT INTO packing_templates VALUES(1,'Camp','["Bottle","Shoes"]',1);
    INSERT INTO packing_checks VALUES(1,'Bottle',1);''')
    for i, child, day, extra in [(1,1,'2026-12-04',{}),(2,2,'2026-12-05',{}),
                                 (3,1,'2026-12-02',{}),(4,1,'2026-12-06',{'kind':'holiday'}),
                                 (5,1,'2026-12-06',{'home_id':1}),(6,3,'2026-12-06',{}),
                                 (7,1,'2026-12-06',{}),(8,1,'2026-12-06',{'repeat':{'start':'2026-12-06','frequency':'weekly'}})]:
        event = {'child_id':child,'title':'Trip','repeat':{'start':day,'frequency':'once'},'material':['Bottle'],
                 'kind':'camp','custom_future_field':'keep',**extra}
        c.execute('INSERT INTO events(id,child_id,data) VALUES(?,?,?)',(i,child,json.dumps(event)))
    c.execute("INSERT INTO event_overrides VALUES(7,'2026-12-06','{}')")
    c.commit()
    yield c
    c.close()


def test_preview_and_confirm_multiple_children(db):
    assert [x['event_id'] for x in targets(db,Event,NOW,7)] == [1,2]
    calls=[]
    first=apply_batch(db,1,Batch(event_ids=[2,1]),Event,NOW,lambda c:calls.append(1))
    assert not first['confirmed'] and not first['changed'] and [x['added'] for x in first['targets']]==[['Shoes'],['Shoes']]
    assert db.execute('SELECT COUNT(*) FROM history_log').fetchone()[0]==0
    assert not calls
    body=Batch(event_ids=[1,2],confirm=True,revision=first['revision'])
    with db:
        assert apply_batch(db,1,body,Event,NOW,lambda c:calls.append(1))['changed']
    assert calls==[1]
    for i in (1,2):
        current=json.loads(db.execute('SELECT data FROM events WHERE id=?',(i,)).fetchone()[0])
        assert current['material']==['Bottle','Shoes'] and current['custom_future_field']=='keep'
    assert db.execute('SELECT COUNT(*) FROM history_log').fetchone()[0]==2
    assert db.execute('SELECT checked FROM packing_checks').fetchone()[0]==1
    with pytest.raises(HTTPException) as error:
        apply_batch(db,1,body,Event,NOW,lambda c:None)
    assert error.value.status_code==409
    repeat=apply_batch(db,1,Batch(event_ids=[1,2]),Event,NOW,lambda c:None)
    assert all(not x['added'] for x in repeat['targets'])
    assert not apply_batch(db,1,Batch(event_ids=[1,2],confirm=True,revision=repeat['revision']),Event,NOW,lambda c:calls.append(1))['changed']
    assert calls==[1]


@pytest.mark.parametrize('bad',[3,4,5,6,7,8,999])
def test_ineligible_targets_are_atomic(db,bad):
    with pytest.raises(HTTPException):
        apply_batch(db,1,Batch(event_ids=[1,bad]),Event,NOW,lambda c:None)
    assert db.execute('SELECT COUNT(*) FROM history_log').fetchone()[0]==0


def test_revision_detects_template_and_event_edits(db):
    body=Batch(event_ids=[1,2])
    revision=apply_batch(db,1,body,Event,NOW,lambda c:None)['revision']
    db.execute("UPDATE packing_templates SET revision=revision+1 WHERE id=1")
    with pytest.raises(HTTPException):
        apply_batch(db,1,Batch(event_ids=[1,2],confirm=True,revision=revision),Event,NOW,lambda c:None)
    revision=apply_batch(db,1,body,Event,NOW,lambda c:None)['revision']
    db.execute("UPDATE events SET data=json_set(data,'$.title','Changed') WHERE id=2")
    with pytest.raises(HTTPException):
        apply_batch(db,1,Batch(event_ids=[1,2],confirm=True,revision=revision),Event,NOW,lambda c:None)
    assert json.loads(db.execute('SELECT data FROM events WHERE id=1').fetchone()[0])['material']==['Bottle']


def test_reverted_edit_invalidates_preview(db):
    body = Batch(event_ids=[1,2])
    revision = apply_batch(db,1,body,Event,NOW,lambda c:None)['revision']
    original = db.execute('SELECT data FROM events WHERE id=2').fetchone()[0]
    db.execute("UPDATE events SET data=json_set(data,'$.title','Changed') WHERE id=2")
    db.execute('UPDATE events SET data=? WHERE id=2',(original,))
    with pytest.raises(HTTPException) as error:
        apply_batch(db,1,Batch(event_ids=[1,2],confirm=True,revision=revision),Event,NOW,lambda c:None)
    assert error.value.status_code == 409
    assert json.loads(db.execute('SELECT data FROM events WHERE id=1').fetchone()[0])['material']==['Bottle']


def test_limits_and_exact_labels():
    assert merge_material(['A','A','a'],['A','B'])==['A','A','a','B']
    with pytest.raises(HTTPException):
        merge_material([str(i) for i in range(80)],['new'])
    with pytest.raises(HTTPException):
        merge_material([],['😀'*100+str(i) for i in range(12)])
    with pytest.raises(ValueError):
        Batch(event_ids=[1,1])
    with pytest.raises(ValueError):
        Batch(event_ids=[1],confirm=True)
