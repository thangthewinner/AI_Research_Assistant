from __future__ import annotations
from app.agents.state import AgentState, AgentResult


def case_resolved(
    state: AgentState, result_summary: str, output_files: list[str]
) -> AgentState:
    """Signal FULL SUCCESS."""
    return {
        **state,
        "result": {
            "type": "success",
            "summary": result_summary,
            "output_files": output_files,
            "failure_reason": None,
        },
    }


def case_partial(
    state: AgentState,
    result_summary: str,
    reason: str,
    output_files: list[str],
) -> AgentState:
    """Signal PARTIAL SUCCESS."""
    return {
        **state,
        "result": {
            "type": "partial",
            "summary": result_summary,
            "output_files": output_files,
            "failure_reason": reason,
        },
    }


def case_not_resolved(state: AgentState, failure_reason: str) -> AgentState:
    """Signal COMPLETE FAILURE."""
    return {
        **state,
        "result": {
            "type": "failed",
            "summary": "",
            "output_files": [],
            "failure_reason": failure_reason,
        },
    }


def route_termination(state: AgentState) -> str:
    """LangGraph conditional edge function."""
    result = state.get("result")
    if result is None:
        return "continue"
    if result["type"] in ("success", "partial"):
        return "done"
    if result["type"] == "failed":
        return "retry" if state.get("retry_count", 0) < 3 else "done"
    return "continue"
