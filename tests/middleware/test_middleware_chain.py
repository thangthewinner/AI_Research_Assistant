from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.agents.runtime.state import AgentState
from app.agents.common.base import case_resolved, case_not_resolved
from app.middleware.base import AgentMiddleware
from app.middleware.chain import MiddlewareChain
from app.middleware.logging_middleware import LoggingMiddleware
from app.middleware.cost_tracking_middleware import CostTrackingMiddleware
from app.middleware.error_recovery_middleware import ErrorRecoveryMiddleware
from app.middleware.output_validation_middleware import OutputValidationMiddleware


@pytest.fixture
def base_state() -> AgentState:
    return {
        "project_uuid": "test-uuid",
        "workspace_path": "/tmp/test-workspace",
        "project_topic": "Test",
        "hardware_info": {},
        "task_input": "test input",
        "agent_name": "deep_survey",
        "messages": [],
        "context_variables": {},
        "current_step": "dispatch",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
        "token_log": [],
    }


async def _success_handler(state: AgentState) -> AgentState:
    return case_resolved(state, "Success", [])


async def _fail_handler(state: AgentState) -> AgentState:
    return case_not_resolved(state, "Intentional failure")


class TestMiddlewareChain:
    async def test_chain_runs_all_middlewares(self, base_state):
        calls: list[str] = []

        class TrackingMiddleware(AgentMiddleware):
            def __init__(self, name: str):
                self.name = name

            async def process(self, state, handler):
                calls.append(f"{self.name}_before")
                result = await handler(state)
                calls.append(f"{self.name}_after")
                return result

        chain = MiddlewareChain([
            TrackingMiddleware("first"),
            TrackingMiddleware("second"),
            TrackingMiddleware("third"),
        ])

        result = await chain.run(base_state, _success_handler)

        assert result["result"] is not None
        assert result["result"]["status"] == "success"
        assert calls == [
            "first_before",
            "second_before",
            "third_before",
            "third_after",
            "second_after",
            "first_after",
        ]

    async def test_empty_chain_passes_through(self, base_state):
        chain = MiddlewareChain()
        result = await chain.run(base_state, _success_handler)
        assert result["result"]["status"] == "success"

    async def test_add_middleware_after_creation(self, base_state):
        chain = MiddlewareChain()
        chain.add(LoggingMiddleware())
        assert len(chain._middlewares) == 1


class TestLoggingMiddleware:
    async def test_logs_before_and_after(self, base_state):
        with patch("app.middleware.logging_middleware.log_event") as mock_log:
            mw = LoggingMiddleware()
            result = await mw.process(base_state, _success_handler)

            assert result["result"]["status"] == "success"
            assert mock_log.call_count == 2

            calls = [(c.kwargs["event_type"], c.kwargs["status"]) for c in mock_log.call_args_list]
            assert ("step_start", "running") in calls
            assert ("step_complete", "success") in calls

    async def test_logs_on_exception(self, base_state):
        async def _broken_handler(_state):
            raise RuntimeError("Broken")

        with patch("app.middleware.logging_middleware.log_event") as mock_log:
            mw = LoggingMiddleware()
            with pytest.raises(RuntimeError):
                await mw.process(base_state, _broken_handler)

            step_failed_calls = [
                c for c in mock_log.call_args_list
                if c.kwargs["event_type"] == "step_failed"
            ]
            assert len(step_failed_calls) == 1
            assert step_failed_calls[0].kwargs["status"] == "failed"
            assert step_failed_calls[0].kwargs["error"] == "Broken"


class TestCostTrackingMiddleware:
    async def test_tracks_token_delta(self, base_state):
        state = {**base_state, "token_log": [
            {"prompt_tokens": 100, "completion_tokens": 50, "model": "gpt-4o", "cost_usd": 0.001},
        ]}

        async def _cost_handler(s: AgentState) -> AgentState:
            s["token_log"].append(
                {"prompt_tokens": 200, "completion_tokens": 100, "model": "gpt-4o", "cost_usd": 0.002},
            )
            return case_resolved(s, "done", [])

        mw = CostTrackingMiddleware()
        result = await mw.process(state, _cost_handler)

        step_cost = result["context_variables"].get("step_cost", {})
        assert step_cost["calls"] == 1
        assert step_cost["prompt_tokens"] == 200
        assert step_cost["completion_tokens"] == 100
        assert step_cost["cost_usd"] == 0.002

    async def test_no_token_log(self, base_state):
        async def _handler(s):
            return case_resolved(s, "done", [])

        mw = CostTrackingMiddleware()
        result = await mw.process(base_state, _handler)
        assert result["context_variables"].get("step_cost") == {
            "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0, "calls": 0,
        }


class TestErrorRecoveryMiddleware:
    async def test_retries_on_rate_limit(self, base_state):
        call_count = 0

        async def _rate_limit_handler(_state):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise __import__("litellm").RateLimitError(
                    message="Rate limited", llm_provider="openai", model="gpt-4o"
                )
            return case_resolved(_state, "OK after retries", [])

        mw = ErrorRecoveryMiddleware()
        result = await mw.process(base_state, _rate_limit_handler)

        assert result["result"]["status"] == "success"
        assert call_count == 3

    async def test_returns_partial_on_noncritical(self, base_state):
        async def _value_error_handler(_state):
            raise ValueError("Bad value")

        mw = ErrorRecoveryMiddleware()
        result = await mw.process(base_state, _value_error_handler)

        assert result["result"]["status"] == "partial"

    async def test_returns_failed_on_critical(self, base_state):
        async def _critical_handler(_state):
            raise RuntimeError("Security violation detected")

        mw = ErrorRecoveryMiddleware()
        result = await mw.process(base_state, _critical_handler)

        assert result["result"]["status"] == "failed"

    async def test_max_retries_exhausted(self, base_state):
        async def _always_fail(_state):
            raise __import__("litellm").RateLimitError(
                message="Always rate limited", llm_provider="openai", model="gpt-4o"
            )

        mw = ErrorRecoveryMiddleware()
        result = await mw.process(base_state, _always_fail)

        assert result["result"]["status"] == "partial"


class TestOutputValidationMiddleware:
    async def test_passes_valid_result(self, base_state):
        mw = OutputValidationMiddleware()
        result = await mw.process(base_state, _success_handler)
        assert result["result"]["status"] == "success"

    async def test_fails_on_missing_result(self, base_state):
        async def _no_result(_state):
            return _state

        mw = OutputValidationMiddleware()
        result = await mw.process(base_state, _no_result)
        assert result["result"]["status"] == "failed"
        assert "no result" in (result["result"]["error"] or "").lower()

    async def test_fails_on_invalid_status(self, base_state):
        async def _bad_status(s):
            return {**s, "result": {"status": "invalid", "output": {}, "files": [], "error": None}}

        mw = OutputValidationMiddleware()
        result = await mw.process(base_state, _bad_status)
        assert result["result"]["status"] == "failed"


class TestFullIntegration:
    async def test_all_four_middlewares_composed(self, base_state):
        chain = MiddlewareChain([
            LoggingMiddleware(),
            CostTrackingMiddleware(),
            ErrorRecoveryMiddleware(),
            OutputValidationMiddleware(),
        ])

        with patch("app.middleware.logging_middleware.log_event"):
            result = await chain.run(base_state, _success_handler)

        assert result["result"]["status"] == "success"
        assert "step_cost" in result["context_variables"]

    async def test_orchestrator_dispatch_wrapper(self, base_state):
        from app.agents.runtime.orchestrator import dispatch_agent

        chain = MiddlewareChain([
            OutputValidationMiddleware(),
        ])

        with patch("app.agents.runtime.orchestrator.get_agent") as mock_get_agent:
            mock_agent = AsyncMock(return_value=case_resolved(base_state, "OK", []))
            mock_get_agent.return_value = mock_agent

            result = await chain.run(base_state, dispatch_agent)

        assert result["result"]["status"] == "success"
