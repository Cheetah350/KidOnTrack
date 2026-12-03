"""Explicit directional recurring transfer checklist policies (V20)."""
import json
from datetime import datetime,timedelta
from fastapi import Depends, HTTPException, Request
from pydantic import Field,model_validator
from . import material_catalog as catalog, transfer_checklists as transfers

MAX_RULES=20
DAYS=7


def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS transfer_rules(
        id INTEGER PRIMARY KEY AUTOINCREMENT, child_id INTEGER NOT NULL REFERENCES users(id),
        from_home_id INTEGER NOT NULL REFERENCES homes(id), to_home_id INTEGER NOT NULL REFERENCES homes(id),
        revision INTEGER NOT NULL DEFAULT 1, data TEXT,
        UNIQUE(child_id,from_home_id,to_home_id), CHECK(from_home_id<>to_home_id))""")


class Change(catalog.Strict):
    child_id:catalog.Id
    from_home_id:catalog.Id
    to_home_id:catalog.Id
    revision:transfers.Token
    model_id:catalog.Id|None=None
    model_revision:catalog.Revision|None=None
    reminder_minutes:int|None=Field(None,strict=True,ge=1,le=1440)

    @model_validator(mode='after')
    def complete(self):
        if self.from_home_id==self.to_home_id or (self.model_id is None)!=(self.model_revision is None) or (self.model_id is None and self.reminder_minutes is not None):
            raise ValueError('Distinct homes and complete model authorization required')
        return self


def get_row(c,uid,source,dest):
    return c.execute('SELECT * FROM transfer_rules WHERE child_id=? AND from_home_id=? AND to_home_id=?',(uid,source,dest)).fetchone()


def state(c,uid,source,dest):
    row=get_row(c,uid,source,dest)
    policy=json.loads(row['data']) if row and row['data'] is not None else None
    context=transfers.context_revision(c,uid)
    active=False
    if policy and policy['context_revision']==context:
        try:
            model=transfers.model_snapshot(c,policy['model_id'])
            active=transfers.digest(model)==policy['model_digest'] and all(
                c.execute('SELECT 1 FROM homes WHERE id=? AND child_id=? AND archived=0',(id,uid)).fetchone() for id in (source,dest))
        except HTTPException as error:
            if error.status_code not in (404,409):
                raise
    return {'child_id':uid,'from_home_id':source,'to_home_id':dest,'rule':policy,'active':bool(active),
            'revision':transfers.digest([uid,source,dest,context,dict(row) if row else None]),'days':DAYS}


def refill(c,uid,source,dest,planner,now,zone):
    current=state(c,uid,source,dest)
    if not current['active']:
        return []
    policy=current['rule'];model=transfers.model_snapshot(c,policy['model_id'])
    selection=transfers.Selection(child_ids=[uid],model_id=model['id'],days=DAYS)
    ids=[]
    for item in transfers.candidates(c,selection,planner,now,zone):
        if (item['from_home_id'],item['to_home_id'])!=(source,dest):
            continue
        # A cancelled or superseded snapshot at this instant is never silently recreated.
        if c.execute('SELECT 1 FROM transfer_checklists WHERE child_id=? AND at=?',(uid,item['at'])).fetchone():
            continue
        ids.append(transfers.insert_snapshot(c,item,model,now,policy['context_revision']))
    return ids


def change(c,b,planner,now,zone):
    uid,source,dest=b.child_id,b.from_home_id,b.to_home_id
    planner.require_child(c,uid)
    current=state(c,uid,source,dest)
    if b.revision!=current['revision']:
        transfers.conflict()
    old=current['rule'];policy=None
    if b.model_id is not None:
        planner.require_home(c,uid,source);planner.require_home(c,uid,dest)
        model=transfers.model_snapshot(c,b.model_id)
        if b.model_revision!=model['revision']:
            transfers.conflict()
        if old is None and c.execute('SELECT COUNT(*) FROM transfer_rules WHERE data IS NOT NULL').fetchone()[0]>=MAX_RULES:
            raise HTTPException(413,'family_overlay_limit')
        policy={'model_id':model['id'],'model_name':model['name'],'model_revision':model['revision'],
                'model_digest':transfers.digest(model),'context_revision':transfers.context_revision(c,uid),
                'reminder_minutes':b.reminder_minutes}
    if old!=policy:
        raw=json.dumps(policy,ensure_ascii=False) if policy is not None else None
        c.execute("""INSERT INTO transfer_rules(child_id,from_home_id,to_home_id,data) VALUES(?,?,?,?)
            ON CONFLICT(child_id,from_home_id,to_home_id) DO UPDATE SET data=excluded.data,revision=transfer_rules.revision+1""",
            (uid,source,dest,raw))
        row=get_row(c,uid,source,dest)
        c.execute("INSERT INTO history_log(entity,entity_id,child_id,changed,data,action) VALUES('transfer_rule',?,?,?,?,?)",
                  (row['id'],uid,transfers.stamp(now),json.dumps(old,ensure_ascii=False),'update'))
    ids=refill(c,uid,source,dest,planner,now,zone)
    return {**state(c,uid,source,dest),'ids':ids,'changed':old!=policy or bool(ids)}


def refill_all(c,planner,now,zone):
    rows=c.execute("""SELECT r.* FROM transfer_rules r JOIN users u ON u.id=r.child_id
        WHERE r.data IS NOT NULL AND u.active=1 AND u.role='child' ORDER BY r.id LIMIT ?""",(MAX_RULES+1,)).fetchall()
    if len(rows)>MAX_RULES:
        raise HTTPException(413,'family_overlay_limit')
    count=0
    for row in rows:
        c.execute('SAVEPOINT recurring_transfer')
        try:
            count+=len(refill(c,row['child_id'],row['from_home_id'],row['to_home_id'],planner,now,zone))
        except HTTPException as error:
            c.execute('ROLLBACK TO recurring_transfer')
            if error.status_code not in (404,409,413):
                raise
        except BaseException:
            c.execute('ROLLBACK TO recurring_transfer')
            raise
        finally:
            c.execute('RELEASE recurring_transfer')
    return count


def list_rules(c,uid):
    rows=c.execute("""SELECT r.*,a.name from_name,b.name to_name FROM transfer_rules r
        JOIN homes a ON a.id=r.from_home_id JOIN homes b ON b.id=r.to_home_id
        WHERE r.child_id=? AND r.data IS NOT NULL ORDER BY r.id LIMIT ?""",(uid,MAX_RULES+1)).fetchall()
    if len(rows)>MAX_RULES:
        raise HTTPException(413,'family_overlay_limit')
    return [{**state(c,uid,r['from_home_id'],r['to_home_id']),'from_name':r['from_name'],'to_name':r['to_name']} for r in rows]


def register(r,parent,transaction,planner,zone,clock):
    @r.get('/transfer-rules')
    def get_rules(child_id:int,u=Depends(parent)):
        with transaction() as c:
            planner.require_child(c,child_id)
            return list_rules(c,child_id)

    @r.get('/transfer-rule')
    def get_rule(child_id:int,from_home_id:int,to_home_id:int,u=Depends(parent)):
        with transaction() as c:
            planner.require_child(c,child_id)
            for id in (from_home_id,to_home_id):
                if not c.execute('SELECT 1 FROM homes WHERE id=? AND child_id=?',(id,child_id)).fetchone():
                    raise HTTPException(404,'Not found')
            if from_home_id==to_home_id:
                raise HTTPException(422,'calendar_conflict')
            return state(c,child_id,from_home_id,to_home_id)

    @r.put('/transfer-rule')
    def set_rule(b:Change,request:Request,u=Depends(parent)):
        with transaction(True) as c:
            result=change(c,b,planner,clock(),zone)
        request.state.family_read_only=not result['changed']
        return result


def reminder(c,row,planner,now,expected=None):
    if row['cancelled'] or datetime.fromisoformat(row['at'])<=now:
        return None
    current=state(c,row['child_id'],row['from_home_id'],row['to_home_id'])
    policy=current['rule']
    if not current['active'] or not policy.get('reminder_minutes') or row['model_id']!=policy['model_id'] or row['model_revision']!=policy['model_revision']:
        return None
    if expected is not None and current['revision']!=expected:
        return None
    if not c.execute('SELECT 1 FROM transfer_checklist_lines WHERE checklist_id=? AND checked=0 LIMIT 1',(row['id'],)).fetchone():
        return None
    if not transfers.effective(c,row,planner):
        return None
    return datetime.fromisoformat(row['at'])-timedelta(minutes=policy['reminder_minutes']),current['revision']


def schedule(c,uid,sub,at,planner,add_job):
    rows=c.execute("""SELECT s.*,json_extract(r.data,'$.reminder_minutes') AS policy_minutes FROM transfer_checklists s JOIN transfer_rules r
        ON r.child_id=s.child_id AND r.from_home_id=s.from_home_id AND r.to_home_id=s.to_home_id
        WHERE s.child_id=? AND s.cancelled=0 AND s.at>? AND s.at<=?
        AND json_type(r.data,'$.reminder_minutes')='integer' ORDER BY s.at,s.id LIMIT 101""",
        (uid,transfers.stamp(at),transfers.stamp(at+timedelta(minutes=1442)))).fetchall()
    if len(rows)>100:
        return
    for row in rows:
        minutes=row['policy_minutes']
        if type(minutes) is not int or not 1<=minutes<=1440:
            continue
        proposed=datetime.fromisoformat(row['at'])-timedelta(minutes=minutes)
        if not at-timedelta(minutes=5)<=proposed<=at+timedelta(minutes=2):
            continue
        current=reminder(c,row,planner,at)
        if not current:
            continue
        due,revision=current
        if at-timedelta(minutes=5)<=due<=at+timedelta(minutes=2):
            add_job(c,sub,{'kind':'transfer_checklist','child':uid,'checklist':row['id'],'policy':revision},
                due,datetime.fromisoformat(row['at']))


def still_valid(c,source,recipient,job,planner,now,stamp):
    if recipient!=source['child']:
        return False
    row=c.execute('SELECT * FROM transfer_checklists WHERE id=? AND child_id=?',(source['checklist'],recipient)).fetchone()
    current=reminder(c,row,planner,now,source['policy']) if row else None
    return bool(current and stamp(current[0])==source.get('original_due',job['due']))
