"""Compound RC1 acceptance: real API, SQLite, signed grants, cross-child isolation.

This is not a native renderer or physical acceptance test.
"""
from datetime import date, timedelta
from kidontrack import db, offline_structured
from test_app import clients, create_child, make_task
from test_offline_window import BASE, pair, window
from test_q2_offline_lifecycle import send


def request(p, method, path, body=None, status=200, **kw):
    r = p.request(method, path, json=body, **kw)
    assert r.status_code == status, (path, r.status_code, r.text)
    return r.json()


def test_reusable_model_transfer_event_overlay_and_signed_replay(clients, monkeypatch):
    p = clients
    today = date.fromisoformat(db.today())
    tomorrow = str(today + timedelta(days=1))
    kids = [create_child(p, name) for name in ('Alex', 'Casey')]
    homes, rules, events = {}, {}, {}
    parent = request(p, 'GET', '/api/me')['user']['id']
    for uid in kids:
        make_task(p, [uid], title='Private task '+str(uid))
        homes[uid] = [request(p, 'POST', '/api/planner/homes', {'child_id': uid, 'name': name})['id'] for name in ('Home A', 'Home B')]
        rules[uid] = [request(p, 'POST', '/api/planner/custody', {'child_id': uid, 'home_id': h, 'repeat': {'start': day}})['id']
                      for h, day in zip(homes[uid], (str(today), tomorrow))]
        events[uid] = request(p, 'POST', '/api/planner/series', {'child_id': uid, 'title': 'Shared trip', 'repeat': {'start': tomorrow},
                              'start_time': '18:00', 'end_time': '19:00', 'end_day_offset': 0, 'travel': 20})['id']
        request(p, 'PUT', '/api/family/event-options/'+str(events[uid]), {'driver_id': parent, 'driver_trip': 'shared-trip'})
    material = request(p, 'POST', '/api/family/structured-packing/materials', {'name': 'Bottle'})
    model = request(p, 'POST', '/api/family/structured-packing/models', {'name': 'Reusable trip', 'lines': [
        {'material_id': material['id'], 'material_revision': material['revision'], 'quantity': 2}]})
    for kind in ('transfer', 'event'):
        base = '/api/family/'+kind+'-checklists'
        body = {'model_id': model['id'], 'child_ids': kids}
        if kind == 'transfer':
            candidates = request(p, 'POST', base+'/candidates', body)['transfers']
            assert len(candidates) == 2
            assert {r['child_id'] for r in candidates} == set(kids)
            body['transfers'] = [r['key'] for r in candidates]
        else:
            body['event_ids'] = list(events.values())
        preview = request(p, 'POST', base+'/review', body)
        confirmed = request(p, 'POST', base+'/review', {**body, 'confirm': True, 'revision': preview['revision']})
        assert len(confirmed['ids']) == 2
    query = {'first': tomorrow, 'last': tomorrow, 'child_ids': ','.join(map(str, kids))}
    overlay = request(p, 'GET', '/api/family/agenda-overlay', params=query)
    assert {row['child_id'] for row in overlay} == set(kids)
    for row in overlay:
        e, = row['events']
        assert e['id'] == events[row['child_id']] and e['start_home']['home_id'] == homes[row['child_id']][1]
        assert e['driver_id'] == parent and e['driver_trip'] == 'shared-trip'
    with pair(p, kids[0], monkeypatch) as a, pair(p, kids[1], monkeypatch) as b:
        initial = [window(c) for c in (a, b)]
        for uid, w in zip(kids, initial):
            assert {t['title'] for t in w['tasks']} == {'Private task '+str(uid)}
            assert {r['kind'] for r in w['structured_checklists']} == {'event', 'transfer'}
            assert len(w['structured_checklists']) == 2
            assert all(r['lines'][0]['material_id'] == material['id'] and r['lines'][0]['quantity'] == 2 for r in w['structured_checklists'])
        rows = {r['kind']: r for r in initial[0]['structured_checklists']}
        parent_window = request(p, 'POST', BASE+'/parent-window')
        assert len(parent_window['structured_checklists']) == 4
        assert all('grant' not in line for r in parent_window['structured_checklists'] for line in r['lines'])
        ops = [{'id': 'compound-'+kind+'-operation', 'grant': row['lines'][0]['grant'], 'checked': True} for kind, row in rows.items()]
        assert send(b, *ops) == [{'id': op['id'], 'status': 'conflict'} for op in ops]
        assert send(a, *ops) == [{'id': op['id'], 'status': 'applied'} for op in ops]
        db.init()
        assert send(a, *ops) == [{'id': op['id'], 'status': 'applied'} for op in ops]
        for device, count in ((a, 4), (b, 0)):
            uid = request(device, 'GET', '/api/me')['user']['id']
            summary = request(device, 'GET', '/api/family/structured-packing-summary', params={'child_id': uid, 'day': tomorrow})
            group, = summary['groups']
            assert group['material_id'] == material['id'] and group['required'] == 4 and group['checked'] == count
            assert group['minimum_quantity'] == 2 and len(group['needs']) == 2
        request(b, 'GET', '/api/family/structured-packing-summary', params={'child_id': kids[0], 'day': tomorrow}, status=403)
        fresh = {r['kind']: r for r in window(a)['structured_checklists']}
        # A custody revision invalidates a transfer even if the labels/IDs
        # are the same; it must never be treated as a valid cached intention.
        request(p, 'DELETE', '/api/planner/custody/'+str(rules[kids[0]][1]))
        undo = {'id': 'compound-stale-transfer-undo', 'grant': fresh['transfer']['lines'][0]['grant'], 'checked': False}
        assert send(a, undo) == [{'id': undo['id'], 'status': 'conflict'}]
        with db.tx(snapshot=True) as c:
            for kind, row in rows.items():
                assert c.execute(f'SELECT COUNT(*) FROM {kind}_checklist_history WHERE checklist_id=?', (row['id'],)).fetchone()[0] == 1
            assert c.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
            assert not c.execute('PRAGMA foreign_key_check').fetchall()
        # The optional structured section must fail bounded, not evict the
        # essential task window or expose unbounded grants.
        monkeypatch.setattr(offline_structured, 'MAX_LINES', 1)
        limited = window(b)
        assert limited['structured_checklists_limited'] is True
        assert not limited.get('structured_checklists') and len(limited['tasks']) == 30
