"""Bounded snapshot construction and disk-backed HTTP backup exports."""
import shutil
import threading

from starlette.responses import FileResponse


class ExportBusy(Exception):
    pass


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

    def response(self, build, filename):
        if not self._slot.acquire(blocking=False):
            raise ExportBusy()
        directory = None
        try:
            directory, path = build()
            return OwnedBackupResponse(path, filename, directory, self._slot)
        except BaseException:
            try:
                if directory is not None:
                    shutil.rmtree(directory)
            finally:
                self._slot.release()
            raise


class OwnedBackupResponse(FileResponse):
    """The snapshot belongs to the ASGI response, even on a failed send.

    No pathsend handoff: the bytes must have been read before deleting the file.
    Only the usual FileResponse chunk buffer is in memory. Cleanup is synchronous
    and cancellation-safe; the private directory contains only SQLite files.
    """
    def __init__(self, path, filename, directory, slot):
        super().__init__(path, filename=filename, media_type='application/octet-stream',
                         headers={'Cache-Control': 'no-store', 'Accept-Ranges': 'none'})
        self._directory = directory
        self._slot = slot

    async def __call__(self, scope, receive, send):
        try:
            extensions = dict(scope.get('extensions', {}))
            extensions.pop('http.response.pathsend', None)
            await super().__call__({**scope, 'extensions': extensions}, receive, send)
        finally:
            try:
                shutil.rmtree(self._directory)
            finally:
                self._slot.release()
