from __future__ import annotations
from app.agents.runtime.state import AgentState, AgentResult


def case_resolved(
    state: AgentState, result_summary: str, output_files: list[str]
) -> AgentState:
    return {
        **state,
        "result": {
            "status": "success",
            "output": {"summary": result_summary},
            "files": output_files,
            "error": None,
        },
    }


def case_partial(
    state: AgentState,
    result_summary: str,
    reason: str,
    output_files: list[str],
) -> AgentState:
    return {
        **state,
        "result": {
            "status": "partial",
            "output": {"summary": result_summary},
            "files": output_files,
            "error": reason,
        },
    }


def case_not_resolved(state: AgentState, failure_reason: str) -> AgentState:
    return {
        **state,
        "result": {
            "status": "failed",
            "output": {},
            "files": [],
            "error": failure_reason,
        },
    }


def route_termination(state: AgentState) -> str:
    result = state.get("result")
    if result is None:
        return "continue"
    if result["status"] in ("success", "partial"):
        return "done"
    if result["status"] == "failed":
        return "retry" if state.get("retry_count", 0) < 3 else "done"
    return "continue"
