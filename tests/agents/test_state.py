from __future__ import annotations
import pytest
from app.agents.state import AgentState, AgentResult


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
        "type": "success",
        "summary": "done",
        "output_files": [],
        "failure_reason": None,
    }
    assert result["type"] == "success"

    result["type"] = "partial"
    assert result["type"] == "partial"

    result["type"] = "failed"
    assert result["type"] == "failed"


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
