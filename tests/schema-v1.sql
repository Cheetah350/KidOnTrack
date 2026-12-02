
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
