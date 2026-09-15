-- PC Agent SQL Schema (SQLite)

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS preferences (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS instruction_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    instruction TEXT NOT NULL,
    result      TEXT NOT NULL,
    source      TEXT NOT NULL DEFAULT 'manual',
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scheduled_tasks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL DEFAULT '',
    instruction     TEXT NOT NULL,
    schedule_type   TEXT NOT NULL CHECK(schedule_type IN ('once', 'daily', 'weekly', 'interval')),
    schedule_value  TEXT NOT NULL,
    enabled         INTEGER NOT NULL DEFAULT 1,
    auto_confirm    INTEGER NOT NULL DEFAULT 0,
    last_run_at     TEXT,
    next_run_at     TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_next_run
    ON scheduled_tasks(enabled, next_run_at);

CREATE TABLE IF NOT EXISTS task_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id     INTEGER NOT NULL,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    status      TEXT NOT NULL CHECK(status IN ('running', 'ok', 'error', 'skipped')),
    result      TEXT,
    FOREIGN KEY(task_id) REFERENCES scheduled_tasks(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_task_runs_task
    ON task_runs(task_id, started_at DESC);

CREATE TABLE IF NOT EXISTS learned_facts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    fact_type    TEXT NOT NULL,
    key          TEXT NOT NULL,
    value        TEXT NOT NULL,
    confidence   REAL NOT NULL DEFAULT 1.0,
    hit_count    INTEGER NOT NULL DEFAULT 1,
    last_used_at TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    UNIQUE(fact_type, key)
);

CREATE TABLE IF NOT EXISTS usage_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tool_name   TEXT,
    path_used   TEXT,
    instruction TEXT NOT NULL,
    success     INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_learned_type ON learned_facts(fact_type, hit_count DESC);
CREATE INDEX IF NOT EXISTS idx_usage_path ON usage_log(path_used, created_at DESC);

-- Proaktif tetikleyiciler: bir klasorde degisiklik olunca talimat calistir
CREATE TABLE IF NOT EXISTS watches (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL DEFAULT '',
    path          TEXT NOT NULL,
    events        TEXT NOT NULL DEFAULT 'created,modified',
    patterns      TEXT NOT NULL DEFAULT '*',
    instruction   TEXT NOT NULL,
    recursive     INTEGER NOT NULL DEFAULT 0,
    enabled       INTEGER NOT NULL DEFAULT 1,
    debounce_secs INTEGER NOT NULL DEFAULT 5,
    auto_confirm  INTEGER NOT NULL DEFAULT 0,
    last_fired_at TEXT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_watches_enabled ON watches(enabled);

-- Yerel dosya zekasi: belge parcalari + embedding (anlamsal arama)
CREATE TABLE IF NOT EXISTS doc_chunks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    path        TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    content     TEXT NOT NULL,
    embedding   TEXT NOT NULL,
    mtime       REAL,
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_doc_chunks_path ON doc_chunks(path);

CREATE TABLE IF NOT EXISTS clipboard_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    text        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_clip_history_id ON clipboard_history(id DESC);
