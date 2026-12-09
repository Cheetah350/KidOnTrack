"""Isolated checks for source-bound, date-scoped presentation data."""
from contextlib import closing
import sqlite3

import pytest
from fastapi import HTTPException
from kidontrack import free_text as text


def test_scoped_text_projection_and_cutoffs():
    with closing(sqlite3.connect(':memory:')) as c:
        c.row_factory=sqlite3.Row
        c.execute('''CREATE TABLE history_log(id INTEGER PRIMARY KEY,entity TEXT,entity_id INTEGER,
            child_id INTEGER,changed TEXT,data TEXT,action TEXT)''')
        shared=('event_text',1,10,'Original',1)
        scope=('occurrence_text',1,10,'Original',['2027-01-03','r1'])
        day='2027-01-03'
        def save(args,lang,value,**kwargs):
            current=text.state(c,*args,**kwargs)
            return text.change(c,*args,lang,text.Edit(revision=current['revision'],text=value),120,**kwargs)
        save(shared,'nl','Series')
        save(shared,'fr','Shared FR')
        _,variants=text.latest(c,'event_text',1,10)
        old=save(scope,'nl','First',day=day)
        boundary=c.execute('SELECT MAX(id) FROM history_log').fetchone()[0]
        save(scope,'nl','Second',day=day)
        assert text.event_projection(c,1,10,'Original',variants,day=day)=={'text_variants':{'nl':'Second','fr':'Shared FR'}}
        assert text.event_projection(c,1,10,'Original',variants,day=day,before=boundary)=={'text_variants':{'nl':'First','fr':'Shared FR'}}
        assert text.event_projection(c,1,10,'Original',variants,day='2027-01-04')=={'text_variants':{'nl':'Series','fr':'Shared FR'}}
        assert text.event_projection(c,1,11,'Original',{},day=day)=={}
        assert text.event_projection(c,1,10,'Changed',variants,day=day)=={}
        with pytest.raises(HTTPException) as stale:
            text.change(c,*scope,'nl',text.Edit(revision=old['revision'],text='Stale'),120,day=day)
        assert stale.value.status_code==409
        save(scope,'nl','',day=day)
        assert text.event_projection(c,1,10,'Original',variants,day=day)=={'text_variants':{'nl':'Series','fr':'Shared FR'}}
        row={'title':'Original'}
        budget=text.Projection(1)
        budget.add(row,text.event_projection(c,1,10,'Original',variants,day=day))
        assert budget.limited and row=={'title':'Original'}
