"""Persistent, device-scoped web push. No automatic disclosure of event titles."""
import base64, json, os, hashlib, logging
from datetime import datetime, timedelta, time, date, timezone
from urllib.parse import urlsplit
from pydantic import BaseModel, Field, model_validator
from fastapi import APIRouter, Depends, Request, HTTPException
from . import db, planner, offline_readiness
log=logging.getLogger(__name__)
SCHEMA='''
CREATE TABLE IF NOT EXISTS push_subscriptions(id INTEGER PRIMARY KEY, device_id TEXT NOT NULL UNIQUE, user_id INTEGER NOT NULL REFERENCES users(id), endpoint TEXT NOT NULL UNIQUE, data TEXT NOT NULL, quiet_start TEXT, quiet_end TEXT, timezone TEXT NOT NULL DEFAULT 'Europe/Brussels');
CREATE TABLE IF NOT EXISTS reminder_rules(id INTEGER PRIMARY KEY, child_id INTEGER NOT NULL REFERENCES users(id), event_id INTEGER REFERENCES events(id), task_id INTEGER REFERENCES tasks(id), anchor TEXT NOT NULL, minutes INTEGER NOT NULL, notify_parent INTEGER NOT NULL DEFAULT 0, UNIQUE(child_id,event_id,task_id,anchor,minutes));
CREATE TABLE IF NOT EXISTS push_jobs(id INTEGER PRIMARY KEY, job_key TEXT NOT NULL UNIQUE, subscription_id INTEGER NOT NULL REFERENCES push_subscriptions(id) ON DELETE CASCADE, due TEXT NOT NULL, expires TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', source TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, retry_at TEXT);
CREATE INDEX IF NOT EXISTS push_due ON push_jobs(status,due);
CREATE TABLE IF NOT EXISTS ready_states(event_id INTEGER NOT NULL REFERENCES events(id), day TEXT NOT NULL, anchor TEXT NOT NULL, PRIMARY KEY(event_id,day,anchor));
CREATE TABLE IF NOT EXISTS secret_store(name TEXT PRIMARY KEY, value TEXT NOT NULL);
'''
def migrate(c):
    for stmt in SCHEMA.split(';'):
        if stmt.strip():c.execute(stmt)
    offline_readiness.migrate(c)
    c.execute("""CREATE TRIGGER IF NOT EXISTS revoke_push_with_session
        AFTER DELETE ON sessions
        BEGIN
            DELETE FROM push_subscriptions WHERE device_id=OLD.device_id AND user_id=OLD.user_id;
        END""")

def b64(b):return base64.urlsafe_b64encode(b).rstrip(b'=').decode()
def decode(s):return base64.b64decode(s+'='*(-len(s)%4),altchars=b'-_',validate=True)
def allowed_endpoint(s):
    try:u=urlsplit(s);host=u.hostname or '';port=u.port
    except ValueError:return False
    return u.scheme=='https' and port in (None,443) and not u.username and not u.password and not u.fragment and bool(u.path) and (host in ('fcm.googleapis.com','updates.push.services.mozilla.com','web.push.apple.com','push.services.mozilla.com') or host.endswith('.push.apple.com') or host.endswith('.notify.windows.com'))
class Subscription(BaseModel):
    endpoint:str=Field(max_length=2048)
    keys:dict[str,str]
    quiet_start:time|None=None
    quiet_end:time|None=None
    timezone:str='Europe/Brussels'
    @model_validator(mode='after')
    def valid(self):
        if not allowed_endpoint(self.endpoint):raise ValueError('Unsupported push endpoint')
        if set(self.keys)!= {'p256dh','auth'} or len(decode(self.keys['p256dh']))!=65 or len(decode(self.keys['auth']))!=16:raise ValueError('Invalid subscription keys')
        planner.zone(self.timezone)
        if bool(self.quiet_start)!=bool(self.quiet_end):raise ValueError('Both quiet hours required')
        if any(t and t.tzinfo for t in (self.quiet_start,self.quiet_end)):raise ValueError('Local quiet hours required')
        return self
class Rule(BaseModel):
    child_id:int
    event_id:int|None=None
    task_id:int|None=None
    anchor:str=Field(pattern='^(preparation|departure|start|due)$')
    minutes:int=Field(ge=0,le=10080)
    notify_parent:bool=False
    @model_validator(mode='after')
    def valid(self):
        if (self.event_id is None)==(self.task_id is None) or (self.anchor=='due')!=(self.task_id is not None):raise ValueError('Invalid source')
        return self
class Ready(BaseModel):
    day:date
    anchor:str=Field(pattern='^(preparation|departure)$')
    ready:bool=True
class Snooze(BaseModel):
    minutes:int=Field(ge=1,le=60)

def vapid(c):
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import serialization
    row=c.execute("SELECT value FROM secret_store WHERE name='vapid'").fetchone()
    if row:key=serialization.load_pem_private_key(row[0].encode(),password=None)
    else:
        key=ec.generate_private_key(ec.SECP256R1());pem=key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()).decode();c.execute("INSERT INTO secret_store VALUES('vapid',?)",(pem,))
    return key,b64(key.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint))
def stamp(dt):return dt.astimezone(timezone.utc).isoformat(timespec='seconds')
def device(c,request,u):
    row=c.execute('SELECT device_id FROM sessions WHERE token_hash=? AND user_id=? AND expires_at>?',(db.digest(request.cookies.get('myroutine_session','')),u['id'],db.now())).fetchone()
    if not row:raise HTTPException(401,'No active device')
    return row[0]
def add_job(c,sub,source,due,expiry):
    key=hashlib.sha256(json.dumps([sub,source,stamp(due)],sort_keys=True).encode()).hexdigest()
    c.execute('INSERT OR IGNORE INTO push_jobs(job_key,subscription_id,due,expires,source) VALUES(?,?,?,?,?)',(key,sub,stamp(due),stamp(expiry),json.dumps(source,sort_keys=True)))
def quiet(sub,at):
    if not sub['quiet_start'] or not sub['quiet_end']:return False
    t=at.astimezone(planner.zone(sub['timezone'])).time();a=time.fromisoformat(sub['quiet_start']);b=time.fromisoformat(sub['quiet_end'])
    return a<=t<b if a<b else t>=a or t<b

def schedule(c,at):
    # Only current/next due window; no unbounded occurrence expansion. All delivery records survive restarts.
    c.execute('DELETE FROM push_subscriptions WHERE NOT EXISTS(SELECT 1 FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.device_id=push_subscriptions.device_id AND s.user_id=push_subscriptions.user_id AND s.expires_at>? AND u.active=1)',(stamp(at),))
    c.execute("UPDATE push_jobs SET status='expired' WHERE status IN ('pending','retry') AND expires<=?",(stamp(at),))
    c.execute("DELETE FROM push_jobs WHERE expires<?",(stamp(at-timedelta(days=30)),))
    # A reminder of less than one day may refer to a task on the next civil date.
    current_day=at.astimezone(db.TZ).date()
    needed=set()
    for row in c.execute('SELECT DISTINCT minutes FROM reminder_rules WHERE task_id IS NOT NULL'):
        first=(at+timedelta(minutes=row[0]-5)).astimezone(db.TZ).date()
        last=(at+timedelta(minutes=row[0]+2)).astimezone(db.TZ).date()
        while first<=last:
            if first>current_day:needed.add(first)
            first+=timedelta(days=1)
    for row in c.execute("""SELECT DISTINCT o.day FROM push_jobs j JOIN occurrences o
        ON o.id=json_extract(j.source,'$.occurrence') WHERE j.status IN ('pending','retry')
        AND o.day>? AND j.expires>?""",(current_day.isoformat(),stamp(at))):
        needed.add(date.fromisoformat(row[0]))
    for day in sorted(needed):
        if not c.execute('SELECT 1 FROM materialized_days WHERE day=?',(day.isoformat(),)).fetchone():
            db.sync_day(c,day.isoformat())
    agendas={}
    from . import checklist_reminders, transfer_rules
    from .event_occurrences import visible
    compact_visible=lambda c,uid,id,day:visible(c,uid,id,day,compact=True)

    for sub in c.execute('SELECT p.*,u.role FROM push_subscriptions p JOIN users u ON u.id=p.user_id WHERE NOT EXISTS(SELECT 1 FROM scoped_parents s WHERE s.parent_id=p.user_id)').fetchall():
        uid=sub['user_id']
        if sub['role']=='child':
            checklist_reminders.schedule(c,uid,sub['id'],at,planner,compact_visible,db.TZ,add_job,stamp)
            transfer_rules.schedule(c,uid,sub['id'],at,planner,add_job)
        rules=c.execute('SELECT * FROM reminder_rules WHERE child_id=? OR (?=\'parent\' AND notify_parent=1)',(uid,sub['role'])).fetchall()
        children={r['child_id'] for r in rules}|({uid} if sub['role']=='child' else set())
        for child in children:
            if not c.execute('SELECT 1 FROM users WHERE id=? AND active=1',(child,)).fetchone():continue
            start=(at.astimezone(db.TZ)-timedelta(days=1)).date();end=start+timedelta(days=10)
            if child not in agendas:agendas[child]=planner.agenda(c,child,start,end)['events']
            for e in agendas[child]:
                if e['kind'] in ('holiday','public_holiday'):continue
                matching=[(r['anchor'],r['minutes'],r['id']) for r in rules if r['child_id']==child and r['event_id']==e['id']]
                if uid==child:
                    matching += [('preparation',int((datetime.fromisoformat(e['preparation'])-datetime.fromisoformat(t)).total_seconds()/60),None) for t in e['reminders']]
                for anchor,mins,rid in matching:
                    base=datetime.fromisoformat(e[anchor]);due=base-timedelta(minutes=mins)
                    if at-timedelta(minutes=5)<=due<=at+timedelta(minutes=2):add_job(c,sub['id'],{'kind':'event','child':child,'event':e['id'],'day':e['day'],'anchor':anchor,'rule':rid,'minutes':mins},due,max(base,due+timedelta(minutes=5)))
            for r in rules:
                if r['child_id']!=child or r['task_id'] is None:continue
                first=(at+timedelta(minutes=r['minutes']-5)).astimezone(db.TZ).date()
                last=(at+timedelta(minutes=r['minutes']+2)).astimezone(db.TZ).date()
                for o in c.execute('SELECT o.* FROM occurrences o JOIN occurrence_users m ON m.occurrence_id=o.id WHERE m.user_id=? AND o.task_id=? AND o.day BETWEEN ? AND ? AND o.archived=0 AND o.completed_at IS NULL',(child,r['task_id'],str(first),str(last))):
                    if not o['due_time']:continue
                    base=planner.local(date.fromisoformat(o['day']),time.fromisoformat(o['due_time']),db.TZ)
                    if base:
                        due=base-timedelta(minutes=r['minutes'])
                        if at-timedelta(minutes=5)<=due<=at+timedelta(minutes=2):add_job(c,sub['id'],{'kind':'task','child':child,'occurrence':o['id'],'rule':r['id'],'minutes':r['minutes']},due,max(base,due+timedelta(minutes=5)))

def still_valid(c,j,at=None):
    s=json.loads(j['source'])
    if s['kind']=='test':return True
    if not c.execute('SELECT 1 FROM users WHERE id=? AND active=1',(s['child'],)).fetchone():return False
    recipient=c.execute('SELECT user_id FROM push_subscriptions WHERE id=?',(j['subscription_id'],)).fetchone()
    if not recipient or c.execute('SELECT 1 FROM scoped_parents WHERE parent_id=?',(recipient[0],)).fetchone():return False
    if s['kind']=='transfer_checklist':
        from . import transfer_rules
        return transfer_rules.still_valid(c,s,recipient[0],j,planner,at or datetime.now(timezone.utc),stamp)
    if s['kind']=='checklist':
        from . import checklist_reminders
        from .event_occurrences import visible
        return checklist_reminders.still_valid(c,s,recipient[0],j,planner,
            lambda c,uid,id,day:visible(c,uid,id,day,compact=True),at or datetime.now(timezone.utc),db.TZ,stamp)
    rule=None
    if s.get('rule') is not None:
        rule=c.execute('SELECT * FROM reminder_rules WHERE id=?',(s['rule'],)).fetchone()
        if not rule or rule['child_id']!=s['child'] or rule['anchor']!=s.get('anchor','due') or rule['minutes']!=s['minutes']:return False
        if recipient[0]!=s['child'] and not rule['notify_parent']:return False
    elif recipient[0]!=s['child']:return False
    if s['kind']=='task':
        o=c.execute('SELECT * FROM occurrences WHERE id=? AND completed_at IS NULL AND archived=0',(s['occurrence'],)).fetchone()
        if not o or not o['due_time'] or (rule is not None and rule['task_id']!=o['task_id']) or not c.execute('SELECT 1 FROM occurrence_users WHERE occurrence_id=? AND user_id=?',(s['occurrence'],s['child'])).fetchone():return False
        base=planner.local(date.fromisoformat(o['day']),time.fromisoformat(o['due_time']),db.TZ)
    else:
        from .event_occurrences import visible
        d=date.fromisoformat(s['day']);e=visible(c,s['child'],s['event'],d)
        if not e or (rule is not None and rule['event_id']!=s['event']):return False
        base=datetime.fromisoformat(e[s['anchor']])
        if c.execute('SELECT 1 FROM ready_states WHERE event_id=? AND day=? AND anchor=? AND anchor_time=?',(s['event'],s['day'],s['anchor'],stamp(base))).fetchone():return False
        if s.get('rule') is None and stamp(base-timedelta(minutes=s['minutes'])) not in [stamp(datetime.fromisoformat(x)) for x in e['reminders']]:return False
    original_due = s.get('original_due', j['due'])
    return bool(base and stamp(base-timedelta(minutes=s['minutes'])) == original_due)

TEXT={'fr':'Un rappel KidOnTrack t’attend.','en':'You have a KidOnTrack reminder.','nl':'Er wacht een KidOnTrack-herinnering.','de':'Eine KidOnTrack-Erinnerung wartet.'}
SNOOZE_LABEL = {'fr': 'Dans 10 min', 'en': 'In 10 min', 'nl': 'Over 10 min', 'de': 'In 10 Min.'}
def deliver(sub,key,payload):
    # pywebpush implements RFC 8291 / VAPID. Explicitly disable redirects and env proxies.
    import requests
    from pywebpush import webpush,WebPushException
    from cryptography.hazmat.primitives import serialization
    if not allowed_endpoint(sub['endpoint']):return 400
    class SafeSession(requests.Session):
        def request(self,*a,**kw):kw['allow_redirects']=False;return super().request(*a,**kw)
    session=SafeSession();session.trust_env=False
    try:
        der=key.private_bytes(serialization.Encoding.DER,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
        response=webpush(subscription_info=json.loads(sub['data']),data=json.dumps(payload),vapid_private_key=b64(der),vapid_claims={'sub':os.environ.get('KOT_VAPID_SUBJECT','mailto:admin@example.invalid')},ttl=120,timeout=8,requests_session=session)
        return response.status_code
    except WebPushException as e:return e.response.status_code if e.response is not None else 0
    finally:session.close()
def tick(send=deliver,at=None):
    at=at or datetime.now(timezone.utc)
    # No writer lock for the common opt-out case. Recheck under the write
    # transaction below because a subscription can disappear concurrently.
    # An orphaned sending job still needs crash recovery even without subscribers.
    with db.tx() as c:
        if not c.execute("SELECT EXISTS(SELECT 1 FROM push_subscriptions) OR EXISTS(SELECT 1 FROM push_jobs WHERE status='sending')").fetchone()[0]:return
    with db.tx(True) as c:
        # Unknown outcome after crash: don't blindly resend.
        c.execute("UPDATE push_jobs SET status='unknown' WHERE status='sending'")
        if not c.execute('SELECT 1 FROM push_subscriptions LIMIT 1').fetchone():return
        schedule(c,at)
        jobs=c.execute("SELECT * FROM push_jobs WHERE status IN ('pending','retry') AND due<=? AND expires>? AND (retry_at IS NULL OR retry_at<=?) ORDER BY due LIMIT 5",(stamp(at),stamp(at),stamp(at))).fetchall()
    for j in jobs:
        with db.tx(True) as c:
            sub=c.execute('SELECT p.*,u.language FROM push_subscriptions p JOIN users u ON u.id=p.user_id JOIN sessions s ON s.device_id=p.device_id AND s.user_id=p.user_id WHERE p.id=? AND s.expires_at>? AND u.active=1',(j['subscription_id'],stamp(at))).fetchone()
            if not sub or not still_valid(c,j,at) or quiet(sub,at):c.execute("UPDATE push_jobs SET status='cancelled' WHERE id=?",(j['id'],));continue
            key,_=vapid(c);c.execute("UPDATE push_jobs SET status='sending',attempts=attempts+1 WHERE id=?",(j['id'],))
        language = sub['language']
        from .localization import message,number_message
        try:status=send(dict(sub),key,{
            'title':'KidOnTrack', 'body':message(language,'push_reminder_text'),
            'job':j['id'], 'snooze':number_message(language,'push_snooze_minutes',10),
        })
        except Exception:status=0;log.warning('Push delivery failed (details omitted)')
        with db.tx(True) as c:
            if status in (404,410):c.execute('DELETE FROM push_subscriptions WHERE id=?',(sub['id'],));continue
            state='sent' if 200<=status<300 else 'retry' if status in (429,500,502,503,504) and j['attempts']<2 else 'unknown' if status==0 else 'failed'
            c.execute('UPDATE push_jobs SET status=?,retry_at=? WHERE id=?',(state,stamp(at+timedelta(minutes=1)) if state=='retry' else None,j['id']))

def router(actor,parent):
    r=APIRouter(prefix='/api/reminders')
    @r.get('/key')
    def key(u=Depends(actor)):
        with db.tx(True) as c:return {'publicKey':vapid(c)[1]}
    @r.get('/subscription')
    def subscription(request:Request,u=Depends(actor)):
        with db.tx() as c:
            row = c.execute(
                'SELECT quiet_start,quiet_end,timezone FROM push_subscriptions WHERE device_id=?',
                (device(c,request,u),),
            ).fetchone()
            return dict(row) if row else None
    @r.put('/subscription')
    def subscribe(b:Subscription,request:Request,u=Depends(actor)):
        with db.tx(True) as c:
            d=device(c,request,u);old=c.execute('SELECT device_id FROM push_subscriptions WHERE endpoint=?',(b.endpoint,)).fetchone()
            if old and old[0]!=d:raise HTTPException(409,'Subscription already assigned')
            data=json.dumps({'endpoint':b.endpoint,'keys':b.keys})
            c.execute('INSERT INTO push_subscriptions(device_id,user_id,endpoint,data,quiet_start,quiet_end,timezone) VALUES(?,?,?,?,?,?,?) ON CONFLICT(device_id) DO UPDATE SET endpoint=excluded.endpoint,data=excluded.data,quiet_start=excluded.quiet_start,quiet_end=excluded.quiet_end,timezone=excluded.timezone',(d,u['id'],b.endpoint,data,str(b.quiet_start) if b.quiet_start else None,str(b.quiet_end) if b.quiet_end else None,b.timezone))
        return {'ok':True}
    @r.delete('/subscription')
    def unsubscribe(request:Request,u=Depends(actor)):
        with db.tx(True) as c:c.execute('DELETE FROM push_subscriptions WHERE device_id=?',(device(c,request,u),))
        return {'ok':True}
    @r.post('/test')
    def test(request:Request,u=Depends(actor)):
        with db.tx(True) as c:
            s=c.execute('SELECT id FROM push_subscriptions WHERE device_id=?',(device(c,request,u),)).fetchone()
            if not s:raise HTTPException(409,'No push subscription')
            if c.execute("SELECT count(*) FROM push_jobs WHERE subscription_id=? AND json_extract(source,'$.kind')='test' AND due>?",(s[0],stamp(datetime.now(timezone.utc)-timedelta(minutes=1)))).fetchone()[0]>=2:raise HTTPException(429,'Too many test reminders')
            at=datetime.now(timezone.utc);add_job(c,s[0],{'kind':'test'},at,at+timedelta(minutes=2))
        return {'queued':True}
    @r.get('/recent')
    def recent(request:Request,u=Depends(actor)):
        with db.tx() as c:
            jobs = c.execute("""SELECT j.* FROM push_jobs j JOIN push_subscriptions p ON p.id=j.subscription_id
                WHERE p.device_id=? AND j.status='sent' AND j.due>=? ORDER BY j.due DESC LIMIT 10""",
                (device(c,request,u),stamp(datetime.now(timezone.utc)-timedelta(hours=1)))).fetchall()
            return [{'id':job['id'],'due':job['due']} for job in jobs
                    if json.loads(job['source'])['kind'] != 'test' and still_valid(c,job)]
    @r.get('/rules')
    def rules(child_id:int,u=Depends(parent)):
        with db.tx() as c:return [dict(x) for x in c.execute('SELECT * FROM reminder_rules WHERE child_id=?',(child_id,))]
    @r.post('/rules')
    def rule(b:Rule,u=Depends(parent)):
        with db.tx(True) as c:
            planner.require_child(c,b.child_id)
            if b.event_id is not None and not c.execute('SELECT 1 FROM events WHERE id=? AND child_id=? AND archived=0',(b.event_id,b.child_id)).fetchone():raise HTTPException(404,'Unknown event')
            if b.task_id is not None and not c.execute('SELECT 1 FROM assignments WHERE task_id=? AND user_id=?',(b.task_id,b.child_id)).fetchone():raise HTTPException(404,'Unknown task')
            existing=c.execute('SELECT id FROM reminder_rules WHERE child_id=? AND event_id IS ? AND task_id IS ? AND anchor=? AND minutes=?',(b.child_id,b.event_id,b.task_id,b.anchor,b.minutes)).fetchone()
            if existing:
                c.execute('UPDATE reminder_rules SET notify_parent=? WHERE id=?',(b.notify_parent,existing[0]))
                return {'id':existing[0]}
            i=c.execute('INSERT INTO reminder_rules(child_id,event_id,task_id,anchor,minutes,notify_parent) VALUES(?,?,?,?,?,?)',(b.child_id,b.event_id,b.task_id,b.anchor,b.minutes,b.notify_parent)).lastrowid
        return {'id':i}
    @r.delete('/rules/{id}')
    def delete(id:int,u=Depends(parent)):
        with db.tx(True) as c:c.execute('DELETE FROM reminder_rules WHERE id=?',(id,))
        return {'ok':True}
    @r.put('/ready/{id}')
    def ready(id:int,b:Ready,u=Depends(actor)):
        with db.tx(True) as c:
            row=c.execute('SELECT child_id,data FROM events WHERE id=? AND archived=0',(id,)).fetchone()
            if not row:raise HTTPException(404,'Unknown event')
            planner.scope(u,row['child_id'])
            from .event_occurrences import visible
            event=visible(c,row['child_id'],id,b.day)
            if not event:raise HTTPException(400,'Unknown occurrence')
            offline_readiness.set_ready(c,id,b.day,b.anchor,event[b.anchor] if b.ready else None)
        return {'ok':True}
    @r.post('/snooze/{id}')
    def snooze(id:int,b:Snooze,request:Request,u=Depends(actor)):
        with db.tx(True) as c:
            j=c.execute('SELECT j.* FROM push_jobs j JOIN push_subscriptions p ON p.id=j.subscription_id WHERE j.id=? AND p.device_id=? AND j.status=\'sent\'',(id,device(c,request,u))).fetchone()
            if not j:raise HTTPException(404,'Unknown reminder')
            src=json.loads(j['source']);at=datetime.now(timezone.utc)+timedelta(minutes=b.minutes)
            if not still_valid(c,j) or at>=datetime.fromisoformat(j['expires']):raise HTTPException(409,'Reminder no longer relevant')
            src.setdefault('original_due', j['due'])
            add_job(c,j['subscription_id'],src,at,min(at+timedelta(minutes=5),datetime.fromisoformat(j['expires'])));c.execute("UPDATE push_jobs SET status='snoozed' WHERE id=?",(id,))
        return {'ok':True}
    return r
