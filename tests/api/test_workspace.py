from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.core.runtime_history import create_run_record, persist_run_event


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


def test_list_files_includes_preview_kind(client: TestClient) -> None:
    create_resp = client.post(
        "/api/projects",
        json={"name": "Workspace Metadata", "topic": "Test"},
    )
    pid = create_resp.json()["uuid"]

    project_root = Path("workspaces") / pid
    target = project_root / "deliverables" / "SUMMARY.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("hello", encoding="utf-8")

    response = client.get(f"/api/projects/{pid}/files")
    assert response.status_code == 200
    files = response.json()["files"]
    assert any(file["path"] == "deliverables/SUMMARY.md" and file["preview_kind"] == "text" for file in files)


def test_read_file_returns_artifact_notebook_metadata(client: TestClient) -> None:
    create_resp = client.post(
        "/api/projects",
        json={"name": "Workspace Metadata", "topic": "Test"},
    )
    pid = create_resp.json()["uuid"]

    project_root = Path("workspaces") / pid
    target = project_root / "deliverables" / "SUMMARY.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("hello", encoding="utf-8")

    response = client.get(f"/api/projects/{pid}/files/deliverables/SUMMARY.md")
    assert response.status_code == 200
    assert response.json()["name"] == "SUMMARY.md"


def test_read_file_returns_notebook_preview_content(client: TestClient) -> None:
    create_resp = client.post(
        "/api/projects",
        json={"name": "Workspace Notebook", "topic": "Test"},
    )
    pid = create_resp.json()["uuid"]

    project_root = Path("workspaces") / pid
    target = project_root / "notebook" / "eda.ipynb"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('{"cells": [{"cell_type": "markdown", "source": ["# EDA Notebook\\n"]}]}', encoding="utf-8")

    response = client.get(f"/api/projects/{pid}/files/notebook/eda.ipynb")
    assert response.status_code == 200
    assert response.json()["name"] == "eda.ipynb"
    assert response.json()["preview_kind"] == "notebook"
    assert "# EDA Notebook" in response.json()["content"]


def test_read_file_encodes_asset_url(client: TestClient) -> None:
    create_resp = client.post(
        "/api/projects",
        json={"name": "Workspace Metadata", "topic": "Test"},
    )
    pid = create_resp.json()["uuid"]

    project_root = Path("workspaces") / pid
    target = project_root / "deliverables" / "my file #1?.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("hello", encoding="utf-8")

    response = client.get(f"/api/projects/{pid}/files/deliverables/my%20file%20%231%3F.md")
    assert response.status_code == 200
    assert response.json()["asset_url"] == (
        f"/api/projects/{pid}/files/deliverables/my%20file%20%231%3F.md/content"
    )


def test_read_file_rejects_directory_paths(client: TestClient) -> None:
    create_resp = client.post(
        "/api/projects",
        json={"name": "Workspace Directory", "topic": "Test"},
    )
    pid = create_resp.json()["uuid"]

    project_root = Path("workspaces") / pid
    target_dir = project_root / "deliverables" / "nested"
    target_dir.mkdir(parents=True, exist_ok=True)

    response = client.get(f"/api/projects/{pid}/files/deliverables/nested")
    assert response.status_code == 404


def test_read_file_content_rejects_directory_paths(client: TestClient) -> None:
    create_resp = client.post(
        "/api/projects",
        json={"name": "Workspace Directory", "topic": "Test"},
    )
    pid = create_resp.json()["uuid"]

    project_root = Path("workspaces") / pid
    target_dir = project_root / "deliverables" / "nested"
    target_dir.mkdir(parents=True, exist_ok=True)

    response = client.get(f"/api/projects/{pid}/files/deliverables/nested/content")
    assert response.status_code == 404


def test_delete_file_rejects_directory_paths(client: TestClient) -> None:
    create_resp = client.post(
        "/api/projects",
        json={"name": "Workspace Directory", "topic": "Test"},
    )
    pid = create_resp.json()["uuid"]

    project_root = Path("workspaces") / pid
    target_dir = project_root / "deliverables" / "nested"
    target_dir.mkdir(parents=True, exist_ok=True)

    response = client.delete(f"/api/projects/{pid}/files/deliverables/nested")
    assert response.status_code == 404


def test_file_traversal_blocked(client: TestClient) -> None:
    encoded_path = "%2e%2e%2f%2e%2e%2f%2e%2e%2fetc%2fpasswd"
    response = client.get(
        f"/api/projects/{uuid.uuid4()}/files/{encoded_path}"
    )
    assert response.status_code == 403


def test_runtime_events_returns_persisted_events(client: TestClient) -> None:
    create_resp = client.post(
        "/api/projects",
        json={"name": "Runtime History", "topic": "Test"},
    )
    pid = create_resp.json()["uuid"]

    create_run_record(
        project_uuid=pid,
        session_id=f"sess_runtime_{pid}",
        run_id=f"run_runtime_{pid}",
        trace_id=f"trace_runtime_{pid}",
        agent_name="data_analysis",
        requested_agent="data_analysis",
        status="running",
    )
    persist_run_event(
        {
            "project_uuid": pid,
            "session_id": f"sess_runtime_{pid}",
            "run_id": f"run_runtime_{pid}",
            "trace_id": f"trace_runtime_{pid}",
            "timestamp": "2026-05-03T10:00:00Z",
            "event_type": "runtime.parse_intent",
            "agent_name": "data_analysis",
            "status": "running",
            "metadata": {
                "type": "log",
                "kind": "analyze",
                "title": "Parsed request intent",
                "detail": "The system identified the request type and selected the execution path.",
                "text": "Parsed request intent — The system identified the request type and selected the execution path.",
                "step": "parse_intent",
                "step_number": 1,
                "total_steps": 4,
            },
        }
    )

    response = client.get(f"/api/projects/{pid}/runtime-events")

    assert response.status_code == 200
    assert response.json() == {
        "events": [
            {
                "project_uuid": pid,
                "session_id": f"sess_runtime_{pid}",
                "run_id": f"run_runtime_{pid}",
                "trace_id": f"trace_runtime_{pid}",
                "timestamp": "2026-05-03T10:00:00Z",
                "event_type": "runtime.parse_intent",
                "agent_name": "data_analysis",
                "status": "running",
                "metadata": {
                    "type": "log",
                    "kind": "analyze",
                    "title": "Parsed request intent",
                    "detail": "The system identified the request type and selected the execution path.",
                    "text": "Parsed request intent — The system identified the request type and selected the execution path.",
                    "step": "parse_intent",
                    "step_number": 1,
                    "total_steps": 4,
                },
            }
        ]
    }


def test_runtime_events_returns_session_filtered_events(client: TestClient) -> None:
    create_resp = client.post(
        "/api/projects",
        json={"name": "Runtime History", "topic": "Test"},
    )
    pid = create_resp.json()["uuid"]

    create_run_record(
        project_uuid=pid,
        session_id=f"sess_a_{pid}",
        run_id=f"run_a_{pid}",
        trace_id=f"trace_a_{pid}",
        agent_name="data_analysis",
        requested_agent="data_analysis",
        status="running",
    )
    create_run_record(
        project_uuid=pid,
        session_id=f"sess_b_{pid}",
        run_id=f"run_b_{pid}",
        trace_id=f"trace_b_{pid}",
        agent_name="deep_survey",
        requested_agent="deep_survey",
        status="running",
    )
    persist_run_event(
        {
            "project_uuid": pid,
            "session_id": f"sess_a_{pid}",
            "run_id": f"run_a_{pid}",
            "trace_id": f"trace_a_{pid}",
            "timestamp": "2026-05-03T10:00:00Z",
            "event_type": "runtime.parse_intent",
            "agent_name": "data_analysis",
            "status": "running",
            "metadata": {"step_key": "parse_intent"},
        }
    )
    persist_run_event(
        {
            "project_uuid": pid,
            "session_id": f"sess_b_{pid}",
            "run_id": f"run_b_{pid}",
            "trace_id": f"trace_b_{pid}",
            "timestamp": "2026-05-03T10:01:00Z",
            "event_type": "runtime.parse_intent",
            "agent_name": "deep_survey",
            "status": "running",
            "metadata": {"step_key": "parse_intent"},
        }
    )

    response = client.get(f"/api/projects/{pid}/runtime-events?session_id=sess_a_{pid}")

    assert response.status_code == 200
    assert response.json() == {
        "events": [
            {
                "project_uuid": pid,
                "session_id": f"sess_a_{pid}",
                "run_id": f"run_a_{pid}",
                "trace_id": f"trace_a_{pid}",
                "timestamp": "2026-05-03T10:00:00Z",
                "event_type": "runtime.parse_intent",
                "agent_name": "data_analysis",
                "status": "running",
                "metadata": {"step_key": "parse_intent"},
            }
        ]
    }


@pytest.mark.asyncio
async def test_upload_file_streams_in_chunks(client: TestClient) -> None:
    create_resp = client.post(
        "/api/projects",
        json={"name": "Workspace Upload", "topic": "Test"},
    )
    pid = create_resp.json()["uuid"]

    read_sizes: list[int] = []

    class GuardedUpload:
        def __init__(self, filename: str, chunks: list[bytes]):
            self.filename = filename
            self._chunks = list(chunks)

        async def read(self, size: int = -1) -> bytes:
            read_sizes.append(size)
            if size == -1:
                raise AssertionError("upload endpoint should read files in chunks")
            if not self._chunks:
                return b""
            return self._chunks.pop(0)

    upload = GuardedUpload("chunked.txt", [b"hello ", b"world", b""])

    from app.api.routers.workspace import upload_file

    result = await upload_file(project_uuid=pid, file=upload, directory="deliverables")

    assert result == {
        "path": "deliverables/chunked.txt",
        "name": "chunked.txt",
    }
    assert (Path("workspaces") / pid / "deliverables" / "chunked.txt").read_text(encoding="utf-8") == "hello world"
    assert read_sizes == [1024 * 1024, 1024 * 1024, 1024 * 1024]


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
