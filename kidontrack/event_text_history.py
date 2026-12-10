"""Presentation checkpoints independent of operational series revisions."""


def migrate(c, now):
    c.execute('''CREATE TABLE IF NOT EXISTS event_text_checkpoints(
        id INTEGER PRIMARY KEY,event_id INTEGER NOT NULL REFERENCES events(id),
        series_revision INTEGER NOT NULL REFERENCES series_versions(id),
        history_id INTEGER NOT NULL,changed TEXT NOT NULL,action TEXT NOT NULL,day TEXT)''')
    c.execute('CREATE INDEX IF NOT EXISTS event_text_checkpoint_event ON event_text_checkpoints(event_id,id)')
    c.execute('CREATE INDEX IF NOT EXISTS event_text_checkpoint_series ON event_text_checkpoints(event_id,series_revision,action)')
    c.execute('CREATE INDEX IF NOT EXISTS history_text_scope ON history_log(entity,entity_id,child_id,action,id)')
    # Record what is known at migration, not what might have been displayed earlier.
    c.execute('''INSERT INTO event_text_checkpoints(event_id,series_revision,history_id,changed,action,day)
        SELECT e.id,(SELECT MAX(id) FROM series_versions WHERE event_id=e.id),
        COALESCE((SELECT MAX(id) FROM history_log),0),?,'presentation_baseline',NULL
        FROM events e WHERE EXISTS(SELECT 1 FROM series_versions WHERE event_id=e.id)
        AND NOT EXISTS(SELECT 1 FROM event_text_checkpoints WHERE event_id=e.id)''',(now,))
    c.execute('''CREATE TRIGGER IF NOT EXISTS event_text_checkpoint_series_insert AFTER INSERT ON series_versions
        BEGIN INSERT INTO event_text_checkpoints(event_id,series_revision,history_id,changed,action,day)
        VALUES(NEW.event_id,NEW.id,COALESCE((SELECT MAX(id) FROM history_log),0),NEW.changed,NEW.action,NEW.day); END''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS event_text_checkpoint_manual_insert AFTER INSERT ON history_log
        WHEN NEW.entity IN ('event_text','occurrence_text')
        BEGIN INSERT INTO event_text_checkpoints(event_id,series_revision,history_id,changed,action,day)
        SELECT NEW.entity_id,MAX(id),NEW.id,NEW.changed,'manual_text',
        CASE WHEN NEW.entity='occurrence_text' THEN NEW.action ELSE NULL END
        FROM series_versions WHERE event_id=NEW.entity_id HAVING COUNT(*)>0; END''')


def versions(c, event_id, limit=100, *, before=None, before_series=None):
    """Exclusive checkpoint cursor, then a separate legacy series cursor."""
    if before is not None and before_series is not None:
        raise ValueError('Ambiguous history cursor')
    rows=[]
    if before_series is None:
        rows=[dict(r) for r in c.execute('''SELECT series_revision AS id,id AS presentation_revision,changed,action,day
            FROM event_text_checkpoints WHERE event_id=? AND event_text_checkpoints.id<=?
            ORDER BY event_text_checkpoints.id DESC LIMIT ?''',(event_id,before-1 if before is not None else 2**63-1,limit))]
    if len(rows)<limit:
        rows.extend(dict(r) for r in c.execute('''SELECT v.id,NULL AS presentation_revision,v.changed,v.action,v.day
            FROM series_versions v WHERE v.event_id=? AND v.id<=? AND NOT EXISTS(
                SELECT 1 FROM event_text_checkpoints p WHERE p.event_id=v.event_id
                AND p.series_revision=v.id AND p.action NOT IN ('presentation_baseline','manual_text'))
            ORDER BY v.id DESC LIMIT ?''',(event_id,before_series-1 if before_series is not None else 2**63-1,limit-len(rows))))
    return rows


def cutoff(c, event_id, series_revision, presentation_revision):
    row=c.execute('''SELECT history_id FROM event_text_checkpoints
        WHERE event_id=? AND series_revision=? AND id=?''',
        (event_id,series_revision,presentation_revision)).fetchone()
    return row[0] if row else None
