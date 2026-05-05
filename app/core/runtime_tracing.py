from __future__ import annotations

import json
import logging
from typing import Any


logger = logging.getLogger(__name__)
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


def build_trace_event(
    *,
    trace_id: str,
    session_id: str,
    run_id: str,
    agent_name: str,
    event_type: str,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    return {
        "trace_id": trace_id,
        "session_id": session_id,
        "run_id": run_id,
        "agent_name": agent_name,
        "event_type": event_type,
        "metadata": metadata,
    }


def emit_trace_event(event: dict[str, Any]) -> None:
    return None


def mirror_runtime_event_to_terminal(
    *,
    payload: dict[str, Any],
    context: RuntimeTraceContext,
    event_type: str,
    status: str,
    sink=None,
) -> dict[str, Any]:
    record = build_terminal_trace_record(
        payload=payload,
        context=context,
        event_type=event_type,
        status=status,
    )
    message = json.dumps(record, default=str, ensure_ascii=False)
    if sink is not None:
        sink(message, flush=True)
    else:
        logger.info(message)
    return record
