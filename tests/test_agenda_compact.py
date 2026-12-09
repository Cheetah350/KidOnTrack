"""Projection parity and early aggregate cap using synthetic planner fixtures."""
from datetime import date, datetime, timedelta, timezone
import json
import sqlite3
from types import SimpleNamespace

from fastapi import HTTPException
import pytest
from kidontrack import planner, family, event_occurrences

DAY=date(2026,12,3)


@pytest.fixture
def fixture(monkeypatch):
    c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
    c.executescript('''CREATE TABLE events(id INTEGER PRIMARY KEY,child_id INT,archived INT,data TEXT);
    CREATE TABLE event_overrides(event_id INT);
    CREATE TABLE subject_material(child_id INT,subject TEXT,items TEXT);
    CREATE TABLE packing_checks(event_id INT,day TEXT,item TEXT,checked INT);
    INSERT INTO subject_material VALUES(1,'Math','["Pencil"]');
    INSERT INTO packing_checks VALUES(1,'2026-12-03','Bottle',1);''')
    for i,h,kind in [(1,None,'activity'),(2,None,'school'),(3,9,'activity'),(4,None,'holiday')]:
        raw=dict(home_id=h,kind=kind,title=f'Fixture {i}',timezone='Europe/Brussels',color='#4385dc',
                 travel=15,preparation=10,material=['Bottle'],reminder_minutes=[5,10],parent_stay_id=None)
        c.execute('INSERT INTO events VALUES(?,1,0,?)',(i,json.dumps(raw)))
    monkeypatch.setattr(planner,'Event',SimpleNamespace(model_validate_json=lambda raw:SimpleNamespace(**json.loads(raw))))
    monkeypatch.setattr(planner,'context_rules',lambda *_:[])
    monkeypatch.setattr(planner,'context_at',lambda *_,**kw:{'home_id':7,'status':'assigned','name':'Fixture home'})
    monkeypatch.setattr(planner,'school_closures',lambda *_:[])
    monkeypatch.setattr(family,'opts',lambda *_:{'subject':'Math','driver':'Fixture','pickup':'Pickup fixture','pickup_minutes':25,'travel_by_home':{'7':20}})
    def overlaps(c,event_id,series,*_):
        start=datetime(2026,12,3,8,tzinfo=timezone.utc)+timedelta(minutes=30*(event_id-1))
        yield series,DAY,start,start+timedelta(hours=1)
    monkeypatch.setattr(event_occurrences,'overlapping',overlaps)
    yield c
    c.close()


def test_compact_agenda_keeps_conflicts_and_skips_equipment_reads(fixture):
    full=planner.agenda(fixture,1,DAY,DAY)
    queries=[];fixture.set_trace_callback(queries.append)
    compact=planner.agenda(fixture,1,DAY,DAY,compact=True,max_events=3)
    fields=('id','day','title','kind','start','end','driver','preparation','departure','pickup','pickup_minutes')
    assert [{k:e[k] for k in fields} for e in compact['events']]==[{k:e[k] for k in fields} for e in full['events']]
    assert all(e['start_home']=={'status':'assigned','home_id':7,'name':'Fixture home'} for e in compact['events'])
    assert compact['conflicts']==full['conflicts'] and len(compact['conflicts'])==1
    assert [x['id'] for x in compact['events']]==[1,2,4]
    assert all('packing_checks' not in q and 'subject_material' not in q for q in queries)
    assert full['events'][0]['material']==[{'name':'Bottle','checked':True},{'name':'Pencil','checked':False}]


def test_compact_cap_counts_only_visible_occurrences(fixture):
    with pytest.raises(HTTPException) as error:
        planner.agenda(fixture,1,DAY,DAY,compact=True,max_events=2)
    assert error.value.status_code==413 and error.value.detail=='family_overlay_limit'
    assert planner.agenda(fixture,2,DAY,DAY,compact=True,max_events=0)=={'events':[],'conflicts':[]}
    with pytest.raises(ValueError):
        planner.agenda(fixture,1,DAY,DAY,max_events=-1)



def test_compact_home_is_effective_at_event_start_not_preparation(fixture,monkeypatch):
    def context(c,uid,at,**kwargs):
        if at.hour<8:
            return {'home_id':8,'status':'assigned','name':'Earlier home'}
        if at.hour==8 and at.minute<30:
            return {'home_id':7,'status':'assigned','name':'Current home'}
        return {'home_id':None,'status':'conflict','candidates':[7,8]}
    monkeypatch.setattr(planner,'context_at',context)
    compact=planner.agenda(fixture,1,DAY,DAY,compact=True)
    by_id={e['id']:e['start_home'] for e in compact['events']}
    assert by_id=={1:{'status':'assigned','home_id':7,'name':'Current home'},
                   2:{'status':'conflict','home_id':None},
                   4:{'status':'conflict','home_id':None}}
    assert planner.agenda(fixture,1,DAY,DAY)['events'][0]['context']['home_id']==8
