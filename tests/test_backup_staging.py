import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from kidontrack import backup_staging as staging


@pytest.mark.parametrize('sanitized', [False, True])
def test_restart_after_forced_exit(tmp_path, sanitized):
    data = tmp_path / 'data'
    data.mkdir()
    database = data / 'live.sqlite3'
    with sqlite3.connect(database) as db:
        db.execute('CREATE TABLE synthetic (value TEXT)')
        db.execute("INSERT INTO synthetic VALUES ('fixture')")
    # A separate process acquires the actual OS lock, creates a real snapshot,
    # then exits without Python finalizers. No real family data is used.
    code = '''
import os, sqlite3, sys
from pathlib import Path
from kidontrack import backup_staging as s
root = Path(sys.argv[1])
with s.lifetime(root):
    directory, path = s.new_snapshot(root, root / 'live.sqlite3')
    with sqlite3.connect(root / 'live.sqlite3') as src, sqlite3.connect(path) as dst:
        src.backup(dst)
        if sys.argv[2] == 'yes':
            dst.execute('DELETE FROM synthetic')
            dst.commit()
    os._exit(17)
'''
    result = subprocess.run([sys.executable, '-c', code, str(data), 'yes' if sanitized else 'no'],
                            timeout=20, check=False)
    assert result.returncode == 17
    root = data / staging.NAME
    orphans = list(root.glob('snapshot-*'))
    assert len(orphans) == 1 and (orphans[0] / 'backup.sqlite3').exists()
    with staging.lifetime(data):
        assert not list(root.glob('snapshot-*'))
        directory, path = staging.new_snapshot(data, database)
        assert directory.parent == root and path.name == 'backup.sqlite3'
        shutil.rmtree(directory)
    with sqlite3.connect(database) as db:
        assert db.execute('SELECT value FROM synthetic').fetchone()[0] == 'fixture'


def test_nested_lifetime_and_external_owner(tmp_path):
    database = tmp_path / 'live.sqlite3'
    database.write_bytes(b'fixture')
    with staging.lifetime(tmp_path):
        directory, path = staging.new_snapshot(tmp_path, database)
        path.write_bytes(b'private fixture')
        with staging.lifetime(tmp_path):
            assert path.read_bytes() == b'private fixture'
        code = '''
import sys
from kidontrack.backup_staging import lifetime
try:
    with lifetime(sys.argv[1]): pass
except OSError: sys.exit(23)
sys.exit(1)
'''
        assert subprocess.run([sys.executable, '-c', code, str(tmp_path)], timeout=20).returncode == 23
        assert path.exists()
        shutil.rmtree(directory)


def test_unknown_files_preserved_and_no_symlink_traversal(tmp_path):
    data = tmp_path / 'data'
    outside = tmp_path / 'outside'
    outside.mkdir()
    sentinel = outside / 'backup.sqlite3'
    sentinel.write_bytes(b'untouched')
    with staging.lifetime(data) as root:
        unknown = root / 'not-an-owned-snapshot'
        unknown.write_text('leave me')
    redirected = root / ('snapshot-' + '0' * 32)
    try:
        redirected.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('symlink creation unavailable on this filesystem')
    with pytest.raises(OSError):
        with staging.lifetime(data):
            pytest.fail('must refuse redirected staging')
    assert sentinel.read_bytes() == b'untouched' and unknown.read_text() == 'leave me'
    redirected.unlink()
    with staging.lifetime(data):
        assert unknown.read_text() == 'leave me'


def test_unknown_entry_inside_snapshot_is_not_deleted(tmp_path):
    with staging.lifetime(tmp_path) as root:
        directory = root / ('snapshot-' + '1' * 32)
        directory.mkdir(mode=0o700)
        unknown = directory / 'unrelated.txt'
        unknown.write_text('preserve')
    with pytest.raises(OSError):
        with staging.lifetime(tmp_path):
            pytest.fail('must refuse unexpected content')
    assert unknown.read_text() == 'preserve'


def test_disk_admission_and_no_unowned_creation(tmp_path, monkeypatch):
    database = tmp_path / 'live.sqlite3'
    database.write_bytes(b'\0' * 4096)
    database.with_name(database.name + '-wal').write_bytes(b'\0' * 8192)
    with pytest.raises(OSError):
        staging.new_snapshot(tmp_path, database)
    with staging.lifetime(tmp_path) as root:
        needed = 4 * (4096 + 8192) + staging.RESERVE
        usage = shutil._ntuple_diskusage
        monkeypatch.setattr(staging.shutil, 'disk_usage', lambda _: usage(needed, 1, needed - 1))
        with pytest.raises(staging.StagingSpaceError):
            staging.new_snapshot(tmp_path, database)
        assert not list(root.glob('snapshot-*'))
        monkeypatch.setattr(staging.shutil, 'disk_usage', lambda _: usage(needed, 0, needed))
        directory, _ = staging.new_snapshot(tmp_path, database)
        shutil.rmtree(directory)
