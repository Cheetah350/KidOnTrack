from datetime import datetime,timedelta,timezone
from urllib.parse import urlsplit,parse_qs
from cryptography.fernet import Fernet
import pytest
from kidontrack import calendar_sync as cs,db
from test_app import clients,create_child,child
import sqlite3

@pytest.fixture
def connected(clients,monkeypatch):
    p=clients
    for key,value in {'KOT_GOOGLE_CLIENT_ID':'synthetic-id','KOT_GOOGLE_CLIENT_SECRET':'synthetic-secret','KOT_CALENDAR_ENCRYPTION_KEY':Fernet.generate_key().decode(),'MYROUTINE_ORIGIN':'https://kot.example','MYROUTINE_SECURE_COOKIE':'true'}.items():monkeypatch.setenv(key,value)
    cs.PENDING.clear();cs.PREVIEWS.clear()
    def exchange(url,**kw):
        assert url==cs.PROVIDERS['google']['token']
        assert kw['form']['code']=='synthetic-code' and kw['form']['code_verifier']
        return {'access_token':'synthetic-access','refresh_token':'synthetic-refresh','expires_in':3600}
    monkeypatch.setattr(cs,'request_json',exchange)
    r=p.post('/api/calendar/oauth/start',json={'provider':'google','name':'Fixture'})
    assert r.status_code==200,r.text
    q=parse_qs(urlsplit(r.json()['url']).query)
    assert q['code_challenge_method']==['S256'] and q['redirect_uri']==['https://kot.example/calendar-oauth']
    body={'state':q['state'][0],'code':'synthetic-code'}
    r=p.post('/api/calendar/oauth/finish',json=body);assert r.status_code==200,r.text
    id=r.json()['id']
    assert p.post('/api/calendar/oauth/finish',json=body).status_code==409
    with db.tx() as c:
        secret=c.execute('SELECT secret FROM calendar_connections').fetchone()[0]
        assert b'synthetic-access' not in secret and b'synthetic-refresh' not in secret
    assert 'secret' not in p.get('/api/calendar/connections').json()['connections'][0]
    return p,id

def test_google_two_way_and_conflict(connected,monkeypatch):
    p,id=connected;uid=create_child(p,'Alex');tom=(datetime.now(timezone.utc)+timedelta(days=2)).date().isoformat()
    event={'child_id':uid,'title':'Training','kind':'activity','repeat':{'start':tom},'timezone':'UTC','start_time':'10:00','end_time':'11:00','end_day_offset':0,'material':['private boots']}
    r=p.post('/api/planner/series',json=event);assert r.status_code==200,r.text;eid=r.json()['id']
    remote={};writes=[]
    def provider(url,method='GET',**kw):
        assert kw.get('token')=='synthetic-access'
        if method=='GET':return dict(remote)
        body=kw['body'];writes.append(body)
        assert not set(body)&{'child_id','home_id','material','description','attendees'}
        if method=='PATCH':assert kw['etag']==remote['etag']
        remote.update(body);remote.update(id=remote.get('id','remote-id'),etag='"'+str(len(writes))+'"',organizer={'self':True})
        return dict(remote)
    monkeypatch.setattr(cs,'request_json',provider)
    path='/api/calendar/connections/'+id
    body={'child_id':uid,'direction':'push','calendar_id':'fixture','local_id':eid}
    def preview(b):
        r=p.post(path+'/preview',json=b);assert r.status_code==200,r.text;return r.json()
    def apply(v):
        return p.post(path+'/apply',json={'ticket':v['ticket']})
    v=preview(body);assert not writes
    assert apply(v).status_code==200
    assert apply(v).status_code==409
    assert len(writes)==1
    assert apply(preview(body)).status_code==200 and len(writes)==1
    remote.update(summary='Remote revision',etag='"external"')
    pull={'child_id':uid,'direction':'pull','calendar_id':'fixture','remote_id':remote['id']}
    v=preview(pull)
    remote.update(etag='"later"')
    assert apply(v).status_code==409
    assert apply(preview(pull)).status_code==200
    with db.tx() as c:
        e=cs.planner.Event.model_validate_json(c.execute('SELECT data FROM events WHERE id=?',(eid,)).fetchone()[0])
        assert e.title=='Remote revision' and e.material==['private boots']
        assert c.execute('SELECT count(*) FROM events').fetchone()[0]==1
    remote.update(summary='Remote again',etag='"external2"')
    with db.tx(True) as c:cs.planner.save_event(c,e.model_copy(update={'title':'Local again'}),eid)
    assert preview(body)['conflict']
    assert child('Alex').get(path+'/local',params={'child_id':uid}).status_code==403
    assert p.delete(path).status_code==200
    with db.tx() as c:assert c.execute('SELECT count(*) FROM calendar_links').fetchone()[0]==0

def test_outlook_mapping_and_unsafe_meetings():
    start=(datetime.now(timezone.utc)+timedelta(days=3)).replace(microsecond=0);end=start+timedelta(hours=1)
    raw={'id':'outlook-id','@odata.etag':'W/"one"','type':'singleInstance','isOrganizer':True,'subject':'Fixture','start':{'dateTime':start.replace(tzinfo=None).isoformat(),'timeZone':'UTC'},'end':{'dateTime':end.replace(tzinfo=None).isoformat(),'timeZone':'UTC'}}
    v=cs.normalize_remote('outlook',raw)
    assert cs.remote_payload('outlook',v,'transaction')['transactionId']=='transaction'
    assert cs.remote_payload('outlook',v)['start']['timeZone']=='UTC'
    for change in ({'attendees':[{'emailAddress':{'address':'fixture@example.invalid'}}]},{'isAllDay':True},{'type':'occurrence'},{'isOrganizer':False}):
        with pytest.raises(cs.HTTPException):cs.normalize_remote('outlook',{**raw,**change})

def test_web_backup_removes_oauth_connections(connected,tmp_path):
    p,id=connected
    r=p.post('/api/backup');assert r.status_code==200
    file=tmp_path/'download.sqlite3';file.write_bytes(r.content)
    with sqlite3.connect(file) as c:assert c.execute('SELECT count(*) FROM calendar_connections').fetchone()[0]==0

def test_microsoft_oauth_and_pull(clients,monkeypatch):
    p=clients;uid=create_child(p,'Casey')
    for key,value in {'KOT_MICROSOFT_CLIENT_ID':'synthetic-id','KOT_MICROSOFT_CLIENT_SECRET':'synthetic-secret','KOT_CALENDAR_ENCRYPTION_KEY':Fernet.generate_key().decode(),'MYROUTINE_ORIGIN':'https://kot.example','MYROUTINE_SECURE_COOKIE':'true'}.items():monkeypatch.setenv(key,value)
    cs.PENDING.clear();cs.PREVIEWS.clear()
    a=(datetime.now(timezone.utc)+timedelta(days=3)).replace(microsecond=0);b=a+timedelta(hours=1)
    remote={'id':'fixture-ms','@odata.etag':'W/"one"','type':'singleInstance','isOrganizer':True,'subject':'Reading','start':{'dateTime':a.replace(tzinfo=None).isoformat(),'timeZone':'UTC'},'end':{'dateTime':b.replace(tzinfo=None).isoformat(),'timeZone':'UTC'}}
    calls=[]
    def mock(url,method='GET',**kw):
        calls.append((url,method))
        if url==cs.PROVIDERS['outlook']['token']:
            assert kw['form']['code_verifier']
            return {'access_token':'synthetic-access','refresh_token':'synthetic-refresh','expires_in':3600}
        assert url.startswith(cs.PROVIDERS['outlook']['api']+'/me/calendars/')
        assert kw['token']=='synthetic-access'
        if method=='PATCH':
            assert kw['etag']==remote['@odata.etag']
            remote.update(kw['body']);remote['@odata.etag']='W/"two"'
        return dict(remote)
    monkeypatch.setattr(cs,'request_json',mock)
    r=p.post('/api/calendar/oauth/start',json={'provider':'outlook','name':'Fixture Outlook'});assert r.status_code==200,r.text
    q=parse_qs(urlsplit(r.json()['url']).query)
    assert 'offline_access' in q['scope'][0] and q['code_challenge_method']==['S256']
    r=p.post('/api/calendar/oauth/finish',json={'state':q['state'][0],'code':'synthetic-code'});assert r.status_code==200,r.text
    path='/api/calendar/connections/'+r.json()['id']
    choice={'child_id':uid,'calendar_id':'calendar-ms','direction':'pull','remote_id':'fixture-ms'}
    r=p.post(path+'/preview',json=choice);assert r.status_code==200,r.text
    r=p.post(path+'/apply',json={'ticket':r.json()['ticket']});assert r.status_code==200,r.text
    eid=r.json()['local_id']
    with db.tx(True) as c:
        e=cs.planner.Event.model_validate_json(c.execute('SELECT data FROM events WHERE id=?',(eid,)).fetchone()[0])
        cs.planner.save_event(c,e.model_copy(update={'title':'Reading edited'}),eid)
    r=p.post(path+'/preview',json={'child_id':uid,'calendar_id':'calendar-ms','direction':'push','local_id':eid});assert r.status_code==200,r.text
    r=p.post(path+'/apply',json={'ticket':r.json()['ticket']});assert r.status_code==200,r.text
    assert remote['subject']=='Reading edited' and any(method=='PATCH' for _,method in calls)
    assert p.post(path+'/preview',json={**choice,'calendar_id':'..'}).status_code==400

def test_native_browser_handoff(clients,monkeypatch):
    from fastapi.testclient import TestClient
    from kidontrack import app as module
    p=clients
    for key,value in {'KOT_GOOGLE_CLIENT_ID':'synthetic-id','KOT_GOOGLE_CLIENT_SECRET':'synthetic-secret','KOT_CALENDAR_ENCRYPTION_KEY':Fernet.generate_key().decode(),'MYROUTINE_ORIGIN':'https://kot.example','MYROUTINE_SECURE_COOKIE':'true'}.items():
        monkeypatch.setenv(key,value)
    cs.PENDING.clear();cs.PREVIEWS.clear()
    exchanges=[]
    def exchange(url,**kw):
        assert url==cs.PROVIDERS['google']['token']
        assert kw['form']['code']=='synthetic-code' and kw['form']['code_verifier']
        exchanges.append(url)
        return {'access_token':'synthetic-access','refresh_token':'synthetic-refresh','expires_in':3600}
    monkeypatch.setattr(cs,'request_json',exchange)
    r=p.post('/api/calendar/oauth/start',json={'provider':'google','name':'Native fixture','native':True})
    assert r.status_code==200,r.text
    state=r.json()['state']
    q=parse_qs(urlsplit(r.json()['url']).query)
    assert q['state']==[state] and q['code_challenge_method']==['S256']
    body={'state':state,'code':'synthetic-code'}
    complete={'state':state}
    assert p.post('/api/calendar/oauth/complete-native',json=complete).status_code==409
    with TestClient(module.app,headers={'X-MyRoutine':'1'}) as external:
        assert external.post('/api/calendar/oauth/finish',json=body).status_code==401
        assert external.post('/api/calendar/oauth/receive',json=body).status_code==200
        assert external.post('/api/calendar/oauth/receive',json=body).status_code==200
        assert external.post('/api/calendar/oauth/receive',json={**body,'code':'different-code'}).status_code==409
        assert external.post('/api/calendar/oauth/complete-native',json=complete).status_code==401
        assert external.post('/api/login',json={'username':'admin','password':'parent-secret-123'}).status_code==200
        assert external.post('/api/calendar/oauth/complete-native',json=complete).status_code==409
    assert p.post('/api/calendar/oauth/finish',json=body).status_code==409
    assert not exchanges
    assert p.post('/api/calendar/oauth/complete-native',json=complete).status_code==200
    assert len(exchanges)==1
    assert p.post('/api/calendar/oauth/complete-native',json=complete).status_code==409
    assert len(exchanges)==1
