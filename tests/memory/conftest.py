from __future__ import annotations
import pytest
from sqlite3 import Connection
from app.core import database as db_module
from app.core.database import init_db, get_engine


@pytest.fixture
def tmp_chromadb(tmp_path):
    """Provides a temp directory simulating a project workspace with .chromadb/."""
    return str(tmp_path)


@pytest.fixture
def test_db(tmp_path, monkeypatch):
    """In-memory SQLite with full schema for KnowledgeGraph tests."""
    # Create in-memory database
    connection = Connection(":memory:")
    connection.row_factory = lambda cursor, row: {
        col[0]: row[i] for i, col in enumerate(cursor.description)
    }

    # Enable foreign keys
    connection.execute("PRAGMA foreign_keys = ON")

    # Initialize schema
    engine = get_engine()
    # We need to run the schema creation on our connection
    with engine.connect() as conn:
        for statement in db_module._SCHEMA.split(";"):
            stmt = statement.strip()
            if stmt:
                connection.execute(stmt)
        for key, value in db_module._DEFAULT_SETTINGS:
            connection.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (key, value),
            )
        connection.commit()

    def _get_db():
        # Return a fresh connection each time to avoid issues with transactions
        conn = Connection(":memory:")
        conn.row_factory = lambda cursor, row: {
            col[0]: row[i] for i, col in enumerate(cursor.description)
        }
        conn.execute("PRAGMA foreign_keys = ON")

        # Initialize schema on this connection too
        with engine.connect() as engine_conn:
            for statement in db_module._SCHEMA.split(";"):
                stmt = statement.strip()
                if stmt:
                    conn.execute(stmt)
            for key, value in db_module._DEFAULT_SETTINGS:
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                    (key, value),
                )
            conn.commit()

        # Insert test projects so that foreign key constraints work for both project-a and project-b
        conn.execute(
            "INSERT OR IGNORE INTO projects (uuid, name, topic, status, workspace_path) VALUES (?, ?, ?, ?, ?)",
            ("project-a", "Project A", "test", "idle", "/tmp/workspace-a"),
        )
        conn.execute(
            "INSERT OR IGNORE INTO projects (uuid, name, topic, status, workspace_path) VALUES (?, ?, ?, ?, ?)",
            ("project-b", "Project B", "test", "idle", "/tmp/workspace-b"),
        )
        conn.execute(
            "INSERT OR IGNORE INTO projects (uuid, name, topic, status, workspace_path) VALUES (?, ?, ?, ?, ?)",
            ("test-project", "Test Project", "test", "idle", "/tmp/workspace-test"),
        )
        conn.commit()

        return conn

    monkeypatch.setattr(db_module, "get_engine", lambda: engine)
    monkeypatch.setattr(db_module, "_engine", engine)
    monkeypatch.setattr("app.memory.knowledge_graph.get_db", _get_db)
    monkeypatch.setattr("app.core.database.get_db", _get_db)

    return _get_db()
