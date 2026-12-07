"""Synthetic parent qualification helpers; no credentials or family data in receipts."""
from contextlib import contextmanager

from android_q2_associated import server, trace_offline

# Only authentication, delivery and acknowledgement are allowed during this
# read-only campaign. Count attempts, not just successful database changes.
ALLOWED = {('POST', '/api/pairing/self'), ('POST', '/api/pairing'),
           ('POST', '/api/pairing/redeem'), ('POST', '/api/logout'),
           ('POST', '/api/offline/v1/parent-window'), ('POST', '/api/offline/v1/window'),
           ('POST', '/api/offline/v1/ack')}


@contextmanager
def parent_online(family, unexpected):
    app = trace_offline(family.app)

    async def observe(scope, receive, send):
        if scope['type'] == 'http' and scope['path'].startswith('/api/'):
            if scope['method'] not in ('GET', 'HEAD', 'OPTIONS') and (scope['method'], scope['path']) not in ALLOWED:
                unexpected.append(True)  # no request path, payload, or credential in logs
        await app(scope, receive, send)

    with server(observe, family.port, family.identity):
        yield
    family.offline()
    assert not unexpected, 'Unexpected administrative or replay request during read-only lifecycle'


def parent_invite(family):
    uid = family.api('GET', '/api/me')['user']['id']
    invite = family.api('POST', '/api/pairing/self', {'password': family.password})
    assert invite['url'] == family.origin + '/#pair=' + invite['token']
    return {'origin': family.origin, 'token': invite['token'], 'uid': uid, 'occurrence': family.oid}


def switch_invite(family):
    users = family.api('GET', '/api/users')
    others = [u['id'] for u in users if u['role'] == 'child' and u['id'] != family.uid]
    assert len(others) == 1
    uid = others[0]
    items = family.api('GET', f'/api/occurrences?user_id={uid}')['items']
    assert len(items) == 1 and items[0]['title'] == 'Other private routine'
    invite = family.api('POST', '/api/pairing', {'user_id': uid})
    assert invite['url'] == family.origin + '/#pair=' + invite['token']
    return {'switch_uid': uid, 'switch_token': invite['token'], 'switch_occurrence': items[0]['id']}


def acknowledged(family, uid):
    rows = [d for d in family.api('GET', '/api/devices') if d['user_id'] == uid and d['paired']]
    assert len(rows) == 1 and rows[0]['synced_at'], 'No committed offline delivery acknowledged'
    return rows[0]['device_id']


def administrative_state(family):
    # Compare values, not counts; no data is printed in public CI.
    with family.db.tx() as c:
        return tuple(tuple(tuple(row) for row in c.execute(query)) for query in (
            'SELECT * FROM routines ORDER BY id', 'SELECT * FROM tasks ORDER BY id',
            'SELECT * FROM sync_ops ORDER BY user_id,op_id'))
