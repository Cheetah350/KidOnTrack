"""Persistent named holiday policies. Suggest only; no automatic custody writes."""
import json
from datetime import datetime,timedelta,timezone
from fastapi import Depends, HTTPException, Request
from . import material_catalog as catalog
from .holiday_review import stable
from .transfer_checklists import digest,stamp

MAX_POLICIES=20
MAX_MATCHES=100


def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS annual_policies(
        id INTEGER PRIMARY KEY AUTOINCREMENT,child_id INTEGER NOT NULL REFERENCES users(id),
        title TEXT NOT NULL,source TEXT NOT NULL,data TEXT NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1,enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
        UNIQUE(child_id,title,source))""")


def source(c,id):
    links=c.execute("""SELECT l.profile_id,l.source_missing,p.data,p.enabled
        FROM holiday_links l LEFT JOIN school_profiles p ON p.id=l.profile_id
        WHERE l.event_id=? ORDER BY l.profile_id""",(id,)).fetchall()
    if any(link['source_missing'] or not link['enabled'] for link in links):
        return None
    return stable([[link['profile_id'],digest(link['data'])] for link in links])


def context(c,body,items):
    sources=[source(c,item[4].event_id) for item in items]
    if None in sources or len(set(sources))!=1:
        raise HTTPException(409,'calendar_conflict')
    title=items[0][0];key=sources[0]
    row=c.execute('SELECT * FROM annual_policies WHERE child_id=? AND title=? AND source=?',
                  (body.child_id,title,key)).fetchone()
    if body.policy_id is not None and (not row or not row['enabled'] or row['id']!=body.policy_id or row['revision']!=body.policy_revision):
        raise HTTPException(409,'calendar_conflict')
    if body.save_policy and (row is None or not row['enabled']) and c.execute('SELECT COUNT(*) FROM annual_policies WHERE enabled=1').fetchone()[0]>=MAX_POLICIES:
        raise HTTPException(413,'family_overlay_limit')
    return title,key,dict(row) if row else None


def save(c,body,ctx,now):
    title,key,old=ctx
    payload=body.model_dump(mode='json',include={'home_a','home_b','transfer_day','transfer_time','reference_year','first_home_a','alternate_year'})
    raw=stable(payload)
    if old and old['enabled'] and old['data']==raw:
        return False
    c.execute("""INSERT INTO annual_policies(child_id,title,source,data) VALUES(?,?,?,?)
        ON CONFLICT(child_id,title,source) DO UPDATE SET data=excluded.data,enabled=1,revision=annual_policies.revision+1""",
        (body.child_id,title,key,raw))
    id=c.execute('SELECT id FROM annual_policies WHERE child_id=? AND title=? AND source=?',(body.child_id,title,key)).fetchone()[0]
    c.execute("INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES('annual_policy',?,?,?,?,?)",
              (id,body.child_id,stamp(now),stable(old),'update'))
    return True


def proposals(c,row,planner,now):
    # Source and name must match exactly; no translated-title or date inference.
    uid=row['child_id']
    first=(now-timedelta(days=1)).date().isoformat()
    rows=c.execute("""SELECT id,data FROM events e WHERE child_id=? AND archived=0
        AND json_extract(data,'$.kind')='holiday'
        AND COALESCE(json_extract(data,'$.repeat.frequency'),'once')='once'
        AND json_extract(data,'$.title')=? AND json_extract(data,'$.repeat.start')>=?
        AND NOT EXISTS(SELECT 1 FROM vacation_plans p WHERE p.event_id=e.id)
        AND NOT EXISTS(SELECT 1 FROM event_overrides o WHERE o.event_id=e.id)
        ORDER BY id LIMIT ?""",(uid,row['title'],first,MAX_MATCHES+1)).fetchall()
    if len(rows)>MAX_MATCHES:
        return [],True
    from .vacation_plans import holiday_provenance
    result=[]
    for event in rows:
        if source(c,event['id'])!=row['source'] or holiday_provenance(c,event['id']) is None:
            continue
        model=planner.Event.model_validate_json(event['data'])
        bounds=model.bounds(model.repeat.start)
        if model.child_id!=uid or not model.repeat.matches(model.repeat.start) or not bounds or bounds[0]<=now:
            continue
        result.append({'id':event['id'],'title':model.title,'repeat':{'start':model.repeat.start.isoformat()},'timezone':model.timezone})
    # Explicit parent selection still required, including ambiguous same-year candidates.
    return sorted(result,key=lambda event:(event['repeat']['start'],event['id'])),False


def list_policies(c,uid,planner,now):
    planner.require_child(c,uid)
    rows=c.execute('SELECT * FROM annual_policies WHERE child_id=? AND enabled=1 ORDER BY id LIMIT ?',(uid,MAX_POLICIES+1)).fetchall()
    if len(rows)>MAX_POLICIES:
        raise HTTPException(413,'family_overlay_limit')
    out=[]
    for row in rows:
        data=json.loads(row['data'])
        homes_valid=all(c.execute('SELECT 1 FROM homes WHERE id=? AND child_id=? AND archived=0',(data[key],uid)).fetchone() for key in ('home_a','home_b'))
        candidates,limited=proposals(c,row,planner,now) if homes_valid else ([],False)
        out.append({'id':row['id'],'revision':row['revision'],'title':row['title'],'plan':data,'candidates':candidates,
                    'limited':limited,'homes_valid':bool(homes_valid)})
    return out


class Archive(catalog.Strict):
    revision:catalog.Revision


def archive(c,id,body,planner,now):
    row=c.execute('SELECT * FROM annual_policies WHERE id=?',(id,)).fetchone()
    if row is None:
        raise HTTPException(404,'Not found')
    planner.require_child(c,row['child_id'])
    if row['revision']!=body.revision:
        raise HTTPException(409,'calendar_conflict')
    if not row['enabled']:
        return False
    c.execute('UPDATE annual_policies SET enabled=0,revision=revision+1 WHERE id=?',(id,))
    c.execute("INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES('annual_policy',?,?,?,?,?)",
              (id,row['child_id'],stamp(now),stable(dict(row)),'archive'))
    return True


def register(r,parent,transaction,planner):
    @r.get('/vacation-policies')
    def policies(child_id:int,u=Depends(parent)):
        with transaction() as c:
            return list_policies(c,child_id,planner,datetime.now(timezone.utc))

    @r.patch('/vacation-policies/{id}/archive')
    def disable(id:catalog.PathId,body:Archive,request:Request,u=Depends(parent)):
        with transaction(True) as c:
            changed=archive(c,id,body,planner,datetime.now(timezone.utc))
        request.state.family_read_only=not changed
        return {'changed':changed}
