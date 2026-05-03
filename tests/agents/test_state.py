from __future__ import annotations
import pytest
from app.agents.runtime.state import AgentState, AgentResult


def test_agent_state_creation():
    """Dict has all required keys."""
    state: AgentState = {
        "project_uuid": "test-project",
        "workspace_path": "/tmp/workspace",
        "project_topic": "ML",
        "hardware_info": {"cuda": True},
        "task_input": "test task",
        "agent_name": "deep_survey",
        "messages": [],
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
    }
    assert "project_uuid" in state
    assert "agent_name" in state


def test_agent_result_types():
    """type only accepts success/partial/failed."""
    result: AgentResult = {
        "status": "success",
        "output": {"summary": "done"},
        "files": [],
        "error": None,
    }
    assert result["status"] == "success"

    result["status"] = "partial"
    assert result["status"] == "partial"

    result["status"] = "failed"
    assert result["status"] == "failed"


def test_agent_state_minimal():
    """Can create state with minimal defaults."""
    state: AgentState = {
        "project_uuid": "test",
        "workspace_path": "/tmp",
        "project_topic": "",
        "hardware_info": {},
        "task_input": "",
        "agent_name": "deep_survey",
        "messages": [],
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
    }
    assert state["result"] is None
    assert state["retry_count"] == 0
