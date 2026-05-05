from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Literal

RuntimeLogKind = Literal["analyze", "operate", "extract", "fault", "result"]


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_runtime_log_event(
    *,
    kind: RuntimeLogKind,
    title: str,
    detail: str,
    agent: str = "",
    step: str = "",
    step_number: int | None = None,
    total_steps: int | None = None,
    session_id: str = "",
    run_id: str = "",
    trace_id: str = "",
    project_uuid: str = "",
    metadata: dict[str, str | int | float | bool | None] | None = None,
) -> dict:
    """Build a user-facing runtime log payload with a stable schema."""
    text = f"{title} — {detail}" if detail else title
    event = {
        "type": "log",
        "kind": kind,
        "title": title,
        "detail": detail,
        "text": text,
        "timestamp": _timestamp(),
    }
    if agent:
        event["agent"] = agent
    if step:
        event["step"] = step
    if step_number is not None:
        event["step_number"] = step_number
    if total_steps is not None:
        event["total_steps"] = total_steps
    if session_id:
        event["session_id"] = session_id
    if run_id:
        event["run_id"] = run_id
    if trace_id:
        event["trace_id"] = trace_id
    if project_uuid:
        event["project_uuid"] = project_uuid
    if metadata:
        event["metadata"] = metadata
    return event


def build_runtime_result_event(
    *,
    text: str,
    agent: str = "",
    step: str = "complete",
    session_id: str = "",
    run_id: str = "",
    trace_id: str = "",
    project_uuid: str = "",
    metadata: dict[str, str | int | float | bool | None] | None = None,
) -> dict:
    """Build the final streamed result payload for an agent run."""
    event = {
        "type": "result",
        "text": text,
        "timestamp": _timestamp(),
    }
    if agent:
        event["agent"] = agent
    if step:
        event["step"] = step
    if session_id:
        event["session_id"] = session_id
    if run_id:
        event["run_id"] = run_id
    if trace_id:
        event["trace_id"] = trace_id
    if project_uuid:
        event["project_uuid"] = project_uuid
    if metadata:
        event["metadata"] = metadata
    return event


def build_runtime_event_record(*, project_uuid: str, **kwargs) -> dict:
    from app.agents.runtime.contracts import RunEventRecord

    return {
        "project_uuid": project_uuid,
        **RunEventRecord(**kwargs).model_dump(),
    }


def dump_runtime_event(event: dict) -> str:
    """Serialize a runtime event for SSE streaming."""
    return json.dumps(event)
