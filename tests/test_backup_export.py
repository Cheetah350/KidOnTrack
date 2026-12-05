import asyncio
import hashlib
from pathlib import Path
import sqlite3

import pytest
from kidontrack.backup_export import ExportBusy, ExportStore


def test_stream_large_sqlite_and_release(tmp_path):
    store = ExportStore()
    root = tmp_path / 'snapshot'
    expected = None
    size = 0

    def build():
        nonlocal expected, size
        root.mkdir()
        path = root / 'backup.sqlite3'
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE synthetic (payload BLOB)')
            # A real database larger than the previous 64 MiB ceiling.
            for _ in range(66):
                db.execute('INSERT INTO synthetic VALUES (zeroblob(1048576))')
        size = path.stat().st_size
        assert size > 64 * 1024 * 1024
        with path.open('rb') as f:
            expected = hashlib.file_digest(f, 'sha256').hexdigest()
        return root, path

    response = store.response(build, 'KidOnTrack.sqlite3')
    with pytest.raises(ExportBusy):
        store.response(lambda: pytest.fail('must not build'), 'other.sqlite3')
    digest = hashlib.sha256()
    received = 0
    start = None
    finished = False

    async def send(message):
        nonlocal received, start, finished
        if message['type'] == 'http.response.start':
            start = message
            return
        assert message['type'] == 'http.response.body'
        raw = message['body']
        assert len(raw) <= 64 * 1024
        digest.update(raw)
        received += len(raw)
        finished = not message.get('more_body', False)

    asyncio.run(response({'type': 'http', 'method': 'POST', 'headers': [],
                          'extensions': {'http.response.pathsend': {}}}, None, send))
    assert start['status'] == 200 and finished
    assert dict(start['headers'])[b'content-length'] == str(size).encode()
    assert received == size and digest.hexdigest() == expected
    assert not root.exists()
    again = store.response(build, 'KidOnTrack.sqlite3')
    asyncio.run(again({'type': 'http', 'method': 'POST', 'headers': []}, None, send))
    assert not root.exists()


@pytest.mark.parametrize('point', ['headers', 'body', 'cancel', 'missing'])
def test_failed_send_cleans_and_releases(tmp_path, point):
    store = ExportStore()
    root = tmp_path / 'snapshot'

    def build():
        root.mkdir()
        path = root / 'backup.sqlite3'
        path.write_bytes(b'fixture')
        return root, path

    response = store.response(build, 'KidOnTrack.sqlite3')
    if point == 'missing':
        (root / 'backup.sqlite3').unlink()

    async def send(message):
        if point == 'cancel':
            raise asyncio.CancelledError()
        if point == 'headers' or (point == 'body' and message['type'] == 'http.response.body'):
            raise OSError('synthetic disconnect')

    with pytest.raises((OSError, RuntimeError, asyncio.CancelledError)):
        asyncio.run(response({'type': 'http', 'method': 'POST', 'headers': []}, None, send))
    assert not root.exists()
    # A failed build also releases the single slot.
    def broken():
        raise OSError('synthetic build failure')
    with pytest.raises(OSError):
        store.response(broken, 'KidOnTrack.sqlite3')
    response = store.response(build, 'KidOnTrack.sqlite3')

    async def discard(message):
        pass

    asyncio.run(response({'type': 'http', 'method': 'POST', 'headers': []}, None, discard))
    assert not root.exists()
