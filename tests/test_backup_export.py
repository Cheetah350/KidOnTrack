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


def test_shared_build_gate():
    from kidontrack.backup_export import BuildGate
    gate = BuildGate()

    def concurrent():
        with pytest.raises(ExportBusy):
            gate.run(lambda: pytest.fail('must not build'))
        return 'first'

    assert gate.run(concurrent) == 'first'
    with pytest.raises(RuntimeError):
        gate.run(lambda: (_ for _ in ()).throw(RuntimeError('build failed')))
    assert gate.run(lambda: 'next') == 'next'


@pytest.mark.parametrize('point', ['success', 'headers', 'body', 'cancel'])
def test_middleware_stream_cleanup(tmp_path, point):
    from starlette.applications import Starlette
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.routing import Route

    store = ExportStore()
    root = tmp_path / 'snapshot'
    payload = b'fixture' * 32768

    def build():
        root.mkdir()
        path = root / 'backup.sqlite3'
        path.write_bytes(payload)
        return root, path

    async def endpoint(_request):
        return store.response(build, 'KidOnTrack.sqlite3')

    async def middleware(request, call_next):
        response = await call_next(request)
        response.headers['X-Fixture'] = '1'
        return response

    app = Starlette(routes=[Route('/backup', endpoint, methods=['POST'])])
    app.add_middleware(BaseHTTPMiddleware, dispatch=middleware)
    received = bytearray()
    headers = None

    async def invoke():
        first = True

        async def receive():
            nonlocal first
            if first:
                first = False
                return {'type': 'http.request', 'body': b'', 'more_body': False}
            await asyncio.Event().wait()

        async def send(message):
            nonlocal headers
            if message['type'] == 'http.response.start':
                headers = dict(message['headers'])
                if point == 'headers':
                    raise OSError('synthetic middleware send failure')
            elif message['type'] == 'http.response.body':
                if point == 'body':
                    raise OSError('synthetic middleware send failure')
                if point == 'cancel':
                    raise asyncio.CancelledError()
                assert len(message['body']) <= 64 * 1024
                received.extend(message['body'])

        scope = {'type': 'http', 'method': 'POST', 'path': '/backup', 'root_path': '',
                 'scheme': 'https', 'headers': [], 'query_string': b'',
                 'asgi': {'version': '3.0', 'spec_version': '2.4'},
                 'extensions': {'http.response.pathsend': {}}}
        await app(scope, receive, send)

    if point == 'success':
        asyncio.run(invoke())
        assert received == payload and headers[b'x-fixture'] == b'1'
        assert int(headers[b'content-length']) == len(payload)
    elif point == 'cancel':
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(invoke())
    else:
        with pytest.raises(OSError, match='synthetic middleware send failure'):
            asyncio.run(invoke())
    assert not root.exists()
    # The next export must not be stranded by middleware cancellation.
    response = store.response(build, 'KidOnTrack.sqlite3')

    async def discard(_message):
        pass

    asyncio.run(response({'type': 'http', 'method': 'POST', 'headers': []}, None, discard))
    assert not root.exists()
