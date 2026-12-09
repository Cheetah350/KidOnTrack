"""Bounded, transactional generation for task authorization inputs."""


def migrate(c):
    c.execute('CREATE TABLE IF NOT EXISTS task_policy_versions(task_id INTEGER PRIMARY KEY, version INTEGER NOT NULL)')
    # Fixed SQL fragments only; no external identifiers or values are interpolated.
    bump = ('INSERT INTO task_policy_versions(task_id,version) VALUES({task},1) '  # nosec B608
            'ON CONFLICT(task_id) DO UPDATE SET version=version+1;')
    for table, condition in (
        ('assignments', 'OLD.user_id IS NOT NEW.user_id'),
        ('task_context', 'OLD.child_id IS NOT NEW.child_id OR OLD.home_id IS NOT NEW.home_id'),
        ('task_options', "json_remove(OLD.data,'$.manual_text_variants','$.manual_text_revision') IS NOT "
                         "json_remove(NEW.data,'$.manual_text_variants','$.manual_text_revision')"),
    ):
        for action, row in (('INSERT','NEW'),('DELETE','OLD')):
            # A row containing only manual presentation data is not an operational edit.
            when = (f" WHEN json_remove({row}.data,'$.manual_text_variants','$.manual_text_revision')<>'{{}}'"
                    if table=='task_options' else '')
            c.execute(f'CREATE TRIGGER IF NOT EXISTS kot_task_policy_{table}_{action.lower()} '
                      f'AFTER {action} ON {table}{when} BEGIN '
                      + bump.format(task=row+'.task_id') + ' END')
        c.execute(f'CREATE TRIGGER IF NOT EXISTS kot_task_policy_{table}_update AFTER UPDATE ON {table} '
                  f'WHEN OLD.task_id IS NOT NEW.task_id OR {condition} BEGIN '
                  + bump.format(task='OLD.task_id')
                  + ' INSERT INTO task_policy_versions(task_id,version) SELECT NEW.task_id,1 '
                    'WHERE OLD.task_id IS NOT NEW.task_id ON CONFLICT(task_id) DO UPDATE SET version=version+1; END')
    c.execute('''CREATE TRIGGER IF NOT EXISTS kot_task_policy_tasks_update AFTER UPDATE ON tasks
        WHEN OLD.routine_id IS NOT NEW.routine_id OR OLD.title IS NOT NEW.title
          OR OLD.description IS NOT NEW.description OR OLD.due_time IS NOT NEW.due_time
          OR OLD.recurrence IS NOT NEW.recurrence OR OLD.days IS NOT NEW.days
          OR OLD.start_date IS NOT NEW.start_date OR OLD.end_date IS NOT NEW.end_date
          OR OLD.mode IS NOT NEW.mode OR OLD.position IS NOT NEW.position
          OR OLD.active IS NOT NEW.active OR OLD.catalog_key IS NOT NEW.catalog_key
          OR OLD.personal_owner IS NOT NEW.personal_owner
        BEGIN INSERT INTO task_policy_versions(task_id,version) VALUES(NEW.id,1)
        ON CONFLICT(task_id) DO UPDATE SET version=version+1; END''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS kot_task_policy_routine_update AFTER UPDATE ON routines
        WHEN OLD.name IS NOT NEW.name OR OLD.start_time IS NOT NEW.start_time
          OR OLD.position IS NOT NEW.position OR OLD.active IS NOT NEW.active
          OR OLD.system_key IS NOT NEW.system_key
        BEGIN INSERT INTO task_policy_versions(task_id,version) SELECT id,1 FROM tasks WHERE routine_id=NEW.id
        ON CONFLICT(task_id) DO UPDATE SET version=version+1; END''')


def revision(c,task_id,members):
    row=c.execute('SELECT version FROM task_policy_versions WHERE task_id=?',(task_id,)).fetchone()
    # A home-scoped ordinary task also depends on the child's custody journal.
    from .custody_history import child_revision
    scoped=[(uid,child_revision(c,uid)) for uid, in c.execute(
        'SELECT child_id FROM task_context WHERE task_id=? ORDER BY child_id',(task_id,)) if uid in members]
    return ['task-policy-v1',row[0] if row else 0,scoped]
