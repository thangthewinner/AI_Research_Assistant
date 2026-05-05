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


def test_allows_cors_for_127_frontend_origin(client: TestClient) -> None:
    response = client.options(
        "/api/projects",
        headers={
            "Origin": "http://127.0.0.1:3000",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:3000"


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_passes_csv_attachment_metadata_to_backend(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({"type": "result", "text": "stub result"})

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "CSV Attachments", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    response = client.post(
        "/api/chat",
        data={
            "agent_key": "",
            "message": "EDA data tôi vừa gửi lên",
            "project_uuid": project_uuid,
        },
        files=[
            ("attachments", ("users.csv", io.BytesIO(b"id\n1\n"), "text/csv")),
            ("attachments", ("ratings.csv", io.BytesIO(b"user_id,item_id\n1,2\n"), "text/csv")),
        ],
    )

    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    assert mock_run_agent.call_args.args == (
        "data_analysis",
        "EDA data tôi vừa gửi lên",
        project_uuid,
        "./workspaces",
    )
    assert mock_run_agent.call_args.kwargs["extra_context"]["chat_attachments"] == [
        {
            "name": "users.csv",
            "path": "user_data/users.csv",
            "preview_kind": "text",
            "size": len(b"id\n1\n"),
        },
        {
            "name": "ratings.csv",
            "path": "user_data/ratings.csv",
            "preview_kind": "text",
            "size": len(b"user_id,item_id\n1,2\n"),
        },
    ]


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_routes_attachment_only_csv_request_to_data_analysis(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({"type": "result", "text": "stub result"})

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "CSV Routed Attachments", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    response = client.post(
        "/api/chat",
        data={
            "agent_key": "",
            "message": "",
            "project_uuid": project_uuid,
        },
        files=[
            ("attachments", ("users.csv", io.BytesIO(b"id\n1\n"), "text/csv")),
            ("attachments", ("ratings.csv", io.BytesIO(b"user_id,item_id\n1,2\n"), "text/csv")),
        ],
    )

    assert response.status_code == 200
    assert mock_run_agent.call_args.args == (
        "data_analysis",
        "",
        project_uuid,
        "./workspaces",
    )

    db = get_db()
    assistant_row = db.execute(
        "SELECT agent_name FROM messages WHERE project_uuid=? AND role='assistant' ORDER BY rowid DESC LIMIT 1",
        (project_uuid,),
    ).fetchone()
    db.close()

    assert assistant_row is not None
    assert assistant_row["agent_name"] == "data_analysis"


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_routes_attachment_only_xlsx_request_to_data_analysis(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({"type": "result", "text": "stub result"})

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "XLSX Routed Attachments", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    response = client.post(
        "/api/chat",
        data={
            "agent_key": "",
            "message": "",
            "project_uuid": project_uuid,
        },
        files=[
            ("attachments", ("items.xlsx", io.BytesIO(b"fake-xlsx"), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
        ],
    )

    assert response.status_code == 200
    assert mock_run_agent.call_args.args == (
        "data_analysis",
        "",
        project_uuid,
        "./workspaces",
    )

    db = get_db()
    assistant_row = db.execute(
        "SELECT agent_name FROM messages WHERE project_uuid=? AND role='assistant' ORDER BY rowid DESC LIMIT 1",
        (project_uuid,),
    ).fetchone()
    db.close()

    assert assistant_row is not None
    assert assistant_row["agent_name"] == "data_analysis"


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_explicit_data_analysis_pdf_only_returns_clear_result(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps(
            {
                "type": "result",
                "text": "PDF input cannot be analyzed by data_analysis directly.",
                "status": "unsupported",
                "agent": "data_analysis",
            }
        )

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "PDF Routed Attachments", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    response = client.post(
        "/api/chat",
        data={
            "agent_key": "data_analysis",
            "message": "analyze this pdf",
            "project_uuid": project_uuid,
        },
        files=[
            ("attachments", ("paper.pdf", io.BytesIO(b"%PDF-1.4\nmock"), "application/pdf")),
        ],
    )

    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    assert "PDF input cannot be analyzed by data_analysis directly." in response.text
    assert mock_run_agent.call_args.args == (
        "data_analysis",
        "analyze this pdf",
        project_uuid,
        "./workspaces",
    )

    db = get_db()
    assistant_row = db.execute(
        "SELECT content, agent_name FROM messages WHERE project_uuid=? AND role='assistant' ORDER BY rowid DESC LIMIT 1",
        (project_uuid,),
    ).fetchone()
    db.close()

    assert assistant_row is not None
    assert assistant_row["content"] == "PDF input cannot be analyzed by data_analysis directly."
    assert assistant_row["agent_name"] == "data_analysis"


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_routes_followup_to_data_analysis_from_historical_csv_context(mock_run_agent, client: TestClient) -> None:
    async def initial_generator():
        yield json.dumps({"type": "result", "text": "initial result"})

    async def followup_generator():
        yield json.dumps({"type": "result", "text": "deep result"})

    mock_run_agent.side_effect = [initial_generator(), followup_generator()]

    create_response = client.post(
        "/api/projects",
        json={"name": "Followup Data", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    first_response = client.post(
        "/api/chat",
        data={
            "agent_key": "",
            "message": "EDA data tôi vừa gửi lên",
            "project_uuid": project_uuid,
        },
        files=[
            ("attachments", ("ratings.csv", io.BytesIO(b"user_id,item_id\n1,2\n"), "text/csv")),
        ],
    )
    assert first_response.status_code == 200

    response = client.post(
        "/api/chat",
        json={
            "agent_key": "",
            "message": "phân tích sâu hơn mối quan hệ giữa các biến",
            "project_uuid": project_uuid,
        },
    )

    assert response.status_code == 200
    assert mock_run_agent.call_args.args == (
        "data_analysis",
        "phân tích sâu hơn mối quan hệ giữa các biến",
        project_uuid,
        "./workspaces",
    )
    assert mock_run_agent.call_args.kwargs["extra_context"]["routing"]["agent_name"] == "data_analysis"
    assert mock_run_agent.call_args.kwargs["extra_context"]["historical_attachments"] == [
        {
            "name": "ratings.csv",
            "path": "user_data/ratings.csv",
            "preview_kind": "text",
            "size": len(b"user_id,item_id\n1,2\n"),
        }
    ]


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_routes_regression_followup_to_data_analysis_from_historical_csv_context(mock_run_agent, client: TestClient) -> None:
    async def initial_generator():
        yield json.dumps({"type": "result", "text": "initial result"})

    async def followup_generator():
        yield json.dumps({"type": "result", "text": "regression result"})

    mock_run_agent.side_effect = [initial_generator(), followup_generator()]

    create_response = client.post(
        "/api/projects",
        json={"name": "Regression Followup Data", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    first_response = client.post(
        "/api/chat",
        data={
            "agent_key": "",
            "message": "EDA data tôi vừa gửi lên",
            "project_uuid": project_uuid,
        },
        files=[
            ("attachments", ("ratings.csv", io.BytesIO(b"user_id,item_id\n1,2\n"), "text/csv")),
        ],
    )
    assert first_response.status_code == 200

    response = client.post(
        "/api/chat",
        json={
            "agent_key": "",
            "message": "chạy linear regression cho data này",
            "project_uuid": project_uuid,
        },
    )

    assert response.status_code == 200
    assert mock_run_agent.call_args.args == (
        "data_analysis",
        "chạy linear regression cho data này",
        project_uuid,
        "./workspaces",
    )
    assert mock_run_agent.call_args.kwargs["extra_context"]["routing"]["agent_name"] == "data_analysis"
    assert mock_run_agent.call_args.kwargs["extra_context"]["historical_attachments"] == [
        {
            "name": "ratings.csv",
            "path": "user_data/ratings.csv",
            "preview_kind": "text",
            "size": len(b"user_id,item_id\n1,2\n"),
        }
    ]


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_does_not_route_unrelated_followup_from_prior_csv_context(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({"type": "result", "text": "plain result"})

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "Plain Followup", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    first_response = client.post(
        "/api/chat",
        data={
            "agent_key": "",
            "message": "EDA data tôi vừa gửi lên",
            "project_uuid": project_uuid,
        },
        files=[
            ("attachments", ("ratings.csv", io.BytesIO(b"user_id,item_id\n1,2\n"), "text/csv")),
        ],
    )
    assert first_response.status_code == 200

    response = client.post(
        "/api/chat",
        json={
            "agent_key": "",
            "message": "What is overfitting?",
            "project_uuid": project_uuid,
        },
    )

    assert response.status_code == 200
    assert mock_run_agent.call_args.kwargs["extra_context"]["routing"]["agent_name"] is None


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_calls_backend_without_mode(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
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
    assert mock_run_agent.call_args.args == (
        "deep_survey",
        "quantum computing",
        project_uuid,
        "./workspaces",
    )


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_keeps_explicit_agent_with_csv_attachments(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({"type": "result", "text": "survey result"})

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "Explicit Agent With CSV", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    response = client.post(
        "/api/chat",
        data={
            "agent_key": "deep_survey",
            "message": "survey this dataset for related papers",
            "project_uuid": project_uuid,
        },
        files=[
            ("attachments", ("users.csv", io.BytesIO(b"id\n1\n"), "text/csv")),
            ("attachments", ("ratings.csv", io.BytesIO(b"user_id,item_id\n1,2\n"), "text/csv")),
        ],
    )

    assert response.status_code == 200
    assert mock_run_agent.call_args.args == (
        "deep_survey",
        "survey this dataset for related papers",
        project_uuid,
        "./workspaces",
    )
    assert mock_run_agent.call_args.kwargs["extra_context"]["routing"]["agent_name"] == "deep_survey"

    db = get_db()
    assistant_row = db.execute(
        "SELECT agent_name FROM messages WHERE project_uuid=? AND role='assistant' ORDER BY rowid DESC LIMIT 1",
        (project_uuid,),
    ).fetchone()
    db.close()

    assert assistant_row is not None
    assert assistant_row["agent_name"] == "deep_survey"


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_keeps_empty_agent_key_for_plain_chat(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({"type": "result", "text": "stub result"})

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "Plain Chat", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    response = client.post(
        "/api/chat",
        json={
            "agent_key": "",
            "message": "What is overfitting?",
            "project_uuid": project_uuid,
        },
    )

    assert response.status_code == 200
    assert mock_run_agent.call_args.args == (
        "",
        "What is overfitting?",
        project_uuid,
        "./workspaces",
    )


@patch("app.api.routers.chat.run_pipeline")
def test_pipeline_stream_builds_steps_without_mode(mock_run_pipeline, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({"type": "result", "text": "pipeline ok"})

    mock_run_pipeline.return_value = mock_generator()

    response = client.post(
        "/api/chat/pipeline",
        json={
            "project_uuid": client.post("/api/projects", json={"name": "Pipeline", "topic": "Test"}).json()["uuid"],
            "steps": [
                {"agent_key": "deep_survey", "message": "survey graph transformers"},
                {"agent_key": "paper_writing", "message": "write summary"},
            ],
        },
    )

    assert response.status_code == 200
    steps = mock_run_pipeline.call_args.args[1]
    assert [(step.agent_name, step.task_input) for step in steps] == [
        ("deep_survey", "survey graph transformers"),
        ("paper_writing", "write summary"),
    ]


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_persists_routed_agent_name_for_assistant_message(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({"type": "result", "text": "survey result"})

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "Persist Routed Agent", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    response = client.post(
        "/api/chat",
        json={
            "agent_key": "",
            "message": "Please survey recent papers on graph transformers",
            "project_uuid": project_uuid,
        },
    )

    assert response.status_code == 200

    db = get_db()
    assistant_row = db.execute(
        "SELECT content, agent_name FROM messages WHERE project_uuid=? AND role='assistant' ORDER BY rowid DESC LIMIT 1",
        (project_uuid,),
    ).fetchone()
    db.close()

    assert assistant_row is not None
    assert assistant_row["content"] == "survey result"
    assert assistant_row["agent_name"] == "deep_survey"


@patch("app.api.routers.chat.run_agent")
def test_chat_stream(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps(
            {
                "type": "log",
                "kind": "operate",
                "title": "Starting agent run",
                "detail": "Preparing @deep_survey for execution.",
                "text": "Starting agent run — Preparing @deep_survey for execution.",
                "timestamp": "2026-05-01T00:00:00Z",
                "agent": "deep_survey",
                "step": "start",
                "step_number": 0,
                "total_steps": 4,
            }
        )
        yield json.dumps(
            {
                "type": "log",
                "kind": "analyze",
                "title": "Parsed request intent",
                "detail": "The system identified the request type and selected the execution path.",
                "text": "Parsed request intent — The system identified the request type and selected the execution path.",
                "timestamp": "2026-05-01T00:00:00Z",
                "agent": "deep_survey",
                "step": "parse_intent",
                "step_number": 1,
                "total_steps": 4,
            }
        )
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
    assert '"kind": "operate"' in body
    assert '"title": "Parsed request intent"' in body
    assert '"step": "parse_intent"' in body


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
def test_chat_stream_accepts_attachment_only_message_with_empty_agent_key(mock_run_agent, client: TestClient) -> None:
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
            "agent_key": "",
            "message": "",
            "project_uuid": project_uuid,
        },
        files=[
            ("attachments", ("notes.txt", io.BytesIO(b"hello attachment"), "text/plain")),
        ],
    )

    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    assert mock_run_agent.call_args.args == (
        "",
        "",
        project_uuid,
        "./workspaces",
    )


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
            },
            files=[
                ("attachments", ("paper.pdf", io.BytesIO(b"%PDF-1.4\nmock"), "application/pdf")),
            ],
        )



@patch("app.api.routers.chat.run_agent")
def test_chat_stream_pdf_with_data_analysis_surfaces_unsupported_result(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({
            "type": "result",
            "text": "PDF input cannot be analyzed by data_analysis directly.",
        })

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "PDF Analysis Unsupported", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    response = client.post(
        "/api/chat",
        data={
            "agent_key": "data_analysis",
            "message": "analyze this",
            "project_uuid": project_uuid,
        },
        files=[
            ("attachments", ("paper.pdf", io.BytesIO(b"%PDF-1.4\nmock"), "application/pdf")),
        ],
    )

    assert response.status_code == 200
    assert "PDF input cannot be analyzed by data_analysis directly." in response.text
    assert mock_run_agent.call_args.kwargs["extra_context"]["chat_attachments"] == [
        {
            "name": "paper.pdf",
            "path": "user_data/paper.pdf",
            "preview_kind": "pdf",
            "size": len(b"%PDF-1.4\nmock"),
        }
    ]


@patch("app.api.routers.chat.run_agent")
def test_chat_stream_text_file_with_data_analysis_surfaces_no_dataset_error(mock_run_agent, client: TestClient) -> None:
    async def mock_generator():
        yield json.dumps({
            "type": "result",
            "text": "No CSV or XLSX dataset found. Upload one or more tabular files, or provide a valid dataset path.",
        })

    mock_run_agent.return_value = mock_generator()

    create_response = client.post(
        "/api/projects",
        json={"name": "Text Analysis Unsupported", "topic": "Test"},
    )
    project_uuid = create_response.json()["uuid"]

    response = client.post(
        "/api/chat",
        data={
            "agent_key": "data_analysis",
            "message": "analyze this",
            "project_uuid": project_uuid,
        },
        files=[
            ("attachments", ("notes.txt", io.BytesIO(b"hello"), "text/plain")),
        ],
    )

    assert response.status_code == 200
    assert "No CSV or XLSX dataset found. Upload one or more tabular files, or provide a valid dataset path." in response.text
    assert mock_run_agent.call_args.kwargs["extra_context"]["chat_attachments"] == [
        {
            "name": "notes.txt",
            "path": "user_data/notes.txt",
            "preview_kind": "text",
            "size": len(b"hello"),
        }
    ]
