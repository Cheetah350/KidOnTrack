"""Exercise the complete literal task-policy trigger migration in SQLite."""
import sqlite3
from contextlib import closing

from kidontrack.task_freshness import migrate


def test_task_policy_trigger_migration():
    with closing(sqlite3.connect(':memory:')) as c:
        c.executescript('''
            CREATE TABLE routines(id INTEGER PRIMARY KEY,name TEXT,start_time TEXT,
                position INTEGER,active INTEGER,system_key TEXT);
            CREATE TABLE tasks(id INTEGER PRIMARY KEY,routine_id INTEGER,title TEXT,
                description TEXT,due_time TEXT,recurrence TEXT,days TEXT,start_date TEXT,
                end_date TEXT,mode TEXT,position INTEGER,active INTEGER,
                catalog_key TEXT,personal_owner INTEGER);
            CREATE TABLE assignments(task_id INTEGER,user_id INTEGER,PRIMARY KEY(task_id,user_id));
            CREATE TABLE task_context(task_id INTEGER,child_id INTEGER,home_id INTEGER,
                PRIMARY KEY(task_id,child_id));
            CREATE TABLE task_options(task_id INTEGER PRIMARY KEY,data TEXT);
            INSERT INTO routines VALUES(1,'Routine','08:00',1,1,NULL),(2,'Separate','09:00',2,1,NULL);
            INSERT INTO tasks(id,routine_id,title,active) VALUES(1,1,'Original',1),(2,2,'Independent',1);
        ''')
        migrate(c)

        def versions():
            return dict(c.execute('SELECT task_id,version FROM task_policy_versions'))

        assert versions()=={}
        c.execute('INSERT INTO assignments VALUES(1,10)')
        assert versions()=={1:1}
        c.execute('UPDATE assignments SET task_id=2 WHERE task_id=1')
        assert versions()=={1:2,2:1}
        c.execute('UPDATE assignments SET task_id=1 WHERE task_id=2')
        assert versions()=={1:3,2:2}
        c.execute('DELETE FROM assignments WHERE task_id=1')
        assert versions()=={1:4,2:2}
        c.execute('INSERT INTO task_context VALUES(1,10,5)')
        c.execute('UPDATE task_context SET home_id=6 WHERE task_id=1')
        c.execute('UPDATE task_context SET home_id=5 WHERE task_id=1')
        c.execute('UPDATE task_context SET home_id=5 WHERE task_id=1')
        c.execute('DELETE FROM task_context WHERE task_id=1')
        assert versions()=={1:8,2:2}
        c.execute('INSERT INTO task_options VALUES(1,?)',('{"manual_text_revision":1}',))
        c.execute('UPDATE task_options SET data=? WHERE task_id=1',('{"manual_text_revision":2}',))
        c.execute('DELETE FROM task_options WHERE task_id=1')
        assert versions()=={1:8,2:2}
        c.execute('INSERT INTO task_options VALUES(1,?)',('{"steps":["One"]}',))
        c.execute('UPDATE task_options SET data=? WHERE task_id=1',('{"steps":["Two"]}',))
        c.execute('UPDATE task_options SET data=? WHERE task_id=1',('{"steps":["One"],"manual_text_revision":3}',))
        c.execute('UPDATE task_options SET data=? WHERE task_id=1',('{"steps":["One"],"manual_text_revision":4}',))
        c.execute('DELETE FROM task_options WHERE task_id=1')
        assert versions()=={1:12,2:2}
        c.execute("UPDATE tasks SET title='Changed' WHERE id=1")
        c.execute("UPDATE tasks SET title='Original' WHERE id=1")
        c.execute("UPDATE routines SET name='Renamed' WHERE id=1")
        c.execute("UPDATE routines SET name='Routine' WHERE id=1")
        c.commit()
        assert versions()=={1:16,2:2}
        migrate(c)
        assert versions()=={1:16,2:2}
        assert c.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger'").fetchone()==(11,)
        c.commit()
        c.execute("UPDATE tasks SET active=0 WHERE id=1")
        assert versions()=={1:17,2:2}
        c.rollback()
        assert versions()=={1:16,2:2}
        assert c.execute('PRAGMA integrity_check').fetchone()==('ok',)
