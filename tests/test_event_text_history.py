import sqlite3
from contextlib import closing

from kidontrack.event_text_history import migrate, versions, cutoff


def test_presentation_checkpoints_are_transactional_and_separate():
    with closing(sqlite3.connect(':memory:')) as c:
        c.row_factory=sqlite3.Row
        c.executescript('''CREATE TABLE events(id INTEGER PRIMARY KEY);
            CREATE TABLE series_versions(id INTEGER PRIMARY KEY,event_id INTEGER,changed TEXT,action TEXT,day TEXT);
            CREATE TABLE history_log(id INTEGER PRIMARY KEY,entity TEXT,entity_id INTEGER,child_id INTEGER,
                changed TEXT,data TEXT,action TEXT);
            INSERT INTO events VALUES(1),(2);
            INSERT INTO series_versions VALUES(1,1,'same','create',NULL),(2,2,'same','create',NULL);
            INSERT INTO history_log VALUES(1,'event_text',1,10,'same','{}','manual_text');''')
        migrate(c,'migration')
        baseline=versions(c,1)[0]
        assert baseline['action']=='presentation_baseline'
        assert cutoff(c,1,1,baseline['presentation_revision'])==1
        assert versions(c,1)[1]['presentation_revision'] is None
        c.execute("INSERT INTO history_log VALUES(2,'occurrence_text',1,10,'same','{}','2027-01-03')")
        first=versions(c,1)[0]
        assert first['id']==1 and first['day']=='2027-01-03'
        assert cutoff(c,1,1,first['presentation_revision'])==2
        assert cutoff(c,2,2,first['presentation_revision']) is None
        c.execute("INSERT INTO series_versions VALUES(3,1,'same','exception','2027-01-03')")
        revision=versions(c,1)[0]
        assert revision['id']==3 and cutoff(c,1,3,revision['presentation_revision'])==2
        c.execute("INSERT INTO history_log VALUES(3,'event_text',1,10,'same','{}','manual_text')")
        latest=versions(c,1)[0]
        assert latest['id']==3 and cutoff(c,1,3,latest['presentation_revision'])==3
        assert cutoff(c,1,3,revision['presentation_revision'])==2
        assert len(versions(c,1,2))==2
        assert len(versions(c,2))==2
        assert c.execute('SELECT COUNT(*) FROM series_versions').fetchone()[0]==3
        c.commit()
        migrate(c,'restart')
        assert versions(c,1)[0]==latest
        c.commit()
        c.execute("INSERT INTO history_log VALUES(4,'event_text',1,10,'same','{}','manual_text')")
        assert versions(c,1)[0]!=latest
        c.rollback()
        assert versions(c,1)[0]==latest


def test_legacy_cursor_never_returns_checkpoints_again():
    with closing(sqlite3.connect(':memory:')) as c:
        c.row_factory=sqlite3.Row
        c.executescript('''CREATE TABLE events(id INTEGER PRIMARY KEY);
            CREATE TABLE series_versions(id INTEGER PRIMARY KEY,event_id INTEGER,changed TEXT,action TEXT,day TEXT);
            CREATE TABLE history_log(id INTEGER PRIMARY KEY,entity TEXT,entity_id INTEGER,child_id INTEGER,
                changed TEXT,data TEXT,action TEXT);
            INSERT INTO events VALUES(1),(2);
            INSERT INTO series_versions VALUES(1,1,'same','create',NULL),(2,1,'same','series',NULL),
              (3,1,'same','series',NULL),(4,2,'same','create',NULL);''')
        migrate(c,'migration')
        c.execute("INSERT INTO history_log VALUES(1,'event_text',1,10,'same','{}','manual_text')")
        first=versions(c,1,2)
        assert all(r['presentation_revision'] is not None for r in first)
        second=versions(c,1,2,before=first[-1]['presentation_revision'])
        assert [r['id'] for r in second]==[3,2]
        assert all(r['presentation_revision'] is None for r in second)
        third=versions(c,1,2,before_series=second[-1]['id'])
        assert [r['id'] for r in third]==[1] and third[0]['presentation_revision'] is None
        assert versions(c,1,before_series=1)==[]
