from __future__ import annotations

import json

import pytest
from sqlalchemy import text

from app.agents import registry
from app.agents.runtime.orchestrator import parse_intent, run_agent
from app.agents.runtime.router import auto_route


def _parse_chunks(chunks: list[str]) -> list[dict]:
    return [json.loads(chunk) for chunk in chunks]


def test_parse_intent_normalizes():
    state = {
        "project_uuid": "p1",
        "workspace_path": "",
        "project_topic": "",
        "hardware_info": {},
        "task_input": "task",
        "agent_name": "@deep-survey",
        "messages": [],
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
    }
    out = parse_intent(state)
    assert out["agent_name"] == "deep_survey"


def test_parse_intent_invalid():
    state = {
        "project_uuid": "p1",
        "workspace_path": "",
        "project_topic": "",
        "hardware_info": {},
        "task_input": "task",
        "agent_name": "@unknown-agent",
        "messages": [],
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
    }
    with pytest.raises(ValueError):
        parse_intent(state)


@pytest.fixture
def clean_registry(monkeypatch):
    monkeypatch.setattr(registry, "_registry", {})


@pytest.mark.asyncio
async def test_run_agent_success(test_db, project_uuid, clean_registry):
    async def agent_fn(state):
        return {
            **state,
            "result": {
                "status": "success",
                "output": {"summary": "done"},
                "files": ["deliverables/out.txt"],
                "error": None,
            },
        }

    registry.register("deep_survey", agent_fn)

    chunks = []
    async for c in run_agent("@deep-survey", "success-input", project_uuid):
        chunks.append(c)

    events = _parse_chunks(chunks)

    assert any(event.get("type") == "log" and event.get("kind") == "result" for event in events)
    assert any(event.get("type") == "result" and event.get("text") == "done" for event in events)

    with test_db.connect() as conn:
        row = conn.execute(
            text(
                "SELECT status, result_type, output_files FROM agent_runs WHERE input_payload = :input_payload"
            ),
            {"input_payload": "success-input"},
        ).fetchone()
        assert row is not None
        assert row._mapping["status"] == "completed"
        assert row._mapping["result_type"] == "success"
        assert "deliverables/out.txt" in row._mapping["output_files"]

        gate = conn.execute(
            text(
                "SELECT status, gate_name FROM hitl_gates WHERE project_uuid = :project_uuid"
            ),
            {"project_uuid": project_uuid},
        ).fetchone()
        assert gate is not None
        assert gate._mapping["status"] == "pending"
        assert gate._mapping["gate_name"] == "post_survey"


@pytest.mark.asyncio
async def test_run_agent_partial_no_gate(test_db, project_uuid, clean_registry):
    async def agent_fn(state):
        return {
            **state,
            "result": {
                "status": "partial",
                "output": {"summary": "partial"},
                "files": [],
                "error": "missing data",
            },
        }

    registry.register("data_analysis", agent_fn)

    chunks = []
    async for c in run_agent("data_analysis", "partial-input", project_uuid):
        chunks.append(c)

    events = _parse_chunks(chunks)

    assert any(event.get("type") == "log" and event.get("kind") == "extract" for event in events)

    with test_db.connect() as conn:
        row = conn.execute(
            text(
                "SELECT status, result_type FROM agent_runs WHERE input_payload = :input_payload"
            ),
            {"input_payload": "partial-input"},
        ).fetchone()
        assert row is not None
        assert row._mapping["status"] == "partial"
        assert row._mapping["result_type"] == "partial"

        gate_count = conn.execute(
            text(
                "SELECT COUNT(*) AS c FROM hitl_gates WHERE project_uuid = :project_uuid"
            ),
            {"project_uuid": project_uuid},
        ).fetchone()
        assert gate_count is not None
        assert gate_count._mapping["c"] == 0


@pytest.mark.asyncio
async def test_run_agent_retry_then_success(test_db, project_uuid, clean_registry):
    attempts = {"n": 0}

    async def agent_fn(state):
        attempts["n"] += 1
        if attempts["n"] < 3:
            return {
                **state,
                "result": {
                "status": "failed",
                "output": {},
                "files": [],
                "error": "transient",
                },
            }
        return {
            **state,
            "result": {
                "status": "success",
                "output": {"summary": "done after retries"},
                "files": [],
                "error": None,
            },
        }

    registry.register("idea_spark", agent_fn)

    chunks = []
    async for c in run_agent("idea_spark", "retry-input", project_uuid):
        chunks.append(c)

    events = _parse_chunks(chunks)

    assert attempts["n"] == 3
    retry_events = [
        event for event in events
        if event.get("type") == "log" and event.get("step") == "retry"
    ]
    assert len(retry_events) == 2
    assert retry_events[0].get("metadata", {}).get("retry_count") == 1
    assert retry_events[1].get("metadata", {}).get("retry_count") == 2
    assert any(event.get("type") == "result" and event.get("text") == "done after retries" for event in events)

    with test_db.connect() as conn:
        row = conn.execute(
            text(
                "SELECT status, result_type FROM agent_runs WHERE input_payload = :input_payload"
            ),
            {"input_payload": "retry-input"},
        ).fetchone()
        assert row is not None
        assert row._mapping["status"] == "completed"
        assert row._mapping["result_type"] == "success"


@pytest.mark.asyncio
async def test_run_agent_exhausted_fail(test_db, project_uuid, clean_registry):
    async def agent_fn(state):
        return {
            **state,
            "result": {
                "status": "failed",
                "output": {},
                "files": [],
                "error": "fatal",
            },
        }

    registry.register("method_design", agent_fn)

    chunks = []
    async for c in run_agent("method_design", "fail-input", project_uuid):
        chunks.append(c)

    events = _parse_chunks(chunks)

    assert any(event.get("type") == "log" and event.get("kind") == "fault" for event in events)

    with test_db.connect() as conn:
        row = conn.execute(
            text(
                "SELECT status, result_type, error_message FROM agent_runs WHERE input_payload = :input_payload"
            ),
            {"input_payload": "fail-input"},
        ).fetchone()
        assert row is not None
        assert row._mapping["status"] == "failed"
        assert row._mapping["result_type"] == "failed"
        assert row._mapping["error_message"] == "fatal"


@pytest.mark.asyncio
async def test_run_agent_uses_precomputed_routing(test_db, project_uuid, clean_registry, monkeypatch):
    async def auto_answer(state):
        return {
            **state,
            "result": {
                "status": "success",
                "output": {"summary": "direct"},
                "files": [],
                "error": None,
            },
        }

    def unexpected_route_request(*args, **kwargs):
        raise AssertionError("route_request should not be called when routing is precomputed")

    registry.register("ask_agent", auto_answer)
    monkeypatch.setattr("app.agents.runtime.orchestrator.route_request", unexpected_route_request)

    chunks = []
    async for c in run_agent(
        "",
        "What is overfitting?",
        project_uuid,
        extra_context={"routing": auto_route()},
    ):
        chunks.append(c)

    events = _parse_chunks(chunks)

    assert any(event.get("type") == "result" and event.get("text") == "direct" for event in events)
