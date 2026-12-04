"""Per-session synchronization requests and receipts, not an administrative replay queue."""
import secrets
import re
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from . import db

# A distinct endpoint is mandatory: a downgraded server must not consume
# operations it cannot interpret as terminal conflicts.
REPLAY_CONTRACT = 'safe-v1'


def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS device_sync(
        token_hash TEXT PRIMARY KEY REFERENCES sessions(token_hash) ON DELETE CASCADE,
        requested TEXT, requested_at TEXT, acknowledged TEXT, synced_at TEXT,
        delivered TEXT, delivery_nonce TEXT, delivered_at TEXT)""")


def session(c, request, u, cookie):
    raw = request.cookies.get(cookie, '')
    if not raw or len(raw)>128 or u.get('scoped'):
        raise HTTPException(403, 'Device unavailable')
    row = c.execute("""SELECT s.* FROM sessions s JOIN users u ON u.id=s.user_id
        WHERE token_hash=? AND user_id=? AND expires_at>? AND u.active=1
        AND NOT EXISTS(SELECT 1 FROM scoped_parents p WHERE p.parent_id=u.id)""",
        (db.digest(raw), u['id'], db.now())).fetchone()
    if not row:
        raise HTTPException(401, 'Session expired')
    return row


def deliver(c, token):
    row = c.execute('SELECT requested FROM device_sync WHERE token_hash=?',(token,)).fetchone()
    requested = row['requested'] if row else None
    nonce = secrets.token_urlsafe(24)
    c.execute("""INSERT INTO device_sync(token_hash, delivered, delivery_nonce, delivered_at)
        VALUES(?,?,?,?) ON CONFLICT(token_hash) DO UPDATE SET delivered=excluded.delivered,
        delivery_nonce=excluded.delivery_nonce, delivered_at=excluded.delivered_at""",
        (token,requested,nonce,db.now()))
    return {'request_id':requested,'delivery_nonce':nonce}


def invalidate(c,exclude_session=None):
    """Flag clients inside the mutation transaction; never mark an acknowledgement."""
    c.execute("""INSERT INTO device_sync(token_hash,requested,requested_at)
        SELECT s.token_hash,?,? FROM sessions s JOIN users u ON u.id=s.user_id
        WHERE s.expires_at>? AND u.active=1 AND (? IS NULL OR s.token_hash<>?) AND
        ((u.role='child' AND s.paired=1) OR
         (u.role='parent' AND NOT EXISTS(SELECT 1 FROM scoped_parents p WHERE p.parent_id=u.id)))
        ON CONFLICT(token_hash) DO UPDATE SET requested=excluded.requested,requested_at=excluded.requested_at""",
        (secrets.token_urlsafe(24),db.now(),db.now(),exclude_session,exclude_session))


def invalidate_family():
    """Flag active clients after a committed online mutation."""
    with db.tx(True) as c:
        invalidate(c)


def child_change(method,path,*,read_only=False):
    # Only existing online child actions that affect a stored window. Never
    # classify window delivery, acknowledgement or safe replay a second time.
    if read_only:
        return False
    if method=='POST':
        return path=='/api/personal' or bool(re.fullmatch(r'/api/rewards/[1-9][0-9]*/request',path))
    if method=='PUT':
        return path in ('/api/family/options','/api/preferences') or bool(re.fullmatch(
            r'/api/(?:occurrences/[1-9][0-9]*|planner/packing/[1-9][0-9]*|family/steps/[1-9][0-9]*|reminders/ready/[1-9][0-9]*|family/(?:event|transfer)-checklists/[1-9][0-9]*/check)',path))
    return False


def administrative_change(method,path,*,read_only=False):
    # Only the successful route handler can set this flag, never request input.
    if read_only or method not in ('POST','PUT','PATCH','DELETE'):
        return False
    if method=='POST' and re.fullmatch(r'/api/calendar/connections/[^/]+/apply',path):
        return True
    return path.startswith(('/api/users','/api/routines','/api/tasks','/api/planner/',
        '/api/family/','/api/rewards','/api/calendar-sync/','/api/weather/','/api/integrations/',
        '/api/occurrences/','/api/personal','/api/reminders/ready/')) \
        and not path.startswith(('/api/family/options','/api/family/offline/','/api/family/import/preview'))


class Ack(BaseModel):
    delivery_nonce: str = Field(pattern=r'^[A-Za-z0-9_-]{32}$')
    request_id: str | None = Field(default=None, pattern=r'^[A-Za-z0-9_-]{32}$')


def router(actor, parent, cookie):
    r = APIRouter(prefix='/api/offline/v1')

    @r.get('/status')
    def status(request:Request,u=Depends(actor)):
        with db.tx() as c:
            s=session(c,request,u,cookie)
            row=c.execute('SELECT requested,acknowledged,synced_at FROM device_sync WHERE token_hash=?',
                          (s['token_hash'],)).fetchone()
            return {'replay_contract':REPLAY_CONTRACT,
                    'request_id':row['requested'] if row and row['requested']!=row['acknowledged'] else None,
                    'synced_at':row['synced_at'] if row else None}

    @r.post('/ack')
    def ack(body:Ack,request:Request,u=Depends(actor)):
        with db.tx(True) as c:
            s=session(c,request,u,cookie)
            row=c.execute('SELECT * FROM device_sync WHERE token_hash=?',(s['token_hash'],)).fetchone()
            if not row or row['delivery_nonce']!=body.delivery_nonce or row['delivered']!=body.request_id:
                raise HTTPException(409,'Sync delivery superseded')
            if row['requested']==body.request_id:
                c.execute('UPDATE device_sync SET acknowledged=?,synced_at=? WHERE token_hash=?',
                          (body.request_id,db.now(),s['token_hash']))
            else:
                # A newer request remains pending. Do not acknowledge it using an older snapshot.
                c.execute('UPDATE device_sync SET synced_at=? WHERE token_hash=?',(db.now(),s['token_hash']))
            return {'ok':True}

    @r.post('/request')
    def request_sync(u=Depends(parent)):
        with db.tx(True) as c:
            rows=c.execute("""SELECT s.token_hash FROM sessions s JOIN users u ON u.id=s.user_id
                WHERE s.expires_at>? AND u.active=1 AND
                ((u.role='child' AND s.paired=1) OR u.id=?) LIMIT 101""",(db.now(),u['id'])).fetchall()
            if len(rows)>100:
                raise HTTPException(413,'Too many devices')
            for row in rows:
                c.execute("""INSERT INTO device_sync(token_hash,requested,requested_at) VALUES(?,?,?)
                    ON CONFLICT(token_hash) DO UPDATE SET requested=excluded.requested,requested_at=excluded.requested_at""",
                    (row['token_hash'],secrets.token_urlsafe(24),db.now()))
            return {'requested':len(rows)}

    return r
