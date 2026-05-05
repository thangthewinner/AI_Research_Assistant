from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import text

from app.agents import registry
from app.agents.analysis.data_analysis import run as run_data_analysis
from app.agents.runtime.answer_composer import compose_final_answer
from app.agents.runtime.orchestrator import parse_intent, run_agent
from app.agents.runtime.router import auto_route




def test_compose_final_answer_appends_ready_artifacts():
    text = compose_final_answer(
        run_result={
            "status": "success",
            "output": {"summary": "Notebook generated with 4 plots."},
            "error": None,
        },
        artifact_manifest={
            "run_id": "run_1",
            "artifacts": [
                {"type": "notebook", "path": "notebook/eda.ipynb", "status": "ready"},
                {"type": "report", "path": "deliverables/eda_report.md", "status": "ready"},
            ],
            "warnings": [],
            "stale": False,
        },
    )
    assert "notebook/eda.ipynb" in text
    assert "deliverables/eda_report.md" in text


def test_compose_final_answer_falls_back_to_error_when_summary_empty():
    text = compose_final_answer(
        run_result={
            "status": "failed",
            "output": {"summary": ""},
            "error": "fatal error text",
        },
        artifact_manifest={"run_id": "run_1", "artifacts": [], "warnings": [], "stale": False},
    )
    assert text == "fatal error text"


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


def _parse_chunks(chunks: list[str]) -> list[dict]:
    events = []
    for chunk in chunks:
        try:
            events.append(json.loads(chunk))
        except json.JSONDecodeError:
            continue
    return events


@pytest.fixture
def clean_registry(monkeypatch):
    monkeypatch.setattr(registry, "_registry", {})


@pytest.mark.asyncio
async def test_run_agent_uses_detected_vietnamese_for_final_labels(test_db, project_uuid, clean_registry):
    async def agent_fn(state):
        assert state["context_variables"]["detected_language"] == "vi"
        return {
            **state,
            "context_variables": {
                **state["context_variables"],
                "artifact_manifest": {
                    "artifacts": [
                        {"type": "report", "path": "deliverables/eda_report.md", "status": "ready"},
                    ],
                    "warnings": [],
                    "stale": False,
                },
            },
            "result": {
                "status": "success",
                "output": {
                    "summary": "Đã phân tích xong data.csv.",
                    "key_findings": ["doanh thu nhóm A cao hơn nhóm B"],
                },
                "files": ["deliverables/eda_report.md"],
                "error": None,
            },
        }

    registry.register("data_analysis", agent_fn)

    chunks = []
    async for c in run_agent("data_analysis", "phân tích data này giúp tôi", project_uuid):
        chunks.append(c)

    events = _parse_chunks(chunks)
    result_events = [event for event in events if event.get("type") == "result"]
    assert result_events
    text = result_events[-1]["text"]
    assert "Phát hiện chính:" in text
    assert "Tệp kết quả:" in text
    assert "Artifacts:" not in text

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
async def test_run_agent_exhausted_fail_uses_error_text_in_result_event(test_db, project_uuid, clean_registry):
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
    async for c in run_agent("method_design", "fail-event-input", project_uuid):
        chunks.append(c)

    events = _parse_chunks(chunks)

    assert any(event.get("type") == "result" and event.get("text") == "fatal" for event in events)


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
async def test_run_agent_persists_runtime_run_and_events(test_db, project_uuid, clean_registry, monkeypatch):
    async def agent_fn(state):
        return {
            **state,
            "result": {
                "status": "success",
                "output": {"summary": "done"},
                "files": [],
                "error": None,
            },
        }

    mirrored_records: list[dict] = []

    def capture_mirror(*, payload, context, event_type, status, sink=None):
        record = {
            **payload,
            "project_uuid": context["project_uuid"],
            "session_id": context["session_id"],
            "run_id": context["run_id"],
            "trace_id": context["trace_id"],
            "event_type": event_type,
            "status": status,
        }
        mirrored_records.append(record)
        return record

    monkeypatch.setattr("app.agents.runtime.orchestrator.mirror_runtime_event_to_terminal", capture_mirror)
    registry.register("data_analysis", agent_fn)

    chunks = []
    async for c in run_agent(
        "@data-analysis",
        "persist-input",
        project_uuid,
        extra_context={"session_id": "sess_123"},
    ):
        chunks.append(c)

    events = _parse_chunks(chunks)
    log_events = [event for event in events if event.get("type") == "log"]
    result_events = [event for event in events if event.get("type") == "result"]

    assert log_events
    assert result_events
    assert mirrored_records
    assert all(event.get("project_uuid") == project_uuid for event in log_events)
    assert all(event.get("session_id") == "sess_123" for event in log_events)
    assert all(event.get("run_id") for event in log_events)
    assert all(event.get("trace_id") for event in log_events)
    assert result_events[-1].get("project_uuid") == project_uuid
    assert result_events[-1].get("session_id") == "sess_123"
    assert result_events[-1].get("run_id")
    assert result_events[-1].get("trace_id")
    assert all(record["session_id"] == "sess_123" for record in mirrored_records)
    assert all(record["run_id"] for record in mirrored_records)
    assert all(record["trace_id"] for record in mirrored_records)
    assert all(record["project_uuid"] == project_uuid for record in mirrored_records)
    assert all(record["event_type"] for record in mirrored_records)
    log_mirrors = [record for record in mirrored_records if record.get("type") == "log"]
    assert log_mirrors
    representative_log = next(
        record for record in log_mirrors
        if record.get("agent") == "data_analysis" and record.get("step") == "start"
    )
    assert representative_log["agent"] == "data_analysis"
    assert representative_log["step"] == "start"
    assert representative_log.get("kind")
    assert representative_log.get("title")
    assert representative_log.get("detail")

    with test_db.connect() as conn:
        run_row = conn.execute(
            text(
                "SELECT session_id, requested_agent, agent_name, status, completed_at FROM runtime_runs WHERE project_uuid = :project_uuid"
            ),
            {"project_uuid": project_uuid},
        ).fetchone()
        assert run_row is not None
        assert run_row._mapping["session_id"] == "sess_123"
        assert run_row._mapping["requested_agent"] == "data_analysis"
        assert run_row._mapping["agent_name"] == "data_analysis"
        assert run_row._mapping["status"] == "success"
        assert run_row._mapping["completed_at"] is not None

        agent_run_row = conn.execute(
            text(
                "SELECT agent_name, status FROM agent_runs WHERE input_payload = :input_payload"
            ),
            {"input_payload": "persist-input"},
        ).fetchone()
        assert agent_run_row is not None
        assert agent_run_row._mapping["agent_name"] == "data_analysis"
        assert agent_run_row._mapping["status"] == "completed"

        event_rows = conn.execute(
            text(
                "SELECT event_type, status, agent_name, metadata FROM runtime_events WHERE project_uuid = :project_uuid ORDER BY id ASC"
            ),
            {"project_uuid": project_uuid},
        ).fetchall()
        assert len(event_rows) >= 4
        assert event_rows[0]._mapping["event_type"] == "runtime.start"
        assert event_rows[0]._mapping["agent_name"] == "data_analysis"
        first_metadata = json.loads(event_rows[0]._mapping["metadata"])
        assert first_metadata["session_id"] == "sess_123"
        assert first_metadata["trace_id"]
        assert first_metadata["run_id"]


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

    with test_db.connect() as conn:
        row = conn.execute(
            text(
                "SELECT status, result_type FROM agent_runs WHERE input_payload = :input_payload"
            ),
            {"input_payload": "What is overfitting?"},
        ).fetchone()
        assert row is not None
        assert row._mapping["status"] == "completed"
        assert row._mapping["result_type"] == "success"


@pytest.mark.asyncio
async def test_run_agent_respects_precomputed_explicit_agent_with_tabular_followup(test_db, project_uuid, clean_registry, monkeypatch):
    async def survey_agent(state):
        return {
            **state,
            "result": {
                "status": "success",
                "output": {"summary": "survey direct"},
                "files": [],
                "error": None,
            },
        }

    def unexpected_route_request(*args, **kwargs):
        raise AssertionError("route_request should not be called when routing is precomputed")

    registry.register("deep_survey", survey_agent)
    monkeypatch.setattr("app.agents.runtime.orchestrator.route_request", unexpected_route_request)

    chunks = []
    async for c in run_agent(
        "deep_survey",
        "chạy linear regression cho data này",
        project_uuid,
        extra_context={
            "routing": {"kind": "agent_route", "agent_name": "deep_survey"},
            "chat_attachments": [
                {"name": "users.csv", "path": "user_data/users.csv"},
                {"name": "ratings.csv", "path": "user_data/ratings.csv"},
            ],
        },
    ):
        chunks.append(c)

    events = _parse_chunks(chunks)

    assert any(event.get("type") == "result" and event.get("text") == "survey direct" for event in events)

    with test_db.connect() as conn:
        run_row = conn.execute(
            text(
                "SELECT session_id, requested_agent, agent_name, status, completed_at FROM runtime_runs WHERE project_uuid = :project_uuid"
            ),
            {"project_uuid": project_uuid},
        ).fetchone()
        assert run_row is not None
        assert run_row._mapping["requested_agent"] == "deep_survey"
        assert run_row._mapping["agent_name"] == "deep_survey"
        assert run_row._mapping["status"] == "success"
        assert run_row._mapping["completed_at"] is not None


@pytest.mark.asyncio
async def test_run_agent_data_analysis_regression_workflow_emits_intent_metadata_and_artifacts(test_db, project_uuid, clean_registry):
    async def agent_fn(state):
        assert state["context_variables"]["analysis_intent"] == "regression"
        return {
            **state,
            "context_variables": {
                **state["context_variables"],
                "artifact_manifest": {
                    "run_id": "run_regression_1",
                    "artifacts": [
                        {"type": "notebook", "path": "notebook/regression.ipynb", "status": "ready"},
                        {"type": "report", "path": "deliverables/regression_summary.md", "status": "ready"},
                        {"type": "data", "path": "deliverables/regression_metrics.json", "status": "ready"},
                    ],
                    "warnings": [],
                    "stale": False,
                },
            },
            "result": {
                "status": "success",
                "output": {
                    "summary": "Regression workflow completed with coefficient and fit diagnostics.",
                    "artifact_manifest": {
                        "run_id": "run_regression_1",
                        "artifacts": [
                            {"type": "notebook", "path": "notebook/regression.ipynb", "status": "ready"},
                            {"type": "report", "path": "deliverables/regression_summary.md", "status": "ready"},
                            {"type": "data", "path": "deliverables/regression_metrics.json", "status": "ready"},
                        ],
                        "warnings": [],
                        "stale": False,
                    },
                },
                "files": [
                    "notebook/regression.ipynb",
                    "deliverables/regression_summary.md",
                    "deliverables/regression_metrics.json",
                ],
                "error": None,
            },
        }

    registry.register("data_analysis", agent_fn)

    chunks = []
    async for c in run_agent(
        "data_analysis",
        "run linear regression on this dataset and summarize the fit",
        project_uuid,
        extra_context={
            "chat_attachments": [{"name": "ratings.csv", "path": "user_data/ratings.csv", "preview_kind": "text", "size": 24}],
        },
    ):
        chunks.append(c)

    events = _parse_chunks(chunks)
    parse_event = next(
        event for event in events
        if event.get("type") == "log" and event.get("step") == "parse_intent"
    )
    result_event = next(event for event in events if event.get("type") == "result")

    assert parse_event["metadata"]["analysis_intent"] == "regression"
    assert "analysis intent" in parse_event["detail"].lower()
    assert result_event["text"] == (
        "Regression workflow completed with coefficient and fit diagnostics.\n\nArtifacts:\n"
        "- notebook/regression.ipynb\n"
        "- deliverables/regression_summary.md\n"
        "- deliverables/regression_metrics.json"
    )

    with test_db.connect() as conn:
        row = conn.execute(
            text(
                "SELECT status, result_type, output_files FROM agent_runs WHERE input_payload = :input_payload"
            ),
            {"input_payload": "run linear regression on this dataset and summarize the fit"},
        ).fetchone()
        assert row is not None
        assert row._mapping["status"] == "completed"
        assert row._mapping["result_type"] == "success"
        assert "deliverables/regression_summary.md" in row._mapping["output_files"]


@pytest.mark.asyncio
async def test_run_agent_rejects_unsupported_pdf_for_data_analysis(test_db, project_uuid, clean_registry):
    chunks = []
    async for c in run_agent(
        "data_analysis",
        "unsupported-pdf-input",
        project_uuid,
        extra_context={
            "chat_attachments": [{"name": "paper.pdf", "path": "user_data/paper.pdf"}],
        },
    ):
        chunks.append(c)

    events = _parse_chunks(chunks)

    assert any(event.get("type") == "result" and event.get("text") == "PDF input cannot be analyzed by data_analysis directly." for event in events)

    with test_db.connect() as conn:
        row = conn.execute(
            text(
                "SELECT status, result_type, error_message FROM agent_runs WHERE input_payload = :input_payload"
            ),
            {"input_payload": "unsupported-pdf-input"},
        ).fetchone()
        assert row is not None
        assert row._mapping["status"] == "failed"
        assert row._mapping["result_type"] == "unsupported"
        assert row._mapping["error_message"] == "PDF input cannot be analyzed by data_analysis directly."


@pytest.mark.asyncio
async def test_run_agent_rejects_non_tabular_attachment_for_data_analysis(test_db, project_uuid, clean_registry):
    chunks = []
    async for c in run_agent(
        "data_analysis",
        "unsupported-text-input",
        project_uuid,
        extra_context={
            "chat_attachments": [{"name": "notes.txt", "path": "user_data/notes.txt"}],
        },
    ):
        chunks.append(c)

    events = _parse_chunks(chunks)

    assert any(
        event.get("type") == "result"
        and event.get("text") == "data_analysis only supports CSV attachments directly."
        for event in events
    )

    with test_db.connect() as conn:
        row = conn.execute(
            text(
                "SELECT status, result_type, error_message FROM agent_runs WHERE input_payload = :input_payload"
            ),
            {"input_payload": "unsupported-text-input"},
        ).fetchone()
        assert row is not None
        assert row._mapping["status"] == "failed"
        assert row._mapping["result_type"] == "unsupported"
        assert row._mapping["error_message"] == "data_analysis only supports CSV attachments directly."


@pytest.mark.asyncio
async def test_run_agent_data_analysis_uses_historical_csv_context_when_current_turn_has_none(test_db, project_uuid, clean_registry, tmp_path, monkeypatch):
    workspace_root = tmp_path / "workspaces"
    project_root = workspace_root / project_uuid
    user_data = project_root / "user_data"
    user_data.mkdir(parents=True)
    (user_data / "items.csv").write_text("item_id,price\n1,9.9\n")

    async def _fake_uv_run(_code, _workspace_path, timeout=30, sandbox=True):
        yield json.dumps(
            {
                "mode": "single",
                "shape": [1, 2],
                "rows": 1,
                "columns": ["item_id", "price"],
                "column_count": 2,
                "dtypes": {"item_id": "int64", "price": "float64"},
                "nulls": {"item_id": 0, "price": 0},
                "head": [{"item_id": 1, "price": 9.9}],
            }
        )

    async def _fake_llm_call(_model, _system, _user, state=None):
        return '{"sections": ["shape/dtypes"]}'

    class _ValidationResult:
        valid = True
        errors = []

    async def _fake_write_file(project_uuid_arg, relative_path, content, ws_root):
        target = Path(ws_root) / project_uuid_arg / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)

    monkeypatch.setattr("app.agents.analysis.data_analysis.get_settings", lambda: type("S", (), {"workspace_root": str(workspace_root), "llm_model_fast": "fast"})())
    monkeypatch.setattr("app.tools.execution.uv_executor.uv_run", _fake_uv_run)
    monkeypatch.setattr("app.agents.analysis.data_analysis.llm_call", _fake_llm_call)
    monkeypatch.setattr("app.tools.validation.code_validator.validate_code", lambda _code: _ValidationResult())
    monkeypatch.setattr("app.tools.filesystem_tool.write_file", _fake_write_file)
    registry.register("data_analysis", run_data_analysis)

    chunks = []
    async for c in run_agent(
        "data_analysis",
        "phân tích sâu hơn phần giá",
        project_uuid,
        workspace_root=str(workspace_root),
        extra_context={
            "chat_attachments": [],
            "historical_attachments": [
                {"name": "items.csv", "path": "user_data/items.csv", "preview_kind": "text", "size": 18},
            ],
        },
    ):
        chunks.append(c)

    events = _parse_chunks(chunks)
    result_events = [event for event in events if event.get("type") == "result"]

    assert result_events
    assert "user_data/items.csv" in result_events[-1].get("text", "")


@pytest.mark.asyncio
async def test_run_agent_success_appends_ready_artifacts_to_result_event(test_db, project_uuid, clean_registry):
    async def agent_fn(state):
        return {
            **state,
            "context_variables": {
                **state["context_variables"],
                "artifact_manifest": {
                    "run_id": "run_1",
                    "artifacts": [
                        {"type": "notebook", "path": "notebook/eda.ipynb", "status": "ready"},
                        {"type": "script", "path": "notebook/eda_sections.py", "status": "ready"},
                        {"type": "report", "path": "deliverables/eda_report.md", "status": "ready"},
                        {"type": "data", "path": "deliverables/stats.json", "status": "ready"},
                    ],
                    "warnings": [],
                    "stale": False,
                },
            },
            "result": {
                "status": "success",
                "output": {"summary": "Notebook generated with 4 plots.", "artifact_manifest": {
                    "run_id": "run_1",
                    "artifacts": [
                        {"type": "notebook", "path": "notebook/eda.ipynb", "status": "ready"},
                        {"type": "script", "path": "notebook/eda_sections.py", "status": "ready"},
                        {"type": "report", "path": "deliverables/eda_report.md", "status": "ready"},
                        {"type": "data", "path": "deliverables/stats.json", "status": "ready"},
                    ],
                    "warnings": [],
                    "stale": False,
                }},
                "files": [
                    "notebook/eda.ipynb",
                    "notebook/eda_sections.py",
                    "deliverables/eda_report.md",
                    "deliverables/stats.json",
                ],
                "error": None,
            },
        }

    registry.register("data_analysis", agent_fn)

    chunks = []
    async for c in run_agent("data_analysis", "artifact-input", project_uuid):
        chunks.append(c)

    events = _parse_chunks(chunks)
    result_events = [event for event in events if event.get("type") == "result"]

    assert result_events
    assert result_events[-1].get("text") == (
        "Notebook generated with 4 plots.\n\nArtifacts:\n"
        "- notebook/eda.ipynb\n"
        "- notebook/eda_sections.py\n"
        "- deliverables/eda_report.md\n"
        "- deliverables/stats.json"
    )
