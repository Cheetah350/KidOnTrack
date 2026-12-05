import asyncio
import hashlib
import sqlite3
import threading

import pytest
from starlette.requests import ClientDisconnect
from kidontrack.backup_export import AUTH_BYTES, BuildGate, ExportBusy, ExportRevoked, ExportStore


def scope(version, path='/backup'):
    return {'type': 'http', 'method': 'POST', 'path': path, 'root_path': '',
            'scheme': 'https', 'headers': [], 'query_string': b'',
            'asgi': {'version': '3.0', 'spec_version': version},
            'extensions': {'http.response.pathsend': {}}}


def receiver(disconnected=None):
    first = True

    async def receive():
        nonlocal first
        if first:
            first = False
            return {'type': 'http.request', 'body': b'', 'more_body': False}
        await (disconnected or asyncio.Event()).wait()
        return {'type': 'http.disconnect'}

    return receive


def invoke(response, send, version='2.4'):
    async def run():
        await response(scope(version), receiver(), send)
    asyncio.run(run())


@pytest.mark.parametrize('version', ['2.0', '2.4'])
def test_stream_large_sqlite_and_release(tmp_path, version):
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

    invoke(response, send, version)
    assert start['status'] == 200 and finished
    assert dict(start['headers'])[b'content-length'] == str(size).encode()
    assert received == size and digest.hexdigest() == expected
    assert not root.exists()
    again = store.response(build, 'KidOnTrack.sqlite3')
    invoke(again, send, version)
    assert not root.exists()


def fixture_build(root, size=7):
    def build():
        root.mkdir()
        path = root / 'backup.sqlite3'
        path.write_bytes(b'x' * size)
        return root, path
    return build


@pytest.mark.parametrize('version', ['2.0', '2.4'])
@pytest.mark.parametrize('point', ['headers', 'body', 'missing'])
def test_failed_send_cleans_and_releases(tmp_path, point, version):
    store = ExportStore()
    root = tmp_path / 'snapshot'
    build = fixture_build(root)
    response = store.response(build, 'KidOnTrack.sqlite3')
    if point == 'missing':
        (root / 'backup.sqlite3').unlink()

    async def send(message):
        if point == 'headers' or (point == 'body' and message['type'] == 'http.response.body'):
            raise OSError('synthetic disconnect')

    with pytest.raises((OSError, RuntimeError, ClientDisconnect)):
        invoke(response, send, version)
    assert not root.exists()
    def broken():
        raise OSError('synthetic build failure')
    with pytest.raises(OSError):
        store.response(broken, 'KidOnTrack.sqlite3')
    response = store.response(build, 'KidOnTrack.sqlite3')

    async def discard(message):
        pass

    invoke(response, discard, version)
    assert not root.exists()


def test_shared_build_gate():
    gate = BuildGate()

    def concurrent():
        with pytest.raises(ExportBusy):
            gate.run(lambda: pytest.fail('must not build'))
        return 'first'

    assert gate.run(concurrent) == 'first'
    with pytest.raises(RuntimeError):
        gate.run(lambda: (_ for _ in ()).throw(RuntimeError('build failed')))
    assert gate.run(lambda: 'next') == 'next'


def test_cancellation_after_headers(tmp_path):
    store = ExportStore()
    root = tmp_path / 'snapshot'
    build = fixture_build(root)
    response = store.response(build, 'KidOnTrack.sqlite3')

    async def send(message):
        if message['type'] == 'http.response.body':
            raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        invoke(response, send)
    assert not root.exists()
    invoke(store.response(build, 'KidOnTrack.sqlite3'), discard)
    assert not root.exists()


async def discard(_message):
    pass


def test_legacy_asgi_disconnect(tmp_path):
    store = ExportStore()
    root = tmp_path / 'snapshot'
    build = fixture_build(root, 3 * AUTH_BYTES)
    response = store.response(build, 'KidOnTrack.sqlite3')
    received = 0

    async def run():
        disconnected = asyncio.Event()
        async def send(message):
            nonlocal received
            if message['type'] == 'http.response.body':
                received += len(message['body'])
                disconnected.set()
                await asyncio.Event().wait()
        await response(scope('2.0'), receiver(disconnected), send)
    asyncio.run(run())
    assert 0 < received <= 64 * 1024
    assert not root.exists()
    invoke(store.response(build, 'KidOnTrack.sqlite3'), discard)
    assert not root.exists()


@pytest.mark.parametrize('version', ['2.0', '2.4'])
@pytest.mark.parametrize('point', ['success', 'headers', 'body'])
def test_middleware_stream_cleanup(tmp_path, point, version):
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

    async def send(message):
        nonlocal headers
        if message['type'] == 'http.response.start':
            headers = dict(message['headers'])
            if point == 'headers':
                raise OSError('synthetic middleware send failure')
        elif message['type'] == 'http.response.body':
            if point == 'body':
                raise OSError('synthetic middleware send failure')
            assert len(message['body']) <= 64 * 1024
            received.extend(message['body'])

    if point == 'success':
        invoke(app, send, version)
        assert received == payload and headers[b'x-fixture'] == b'1'
        assert int(headers[b'content-length']) == len(payload)
    else:
        with pytest.raises((OSError, ClientDisconnect)):
            invoke(app, send, version)
    assert not root.exists()
    invoke(store.response(build, 'KidOnTrack.sqlite3'), discard, version)
    assert not root.exists()


def test_middleware_cancel(tmp_path):
    from starlette.applications import Starlette
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.routing import Route
    store = ExportStore()
    root = tmp_path / 'snapshot'
    build = fixture_build(root, 3 * AUTH_BYTES)
    async def endpoint(_request):
        return store.response(build, 'KidOnTrack.sqlite3')
    async def middleware(request, call_next):
        return await call_next(request)
    app = Starlette(routes=[Route('/backup', endpoint, methods=['POST'])])
    app.add_middleware(BaseHTTPMiddleware, dispatch=middleware)
    async def send(message):
        if message['type'] == 'http.response.body':
            raise asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        invoke(app, send)
    assert not root.exists()
    invoke(store.response(build, 'KidOnTrack.sqlite3'), discard)
    assert not root.exists()


@pytest.mark.parametrize('version', ['2.0', '2.4'])
def test_revocation_during_stream(tmp_path, version):
    store = ExportStore()
    root = tmp_path / 'snapshot'
    build = fixture_build(root, 4 * AUTH_BYTES)
    allowed = threading.Event()
    allowed.set()
    received = 0
    finished = False

    async def send(message):
        nonlocal received, finished
        if message['type'] == 'http.response.body':
            received += len(message['body'])
            allowed.clear()
            finished = not message.get('more_body', False)

    with pytest.raises(ExportRevoked):
        invoke(store.response(build, 'KidOnTrack.sqlite3', authorize=allowed.is_set), send, version)
    assert 0 < received <= AUTH_BYTES and not finished
    assert not root.exists()
    messages = []
    async def record(message):
        messages.append(message)
    invoke(store.response(build, 'KidOnTrack.sqlite3', authorize=allowed.is_set), record, version)
    assert messages[0]['status'] == 401
    assert all(b'x' * 64 not in m.get('body', b'') for m in messages)
    assert not root.exists()
    invoke(store.response(build, 'KidOnTrack.sqlite3'), discard, version)
    assert not root.exists()
