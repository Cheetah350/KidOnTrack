"""Reconstruct custody from the configuration committed as of a UTC instant.

V21 records a baseline, then row versions of the five planner inputs.
A transaction's journal entries receive one timestamp before commit. No
historical state is inferred before the baseline. Reads never mutate live data.
"""
import json
import sqlite3
from datetime import datetime, timezone, timedelta
from types import MappingProxyType
from fastapi import HTTPException

# Only fixed internal identifiers are used to generate SQL.
TABLES = MappingProxyType({
    'homes': ('id', 'child_id', 'name', 'color', 'archived'),
    'custody': ('id', 'child_id', 'home_id', 'data'),
    'events': ('id', 'child_id', 'data', 'archived'),
    'event_overrides': ('event_id', 'day', 'data'),
    'event_options': ('event_id', 'data'),
})
_EVENT_CHILD_SQL = MappingProxyType({
    'r': '(SELECT child_id FROM events WHERE id=r.event_id)',
    'NEW': '(SELECT child_id FROM events WHERE id=NEW.event_id)',
    'OLD': '(SELECT child_id FROM events WHERE id=OLD.event_id)',
})
_RESTORE_SQL = MappingProxyType({
    'homes': 'INSERT INTO homes(id,child_id,name,color,archived) VALUES(?,?,?,?,?)',
    'custody': 'INSERT INTO custody(id,child_id,home_id,data) VALUES(?,?,?,?)',
    'events': 'INSERT INTO events(id,child_id,data,archived) VALUES(?,?,?,?)',
    'event_overrides': 'INSERT INTO event_overrides(event_id,day,data) VALUES(?,?,?)',
    'event_options': 'INSERT INTO event_options(event_id,data) VALUES(?,?)',
})
MAX_VERSIONS=20000
MAX_ROWS=2000
MAX_BYTES=4*1024*1024


def timestamp(at):
    if at.tzinfo is None or at.utcoffset() is None:
        raise HTTPException(422,'custody_history_time')
    return at.astimezone(timezone.utc).isoformat(timespec='microseconds')


def parts(table,prefix):
    cols=TABLES[table]
    event_child=_EVENT_CHILD_SQL[prefix]  # Reject any identifier outside the three fixed aliases.
    child=prefix+'.child_id' if 'child_id' in cols else event_child
    key=prefix+('.id' if 'id' in cols else '.event_id')
    day=prefix+'.day' if table=='event_overrides' else "''"
    # Only the school-closure option influences custody; avoid duplicating
    # checklist rules, transport identities and unrelated personal options.
    def value(col):
        if table=='event_options' and col=='data':
            return f"json_object('school_during_holidays',COALESCE(json_extract({prefix}.data,'$.school_during_holidays'),0))"
        if table in ('events','event_overrides') and col=='data':
            return f"json_remove({prefix}.data,'$.material','$.reminder_minutes')"
        return f'{prefix}.{col}'
    fields=','.join(f"'{col}',{value(col)}" for col in cols)
    return child,key,day,f'json_object({fields})'


def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS custody_history_meta(
        id INTEGER PRIMARY KEY CHECK(id=1), baseline TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS custody_versions(
        id INTEGER PRIMARY KEY AUTOINCREMENT, child_id INTEGER NOT NULL,
        entity TEXT NOT NULL, row_id INTEGER NOT NULL, day TEXT NOT NULL,
        recorded TEXT, data TEXT)""")
    c.execute('CREATE INDEX IF NOT EXISTS idx_custody_versions_child ON custody_versions(child_id,recorded DESC,id DESC)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_custody_versions_pending ON custody_versions(recorded,id)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_custody_versions_entity_revision ON custody_versions(child_id,entity,id)')
    baseline=c.execute('INSERT OR IGNORE INTO custody_history_meta(id,baseline) VALUES(1,NULL)').rowcount
    for table in TABLES:
        child,key,day,data=parts(table,'r')
        if baseline:
            # Fixed schema/aliases above; no record value is interpolated into this migration SQL.
            c.execute(f"INSERT INTO custody_versions(child_id,entity,row_id,day,data) "  # nosec B608
                      f"SELECT {child},'{table}',{key},{day},{data} FROM {table} r")
        new=parts(table,'NEW');old=parts(table,'OLD')
        def write(p,deleted=False):
            child,key,day,data=p
            # Trigger SQL uses only the fixed table and internally generated NEW/OLD fragments.
            return (f"INSERT INTO custody_versions(child_id,entity,row_id,day,data) "  # nosec B608
                    f"VALUES({child},'{table}',{key},{day},{'NULL' if deleted else data});")
        c.execute(f"""CREATE TRIGGER IF NOT EXISTS kot_history_{table}_insert AFTER INSERT ON {table}
            BEGIN {write(new)} END""")
        # No-op writes do not grow the journal. The identity of a changed
        # row may move, so tombstone OLD before recording NEW.
        c.execute(f"""CREATE TRIGGER IF NOT EXISTS kot_history_{table}_update AFTER UPDATE ON {table}
            WHEN {old[3]} IS NOT {new[3]} BEGIN
            INSERT INTO custody_versions(child_id,entity,row_id,day,data)
            SELECT {old[0]},'{table}',{old[1]},{old[2]},NULL
            WHERE {old[0]} IS NOT {new[0]} OR {old[1]} IS NOT {new[1]} OR {old[2]} IS NOT {new[2]};
            {write(new)} END""")
        c.execute(f"""CREATE TRIGGER IF NOT EXISTS kot_history_{table}_delete BEFORE DELETE ON {table}
            BEGIN {write(old,True)} END""")
    # Event IDs are retained by the application; forbid child reassignment
    # because it would otherwise move dependent option/override ownership.
    c.execute("""CREATE TRIGGER IF NOT EXISTS kot_history_event_owner BEFORE UPDATE OF child_id ON events
        WHEN OLD.child_id<>NEW.child_id BEGIN SELECT RAISE(ABORT,'Event owner is immutable'); END""")


def readiness_revision(c, event_id):
    """Monotonic configuration identity for the event's own child.

    Fixed custody depends on homes and rules. School-relative custody also
    depends on the child's journaled planner inputs. Conservatively invalidate
    that child's grants on any such edit; never use another child's history.
    Exact entity lookups keep work independent of journal length.
    """
    uid = c.execute('SELECT child_id FROM events WHERE id=?', (event_id,)).fetchone()[0]
    return context_revision(c,uid)


def context_revision(c,uid):
    school_bound = c.execute("""SELECT 1 FROM custody WHERE child_id=? AND (
        COALESCE(json_extract(data,'$.start_anchor'),'fixed')<>'fixed' OR
        COALESCE(json_extract(data,'$.end_anchor'),'fixed')<>'fixed') LIMIT 1""", (uid,)).fetchone()
    entities = TABLES if school_bound else ('homes', 'custody')
    return max(c.execute('SELECT COALESCE(MAX(id),0) FROM custody_versions WHERE child_id=? AND entity=?',
                         (uid, entity)).fetchone()[0] for entity in entities)


def child_revision(c,uid):
    """Monotonic identity for all journaled planner inputs of this child."""
    return max(c.execute('SELECT COALESCE(MAX(id),0) FROM custody_versions WHERE child_id=? AND entity=?',
                         (uid,entity)).fetchone()[0] for entity in TABLES)


def finalize(c,at=None):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='custody_versions'").fetchone():
        return
    if not c.execute('SELECT 1 FROM custody_versions WHERE recorded IS NULL LIMIT 1').fetchone() and not c.execute(
        'SELECT 1 FROM custody_history_meta WHERE baseline IS NULL').fetchone():
        return
    value=timestamp(at or datetime.now(timezone.utc))
    previous=c.execute('SELECT MAX(recorded) FROM custody_versions').fetchone()[0]
    baseline=c.execute('SELECT baseline FROM custody_history_meta WHERE id=1').fetchone()[0]
    prior=max(x for x in (previous,baseline,value) if x is not None)
    if prior>=value and (previous==prior or baseline==prior):
        value=timestamp(datetime.fromisoformat(prior)+timedelta(microseconds=1))
    c.execute('UPDATE custody_versions SET recorded=? WHERE recorded IS NULL',(value,))
    c.execute('UPDATE custody_history_meta SET baseline=? WHERE baseline IS NULL',(value,))


def reconstruct(c,uid,at,as_of,planner):
    effective=timestamp(at); cutoff=timestamp(as_of)
    planner.require_child(c,uid)
    baseline=c.execute('SELECT baseline FROM custody_history_meta WHERE id=1').fetchone()[0]
    created=c.execute('SELECT created_at FROM users WHERE id=?',(uid,)).fetchone()[0]
    result={'at':effective,'as_of':cutoff,'baseline':baseline}
    # A query of the past requires knowledge available at the requested
    # cutoff; the current configuration is not a historical substitute.
    if not baseline or cutoff<baseline or cutoff<timestamp(datetime.fromisoformat(created)):
        return {**result,'status':'unknown'}
    if c.execute('SELECT 1 FROM custody_versions WHERE child_id=? AND recorded IS NULL LIMIT 1',(uid,)).fetchone():
        # A writer bypassed the normal commit wrapper. Do not silently
        # pretend the journal is complete.
        return {**result,'status':'unknown'}
    latest={};total=0
    for n,row in enumerate(c.execute("""SELECT entity,row_id,day,data FROM custody_versions
        WHERE child_id=? AND recorded<=? ORDER BY recorded DESC,id DESC LIMIT ?""",(uid,cutoff,MAX_VERSIONS+1)),1):
        if n>MAX_VERSIONS:raise HTTPException(413,'custody_history_limit')
        key=(row['entity'],row['row_id'],row['day'])
        if key in latest:continue
        total+=len((row['data'] or '').encode('utf-8'))
        latest[key]=row['data']
        if len(latest)>MAX_ROWS or total>MAX_BYTES:raise HTTPException(413,'custody_history_limit')
    # Evaluate the real planner against a private, bounded in-memory view.
    # No ATTACH, no writes to the original connection and no network.
    scratch=sqlite3.connect(':memory:')
    scratch.row_factory=sqlite3.Row
    try:
        scratch.executescript("""CREATE TABLE homes(id INTEGER PRIMARY KEY,child_id INT,name TEXT,color TEXT,archived INT);
            CREATE TABLE custody(id INTEGER PRIMARY KEY,child_id INT,home_id INT,data TEXT);
            CREATE TABLE events(id INTEGER PRIMARY KEY,child_id INT,data TEXT,archived INT);
            CREATE TABLE event_overrides(event_id INT,day TEXT,data TEXT,PRIMARY KEY(event_id,day));
            CREATE TABLE event_options(event_id INT PRIMARY KEY,data TEXT);""")
        for (entity,_,_),raw in latest.items():
            if raw is None:continue
            columns=TABLES[entity];row=json.loads(raw)
            # SQLite json_object embeds values returned by JSON functions.
            # The planner expects its original serialized JSON TEXT columns.
            if isinstance(row.get('data'),(dict,list)):
                row['data']=json.dumps(row['data'],ensure_ascii=False)
            scratch.execute(_RESTORE_SQL[entity],
                            tuple(row[col] for col in columns))
        context=planner.context_at(scratch,uid,at.astimezone(timezone.utc))
    finally:
        scratch.close()
    return {**result,**context}
