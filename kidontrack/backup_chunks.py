"""Short-lived, session-bound immutable backup snapshots for native transport.

Files are anonymous temporary files (no persistent ticket or backup path).
Each bridge response stays well below the existing 16 MiB response limit.
"""
import hmac
import secrets
import threading
import time
from dataclasses import dataclass
from typing import BinaryIO

CHUNK_SIZE = 1024 * 1024
MAX_SIZE = 64 * CHUNK_SIZE
TTL = 180
MAX_ACTIVE = 2


class BackupError(Exception):
    def __init__(self, status):
        self.status = status


@dataclass
class Snapshot:
    owner: int
    session: str
    file: BinaryIO
    size: int
    expires: float
    timer: threading.Timer | None = None


class BackupChunks:
    def __init__(self, *, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._items = {}
        self._building = 0

    def _remove(self, ticket):
        item = self._items.pop(ticket, None)
        if item is not None:
            if item.timer is not None:
                item.timer.cancel()
            item.file.close()

    def _expire(self):
        with self._lock:
            now = self._clock()
            for ticket, item in list(self._items.items()):
                if item.expires <= now:
                    self._remove(ticket)

    def start(self, owner, session, build):
        self._expire()
        with self._lock:
            if len(self._items) + self._building >= MAX_ACTIVE:
                raise BackupError(429)
            self._building += 1
        file = None
        try:
            # build returns an owned, anonymous binary file, already sanitized.
            file = build()
            file.seek(0, 2)
            size = file.tell()
            if not 0 < size <= MAX_SIZE:
                raise BackupError(413)
            with self._lock:
                ticket = secrets.token_urlsafe(32)
                while ticket in self._items:
                    ticket = secrets.token_urlsafe(32)
                item = Snapshot(owner, session, file, size, self._clock() + TTL)
                timer = threading.Timer(TTL, self._expire)
                timer.daemon = True
                item.timer = timer
                self._items[ticket] = item
                try:
                    timer.start()
                except BaseException:
                    self._remove(ticket)
                    raise
                file = None
                return {'ticket': ticket, 'size': size, 'chunk_size': CHUNK_SIZE}
        finally:
            if file is not None:
                file.close()
            with self._lock:
                self._building -= 1

    def _get(self, owner, session, ticket):
        item = self._items.get(ticket)
        if item is None:
            raise BackupError(404)
        if item.expires <= self._clock():
            self._remove(ticket)
            raise BackupError(404)
        if item.owner != owner or not hmac.compare_digest(item.session, session):
            raise BackupError(404)
        return item

    def read(self, owner, session, ticket, offset):
        with self._lock:
            item = self._get(owner, session, ticket)
            if type(offset) is not int or offset < 0 or offset >= item.size or offset % CHUNK_SIZE:
                raise BackupError(416)
            expected = min(CHUNK_SIZE, item.size - offset)
            item.file.seek(offset)
            data = item.file.read(expected)
            if len(data) != expected:
                self._remove(ticket)
                raise BackupError(503)
            return data

    def finish(self, owner, session, ticket):
        with self._lock:
            self._get(owner, session, ticket)
            self._remove(ticket)
