from __future__ import annotations

import os
import sqlite3

from sqlalchemy import create_engine, event, text, Engine

from app.core.config import get_settings

_engine: Engine | None = None

_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    uuid           TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    topic          TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'idle'
                   CHECK (status IN ('idle', 'running', 'error')),
    workspace_path TEXT NOT NULL,
    deadline       TEXT,
    created_at     TEXT DEFAULT (datetime('now')),
    updated_at     TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS messages (
    uuid         TEXT PRIMARY KEY,
    project_uuid TEXT NOT NULL REFERENCES projects(uuid) ON DELETE CASCADE,
    role         TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content      TEXT NOT NULL,
    agent_name   TEXT,
    attachments  TEXT NOT NULL DEFAULT '[]',
    created_at   TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_messages_project ON messages(project_uuid, created_at DESC);

CREATE TABLE IF NOT EXISTS agent_runs (
    uuid                TEXT PRIMARY KEY,
    project_uuid        TEXT NOT NULL REFERENCES projects(uuid) ON DELETE CASCADE,
    message_uuid        TEXT REFERENCES messages(uuid),
    agent_name          TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'running'
                        CHECK (status IN ('running','completed','partial','failed','timeout')),
    input_payload       TEXT DEFAULT '{}',
    step_outputs        TEXT DEFAULT '{}',
    last_completed_step TEXT,
    output_files        TEXT DEFAULT '[]',
    result_type         TEXT CHECK (result_type IN ('success','partial','failed','unsupported')),
    error_message       TEXT,
    started_at          TEXT DEFAULT (datetime('now')),
    finished_at         TEXT
);
CREATE INDEX IF NOT EXISTS idx_runs_project ON agent_runs(project_uuid, started_at DESC);

CREATE TABLE IF NOT EXISTS runtime_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_uuid TEXT NOT NULL REFERENCES projects(uuid) ON DELETE CASCADE,
    session_id TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_runtime_sessions_project ON runtime_sessions(project_uuid, created_at DESC);

CREATE TABLE IF NOT EXISTS runtime_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_uuid TEXT NOT NULL REFERENCES projects(uuid) ON DELETE CASCADE,
    session_id TEXT NOT NULL,
    run_id TEXT NOT NULL UNIQUE,
    trace_id TEXT NOT NULL,
    agent_name TEXT NOT NULL,
    requested_agent TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    completed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_runtime_runs_project ON runtime_runs(project_uuid, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_runtime_runs_session ON runtime_runs(session_id, created_at DESC);

CREATE TABLE IF NOT EXISTS runtime_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_uuid TEXT NOT NULL REFERENCES projects(uuid) ON DELETE CASCADE,
    session_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    trace_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    event_type TEXT NOT NULL,
    agent_name TEXT NOT NULL,
    status TEXT NOT NULL,
    metadata TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_runtime_events_project ON runtime_events(project_uuid, timestamp ASC);
CREATE INDEX IF NOT EXISTS idx_runtime_events_run ON runtime_events(run_id, timestamp ASC);

CREATE TABLE IF NOT EXISTS file_index (
    uuid         TEXT PRIMARY KEY,
    project_uuid TEXT NOT NULL REFERENCES projects(uuid) ON DELETE CASCADE,
    file_path    TEXT NOT NULL,
    file_name    TEXT NOT NULL,
    file_type    TEXT NOT NULL,
    section      TEXT NOT NULL CHECK (section IN ('project_files','deliverables','figures')),
    size_bytes   INTEGER DEFAULT 0,
    created_at   TEXT DEFAULT (datetime('now')),
    UNIQUE(project_uuid, file_path)
);

CREATE TABLE IF NOT EXISTS settings (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS hitl_gates (
    uuid           TEXT PRIMARY KEY,
    project_uuid   TEXT NOT NULL REFERENCES projects(uuid) ON DELETE CASCADE,
    agent_run_uuid TEXT NOT NULL REFERENCES agent_runs(uuid),
    gate_name      TEXT NOT NULL CHECK (gate_name IN ('post_survey','post_method','post_experiment')),
    status         TEXT NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending','approved','rejected')),
    feedback       TEXT,
    decided_at     TEXT
);

CREATE TABLE IF NOT EXISTS kg_entities (
    uuid         TEXT PRIMARY KEY,
    project_uuid TEXT NOT NULL REFERENCES projects(uuid) ON DELETE CASCADE,
    entity_type  TEXT NOT NULL CHECK (entity_type IN ('paper','method','dataset','metric')),
    name         TEXT NOT NULL,
    metadata     TEXT DEFAULT '{}',
    created_at   TEXT DEFAULT (datetime('now')),
    UNIQUE(project_uuid, entity_type, name)
);

CREATE TABLE IF NOT EXISTS kg_relations (
    uuid          TEXT PRIMARY KEY,
    project_uuid  TEXT NOT NULL REFERENCES projects(uuid) ON DELETE CASCADE,
    source_uuid   TEXT NOT NULL REFERENCES kg_entities(uuid),
    target_uuid   TEXT NOT NULL REFERENCES kg_entities(uuid),
    relation_type TEXT NOT NULL CHECK (relation_type IN (
        'cites','extends','compares_against','uses_dataset','evaluates_on','implements'
    )),
    confidence    REAL DEFAULT 1.0,
    created_at    TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_kg_rel_source ON kg_relations(source_uuid);
CREATE INDEX IF NOT EXISTS idx_kg_rel_target ON kg_relations(target_uuid);
"""

_DEFAULT_SETTINGS = [
    ("llm_model_heavy", "openai/gpt-4o"),
    ("llm_model_fast", "openai/gpt-4o-mini"),
    ("llm_api_base", ""),
    ("code_exec_timeout", "300"),
    ("docker_image", "ai-researcher-ml:latest"),
    ("latex_compiler", "pdflatex"),
    ("hitl_gates_enabled", "true"),
]


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        settings = get_settings()
        db_path = os.path.join(settings.workspace_root, "data.db")
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        _engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )

        @event.listens_for(_engine, "connect")
        def _configure_sqlite_connection(dbapi_connection, _connection_record):
            dbapi_connection.execute("PRAGMA foreign_keys = ON")
            dbapi_connection.execute("PRAGMA busy_timeout = 30000")
            dbapi_connection.execute("PRAGMA journal_mode = WAL")

    return _engine


def init_db(engine: Engine | None = None) -> None:
    engine = engine or get_engine()
    with engine.begin() as conn:
        for statement in _SCHEMA.split(";"):
            stmt = statement.strip()
            if stmt:
                conn.execute(text(stmt))
        for key, value in _DEFAULT_SETTINGS:
            conn.execute(
                text("INSERT OR IGNORE INTO settings (key, value) VALUES (:k, :v)"),
                {"k": key, "v": value},
            )

    db_path = engine.url.database
    with sqlite3.connect(db_path, timeout=30) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA journal_mode = WAL")
        project_columns = [row[1] for row in conn.execute("PRAGMA table_info(projects)").fetchall()]
        if "deadline" not in project_columns:
            conn.execute("ALTER TABLE projects ADD COLUMN deadline TEXT")
        message_columns = [row[1] for row in conn.execute("PRAGMA table_info(messages)").fetchall()]
        if "attachments" not in message_columns:
            conn.execute("ALTER TABLE messages ADD COLUMN attachments TEXT NOT NULL DEFAULT '[]'")
        conn.commit()


def get_db():
    """Return a raw connection for direct SQL queries."""
    engine = get_engine()
    db_path = engine.url.database
    conn = sqlite3.connect(
        db_path,
        check_same_thread=False,
        timeout=30,
        isolation_level=None,
    )
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.row_factory = _dict_factory
    return conn


def _dict_factory(cursor, row):
    return {col[0]: row[i] for i, col in enumerate(cursor.description)}
