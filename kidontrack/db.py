import os, sqlite3, secrets, hashlib, threading, json
from pathlib import Path
from datetime import datetime, date, timedelta, timezone
from zoneinfo import ZoneInfo
from contextlib import contextmanager
from argon2 import PasswordHasher

DATA = Path(os.environ.get('MYROUTINE_DATA', './data')).resolve()
DB = DATA / 'myroutine.sqlite3'
TZ = ZoneInfo(os.environ.get('TZ','Europe/Brussels'))
# Serialize expensive password operations in the HTTP layer on low-memory NAS.
PH = PasswordHasher(time_cost=3, memory_cost=32768, parallelism=1)
PASSWORD_LOCK = threading.Lock()


def hash_password(password):
    with PASSWORD_LOCK:
        return PH.hash(password)

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def today(): return datetime.now(TZ).date().isoformat()
def digest(token): return hashlib.sha256(token.encode()).hexdigest()

def connect(path=None):
    c=sqlite3.connect(DB if path is None else path, timeout=10)
    c.row_factory=sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    c.execute('PRAGMA busy_timeout=10000')
    return c

class DatabaseBusy(RuntimeError):
    """A writer could not acquire its SQLite transaction; no mutation ran."""


@contextmanager
def tx(write=False, *, path=None, snapshot=False):
    c=connect(path)
    try:
        if write:
            try:
                c.execute('BEGIN IMMEDIATE')
            except sqlite3.OperationalError as exc:
                if (getattr(exc,'sqlite_errorcode',0)&255)==sqlite3.SQLITE_BUSY:
                    raise DatabaseBusy('SQLite write admission timed out') from exc
                raise
        elif snapshot: c.execute('BEGIN')
        yield c
        # Journal timestamps describe committed configuration, never a
        # partially applied preview or intermediate statement.
        if write or c.total_changes:
            from .custody_history import finalize
            finalize(c)
        c.commit()
    except BaseException:
        c.rollback(); raise
    finally: c.close()

SCHEMA='''
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE COLLATE NOCASE NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('parent','child')), password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, color TEXT NOT NULL DEFAULT '#356fe2', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS routines(id INTEGER PRIMARY KEY, name TEXT NOT NULL, start_time TEXT, position INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, routine_id INTEGER NOT NULL REFERENCES routines(id), title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', due_time TEXT, recurrence TEXT NOT NULL CHECK(recurrence IN ('daily','weekly','once')), days TEXT NOT NULL DEFAULT '0,1,2,3,4,5,6', start_date TEXT NOT NULL, end_date TEXT, mode TEXT NOT NULL CHECK(mode IN ('individual','shared','rotation')), position INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, personal_owner INTEGER REFERENCES users(id));
CREATE TABLE IF NOT EXISTS assignments(task_id INTEGER NOT NULL REFERENCES tasks(id), user_id INTEGER NOT NULL REFERENCES users(id), PRIMARY KEY(task_id,user_id));
CREATE TABLE IF NOT EXISTS occurrences(id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks(id), day TEXT NOT NULL, slot INTEGER NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL, routine_name TEXT NOT NULL, start_time TEXT, due_time TEXT, routine_position INTEGER NOT NULL, position INTEGER NOT NULL, mode TEXT NOT NULL, completed_at TEXT, completed_by INTEGER REFERENCES users(id), archived INTEGER NOT NULL DEFAULT 0, UNIQUE(task_id,day,slot));
CREATE TABLE IF NOT EXISTS occurrence_users(occurrence_id INTEGER NOT NULL REFERENCES occurrences(id), user_id INTEGER NOT NULL REFERENCES users(id), PRIMARY KEY(occurrence_id,user_id));
CREATE INDEX IF NOT EXISTS idx_occ_day ON occurrences(day,archived);
CREATE INDEX IF NOT EXISTS idx_occ_users ON occurrence_users(user_id,occurrence_id);
CREATE INDEX IF NOT EXISTS idx_session_exp ON sessions(expires_at);
'''

def init(path=None):
    path = DB if path is None else path
    path.parent.mkdir(parents=True, exist_ok=True)
    with tx(path=path) as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.execute('BEGIN IMMEDIATE')
        version=c.execute('PRAGMA user_version').fetchone()[0]
        if version not in (0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21): raise RuntimeError(f'Unsupported schema {version}')
        if version==6 and c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='event_overrides'").fetchone():
            raise RuntimeError('Unfinished occurrence-edit database; restore the pre-WIP backup')
        for statement in SCHEMA.split(';'):
            if statement.strip():
                c.execute(statement)
        # Additive V21 layout preference. Never derive a child's age from
        # family data or require a birth date when opening an existing DB.
        if 'display_profile' not in {r['name'] for r in c.execute('PRAGMA table_info(users)')}:
            c.execute("""ALTER TABLE users ADD COLUMN display_profile TEXT NOT NULL DEFAULT 'default'
                CHECK(display_profile='default' OR
                    (role='child' AND display_profile IN ('5-7','8-11','12-15','16-18')))""")
        # Additive V15 metadata; never infer a legacy routine's origin from its name.
        if 'system_key' not in {r['name'] for r in c.execute('PRAGMA table_info(routines)')}:
            c.execute('ALTER TABLE routines ADD COLUMN system_key TEXT')
        if 'routine_system_key' not in {r['name'] for r in c.execute('PRAGMA table_info(occurrences)')}:
            c.execute('ALTER TABLE occurrences ADD COLUMN routine_system_key TEXT')
        # Additive V15 nonce prevents a prior signed completion from becoming valid again after undo.
        if 'undo_revision' not in {r['name'] for r in c.execute('PRAGMA table_info(occurrences)')}:
            c.execute('ALTER TABLE occurrences ADD COLUMN undo_revision TEXT')
        # Keep seeding within the same migration transaction (no executescript).
        c.execute("INSERT INTO routines(name,start_time,position,system_key) SELECT 'Matin','07:00',10,'morning' WHERE NOT EXISTS(SELECT 1 FROM routines)")
        c.execute("INSERT INTO routines(name,start_time,position,system_key) SELECT 'Après l’école','16:00',20,'after_school' WHERE (SELECT COUNT(*) FROM routines)=1 AND (SELECT name FROM routines LIMIT 1)='Matin' AND (SELECT user_version FROM pragma_user_version)=0")
        c.execute("INSERT INTO routines(name,start_time,position,system_key) SELECT 'Soir','19:00',30,'evening' WHERE (SELECT COUNT(*) FROM routines)=2 AND (SELECT user_version FROM pragma_user_version)=0")
        if version < 2:
            c.execute("ALTER TABLE users ADD COLUMN language TEXT NOT NULL DEFAULT 'fr'")
            c.execute("ALTER TABLE sessions ADD COLUMN device_id TEXT")
            c.execute("ALTER TABLE sessions ADD COLUMN device_name TEXT NOT NULL DEFAULT 'Legacy session'")
            c.execute("ALTER TABLE sessions ADD COLUMN created_at TEXT")
            c.execute("UPDATE sessions SET device_id=lower(hex(randomblob(16))), created_at=? WHERE device_id IS NULL", (now(),))
        c.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_device_id ON sessions(device_id)')
        c.execute("CREATE TABLE IF NOT EXISTS pairing_tokens(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires_at TEXT NOT NULL, created_by INTEGER NOT NULL REFERENCES users(id))")
        if version < 3:
            c.execute("ALTER TABLE users ADD COLUMN password_login INTEGER NOT NULL DEFAULT 1")
            c.execute("ALTER TABLE sessions ADD COLUMN paired INTEGER NOT NULL DEFAULT 0")
            c.execute("ALTER TABLE tasks ADD COLUMN catalog_key TEXT")
            c.execute("ALTER TABLE occurrences ADD COLUMN catalog_key TEXT")
        from .planner import migrate
        migrate(c)
        from .reminders import migrate as migrate_push
        from .family import migrate as migrate_family
        from .integrations import migrate as migrate_integrations
        migrate_push(c); migrate_family(c); migrate_integrations(c)
        # Schema 7 distinguishes the consolidated database from both divergent V6 prototypes.
        if version<7:
            def columns(table):return {r['name'] for r in c.execute('SELECT name FROM pragma_table_info(?)',(table,))}
            if 'catalog_snapshot' not in columns('occurrences'):
                c.execute('ALTER TABLE occurrences ADD COLUMN catalog_snapshot TEXT')
            if 'anchor_time' not in columns('ready_states'):
                c.execute('ALTER TABLE ready_states ADD COLUMN anchor_time TEXT')
            # Independent dev2 V6 stored grants and operation hashes as extra columns.
            if 'can_edit' in columns('parent_grants'):
                c.execute('INSERT OR IGNORE INTO parent_edit_grants SELECT parent_id,child_id,home_id FROM parent_grants WHERE can_edit=1')
            if 'request_hash' in columns('sync_ops'):
                for op in c.execute('SELECT user_id,op_id,result,request_hash FROM sync_ops WHERE request_hash IS NOT NULL').fetchall():
                    result=json.loads(op['result'])
                    result.setdefault('request_hash',op['request_hash'])
                    c.execute('UPDATE sync_ops SET result=? WHERE user_id=? AND op_id=?',(json.dumps(result),op['user_id'],op['op_id']))
            if 'steps_snapshot' in columns('occurrences'):
                for row in c.execute('SELECT id,steps_snapshot FROM occurrences WHERE steps_snapshot IS NOT NULL').fetchall():
                    c.executemany('INSERT OR IGNORE INTO task_steps VALUES(?,?,0)',[(row['id'],step) for step in json.loads(row['steps_snapshot'])])
            from .catalog import task_model
            for row in c.execute('SELECT id,title,catalog_key,completed_at FROM occurrences WHERE catalog_snapshot IS NULL AND catalog_key IS NOT NULL').fetchall():
                model,_=task_model(c,row['catalog_key'])
                # Historic labels cannot be reconstructed if edited before this migration.
                if model and (not row['completed_at'] or row['title'] in model['labels'].values()):
                    c.execute('UPDATE occurrences SET catalog_snapshot=? WHERE id=?',(json.dumps(model,ensure_ascii=False),row['id']))
        c.execute('CREATE TABLE IF NOT EXISTS materialized_days(day TEXT PRIMARY KEY)')
        c.execute('INSERT OR IGNORE INTO materialized_days SELECT DISTINCT day FROM occurrences WHERE day>=?',(today(),))
        if 'custody_snapshot' not in {r['name'] for r in c.execute('PRAGMA table_info(occurrences)')}:
            c.execute('ALTER TABLE occurrences ADD COLUMN custody_snapshot TEXT')
        if 'custody_superseded' not in {r['name'] for r in c.execute('PRAGMA table_info(occurrences)')}:
            c.execute('ALTER TABLE occurrences ADD COLUMN custody_superseded INTEGER NOT NULL DEFAULT 0')
        if 'source_missing' not in {r['name'] for r in c.execute('PRAGMA table_info(holiday_links)')}:
            c.execute('ALTER TABLE holiday_links ADD COLUMN source_missing INTEGER NOT NULL DEFAULT 0')
        from .vacation_plans import migrate as migrate_vacations
        from .series_history import migrate as migrate_history
        migrate_vacations(c);migrate_history(c)
        from .event_text_history import migrate as migrate_event_text_history
        migrate_event_text_history(c,now())
        from .rewards import migrate as migrate_rewards
        migrate_rewards(c)
        from .calendar_sync import migrate as migrate_calendars
        migrate_calendars(c)
        from .manual_holidays import migrate as migrate_manual_holidays
        migrate_manual_holidays(c)
        from .weather import migrate as migrate_weather
        migrate_weather(c)
        from .device_sync import migrate as migrate_device_sync
        migrate_device_sync(c)
        # Retire only the eight quarantined locale preferences; keep all user content and history.
        c.execute("UPDATE users SET language='en' WHERE language IN ('ga','is','hy','ka','cy','gd','az','be')")
        from .custody_history import migrate as migrate_custody_history
        migrate_custody_history(c)
        from .task_freshness import migrate as migrate_task_freshness
        migrate_task_freshness(c)
        from .stay_freshness import migrate as migrate_stay_freshness
        migrate_stay_freshness(c)
        c.execute('PRAGMA user_version=21')
    os.chmod(path,0o600)


def invalidate_credentials(c):
    # Fixed statement list; no identifier interpolation, same deletion order.
    for statement in (
        'DELETE FROM calendar_connections',
        'DELETE FROM push_subscriptions',
        'DELETE FROM integration_tokens',
        'DELETE FROM sessions',
        'DELETE FROM pairing_tokens',
    ):
        c.execute(statement)

def eligible(t,d):
    ds=d.isoformat()
    if ds<t['start_date'] or (t['end_date'] and ds>t['end_date']): return False
    if t['recurrence']=='once': return ds==t['start_date']
    return t['recurrence']=='daily' or d.weekday() in set(map(int,t['days'].split(',')))

def rotation_index(t,d):
    start=date.fromisoformat(t['start_date']); delta=(d-start).days
    if t['recurrence']=='daily': return delta
    if t['recurrence']=='once': return 0
    weekdays=set(map(int,t['days'].split(',')))
    weeks,rest=divmod(delta,7)
    return weeks*len(weekdays)+sum((start.weekday()+i)%7 in weekdays for i in range(rest))

def task_participants(c,t,d,*,has_context=True):
    """The same active participants and effective due time used by materialization."""
    users=[r[0] for r in c.execute('SELECT u.id FROM assignments a JOIN users u ON u.id=a.user_id WHERE a.task_id=? AND u.active=1 AND u.role=\'child\' ORDER BY u.id',(t['id'],))]
    all_users=users.copy()
    if has_context:
        from .family import task_permitted,relative_due
        from .planner import task_allowed
        if users:
            due=relative_due(c,t,users[0],d)
            t=dict(t);t['due_time']=due
        users=[u for u in users if task_allowed(c,t,u,d) and task_permitted(c,t,u,d)]
    return t,all_users,users


def rotation_member(t,d,custom,all_users,users):
    """Return the effective participant without changing any history."""
    if not all_users or not users:
        return None
    index=(custom.count_through(d)-1-sum(custom.start<=x<d and custom.matches_pattern(x) for x in set(custom.excluded))) if custom else rotation_index(t,d)
    phase=index%len(all_users)
    ordered=all_users[phase:]+all_users[:phase]
    return next((u for u in ordered if u in users),None)


def sync_day(c,ds,*,task_id=None):
    # A targeted refresh for a newly created personal task must not archive
    # unrelated occurrences or mark the entire day as materialized.
    d=date.fromisoformat(ds)
    wanted=set()
    custody_memo={}
    occurrence_columns={r['name'] for r in c.execute('PRAGMA table_info(occurrences)')}
    has_period='custody_snapshot' in occurrence_columns
    has_superseded='custody_superseded' in occurrence_columns
    has_context=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='task_context'").fetchone() is not None
    if task_id is None:
        tasks=c.execute('SELECT t.*,r.name routine_name,r.start_time,r.position routine_position FROM tasks t JOIN routines r ON r.id=t.routine_id WHERE t.active=1 AND r.active=1').fetchall()
    else:
        tasks=c.execute('SELECT t.*,r.name routine_name,r.start_time,r.position routine_position FROM tasks t JOIN routines r ON r.id=t.routine_id WHERE t.active=1 AND r.active=1 AND t.id=?',(task_id,)).fetchall()
    # Legacy test/rollback fixtures can materialize before db.init().
    routine_keys = dict(c.execute('SELECT id,system_key FROM routines')) if 'system_key' in {r['name'] for r in c.execute('PRAGMA table_info(routines)')} else {}
    has_routine_key = 'routine_system_key' in {r['name'] for r in c.execute('PRAGMA table_info(occurrences)')}
    for t in tasks:
        from .family import task_rule,sync_steps,opts
        custom=task_rule(c,t) if has_context else None
        if not (eligible(t,d) if custom is None else custom.matches(d)): continue
        t,all_users,users=task_participants(c,t,d,has_context=has_context)
        period_snapshots={}
        if has_period and has_context and opts(c,'task_options','task_id',t['id']).get('once_per_custody'):
            from .custody_tasks import candidate
            if t['mode']!='individual':continue
            for uid in users:
                snapshot=candidate(c,t,uid,d,custody_memo)
                if snapshot:period_snapshots[uid]=snapshot
            users=list(period_snapshots)
        if not users: continue
        # When assignment mode changes after a completion, preserve today's completed work
        # and defer the incompatible mode change to tomorrow.
        previous=c.execute('SELECT DISTINCT mode FROM occurrences WHERE task_id=? AND day=? AND completed_at IS NOT NULL',(t['id'],ds)).fetchall()
        if previous and any(r[0]!=t['mode'] for r in previous):
            wanted.update(r[0] for r in c.execute('SELECT id FROM occurrences WHERE task_id=? AND day=? AND archived=0',(t['id'],ds)))
            continue
        if t['mode']=='individual':
            groups=[(u,[u]) for u in users]
        elif t['mode']=='shared':
            groups=[(0,users)]
        else:
            member=rotation_member(t,d,custom,all_users,users)
            if member is None:continue
            groups=[(0,[member])]
        for slot,members in groups:
            vals=(t['title'],t['description'],t['routine_name'],t['start_time'],t['due_time'],t['routine_position'],t['position'],t['mode'])
            c.execute('''INSERT INTO occurrences(task_id,day,slot,title,description,routine_name,start_time,due_time,routine_position,position,mode) VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(task_id,day,slot) DO NOTHING''',(t['id'],ds,slot,*vals))
            o=c.execute('SELECT id,completed_at FROM occurrences WHERE task_id=? AND day=? AND slot=?',(t['id'],ds,slot)).fetchone(); oid=o['id']; wanted.add(oid)
            if o['completed_at'] is not None: continue
            c.execute('UPDATE occurrences SET title=?,description=?,routine_name=?,start_time=?,due_time=?,routine_position=?,position=?,mode=?,archived=0 WHERE id=?',(*vals,oid))
            if has_superseded:
                c.execute('UPDATE occurrences SET custody_superseded=0 WHERE id=?',(oid,))
            if has_routine_key:
                c.execute('UPDATE occurrences SET routine_system_key=? WHERE id=?',(routine_keys.get(t['routine_id']),oid))
            if 'catalog_key' in t.keys():
                from .catalog import task_model
                model,_=task_model(c,t['catalog_key'])
                if has_context:
                    from .task_text import snapshot
                    model=snapshot(t,opts(c,'task_options','task_id',t['id']),model)
                c.execute('UPDATE occurrences SET catalog_key=?,catalog_snapshot=? WHERE id=?',(t['catalog_key'],json.dumps(model,ensure_ascii=False) if model else None,oid))
            c.execute('DELETE FROM occurrence_users WHERE occurrence_id=?',(oid,))
            c.executemany('INSERT INTO occurrence_users VALUES(?,?)',[(oid,u) for u in members])
            if has_context:
                sync_steps(c,oid,t['id'])
            if has_period:
                snapshot=period_snapshots.get(slot)
                c.execute('UPDATE occurrences SET custody_snapshot=? WHERE id=?',(json.dumps(snapshot) if snapshot else None,oid))
                if snapshot:
                    from .custody_tasks import supersede_pending
                    supersede_pending(c,t['id'],slot,d,snapshot,custody_memo)
    if task_id is None:
        pending=c.execute('SELECT id FROM occurrences WHERE day=? AND completed_at IS NULL AND archived=0',(ds,)).fetchall()
    else:
        pending=c.execute('SELECT id FROM occurrences WHERE day=? AND task_id=? AND completed_at IS NULL AND archived=0',(ds,task_id)).fetchall()
    for o in pending:
        if o['id'] not in wanted:
            c.execute('UPDATE occurrences SET archived=1 WHERE id=?',(o['id'],))
            if has_superseded:
                c.execute('UPDATE occurrences SET custody_superseded=0 WHERE id=?',(o['id'],))
    # Legacy fixture generation may run before schema migration.
    if task_id is None and c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='materialized_days'").fetchone():
        c.execute('INSERT OR IGNORE INTO materialized_days VALUES(?)',(ds,))

def sync_pending(c,*,task_id=None):
    """Refresh materialized days, optionally for only one task definition."""
    current=today()
    days={current}|{r[0] for r in c.execute('SELECT DISTINCT day FROM occurrences WHERE day>? AND completed_at IS NULL',(current,))}
    days.update(r[0] for r in c.execute('SELECT day FROM materialized_days WHERE day>?',(current,)))
    if task_id is None:
        c.execute('DELETE FROM materialized_days WHERE day<?',(current,))
    for day in sorted(days):
        if task_id is None:sync_day(c,day)
        else:sync_day(c,day,task_id=task_id)


def sync_completion(c,task_id,*,undo=False):
    """Completion changes one definition, never another child's task.

    Ordinary undo restores today's live definition (including all slots).
    A once-per-custody completion or undo also affects future admission.
    Keep the refresh in the same transaction as the change and receipt.
    """
    from .custody_tasks import enabled
    if enabled(c,task_id):
        sync_pending(c,task_id=task_id)
    elif undo:
        sync_day(c,today(),task_id=task_id)

def clear_completion(c, occurrence_id):
    """Clear a current completion and invalidate all earlier state capabilities."""
    c.execute('UPDATE occurrences SET completed_at=NULL,completed_by=NULL,undo_revision=? WHERE id=?',
              (secrets.token_hex(16),occurrence_id))


def occurrence_details(c, rows, *, public_members=False):
    """Batch only already scoped occurrences in the caller's SQLite snapshot."""
    from itertools import islice
    iterator=iter(rows)
    while batch:=list(islice(iterator,128)):
        ids=json.dumps([row['id'] for row in batch])
        members={row['id']:[] for row in batch}
        steps={row['id']:[] for row in batch}
        if public_members:
            for oid,uid,name,color in c.execute("""
                    SELECT ou.occurrence_id,u.id,u.name,u.color FROM occurrence_users ou
                    JOIN users u ON u.id=ou.user_id
                    WHERE ou.occurrence_id IN (SELECT value FROM json_each(?))
                    ORDER BY ou.occurrence_id,ou.user_id""",(ids,)):
                members[oid].append({'id':uid,'name':name,'color':color})
        else:
            for oid,uid in c.execute("""
                    SELECT occurrence_id,user_id FROM occurrence_users
                    WHERE occurrence_id IN (SELECT value FROM json_each(?))
                    ORDER BY occurrence_id,user_id""",(ids,)):
                members[oid].append(uid)
        for oid,step,done in c.execute("""
                SELECT occurrence_id,step,done FROM task_steps
                WHERE occurrence_id IN (SELECT value FROM json_each(?))
                ORDER BY occurrence_id,rowid""",(ids,)):
            steps[oid].append([step,done])
        for row in batch:
            yield row,members[row['id']],steps[row['id']]


def occurrence_revision(c,row,*,members=None,steps=None,legacy_text=False,freshness_memo=None):
    fields=('id','task_id','day','slot','title','description','routine_name','start_time',
            'due_time','routine_position','position','mode','completed_at','completed_by','archived','catalog_key','catalog_snapshot','custody_snapshot')
    # Preserve snapshot field ordering; authorization freshness is bound below.
    if 'routine_system_key' in row.keys() and row['routine_system_key'] is not None:
        fields += ('routine_system_key',)
    if 'undo_revision' in row.keys() and row['undo_revision'] is not None:
        fields += ('undo_revision',)
    if members is None:members=[r[0] for r in c.execute('SELECT user_id FROM occurrence_users WHERE occurrence_id=? ORDER BY user_id',(row['id'],))]
    if steps is None:steps=[list(r) for r in c.execute('SELECT step,done FROM task_steps WHERE occurrence_id=? ORDER BY rowid',(row['id'],))]
    from .task_text import operational_snapshot
    values = [operational_snapshot(row[f]) if f=='catalog_snapshot' and not legacy_text else row[f] for f in fields]
    from .task_freshness import revision as task_revision
    freshness=task_revision(c,row['task_id'],members,memo=freshness_memo)
    return digest(json.dumps([values,members,steps,freshness],ensure_ascii=False,separators=(',',':')))

def matches_occurrence_revision(c,row,revision):
    # Raw presentation compatibility never bypasses the new freshness generation.
    # Pre-generation capabilities cannot establish freshness and conflict safely.
    return revision == occurrence_revision(c,row) or revision == occurrence_revision(c,row,legacy_text=True)

def public_user(row): return {k:row[k] for k in ('id','username','name','role','active','color','language','password_login','display_profile')}

def backup_to(path):
    if Path(path).resolve()==DB.resolve():raise ValueError('Backup must not overwrite live database')
    if not Path(path).exists():
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    os.chmod(path,0o600)
    with tx() as src:
        dst=sqlite3.connect(path)
        try: src.backup(dst)
        finally: dst.close()
    os.chmod(path,0o600)
