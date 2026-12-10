"""Transactional generations of stay admission inputs, scoped to each child.

A task can disappear without changing its own configuration. Retain the
planning generation even when a stay is removed or changes kind. Date-wide
child scope is conservative: multi-day/recurring stays can overlap other days.
"""


def migrate(c):
    c.execute('''CREATE TABLE IF NOT EXISTS stay_policy_versions(
        child_id INTEGER PRIMARY KEY, version INTEGER NOT NULL)''')
    c.execute('''INSERT OR IGNORE INTO stay_policy_versions(child_id,version)
        SELECT DISTINCT child_id,1 FROM events
        WHERE json_extract(data,'$.kind') IN ('camp','trip','stage')''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS kot_stay_series_insert AFTER INSERT ON events
        WHEN json_extract(NEW.data,'$.kind') IN ('camp','trip','stage')
        BEGIN INSERT INTO stay_policy_versions VALUES(NEW.child_id,1)
        ON CONFLICT(child_id) DO UPDATE SET version=version+1; END''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS kot_stay_series_update AFTER UPDATE ON events
        WHEN (OLD.data IS NOT NEW.data OR OLD.archived IS NOT NEW.archived)
        AND (json_extract(OLD.data,'$.kind') IN ('camp','trip','stage')
             OR json_extract(NEW.data,'$.kind') IN ('camp','trip','stage'))
        BEGIN INSERT INTO stay_policy_versions VALUES(NEW.child_id,1)
        ON CONFLICT(child_id) DO UPDATE SET version=version+1; END''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS kot_stay_series_delete BEFORE DELETE ON events
        WHEN json_extract(OLD.data,'$.kind') IN ('camp','trip','stage')
        BEGIN INSERT INTO stay_policy_versions VALUES(OLD.child_id,1)
        ON CONFLICT(child_id) DO UPDATE SET version=version+1; END''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS kot_stay_override_insert AFTER INSERT ON event_overrides
        BEGIN INSERT INTO stay_policy_versions SELECT child_id,1 FROM events WHERE id=NEW.event_id
        AND json_extract(data,'$.kind') IN ('camp','trip','stage')
        ON CONFLICT(child_id) DO UPDATE SET version=version+1; END''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS kot_stay_override_update AFTER UPDATE ON event_overrides
        WHEN OLD.data IS NOT NEW.data OR OLD.day IS NOT NEW.day OR OLD.event_id IS NOT NEW.event_id
        BEGIN INSERT INTO stay_policy_versions SELECT DISTINCT child_id,1 FROM events
        WHERE id IN (OLD.event_id,NEW.event_id) AND json_extract(data,'$.kind') IN ('camp','trip','stage')
        ON CONFLICT(child_id) DO UPDATE SET version=version+1; END''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS kot_stay_override_delete BEFORE DELETE ON event_overrides
        BEGIN INSERT INTO stay_policy_versions SELECT child_id,1 FROM events WHERE id=OLD.event_id
        AND json_extract(data,'$.kind') IN ('camp','trip','stage')
        ON CONFLICT(child_id) DO UPDATE SET version=version+1; END''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS kot_stay_options_insert AFTER INSERT ON event_options
        WHEN COALESCE(json_extract(NEW.data,'$.routine'),'normal')<>'normal'
        BEGIN INSERT INTO stay_policy_versions SELECT child_id,1 FROM events WHERE id=NEW.event_id
        AND json_extract(data,'$.kind') IN ('camp','trip','stage')
        ON CONFLICT(child_id) DO UPDATE SET version=version+1; END''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS kot_stay_options_update AFTER UPDATE ON event_options
        WHEN COALESCE(json_extract(OLD.data,'$.routine'),'normal') IS NOT
             COALESCE(json_extract(NEW.data,'$.routine'),'normal') OR OLD.event_id IS NOT NEW.event_id
        BEGIN INSERT INTO stay_policy_versions SELECT DISTINCT child_id,1 FROM events
        WHERE id IN (OLD.event_id,NEW.event_id) AND json_extract(data,'$.kind') IN ('camp','trip','stage')
        ON CONFLICT(child_id) DO UPDATE SET version=version+1; END''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS kot_stay_options_delete BEFORE DELETE ON event_options
        WHEN COALESCE(json_extract(OLD.data,'$.routine'),'normal')<>'normal'
        BEGIN INSERT INTO stay_policy_versions SELECT child_id,1 FROM events WHERE id=OLD.event_id
        AND json_extract(data,'$.kind') IN ('camp','trip','stage')
        ON CONFLICT(child_id) DO UPDATE SET version=version+1; END''')


def revision(c, uid):
    row=c.execute('SELECT version FROM stay_policy_versions WHERE child_id=?',(uid,)).fetchone()
    if row is None:
        return [0,0]
    # Stay admission also uses custody at task due time and occurrence start.
    # Use the same indexed context dependency as readiness, including school
    # anchors, rather than scanning any child's historical event rows.
    from .custody_history import context_revision
    return [row[0],context_revision(c,uid)]
