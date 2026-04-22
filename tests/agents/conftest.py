from __future__ import annotations

import pytest
from sqlalchemy import create_engine, text

from app.core import database as db_module
from app.core.database import init_db


@pytest.fixture
def test_db(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    init_db(engine)

    monkeypatch.setattr(db_module, "get_engine", lambda: engine)
    monkeypatch.setattr(db_module, "_engine", engine)

    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT INTO projects (uuid, name, topic, status, workspace_path) VALUES (:uuid, :name, :topic, :status, :workspace_path)"
            ),
            {
                "uuid": "test-project-uuid",
                "name": "Test Project",
                "topic": "Graph Neural Networks",
                "status": "idle",
                "workspace_path": str(tmp_path / "workspace"),
            },
        )
        conn.commit()

    return engine


@pytest.fixture
def project_uuid() -> str:
    return "test-project-uuid"
