from __future__ import annotations

from app.core.config import Settings


def test_settings_defaults():
    s = Settings(_env_file=None)
    assert s.llm_model_heavy == "openai/gpt-4o"
    assert s.llm_model_fast == "openai/gpt-4o-mini"
    assert s.workspace_root == "./workspaces"
    assert s.code_exec_timeout == 300
    assert s.hitl_gates_enabled is True


def test_settings_env_override(monkeypatch):
    monkeypatch.setenv("LLM_MODEL_HEAVY", "openai/gpt-4.1")
    monkeypatch.setenv("WORKSPACE_ROOT", "/tmp/ws")
    monkeypatch.setenv("CODE_EXEC_TIMEOUT", "120")
    monkeypatch.setenv("HITL_GATES_ENABLED", "false")

    s = Settings(_env_file=None)
    assert s.llm_model_heavy == "openai/gpt-4.1"
    assert s.workspace_root == "/tmp/ws"
    assert s.code_exec_timeout == 120
    assert s.hitl_gates_enabled is False
