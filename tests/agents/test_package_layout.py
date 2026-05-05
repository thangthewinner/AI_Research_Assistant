from pathlib import Path

from app.agents.runtime.state import AgentState, AgentResult
from app.agents.runtime.registry import list_agents
from app.agents.runtime.router import route_request
from app.agents.runtime.hitl_gate import HITLGateManager
from app.agents.runtime.orchestrator import run_agent
from app.agents.common.base import case_resolved
from app.agents.common.contracts import AgentResult as AgentContractResult, validate_agent_result
from app.agents.common._helpers import llm_call
from app.agents.common.lesson_store import LessonStore
from app.agents.common.global_lesson_store import GlobalLessonStore
from app.agents.common.prompts import format_prompt, load_prompt


def test_new_agents_packages_exist():
    root = Path("app/agents")
    expected = [
        root / "runtime" / "__init__.py",
        root / "common" / "__init__.py",
        root / "discovery" / "__init__.py",
        root / "design" / "__init__.py",
        root / "execution" / "__init__.py",
        root / "analysis" / "__init__.py",
        root / "writing" / "__init__.py",
    ]

    for path in expected:
        assert path.exists(), f"missing package marker: {path}"


def test_runtime_modules_import_from_new_package_paths():
    assert AgentState is not None
    assert AgentResult is not None
    assert list_agents is not None
    assert route_request is not None
    assert HITLGateManager is not None
    assert run_agent is not None


def test_common_modules_import_from_new_package_paths():
    assert case_resolved is not None
    assert AgentContractResult is not None
    assert validate_agent_result is not None
    assert llm_call is not None
    assert LessonStore is not None
    assert GlobalLessonStore is not None
    assert format_prompt is not None
    assert load_prompt is not None


def test_format_prompt_renders_system_and_user_templates():
    prompt = {
        "system": "Use {mode} mode. Keep JSON example: {\"status\": \"ok\"}.",
        "user_template": "Dataset: {dataset_path}",
    }

    rendered = format_prompt(prompt, mode="deep", dataset_path="data.csv")

    assert rendered["system"] == 'Use deep mode. Keep JSON example: {"status": "ok"}.'
    assert rendered["user"] == "Dataset: data.csv"


def test_format_prompt_leaves_unknown_placeholders_unchanged():
    prompt = {
        "system": "Use {mode}. Optional {missing_key}.",
        "user_template": "Dataset: {dataset_path}",
    }

    rendered = format_prompt(prompt, mode="deep", dataset_path="data.csv")

    assert rendered["system"] == "Use deep. Optional {missing_key}."
    assert rendered["user"] == "Dataset: data.csv"
