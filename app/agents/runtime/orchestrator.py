from __future__ import annotations
import json
import uuid as uuid_lib
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.agents.runtime.state import AgentState
from app.agents.analysis.analysis_intent import classify_analysis_intent, has_tabular_data_context
from app.agents.discovery.ask_agent import _detect_language
from app.agents.runtime.answer_composer import compose_final_answer
from app.agents.runtime.capabilities import evaluate_agent_request
from app.agents.runtime.router import is_agent_route, is_auto_route, route_request
from app.agents.runtime.registry import get as get_agent
from app.agents.runtime.hitl_gate import HITLGateManager
from app.agents.common.lesson_store import Lesson, LessonStore, format_lessons
from app.core.logging import log_event
from app.core.runtime_events import (
    build_runtime_event_record,
    build_runtime_log_event,
    build_runtime_result_event,
    dump_runtime_event,
)
from app.core.runtime_history import create_run_record, persist_run_event, update_run_record
from app.core.runtime_tracing import (
    build_runtime_trace_context,
    build_trace_event,
    emit_trace_event,
    mirror_runtime_event_to_terminal,
)
from app.core.workspace import create_workspace
from app.core.hardware import get_hardware_info
from app.core.config import get_settings
from app.core.database import get_db
from app.middleware.chain import MiddlewareChain

RESEARCH_AGENT_NAMES = {
    "deep_survey",
    "idea_spark",
    "method_design",
    "auto_experiment",
    "data_analysis",
    "reproduce_paper",
    "paper_writing",
}

AGENT_NAMES = RESEARCH_AGENT_NAMES


def _row_value(row, key: str, default=None):
    if row is None:
        return default
    if isinstance(row, dict):
        return row.get(key, default)
    if hasattr(row, "_mapping"):
        return row._mapping.get(key, default)
    if hasattr(row, "keys") and key in row.keys():
        return row[key]
    return default


def parse_intent(state: AgentState) -> AgentState:
    """Normalize agent_name."""
    name = state["agent_name"].lstrip("@").replace("-", "_")
    if name and name not in AGENT_NAMES:
        raise ValueError(f"Unknown agent: {name}")
    return {**state, "agent_name": name, "current_step": "parse_intent"}


def load_context(state: AgentState) -> AgentState:
    """Load workspace_path, hardware_info, project_topic, and relevant lessons."""
    settings = get_settings()
    workspace_root = state["context_variables"].get(
        "workspace_root", settings.workspace_root
    )
    workspace_path = create_workspace(state["project_uuid"], workspace_root)
    hw = get_hardware_info()
    db = get_db()
    row = db.execute(
        "SELECT topic FROM projects WHERE uuid=?", (state["project_uuid"],)
    ).fetchone()
    topic = _row_value(row, "topic", "")

    store = LessonStore(workspace_path)
    lessons = store.get_relevant(state["agent_name"])
    lessons_text = format_lessons(lessons)

    return {
        **state,
        "workspace_path": workspace_path,
        "hardware_info": hw,
        "project_topic": topic,
        "context_variables": {
            **state["context_variables"],
            "prior_lessons": lessons_text,
        },
        "current_step": "load_context",
    }


async def dispatch_agent(state: AgentState) -> AgentState:
    """Resolve the selected agent from the registry and run it."""
    agent_fn = get_agent(state["agent_name"])
    result_state = await agent_fn(state)
    return {**result_state, "current_step": "dispatch"}


def check_result(state: AgentState) -> str:
    """Route based on result type."""
    result = state.get("result")
    if result is None:
        return "dispatch"
    if result["status"] in ("success", "partial"):
        return "save_run"
    return "increment_retry" if state.get("retry_count", 0) < 3 else "save_error"


def save_run(state: AgentState) -> AgentState:
    """Persist a successful or partial run and reset the project status."""
    db = get_db()
    result = state.get("result")
    agent_run_uuid = state["context_variables"].get("agent_run_uuid", "")
    if result:
        db.execute(
            "UPDATE agent_runs SET status=?, result_type=?, output_files=?, finished_at=datetime('now') WHERE uuid=?",
            (
                "completed" if result["status"] == "success" else "partial",
                result["status"],
                ",".join(result.get("files", [])),
                agent_run_uuid,
            ),
        )
        db.execute(
            "UPDATE projects SET status='idle' WHERE uuid=?", (state["project_uuid"],)
        )
        db.commit()
    return {**state, "current_step": "save_run"}


def save_error(state: AgentState) -> AgentState:
    """Save failed run to DB when retries are exhausted and reset project status."""
    db = get_db()
    result = state.get("result")
    agent_run_uuid = state["context_variables"].get("agent_run_uuid", "")
    if result:
        db.execute(
            "UPDATE agent_runs SET status='failed', result_type='failed', error_message=?, finished_at=datetime('now') WHERE uuid=?",
            (result.get("error", "Unknown failure"), agent_run_uuid),
        )
    db.execute(
        "UPDATE projects SET status='idle' WHERE uuid=?", (state["project_uuid"],)
    )
    db.commit()
    return {**state, "current_step": "save_error"}


def increment_retry(state: AgentState) -> AgentState:
    """Increment retry counter and clear result for next dispatch."""
    return {
        **state,
        "retry_count": state.get("retry_count", 0) + 1,
        "result": None,
        "current_step": "increment_retry",
    }


def check_hitl_gate(state: AgentState) -> AgentState:
    """Create HITL gate if agent requires approval."""
    settings = get_settings()
    manager = HITLGateManager()
    if manager.should_gate(state["agent_name"], settings.hitl_gates_enabled):
        run_uuid = state["context_variables"].get("agent_run_uuid", "")
        gate_uuid = manager.create_gate(
            state["project_uuid"], run_uuid, state["agent_name"]
        )
        return {
            **state,
            "context_variables": {
                **state["context_variables"],
                "gate_uuid": gate_uuid,
                "gate_pending": True,
            },
            "current_step": "check_hitl_gate",
        }
    return {**state, "current_step": "check_hitl_gate"}


def _aggregate_by_model(token_log: list[dict]) -> dict[str, dict]:
    models: dict[str, dict] = {}
    for entry in token_log:
        m = entry["model"]
        if m not in models:
            models[m] = {"prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0}
        models[m]["prompt_tokens"] += entry["prompt_tokens"]
        models[m]["completion_tokens"] += entry["completion_tokens"]
        models[m]["cost_usd"] = round(models[m]["cost_usd"] + entry["cost_usd"], 6)
    return models


async def run_agent(
    agent_name: str,
    task_input: str,
    project_uuid: str,
    workspace_root: str = "./workspaces",
    middleware_chain: MiddlewareChain | None = None,
    extra_context: dict | None = None,
) -> AsyncGenerator[str, None]:
    """Run a single agent and stream structured runtime events to the UI."""
    TOTAL_STEPS = 4

    run_uuid = str(uuid_lib.uuid4())
    trace_id = str(uuid_lib.uuid4())
    requested_agent = agent_name.lstrip("@").replace("-", "_") or "auto"
    extra_context = extra_context or {}
    session_id = str(extra_context.get("session_id") or project_uuid)
    detected_language = extra_context.get("detected_language") or _detect_language(task_input)
    if detected_language:
        extra_context = {**extra_context, "detected_language": detected_language}

    db = get_db()
    db.execute(
        "INSERT INTO agent_runs (uuid, project_uuid, agent_name, status, input_payload) VALUES (?,?,?,?,?)",
        (run_uuid, project_uuid, requested_agent, "running", task_input),
    )
    db.execute("UPDATE projects SET status='running' WHERE uuid=?", (project_uuid,))
    db.commit()

    create_run_record(
        project_uuid=project_uuid,
        session_id=session_id,
        run_id=run_uuid,
        trace_id=trace_id,
        agent_name=requested_agent,
        requested_agent=requested_agent,
        status="running",
    )
    trace_context = build_runtime_trace_context(
        project_uuid=project_uuid,
        session_id=session_id,
        run_id=run_uuid,
        trace_id=trace_id,
    )
    runtime_agent_name = requested_agent

    state: AgentState = {
        "project_uuid": project_uuid,
        "workspace_path": "",
        "project_topic": "",
        "hardware_info": {},
        "task_input": task_input,
        "agent_name": agent_name,
        "messages": [],
        "context_variables": {
            "agent_run_uuid": run_uuid,
            "workspace_root": workspace_root,
            "session_id": session_id,
            "trace_id": trace_id,
            **extra_context,
        },
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
        "token_log": [],
    }

    def _persist_runtime_payload(payload: dict, *, event_type: str, status: str) -> None:
        metadata = {
            **payload.get("metadata", {}),
            "session_id": session_id,
            "trace_id": trace_id,
            "run_id": run_uuid,
            "type": payload.get("type"),
            "kind": payload.get("kind"),
            "title": payload.get("title"),
            "detail": payload.get("detail"),
            "text": payload.get("text"),
            "step": payload.get("step"),
            "step_number": payload.get("step_number"),
            "total_steps": payload.get("total_steps"),
        }
        agent_for_event = payload.get("agent") or state.get("agent_name") or runtime_agent_name
        persist_run_event(
            build_runtime_event_record(
                project_uuid=project_uuid,
                timestamp=payload["timestamp"],
                trace_id=trace_id,
                session_id=session_id,
                run_id=run_uuid,
                event_type=event_type,
                agent_name=agent_for_event,
                status=status,
                metadata=metadata,
            )
        )
        emit_trace_event(
            build_trace_event(
                trace_id=trace_id,
                session_id=session_id,
                run_id=run_uuid,
                agent_name=agent_for_event,
                event_type=event_type,
                metadata=metadata,
            )
        )
        mirror_runtime_event_to_terminal(
            payload=payload,
            context=trace_context,
            event_type=event_type,
            status=status,
        )

    def _emit_runtime_log(*, kind: str, title: str, detail: str, agent: str, step: str, step_number: int, status: str, metadata: dict | None = None) -> str:
        payload = build_runtime_log_event(
            kind=kind,
            title=title,
            detail=detail,
            agent=agent,
            step=step,
            step_number=step_number,
            total_steps=TOTAL_STEPS,
            session_id=session_id,
            run_id=run_uuid,
            trace_id=trace_id,
            project_uuid=project_uuid,
            metadata=metadata,
        )
        _persist_runtime_payload(payload, event_type=f"runtime.{step}", status=status)
        return dump_runtime_event(payload)

    def _emit_runtime_result(*, text: str, agent: str, status: str) -> str:
        payload = build_runtime_result_event(
            text=text,
            agent=agent,
            session_id=session_id,
            run_id=run_uuid,
            trace_id=trace_id,
            project_uuid=project_uuid,
            metadata={"status": status},
        )
        _persist_runtime_payload(payload, event_type="runtime.result", status=status)
        return dump_runtime_event(payload)

    log_event(project_uuid, agent_name=runtime_agent_name, step="start", event_type="agent_start", status="running", workspace_root=workspace_root)
    yield _emit_runtime_log(
        kind="operate",
        title="Starting agent run",
        detail=f"Preparing @{runtime_agent_name} for execution.",
        agent=runtime_agent_name,
        step="start",
        step_number=0,
        status="running",
    )

    yield json.dumps({
        "type": "step_start",
        "step_name": "parse_intent",
        "step_number": 1,
        "total_steps": TOTAL_STEPS,
    })
    try:
        state = parse_intent(state)
        runtime_agent_name = state["agent_name"] or requested_agent
        routing = state["context_variables"].get("routing")
        if routing is None:
            routing = route_request(
                message=state["task_input"],
                agent_name=state["agent_name"],
                attachments=state["context_variables"].get("chat_attachments", []),
                chat_history=state["context_variables"].get("chat_history", []),
            )
        if is_agent_route(routing):
            state = {**state, "agent_name": routing["agent_name"]}
            runtime_agent_name = routing["agent_name"]
        analysis_intent = classify_analysis_intent(
            state["task_input"],
            state["context_variables"].get("chat_attachments", []),
            state["context_variables"].get("chat_history", []),
        )
        tabular_context_detected = has_tabular_data_context(
            state["context_variables"].get("chat_attachments", []),
            state["context_variables"].get("chat_history", []),
        )
        state = {
            **state,
            "context_variables": {
                **state["context_variables"],
                "routing": routing,
                "analysis_intent": analysis_intent["kind"],
                "analysis_intent_reason": analysis_intent["reason"],
                "requested_agent": requested_agent,
                "tabular_context_detected": tabular_context_detected,
            },
        }
        decision = evaluate_agent_request(
            requested_agent=state["agent_name"] or requested_agent,
            task_input=state["task_input"],
            attachments=state["context_variables"].get("chat_attachments", []),
        )
        if decision.status == "unsupported":
            state = {
                **state,
                "result": {
                    "status": "unsupported",
                    "output": {"summary": decision.reason},
                    "files": [],
                    "error": decision.reason,
                },
            }
            update_run_record(
                run_uuid,
                agent_name=state["agent_name"] or requested_agent,
                status="unsupported",
                completed=True,
            )
            log_event(project_uuid, agent_name=state["agent_name"] or agent_name, step="parse_intent", event_type="step_complete", status="unsupported", workspace_root=workspace_root)
            yield json.dumps({
                "type": "step_complete",
                "step_name": "parse_intent",
                "step_number": 1,
                "total_steps": TOTAL_STEPS,
            })
            yield _emit_runtime_log(
                kind="fault",
                title="Request is unsupported for selected agent",
                detail=decision.reason,
                agent=state["agent_name"] or agent_name or requested_agent,
                step="parse_intent",
                step_number=1,
                status="unsupported",
            )
            yield json.dumps({
                "type": "step_start",
                "step_name": "complete",
                "step_number": 4,
                "total_steps": TOTAL_STEPS,
            })
            yield _emit_runtime_log(
                kind="fault",
                title="Agent run completed",
                detail=f"{state['agent_name']} finished with status unsupported.",
                agent=state["agent_name"] or requested_agent,
                step="complete",
                step_number=4,
                status="unsupported",
                metadata={"status": "unsupported"},
            )
            yield _emit_runtime_result(
                text=decision.reason,
                agent=state["agent_name"] or requested_agent,
                status="unsupported",
            )
            yield json.dumps({
                "type": "step_complete",
                "step_name": "complete",
                "step_number": 4,
                "total_steps": TOTAL_STEPS,
            })
            db.execute(
                "UPDATE agent_runs SET status='failed', result_type='unsupported', error_message=?, finished_at=datetime('now') WHERE uuid=?",
                (decision.reason, run_uuid),
            )
            db.execute("UPDATE projects SET status='idle' WHERE uuid=?", (project_uuid,))
            db.commit()
            db.close()
            return
        update_run_record(run_uuid, agent_name=state["agent_name"] or requested_agent, status="running")
        log_event(project_uuid, agent_name=state["agent_name"] or agent_name, step="parse_intent", event_type="step_complete", status="success", workspace_root=workspace_root)
        yield json.dumps({
            "type": "step_complete",
            "step_name": "parse_intent",
            "step_number": 1,
            "total_steps": TOTAL_STEPS,
        })
        yield _emit_runtime_log(
            kind="analyze",
            title="Parsed request intent",
            detail="The system identified the request type, analysis intent, and selected the execution path.",
            agent=state["agent_name"] or agent_name,
            step="parse_intent",
            step_number=1,
            status="running",
            metadata={
                "routing": routing,
                "analysis_intent": state["context_variables"].get("analysis_intent"),
                "analysis_intent_reason": state["context_variables"].get("analysis_intent_reason"),
                "requested_agent": requested_agent,
                "tabular_context_detected": state["context_variables"].get("tabular_context_detected"),
            },
        )
    except Exception as exc:
        log_event(project_uuid, agent_name=agent_name, step="parse_intent", event_type="step_failed", status="failed", error=str(exc), workspace_root=workspace_root)
        yield json.dumps({
            "type": "step_error",
            "step_name": "parse_intent",
            "step_number": 1,
            "total_steps": TOTAL_STEPS,
            "error": str(exc),
        })
        yield _emit_runtime_log(
            kind="fault",
            title="Setup failed during intent parsing",
            detail=str(exc),
            agent=agent_name or "auto",
            step="parse_intent",
            step_number=1,
            status="failed",
        )
        db.execute(
            "UPDATE agent_runs SET status='failed', result_type='failed', error_message=?, finished_at=datetime('now') WHERE uuid=?",
            (str(exc), run_uuid),
        )
        db.execute("UPDATE projects SET status='idle' WHERE uuid=?", (project_uuid,))
        db.commit()
        update_run_record(run_uuid, agent_name=requested_agent, status="failed", completed=True)
        yield json.dumps({
            "type": "step_complete",
            "step_name": "complete",
            "step_number": 4,
            "total_steps": TOTAL_STEPS,
        })
        db.close()
        return

    yield json.dumps({
        "type": "step_start",
        "step_name": "load_context",
        "step_number": 2,
        "total_steps": TOTAL_STEPS,
    })
    try:
        if is_agent_route(routing):
            state = load_context(state)
        log_event(project_uuid, agent_name=state["agent_name"] or agent_name, step="load_context", event_type="step_complete", status="success", workspace_root=workspace_root)
        yield json.dumps({
            "type": "step_complete",
            "step_name": "load_context",
            "step_number": 2,
            "total_steps": TOTAL_STEPS,
        })
        yield _emit_runtime_log(
            kind="operate",
            title="Loaded runtime context",
            detail="Workspace, project state, and supporting context are ready for execution.",
            agent=state["agent_name"] or agent_name,
            step="load_context",
            step_number=2,
            status="running",
        )
    except Exception as exc:
        log_event(project_uuid, agent_name=agent_name, step="load_context", event_type="step_failed", status="failed", error=str(exc), workspace_root=workspace_root)
        yield json.dumps({
            "type": "step_error",
            "step_name": "load_context",
            "step_number": 2,
            "total_steps": TOTAL_STEPS,
            "error": str(exc),
        })
        yield _emit_runtime_log(
            kind="fault",
            title="Setup failed while loading context",
            detail=str(exc),
            agent=agent_name or "auto",
            step="load_context",
            step_number=2,
            status="failed",
        )
        db.execute(
            "UPDATE agent_runs SET status='failed', result_type='failed', error_message=?, finished_at=datetime('now') WHERE uuid=?",
            (str(exc), run_uuid),
        )
        db.execute("UPDATE projects SET status='idle' WHERE uuid=?", (project_uuid,))
        db.commit()
        update_run_record(run_uuid, agent_name=state.get("agent_name") or requested_agent, status="failed", completed=True)
        yield json.dumps({
            "type": "step_complete",
            "step_name": "complete",
            "step_number": 4,
            "total_steps": TOTAL_STEPS,
        })
        db.close()
        return

    yield json.dumps({
        "type": "step_start",
        "step_name": "dispatch",
        "step_number": 3,
        "total_steps": TOTAL_STEPS,
    })

    while True:
        try:
            if is_auto_route(routing):
                state = await get_agent("ask_agent")(state)
            else:
                if middleware_chain:
                    state = await middleware_chain.run(state, dispatch_agent)
                else:
                    state = await dispatch_agent(state)
        except KeyError:
            log_event(project_uuid, agent_name=state["agent_name"], step="dispatch", event_type="step_failed", status="partial", error="Agent not implemented", workspace_root=workspace_root)
            yield _emit_runtime_log(
                kind="fault",
                title="Agent is not implemented",
                detail=f"{state['agent_name']} is unavailable, so the run is returning a stub result.",
                agent=state["agent_name"],
                step="dispatch",
                step_number=3,
                status="partial",
            )
            state = {
                **state,
                "result": {
                    "status": "partial",
                    "output": {"summary": "stub"},
                    "files": [],
                    "error": "Agent not implemented",
                },
            }
        except Exception as exc:
            log_event(project_uuid, agent_name=state["agent_name"], step="dispatch", event_type="step_failed", status="failed", error=str(exc), workspace_root=workspace_root)
            yield json.dumps({
                "type": "step_error",
                "step_name": "dispatch",
                "step_number": 3,
                "total_steps": TOTAL_STEPS,
                "error": str(exc),
            })
            yield _emit_runtime_log(
                kind="fault",
                title="Agent execution failed",
                detail=str(exc),
                agent=state["agent_name"],
                step="dispatch",
                step_number=3,
                status="failed",
            )
            state = {
                **state,
                "result": {
                    "status": "failed",
                    "output": {"summary": f"Execution error: {exc}"},
                    "files": [],
                    "error": str(exc),
                },
            }

        route = check_result(state)
        if route == "save_run":
            state = save_run(state)
            update_run_record(
                run_uuid,
                agent_name=state["agent_name"] or requested_agent,
                status=state["result"]["status"],
                completed=True,
            )
            if state["result"] and state["result"]["status"] == "success":
                state = check_hitl_gate(state)
            yield json.dumps({
                "type": "step_complete",
                "step_name": "dispatch",
                "step_number": 3,
                "total_steps": TOTAL_STEPS,
            })
            break
        if route == "increment_retry":
            state = increment_retry(state)
            update_run_record(run_uuid, agent_name=state["agent_name"] or requested_agent, status="retrying")
            log_event(project_uuid, agent_name=state["agent_name"], step="retry", event_type="step_retry", status="retrying", workspace_root=workspace_root)
            yield _emit_runtime_log(
                kind="operate",
                title="Retrying agent execution",
                detail=f"Starting retry {state['retry_count']} after a failed attempt.",
                agent=state["agent_name"],
                step="retry",
                step_number=3,
                status="retrying",
                metadata={"retry_count": state["retry_count"]},
            )
            continue

        log_event(project_uuid, agent_name=state["agent_name"], step="dispatch", event_type="step_failed", status="failed", error="Retries exhausted", workspace_root=workspace_root)
        yield json.dumps({
            "type": "step_error",
            "step_name": "dispatch",
            "step_number": 3,
            "total_steps": TOTAL_STEPS,
            "error": "Retries exhausted",
        })
        yield _emit_runtime_log(
            kind="fault",
            title="Retries exhausted",
            detail="The agent could not complete successfully after all retry attempts.",
            agent=state["agent_name"],
            step="dispatch",
            step_number=3,
            status="failed",
        )
        state = save_error(state)
        update_run_record(run_uuid, agent_name=state["agent_name"] or requested_agent, status="failed", completed=True)
        break

    yield json.dumps({
        "type": "step_start",
        "step_name": "complete",
        "step_number": 4,
        "total_steps": TOTAL_STEPS,
    })

    final = state.get("result")
    if final:
        final_text = compose_final_answer(
            run_result=final,
            artifact_manifest=state.get("context_variables", {}).get(
                "artifact_manifest",
                {"artifacts": [], "warnings": [], "stale": False},
            ),
            language=state.get("context_variables", {}).get("detected_language"),
        )
        log_event(project_uuid, agent_name=state["agent_name"], step="complete", event_type="agent_complete", status=final["status"], workspace_root=workspace_root)
        yield _emit_runtime_log(
            kind="result" if final["status"] == "success" else ("extract" if final["status"] == "partial" else "fault"),
            title="Agent run completed",
            detail=f"{state['agent_name']} finished with status {final['status']}.",
            agent=state["agent_name"],
            step="complete",
            step_number=4,
            status=final["status"],
            metadata={"status": final["status"]},
        )
        yield _emit_runtime_result(
            text=final_text,
            agent=state["agent_name"],
            status=final["status"],
        )

        if final["status"] in ("partial", "failed") and state.get("workspace_path"):
            store = LessonStore(state["workspace_path"])
            store.add(Lesson(
                agent_name=state["agent_name"],
                error_type=final["status"],
                error_summary=(final.get("error") or final["output"].get("summary", ""))[:500],
                context=state.get("task_input", "")[:300],
                timestamp=datetime.now(timezone.utc).isoformat(),
            ))

    token_log: list = state.get("token_log", [])
    if token_log:
        total_prompt = sum(e["prompt_tokens"] for e in token_log)
        total_completion = sum(e["completion_tokens"] for e in token_log)
        total_cost = sum(e["cost_usd"] for e in token_log)
        yield json.dumps({
            "type": "cost",
            "data": {
                "total_prompt_tokens": total_prompt,
                "total_completion_tokens": total_completion,
                "total_cost_usd": round(total_cost, 4),
                "calls": len(token_log),
                "by_model": _aggregate_by_model(token_log),
            },
        })

    yield json.dumps({
        "type": "step_complete",
        "step_name": "complete",
        "step_number": 4,
        "total_steps": TOTAL_STEPS,
    })

    db.close()
    return


# ---------------------------------------------------------------------------
# Pipeline runner — chain agents with context carryover
# ---------------------------------------------------------------------------


@dataclass
class PipelineStep:
    agent_name: str
    task_input: str = ""


async def run_pipeline(
    project_uuid: str,
    steps: list[PipelineStep],
    workspace_root: str = "./workspaces",
    stop_on_failure: bool = True,
    middleware_chain: MiddlewareChain | None = None,
) -> AsyncGenerator[str, None]:
    """Run multiple agents in sequence and stream structured pipeline events."""
    pipeline_uuid = str(uuid_lib.uuid4())
    pipeline_total = len(steps)

    yield json.dumps({
        "type": "pipeline",
        "data": {
            "pipeline_uuid": pipeline_uuid,
            "total_steps": pipeline_total,
            "status": "started",
        },
    })

    shared_context: dict = {}
    shared_token_log: list = []
    pipeline_results: list[dict] = []
    pipeline_failed = False

    for i, step in enumerate(steps):
        agent_name = step.agent_name.lstrip("@").replace("-", "_")
        task_input = step.task_input
        step_num = i + 1

        yield json.dumps({
            "type": "pipeline",
            "data": {
                "step": step_num,
                "total_steps": pipeline_total,
                "agent": agent_name,
                "status": "running",
            },
        })
        yield dump_runtime_event(
            build_runtime_log_event(
                kind="operate",
                title="Starting pipeline step",
                detail=f"Preparing @{agent_name} as step {step_num} of {pipeline_total}.",
                agent=agent_name,
                step="pipeline_start",
                step_number=step_num,
                total_steps=pipeline_total,
                metadata={"pipeline_uuid": pipeline_uuid},
            )
        )

        run_uuid = str(uuid_lib.uuid4())
        db = get_db()
        db.execute(
            "INSERT INTO agent_runs (uuid, project_uuid, agent_name, status, input_payload) VALUES (?,?,?,?,?)",
            (run_uuid, project_uuid, agent_name, "running", task_input),
        )
        db.execute("UPDATE projects SET status='running' WHERE uuid=?", (project_uuid,))
        db.commit()

        state: AgentState = {
            "project_uuid": project_uuid,
            "workspace_path": "",
            "project_topic": "",
            "hardware_info": {},
            "task_input": task_input,
            "agent_name": agent_name,
            "messages": [],
            "context_variables": {
                **shared_context,
                "agent_run_uuid": run_uuid,
                "workspace_root": workspace_root,
            },
            "current_step": "",
            "step_outputs": {},
            "result": None,
            "retry_count": 0,
            "token_log": [],
        }

        try:
            state = parse_intent(state)
            state = load_context(state)
            yield dump_runtime_event(
                build_runtime_log_event(
                    kind="analyze",
                    title="Prepared pipeline step",
                    detail="Intent, workspace, and supporting context are ready for this agent.",
                    agent=state["agent_name"],
                    step="pipeline_setup",
                    step_number=step_num,
                    total_steps=pipeline_total,
                )
            )
        except Exception as exc:
            yield dump_runtime_event(
                build_runtime_log_event(
                    kind="fault",
                    title="Pipeline step setup failed",
                    detail=str(exc),
                    agent=agent_name,
                    step="pipeline_setup",
                    step_number=step_num,
                    total_steps=pipeline_total,
                )
            )
            db.execute(
                "UPDATE agent_runs SET status='failed', result_type='failed', error_message=?, finished_at=datetime('now') WHERE uuid=?",
                (str(exc), run_uuid),
            )
            db.commit()
            pipeline_results.append({"agent": agent_name, "status": "failed", "summary": str(exc)})
            if stop_on_failure:
                pipeline_failed = True
                break
            continue

        while True:
            try:
                if middleware_chain:
                    state = await middleware_chain.run(state, dispatch_agent)
                else:
                    state = await dispatch_agent(state)
            except KeyError:
                yield dump_runtime_event(
                    build_runtime_log_event(
                        kind="fault",
                        title="Agent is not implemented",
                        detail=f"{state['agent_name']} is unavailable, so the pipeline is returning a stub result.",
                        agent=state["agent_name"],
                        step="dispatch",
                        step_number=step_num,
                        total_steps=pipeline_total,
                    )
                )
                state = {
                    **state,
                    "result": {
                        "status": "partial",
                        "output": {"summary": "stub"},
                        "files": [],
                        "error": "Agent not implemented",
                    },
                }
            except Exception as exc:
                yield dump_runtime_event(
                    build_runtime_log_event(
                        kind="fault",
                        title="Pipeline step execution failed",
                        detail=str(exc),
                        agent=state["agent_name"],
                        step="dispatch",
                        step_number=step_num,
                        total_steps=pipeline_total,
                    )
                )
                state = {
                    **state,
                    "result": {
                        "status": "failed",
                        "output": {"summary": f"Execution error: {exc}"},
                        "files": [],
                        "error": str(exc),
                    },
                }

            route = check_result(state)
            if route == "save_run":
                state = save_run(state)
                if state["result"] and state["result"]["status"] == "success":
                    state = check_hitl_gate(state)
                break
            if route == "increment_retry":
                state = increment_retry(state)
                yield dump_runtime_event(
                    build_runtime_log_event(
                        kind="operate",
                        title="Retrying pipeline step",
                        detail=f"Starting retry {state['retry_count']} after a failed attempt.",
                        agent=state["agent_name"],
                        step="retry",
                        step_number=step_num,
                        total_steps=pipeline_total,
                        metadata={"retry_count": state["retry_count"]},
                    )
                )
                continue

            yield dump_runtime_event(
                build_runtime_log_event(
                    kind="fault",
                    title="Retries exhausted",
                    detail="The pipeline step could not complete successfully after all retry attempts.",
                    agent=state["agent_name"],
                    step="dispatch",
                    step_number=step_num,
                    total_steps=pipeline_total,
                )
            )
            state = save_error(state)
            break

        final = state.get("result")
        if final:
            yield dump_runtime_event(
                build_runtime_log_event(
                    kind="result" if final["status"] == "success" else ("extract" if final["status"] == "partial" else "fault"),
                    title="Pipeline step completed",
                    detail=f"{state['agent_name']} finished with status {final['status']}.",
                    agent=state["agent_name"],
                    step="complete",
                    step_number=step_num,
                    total_steps=pipeline_total,
                    metadata={"status": final["status"], "pipeline_uuid": pipeline_uuid},
                )
            )
            yield dump_runtime_event(
                build_runtime_result_event(
                    text=final["output"].get("summary", ""),
                    agent=state["agent_name"],
                    metadata={"status": final["status"], "pipeline_uuid": pipeline_uuid},
                )
            )

        shared_context.update(state.get("context_variables", {}))
        shared_token_log.extend(state.get("token_log", []))

        agent_status = final["status"] if final else "failed"
        pipeline_results.append({
            "agent": agent_name,
            "status": agent_status,
            "summary": final.get("output", {}).get("summary", "") if final else "",
        })

        if agent_status == "failed" and stop_on_failure:
            pipeline_failed = True
            break

    success_count = sum(1 for r in pipeline_results if r["status"] == "success")
    total = len(pipeline_results)
    yield json.dumps({
        "type": "pipeline",
        "data": {
            "pipeline_uuid": pipeline_uuid,
            "status": "failed" if pipeline_failed else "completed",
            "success_count": success_count,
            "total_steps": total,
            "results": pipeline_results,
        },
    })

    if shared_token_log:
        total_prompt = sum(e["prompt_tokens"] for e in shared_token_log)
        total_completion = sum(e["completion_tokens"] for e in shared_token_log)
        total_cost = sum(e["cost_usd"] for e in shared_token_log)
        yield json.dumps({
            "type": "cost",
            "data": {
                "total_prompt_tokens": total_prompt,
                "total_completion_tokens": total_completion,
                "total_cost_usd": round(total_cost, 4),
                "calls": len(shared_token_log),
                "by_model": _aggregate_by_model(shared_token_log),
            },
        })

    return
