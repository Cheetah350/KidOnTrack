"""Opt-in OAuth connections and explicit two-way sync of individual timed events.

Only title/start/end are sent. No automatic external sync, attendees, deletion,
custody records, school calendars or household-specific events.
"""
import base64,hashlib,hmac,json,os,secrets,threading,time
from datetime import datetime,timedelta,timezone
from typing import Literal
from urllib.parse import urlencode,quote,urlsplit
from urllib.request import build_opener,Request,ProxyHandler,HTTPRedirectHandler
from urllib.error import HTTPError,URLError
from cryptography.fernet import Fernet,InvalidToken
from fastapi import APIRouter,Depends,Request as WebRequest,HTTPException
from pydantic import BaseModel,Field
from . import db,planner,calendar_oauth_handoff as handoff

PROVIDERS={
 'google':{'auth':'https://accounts.google.com/o/oauth2/v2/auth','token':'https://oauth2.googleapis.com/token','api':'https://www.googleapis.com/calendar/v3',
           'scope':'https://www.googleapis.com/auth/calendar.events https://www.googleapis.com/auth/calendar.calendarlist.readonly'},
 'outlook':{'auth':'https://login.microsoftonline.com/common/oauth2/v2.0/authorize','token':'https://login.microsoftonline.com/common/oauth2/v2.0/token','api':'https://graph.microsoft.com/v1.0',
            'scope':'offline_access https://graph.microsoft.com/Calendars.ReadWrite'}
}
COOKIE='myroutine_session'
UTC=timezone.utc
PENDING={}
PREVIEWS={}
LOCK=threading.RLock()
REFRESH=threading.Lock()

def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS calendar_connections(
        id TEXT PRIMARY KEY,owner_id INTEGER NOT NULL REFERENCES users(id),provider TEXT NOT NULL,
        name TEXT NOT NULL,secret BLOB NOT NULL,created TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS calendar_links(
        connection_id TEXT NOT NULL REFERENCES calendar_connections(id) ON DELETE CASCADE,
        local_id INTEGER NOT NULL REFERENCES events(id),calendar_id TEXT NOT NULL,remote_id TEXT NOT NULL,
        baseline TEXT NOT NULL,updated TEXT NOT NULL,PRIMARY KEY(connection_id,local_id),
        UNIQUE(connection_id,calendar_id,remote_id))""")

def config(provider):
    prefix='KOT_GOOGLE_' if provider=='google' else 'KOT_MICROSOFT_'
    cid=os.getenv(prefix+'CLIENT_ID','');secret=os.getenv(prefix+'CLIENT_SECRET','')
    origin=os.getenv('MYROUTINE_ORIGIN','')
    try:
        u=urlsplit(origin)
        valid=u.scheme=='https' and u.hostname and not u.username and not u.password and not u.path and not u.query and not u.fragment
        cipher=Fernet(os.environ['KOT_CALENDAR_ENCRYPTION_KEY'].encode('ascii'))
    except (ValueError,KeyError,UnicodeError):return None
    if not valid or not cid or not secret or os.getenv('MYROUTINE_SECURE_COOKIE','true').lower()!='true':return None
    return cid,secret,origin+'/calendar-oauth',cipher

def configured(provider):
    value=config(provider)
    if not value:planner.err('Calendar connection is not configured',409)
    return value

def session(request):
    return db.digest(request.cookies.get(COOKIE,''))

def stash(store,value,ttl=600,prefix=''):
    with LOCK:
        now=time.monotonic()
        for k in list(store):
            if store[k][0]<now:store.pop(k,None)
        if len(store)>=64:planner.err('Too many pending calendar requests',429)
        key=prefix+secrets.token_urlsafe(32)
        store[key]=(now+ttl,value)
        return key

def consume(store,key,uid,sid):
    with LOCK:
        item=store.get(key)
        if not item or item[0]<time.monotonic() or item[1]['owner']!=uid or not hmac.compare_digest(item[1]['session'],sid):
            planner.err('Calendar authorization or preview expired',409)
        del store[key]
        return item[1]

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):return None

def request_json(url,*,method='GET',form=None,body=None,token=None,etag=None):
    # Every caller constructs URL from fixed provider roots and escaped IDs.
    headers={'Accept':'application/json','User-Agent':'KidOnTrack'}
    data=None
    if form is not None:
        data=urlencode(form).encode();headers['Content-Type']='application/x-www-form-urlencoded'
    if body is not None:
        data=json.dumps(body).encode();headers['Content-Type']='application/json'
    if token:headers['Authorization']='Bearer '+token
    if etag:headers['If-Match']=etag
    if url.startswith(PROVIDERS['outlook']['api']+'/'):headers['Prefer']='outlook.timezone="UTC"'
    try:
        with build_opener(ProxyHandler({}),NoRedirect()).open(Request(url,data=data,headers=headers,method=method),timeout=10) as r:
            raw=r.read(1_000_001)
        if len(raw)>1_000_000:planner.err('Calendar provider response too large',502)
        result=json.loads(raw)
        if not isinstance(result,dict):planner.err('Calendar provider unavailable',502)
        return result
    except HTTPError as e:
        if e.code in (409,412):planner.err('Calendar changed; preview again',409)
        if e.code==404:planner.err('Remote event or calendar not found',404)
        planner.err('Calendar provider unavailable',502)
    except (URLError,TimeoutError,OSError,ValueError):planner.err('Calendar provider unavailable',502)

def encode_secret(provider,value):
    return configured(provider)[3].encrypt(json.dumps(value).encode())

def decode_secret(row):
    try:return json.loads(configured(row['provider'])[3].decrypt(row['secret']))
    except (InvalidToken,ValueError,TypeError):planner.err('Calendar connection must be renewed',409)

def normalized_tokens(result,old=None):
    access=result.get('access_token');refresh=result.get('refresh_token') or (old or {}).get('refresh_token')
    if not isinstance(access,str) or not access or len(access)>24000 or any(ord(ch)<33 or ord(ch)>126 for ch in access) or not isinstance(refresh,str) or not refresh or len(refresh)>24000:
        planner.err('Calendar consent requires offline access',409)
    try:expiry=time.time()+min(86400,max(0,int(result.get('expires_in',3600))))
    except (TypeError,ValueError):planner.err('Calendar provider unavailable',502)
    return {'access_token':access,'refresh_token':refresh,'expires':expiry}

def connection(c,id,owner):
    row=c.execute('SELECT * FROM calendar_connections WHERE id=? AND owner_id=?',(id,owner)).fetchone()
    if not row:planner.err('Calendar connection not found',404)
    return dict(row)

def access(id,owner):
    with REFRESH:
        with db.tx() as c:row=connection(c,id,owner)
        value=decode_secret(row)
        if value['expires']>time.time()+60:return row['provider'],value['access_token']
        provider=row['provider'];cid,secret,_,_=configured(provider)
        result=request_json(PROVIDERS[provider]['token'],method='POST',form={'client_id':cid,'client_secret':secret,'grant_type':'refresh_token','refresh_token':value['refresh_token']})
        value=normalized_tokens(result,value)
        with db.tx(True) as c:
            current=connection(c,id,owner)
            if current['secret']!=row['secret']:planner.err('Calendar connection changed',409)
            c.execute('UPDATE calendar_connections SET secret=? WHERE id=?',(encode_secret(provider,value),id))
        return provider,value['access_token']

def segment(value):
    if not isinstance(value,str) or not 0<len(value)<=1024 or value in ('.','..') or any(ord(ch)<32 for ch in value):
        planner.err('Invalid calendar identifier')
    return quote(value,safe='')

def api_url(provider,calendar_id=None,event_id=None):
    root=PROVIDERS[provider]['api']
    if calendar_id is None:return root+('/users/me/calendarList' if provider=='google' else '/me/calendars')
    return root+('/calendars/' if provider=='google' else '/me/calendars/')+segment(calendar_id)+'/events'+('/'+segment(event_id) if event_id else '')

def parse_time(value,provider):
    if not isinstance(value,dict):raise ValueError()
    raw=value.get('dateTime')
    if not isinstance(raw,str):raise ValueError()
    dt=datetime.fromisoformat(raw.replace('Z','+00:00'))
    if dt.tzinfo is None:
        if provider!='outlook' or value.get('timeZone') not in ('UTC','Etc/UTC'):raise ValueError()
        dt=dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).replace(microsecond=0)

def normalize_remote(provider,r):
    # Never edit invitations, meetings, recurring events, all-day or cancelled records.
    if provider=='google':
        invalid=r.get('recurringEventId') or r.get('recurrence') or r.get('attendees') or r.get('attendeesOmitted') or r.get('conferenceData') or r.get('hangoutLink') or r.get('status')=='cancelled' or r.get('eventType','default')!='default' or not (r.get('organizer') or {}).get('self')
        title=r.get('summary');etag=r.get('etag')
    else:
        invalid=r.get('type')!='singleInstance' or r.get('recurrence') or r.get('attendees') or r.get('isAllDay') or r.get('isCancelled') or r.get('isOnlineMeeting') or not r.get('isOrganizer')
        title=r.get('subject');etag=r.get('@odata.etag')
    try:
        a=parse_time(r['start'],provider);b=parse_time(r['end'],provider)
        if invalid or not isinstance(title,str) or not title.strip() or len(title)>120 or not isinstance(etag,str) or not etag or '\n' in etag or '\r' in etag or not a<b or b-a>timedelta(days=7) or a.date()<datetime.now(UTC).date():raise ValueError()
        if not isinstance(r.get('id'),str) or not r['id'] or len(r['id'])>1024:raise ValueError()
        return {'id':r['id'],'etag':etag,'title':title,'start':a.isoformat(),'end':b.isoformat()}
    except (KeyError,ValueError,TypeError,OverflowError):planner.err('Unsupported remote event',409)

def normalize_local(c,child_id,id):
    row=c.execute('SELECT data FROM events WHERE id=? AND child_id=? AND archived=0',(id,child_id)).fetchone()
    if not row:planner.err('Not found',404)
    e=planner.Event.model_validate_json(row['data'])
    bounds=e.bounds(e.repeat.start)
    if e.kind not in ('personal','activity','appointment') or e.home_id is not None or e.repeat.frequency!='once' or not e.repeat.matches(e.repeat.start) or c.execute('SELECT 1 FROM event_overrides WHERE event_id=?',(id,)).fetchone() or not bounds:
        planner.err('Unsupported local event',409)
    a,b=bounds
    a=a.astimezone(UTC).replace(microsecond=0);b=b.astimezone(UTC).replace(microsecond=0)
    if a.date()<datetime.now(UTC).date() or b-a>timedelta(days=7):planner.err('Unsupported local event',409)
    return {'id':id,'title':e.title,'start':a.isoformat(),'end':b.isoformat(),'revision':db.digest(row['data'])},e

def digest(value):
    return db.digest(json.dumps({k:value[k] for k in ('title','start','end')},sort_keys=True,ensure_ascii=False))

def remote_payload(provider,v,create_key=None):
    if provider=='google':
        body={'summary':v['title'],'start':{'dateTime':v['start']},'end':{'dateTime':v['end']}}
        if create_key:body['id']=create_key
    else:
        body={'subject':v['title'],'start':{'dateTime':v['start'].split('+')[0],'timeZone':'UTC'},'end':{'dateTime':v['end'].split('+')[0],'timeZone':'UTC'}}
        if create_key:body['transactionId']=create_key
    return body

class Start(BaseModel):
    provider:Literal['google','outlook']
    name:str=Field(min_length=1,max_length=80)
    native:bool=False
class Finish(BaseModel):
    state:str=Field(min_length=20,max_length=100)
    code:str=Field(min_length=1,max_length=4096)
class CompleteNative(BaseModel):
    state:str=Field(pattern=r'^n_[A-Za-z0-9_-]{43}$')
class Choice(BaseModel):
    child_id:int
    direction:Literal['push','pull']
    calendar_id:str=Field(min_length=1,max_length=1024)
    local_id:int|None=None
    remote_id:str|None=Field(default=None,max_length=1024)
class Apply(BaseModel):
    ticket:str=Field(min_length=20,max_length=100)

def gather(c,id,b,provider,token):
    planner.require_child(c,b.child_id)
    link=None
    if b.direction=='push':
        if b.local_id is None:planner.err('Select an event')
        link=c.execute('SELECT * FROM calendar_links WHERE connection_id=? AND local_id=?',(id,b.local_id)).fetchone()
    else:
        if not b.remote_id:planner.err('Select an event')
        link=c.execute('SELECT * FROM calendar_links WHERE connection_id=? AND calendar_id=? AND remote_id=?',(id,b.calendar_id,b.remote_id)).fetchone()
    link=dict(link) if link else None
    if link and link['calendar_id']!=b.calendar_id:planner.err('Event is linked to another calendar',409)
    local_id=link['local_id'] if link else (b.local_id if b.direction=='push' else None)
    remote_id=link['remote_id'] if link else (b.remote_id if b.direction=='pull' else None)
    local=normalize_local(c,b.child_id,local_id)[0] if local_id is not None else None
    remote=normalize_remote(provider,request_json(api_url(provider,b.calendar_id,remote_id),token=token)) if remote_id else None
    if remote and remote['id']!=remote_id:planner.err('Calendar changed; preview again',409)
    baseline=link['baseline'] if link else None
    return {'local':local,'remote':remote,'link':link,'conflict':bool(baseline and digest(local)!=baseline and digest(remote)!=baseline and digest(local)!=digest(remote)),
            'overwrite':bool(local and remote and digest(local)!=digest(remote))}

def router(parent):
    r=APIRouter(prefix='/api/calendar')
    @r.get('/connections')
    def connections(u=Depends(parent)):
        with db.tx() as c:
            rows=[dict(x) for x in c.execute('SELECT id,provider,name,created FROM calendar_connections WHERE owner_id=? ORDER BY created',(u['id'],))]
        return {'connections':rows,'available':{p:bool(config(p)) for p in PROVIDERS}}
    @r.post('/oauth/start')
    def start(b:Start,request:WebRequest,u=Depends(parent)):
        cid,_,redirect,_=configured(b.provider)
        verifier=secrets.token_urlsafe(48)
        state=stash(PENDING,{'owner':u['id'],'session':session(request),'provider':b.provider,'name':b.name.strip(),'verifier':verifier,'native':b.native},prefix='n_' if b.native else '')
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        params={'client_id':cid,'response_type':'code','redirect_uri':redirect,'scope':PROVIDERS[b.provider]['scope'],'state':state,'code_challenge':challenge,'code_challenge_method':'S256'}
        if b.provider=='google':params.update(access_type='offline',prompt='consent')
        else:params.update(response_mode='query',prompt='select_account')
        return {'url':PROVIDERS[b.provider]['auth']+'?'+urlencode(params),**({'state':state} if b.native else {})}
    @r.post('/oauth/receive')
    def receive(b:Finish):
        # Unauthenticated browser callback: bounded staging only, no token
        # exchange or persistent mutation. The state is an opaque capability.
        with LOCK:
            if not handoff.stage(PENDING,b.state,b.code,time.monotonic()):
                planner.err('Calendar authorization or preview expired',409)
        return {'ok':True}
    @r.post('/oauth/complete-native')
    def complete_native(b:CompleteNative,request:WebRequest,u=Depends(parent)):
        with LOCK:
            v=handoff.take(PENDING,b.state,u['id'],session(request),time.monotonic())
            if v is None:planner.err('Calendar authorization or preview expired',409)
        return connect(v,v['code'],request,u)
    @r.post('/oauth/finish')
    def finish(b:Finish,request:WebRequest,u=Depends(parent)):
        if handoff.native_state(b.state):planner.err('Calendar authorization or preview expired',409)
        v=consume(PENDING,b.state,u['id'],session(request))
        return connect(v,b.code,request,u)
    def connect(v,code,request,u):
        provider=v['provider'];cid,secret,redirect,_=configured(provider)
        result=request_json(PROVIDERS[provider]['token'],method='POST',form={'client_id':cid,'client_secret':secret,'code':code,'redirect_uri':redirect,'grant_type':'authorization_code','code_verifier':v['verifier']})
        value=normalized_tokens(result)
        id=secrets.token_hex(16)
        with db.tx(True) as c:
            # Revocation or delegation during provider exchange must not persist credentials.
            if not c.execute("SELECT 1 FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires_at>? AND u.id=? AND u.active=1 AND u.role='parent' AND NOT EXISTS (SELECT 1 FROM scoped_parents p WHERE p.parent_id=u.id)",(session(request),db.now(),u['id'])).fetchone():
                planner.err('Session expired',401)
            if c.execute('SELECT count(*) FROM calendar_connections WHERE owner_id=?',(u['id'],)).fetchone()[0]>=10:planner.err('Too many calendar connections',409)
            c.execute('INSERT INTO calendar_connections VALUES(?,?,?,?,?,?)',(id,u['id'],provider,v['name'] or provider,encode_secret(provider,value),db.now()))
        return {'id':id}
    @r.delete('/connections/{id}')
    def disconnect(id:str,u=Depends(parent)):
        with db.tx(True) as c:
            connection(c,id,u['id']);c.execute('DELETE FROM calendar_connections WHERE id=?',(id,))
        return {'ok':True}
    @r.get('/connections/{id}/calendars')
    def calendars(id:str,u=Depends(parent)):
        provider,token=access(id,u['id'])
        query={'maxResults':100,'minAccessRole':'owner'} if provider=='google' else {'$top':100,'$select':'id,name,canEdit,owner'}
        raw=request_json(api_url(provider)+'?'+urlencode(query),token=token)
        items=raw.get('items' if provider=='google' else 'value',[])
        return [{'id':x['id'],'name':str(x.get('summary' if provider=='google' else 'name',''))[:160]} for x in items[:100]
                if isinstance(x.get('id'),str) and 0<len(x['id'])<=1024 and (x.get('accessRole')=='owner' if provider=='google' else x.get('canEdit') is True)]
    @r.get('/connections/{id}/events')
    def events(id:str,calendar_id:str,u=Depends(parent)):
        if not 0<len(calendar_id)<=1024:planner.err('Select a calendar')
        provider,token=access(id,u['id'])
        now=datetime.now(UTC)
        query={'timeMin':now.isoformat(),'timeMax':(now+timedelta(days=90)).isoformat(),'maxResults':100,'singleEvents':'false','showDeleted':'false'} if provider=='google' else {'$top':100,'$filter':'start/dateTime ge \''+now.strftime('%Y-%m-%dT%H:%M:%S')+'\''}
        raw=request_json(api_url(provider,calendar_id)+'?'+urlencode(query),token=token)
        result=[]
        for x in raw.get('items' if provider=='google' else 'value',[])[:100]:
            try:
                v=normalize_remote(provider,x)
                if datetime.fromisoformat(v['start'])<now+timedelta(days=90):result.append(v)
            except HTTPException:continue
        return result
    @r.get('/connections/{id}/local')
    def local_events(id:str,child_id:int,u=Depends(parent)):
        with db.tx() as c:
            connection(c,id,u['id']);planner.require_child(c,child_id)
            result=[]
            for row in c.execute('SELECT id FROM events WHERE child_id=? AND archived=0 ORDER BY id DESC LIMIT 1000',(child_id,)):
                try:v,_=normalize_local(c,child_id,row['id'])
                except HTTPException:continue
                link=c.execute('SELECT calendar_id FROM calendar_links WHERE connection_id=? AND local_id=?',(id,row['id'])).fetchone()
                v['linked_calendar']=link[0] if link else None
                result.append(v)
                if len(result)>=100:break
            return result
    @r.post('/connections/{id}/preview')
    def preview(id:str,b:Choice,request:WebRequest,u=Depends(parent)):
        provider,token=access(id,u['id'])
        with db.tx() as c:
            connection(c,id,u['id']);snapshot=gather(c,id,b,provider,token)
        ticket=stash(PREVIEWS,{'owner':u['id'],'session':session(request),'id':id,'choice':b.model_dump(),'snapshot':snapshot},300)
        return {'ticket':ticket,**snapshot}
    @r.post('/connections/{id}/apply')
    def apply(id:str,b:Apply,request:WebRequest,u=Depends(parent)):
        v=consume(PREVIEWS,b.ticket,u['id'],session(request))
        if v['id']!=id:planner.err('Calendar authorization or preview expired',409)
        choice=Choice.model_validate(v['choice'])
        provider,token=access(id,u['id'])
        # Serialize the short, explicit write to protect against concurrent local edits.
        # The provider request has a 10-second timeout, no background scheduler.
        with db.tx(True) as c:
            connection(c,id,u['id'])
            current=gather(c,id,choice,provider,token)
            if current!=v['snapshot']:planner.err('Calendar changed; preview again',409)
            local=current['local'];remote=current['remote']
            if choice.direction=='push':
                local_id=local['id']
                if not remote or digest(local)!=digest(remote):
                    key=hashlib.sha256((id+':'+choice.calendar_id+':'+str(local_id)).encode()).hexdigest()[:32]
                    url=api_url(provider,choice.calendar_id,remote['id'] if remote else None)
                    if provider=='google':url+='?sendUpdates=none'
                    raw=request_json(url,method='PATCH' if remote else 'POST',body=remote_payload(provider,local,None if remote else key),token=token,etag=remote['etag'] if remote else None)
                    expected_id=remote['id'] if remote else None
                    remote=normalize_remote(provider,raw)
                    if expected_id and remote['id']!=expected_id:planner.err('Calendar changed; preview again',409)
                    if digest(remote)!=digest(local):planner.err('Calendar changed; preview again',409)
                baseline=digest(local)
            else:
                start=datetime.fromisoformat(remote['start']);end=datetime.fromisoformat(remote['end'])
                previous=normalize_local(c,choice.child_id,local['id'])[1].model_dump(mode='json') if local else {'child_id':choice.child_id,'kind':'personal'}
                previous.update(title=remote['title'],repeat={'start':start.date().isoformat()},start_time=start.time().isoformat(),end_time=end.time().isoformat(),end_day_offset=(end.date()-start.date()).days,timezone='UTC')
                if local and digest(local)==digest(remote):local_id=local['id']
                else:local_id=planner.save_event(c,planner.Event.model_validate(previous),local['id'] if local else None)['id']
                baseline=digest(remote)
            c.execute("""INSERT INTO calendar_links(connection_id,local_id,calendar_id,remote_id,baseline,updated) VALUES(?,?,?,?,?,?)
                ON CONFLICT(connection_id,local_id) DO UPDATE SET baseline=excluded.baseline,updated=excluded.updated""",
                (id,local_id,choice.calendar_id,remote['id'],baseline,db.now()))
        return {'local_id':local_id,'remote_id':remote['id']}
    return r
