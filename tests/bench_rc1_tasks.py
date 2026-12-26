"""Opt-in synthetic benchmark. Run python -m pytest -qs tests/bench_rc1_tasks.py."""
from datetime import date, timedelta
from statistics import median
from time import perf_counter, process_time

import pytest

from kidontrack import db
from test_app import clients, create_child, make_task
from test_offline_window import pair, window


@pytest.mark.parametrize('size', [1, 2, 5, 10])
def test_synthetic_family(clients, monkeypatch, size):
    parent = clients
    first = date.fromisoformat(db.today())
    ids = [create_child(parent, f'Fixture{i}') for i in range(size)]
    for uid in ids:
        for i in range(8):
            tid, task = make_task(parent, [uid], title=f'Task {i}')
        res = parent.post('/api/planner/series', json={
            'child_id': uid, 'kind': 'school', 'title': 'School',
            'repeat': {'start': str(first), 'frequency': 'weekly', 'weekdays': [0,1,2,3,4]},
            'start_time': '09:00', 'end_time': '15:00'})
        assert res.status_code == 200
    # Group records by child to include a long tail after the target history.
    with db.tx(True) as c:
        for uid in ids:
            c.executemany("""INSERT INTO history_log(entity,entity_id,child_id,changed,data,action)
                VALUES('event',?,?,?,'{}','update')""",
                ((uid, uid, str(first-timedelta(days=i//10))+'T08:00:00Z') for i in reversed(range(10950))))
        print('plan', [r[3] for r in c.execute(
            'EXPLAIN QUERY PLAN SELECT * FROM history_log WHERE child_id=? ORDER BY id DESC LIMIT 300',
            (ids[0],))])
    device = pair(parent, ids[0], monkeypatch)
    start, cpu = perf_counter(), process_time()
    assert len(window(device)['tasks']) == 240
    print(size, 'cold window ms', round((perf_counter()-start)*1000, 2), 'cpu', round((process_time()-cpu)*1000, 2))
    original = db.connect
    count = 0

    def trace(_):
        nonlocal count
        count += 1

    def connect(path=None):
        c = original(path)
        c.set_trace_callback(trace)
        return c

    monkeypatch.setattr(db, 'connect', connect)
    for name, run in [
        ('edit', lambda n: parent.put(f'/api/tasks/{tid}', json={**task, 'title': f'Updated {n}'})),
        ('tasks', lambda n: parent.get('/api/tasks')),
        ('history', lambda n: parent.get('/api/family/history', params={'child_id': ids[0]})),
        ('agenda', lambda n: parent.get('/api/family/agenda', params={'first': str(first), 'last': str(first+timedelta(days=89))})),
        ('window', lambda n: device.post('/api/offline/v1/window')),
    ]:
        times, counts, cpus = [], [], []
        for n in range(5):
            count = 0
            start, cpu = perf_counter(), process_time()
            result = run(n)
            times.append((perf_counter()-start)*1000)
            cpus.append((process_time()-cpu)*1000)
            counts.append(count)
            assert result.status_code == 200
            if name == 'history':
                assert len(result.json()) == 300 and {x['child_id'] for x in result.json()} == {ids[0]}
            if name == 'agenda':
                assert len(result.json()) == size and all(len(x['events']) >= 64 for x in result.json())
            if name == 'window':
                assert len(result.json()['tasks']) == 240
        print(size, name, 'median ms', round(median(times), 2), 'cpu', round(median(cpus), 2), 'statements', median(counts))
    with db.tx() as c:
        assert c.execute('SELECT COUNT(*) FROM occurrences WHERE task_id=? AND title=?', (tid, 'Updated 4')).fetchone()[0] == 30
        assert c.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
