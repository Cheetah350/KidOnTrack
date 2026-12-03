"""SQLite snapshot and refresh policy regression contracts."""
import sqlite3

from kidontrack import db
from kidontrack.device_sync import administrative_change


def test_read_snapshot_is_consistent_without_blocking_wal_writer(tmp_path):
    path=tmp_path/'snapshot.sqlite'
    with sqlite3.connect(path) as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.execute('CREATE TABLE fixture(value INT)')
        c.execute('INSERT INTO fixture VALUES(1)')
    with db.tx(snapshot=True,path=path) as read:
        assert read.execute('SELECT value FROM fixture').fetchone()[0]==1
        with db.tx(True,path=path) as write:
            write.execute('UPDATE fixture SET value=2')
        assert read.execute('SELECT value FROM fixture').fetchone()[0]==1
    with db.tx(snapshot=True,path=path) as read:
        assert read.execute('SELECT value FROM fixture').fetchone()[0]==2


def test_successful_read_only_family_preview_does_not_flag_devices():
    for path in ('/api/family/packing-templates/1/batch','/api/family/custody/1/review','/api/family/custody/1/copy','/api/family/vacation-split'):
        assert administrative_change('POST',path)
        assert not administrative_change('POST',path,read_only=True)
    assert administrative_change('PUT','/api/planner/series/1')
    assert not administrative_change('GET','/api/family/agenda-overlay')
    assert not administrative_change('POST','/api/family/import/preview')
