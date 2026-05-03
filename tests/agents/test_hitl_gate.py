from __future__ import annotations

import pytest
from sqlalchemy import text

from app.agents.runtime.hitl_gate import HITLGateManager


def _create_agent_run(
    test_db, project_uuid: str, run_uuid: str, agent_name: str
) -> None:
    with test_db.connect() as conn:
        conn.execute(
            text(
                "INSERT INTO agent_runs (uuid, project_uuid, agent_name, status, input_payload) VALUES (:uuid, :project_uuid, :agent_name, :status, :input_payload)"
            ),
            {
                "uuid": run_uuid,
                "project_uuid": project_uuid,
                "agent_name": agent_name,
                "status": "running",
                "input_payload": "{}",
            },
        )
        conn.commit()


def test_should_gate_enabled():
    manager = HITLGateManager()
    assert manager.should_gate("deep_survey", True) is True


def test_should_gate_disabled():
    manager = HITLGateManager()
    assert manager.should_gate("deep_survey", False) is False


def test_should_gate_no_gate_agent():
    manager = HITLGateManager()
    assert manager.should_gate("data_analysis", True) is False


def test_create_gate_returns_uuid(test_db, project_uuid):
    _create_agent_run(test_db, project_uuid, "run-1", "deep_survey")
    manager = HITLGateManager()
    gate_uuid = manager.create_gate(project_uuid, "run-1", "deep_survey")
    assert isinstance(gate_uuid, str)
    assert len(gate_uuid) > 10


def test_create_gate_stored(test_db, project_uuid):
    _create_agent_run(test_db, project_uuid, "run-2", "method_design")
    manager = HITLGateManager()
    gate_uuid = manager.create_gate(project_uuid, "run-2", "method_design")
    gate = manager.get_gate(gate_uuid)
    assert gate is not None
    assert gate["status"] == "pending"
    assert gate["gate_name"] == "post_method"


def test_create_gate_invalid_agent(test_db, project_uuid):
    _create_agent_run(test_db, project_uuid, "run-3", "data_analysis")
    manager = HITLGateManager()
    with pytest.raises(ValueError):
        manager.create_gate(project_uuid, "run-3", "data_analysis")


def test_approve(test_db, project_uuid):
    _create_agent_run(test_db, project_uuid, "run-4", "auto_experiment")
    manager = HITLGateManager()
    gate_uuid = manager.create_gate(project_uuid, "run-4", "auto_experiment")
    manager.approve(gate_uuid)
    gate = manager.get_gate(gate_uuid)
    assert gate is not None
    assert gate["status"] == "approved"
    assert gate["decided_at"] is not None


def test_reject_with_feedback(test_db, project_uuid):
    _create_agent_run(test_db, project_uuid, "run-5", "deep_survey")
    manager = HITLGateManager()
    gate_uuid = manager.create_gate(project_uuid, "run-5", "deep_survey")
    manager.reject(gate_uuid, "Need more papers")
    gate = manager.get_gate(gate_uuid)
    assert gate is not None
    assert gate["status"] == "rejected"
    assert gate["feedback"] == "Need more papers"


def test_get_pending_empty(test_db, project_uuid):
    manager = HITLGateManager()
    assert manager.get_pending(project_uuid) == []


def test_get_pending_filters_approved(test_db, project_uuid):
    _create_agent_run(test_db, project_uuid, "run-6", "deep_survey")
    manager = HITLGateManager()
    gate_uuid = manager.create_gate(project_uuid, "run-6", "deep_survey")
    manager.approve(gate_uuid)
    pending = manager.get_pending(project_uuid)
    assert pending == []


def test_get_gate_not_found(test_db):
    manager = HITLGateManager()
    assert manager.get_gate("missing") is None


def test_approve_nonexistent(test_db):
    manager = HITLGateManager()
    manager.approve("missing")
