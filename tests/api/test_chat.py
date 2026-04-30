from __future__ import annotations

import io
import json
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.api.routers.chat import _prepare_attachments
from app.core.database import get_db


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_health(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@patch("app.api.routers.chat.run_agent")
def test_chat_stream(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({"type": "log", "text": "⟳ Starting @deep_survey (mode: execute)..."})
        yield json.dumps({"type": "log", "text": "⟳ Step: parse_intent"})
        yield json.dumps({"type": "log", "text": "✓ deep_survey success"})
        yield json.dumps({"type": "result", "text": "stub result"})

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "Stream Chat", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    response = client.post(
        "/api/chat",
        json={
            "agent_key": "deep_survey",
            "message": "quantum computing",
            "project_uuid": project_uuid,
        },
    )
    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    body = response.text
    assert "Starting @deep_survey" in body
    assert "parse_intent" in body


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_error(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        raise RuntimeError("Simulated failure")
        yield ""

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "Stream Chat Error", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    response = client.post(
        "/api/chat",
        json={
            "agent_key": "deep_survey",
            "message": "test",
            "project_uuid": project_uuid,
        },
    )
    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    body = response.text
    assert "Error" in body or "Simulated failure" in body


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_accepts_attachment_only_message(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({"type": "result", "text": "stub result"})

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "Attachment Only", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    response = client.post(
        "/api/chat",
        data={
            "agent_key": "deep_survey",
            "message": "",
            "project_uuid": project_uuid,
            "mode": "ask",
        },
        files=[
            ("attachments", ("notes.txt", io.BytesIO(b"hello attachment"), "text/plain")),
        ],
    )

    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_rejects_oversize_attachment(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({"type": "result", "text": "stub result"})

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "Oversize Attachment", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    response = client.post(
        "/api/chat",
        data={
            "agent_key": "deep_survey",
            "message": "hello",
            "project_uuid": project_uuid,
            "mode": "ask",
        },
        files=[
            (
                "attachments",
                ("large.txt", io.BytesIO(b"a" * (10 * 1024 * 1024 + 1)), "text/plain"),
            ),
        ],
    )

    assert response.status_code == 413
    assert response.json()["detail"] == "Attachment exceeds 10MB limit"


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_persists_attachment_metadata_and_file(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({"type": "result", "text": "stub result"})

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "Persist Attachments", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    response = client.post(
        "/api/chat",
        data={
            "agent_key": "deep_survey",
            "message": "see attachment",
            "project_uuid": project_uuid,
            "mode": "ask",
        },
        files=[
            ("attachments", ("paper.pdf", io.BytesIO(b"%PDF-1.4\nmock"), "application/pdf")),
        ],
    )

    assert response.status_code == 200

    db = get_db()
    message_row = db.execute(
        "SELECT content, attachments FROM messages WHERE project_uuid=? AND role='user' ORDER BY rowid DESC LIMIT 1",
        (project_uuid,),
    ).fetchone()
    db.close()

    assert message_row is not None
    assert message_row["content"] == "see attachment"

    attachments = json.loads(message_row["attachments"])
    assert attachments == [
        {
            "name": "paper.pdf",
            "path": "user_data/paper.pdf",
            "preview_kind": "pdf",
            "size": len(b"%PDF-1.4\nmock"),
        }
    ]

    uploaded = Path("workspaces") / project_uuid / "user_data" / "paper.pdf"
    assert uploaded.exists()
    assert uploaded.read_bytes() == b"%PDF-1.4\nmock"

    project_response = client.get(f"/api/projects/{project_uuid}")
    assert project_response.status_code == 200
    messages = project_response.json()["messages"]
    user_message = next(message for message in messages if message["role"] == "user")
    assert user_message["attachments"] == attachments


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_uses_unique_name_for_colliding_attachment(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({"type": "result", "text": "stub result"})

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "Colliding Attachments", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    first_response = client.post(
        "/api/chat",
        data={
            "agent_key": "deep_survey",
            "message": "first file",
            "project_uuid": project_uuid,
            "mode": "ask",
        },
        files=[
            ("attachments", ("paper.pdf", io.BytesIO(b"first"), "application/pdf")),
        ],
    )
    assert first_response.status_code == 200

    second_response = client.post(
        "/api/chat",
        data={
            "agent_key": "deep_survey",
            "message": "second file",
            "project_uuid": project_uuid,
            "mode": "ask",
        },
        files=[
            ("attachments", ("paper.pdf", io.BytesIO(b"second"), "application/pdf")),
        ],
    )
    assert second_response.status_code == 200

    db = get_db()
    rows = db.execute(
        "SELECT content, attachments FROM messages WHERE project_uuid=? AND role='user' ORDER BY rowid ASC",
        (project_uuid,),
    ).fetchall()
    db.close()

    first_attachments = json.loads(rows[-2]["attachments"])
    second_attachments = json.loads(rows[-1]["attachments"])

    assert first_attachments[0]["path"] == "user_data/paper.pdf"
    assert second_attachments[0]["path"] == "user_data/paper-1.pdf"

    first_uploaded = Path("workspaces") / project_uuid / "user_data" / "paper.pdf"
    second_uploaded = Path("workspaces") / project_uuid / "user_data" / "paper-1.pdf"
    assert first_uploaded.read_bytes() == b"first"
    assert second_uploaded.read_bytes() == b"second"


def test_prepare_attachments_uses_unique_names_within_same_request(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)

    attachments, prepared_files = _prepare_attachments(
        str(uuid.uuid4()),
        [
            SimpleNamespace(filename="paper.pdf", file=io.BytesIO(b"first")),
            SimpleNamespace(filename="paper.pdf", file=io.BytesIO(b"second")),
        ],
    )

    assert [attachment["path"] for attachment in attachments] == [
        "user_data/paper.pdf",
        "user_data/paper-1.pdf",
    ]
    assert [path.name for path, _ in prepared_files] == ["paper.pdf", "paper-1.pdf"]


@patch("app.api.routers.chat.persist_message", side_effect=RuntimeError("db write failed"))
@patch("app.api.routers.chat.run_agent")
def test_chat_stream_does_not_write_file_when_message_persist_fails(mock_run_agent, _mock_persist_message, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({"type": "result", "text": "stub result"})

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "Persist Failure", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    with pytest.raises(RuntimeError, match="db write failed"):
        client.post(
            "/api/chat",
            data={
                "agent_key": "deep_survey",
                "message": "see attachment",
                "project_uuid": project_uuid,
                "mode": "ask",
            },
            files=[
                ("attachments", ("paper.pdf", io.BytesIO(b"%PDF-1.4\nmock"), "application/pdf")),
            ],
        )

    uploaded = Path("workspaces") / project_uuid / "user_data" / "paper.pdf"
    assert not uploaded.exists()
