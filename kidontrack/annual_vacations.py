"""Explicit multi-year application of a named vacation split.

Never infer a future holiday from a translated title or provider date. Parents
select actual calendar event IDs and an explicit series-local transfer offset.
"""
from datetime import datetime,time,timedelta,timezone
from pydantic import Field,model_validator
from . import db,planner,material_catalog as catalog,vacation_plans
from .holiday_review import stable
from .transfer_checklists import Token


class Annual(catalog.Strict):
    child_id: catalog.Id
    event_ids: list[catalog.Id] = Field(min_length=1,max_length=5)
    home_a: catalog.Id
    home_b: catalog.Id
    transfer_day: int = Field(strict=True,ge=0,le=365)
    transfer_time: time
    reference_year: int = Field(strict=True,ge=1900,le=2200)
    first_home_a: bool = Field(True,strict=True)
    alternate_year: bool = Field(True,strict=True)
    save_policy: bool = Field(False,strict=True)
    policy_id: catalog.Id | None = None
    policy_revision: catalog.Revision | None = None
    confirm: bool = Field(False,strict=True)
    revision: Token | None = None

    @model_validator(mode='after')
    def valid(self):
        if len(set(self.event_ids))!=len(self.event_ids) or self.home_a==self.home_b or self.transfer_time.tzinfo is not None:
            raise ValueError('Distinct holidays, homes and local transfer time required')
        if (self.policy_id is None)!=(self.policy_revision is None):
            raise ValueError('Policy ID and revision required together')
        if self.confirm and self.revision is None:
            raise ValueError('Preview required')
        return self


def choices(c,body,split_type):
    planner.require_child(c,body.child_id)
    planner.require_home(c,body.child_id,body.home_a)
    planner.require_home(c,body.child_id,body.home_b)
    items=[]
    for id in body.event_ids:
        row=c.execute('SELECT data,archived FROM events WHERE id=? AND child_id=?',(id,body.child_id)).fetchone()
        if row is None or row['archived']:
            planner.err('Unknown holiday',404)
        e=planner.Event.model_validate_json(row['data'])
        if e.kind!='holiday' or e.repeat.frequency!='once' or not e.repeat.matches(e.repeat.start):
            planner.err('Select one holiday interval')
        links=[tuple(link) for link in c.execute('SELECT profile_id,source_missing FROM holiday_links WHERE event_id=? ORDER BY profile_id',(id,))]
        if any(link[1] for link in links):
            planner.err('Vacation preview changed; reload',409)
        bounds=e.bounds(e.repeat.start)
        transfer=planner.local(e.repeat.start+timedelta(days=body.transfer_day),body.transfer_time,planner.zone(e.timezone))
        if not bounds or transfer is None or not bounds[0]<transfer<bounds[1]:
            planner.err('Transfer must be inside holiday interval')
        single=split_type(child_id=body.child_id,event_id=id,home_a=body.home_a,home_b=body.home_b,transfer=transfer,
            alternate_year=body.alternate_year,reference_year=body.reference_year,first_home_a=body.first_home_a)
        items.append((e.title,tuple(link[0] for link in links),e.repeat.start.year,bounds,single))
    items.sort(key=lambda item:item[3][0])
    if len({item[0] for item in items})!=1 or len({item[1] for item in items})!=1 or len({item[2] for item in items})!=len(items):
        planner.err('Vérifie les champs du formulaire.',422)
    if any(left[3][1]>right[3][0] for left,right in zip(items,items[1:])):
        planner.err('Resolve custody conflicts before applying vacation plan',409)
    return items


def review(c,body,split_type):
    items=choices(c,body,split_type)
    from . import annual_policies
    policy=annual_policies.context(c,body,items) if body.save_policy or body.policy_id is not None else None
    reports=[]
    for title,_,year,_,single in items:
        result=vacation_plans.split(c,single,sync=False)
        reports.append({'event_id':single.event_id,'title':title,'year':year,**result})
    payload=body.model_dump(mode='json',exclude={'confirm','revision'})
    payload['event_ids']=sorted(body.event_ids)
    provenance=[(item[4].event_id,item[1]) for item in items]
    revision=db.digest(stable([payload,reports,provenance,policy]))
    issues=any(report['issues'] for report in reports)
    changed=False
    if body.confirm:
        if revision!=body.revision or issues:
            planner.err('Vacation preview changed; reload',409)
        # Caller holds an immediate write transaction. Refresh each sub-token
        # after the preceding disjoint plan changes the child's history.
        for _,_,_,_,single in items:
            current=vacation_plans.split(c,single,sync=False)
            result=vacation_plans.split(c,single.model_copy(update={'confirm':True,'revision':current['revision']}),sync=False)
            changed=changed or result['changed']
        policy_changed=annual_policies.save(c,body,policy,datetime.now(timezone.utc)) if body.save_policy else False
        if changed:
            db.sync_pending(c)
        changed=changed or policy_changed
    return {'reports':reports,'issues':issues,'revision':revision,'confirmed':body.confirm,'changed':changed}
