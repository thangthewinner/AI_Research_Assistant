from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api.main import app


import json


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

    response = client.post(
        "/api/chat",
        json={
            "agent_key": "deep_survey",
            "message": "quantum computing",
            "project_uuid": str(uuid.uuid4()),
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

    response = client.post(
        "/api/chat",
        json={
            "agent_key": "deep_survey",
            "message": "test",
            "project_uuid": str(uuid.uuid4()),
        },
    )
    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    body = response.text
    assert "Error" in body or "Simulated failure" in body
