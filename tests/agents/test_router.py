from __future__ import annotations

import pytest

from app.agents.discovery.ask_agent import run as run_ask_agent
from app.agents.runtime.router import auto_route, is_agent_route, is_auto_route, route_request


def test_route_request_routes_followup_data_question_to_data_analysis() -> None:
    result = route_request(
        message="phân tích sâu hơn mối quan hệ giữa các biến",
        agent_name="",
        attachments=[],
        chat_history=[
            {
                "role": "user",
                "content": "EDA data tôi vừa gửi lên",
                "attachments": [{"name": "ratings.csv", "path": "user_data/ratings.csv"}],
            }
        ],
    )

    assert is_agent_route(result)
    assert result["agent_name"] == "data_analysis"


def test_route_request_does_not_route_unrelated_followup_from_prior_csv_context() -> None:
    result = route_request(
        message="What is overfitting?",
        agent_name="",
        attachments=[],
        chat_history=[
            {
                "role": "user",
                "content": "EDA data tôi vừa gửi lên",
                "attachments": [{"name": "ratings.csv", "path": "user_data/ratings.csv"}],
            }
        ],
    )

    assert is_auto_route(result)


    result = route_request(
        message="Please use deep survey",
        agent_name="deep_survey",
        attachments=[],
    )

    assert is_agent_route(result)
    assert result["agent_name"] == "deep_survey"


def test_route_request_returns_auto_route_for_plain_question() -> None:
    result = route_request(
        message="What is a transformer in machine learning?",
        agent_name="",
        attachments=[],
    )

    assert is_auto_route(result)
    assert result == auto_route()


def test_route_request_returns_agent_route_for_research_workflow_request() -> None:
    result = route_request(
        message="Please survey recent papers on graph transformers",
        agent_name="",
        attachments=[],
    )

    assert is_agent_route(result)
    assert result["agent_name"] == "deep_survey"


def test_route_request_routes_attachment_only_xlsx_request_to_data_analysis() -> None:
    result = route_request(
        message="",
        agent_name="",
        attachments=[{"name": "results.xlsx", "path": "user_data/results.xlsx"}],
    )

    assert is_agent_route(result)
    assert result["agent_name"] == "data_analysis"


def test_route_request_keeps_explicit_agent_over_tabular_context() -> None:
    result = route_request(
        message="phân tích dataset này",
        agent_name="deep_survey",
        attachments=[
            {"name": "users.csv", "path": "user_data/users.csv"},
            {"name": "ratings.csv", "path": "user_data/ratings.csv"},
        ],
        chat_history=[],
    )

    assert is_agent_route(result)
    assert result["agent_name"] == "deep_survey"


def test_route_request_routes_regression_followup_from_prior_csv_context() -> None:
    result = route_request(
        message="chạy linear regression cho data này",
        agent_name="",
        attachments=[],
        chat_history=[
            {
                "role": "user",
                "content": "EDA data tôi vừa gửi lên",
                "attachments": [{"name": "ratings.csv", "path": "user_data/ratings.csv"}],
            }
        ],
    )

    assert is_agent_route(result)
    assert result["agent_name"] == "data_analysis"


def test_route_predicates_match_routing_kinds() -> None:
    routed = route_request(
        message="Please survey recent papers on graph transformers",
        agent_name="",
        attachments=[],
    )
    plain = route_request(
        message="What is overfitting?",
        agent_name="",
        attachments=[],
    )

    assert is_agent_route(routed)
    assert not is_auto_route(routed)
    assert is_auto_route(plain)
    assert not is_agent_route(plain)


@pytest.mark.asyncio
async def test_ask_agent_handler_returns_success(monkeypatch) -> None:
    state = {
        "project_uuid": "p1",
        "workspace_path": "/tmp/ws/p1",
        "project_topic": "Test",
        "hardware_info": {},
        "task_input": "What is overfitting?",
        "agent_name": "",
        "messages": [],
        "context_variables": {"chat_history": []},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
        "token_log": [],
    }

    async def mock_llm_call(*args, **kwargs):
        return "Overfitting is when a model memorizes training data."

    monkeypatch.setattr("app.agents.discovery.ask_agent.llm_call", mock_llm_call)
    monkeypatch.setattr(
        "app.agents.discovery.ask_agent.get_settings",
        lambda: type("Settings", (), {"llm_model_fast": "openai/gpt-4o-mini"})(),
    )

    result = await run_ask_agent(state)
    assert result["result"]["status"] == "success"
