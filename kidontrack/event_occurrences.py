"""Persistent overrides of a single series-local date.

Series identity and sharing scope cannot change through an override. All
operations are transactional and use an optimistic revision. Imported holiday
intervals need a separate reconciliation flow because custody may depend on them.
"""
import json
from datetime import date,datetime,timedelta
from pydantic import BaseModel,Field
from . import db,planner

class Edit(BaseModel):
    event:planner.Event
    revision:str=Field(pattern='^[a-f0-9]{64}$')

def overlapping(c,event_id,series,start,end,has_overrides=None):
    if has_overrides is False:
        for day,left,right in series.overlapping(start,end):yield series,day,left,right
        return
    z=planner.zone(series.timezone)
    earliest=start.astimezone(z).date()-timedelta(days=366)
    latest=end.astimezone(z).date()
    overrides=dict(c.execute('SELECT day,data FROM event_overrides WHERE event_id=? AND day BETWEEN ? AND ?',
                             (event_id,str(earliest),str(latest))))
    for day,left,right in series.overlapping(start,end):
        if str(day) not in overrides:yield series,day,left,right
    for ds,raw in overrides.items():
        day=date.fromisoformat(ds)
        if raw is None or not series.repeat.matches(day):continue
        event=planner.Event.model_validate_json(raw)
        bounds=event.bounds(day)
        if bounds and bounds[0]<end and bounds[1]>start:yield event,day,*bounds

def state(c,event_id,day):
    row=c.execute('SELECT data FROM events WHERE id=? AND archived=0',(event_id,)).fetchone()
    if not row:planner.err('Not found',404)
    series=planner.Event.model_validate_json(row['data'])
    if not series.repeat.matches(day):planner.err('Unknown occurrence',404)
    override=c.execute('SELECT data FROM event_overrides WHERE event_id=? AND day=?',(event_id,str(day))).fetchone()
    raw=override['data'] if override is not None else row['data']
    effective=planner.Event.model_validate_json(raw) if raw is not None else None
    single=(effective or series).model_copy(update={'repeat':planner.Repeat(start=day)})
    from .series_history import occurrence_revision,stay_revision
    fields=[row['data'],override is not None,raw,occurrence_revision(c,event_id,day)]
    if series.parent_stay_id is not None:fields.append(stay_revision(c,series.model_dump(mode='json')))
    revision=db.digest(json.dumps(fields,ensure_ascii=False))
    editable=(day>=datetime.now(planner.zone(series.timezone)).date() and series.kind not in ('holiday','public_holiday'))
    return series,{'event':single.model_dump(mode='json'),
                   'status':'cancelled' if effective is None else 'modified' if override is not None else 'original',
                   'revision':revision,'editable':editable}

def change(c,event_id,day,revision,action,replacement=None):
    series,old=state(c,event_id,day)
    if not old['editable']:planner.err('Occurrence not editable',409)
    if old['revision']!=revision:planner.err('Occurrence changed; reload',409)
    if action=='edit':
        if (replacement.child_id,replacement.home_id,replacement.kind,replacement.timezone,replacement.parent_stay_id)!=(series.child_id,series.home_id,series.kind,series.timezone,series.parent_stay_id):
            planner.err('Occurrence identity is immutable',409)
        if replacement.repeat!=planner.Repeat(start=day) or not replacement.bounds(day):planner.err('Invalid occurrence date or time')
        planner.require_home(c,series.child_id,series.home_id)
        planner.validate_stay_link(c,replacement,event_id)
        if old['status']=='modified' and old['event']==replacement.model_dump(mode='json'):return old
        c.execute('INSERT INTO event_overrides VALUES(?,?,?) ON CONFLICT(event_id,day) DO UPDATE SET data=excluded.data',
                  (event_id,str(day),replacement.model_dump_json()))
    elif action=='cancel':
        if old['status']=='cancelled':return old
        c.execute('INSERT INTO event_overrides VALUES(?,?,NULL) ON CONFLICT(event_id,day) DO UPDATE SET data=NULL',(event_id,str(day)))
    elif action=='restore':
        if old['status']=='original':return old
        c.execute('DELETE FROM event_overrides WHERE event_id=? AND day=?',(event_id,str(day)))
    else:raise ValueError('Unknown occurrence action')
    _,new=state(c,event_id,day)
    c.execute("INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES('event',?,?,?,?,?)",
              (event_id,series.child_id,db.now(),json.dumps({'day':str(day),'before':old,'after':new},ensure_ascii=False),'occurrence:'+action))
    # Readiness is attached to the old schedule; preserve historical packing records.
    from .offline_readiness import reset_occurrence
    reset_occurrence(c,event_id,day)
    db.sync_pending(c)
    return new

def visible(c,child_id,event_id,day,*,compact=False):
    """Look up by series-local day, including different application timezones."""
    row=c.execute('SELECT data FROM events WHERE id=? AND child_id=? AND archived=0',(event_id,child_id)).fetchone()
    if not row:return None
    series=planner.Event.model_validate_json(row['data'])
    if not series.repeat.matches(day):return None
    override=c.execute('SELECT data FROM event_overrides WHERE event_id=? AND day=?',(event_id,str(day))).fetchone()
    if override is not None and override['data'] is None:return None
    event=planner.Event.model_validate_json(override['data']) if override else series
    bounds=event.bounds(day)
    if not bounds:return None
    first=bounds[0].astimezone(db.TZ).date()
    return next((e for e in planner.agenda(c,child_id,first,first,event_id=event_id,compact=compact)['events'] if e['day']==str(day)),None)

def register(router,parent):
    from fastapi import Depends
    @router.get('/series/{id}/exceptions')
    def exceptions(id:int,u=Depends(parent)):
        with db.tx(snapshot=True) as c:
            if not c.execute('SELECT 1 FROM events WHERE id=? AND archived=0',(id,)).fetchone():planner.err('Not found',404)
            return [{'day':row['day'],**state(c,id,date.fromisoformat(row['day']))[1]}
                    for row in c.execute('SELECT day FROM event_overrides WHERE event_id=? ORDER BY day',(id,))]

    @router.get('/series/{id}/occurrence/{day}')
    def get_occurrence(id:int,day:date,u=Depends(parent)):
        with db.tx(snapshot=True) as c:return state(c,id,day)[1]

    @router.put('/series/{id}/occurrence/{day}')
    def edit_occurrence(id:int,day:date,b:Edit,u=Depends(parent)):
        with db.tx(True) as c:return change(c,id,day,b.revision,'edit',b.event)

    @router.delete('/series/{id}/occurrence/{day}')
    def cancel_occurrence(id:int,day:date,revision:str,u=Depends(parent)):
        with db.tx(True) as c:return change(c,id,day,revision,'cancel')

    @router.post('/series/{id}/occurrence/{day}/restore')
    def restore_occurrence(id:int,day:date,revision:str,u=Depends(parent)):
        with db.tx(True) as c:return change(c,id,day,revision,'restore')
