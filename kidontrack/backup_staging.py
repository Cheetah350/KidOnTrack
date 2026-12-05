"""Private crash-recoverable server staging; one server owner per data root."""
import os
import re
import shutil
import stat
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path

NAME = '.backup-staging-v1'
RESERVE = 16 * 1024 * 1024
SNAPSHOT = re.compile(r'snapshot-[0-9a-f]{32}\Z')
SQLITE_FILES = {'backup.sqlite3', 'backup.sqlite3-journal', 'backup.sqlite3-wal', 'backup.sqlite3-shm'}
_mutex = threading.Lock()
_owners = {}


class StagingSpaceError(OSError):
    pass


def _reparse(info):
    return bool(getattr(info, 'st_file_attributes', 0) & 0x400)


def _private_directory(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or _reparse(info):
        raise OSError('Unsafe backup staging directory')
    if os.name != 'nt' and (info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise OSError('Backup staging directory is not private')


def _lock(root):
    path = root / '.owner-lock'
    flags = os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    # The root is private; never open a redirected or multiply-linked lock.
    if path.exists() or path.is_symlink():
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or _reparse(info) or info.st_nlink != 1:
            raise OSError('Unsafe backup staging lock')
    fd = os.open(path, flags, 0o600)
    try:
        info = os.fstat(fd)
        named = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or _reparse(named) or info.st_nlink != 1 or
                (info.st_dev, info.st_ino) != (named.st_dev, named.st_ino)):
            raise OSError('Unsafe backup staging lock')
        if os.name == 'nt':
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except BaseException:
        os.close(fd)
        raise


def _cleanup(root):
    # Never sweep a general temp directory or follow links. Validate the entire
    # owned namespace before deleting anything. Unknown content is not ours.
    owned = []
    for child in root.iterdir():
        if not SNAPSHOT.fullmatch(child.name):
            continue
        _private_directory(child)
        for entry in child.iterdir():
            info = entry.lstat()
            if (entry.name not in SQLITE_FILES or not stat.S_ISREG(info.st_mode) or
                    _reparse(info) or info.st_nlink != 1):
                raise OSError('Unexpected backup staging entry')
        owned.append(child)
    for child in owned:
        shutil.rmtree(child)


@contextmanager
def lifetime(data):
    # Windows inherits the server profile's access control; POSIX additionally
    # enforces mode/ownership of the dedicated directory. Hold the OS lock for
    # the complete server lifetime, not just during a sweep. Nested lifespan
    # contexts in the same process share the lease and never sweep live files.
    data = Path(data).resolve()
    root = data / NAME
    with _mutex:
        if root in _owners:
            fd, count = _owners[root]
            _owners[root] = (fd, count + 1)
        else:
            data.mkdir(parents=True, exist_ok=True)
            root.mkdir(mode=0o700, exist_ok=True)
            _private_directory(root)
            fd = _lock(root)
            try:
                _cleanup(root)
            except BaseException:
                os.close(fd)
                raise
            _owners[root] = (fd, 1)
    try:
        yield root
    finally:
        with _mutex:
            fd, count = _owners[root]
            if count == 1:
                del _owners[root]
                os.close(fd)
            else:
                _owners[root] = (fd, count - 1)


def require_space(directory, needed):
    if shutil.disk_usage(directory).free < needed + RESERVE:
        raise StagingSpaceError('Insufficient backup staging space')


def new_snapshot(data, database):
    root = Path(data).resolve() / NAME
    with _mutex:
        if root not in _owners:
            raise OSError('Backup staging is not owned by this server')
        _private_directory(root)
        database = Path(database)
        size = database.stat().st_size
        try:
            size += database.with_name(database.name + '-wal').stat().st_size
        except FileNotFoundError:
            pass
        # Conservative admission for source growth, snapshot and VACUUM's
        # temporary database/journal. Free space can still change afterward.
        require_space(root, 4 * max(512, size))
        directory = root / ('snapshot-' + uuid.uuid4().hex)
        directory.mkdir(mode=0o700)
        _private_directory(directory)
        return directory, directory / 'backup.sqlite3'
