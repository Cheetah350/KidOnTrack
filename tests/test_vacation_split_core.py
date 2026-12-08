"""Synthetic SQLite contracts for revision-bound holiday splits."""
from datetime import date,datetime,time,timedelta
import sqlite3

import pytest
from fastapi import HTTPException
from pydantic import BaseModel
from kidontrack import db,planner,vacation_plans


class Body(BaseModel):
    child_id:int=1
    event_id:int=1
    home_a:int=1
    home_b:int=2
    transfer:datetime
    alternate_year:bool=False
    reference_year:int=2090
    first_home_a:bool=True
    confirm:bool=False
    revision:str|None=None


@pytest.fixture
def conn(monkeypatch):
    c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
    c.executescript('''
    CREATE TABLE users(id INTEGER PRIMARY KEY,role TEXT,active INT);
    INSERT INTO users VALUES(1,'child',1);
    CREATE TABLE homes(id INTEGER PRIMARY KEY,child_id INT,name TEXT,color TEXT,archived INT DEFAULT 0);
    INSERT INTO homes VALUES(1,1,'A','#111111',0),(2,1,'B','#222222',0),(3,1,'C','#333333',0);
    CREATE TABLE events(id INTEGER PRIMARY KEY,child_id INT,data TEXT,archived INT DEFAULT 0);
    CREATE TABLE event_overrides(event_id INT,day TEXT,data TEXT,PRIMARY KEY(event_id,day));
    CREATE TABLE custody(id INTEGER PRIMARY KEY,child_id INT,home_id INT,data TEXT);
    CREATE TABLE history_log(id INTEGER PRIMARY KEY,entity TEXT,entity_id INT,child_id INT,changed TEXT,data TEXT,action TEXT);
    CREATE TRIGGER custody_history_update BEFORE UPDATE ON custody BEGIN INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES('custody',OLD.id,OLD.child_id,strftime('%Y-%m-%dT%H:%M:%SZ','now'),OLD.data,'update'); END;
    CREATE TRIGGER custody_history_delete BEFORE DELETE ON custody BEGIN INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES('custody',OLD.id,OLD.child_id,strftime('%Y-%m-%dT%H:%M:%SZ','now'),OLD.data,'delete'); END;
    CREATE TRIGGER event_history_update BEFORE UPDATE ON events WHEN OLD.data<>NEW.data OR OLD.archived<>NEW.archived BEGIN INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES('event',OLD.id,OLD.child_id,strftime('%Y-%m-%dT%H:%M:%SZ','now'),OLD.data,'update'); END;
    CREATE TABLE sync_calls(marker INT);
    CREATE TABLE holiday_links(event_id INT,profile_id INT,source_missing INT DEFAULT 0,external_key TEXT DEFAULT 'fixture',source_data TEXT DEFAULT '{}');
    CREATE TABLE holiday_changes(id INTEGER PRIMARY KEY,profile_id INT,detail TEXT,ack INT DEFAULT 0);
    CREATE TABLE school_profiles(id INTEGER PRIMARY KEY,data TEXT,enabled INT);
    ''')
    vacation_plans.migrate(c)
    from kidontrack import annual_policies
    annual_policies.migrate(c)
    monkeypatch.setattr(db,'sync_pending',lambda c:c.execute('INSERT INTO sync_calls VALUES(1)'))
    monkeypatch.setattr(db,'TZ',planner.zone('Europe/Brussels'))
    try:yield c
    finally:c.close()


def setup(c,zone='Europe/Brussels',excluded=False):
    d=date(2090,5,10)
    e=planner.Event(child_id=1,title='Break',kind='holiday',repeat={'start':d,'excluded':[d] if excluded else []},
                    end_day_offset=4,timezone=zone)
    c.execute('INSERT INTO events(id,child_id,data) VALUES(1,1,?)',(e.model_dump_json(),))
    return e,Body(transfer=planner.local(d+timedelta(days=2),time(12),planner.zone(zone)))


def state(c):
    return tuple(tuple(tuple(r) for r in c.execute(f'SELECT * FROM {table} ORDER BY 1'))
                 for table in ('custody','vacation_plans','history_log','sync_calls'))


def confirm(c,body,revision):
    return vacation_plans.split(c,body.model_copy(update={'confirm':True,'revision':revision}))


def rejected(fn,code=409):
    with pytest.raises(HTTPException) as exc:fn()
    assert exc.value.status_code==code


def rule(c,home,day,priority=20):
    r=planner.Custody(child_id=1,home_id=home,priority=priority,repeat={'start':day})
    return c.execute('INSERT INTO custody(child_id,home_id,data) VALUES(1,?,?)',(home,r.model_dump_json())).lastrowid


def test_first_confirm_requires_preview_and_exact_noop_is_read_only(conn):
    _,b=setup(conn);before=state(conn)
    rejected(lambda:confirm(conn,b,None))
    p=vacation_plans.split(conn,b)
    assert not p['changed'] and not p['issues'] and state(conn)==before
    rejected(lambda:confirm(conn,b,'0'*64))
    assert state(conn)==before
    assert confirm(conn,b,p['revision'])['changed']
    assert planner.context_at(conn,1,b.transfer)['home_id']==2
    saved=state(conn);assert len(saved[0])==2 and len(saved[3])==1
    p=vacation_plans.split(conn,b);assert state(conn)==saved
    assert not confirm(conn,b,p['revision'])['changed'] and state(conn)==saved


def test_priority_override_to_wrong_home_is_reported(conn):
    e,b=setup(conn);rule(conn,3,e.repeat.start)
    before=state(conn);p=vacation_plans.split(conn,b)
    assert p['issues'] and p['issues'][0]['status']=='wrong_home'
    assert p['issues'][0]['home_id']==3 and p['issues'][0]['expected_home_id']==1
    rejected(lambda:confirm(conn,b,p['revision']))
    assert state(conn)==before


def test_family_day_projection_includes_previous_civil_day(conn):
    e,b=setup(conn,'Pacific/Kiritimati');a,end=e.bounds(e.repeat.start)
    assert a.astimezone(db.TZ).date()<e.repeat.start
    p=vacation_plans.split(conn,b)
    assert not p['issues']
    assert datetime.fromisoformat(p['segments'][0]['start'])==a
    assert datetime.fromisoformat(p['segments'][-1]['end'])==end
    assert confirm(conn,b,p['revision'])['changed']


def test_event_edit_revert_invalidates_token(conn):
    e,b=setup(conn);p=vacation_plans.split(conn,b)
    conn.execute('UPDATE events SET data=? WHERE id=1',(e.model_copy(update={'title':'Other'}).model_dump_json(),))
    conn.execute('UPDATE events SET data=? WHERE id=1',(e.model_dump_json(),))
    before=state(conn);rejected(lambda:confirm(conn,b,p['revision']));assert state(conn)==before


def test_custody_edit_revert_invalidates_token(conn):
    e,b=setup(conn);rid=rule(conn,1,e.repeat.start-timedelta(days=5),0)
    original=conn.execute('SELECT data FROM custody WHERE id=?',(rid,)).fetchone()[0]
    p=vacation_plans.split(conn,b)
    changed=planner.Custody.model_validate_json(original).model_copy(update={'priority':20}).model_dump_json()
    conn.execute('UPDATE custody SET data=? WHERE id=?',(changed,rid))
    conn.execute('UPDATE custody SET data=? WHERE id=?',(original,rid))
    before=state(conn);rejected(lambda:confirm(conn,b,p['revision']));assert state(conn)==before


def test_cancelled_and_excluded_holiday_refused(conn):
    e,b=setup(conn)
    conn.execute('INSERT INTO event_overrides VALUES(1,?,NULL)',(str(e.repeat.start),))
    rejected(lambda:vacation_plans.split(conn,b),400)
    conn.execute('DELETE FROM event_overrides')
    repeat=e.repeat.model_copy(update={'excluded':[e.repeat.start]})
    conn.execute('UPDATE events SET data=? WHERE id=1',(e.model_copy(update={'repeat':repeat}).model_dump_json(),))
    rejected(lambda:vacation_plans.split(conn,b),400)


def test_alternate_year_and_revise_preserve_rule_ids(conn):
    e,b=setup(conn);b=b.model_copy(update={'alternate_year':True,'reference_year':2089})
    p=vacation_plans.split(conn,b)
    assert [r['home_id'] for r in p['rules']]==[2,1]
    confirm(conn,b,p['revision']);before=state(conn)
    b=b.model_copy(update={'transfer':b.transfer+timedelta(hours=1)})
    p=vacation_plans.split(conn,b);assert len(p['replaces'])==2 and state(conn)==before
    assert confirm(conn,b,p['revision'])['changed']
    after=state(conn)
    assert [r[0] for r in before[0]]==[r[0] for r in after[0]]
    assert len(after[2])==2 and len(after[3])==2


def test_review_rejects_missing_coverage(conn):
    e,b=setup(conn);a,end=e.bounds(e.repeat.start)
    rejected(lambda:vacation_plans.review_segments([{'start':b.transfer.isoformat(),'end':end.isoformat(),
                 'status':'assigned','home_id':2}],[(a,b.transfer,1),(b.transfer,end,2)]))

def test_named_annual_batch_preview_and_alternation(conn):
    from kidontrack.annual_vacations import Annual,review
    e,b=setup(conn)
    next_year=e.model_copy(update={'repeat':e.repeat.model_copy(update={'start':date(2091,5,11)})})
    conn.execute('INSERT INTO events(id,child_id,data) VALUES(2,1,?)',(next_year.model_dump_json(),))
    body=Annual(child_id=1,event_ids=[1,2],home_a=1,home_b=2,transfer_day=2,transfer_time=time(12),reference_year=2090)
    before=state(conn)
    result=review(conn,body,Body)
    assert not result['issues'] and state(conn)==before
    assert [[r['home_id'] for r in p['rules']] for p in result['reports']]==[[1,2],[2,1]]
    applied=review(conn,body.model_copy(update={'confirm':True,'revision':result['revision']}),Body)
    assert applied['changed'] and len(state(conn)[0])==4 and len(state(conn)[3])==1
    assert planner.context_at(conn,1,planner.local(date(2091,5,11),time(12),db.TZ))['home_id']==2


def test_named_annual_batch_refuses_mixed_source_and_stale_review(conn):
    from kidontrack.annual_vacations import Annual,review
    e,b=setup(conn)
    other=e.model_copy(update={'repeat':e.repeat.model_copy(update={'start':date(2091,5,11)})})
    conn.execute('INSERT INTO events(id,child_id,data) VALUES(2,1,?)',(other.model_dump_json(),))
    body=Annual(child_id=1,event_ids=[1,2],home_a=1,home_b=2,transfer_day=2,transfer_time=time(12),reference_year=2090)
    conn.execute("INSERT INTO school_profiles VALUES(1,'profile-a',1)")
    conn.execute('INSERT INTO holiday_links(event_id,profile_id,source_missing) VALUES(1,1,0)')
    rejected(lambda:review(conn,body,Body),422)
    conn.execute('INSERT INTO holiday_links(event_id,profile_id,source_missing) VALUES(2,1,0)')
    preview=review(conn,body,Body)
    conn.execute('UPDATE holiday_links SET source_missing=1 WHERE event_id=2')
    before=state(conn)
    rejected(lambda:review(conn,body.model_copy(update={'confirm':True,'revision':preview['revision']}),Body))
    assert state(conn)==before

def test_persistent_annual_policy_only_proposes_matching_future_holidays(conn):
    from kidontrack import annual_policies
    from kidontrack.annual_vacations import Annual,review
    e,b=setup(conn)
    conn.execute("INSERT INTO school_profiles VALUES(1,'profile-a',1),(2,'profile-b',1)")
    conn.execute('INSERT INTO holiday_links(event_id,profile_id,source_missing) VALUES(1,1,0)')
    body=Annual(child_id=1,event_ids=[1],home_a=1,home_b=2,transfer_day=2,transfer_time=time(12),reference_year=2090,save_policy=True)
    p=review(conn,body,Body)
    assert conn.execute('SELECT COUNT(*) FROM annual_policies').fetchone()[0]==0
    assert review(conn,body.model_copy(update={'confirm':True,'revision':p['revision']}),Body)['changed']
    before=state(conn)
    for id,year,profile in ((2,2091,1),(3,2092,2),(4,2093,1)):
        event=e.model_copy(update={'repeat':e.repeat.model_copy(update={'start':date(year,5,11)})})
        conn.execute('INSERT INTO events(id,child_id,data) VALUES(?,1,?)',(id,event.model_dump_json()))
        conn.execute('INSERT INTO holiday_links(event_id,profile_id,source_missing) VALUES(?,?,?)',(id,profile,int(id==4)))
    now=planner.local(date(2090,1,1),time(12),db.TZ)
    policy=annual_policies.list_policies(conn,1,planner,now)[0]
    assert [event['id'] for event in policy['candidates']]==[2]
    assert state(conn)==before
    conn.execute("UPDATE holiday_links SET external_key='next' WHERE event_id=2")
    conn.execute("INSERT INTO holiday_changes(profile_id,detail) VALUES(1,?)", ('{"external_id":"next"}',))
    assert annual_policies.list_policies(conn,1,planner,now)[0]['candidates']==[]
    conn.execute('UPDATE holiday_changes SET ack=1')
    assert [event['id'] for event in annual_policies.list_policies(conn,1,planner,now)[0]['candidates']]==[2]
    following=body.model_copy(update={'event_ids':[2],'policy_id':policy['id'],'policy_revision':policy['revision']})
    proposed=review(conn,following,Body)
    assert not proposed['issues']
    assert annual_policies.archive(conn,policy['id'],annual_policies.Archive(revision=policy['revision']),planner,now)
    rejected(lambda:review(conn,following.model_copy(update={'confirm':True,'revision':proposed['revision']}),Body))
    assert len(state(conn)[0])==2
