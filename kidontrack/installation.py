"""One-time first parent enrollment for explicitly provisioned fresh installations."""
from collections import deque
import os
from pathlib import Path
import re
import secrets
import stat
import tempfile
import threading
import time
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from . import db
from .localization import Language
from .setup_code import valid_setup_code

_ATTEMPTS = deque()
_LOCK = threading.Lock()
LIFETIME = 86400


class Enrollment(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(pattern=r'^[A-Za-z0-9_.-]{3,40}$')
    name: str = Field(min_length=1, max_length=60)
    language: Language
    code: SecretStr = Field(min_length=12, max_length=128)
    password: SecretStr = Field(min_length=12, max_length=128)

    @field_validator('name')
    @classmethod
    def clean_name(cls, value):
        if not value.strip():
            raise ValueError('Nom obligatoire')
        return value.strip()


def marker():
    return db.DB.parent / '.kot-setup'


def read_marker(*, allow_expired=False):
    """No fallback code, even on a brand new database. Only POSIX installers opt in."""
    if os.name != 'posix':
        return None
    try:
        path = marker()
        if not stat.S_ISREG(path.lstat().st_mode):
            return None
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as source:
            meta = os.fstat(fd)
            if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.geteuid()
                    or stat.S_IMODE(meta.st_mode) != 0o600 or meta.st_nlink != 1):
                return None
            if not allow_expired and not 0 <= time.time() - meta.st_mtime < LIFETIME:
                return None
            value = source.read(66)
            if re.fullmatch(rb'[0-9a-f]{64}\n', value):
                return value[:64].decode('ascii')
    except OSError:
        return None
    return None


def origin_allowed(origin):
    if not origin or not re.fullmatch(r'https?://[a-z0-9.\[\]:-]+', origin):
        return False
    try:
        url = urlsplit(origin)
        if not url.hostname or origin.endswith(':') or url.port == 0:
            return False
    except ValueError:
        return False
    return url.scheme == 'https' or url.hostname in ('localhost', '127.0.0.1', '::1')


def ready(secure):
    if not secure or not origin_allowed(os.getenv('MYROUTINE_ORIGIN')) or not read_marker():
        return False
    with db.tx() as c:
        return c.execute('SELECT 1 FROM users LIMIT 1').fetchone() is None


def enroll(body: Enrollment, request: Request, secure: bool):
    origin = os.getenv('MYROUTINE_ORIGIN')
    if (not secure or not origin_allowed(origin) or request.headers.get('origin') != origin
            or request.headers.get('sec-fetch-site', 'same-origin') != 'same-origin'
            or request.headers.get('content-type', '').partition(';')[0].strip() != 'application/json'):
        raise HTTPException(403, 'Origine non autorisée')
    code = body.code.get_secret_value()
    password = body.password.get_secret_value()
    with _LOCK:
        # A single installation-wide budget also applies behind a reverse proxy.
        now = time.monotonic()
        while _ATTEMPTS and now - _ATTEMPTS[0] >= 300:
            _ATTEMPTS.popleft()
        expected = read_marker()
        if not expected:
            raise HTTPException(409, 'installation_closed')
        if len(_ATTEMPTS) >= 8:
            raise HTTPException(429, 'Trop de tentatives. Réessaie dans quelques minutes.')
        if not valid_setup_code(code) or not secrets.compare_digest(expected, db.digest(code)):
            _ATTEMPTS.append(now)
            raise HTTPException(403, 'installation_invalid')
        if password == code or len(password.strip()) < 12:
            raise HTTPException(422, 'installation_password')
        with db.tx() as c:
            if c.execute('SELECT 1 FROM users LIMIT 1').fetchone():
                raise HTTPException(409, 'installation_closed')
        hashed = db.hash_password(password)
        # Recheck after hashing inside the same writer transaction as the insert.
        # A stale file after a crash cannot authorize a second administrator.
        with db.tx(True) as c:
            if (read_marker() != expected or
                    c.execute('SELECT 1 FROM users LIMIT 1').fetchone()):
                raise HTTPException(409, 'installation_closed')
            c.execute("""INSERT INTO users(username,name,role,password_hash,created_at,language)
                         VALUES(?,?,'parent',?,?,?)""",
                      (body.username, body.name, hashed, db.now(), body.language))
        _ATTEMPTS.clear()
        try:
            marker().unlink(missing_ok=True)
        except OSError:
            # The database is authoritative. Never re-submit a successful creation.
            pass
    return {'created': True}


def renew(code):
    """Only an already provisioned, empty installation can get another code."""
    if not valid_setup_code(code) or not db.DB.is_file():
        raise ValueError('Invalid code or missing database')
    with db.tx(True) as c:
        previous = read_marker(allow_expired=True)
        if (not previous or previous == db.digest(code)
                or c.execute('SELECT 1 FROM users LIMIT 1').fetchone()):
            raise ValueError('Installation unavailable')
        with tempfile.NamedTemporaryFile(dir=db.DB.parent, delete=False) as out:
            tmp = Path(out.name)
            out.write((db.digest(code) + '\n').encode('ascii'))
            out.flush()
            os.fsync(out.fileno())
        try:
            tmp.replace(marker())
        finally:
            tmp.unlink(missing_ok=True)
