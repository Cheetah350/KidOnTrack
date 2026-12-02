"""Optional individual milestones. No points deductions, rankings or coercive limits."""
from datetime import date,timedelta
from pydantic import BaseModel,Field
from fastapi import APIRouter,Depends
from . import db,planner

def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS reward_goals(
        id INTEGER PRIMARY KEY,child_id INTEGER NOT NULL REFERENCES users(id),
        title TEXT NOT NULL,reward TEXT NOT NULL,start_day TEXT NOT NULL,target INTEGER NOT NULL,
        created TEXT NOT NULL,requested TEXT,granted TEXT,archived INTEGER NOT NULL DEFAULT 0)""")
    c.execute('CREATE INDEX IF NOT EXISTS reward_goals_child ON reward_goals(child_id,archived,id)')

class Goal(BaseModel):
    child_id:int
    title:str=Field(min_length=1,max_length=100)
    reward:str=Field(min_length=1,max_length=160)
    start_day:date
    target:int=Field(ge=1,le=1000)

def goal_progress(c,row):
    if row['granted']:return row['target']
    uid=row['child_id']
    return c.execute("""SELECT count(*) FROM occurrences o
        JOIN occurrence_users m ON m.occurrence_id=o.id
        WHERE m.user_id=? AND o.day>=? AND o.day<=? AND o.archived=0 AND o.completed_at IS NOT NULL
        AND (o.completed_by=? OR (o.completed_by IN (SELECT id FROM users WHERE role='parent')
             AND (SELECT count(*) FROM occurrence_users WHERE occurrence_id=o.id)=1))""",
        (uid,row['start_day'],db.today(),uid)).fetchone()[0]

def view(c,row):
    count=goal_progress(c,row)
    return {**dict(row),'progress':count,'achieved':bool(row['granted'] or count>=row['target'])}

def router(actor,parent):
    r=APIRouter(prefix='/api/rewards')
    @r.get('')
    def goals(child_id:int,u=Depends(actor)):
        planner.scope(u,child_id)
        with db.tx() as c:
            planner.require_child(c,child_id)
            return [view(c,row) for row in c.execute('SELECT * FROM reward_goals WHERE child_id=? AND archived=0 ORDER BY granted IS NOT NULL,id DESC LIMIT 100',(child_id,))]
    def validate(c,b):
        planner.require_child(c,b.child_id)
        if not b.title.strip() or not b.reward.strip() or not date.fromisoformat(db.today())-timedelta(days=365)<=b.start_day<=date.fromisoformat(db.today())+timedelta(days=365):
            planner.err('Invalid reward goal')
    @r.post('')
    def create(b:Goal,u=Depends(parent)):
        with db.tx(True) as c:
            validate(c,b)
            if c.execute('SELECT count(*) FROM reward_goals WHERE child_id=? AND archived=0 AND granted IS NULL',(b.child_id,)).fetchone()[0]>=30:
                planner.err('Too many active reward goals',409)
            return {'id':c.execute('INSERT INTO reward_goals(child_id,title,reward,start_day,target,created) VALUES(?,?,?,?,?,?)',
                (b.child_id,b.title.strip(),b.reward.strip(),str(b.start_day),b.target,db.now())).lastrowid}
    @r.put('/{id}')
    def edit(id:int,b:Goal,u=Depends(parent)):
        with db.tx(True) as c:
            validate(c,b)
            if not c.execute('UPDATE reward_goals SET title=?,reward=?,start_day=?,target=?,requested=NULL WHERE id=? AND child_id=? AND archived=0 AND granted IS NULL',
                (b.title.strip(),b.reward.strip(),str(b.start_day),b.target,id,b.child_id)).rowcount:
                planner.err('Reward already granted or unavailable',409)
        return {'ok':True}
    @r.delete('/{id}')
    def archive(id:int,u=Depends(parent)):
        with db.tx(True) as c:
            if not c.execute('UPDATE reward_goals SET archived=1 WHERE id=? AND granted IS NULL AND archived=0',(id,)).rowcount:
                planner.err('Reward already granted or unavailable',409)
        return {'ok':True}
    @r.post('/{id}/request')
    def request_reward(id:int,u=Depends(actor)):
        if u['role']!='child':planner.err('Child account required',403)
        with db.tx(True) as c:
            row=c.execute('SELECT * FROM reward_goals WHERE id=? AND child_id=? AND archived=0',(id,u['id'])).fetchone()
            if not row:planner.err('Not found',404)
            if row['granted']:return {'ok':True}
            if goal_progress(c,row)<row['target']:planner.err('Milestone not yet reached',409)
            c.execute('UPDATE reward_goals SET requested=coalesce(requested,?) WHERE id=?',(db.now(),id))
        return {'ok':True}
    @r.post('/{id}/grant')
    def grant(id:int,u=Depends(parent)):
        with db.tx(True) as c:
            row=c.execute('SELECT * FROM reward_goals WHERE id=? AND archived=0',(id,)).fetchone()
            if not row:planner.err('Not found',404)
            if row['granted']:return {'ok':True}
            if goal_progress(c,row)<row['target']:planner.err('Milestone not yet reached',409)
            c.execute('UPDATE reward_goals SET granted=? WHERE id=?',(db.now(),id))
        return {'ok':True}
    return r
