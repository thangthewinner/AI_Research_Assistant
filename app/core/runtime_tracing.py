from __future__ import annotations

import json
from typing import Any


RuntimeTraceContext = dict[str, str]


def build_runtime_trace_context(
    *,
    project_uuid: str,
    session_id: str,
    run_id: str,
    trace_id: str,
) -> RuntimeTraceContext:
    return {
        "project_uuid": project_uuid,
        "session_id": session_id,
        "run_id": run_id,
        "trace_id": trace_id,
    }


def enrich_runtime_payload(payload: dict[str, Any], context: RuntimeTraceContext) -> dict[str, Any]:
    return {
        **payload,
        "project_uuid": context["project_uuid"],
        "session_id": context["session_id"],
        "run_id": context["run_id"],
        "trace_id": context["trace_id"],
    }


def build_terminal_trace_record(
    *,
    payload: dict[str, Any],
    context: RuntimeTraceContext,
    event_type: str,
    status: str,
) -> dict[str, Any]:
    enriched = enrich_runtime_payload(payload, context)
    return {
        **enriched,
        "event_type": event_type,
        "status": status,
    }


def mirror_runtime_event_to_terminal(
    *,
    payload: dict[str, Any],
    context: RuntimeTraceContext,
    event_type: str,
    status: str,
    sink=print,
) -> dict[str, Any]:
    record = build_terminal_trace_record(
        payload=payload,
        context=context,
        event_type=event_type,
        status=status,
    )
    sink(json.dumps(record, default=str, ensure_ascii=False), flush=True)
    return record


def build_langfuse_event(
    *,
    payload: dict[str, Any],
    context: RuntimeTraceContext,
    event_type: str,
    status: str,
) -> dict[str, Any]:
    enriched = enrich_runtime_payload(payload, context)
    return {
        "trace_id": context["trace_id"],
        "session_id": context["session_id"],
        "run_id": context["run_id"],
        "name": event_type,
        "status": status,
        "timestamp": enriched.get("timestamp"),
        "input": {
            "project_uuid": context["project_uuid"],
            "agent": enriched.get("agent"),
            "step": enriched.get("step"),
        },
        "output": {
            "type": enriched.get("type"),
            "kind": enriched.get("kind"),
            "title": enriched.get("title"),
            "detail": enriched.get("detail"),
            "text": enriched.get("text"),
            "metadata": enriched.get("metadata", {}),
        },
    }
