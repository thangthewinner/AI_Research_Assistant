from __future__ import annotations
import pytest
from app.agents.common.base import (
    case_resolved,
    case_partial,
    case_not_resolved,
    route_termination,
)
from app.agents.runtime.state import AgentState


def test_case_resolved_sets_result():
    state: AgentState = {"retry_count": 0}
    result = case_resolved(state, "done", ["file1.txt"])
    assert result["result"]["status"] == "success"
    assert result["result"]["output"]["summary"] == "done"


def test_case_resolved_preserves_state():
    state: AgentState = {"retry_count": 1, "other_key": "value"}
    result = case_resolved(state, "done", [])
    assert result["retry_count"] == 1
    assert "other_key" in result


def test_case_partial_sets_reason():
    state = {}
    result = case_partial(state, "partial done", "missing data", ["file1.txt"])
    assert result["result"]["status"] == "partial"
    assert result["result"]["error"] == "missing data"


def test_case_not_resolved_empty_files():
    state = {}
    result = case_not_resolved(state, "failed reason")
    assert result["result"]["status"] == "failed"
    assert result["result"]["files"] == []


def test_route_none_result():
    state = {"result": None, "retry_count": 0}
    assert route_termination(state) == "continue"


def test_route_success():
    state = {
        "result": {
            "status": "success",
            "output": {},
            "files": [],
            "error": None,
        }
    }
    assert route_termination(state) == "done"


def test_route_partial():
    state = {
        "result": {
            "status": "partial",
            "output": {},
            "files": [],
            "error": "",
        }
    }
    assert route_termination(state) == "done"


def test_route_failed_with_retries():
    state = {
        "result": {
            "status": "failed",
            "output": {},
            "files": [],
            "error": "",
        },
        "retry_count": 1,
    }
    assert route_termination(state) == "retry"


def test_route_failed_exhausted():
    state = {
        "result": {
            "status": "failed",
            "output": {},
            "files": [],
            "error": "",
        },
        "retry_count": 3,
    }
    assert route_termination(state) == "done"
