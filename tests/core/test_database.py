from __future__ import annotations

from sqlalchemy import create_engine, text

from app.core.database import init_db


def test_init_db_creates_required_tables(tmp_path):
    db_path = tmp_path / "db.sqlite"
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    init_db(engine)

    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table'")
        ).fetchall()
        tables = {r[0] for r in rows}

    expected = {
        "projects",
        "messages",
        "agent_runs",
        "file_index",
        "settings",
        "hitl_gates",
        "kg_entities",
        "kg_relations",
    }
    assert expected.issubset(tables)


def test_init_db_inserts_default_settings(tmp_path):
    db_path = tmp_path / "db.sqlite"
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    init_db(engine)

    with engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM settings")).scalar_one()
    assert count >= 5


def test_basic_crud_project_message_agent_run(tmp_path):
    db_path = tmp_path / "db.sqlite"
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    init_db(engine)

    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT INTO projects (uuid, name, topic, status, workspace_path) VALUES (:u,:n,:t,:s,:w)"
            ),
            {"u": "p1", "n": "P1", "t": "T1", "s": "idle", "w": "/tmp/ws/p1"},
        )
        conn.execute(
            text(
                "INSERT INTO messages (uuid, project_uuid, role, content, agent_name) VALUES (:u,:p,:r,:c,:a)"
            ),
            {"u": "m1", "p": "p1", "r": "user", "c": "hello", "a": "user"},
        )
        conn.execute(
            text(
                "INSERT INTO agent_runs (uuid, project_uuid, agent_name, status, input_payload) VALUES (:u,:p,:a,:s,:i)"
            ),
            {"u": "r1", "p": "p1", "a": "deep_survey", "s": "running", "i": "{}"},
        )
        conn.commit()

        p = conn.execute(text("SELECT name FROM projects WHERE uuid='p1'"))
        m = conn.execute(text("SELECT content FROM messages WHERE uuid='m1'"))
        r = conn.execute(text("SELECT status FROM agent_runs WHERE uuid='r1'"))

        assert p.scalar_one() == "P1"
        assert m.scalar_one() == "hello"
        assert r.scalar_one() == "running"
