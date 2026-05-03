from __future__ import annotations
import pytest
from app.agents.common.contracts import AgentResult, validate_agent_result


def test_valid_agent_result():
    r = AgentResult(
        agent_name="test",
        status="success",
        output={"key": "value"},
        references=[{"id": "1"}],
        citations=[{"id": "2"}],
        files=["file1.txt"],
        token_usage={"total": 100},
        error=None,
        lessons=[{"id": "3"}],
    )
    assert r.agent_name == "test"
    assert r.status == "success"
    assert validate_agent_result(r) is True


def test_invalid_status():
    with pytest.raises(Exception):
        AgentResult(
            agent_name="test",
            status="invalid_status",
            output={},
        )


def test_default_fields():
    r = AgentResult(agent_name="test", status="success", output={})
    assert r.references == []
    assert r.citations == []
    assert r.files == []
    assert r.token_usage == {}
    assert r.error is None
    assert r.lessons == []
