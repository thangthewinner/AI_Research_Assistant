from __future__ import annotations

import json
import logging

from app.core.runtime_tracing import (
    build_runtime_trace_context,
    build_terminal_trace_record,
    build_trace_event,
    emit_trace_event,
    mirror_runtime_event_to_terminal,
)


def test_build_terminal_trace_record_enriches_payload():
    context = build_runtime_trace_context(
        project_uuid="project-1",
        session_id="sess-1",
        run_id="run-1",
        trace_id="trace-1",
    )
    payload = {
        "type": "log",
        "kind": "operate",
        "title": "Loaded runtime context",
        "detail": "Workspace is ready.",
        "text": "Loaded runtime context — Workspace is ready.",
        "timestamp": "2026-05-04T00:00:00Z",
    }

    record = build_terminal_trace_record(
        payload=payload,
        context=context,
        event_type="runtime.load_context",
        status="running",
    )

    assert record == {
        **payload,
        "project_uuid": "project-1",
        "session_id": "sess-1",
        "run_id": "run-1",
        "trace_id": "trace-1",
        "event_type": "runtime.load_context",
        "status": "running",
    }


def test_build_trace_event_preserves_ids_and_metadata():
    metadata = {
        "session_id": "sess-1",
        "trace_id": "trace-1",
        "kind": "operate",
        "title": "Loaded runtime context",
    }

    event = build_trace_event(
        trace_id="trace-1",
        session_id="sess-1",
        run_id="run-1",
        agent_name="data_analysis",
        event_type="runtime.load_context",
        metadata=metadata,
    )

    assert event == {
        "trace_id": "trace-1",
        "session_id": "sess-1",
        "run_id": "run-1",
        "agent_name": "data_analysis",
        "event_type": "runtime.load_context",
        "metadata": metadata,
    }


def test_emit_trace_event_is_noop():
    assert emit_trace_event({"trace_id": "trace-1"}) is None


def test_mirror_runtime_event_to_terminal_writes_json_line(caplog):
    context = build_runtime_trace_context(
        project_uuid="project-1",
        session_id="sess-1",
        run_id="run-1",
        trace_id="trace-1",
    )
    payload = {
        "type": "result",
        "kind": "result",
        "title": "Agent run completed",
        "detail": "done",
        "agent": "data_analysis",
        "step": "complete",
        "text": "done",
        "timestamp": "2026-05-04T00:00:00Z",
    }

    with caplog.at_level(logging.INFO, logger="app.core.runtime_tracing"):
        record = mirror_runtime_event_to_terminal(
            payload=payload,
            context=context,
            event_type="runtime.result",
            status="success",
        )

    assert caplog.messages == [json.dumps(record, default=str, ensure_ascii=False)]


def test_mirror_runtime_event_to_terminal_writes_json_line_to_custom_sink():
    context = build_runtime_trace_context(
        project_uuid="project-1",
        session_id="sess-1",
        run_id="run-1",
        trace_id="trace-1",
    )
    payload = {
        "type": "result",
        "text": "done",
        "timestamp": "2026-05-04T00:00:00Z",
    }
    calls: list[tuple[str, bool]] = []

    def sink(message: str, *, flush: bool) -> None:
        calls.append((message, flush))

    record = mirror_runtime_event_to_terminal(
        payload=payload,
        context=context,
        event_type="runtime.result",
        status="success",
        sink=sink,
    )

    assert calls == [(json.dumps(record, default=str, ensure_ascii=False), True)]
