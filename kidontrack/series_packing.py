"""Explicit parent-authorized recurring checklist assignment.

Rules live in the existing event_options JSON; a separate history entity keeps
policy edits from invalidating already confirmed immutable checklist snapshots.
No automatic overwrite, reactivation or use of a changed model/event revision.
"""
import json
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException, Request
from pydantic import Field, model_validator

from . import event_checklists as events, material_catalog as catalog
from .checklist_occurrences import scheduled_days
from .transfer_checklists import Token, digest, stamp, model_snapshot

KEY = 'packing_series_rule'
MAX_RULES = 20
DAYS = 7


class Change(catalog.Strict):
    revision: Token
    model_id: catalog.Id | None = None
    model_revision: catalog.Revision | None = None
    reminder_minutes: int | None = Field(None,strict=True,ge=1,le=1440)

    @model_validator(mode='after')
    def complete(self):
        if (self.model_id is None) != (self.model_revision is None) or (self.model_id is None and self.reminder_minutes is not None):
            raise ValueError('Model and revision required together')
        return self


def options(c,id):
    row=c.execute('SELECT data FROM event_options WHERE event_id=?',(id,)).fetchone()
    return json.loads(row[0]) if row else {}


def series_row(c,id,planner):
    row=c.execute(events.SELECT_SERIES+' AND e.id=?',(id,)).fetchone()
    if row is None:
        raise HTTPException(404,'Not found')
    series=planner.Event.model_validate_json(row['data'])
    if series.repeat.frequency=='once' or series.child_id!=row['child_id']:
        raise HTTPException(409,'packing_template_changed')
    return row,series


def state(c,row):
    rule=options(c,row['id']).get(KEY)
    revision=events.event_revision(c,row)
    history=c.execute("SELECT COALESCE(MAX(id),0) FROM history_log WHERE entity='event_packing_rule' AND entity_id=?",(row['id'],)).fetchone()[0]
    active=False
    if rule and rule.get('event_revision')==revision:
        try:
            model=model_snapshot(c,rule['model_id'])
            active=digest(model)==rule['model_digest']
        except HTTPException as error:
            if error.status_code not in (404,409):
                raise
    return {'rule':rule,'active':active,'revision':digest([row['id'],revision,rule,history]),'days':DAYS}


def refill(c,row,series,rule,planner,visible,now,zone):
    if not rule or rule.get('event_revision')!=events.event_revision(c,row):
        return []
    try:
        model=model_snapshot(c,rule['model_id'])
    except HTTPException as error:
        if error.status_code in (404,409):
            return []
        raise
    if digest(model)!=rule['model_digest']:
        return []
    end=planner.day_boundary(now.astimezone(zone).date()+timedelta(days=DAYS),zone)
    ids=[]
    for day in scheduled_days(series,now,end):
        # Even a cancelled historic snapshot prevents silent recreation.
        if c.execute('SELECT 1 FROM event_checklists WHERE event_id=? AND day=?',(row['id'],day.isoformat())).fetchone():
            continue
        item=events.describe(c,row,planner,visible,now,zone,day,series)
        if item and now < datetime.fromisoformat(item['at']) < end:
            ids.append(events.insert_snapshot(c,item,model,now))
    return ids


def change(c,id,body,planner,visible,now,zone):
    row,series=series_row(c,id,planner)
    current=state(c,row)
    if body.revision!=current['revision']:
        events.conflict()
    raw=options(c,id)
    old=raw.get(KEY)
    rule=None
    if body.model_id is not None:
        model=model_snapshot(c,body.model_id)
        if model['revision']!=body.model_revision:
            events.conflict()
        if old is None:
            count=c.execute("""SELECT COUNT(*) FROM event_options o JOIN events e ON e.id=o.event_id
                JOIN users u ON u.id=e.child_id WHERE e.archived=0 AND u.active=1
                AND json_type(o.data,'$.packing_series_rule')='object'""").fetchone()[0]
            if count>=MAX_RULES:
                raise HTTPException(413,'family_overlay_limit')
        rule={'model_id':model['id'],'model_name':model['name'],'model_revision':model['revision'],
              'model_digest':digest(model),'event_revision':events.event_revision(c,row),
              'reminder_minutes':body.reminder_minutes}
    if rule!=old:
        if rule is None:
            raw.pop(KEY,None)
        else:
            raw[KEY]=rule
        c.execute('INSERT INTO event_options(event_id,data) VALUES(?,?) ON CONFLICT(event_id) DO UPDATE SET data=excluded.data',
                  (id,json.dumps(raw,ensure_ascii=False)))
        c.execute("INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES('event_packing_rule',?,?,?,?,?)",
                  (id,row['child_id'],stamp(now),json.dumps(old,ensure_ascii=False),'update'))
    ids=refill(c,row,series,rule,planner,visible,now,zone)
    return {**state(c,row),'ids':ids,'changed':rule!=old or bool(ids)}


def refill_all(c,planner,visible,now,zone):
    # Bounded by configured series; read at most one extra to detect an
    # inconsistent restored database instead of silently starving policies.
    rows=c.execute("""SELECT o.event_id FROM event_options o JOIN events e ON e.id=o.event_id
        JOIN users u ON u.id=e.child_id WHERE e.archived=0 AND u.active=1
        AND json_type(o.data,'$.packing_series_rule')='object' ORDER BY o.event_id LIMIT ?""",(MAX_RULES+1,)).fetchall()
    if len(rows)>MAX_RULES:
        raise HTTPException(413,'family_overlay_limit')
    count=0
    for item in rows:
        try:
            row,series=series_row(c,item[0],planner)
            c.execute('SAVEPOINT recurring_packing')
            try:
                ids=refill(c,row,series,options(c,row['id']).get(KEY),planner,visible,now,zone)
            except BaseException:
                c.execute('ROLLBACK TO recurring_packing')
                raise
            finally:
                c.execute('RELEASE recurring_packing')
            count+=len(ids)
        except HTTPException as error:
            if error.status_code not in (404,409,413):
                raise
    return count


def register(r,parent,transaction,planner,visible,zone,clock):
    @r.get('/series/{id}/rule')
    def get_rule(id:catalog.PathId,u=Depends(parent)):
        with transaction() as c:
            row,_=series_row(c,id,planner)
            return state(c,row)

    @r.put('/series/{id}/rule')
    def set_rule(id:catalog.PathId,body:Change,request:Request,u=Depends(parent)):
        with transaction(True) as c:
            result=change(c,id,body,planner,visible,clock(),zone)
        request.state.family_read_only=not result['changed']
        return result
