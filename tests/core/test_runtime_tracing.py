from __future__ import annotations

import json

from app.core.runtime_tracing import (
    build_langfuse_event,
    build_runtime_trace_context,
    build_terminal_trace_record,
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


def test_mirror_runtime_event_to_terminal_writes_json_line():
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


def test_build_langfuse_event_maps_runtime_payload():
    context = build_runtime_trace_context(
        project_uuid="project-1",
        session_id="sess-1",
        run_id="run-1",
        trace_id="trace-1",
    )
    payload = {
        "type": "log",
        "kind": "analyze",
        "title": "Parsed request intent",
        "detail": "Selected execution path.",
        "text": "Parsed request intent — Selected execution path.",
        "timestamp": "2026-05-04T00:00:00Z",
        "agent": "data_analysis",
        "step": "parse_intent",
        "metadata": {"retry_count": 1},
    }

    event = build_langfuse_event(
        payload=payload,
        context=context,
        event_type="runtime.parse_intent",
        status="running",
    )

    assert event == {
        "trace_id": "trace-1",
        "session_id": "sess-1",
        "run_id": "run-1",
        "name": "runtime.parse_intent",
        "status": "running",
        "timestamp": "2026-05-04T00:00:00Z",
        "input": {
            "project_uuid": "project-1",
            "agent": "data_analysis",
            "step": "parse_intent",
        },
        "output": {
            "type": "log",
            "kind": "analyze",
            "title": "Parsed request intent",
            "detail": "Selected execution path.",
            "text": "Parsed request intent — Selected execution path.",
            "metadata": {"retry_count": 1},
        },
    }
