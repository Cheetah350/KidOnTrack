"""Cross-check online and offline checklist projections against SQLite and replay."""
from datetime import date, timedelta
from kidontrack import db
from test_app import clients, create_child, make_task, items
from test_offline_window import pair, window
from test_h02_contention import trace_refresh


def test_steps_only_today_pending_child_and_same_revision(clients, monkeypatch):
    parent = clients
    uid = create_child(parent, 'Alex')
    other = create_child(parent, 'Casey')
    tid, _ = make_task(parent, [uid, other], title='Shared', mode='shared')
    private, _ = make_task(parent, [other], title='Private')
    make_task(parent, [uid], title='Next')
    for task, steps in [(tid, ['Water', 'Bag']), (private, ['Other'])]:
        assert parent.put(f'/api/family/task-options/{task}', json={'steps': steps}).status_code == 200
    actor = pair(parent, uid, monkeypatch)
    assert all('steps' not in row for row in items(parent))
    oid = next(row for row in items(actor) if row['task_id'] == tid)['id']
    assert actor.put(f'/api/family/steps/{oid}', json={'step': 'Bag', 'done': True}).status_code == 200
    online = items(actor, user_id=other)
    assert {row['title'] for row in online} == {'Shared', 'Next'}
    shared = next(row for row in online if row['id'] == oid)
    assert shared['steps'] == [{'step': 'Water', 'done': False}, {'step': 'Bag', 'done': True}]
    assert next(row for row in online if row['id'] != oid)['steps'] == []
    offline = next(row for row in window(actor)['tasks'] if row['id'] == oid)
    assert shared['steps'] == offline['steps'] == actor.get(f'/api/family/steps/{oid}').json()
    with db.tx() as c:
        occurrence = c.execute('SELECT * FROM occurrences WHERE id=?', (oid,)).fetchone()
        assert shared['revision'] == offline['revision'] == db.occurrence_revision(c, occurrence)
    assert not offline['grant'] and offline['checklist_grant']
    assert actor.put(f'/api/family/steps/{oid}', json={'step': 'Water', 'done': True}).status_code == 200
    assert actor.put(f'/api/occurrences/{oid}', json={'completed': True}).status_code == 200
    assert 'steps' not in next(row for row in items(actor) if row['id'] == oid)
    today = db.today()
    monkeypatch.setattr(db, 'today', lambda: str(date.fromisoformat(today) + timedelta(days=1)))
    assert all('steps' not in row for row in items(actor, day=today))


def test_single_task_edit_only_refreshes_its_occurrences(clients, monkeypatch):
    parent = clients
    uid = create_child(parent, 'Alex')
    tid, form = make_task(parent, [uid])
    make_task(parent, [uid], title='Independent')
    with db.tx(True) as c:
        days = [str(date.fromisoformat(db.today()) + timedelta(days=i)) for i in range(3)]
        for day in days:
            db.sync_day(c, day)
    calls = trace_refresh(monkeypatch)
    assert parent.put(f'/api/tasks/{tid}', json={**form, 'title': 'New'}).status_code == 200
    assert calls == [(day, tid) for day in days]
    with db.tx() as c:
        assert [x[0] for x in c.execute('SELECT title FROM occurrences WHERE task_id=?', (tid,))] == ['New'] * 3
    calls.clear()
    assert parent.delete(f'/api/tasks/{tid}').status_code == 200
    assert calls == [(day, tid) for day in days]
    assert [row['title'] for row in items(parent)] == ['Independent']


def test_task_list_and_window_read_in_batches(clients, monkeypatch):
    parent = clients
    uid = create_child(parent, 'Alex')
    for i in range(6):
        make_task(parent, [uid], title=f'Task {i}')
    device = pair(parent, uid, monkeypatch)
    assert len(window(device)['tasks']) == 180
    statements = []
    original = db.connect
    def connect(path=None):
        c = original(path)
        c.set_trace_callback(statements.append)
        return c
    monkeypatch.setattr(db, 'connect', connect)
    assert all(t['user_ids'] == [uid] for t in parent.get('/api/tasks').json())
    assert sum('FROM assignments' in sql for sql in statements) == 1
    statements.clear()
    rows = window(device)['tasks']
    assert len(rows) == 180 and all(row['grant'] for row in rows)
    assert 1 <= sum('FROM task_steps' in sql for sql in statements) <= 2
    assert 1 <= sum('FROM occurrence_users' in sql for sql in statements) <= 2


def test_readiness_memo_is_limited_to_one_snapshot(clients, monkeypatch):
    from kidontrack import custody_history
    parent = clients
    uid = create_child(parent, 'Alex')
    series = parent.post('/api/planner/series', json={
        'child_id': uid, 'kind': 'school', 'title': 'School',
        'repeat': {'start': db.today(), 'frequency': 'daily'},
        'start_time': '09:00', 'end_time': '15:00'})
    assert series.status_code == 200
    actor = pair(parent, uid, monkeypatch)
    calls = []
    original = custody_history.readiness_revision

    def counted(c, eid):
        calls.append(eid)
        return original(c, eid)

    monkeypatch.setattr(custody_history, 'readiness_revision', counted)
    for n in (1, 2):
        events = window(actor)['events']
        assert len(events) == 30 and all(len(e['readiness']) == 2 for e in events)
        assert calls == [series.json()['id']] * n


def test_history_index_survives_reopen_without_changing_records(clients):
    uid = create_child(clients, 'Alex')
    with db.tx(True) as c:
        c.executemany("""INSERT INTO history_log(entity,entity_id,child_id,changed,data,action)
            VALUES('event',?,?,?,'{}','update')""", ((i, uid, db.now()) for i in range(310)))
        c.execute('DROP INDEX idx_history_child_id')
    db.init()
    with db.tx() as c:
        plan = list(c.execute('EXPLAIN QUERY PLAN SELECT * FROM history_log WHERE child_id=? ORDER BY id DESC LIMIT 300',
                              (uid,)))
        assert any('idx_history_child_id' in row[3] for row in plan)
        assert not any('TEMP B-TREE' in row[3] for row in plan)
    response = clients.get('/api/family/history', params={'child_id': uid})
    assert [row['entity_id'] for row in response.json()] == list(range(309, 9, -1))
