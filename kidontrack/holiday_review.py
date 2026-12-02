"""Explicit review of observed school-calendar changes.

Provider observations never rewrite custody rules. Only a confirmed, fresh
preview may replace an upcoming holiday; completed history is not changed.
"""
import json
from datetime import date,datetime,timedelta,timezone
from pydantic import BaseModel,Field
from . import db,planner

def stable(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def observe(c,profile_id,profile_data,external_key,source,link):
    """Record the latest valid observation and supersede outdated proposals."""
    profile_hash=db.digest(profile_data)
    raw=stable(source)
    previous=c.execute('SELECT profile_hash,source_data FROM holiday_observations WHERE profile_id=? AND external_key=?',
                       (profile_id,external_key)).fetchone()
    changed=not previous or previous['profile_hash']!=profile_hash or previous['source_data']!=raw
    c.execute("""INSERT INTO holiday_observations(profile_id,external_key,profile_hash,source_data,seen)
        VALUES(?,?,?,?,?) ON CONFLICT(profile_id,external_key) DO UPDATE SET
        profile_hash=excluded.profile_hash,source_data=excluded.source_data,seen=excluded.seen""",
              (profile_id,external_key,profile_hash,raw,db.now()))
    if not link:return
    old=json.loads(link['source_data'])
    missing=bool(link['source_missing'])
    differs=(source is None and not missing) or (source is not None and (missing or source!=old))
    proposal={'external_id':external_key,'old':old,'new':source,'old_missing':missing,'profile_hash':profile_hash}
    if source is None:proposal['missing']=external_key
    detail=stable(proposal)
    for row in c.execute('SELECT id,detail FROM holiday_changes WHERE profile_id=? AND ack=0',(profile_id,)).fetchall():
        d=json.loads(row['detail'])
        if d.get('external_id',d.get('missing'))==external_key and (not differs or row['detail']!=detail):
            c.execute('UPDATE holiday_changes SET ack=3 WHERE id=?',(row['id'],))
    if differs and (changed or not c.execute('SELECT 1 FROM holiday_changes WHERE profile_id=? AND detail=?',(profile_id,detail)).fetchone()):
        if not c.execute('SELECT 1 FROM holiday_changes WHERE profile_id=? AND detail=? AND ack=0',(profile_id,detail)).fetchone():
            c.execute('INSERT INTO holiday_changes(profile_id,created,detail) VALUES(?,?,?)',(profile_id,db.now(),detail))

def preview(c,profile_id,change_id):
    from .family import Profile
    row=c.execute("""SELECT ch.*,p.data profile_data,p.child_id,p.enabled
        FROM holiday_changes ch JOIN school_profiles p ON p.id=ch.profile_id
        WHERE ch.id=? AND ch.profile_id=?""",(change_id,profile_id)).fetchone()
    if not row:planner.err('Unknown change',404)
    if row['ack'] or not row['enabled']:planner.err('Calendar change no longer pending',409)
    detail=json.loads(row['detail']);key=detail.get('external_id',detail.get('missing'))
    ph=db.digest(row['profile_data'])
    obs=c.execute('SELECT * FROM holiday_observations WHERE profile_id=? AND external_key=?',(profile_id,key)).fetchone()
    if not obs or detail.get('profile_hash')!=ph or obs['profile_hash']!=ph or json.loads(obs['source_data'])!=detail.get('new'):
        planner.err('Refresh school calendar before review',409)
    link=c.execute("""SELECT l.*,e.data event_data,e.archived FROM holiday_links l JOIN events e ON e.id=l.event_id
        WHERE l.profile_id=? AND l.external_key=?""",(profile_id,key)).fetchone()
    if not link or json.loads(link['source_data'])!=detail.get('old') or bool(link['source_missing'])!=detail.get('old_missing'):
        planner.err('Calendar change no longer pending',409)
    old=planner.Event.model_validate_json(link['event_data'])
    profile=Profile.model_validate_json(row['profile_data'])
    if old.child_id!=profile.child_id or old.kind!=profile.kind or old.home_id is not None or old.repeat.frequency!='once':
        planner.err('Local holiday requires manual review',409)
    source=detail.get('new')
    new=None
    if source is not None:
        # Dates from the explicitly observed provider interval; preserve local custom material and style.
        a=date.fromisoformat(source['startDate']);b=date.fromisoformat(source['endDate'])
        q=profile.model_copy(update={'first':a,'last':b})
        provider=planner.holiday_events(q,[source])[0]
        new=old.model_copy(update={'repeat':provider.repeat,'start_time':provider.start_time,
                                  'end_time':provider.end_time,'end_day_offset':provider.end_day_offset,
                                  'timezone':provider.timezone})
    # Never rewrite a holiday already in progress or in the past.
    editable=(old.repeat.start>=datetime.now(planner.zone(old.timezone)).date() and
              (new is None or new.repeat.start>=datetime.now(planner.zone(new.timezone)).date()) and
              (not link['archived'] or bool(link['source_missing'])))
    if not editable:planner.err('Local holiday requires manual review',409)
    intervals=[e.bounds(e.repeat.start) for e in (old,new) if e is not None]
    intervals=[v for v in intervals if v]
    if not intervals:planner.err('Local holiday requires manual review',409)
    start=min(a for a,b in intervals);end=max(b for a,b in intervals)
    affected=[]
    rules=[dict(r) for r in c.execute('SELECT id,home_id,data FROM custody WHERE child_id=? ORDER BY id',(profile.child_id,))]
    for rule in rules:
        obj=planner.Custody.model_validate_json(rule['data'])
        # Anchored rules are affected by school absence even if a fixed fallback moves them.
        if obj.start_anchor!='fixed' or obj.end_anchor!='fixed' or any(planner.custody_overlapping(c,obj,start,end)):
            affected.append({'id':rule['id'],'home_id':rule['home_id'],'repeat':obj.repeat.model_dump(mode='json'),
                             'start_time':str(obj.start_time),'end_time':str(obj.end_time)})
    events=[dict(r) for r in c.execute("SELECT id,data,archived FROM events WHERE child_id=? ORDER BY id",(profile.child_id,))]
    stays=[]
    for event in events:
        if event['archived']:continue
        e=planner.Event.model_validate_json(event['data'])
        if e.kind in ('camp','trip','stage') and any(e.overlapping(start,end)):
            stays.append({'id':event['id'],'title':e.title})
    revision=db.digest(stable([row['detail'],row['profile_data'],dict(link),rules,events]))
    return {'event_id':link['event_id'],'old':old.model_dump(mode='json'),
            'new':new.model_dump(mode='json') if new else None,'revision':revision,
            'affected_custody':affected,'affected_stays':stays}

class Acceptance(BaseModel):
    revision:str=Field(pattern='^[a-f0-9]{64}$')

def accept(c,profile_id,change_id,revision):
    result=preview(c,profile_id,change_id)
    if revision!=result['revision']:planner.err('Calendar review changed; reload',409)
    row=c.execute('SELECT detail FROM holiday_changes WHERE id=?',(change_id,)).fetchone()
    detail=json.loads(row['detail']);key=detail.get('external_id',detail.get('missing'))
    source=detail.get('new')
    eid=result['event_id']
    if source is None:
        c.execute('UPDATE events SET archived=1 WHERE id=?',(eid,))
        c.execute('UPDATE holiday_links SET source_missing=1 WHERE profile_id=? AND external_key=?',(profile_id,key))
    else:
        event=planner.Event.model_validate(result['new'])
        c.execute('UPDATE events SET data=?,archived=0 WHERE id=?',(event.model_dump_json(),eid))
        c.execute('UPDATE holiday_links SET source_data=?,source_missing=0 WHERE profile_id=? AND external_key=?',
                  (stable(source),profile_id,key))
    c.execute('UPDATE holiday_changes SET ack=2 WHERE id=?',(change_id,))
    # Rules remain exactly as configured; only school-derived anchors and pending tasks are recalculated.
    db.sync_pending(c)
    return {'ok':True,'custody_review_required':bool(result['affected_custody']),'stay_review_required':bool(result['affected_stays'])}
