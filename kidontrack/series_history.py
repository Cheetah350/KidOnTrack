"""Append-only series/exception revisions, reconstructible from migration onward."""
import json
from . import db,planner

def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS series_versions(
        id INTEGER PRIMARY KEY,event_id INTEGER NOT NULL REFERENCES events(id),
        changed TEXT NOT NULL,action TEXT NOT NULL,day TEXT,data TEXT,archived INTEGER NOT NULL)""")
    c.execute('CREATE INDEX IF NOT EXISTS series_versions_event ON series_versions(event_id,id)')
    c.execute('CREATE INDEX IF NOT EXISTS series_versions_event_day ON series_versions(event_id,day,id)')
    # Baseline snapshots are distinguishable from historically observed edits.
    c.execute("""INSERT INTO series_versions(event_id,changed,action,data,archived)
        SELECT e.id,?,'baseline',e.data,e.archived FROM events e
        WHERE NOT EXISTS(SELECT 1 FROM series_versions v WHERE v.event_id=e.id)""",(db.now(),))
    c.execute("""INSERT INTO series_versions(event_id,changed,action,day,data,archived)
        SELECT o.event_id,?,'exception_baseline',o.day,o.data,0 FROM event_overrides o
        WHERE NOT EXISTS(SELECT 1 FROM series_versions v WHERE v.event_id=o.event_id AND v.day=o.day)""",(db.now(),))
    for sql in (
        """CREATE TRIGGER IF NOT EXISTS series_version_insert AFTER INSERT ON events BEGIN
        INSERT INTO series_versions(event_id,changed,action,data,archived)
        VALUES(NEW.id,strftime('%Y-%m-%dT%H:%M:%fZ','now'),'create',NEW.data,NEW.archived); END""",
        """CREATE TRIGGER IF NOT EXISTS series_version_update AFTER UPDATE ON events
        WHEN OLD.data<>NEW.data OR OLD.archived<>NEW.archived BEGIN
        INSERT INTO series_versions(event_id,changed,action,data,archived)
        VALUES(NEW.id,strftime('%Y-%m-%dT%H:%M:%fZ','now'),'series',NEW.data,NEW.archived); END""",
        """CREATE TRIGGER IF NOT EXISTS series_version_exception_insert AFTER INSERT ON event_overrides BEGIN
        INSERT INTO series_versions(event_id,changed,action,day,data,archived)
        VALUES(NEW.event_id,strftime('%Y-%m-%dT%H:%M:%fZ','now'),'exception',NEW.day,NEW.data,0); END""",
        """CREATE TRIGGER IF NOT EXISTS series_version_exception_update AFTER UPDATE ON event_overrides
        WHEN OLD.data IS NOT NEW.data BEGIN
        INSERT INTO series_versions(event_id,changed,action,day,data,archived)
        VALUES(NEW.event_id,strftime('%Y-%m-%dT%H:%M:%fZ','now'),'exception',NEW.day,NEW.data,0); END""",
        """CREATE TRIGGER IF NOT EXISTS series_version_exception_delete AFTER DELETE ON event_overrides BEGIN
        INSERT INTO series_versions(event_id,changed,action,day,data,archived)
        VALUES(OLD.event_id,strftime('%Y-%m-%dT%H:%M:%fZ','now'),'restore',OLD.day,NULL,0); END""",
    ):c.execute(sql)

def occurrence_revision(c,event_id,day):
    """Monotonic history identity for a series and the selected civil date."""
    # Two exact index lookups instead of walking unrelated exception dates.
    series, selected, options = c.execute("""SELECT
        (SELECT MAX(id) FROM series_versions WHERE event_id=? AND day IS NULL),
        (SELECT MAX(id) FROM series_versions WHERE event_id=? AND day=?),
        (SELECT MAX(id) FROM history_log WHERE entity='event_options' AND entity_id=?)""",
        (event_id,event_id,str(day),event_id)).fetchone()
    return max((v for v in (series, selected) if v is not None), default=None), options

def stay_revision(c,event):
    """Dependency token for a linked sub-event, including cancelled/archived stays."""
    parent_id=event.get('parent_stay_id')
    if parent_id is None:return None
    row=c.execute('SELECT data FROM events WHERE id=? AND child_id=?',(parent_id,event['child_id'])).fetchone()
    if row is None:return (parent_id,None)
    parent=json.loads(row[0])
    return (parent_id,occurrence_revision(c,parent_id,parent['repeat']['start']))


def linked_revision(c,event_id):
    row=c.execute('SELECT data FROM events WHERE id=?',(event_id,)).fetchone()
    return stay_revision(c,json.loads(row[0])) if row else None


def versions(c,event_id,before=None,limit=100):
    if not c.execute('SELECT 1 FROM events WHERE id=?',(event_id,)).fetchone():planner.err('Not found',404)
    return [dict(r) for r in c.execute('SELECT * FROM series_versions WHERE event_id=? AND (? IS NULL OR id<?) ORDER BY id DESC LIMIT ?',(event_id,before,before,limit))]

def reconstruct(c,event_id,revision):
    if not c.execute('SELECT 1 FROM series_versions WHERE event_id=? AND id=?',(event_id,revision)).fetchone():planner.err('Unknown history revision',404)
    row=c.execute('SELECT * FROM series_versions WHERE event_id=? AND id<=? AND day IS NULL ORDER BY id DESC LIMIT 1',(event_id,revision)).fetchone()
    if not row:planner.err('No recorded series baseline',404)
    overrides={}
    for v in c.execute('SELECT day,action,data FROM series_versions WHERE event_id=? AND day IS NOT NULL AND id<=? ORDER BY id',(event_id,revision)):
        if v['action']=='restore':overrides.pop(v['day'],None)
        else:overrides[v['day']]=json.loads(v['data']) if v['data'] else None
    return {'revision':revision,'series':json.loads(row['data']),'archived':bool(row['archived']),'exceptions':overrides,'historical_baseline':row['action']=='baseline'}

def presentation_snapshot(c,event_id,revision,presentation_revision):
    from .event_text_history import cutoff
    from .free_text import Projection, latest, event_projection
    boundary=cutoff(c,event_id,revision,presentation_revision)
    if boundary is None:planner.err('Unknown history revision',404)
    result=reconstruct(c,event_id,revision)
    series=result['series']
    uid=series['child_id']
    _,variants=latest(c,'event_text',event_id,uid,before=boundary)
    budget=Projection()
    budget.add(series,event_projection(c,event_id,uid,series['title'],variants,before=boundary))
    for day,event in result['exceptions'].items():
        if event is not None:
            budget.add(event,event_projection(c,event_id,uid,event['title'],variants,day=day,before=boundary))
    result['presentation_known']=True
    if budget.limited:result['manual_text_limited']=True
    return result
