from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.api.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------


def test_list_projects(client: TestClient) -> None:
    response = client.get("/api/projects")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)


def test_create_project(client: TestClient) -> None:
    response = client.post(
        "/api/projects",
        json={"name": "Test Project", "topic": "AI Safety"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "uuid" in data
    assert data["name"] == "Test Project"
    assert data["topic"] == "AI Safety"


def test_get_project_not_found(client: TestClient) -> None:
    response = client.get(f"/api/projects/{uuid.uuid4()}")
    assert response.status_code == 404


def test_delete_project(client: TestClient) -> None:
    create_resp = client.post(
        "/api/projects",
        json={"name": "To Delete", "topic": "Test"},
    )
    pid = create_resp.json()["uuid"]
    del_resp = client.delete(f"/api/projects/{pid}")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] == pid


# ---------------------------------------------------------------------------
# Workspace
# ---------------------------------------------------------------------------


def test_list_files_project_not_found(client: TestClient) -> None:
    response = client.get(f"/api/projects/{uuid.uuid4()}/files")
    assert response.status_code == 200
    assert response.json()["files"] == []


def test_read_file_not_found(client: TestClient) -> None:
    response = client.get(f"/api/projects/{uuid.uuid4()}/files/nonexistent.txt")
    assert response.status_code == 404


def test_file_traversal_blocked(client: TestClient) -> None:
    encoded_path = "%2e%2e%2f%2e%2e%2f%2e%2e%2fetc%2fpasswd"
    response = client.get(
        f"/api/projects/{uuid.uuid4()}/files/{encoded_path}"
    )
    assert response.status_code == 403


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


def test_read_settings(client: TestClient) -> None:
    response = client.get("/api/settings")
    assert response.status_code == 200
    data = response.json()
    assert "llm_model_heavy" in data
    assert "workspace_root" in data


def test_update_settings(client: TestClient) -> None:
    response = client.post(
        "/api/settings",
        json={"llm_model_heavy": "openai/gpt-4o", "code_exec_timeout": 60},
    )
    assert response.status_code == 200
    assert response.json()["updated"] is True
