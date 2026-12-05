"""Real loopback TCP and ASGI server; synthetic bytes and authorization only."""
import asyncio
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from starlette.applications import Starlette
from starlette.responses import Response
from starlette.routing import Route
from kidontrack.backup_export import AUTH_BYTES, ExportStore


def wait_for(condition, seconds=10):
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() >= deadline:
            pytest.fail('Timed out waiting for local server fixture')
        time.sleep(0.01)


@pytest.mark.parametrize('mode', ['revoked', 'disconnect'])
def test_uvicorn_stream_abort(tmp_path, mode):
    root = tmp_path / 'snapshot'
    store = ExportStore()
    payload = b'x' * (4 * AUTH_BYTES)
    allowed = threading.Event()
    allowed.set()
    release = threading.Event()

    def build():
        root.mkdir()
        path = root / 'backup.sqlite3'
        path.write_bytes(payload)
        return root, path

    async def download(_request):
        return store.response(build, 'KidOnTrack.sqlite3', authorize=allowed.is_set)

    async def revoke(_request):
        allowed.clear()
        release.set()
        return Response(status_code=204)

    core = Starlette(routes=[Route('/backup', download, methods=['POST']),
                             Route('/revoke', revoke, methods=['POST'])])

    async def app(scope, receive, send):
        first = True

        async def throttled(message):
            nonlocal first
            await send(message)
            if scope['path'] == '/backup' and first and message['type'] == 'http.response.body':
                first = False
                # The first chunk really reached TCP; suspend further sends
                # until the second HTTP client revokes or the peer disconnects.
                while not release.is_set():
                    await asyncio.sleep(0.01)

        await core(scope, receive, throttled)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        port = listener.getsockname()[1]
        config = uvicorn.Config(app, host='127.0.0.1', port=port, lifespan='off',
                                log_level='critical', access_log=False)
        server = uvicorn.Server(config)
        thread = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
        thread.start()
        try:
            wait_for(lambda: server.started)
            url = f'http://127.0.0.1:{port}'
            with httpx.Client(base_url=url, timeout=5, trust_env=False) as first, \
                    httpx.Client(base_url=url, timeout=5, trust_env=False) as second:
                with first.stream('POST', '/backup') as response:
                    assert response.status_code == 200
                    assert int(response.headers['content-length']) == len(payload)
                    chunks = response.iter_raw()
                    received = len(next(chunks))
                    assert 0 < received <= 64 * 1024
                    if mode == 'revoked':
                        assert second.post('/revoke').status_code == 204
                        with pytest.raises(httpx.RemoteProtocolError):
                            for chunk in chunks:
                                received += len(chunk)
                        assert received <= AUTH_BYTES
                    # Closing the response in disconnect mode must cancel the
                    # suspended stream, without relying on another send.
                wait_for(lambda: not root.exists())
                release.set()
                allowed.set()
                again = second.post('/backup')
                assert again.status_code == 200 and again.content == payload
                wait_for(lambda: not root.exists())
        finally:
            release.set()
            server.should_exit = True
            thread.join(10)
            assert not thread.is_alive()
