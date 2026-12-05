"""Bounded snapshot construction and revocable disk-backed HTTP exports."""
import shutil
import stat
import threading
import time
from urllib.parse import quote

import anyio
from starlette.responses import JSONResponse, StreamingResponse

CHUNK_SIZE = 64 * 1024
AUTH_BYTES = 1024 * 1024
AUTH_SECONDS = 1.0


class ExportBusy(Exception):
    pass


class ExportRevoked(RuntimeError):
    """The HTTP headers may already be sent: abort, never finish the body."""


class BuildGate:
    """One SQLite copy/sanitize/VACUUM across all backup transports."""
    def __init__(self):
        self._slot = threading.BoundedSemaphore(1)

    def run(self, build):
        if not self._slot.acquire(blocking=False):
            raise ExportBusy()
        try:
            return build()
        finally:
            self._slot.release()


class ExportStore:
    def __init__(self):
        self._slot = threading.BoundedSemaphore(1)

    def response(self, build, filename, *, authorize=None):
        if not self._slot.acquire(blocking=False):
            raise ExportBusy()
        directory = None
        try:
            directory, path = build()
            return OwnedBackupResponse(path, filename, directory, self._slot, authorize)
        except BaseException:
            try:
                if directory is not None:
                    shutil.rmtree(directory)
            finally:
                self._slot.release()
            raise


class OwnedBackupResponse(StreamingResponse):
    """Own the snapshot through the final send, including disconnects.

    No pathsend or range handoff. Recheck the live authorization before the
    headers and first chunk, then at most 1 MiB or 1 second between checks
    while delivering data. Bytes already handed to ASGI cannot be recalled.
    """
    def __init__(self, path, filename, directory, slot, authorize=None):
        self._path = path
        self._directory = directory
        self._slot = slot
        self._authorize = authorize
        self._size = 0
        super().__init__(self._chunks(), media_type='application/octet-stream', headers={
            'Cache-Control': 'no-store', 'Accept-Ranges': 'none',
            'Content-Disposition': "attachment; filename*=UTF-8''" + quote(filename, safe=''),
        })

    async def _allowed(self):
        return self._authorize is None or await anyio.to_thread.run_sync(self._authorize)

    async def _chunks(self):
        sent = checked = 0
        last_check = None
        file = await anyio.open_file(self._path, 'rb')
        try:
            while sent < self._size:
                chunk = await file.read(min(CHUNK_SIZE, self._size - sent))
                if not chunk:
                    raise RuntimeError('Incomplete backup snapshot')
                now = time.monotonic()
                if (last_check is None or sent - checked + len(chunk) > AUTH_BYTES or
                        now - last_check >= AUTH_SECONDS or sent + len(chunk) == self._size):
                    if not await self._allowed():
                        raise ExportRevoked('Backup authorization withdrawn')
                    checked, last_check = sent, time.monotonic()
                sent += len(chunk)
                yield chunk
            if await file.read(1):
                raise RuntimeError('Backup snapshot size changed')
        finally:
            with anyio.CancelScope(shield=True):
                await file.aclose()

    async def __call__(self, scope, receive, send):
        try:
            if not await self._allowed():
                await JSONResponse({'detail': 'Session expirée'}, status_code=401,
                                   headers={'Cache-Control': 'no-store'})(scope, receive, send)
                return
            info = await anyio.to_thread.run_sync(self._path.stat)
            if not stat.S_ISREG(info.st_mode) or info.st_size <= 0:
                raise RuntimeError('Invalid backup snapshot')
            self._size = info.st_size
            self.headers['Content-Length'] = str(self._size)
            await super().__call__(scope, receive, send)
        finally:
            try:
                with anyio.CancelScope(shield=True):
                    await self.body_iterator.aclose()
            finally:
                try:
                    shutil.rmtree(self._directory)
                finally:
                    self._slot.release()
