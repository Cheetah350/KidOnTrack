"""Optional read-only calendar feeds and scoped, privacy-preserving Home Assistant API."""
import json,secrets,hashlib,hmac,os,logging
from datetime import datetime,date,timedelta,timezone
from urllib.parse import urlsplit
from urllib.request import build_opener,HTTPRedirectHandler,Request
from urllib.error import HTTPError
from fastapi import APIRouter,Depends,Header,HTTPException
from pydantic import BaseModel,Field,field_validator
from . import db,planner,family
SCHEMA='''
CREATE TABLE IF NOT EXISTS external_feeds(id INTEGER PRIMARY KEY,child_id INTEGER NOT NULL REFERENCES users(id),name TEXT NOT NULL,url TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 1,last_attempt TEXT,last_success TEXT,error TEXT);
CREATE TABLE IF NOT EXISTS external_feed_items(feed_id INTEGER NOT NULL REFERENCES external_feeds(id),event_key TEXT NOT NULL,event_id INTEGER NOT NULL REFERENCES events(id),PRIMARY KEY(feed_id,event_key));
CREATE TABLE IF NOT EXISTS integration_tokens(token_hash TEXT PRIMARY KEY,child_id INTEGER NOT NULL REFERENCES users(id),name TEXT NOT NULL,created TEXT NOT NULL);
'''
def migrate(c):
    for stmt in SCHEMA.split(';'):
        if stmt.strip():c.execute(stmt)
def allowed(url):
    # Fixed allowlist; no arbitrary URL fetcher or LAN discovery. Private feed URLs are credentials.
    try:u=urlsplit(url);h=u.hostname or '';port=u.port
    except ValueError:return False
    return u.scheme=='https' and port in (None,443) and not u.username and not u.password and not u.fragment and h in ('calendar.google.com','outlook.live.com','outlook.office365.com','outlook.office.com') and u.path.endswith('.ics')
class Feed(BaseModel):
    child_id:int;name:str=Field(min_length=1,max_length=80);url:str=Field(max_length=2048)
    @field_validator('url')
    @classmethod
    def valid(cls,v):
        if not allowed(v):raise ValueError('Only HTTPS Google/Outlook ICS feed URLs supported')
        return v
class Token(BaseModel):child_id:int;name:str=Field(min_length=1,max_length=80)
def fetch(url):
    if not allowed(url):raise ValueError('Invalid calendar provider')
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):raise HTTPError(req.full_url,code,'Redirect blocked',headers,fp)
    from urllib.request import ProxyHandler
    with build_opener(ProxyHandler({}),NoRedirect()).open(Request(url,headers={'Accept':'text/calendar','User-Agent':'KidOnTrack'}),timeout=10) as r:raw=r.read(1_000_001)
    if len(raw)>1_000_000:raise ValueError('Feed too large')
    return raw

def refresh(id):
    with db.tx(True) as c:
        f=c.execute('SELECT * FROM external_feeds WHERE id=? AND enabled=1',(id,)).fetchone()
        if not f:return
        c.execute('UPDATE external_feeds SET last_attempt=? WHERE id=?',(db.now(),id))
    try:
        es=family.ics_events(fetch(f['url']),f['child_id'],str(db.TZ),kind='personal');pairs={hashlib.sha256(planner.canonical(e).encode()).hexdigest():e for e in es}
        with db.tx(True) as c:
            if not c.execute('SELECT 1 FROM external_feeds WHERE id=? AND enabled=1 AND url=?',(id,f['url'])).fetchone():return
            old={x['event_key']:x['event_id'] for x in c.execute('SELECT * FROM external_feed_items WHERE feed_id=?',(id,))}
            # Keep source imports append-only; do not silently remove or rewrite local plans.
            for k,e in pairs.items():
                if k in old:continue
                eid=c.execute('INSERT INTO events(child_id,data) VALUES(?,?)',(f['child_id'],e.model_dump_json())).lastrowid;c.execute('INSERT INTO external_feed_items VALUES(?,?,?)',(id,k,eid))
            db.sync_pending(c)
            c.execute('UPDATE external_feeds SET last_success=?,error=? WHERE id=?',(db.now(),'Source changed; review older imported events' if set(old)-set(pairs) else None,id))
    except Exception:
        with db.tx(True) as c:c.execute("UPDATE external_feeds SET error='Source unavailable or unsupported; existing events retained' WHERE id=?",(id,))
def refresh_due():
    with db.tx() as c:r=c.execute('SELECT id FROM external_feeds WHERE enabled=1 AND (last_attempt IS NULL OR last_attempt<?) ORDER BY last_attempt LIMIT 1',((datetime.now(timezone.utc)-timedelta(hours=12)).isoformat(),)).fetchone()
    if r:refresh(r[0])

def router(actor,parent):
    r=APIRouter(prefix='/api/integrations')
    @r.get('/feeds')
    def feeds(u=Depends(parent)):
        with db.tx() as c:return [dict(x) for x in c.execute('SELECT id,child_id,name,enabled,last_success,error FROM external_feeds')]
    @r.post('/feeds')
    def add_feed(b:Feed,u=Depends(parent)):
        with db.tx(True) as c:planner.require_child(c,b.child_id);return {'id':c.execute('INSERT INTO external_feeds(child_id,name,url) VALUES(?,?,?)',(b.child_id,b.name,b.url)).lastrowid}
    @r.post('/feeds/{id}/sync')
    def sync(id:int,u=Depends(parent)):
        refresh(id)
        with db.tx() as c:
            x=c.execute('SELECT last_success,error FROM external_feeds WHERE id=?',(id,)).fetchone()
            if not x:raise HTTPException(404,'Unknown feed')
            return dict(x)
    @r.delete('/feeds/{id}')
    def remove(id:int,u=Depends(parent)):
        with db.tx(True) as c:c.execute("UPDATE external_feeds SET enabled=0,url='' WHERE id=?",(id,))
        return {'ok':True}
    @r.post('/tokens')
    def token(b:Token,u=Depends(parent)):
        raw=secrets.token_urlsafe(32);hash=db.digest(raw)
        with db.tx(True) as c:planner.require_child(c,b.child_id);c.execute('INSERT INTO integration_tokens VALUES(?,?,?,?)',(hash,b.child_id,b.name,db.now()))
        return {'token':raw,'id':hash}
    @r.get('/tokens')
    def tokens(u=Depends(parent)):
        with db.tx() as c:return [dict(x) for x in c.execute('SELECT token_hash id,child_id,name,created FROM integration_tokens')]
    @r.delete('/tokens/{id}')
    def revoke(id:str,u=Depends(parent)):
        with db.tx(True) as c:c.execute('DELETE FROM integration_tokens WHERE token_hash=?',(id,))
        return {'ok':True}
    @r.get('/progress')
    def progress(authorization:str|None=Header(None)):
        if not authorization or not authorization.startswith('Bearer ') or len(authorization)>150:raise HTTPException(401,'Bearer token required')
        with db.tx() as c:
            x=c.execute('SELECT t.child_id FROM integration_tokens t JOIN users u ON u.id=t.child_id WHERE t.token_hash=? AND u.active=1',(db.digest(authorization[7:]),)).fetchone()
            if not x:raise HTTPException(401,'Invalid token')
            row=c.execute('SELECT count(*) total,coalesce(sum(o.completed_at IS NOT NULL),0) done FROM occurrences o JOIN occurrence_users m ON m.occurrence_id=o.id WHERE m.user_id=? AND o.day=? AND o.archived=0',(x[0],db.today())).fetchone();return {'day':db.today(),'total':row['total'],'done':row['done']}
    return r
