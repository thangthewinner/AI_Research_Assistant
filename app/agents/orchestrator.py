from __future__ import annotations
import json
import uuid as uuid_lib
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.agents.state import AgentState
from app.agents.registry import get as get_agent
from app.agents.hitl_gate import HITLGateManager
from app.agents.lesson_store import Lesson, LessonStore, format_lessons
from app.core.logging import log_event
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

MODE_HANDLER_NAMES = {"ask", "plan"}

AGENT_NAMES = RESEARCH_AGENT_NAMES | MODE_HANDLER_NAMES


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
    if name not in AGENT_NAMES:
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

    # Load relevant lessons from prior failures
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
    """Dispatch to agent sub-graph (Phase 5 stub)."""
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
    """Save successful/failed run to DB and reset project status."""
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


VALID_MODES = {"ask", "plan", "execute"}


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
    mode: str = "execute",
    middleware_chain: MiddlewareChain | None = None,
    extra_context: dict | None = None,
) -> AsyncGenerator[str, None]:
    """Main entry point called by the UI."""
    TOTAL_STEPS = 4

    if mode not in VALID_MODES:
        log_event(project_uuid, agent_name=agent_name, step="validate_mode", event_type="step_failed", status="failed", error=f"Invalid mode: {mode}", workspace_root=workspace_root)
        yield json.dumps({
            "type": "step_error",
            "step_name": "validate",
            "step_number": 1,
            "total_steps": TOTAL_STEPS,
            "error": f"Invalid mode: {mode}",
        })
        yield json.dumps({"type": "result", "text": f"✗ Invalid mode '{mode}'. Must be one of: {', '.join(sorted(VALID_MODES))}"})
        return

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
            "agent_run_uuid": run_uuid,
            "workspace_root": workspace_root,
            **(extra_context or {}),
        },
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
        "mode": mode,
        "token_log": [],
    }

    log_event(project_uuid, agent_name=agent_name, step="start", event_type="agent_start", status="running", workspace_root=workspace_root)
    yield json.dumps({
        "type": "log",
        "text": f"⟳ Starting @{agent_name} (mode: {mode})...",
        "step_number": 0,
        "total_steps": TOTAL_STEPS,
    })

    yield json.dumps({
        "type": "step_start",
        "step_name": "parse_intent",
        "step_number": 1,
        "total_steps": TOTAL_STEPS,
    })
    try:
        state = parse_intent(state)
        log_event(project_uuid, agent_name=agent_name, step="parse_intent", event_type="step_complete", status="success", workspace_root=workspace_root)
        yield json.dumps({
            "type": "step_complete",
            "step_name": "parse_intent",
            "step_number": 1,
            "total_steps": TOTAL_STEPS,
        })
        yield json.dumps({
            "type": "log",
            "text": "⟳ Step: parse_intent",
            "step_number": 1,
            "total_steps": TOTAL_STEPS,
        })
    except Exception as exc:
        log_event(project_uuid, agent_name=agent_name, step="parse_intent", event_type="step_failed", status="failed", error=str(exc), workspace_root=workspace_root)
        yield json.dumps({
            "type": "step_error",
            "step_name": "parse_intent",
            "step_number": 1,
            "total_steps": TOTAL_STEPS,
            "error": str(exc),
        })
        yield json.dumps({
            "type": "log",
            "text": f"✗ Setup failed: {exc}",
            "step_number": 1,
            "total_steps": TOTAL_STEPS,
        })
        db.execute(
            "UPDATE agent_runs SET status='failed', result_type='failed', error_message=?, finished_at=datetime('now') WHERE uuid=?",
            (str(exc), run_uuid),
        )
        db.commit()
        yield json.dumps({
            "type": "step_complete",
            "step_name": "complete",
            "step_number": 4,
            "total_steps": TOTAL_STEPS,
        })
        return

    yield json.dumps({
        "type": "step_start",
        "step_name": "load_context",
        "step_number": 2,
        "total_steps": TOTAL_STEPS,
    })
    try:
        state = load_context(state)
        log_event(project_uuid, agent_name=agent_name, step="load_context", event_type="step_complete", status="success", workspace_root=workspace_root)
        yield json.dumps({
            "type": "step_complete",
            "step_name": "load_context",
            "step_number": 2,
            "total_steps": TOTAL_STEPS,
        })
        yield json.dumps({
            "type": "log",
            "text": "⟳ Step: load_context",
            "step_number": 2,
            "total_steps": TOTAL_STEPS,
        })
    except Exception as exc:
        log_event(project_uuid, agent_name=agent_name, step="load_context", event_type="step_failed", status="failed", error=str(exc), workspace_root=workspace_root)
        yield json.dumps({
            "type": "step_error",
            "step_name": "load_context",
            "step_number": 2,
            "total_steps": TOTAL_STEPS,
            "error": str(exc),
        })
        yield json.dumps({
            "type": "log",
            "text": f"✗ Setup failed: {exc}",
            "step_number": 2,
            "total_steps": TOTAL_STEPS,
        })
        db.execute(
            "UPDATE agent_runs SET status='failed', result_type='failed', error_message=?, finished_at=datetime('now') WHERE uuid=?",
            (str(exc), run_uuid),
        )
        db.commit()
        yield json.dumps({
            "type": "step_complete",
            "step_name": "complete",
            "step_number": 4,
            "total_steps": TOTAL_STEPS,
        })
        return

    yield json.dumps({
        "type": "step_start",
        "step_name": "dispatch",
        "step_number": 3,
        "total_steps": TOTAL_STEPS,
    })

    while True:
        try:
            if state["mode"] == "ask":
                state = await get_agent("ask")(state)
            elif state["mode"] == "plan":
                state = await get_agent("plan")(state)
            else:
                if middleware_chain:
                    state = await middleware_chain.run(state, dispatch_agent)
                else:
                    state = await dispatch_agent(state)
        except KeyError:
            log_event(project_uuid, agent_name=state["agent_name"], step="dispatch", event_type="step_failed", status="partial", error="Agent not implemented", workspace_root=workspace_root)
            yield json.dumps({
                "type": "log",
                "text": f"⚠ Agent '{state['agent_name']}' not yet implemented. Using stub.",
                "step_number": 3,
                "total_steps": TOTAL_STEPS,
            })
            state = {
                **state,
                "result": {
                    "type": "partial",
                    "summary": "stub",
                    "output_files": [],
                    "failure_reason": "Agent not implemented",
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
            yield json.dumps({
                "type": "log",
                "text": f"✗ Agent execution failed: {exc}",
                "step_number": 3,
                "total_steps": TOTAL_STEPS,
            })
            state = {
                **state,
                "result": {
                    "type": "failed",
                    "summary": f"Execution error: {exc}",
                    "output_files": [],
                    "failure_reason": str(exc),
                },
            }

        route = check_result(state)
        if route == "save_run":
            state = save_run(state)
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
            log_event(project_uuid, agent_name=state["agent_name"], step="retry", event_type="step_retry", status="retrying", workspace_root=workspace_root)
            yield json.dumps({
                "type": "log",
                "text": f"⟳ Step: retry {state['retry_count']}",
                "step_number": 3,
                "total_steps": TOTAL_STEPS,
            })
            continue

        log_event(project_uuid, agent_name=state["agent_name"], step="dispatch", event_type="step_failed", status="failed", error="Retries exhausted", workspace_root=workspace_root)
        yield json.dumps({
            "type": "step_error",
            "step_name": "dispatch",
            "step_number": 3,
            "total_steps": TOTAL_STEPS,
            "error": "Retries exhausted",
        })
        state = save_error(state)
        break

    yield json.dumps({
        "type": "step_start",
        "step_name": "complete",
        "step_number": 4,
        "total_steps": TOTAL_STEPS,
    })

    final = state.get("result")
    if final:
        status_icon = (
            "✓"
            if final["status"] == "success"
            else ("⚠" if final["status"] == "partial" else "✗")
        )
        log_event(project_uuid, agent_name=state["agent_name"], step="complete", event_type="agent_complete", status=final["status"], workspace_root=workspace_root)
        yield json.dumps({
            "type": "log",
            "text": f"{status_icon} {state['agent_name']} {final['status']}",
            "step_number": 4,
            "total_steps": TOTAL_STEPS,
        })
        yield json.dumps({"type": "result", "text": final["output"].get("summary", "")})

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

    return


# ---------------------------------------------------------------------------
# Pipeline runner — chain agents with context carryover
# ---------------------------------------------------------------------------


@dataclass
class PipelineStep:
    agent_name: str
    task_input: str = ""
    mode: str = "execute"


async def run_pipeline(
    project_uuid: str,
    steps: list[PipelineStep],
    workspace_root: str = "./workspaces",
    stop_on_failure: bool = True,
    middleware_chain: MiddlewareChain | None = None,
) -> AsyncGenerator[str, None]:
    pipeline_uuid = str(uuid_lib.uuid4())
    settings = get_settings()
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
        mode = step.mode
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
            "mode": mode,
            "token_log": [],
        }

        yield json.dumps({
            "type": "log",
            "text": f"⟳ Pipeline [{step_num}/{pipeline_total}] @{agent_name}...",
            "step_number": step_num,
            "total_steps": pipeline_total,
        })

        try:
            state = parse_intent(state)
            state = load_context(state)
        except Exception as exc:
            yield json.dumps({
                "type": "log",
                "text": f"✗ Setup failed: {exc}",
                "step_number": step_num,
                "total_steps": pipeline_total,
            })
            db.execute(
                "UPDATE agent_runs SET status='failed', result_type='failed', error_message=?, finished_at=datetime('now') WHERE uuid=?",
                (str(exc), run_uuid),
            )
            db.commit()
            if stop_on_failure:
                pipeline_failed = True
                break
            pipeline_results.append({"agent": agent_name, "status": "failed", "error": str(exc)})
            continue

        while True:
            try:
                if state["mode"] == "ask":
                    state = await get_agent("ask")(state)
                elif state["mode"] == "plan":
                    state = await get_agent("plan")(state)
                else:
                    if middleware_chain:
                        state = await middleware_chain.run(state, dispatch_agent)
                    else:
                        state = await dispatch_agent(state)
            except KeyError:
                yield json.dumps({
                    "type": "log",
                    "text": f"⚠ Agent '{state['agent_name']}' not yet implemented.",
                    "step_number": step_num,
                    "total_steps": pipeline_total,
                })
                state = {
                    **state,
                    "result": {
                        "type": "partial",
                        "summary": "stub",
                        "output_files": [],
                        "failure_reason": "Agent not implemented",
                    },
                }
            except Exception as exc:
                yield json.dumps({
                    "type": "log",
                    "text": f"✗ Agent execution failed: {exc}",
                    "step_number": step_num,
                    "total_steps": pipeline_total,
                })
                state = {
                    **state,
                    "result": {
                        "type": "failed",
                        "summary": f"Execution error: {exc}",
                        "output_files": [],
                        "failure_reason": str(exc),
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
                yield json.dumps({
                    "type": "log",
                    "text": f"⟳ Step: retry {state['retry_count']}",
                    "step_number": step_num,
                    "total_steps": pipeline_total,
                })
                continue

            state = save_error(state)
            break

        final = state.get("result")
        if final:
            status_icon = (
                "✓" if final["status"] == "success"
                else ("⚠" if final["status"] == "partial" else "✗")
            )
            yield json.dumps({
                "type": "log",
                "text": f"{status_icon} {state['agent_name']} {final['status']}",
                "step_number": step_num,
                "total_steps": pipeline_total,
            })
            yield json.dumps({"type": "result", "text": final["output"].get("summary", "")})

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
