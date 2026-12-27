import json, os, re, secrets, sqlite3, threading, time, tempfile, logging, io, base64, shutil
from urllib.parse import urlsplit
import qrcode
from qrcode.image.svg import SvgPathImage
from datetime import date, datetime, timedelta, timezone
from contextlib import asynccontextmanager
from pathlib import Path
from collections import defaultdict, deque
from typing import Literal
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator, model_validator
from starlette.concurrency import run_in_threadpool
from argon2.exceptions import VerificationError
from . import db, __version__, installation, backup_chunks, backup_export, backup_staging
from .localization import Language
from .device_sync import session as live_session

STATIC=Path(__file__).parent/'static'
SECURE=os.getenv('MYROUTINE_SECURE_COOKIE','true').lower()=='true'
COOKIE='myroutine_session'
PAIRED_EXP='9999-12-31T23:59:59+00:00'
PAIRED_COOKIE_DAYS=365
CATALOG=json.loads((STATIC/'catalog.json').read_text(encoding='utf-8'))
TASK_CATALOG={t['key']:t for t in CATALOG['tasks']}
RATE_LOCK=threading.Lock(); attempts=defaultdict(deque)
DUMMY=None
log=logging.getLogger('kidontrack')

def tick():
    with db.tx(True) as c:
        db.sync_pending(c); c.execute('DELETE FROM sessions WHERE expires_at<=?',(db.now(),)); c.execute('DELETE FROM pairing_tokens WHERE expires_at<=?',(db.now(),))
    # Materialize explicitly authorized future checklists once per civil day
    # and at startup, in a separate transaction from essential rollover.
    try:
        from . import series_packing, planner
        from .event_occurrences import visible
        with db.tx(True) as c:
            count=series_packing.refill_all(c,planner,lambda c,uid,id,day:visible(c,uid,id,day,compact=True),datetime.now(timezone.utc),db.TZ)
            if count:
                from .device_sync import invalidate
                invalidate(c)
    except HTTPException:
        log.warning('Recurring checklist materialization postponed')
    try:
        from . import transfer_rules, planner
        with db.tx(True) as c:
            if transfer_rules.refill_all(c,planner,datetime.now(timezone.utc),db.TZ):
                from .device_sync import invalidate
                invalidate(c)
    except HTTPException:
        log.warning('Recurring transfer materialization postponed')

@asynccontextmanager
async def lifespan(app):
    global DUMMY
    with backup_staging.lifetime(db.DB.parent):
        db.init(); DUMMY=db.hash_password(secrets.token_urlsafe(24)); tick(); stop=threading.Event()
        def loop():
            last=db.today()
            while not stop.wait(30):
                try:
                    current=db.today()
                    if current!=last: tick(); last=current
                    from .reminders import tick as push_tick
                    push_tick()
                    from .family import refresh_due
                    refresh_due()
                    from .integrations import refresh_due as refresh_external
                    refresh_external()
                except Exception: log.exception('Daily rollover failed')
        t=threading.Thread(target=loop,daemon=True); t.start()
        try:
            yield
        finally:
            stop.set(); t.join(2)

app=FastAPI(title='KidOnTrack',version=__version__,docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)


@app.exception_handler(db.DatabaseBusy)
async def busy_write(_request, _exc):
    # No mutation ran. Do not return an applied/conflict receipt or replay a
    # write automatically; the original intention can be retried by the client.
    log.warning('SQLite writer admission timed out; no mutation started')
    return JSONResponse({'detail':'Réessayer'},status_code=503,headers={'Retry-After':'1','Cache-Control':'no-store'})


@app.exception_handler(RequestValidationError)
async def invalid_request(_request, exc):
    detail = [{key: error[key] for key in ('type', 'loc', 'msg')} for error in exc.errors()]
    return JSONResponse({'detail': detail}, status_code=422)


@app.middleware('http')
async def security(request:Request,call_next):
    def reject(detail, status):
        return JSONResponse({'detail': detail}, status_code=status, headers={'Cache-Control': 'no-store'})

    if request.headers.get('transfer-encoding'):return reject('Content-Length required', 411)
    if request.method in ('POST','PUT','PATCH','DELETE','GET','HEAD','OPTIONS'):
        try: length=int(request.headers.get('content-length','0'))
        except ValueError:return reject('Invalid length', 400)
        if length < 0:return reject('Invalid length', 400)
        if request.method in ('DELETE','GET','HEAD','OPTIONS') and length:
            return reject('Unexpected request body',400)
        import_paths = {'/api/family/import/preview', '/api/planner/import/confirm'}
        limit = 7_100_000 if request.url.path in import_paths else 1_000_000
        if length > limit:return reject('Payload too large', 413)
    if request.url.path.startswith('/api/') and request.method not in ('GET','HEAD','OPTIONS'):
        if request.headers.get('x-kidontrack')!='1' and request.headers.get('x-myroutine')!='1': return reject('Requête non autorisée',403)
        origin=request.headers.get('origin')
        if origin:
            # Exact origin can be configured when reverse proxy rewrites Host.
            expected=os.getenv('MYROUTINE_ORIGIN')
            if expected:
                valid=origin==expected
            else:
                try:
                    parsed=urlsplit(origin)
                    valid=parsed.scheme in ('http','https') and parsed.netloc==request.headers.get('host') and not (parsed.path or parsed.query or parsed.fragment)
                except ValueError:
                    valid=False
            if not valid: return reject('Origine non autorisée',403)
    response=await call_next(request)
    role=getattr(request.state,'role',None)
    if 200<=response.status_code<300 and role in ('parent','child'):
        from .device_sync import administrative_change,child_change,invalidate_family
        classifier=administrative_change if role=='parent' else child_change
        if classifier(request.method,request.url.path, read_only=getattr(request.state,'family_read_only',False)):
            try: await run_in_threadpool(invalidate_family)
            except Exception: log.exception('Could not flag devices for refresh; periodic synchronization remains available')
    if request.method=='GET' and request.url.path=='/api/me' and response.status_code==200 and getattr(request.state,'paired',False) and SECURE:
        response.set_cookie(COOKIE,request.cookies[COOKIE],max_age=(30 if getattr(request.state,'role',None)=='parent' else PAIRED_COOKIE_DAYS)*86400,httponly=True,secure=True,samesite='strict',path='/')
    response.headers['X-Content-Type-Options']='nosniff'; response.headers['X-Frame-Options']='DENY'; response.headers['Referrer-Policy']='no-referrer'
    response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    if request.url.path.startswith('/api/') or request.url.path in ('/','/sw.js','/manifest.webmanifest'): response.headers['Cache-Control']='no-store'
    return response

def fail(msg,code=400): raise HTTPException(code,msg)
def actor(request:Request):
    token=request.cookies.get(COOKIE)
    if not token or len(token)>128: fail('Connexion nécessaire',401)
    with db.tx() as c:
        u=c.execute('SELECT u.*,s.paired FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires_at>? AND u.active=1',(db.digest(token),db.now())).fetchone()
        if not u: fail('Session expirée',401)
        request.state.paired=bool(u['paired'])
        request.state.role=u['role']
        public=db.public_user(u)
        scoped=bool(c.execute('SELECT 1 FROM scoped_parents WHERE parent_id=?',(u['id'],)).fetchone())
        if scoped:
            if (request.url.path not in ('/api/me','/api/family/shared','/api/preferences','/api/family/options')
                    and not re.fullmatch(r'/api/family/shared-events(?:/[1-9][0-9]*)?', request.url.path)):
                fail('Scoped parent access only',403)
            public['scoped']=True
        return public
def parent(u=Depends(actor)):
    if u['role']!='parent' or u.get('scoped'): fail('Accès administrateur requis',403)
    return u

class Login(BaseModel):
    recovery_user_id:int|None=Field(default=None,ge=1,le=9007199254740991,strict=True)
    device_name:str=Field(default='Browser',min_length=1,max_length=80)
    username:str=Field(min_length=1,max_length=40); password:str=Field(min_length=1,max_length=128)
class UserIn(BaseModel):
    display_profile:Literal['default','5-7','8-11','12-15','16-18']='default'
    password_login:bool|None=None
    language:Language|None=None
    username:str=Field(pattern=r'^[A-Za-z0-9_.-]{3,40}$'); name:str=Field(min_length=1,max_length=60); role:Literal['parent','child']='child'; password:str|None=Field(default=None,max_length=128); active:bool=True; color:str=Field(default='#356fe2',pattern=r'^#[a-fA-F0-9]{6}$')
    @model_validator(mode='after')
    def check(self):
        self.name=self.name.strip()
        if not self.name: raise ValueError('Nom obligatoire')
        if self.role!='child' and self.display_profile!='default':
            raise ValueError('Vérifie les champs du formulaire.')
        if self.password is not None and len(self.password)<(12 if self.role=='parent' else 8): raise ValueError('Mot de passe trop court')
        return self
class RoutineIn(BaseModel):
    name:str=Field(min_length=1,max_length=80); start_time:str|None=None; position:int=Field(default=0,ge=0,le=9999); active:bool=True
    system_key:Literal['morning','after_school','evening']|None=None
    @field_validator('start_time')
    @classmethod
    def time_ok(cls,v): return check_time(v)
class TaskIn(BaseModel):
    catalog_key:str|None=Field(default=None,max_length=80)
    routine_id:int; title:str=Field(min_length=1,max_length=120); description:str=Field(default='',max_length=1000); due_time:str|None=None; recurrence:Literal['daily','weekly','once']='daily'; days:list[int]=Field(default_factory=lambda:list(range(7)),max_length=7); start_date:date; end_date:date|None=None; mode:Literal['individual','shared','rotation']='individual'; position:int=Field(default=0,ge=0,le=9999); active:bool=True; user_ids:list[int]=Field(min_length=1,max_length=100)
    @field_validator('due_time')
    @classmethod
    def time_ok(cls,v): return check_time(v)
    @model_validator(mode='after')
    def check(self):
        self.title=self.title.strip()
        if not self.title or any(d not in range(7) for d in self.days) or (self.recurrence=='weekly' and not self.days): raise ValueError('Titre ou jours invalides')
        if self.end_date and self.end_date<self.start_date: raise ValueError('Fin avant début')

        self.days=sorted(set(self.days)); self.user_ids=sorted(set(self.user_ids)); return self
class Done(BaseModel): completed:bool
class PersonalIn(BaseModel):
    title:str=Field(min_length=1,max_length=120); routine_id:int; day:date; due_time:str|None=None
    @field_validator('due_time')
    @classmethod
    def time_ok(cls,v): return check_time(v)
def check_time(v):
    if v is not None and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',v): raise ValueError('Heure invalide')
    return v

def verify_hash(pw,h):
    try: return db.PH.verify(h,pw)
    except VerificationError: return False

@app.get('/api/health')
def health(): return {'application':'KidOnTrack','status':'ok','version':__version__}
@app.get('/api/me')
def me(request:Request,u=Depends(actor)): return {'user':u,'today':db.today(),'secure_cookie':SECURE,'paired':getattr(request.state,'paired',False)}
@app.post('/api/login')
def login(body:Login,request:Request):
    key=body.username.casefold(); ip=request.client.host if request.client else 'unknown'; keys=['u:'+key,'ip:'+ip]; now=time.monotonic()
    with RATE_LOCK:
        for k in list(attempts):
            while attempts[k] and now-attempts[k][0]>300: attempts[k].popleft()
            if not attempts[k]: del attempts[k]
        if any(len(attempts[k]) >= (8 if k.startswith('u:') else 40) for k in keys): fail('Trop de tentatives. Réessaie dans quelques minutes.',429)
        for k in keys: attempts[k].append(now)
    with db.tx() as c: u=c.execute('SELECT * FROM users WHERE username=? AND active=1 AND password_login=1',(body.username,)).fetchone()
    with db.PASSWORD_LOCK: ok=verify_hash(body.password,u['password_hash'] if u else DUMMY)
    if not u or not ok: fail('Identifiant ou mot de passe incorrect',401)
    with RATE_LOCK: attempts.pop(keys[0],None)
    token=secrets.token_urlsafe(32); days=7 if u['role']=='child' else 1
    exp=(datetime.now(timezone.utc)+timedelta(days=days)).isoformat(timespec='seconds')
    with db.tx(True) as c:
        current=c.execute('SELECT * FROM users WHERE id=? AND active=1 AND password_login=1 AND password_hash=?',(u['id'],u['password_hash'])).fetchone()
        if not current: fail('Compte modifié',401)
        if body.recovery_user_id is not None and (current['id']!=body.recovery_user_id or current['role']!='parent' or c.execute('SELECT 1 FROM scoped_parents WHERE parent_id=?',(current['id'],)).fetchone()):
            fail('Identifiant ou mot de passe incorrect',401)
        old_token=request.cookies.get(COOKIE)
        if old_token and len(old_token)<=128:
            c.execute('DELETE FROM sessions WHERE token_hash=?',(db.digest(old_token),))
        c.execute('INSERT INTO sessions(token_hash,user_id,expires_at,device_id,device_name,created_at) VALUES(?,?,?,?,?,?)',(db.digest(token),u['id'],exp,secrets.token_hex(16),body.device_name,db.now()))
        public=db.public_user(current)
        scoped=bool(c.execute('SELECT 1 FROM scoped_parents WHERE parent_id=?',(current['id'],)).fetchone())
        if scoped:public['scoped']=True
    r=JSONResponse({'user':public,'today':db.today()}); r.set_cookie(COOKIE,token,max_age=days*86400,httponly=True,secure=SECURE,samesite='strict',path='/'); return r
@app.post('/api/logout')
def logout(request:Request):
    token=request.cookies.get(COOKIE)
    if token:
        with db.tx(True) as c: c.execute('DELETE FROM sessions WHERE token_hash=?',(db.digest(token),))
    r=JSONResponse({'ok':True}); r.delete_cookie(COOKIE,path='/',secure=SECURE,httponly=True,samesite='strict'); return r
@app.get('/api/users')
def users(u=Depends(parent)):
    with db.tx() as c: return [db.public_user(r) for r in c.execute('SELECT * FROM users ORDER BY role DESC,name COLLATE NOCASE')]
def save_user(b,id,actor,request):
    if id is None and b.role=='parent':fail('Create a scoped co-parent in family tools')
    if b.role=='parent' and b.password_login is False: fail('Mot de passe obligatoire')
    if b.password_login is False and b.password: fail('Connexion par mot de passe désactivée')
    if id is None and (b.role=='parent' or b.password_login is True) and not b.password: fail('Mot de passe obligatoire')
    h=None
    if b.password or id is None:
        # A child created without a password has an unguessable, undisclosed secret.
        h=db.hash_password(b.password or secrets.token_urlsafe(48))
    try:
        with db.tx(True) as c:
            live_session(c,request,actor,COOKIE)
            if id is None:
                id=c.execute('''INSERT INTO users(username,name,role,password_hash,active,color,
                    created_at,language,password_login,display_profile) VALUES(?,?,?,?,?,?,?,?,?,?)''',
                    (b.username,b.name,b.role,h,b.active,b.color,db.now(),b.language or actor['language'],
                     int(b.role=='parent' or bool(b.password)),b.display_profile)).lastrowid
            else:
                old=c.execute('SELECT * FROM users WHERE id=?',(id,)).fetchone()
                if not old: fail('Compte introuvable',404)
                if b.role!=old['role']: fail('Le rôle d’un compte existant ne peut pas être modifié')
                if id==actor['id'] and not b.active: fail('Impossible de désactiver son propre compte')
                login_enabled=1 if b.role=='parent' or b.password else int(old['password_login'] if b.password_login is None else b.password_login)
                if login_enabled and not old['password_login'] and not h: fail('Mot de passe obligatoire')
                # A client predating this option must not reset a parent's choice.
                profile=b.display_profile if 'display_profile' in b.model_fields_set else old['display_profile']
                c.execute('''UPDATE users SET username=?,name=?,active=?,color=?,password_hash=?,
                    language=?,password_login=?,display_profile=? WHERE id=?''',
                    (b.username,b.name,b.active,b.color,h or old['password_hash'],b.language or old['language'],
                     login_enabled,profile,id))
                if old['role']=='child' and old['active']!=b.active:
                    # Leaving or rejoining a team changes other children's
                    # participation even when the final roster looks identical.
                    c.execute('''INSERT INTO task_policy_versions(task_id,version)
                        SELECT a.task_id,1 FROM assignments a JOIN tasks t ON t.id=a.task_id
                        WHERE a.user_id=? AND t.mode IN ('shared','rotation')
                        ON CONFLICT(task_id) DO UPDATE SET version=version+1''',(id,))
                    # Only membership changes affect already materialized tasks.
                    db.sync_pending(c)
                if not login_enabled: c.execute('DELETE FROM sessions WHERE user_id=? AND paired=0',(id,))
                if h or not b.active:
                    c.execute('DELETE FROM sessions WHERE user_id=?',(id,)); c.execute('DELETE FROM pairing_tokens WHERE user_id=? OR created_by=?',(id,id))
            return db.public_user(c.execute('SELECT * FROM users WHERE id=?',(id,)).fetchone())
    except sqlite3.IntegrityError: fail('Identifiant déjà utilisé',409)
@app.post('/api/users')
def create_user(b:UserIn,request:Request,u=Depends(parent)): return save_user(b,None,u,request)
@app.put('/api/users/{id}')
def update_user(id:int,b:UserIn,request:Request,u=Depends(parent)): return save_user(b,id,u,request)
@app.get('/api/routines')
def routines(u=Depends(actor)):
    query = ('SELECT * FROM routines WHERE active=1 ORDER BY position,id' if u['role']=='child'
             else 'SELECT * FROM routines ORDER BY position,id')
    with db.tx() as c: return [dict(r) for r in c.execute(query)]
def save_routine(b,id):
    name=b.name.strip()
    if not name: fail('Nom obligatoire')
    with db.tx(True) as c:
        if id is not None and b.start_time is None and c.execute("""SELECT 1 FROM tasks t JOIN task_options o ON o.task_id=t.id
            WHERE t.routine_id=? AND t.active=1 AND t.due_time IS NULL
              AND json_extract(o.data,'$.once_per_custody')=1 AND json_extract(o.data,'$.event_id') IS NULL""",(id,)).fetchone():
            fail('Custody-period tasks require individual mode and a time anchor',409)
        if id is not None and b.start_time is None and c.execute("""SELECT 1 FROM tasks t JOIN task_options o ON o.task_id=t.id
            WHERE t.routine_id=? AND t.active=1 AND t.due_time IS NULL
              AND json_array_length(o.data,'$.stay_kinds')>0 AND json_extract(o.data,'$.event_id') IS NULL""",(id,)).fetchone():
            fail('Vérifie les champs du formulaire.',409)
        old=c.execute('SELECT name,system_key FROM routines WHERE id=?',(id,)).fetchone() if id is not None else None
        if id is not None and not old: fail('Routine introuvable',404)
        key=b.system_key
        # Older clients omit the key. An unchanged name preserves its identity;
        # an explicit rename (or explicit null) makes it custom.
        if 'system_key' not in b.model_fields_set and old and name==old['name']:
            key=old['system_key']
        if key:
            name={'morning':'Matin','after_school':'Après l’école','evening':'Soir'}[key]
        if id is None:
            id=c.execute('INSERT INTO routines(name,start_time,position,active,system_key) VALUES(?,?,?,?,?)',(name,b.start_time,b.position,b.active,key)).lastrowid
        else:
            c.execute('UPDATE routines SET name=?,start_time=?,position=?,active=?,system_key=? WHERE id=?',(name,b.start_time,b.position,b.active,key,id))
        db.sync_pending(c); return {'id':id}
@app.post('/api/routines')
def create_routine(b:RoutineIn,u=Depends(parent)): return save_routine(b,None)
@app.put('/api/routines/{id}')
def update_routine(id:int,b:RoutineIn,u=Depends(parent)): return save_routine(b,id)
@app.delete('/api/routines/{id}')
def delete_routine(id:int,u=Depends(parent)):
    with db.tx(True) as c:
        if not c.execute('UPDATE routines SET active=0 WHERE id=?',(id,)).rowcount: fail('Routine introuvable',404)
        db.sync_pending(c)
    return {'ok':True}
@app.get('/api/tasks')
def tasks(u=Depends(parent)):
    with db.tx(snapshot=True) as c:
        assignments=defaultdict(list)
        for tid,uid in c.execute('SELECT task_id,user_id FROM assignments ORDER BY task_id,user_id'):
            assignments[tid].append(uid)
        rows=[]
        for t in c.execute('SELECT * FROM tasks ORDER BY active DESC,routine_id,position,id'):
            a=dict(t)
            a['days']=list(map(int,a['days'].split(','))) if a['days'] else []
            a['user_ids']=assignments[t['id']]
            rows.append(a)
        return rows
def save_task(b,id,request,u,owner=None):
    with db.tx(True) as c:
        # Authentication may predate a wait for the SQLite writer.
        live_session(c,request,u,COOKIE)
        if b.catalog_key is not None:
            from .catalog import task_model
            model,archived=task_model(c,b.catalog_key)
            existing=c.execute('SELECT catalog_key,title FROM tasks WHERE id=?',(id,)).fetchone() if id is not None else None
            same_model=existing is not None and existing['catalog_key']==b.catalog_key
            unchanged=same_model and existing['title']==b.title
            if not model or (not unchanged and b.title not in model['labels'].values()) or (archived and not same_model):
                fail('Modèle de tâche invalide',422)
        if id is not None:
            from .family import opts,store
            from .task_text import bump
            options=opts(c,'task_options','task_id',id)
            previous_text=c.execute('SELECT title,description FROM tasks WHERE id=?',(id,)).fetchone()
            linked=options.get('event_id')
            if options.get('once_per_custody'):
                routine=c.execute('SELECT start_time FROM routines WHERE id=?',(b.routine_id,)).fetchone()
                if b.mode!='individual' or not (b.due_time or linked or (routine and routine['start_time'])):
                    fail('Custody-period tasks require individual mode and a time anchor',409)
            if options.get('stay_kinds') or options.get('stay_event_id') is not None:
                routine=c.execute('SELECT start_time FROM routines WHERE id=?',(b.routine_id,)).fetchone()
                if not (b.due_time or linked or (routine and routine['start_time'])):
                    fail('Vérifie les champs du formulaire.',409)
            if options.get('stay_event_id') is not None:
                stay=c.execute('SELECT child_id FROM events WHERE id=?',(options['stay_event_id'],)).fetchone()
                if not stay or b.user_ids!=[stay[0]]:fail('Choose a stay for an assigned child',409)
            if linked is not None:
                event=c.execute('SELECT child_id FROM events WHERE id=?',(linked,)).fetchone()
                if not event or b.user_ids!=[event[0]]:
                    fail('Linked task requires one assigned child',409)
        query = ('SELECT 1 FROM routines WHERE id=? AND active=1' if owner is not None
                 else 'SELECT 1 FROM routines WHERE id=?')
        if not c.execute(query,(b.routine_id,)).fetchone(): fail('Routine inconnue ou inactive')
        for uid in b.user_ids:
            if not c.execute("SELECT 1 FROM users WHERE id=? AND role='child'",(uid,)).fetchone(): fail('Enfant inconnu')
        vals=(b.routine_id,b.title,b.description,b.due_time,b.recurrence,','.join(map(str,b.days)),b.start_date.isoformat(),b.end_date.isoformat() if b.end_date else None,b.mode,b.position,b.active)
        if id is None: id=c.execute('INSERT INTO tasks(routine_id,title,description,due_time,recurrence,days,start_date,end_date,mode,position,active,personal_owner) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(*vals,owner)).lastrowid
        else:
            if not c.execute('UPDATE tasks SET routine_id=?,title=?,description=?,due_time=?,recurrence=?,days=?,start_date=?,end_date=?,mode=?,position=?,active=? WHERE id=?',(*vals,id)).rowcount: fail('Tâche introuvable',404)
            if previous_text and (previous_text['title'],previous_text['description'])!=(b.title,b.description):
                store(c,'task_options','task_id',id,bump(options))
            # Retain unchanged assignments: a no-op save is not a revocation.
            c.execute('DELETE FROM assignments WHERE task_id=? AND user_id NOT IN (SELECT value FROM json_each(?))',(id,json.dumps(b.user_ids)))
        c.execute('UPDATE tasks SET catalog_key=? WHERE id=?',(b.catalog_key,id))
        c.execute('DELETE FROM task_context WHERE task_id=? AND child_id NOT IN (SELECT value FROM json_each(?))',(id,json.dumps(b.user_ids)))
        c.executemany('INSERT INTO assignments VALUES(?,?) ON CONFLICT(task_id,user_id) DO NOTHING',[(id,uid) for uid in b.user_ids]); db.sync_pending(c,task_id=id); return {'id':id}
@app.post('/api/tasks')
def create_task(b:TaskIn,request:Request,u=Depends(parent)): return save_task(b,None,request,u)
@app.put('/api/tasks/{id}')
def update_task(id:int,b:TaskIn,request:Request,u=Depends(parent)): return save_task(b,id,request,u)
@app.delete('/api/tasks/{id}')
def delete_task(id:int,request:Request,u=Depends(parent)):
    with db.tx(True) as c:
        live_session(c,request,u,COOKIE)
        if not c.execute('UPDATE tasks SET active=0 WHERE id=?',(id,)).rowcount: fail('Tâche introuvable',404)
        db.sync_pending(c,task_id=id)
    return {'ok':True}
@app.post('/api/personal')
def personal(b:PersonalIn,request:Request,u=Depends(actor)):
    if u['role']!='child': fail('Réservé aux enfants',403)
    if not date.fromisoformat(db.today())<=b.day<=date.fromisoformat(db.today())+timedelta(days=365): fail('Date hors limites')
    return save_task(TaskIn(routine_id=b.routine_id,title=b.title,due_time=b.due_time,start_date=b.day,recurrence='once',user_ids=[u['id']]),None,request,u,u['id'])
@app.get('/api/occurrences')
def occurrences(day:date|None=None,user_id:int|None=None,u=Depends(actor)):
    today=db.today()
    ds=day.isoformat() if day else today
    if ds>today: fail('Historique limité à aujourd’hui')
    if u['role']=='child': user_id=u['id']
    with db.tx(snapshot=True) as c:
        query='SELECT o.*,t.personal_owner,u.name completed_by_name FROM occurrences o JOIN tasks t ON t.id=o.task_id LEFT JOIN users u ON u.id=o.completed_by WHERE o.day=? AND o.archived=0'; params=[ds]
        if user_id is not None: query+=' AND EXISTS(SELECT 1 FROM occurrence_users ou WHERE ou.occurrence_id=o.id AND ou.user_id=?)'; params.append(user_id)
        query+=' ORDER BY o.routine_position,o.position,o.due_time IS NULL,o.due_time,o.id'; result=[]
        memo={}
        for r,members,steps in db.occurrence_details(c,c.execute(query,params),public_members=True):
            item=dict(r)
            item['members']=members
            item['revision']=db.occurrence_revision(c,r,members=[m['id'] for m in members],
                                                    steps=steps,freshness_memo=memo)
            if u['role']=='child' and ds==today and not r['completed_at']:
                item['steps']=[{'step':name,'done':bool(done)} for name,done in steps]
            result.append(item)
        response={'day':ds,'today':today,'timezone':str(db.TZ),'items':result}
        if u['role']=='child':
            response['display_profile']=u['display_profile']
        return response
@app.put('/api/occurrences/{id}')
def complete(id:int,b:Done,request:Request,u=Depends(actor)):
    with db.tx(True) as c:
        live_session(c,request,u,COOKIE)
        o=c.execute('SELECT * FROM occurrences WHERE id=? AND archived=0',(id,)).fetchone()
        if not o: fail('Tâche introuvable',404)
        if o['day']!=db.today(): fail('Historique en lecture seule',409)
        if u['role']=='child' and not c.execute('SELECT 1 FROM occurrence_users WHERE occurrence_id=? AND user_id=?',(id,u['id'])).fetchone(): fail('Accès interdit',403)
        if b.completed and not o['completed_at']:
            incomplete=c.execute('SELECT 1 FROM task_steps WHERE occurrence_id=? AND done=0',(id,)).fetchone()
            if u['role']=='child' and incomplete:fail('Complete the checklist first',409)
            c.execute('UPDATE occurrences SET completed_at=?,completed_by=? WHERE id=?',(db.now(),u['id'],id))
            db.sync_completion(c,o['task_id'])
        elif not b.completed and o['completed_at']:
            if u['role']=='child' and o['completed_by']!=u['id']: fail('Seule la personne ayant validé peut annuler',403)
            db.clear_completion(c,id)
            db.sync_completion(c,o['task_id'],undo=True)
    return {'ok':True}
def build_backup():
    # Only the current server owns this private crash-recoverable namespace.
    directory,path=backup_staging.new_snapshot(db.DB.parent,db.DB)
    try:
        db.backup_to(path)
        # Do not export active authentication sessions.
        c=sqlite3.connect(path)
        try:
            c.execute('PRAGMA foreign_keys=ON'); db.invalidate_credentials(c); c.execute('DELETE FROM secret_store'); c.execute("UPDATE external_feeds SET enabled=0,url=''"); c.commit(); c.execute('PRAGMA journal_mode=DELETE'); c.execute('VACUUM')
        finally: c.close()
        return directory,path
    except BaseException:
        shutil.rmtree(directory)
        raise

# All transports share the expensive SQLite copy/sanitize/VACUUM gate.
# Browser and native direct downloads additionally share one streaming slot.
BACKUP_BUILDS=backup_export.BuildGate()
BACKUP_EXPORTS=backup_export.ExportStore()

def backup_identity(user_id,request):
    u=parent(actor(request))
    if u['id']!=user_id:fail('Session expirée',401)

def authorized_backup(user_id,request):
    directory,path=BACKUP_BUILDS.run(build_backup)
    try:
        backup_identity(user_id,request)
        return directory,path
    except BaseException:
        shutil.rmtree(directory)
        raise

def backup_session_current(user_id,token_hash):
    # Read-only, live identity/role/scope query; no request-state mutation,
    # no cached authentication and no write transaction in the stream.
    with db.tx() as c:
        return c.execute("""SELECT 1 FROM sessions s JOIN users u ON u.id=s.user_id
            WHERE s.token_hash=? AND s.expires_at>? AND u.id=? AND u.active=1
            AND u.role='parent' AND NOT EXISTS(
                SELECT 1 FROM scoped_parents p WHERE p.parent_id=u.id)""",
            (token_hash,db.now(),user_id)).fetchone() is not None

def stream_backup(user_id,request):
    if request.headers.get('range') is not None:fail('Sauvegarde impossible',416)
    token_hash=db.digest(request.cookies[COOKIE])
    try:return BACKUP_EXPORTS.response(lambda:authorized_backup(user_id,request),
        f'KidOnTrack-{db.today()}.sqlite3',
        authorize=lambda:backup_session_current(user_id,token_hash))
    except backup_export.ExportBusy:fail('Sauvegarde impossible',429)
    except backup_staging.StagingSpaceError:fail('Sauvegarde impossible',507)

@app.post('/api/backup')
def backup(request:Request,u=Depends(parent)):
    return stream_backup(u['id'],request)

# Native exporters supply their UI account explicitly and check authorization
# once more before publishing the local file. Existing chunk API remains.
class BackupExportRequest(BaseModel):
    user_id:int=Field(ge=1,le=9007199254740991,strict=True)

@app.post('/api/backup/export')
def export_backup(body:BackupExportRequest,request:Request,u=Depends(parent)):
    if u['id']!=body.user_id:fail('Session expirée',401)
    return stream_backup(body.user_id,request)

@app.post('/api/backup/export/check',status_code=204)
def check_backup_export(body:BackupExportRequest,u=Depends(parent)):
    if u['id']!=body.user_id:fail('Session expirée',401)
    return Response(status_code=204)

NATIVE_BACKUPS=backup_chunks.BackupChunks()

def native_backup_file(user_id,request):
    directory,path=authorized_backup(user_id,request)
    file=None
    try:
        if path.stat().st_size>backup_chunks.MAX_SIZE:
            raise backup_chunks.BackupError(413)
        backup_staging.require_space(directory.parent,path.stat().st_size)
        file=tempfile.TemporaryFile(mode='w+b',dir=directory.parent)
        with path.open('rb') as source:
            shutil.copyfileobj(source,file,length=backup_chunks.CHUNK_SIZE)
        backup_identity(user_id,request)
        return file
    except BaseException:
        if file is not None:file.close()
        raise
    finally:
        shutil.rmtree(directory)

@app.post('/api/backup/native/start')
def native_backup_start(request:Request,u=Depends(parent)):
    try:return NATIVE_BACKUPS.start(u['id'],db.digest(request.cookies[COOKIE]),lambda:native_backup_file(u['id'],request))
    except backup_export.ExportBusy:fail('Sauvegarde impossible',429)
    except backup_staging.StagingSpaceError:fail('Sauvegarde impossible',507)
    except backup_chunks.BackupError as e:fail('Sauvegarde impossible',e.status)

@app.get('/api/backup/native/{ticket}/{offset}')
def native_backup_read(ticket:str,offset:int,request:Request,u=Depends(parent)):
    try:return Response(NATIVE_BACKUPS.read(u['id'],db.digest(request.cookies[COOKIE]),ticket,offset),media_type='application/octet-stream')
    except backup_chunks.BackupError as e:fail('Sauvegarde impossible',e.status)

@app.delete('/api/backup/native/{ticket}')
def native_backup_finish(ticket:str,request:Request,u=Depends(parent)):
    try:NATIVE_BACKUPS.finish(u['id'],db.digest(request.cookies[COOKIE]),ticket)
    except backup_chunks.BackupError as e:fail('Sauvegarde impossible',e.status)
    return {'ok':True}

class Preferences(BaseModel):
    language:Language
class Invite(BaseModel):
    valid_minutes:int=Field(10,ge=1,le=1440)
    user_id:int
class SelfInvite(BaseModel):
    password:str=Field(min_length=12,max_length=128)

class Redeem(BaseModel):
    recovery_user_id:int|None=Field(default=None,ge=1,le=9007199254740991,strict=True)
    token:str=Field(pattern=r'^[A-Za-z0-9_-]{43}$')
    device_name:str=Field(default='Browser',min_length=1,max_length=80)

def pairing_origin():
    origin=os.getenv('MYROUTINE_ORIGIN','')
    try:
        p=urlsplit(origin)
        port=p.port
    except ValueError:return None
    if not SECURE or p.scheme!='https' or not p.hostname or p.username or p.password or p.path or p.query or p.fragment or (port is not None and not 1<=port<=65535): return None
    return origin

@app.get('/api/installation')
def installation_status():
    return {'available': installation.ready(SECURE)}


@app.post('/api/installation', status_code=201)
def first_parent(body: installation.Enrollment, request: Request):
    return installation.enroll(body, request, SECURE)


@app.get('/api/maintenance')
def maintenance(request: Request, u=Depends(parent)):
    # Read-only summary. No paths, device names, network addresses or token material.
    with db.tx() as c:
        live_session(c, request, u, COOKIE)
        paired = c.execute("""SELECT count(*) FROM sessions s JOIN users u ON u.id=s.user_id
                              WHERE u.active=1 AND s.paired=1 AND s.expires_at>?""", (db.now(),)).fetchone()[0]
        size = c.execute('PRAGMA page_count').fetchone()[0] * c.execute('PRAGMA page_size').fetchone()[0]
    free = shutil.disk_usage(db.DB.parent).free
    origin = pairing_origin()
    local = bool(origin and urlsplit(origin).hostname in ('localhost', '127.0.0.1', '::1'))
    expires = None
    if os.getenv('KOT_LAN_IDENTITY'):
        from .lan_https import identity as lan_identity
        expires = lan_identity(Path(os.environ['KOT_LAN_IDENTITY']), origin)[2].not_valid_after_utc.isoformat()
    elif os.getenv('KOT_MANAGED_TLS') == '1':
        from .local_https import identity
        expires = identity()[2].not_valid_after_utc.isoformat()
    return {'version': __version__, 'paired': paired, 'database_bytes': size, 'tls_expires': expires,
            'free_bytes': free, 'pairing': bool(origin and not local),
            'checked_at': db.now()}


@app.get('/api/config')
def config(): return {'pairing_enabled':bool(pairing_origin())}

@app.put('/api/preferences')
def preferences(b:Preferences,u=Depends(actor)):
    with db.tx(True) as c: c.execute('UPDATE users SET language=? WHERE id=?',(b.language,u['id']))
    return {'ok':True}

@app.get('/api/devices')
def devices(request:Request,u=Depends(actor)):
    current=db.digest(request.cookies[COOKIE]); args=[db.now()]
    query='SELECT s.device_id,s.device_name,s.created_at,s.expires_at,s.paired,s.token_hash,u.id user_id,u.name,d.synced_at,d.requested,d.acknowledged FROM sessions s JOIN users u ON u.id=s.user_id LEFT JOIN device_sync d ON d.token_hash=s.token_hash WHERE s.expires_at>? AND u.active=1'
    if u['role']=='child': query+=' AND u.id=?';args.append(u['id'])
    with db.tx() as c:
        return [{**{k:r[k] for k in ('device_id','device_name','created_at','expires_at','paired','user_id','name')},'current':r['token_hash']==current,'synced_at':r['synced_at'],'sync_pending':bool(r['requested'] and r['requested']!=r['acknowledged'])} for r in c.execute(query+' ORDER BY s.created_at DESC',args)]

@app.delete('/api/devices/{device_id}')
def revoke(device_id:str,u=Depends(actor)):
    with db.tx(True) as c:
        row=c.execute('SELECT s.user_id,u.role FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.device_id=?',(device_id,)).fetchone()
        if not row or (row['user_id']!=u['id'] and not (u['role']=='parent' and row['role']=='child')): fail('Accès interdit',403)
        c.execute('DELETE FROM sessions WHERE device_id=?',(device_id,))
    return {'ok':True}

def invitation_response(origin, token, exp):
    from .lan_https import invitation
    try:
        text = invitation(origin, token)
        img = qrcode.make(text, image_factory=SvgPathImage, box_size=6, border=4)
        buf = io.BytesIO()
        img.save(buf)
    except Exception:
        fail('Association temporairement indisponible', 503)
    return {'url': origin + '/#pair=' + token, 'token': token, 'expires_at': exp,
            'qr': 'data:image/svg+xml;base64,' + base64.b64encode(buf.getvalue()).decode()}


@app.post('/api/pairing')
def invite(b:Invite,u=Depends(parent)):
    origin=pairing_origin()
    if not origin: fail('HTTPS requis pour l’association',409)
    token=secrets.token_urlsafe(32); exp=(datetime.now(timezone.utc)+timedelta(minutes=b.valid_minutes)).isoformat(timespec='seconds')
    result = invitation_response(origin, token, exp)
    with db.tx(True) as c:
        if not c.execute("SELECT 1 FROM users WHERE id=? AND active=1 AND role='child'",(b.user_id,)).fetchone(): fail('Enfant inconnu',404)
        c.execute('DELETE FROM pairing_tokens WHERE expires_at<=? OR user_id=?',(db.now(),b.user_id))
        c.execute('INSERT INTO pairing_tokens VALUES(?,?,?,?)',(db.digest(token),b.user_id,exp,u['id']))
    return result

@app.delete('/api/pairing/{user_id}')
def cancel_invite(user_id:int,u=Depends(parent)):
    with db.tx(True) as c: c.execute('DELETE FROM pairing_tokens WHERE user_id=?',(user_id,))
    return {'ok':True}

@app.post('/api/pairing/self')
def invite_self(b:SelfInvite,request:Request,u=Depends(parent)):
    origin=pairing_origin()
    if not origin: fail('HTTPS requis pour l’association',409)
    key='self-pair:'+str(u['id'])
    now=time.monotonic()
    with RATE_LOCK:
        bucket=attempts[key]
        while bucket and now-bucket[0]>300:bucket.popleft()
        if len(bucket)>=5:fail('Trop de tentatives. Réessaie dans quelques minutes.',429)
        bucket.append(now)
    with db.tx() as c:
        row=c.execute("SELECT password_hash FROM users WHERE id=? AND active=1 AND role='parent'",(u['id'],)).fetchone()
    with db.PASSWORD_LOCK:
        ok=bool(row and verify_hash(b.password,row['password_hash']))
    if not ok:fail('Identifiant ou mot de passe incorrect',403)
    token=secrets.token_urlsafe(32)
    exp=(datetime.now(timezone.utc)+timedelta(minutes=10)).isoformat(timespec='seconds')
    result = invitation_response(origin, token, exp)
    with db.tx(True) as c:
        from .device_sync import session
        session(c,request,u,COOKIE)
        if not c.execute("SELECT 1 FROM users WHERE id=? AND password_hash=? AND active=1 AND role='parent' AND NOT EXISTS(SELECT 1 FROM scoped_parents WHERE parent_id=users.id)",(u['id'],row['password_hash'])).fetchone():
            fail('Compte modifié',401)
        c.execute('DELETE FROM pairing_tokens WHERE expires_at<=? OR user_id=?',(db.now(),u['id']))
        c.execute('INSERT INTO pairing_tokens VALUES(?,?,?,?)',(db.digest(token),u['id'],exp,u['id']))
    return result

@app.post('/api/pairing/redeem')
def redeem(b:Redeem,request:Request):
    if not pairing_origin(): fail('HTTPS requis pour l’association',409)
    # High-entropy token, atomic one-time exchange; never log or store the raw token.
    token=secrets.token_urlsafe(32); days=PAIRED_COOKIE_DAYS; exp=PAIRED_EXP
    with db.tx(True) as c:
        u=c.execute("SELECT u.* FROM pairing_tokens p JOIN users u ON u.id=p.user_id JOIN users a ON a.id=p.created_by WHERE p.token_hash=? AND p.expires_at>? AND u.active=1 AND (u.role='child' OR (u.role='parent' AND p.created_by=u.id AND NOT EXISTS(SELECT 1 FROM scoped_parents WHERE parent_id=u.id))) AND a.active=1 AND a.role='parent'",(db.digest(b.token),db.now())).fetchone()
        if not u or (b.recovery_user_id is not None and u['id']!=b.recovery_user_id): fail('Code expiré ou invalide',400)
        if u['role']=='parent':
            days=30;exp=(datetime.now(timezone.utc)+timedelta(days=days)).isoformat(timespec='seconds')
        c.execute('DELETE FROM pairing_tokens WHERE token_hash=?',(db.digest(b.token),))
        # Do not let a pairing link silently replace a signed-in account.
        existing=request.cookies.get(COOKIE)
        if existing and c.execute('SELECT 1 FROM sessions WHERE token_hash=? AND expires_at>?',(db.digest(existing),db.now())).fetchone(): fail('Déconnecte-toi avant l’association',409)
        c.execute('INSERT INTO sessions(token_hash,user_id,expires_at,device_id,device_name,created_at) VALUES(?,?,?,?,?,?)',(db.digest(token),u['id'],exp,secrets.token_hex(16),b.device_name,db.now()))
        c.execute('UPDATE sessions SET paired=1 WHERE token_hash=?',(db.digest(token),))
    r=JSONResponse({'user':db.public_user(u),'today':db.today(),'paired':True});r.set_cookie(COOKIE,token,max_age=days*86400,httponly=True,secure=True,samesite='strict',path='/');return r

@app.get('/')
def index(): return FileResponse(STATIC/'index.html')
@app.get('/sw.js')
def sw():
    from .web_bundle import bundle
    return Response(bundle()[1],media_type='application/javascript',headers={'Cache-Control':'no-store'})

@app.get('/web-bundle.json')
def web_bundle_manifest():
    from .web_bundle import bundle
    return JSONResponse(bundle()[0],headers={'Cache-Control':'no-store'})
@app.get('/manifest.webmanifest')
def manifest(): return FileResponse(STATIC/'manifest.webmanifest',media_type='application/manifest+json')
@app.get('/calendar-oauth')
def calendar_oauth_callback():
    return FileResponse(STATIC/'calendar-oauth.html',headers={'Cache-Control':'no-store'})
app.mount('/static',StaticFiles(directory=STATIC),name='static')

from .planner import router as planner_router
app.include_router(planner_router(actor,parent,COOKIE))

from .reminders import router as reminders_router
from .family import router as family_router
app.include_router(reminders_router(actor,parent))
app.include_router(family_router(actor,parent,COOKIE))

from .integrations import router as integrations_router
app.include_router(integrations_router(actor,parent))
from .rewards import router as rewards_router
app.include_router(rewards_router(actor,parent))

from .calendar_sync import router as calendar_sync_router
app.include_router(calendar_sync_router(parent))

from .manual_holidays import router as manual_holiday_router
app.include_router(manual_holiday_router(parent))

from .weather import router as weather_router
app.include_router(weather_router(actor,parent))

from .offline_window import router as offline_window_router
app.include_router(offline_window_router(actor,COOKIE))

from .device_sync import router as device_sync_router
app.include_router(device_sync_router(actor,parent,COOKIE))
