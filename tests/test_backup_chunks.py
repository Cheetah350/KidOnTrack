import tempfile
import threading

import pytest
from kidontrack import backup_chunks as bc


def make_file(data):
    f = tempfile.TemporaryFile()
    f.write(data)
    return f


def expect(status, fn):
    with pytest.raises(bc.BackupError) as err:
        fn()
    assert err.value.status == status


def test_large_exact_snapshot_and_session_binding():
    store = bc.BackupChunks()
    data = bytes(range(256)) * (17 * bc.CHUNK_SIZE // 256) + b'end'
    f = make_file(data)
    ticket = store.start(1, 'session-a', lambda: f)['ticket']
    expect(404, lambda: store.read(2, 'session-a', ticket, 0))
    expect(404, lambda: store.read(1, 'session-b', ticket, 0))
    expect(404, lambda: store.finish(1, 'session-b', ticket))
    for offset in (-1, 1, len(data), 18 * bc.CHUNK_SIZE):
        expect(416, lambda: store.read(1, 'session-a', ticket, offset))
    assert b''.join(store.read(1, 'session-a', ticket, off) for off in range(0, len(data), bc.CHUNK_SIZE)) == data
    store.finish(1, 'session-a', ticket)
    assert f.closed
    expect(404, lambda: store.read(1, 'session-a', ticket, 0))


def test_expiration_and_size_bounds():
    now = [0]
    store = bc.BackupChunks(clock=lambda: now[0])
    f = make_file(b'x')
    ticket = store.start(1, 'session-a', lambda: f)['ticket']
    now[0] += bc.TTL
    expect(404, lambda: store.read(1, 'session-a', ticket, 0))
    assert f.closed
    for n in (0, bc.MAX_SIZE + 1):
        f = tempfile.TemporaryFile()
        f.truncate(n)
        expect(413, lambda: store.start(1, 'session-a', lambda: f))
        assert f.closed


def test_concurrent_reservations_and_failure_release():
    store = bc.BackupChunks()
    entered = threading.Event()
    proceed = threading.Event()
    result = []
    def build():
        entered.set()
        assert proceed.wait(3)
        return make_file(b'first')
    t = threading.Thread(target=lambda: result.append(store.start(1, 'a', build)))
    t.start()
    assert entered.wait(3)
    second = store.start(2, 'b', lambda: make_file(b'second'))
    expect(429, lambda: store.start(3, 'c', lambda: pytest.fail('must not build')))
    proceed.set()
    t.join(3)
    assert not t.is_alive() and len(result) == 1
    store.finish(1, 'a', result[0]['ticket'])
    store.finish(2, 'b', second['ticket'])
    def fail():
        raise OSError('synthetic')
    with pytest.raises(OSError):
        store.start(1, 'a', fail)
    last = store.start(1, 'a', lambda: make_file(b'ok'))
    store.finish(1, 'a', last['ticket'])
