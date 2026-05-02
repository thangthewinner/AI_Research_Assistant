from __future__ import annotations

from collections.abc import Awaitable, Callable

from app.agents.runtime.state import AgentState
from app.middleware.base import AgentMiddleware


class CostTrackingMiddleware(AgentMiddleware):
    async def process(
        self,
        state: AgentState,
        handler: Callable[[AgentState], Awaitable[AgentState]],
    ) -> AgentState:
        before_log = list(state.get("token_log", []))

        result_state = await handler(state)

        after_log = result_state.get("token_log", [])
        delta = after_log[len(before_log):]

        step_cost = {
            "prompt_tokens": sum(e.get("prompt_tokens", 0) for e in delta),
            "completion_tokens": sum(e.get("completion_tokens", 0) for e in delta),
            "cost_usd": round(sum(e.get("cost_usd", 0) for e in delta), 6),
            "calls": len(delta),
        }

        cv = result_state.get("context_variables", {})
        cv["step_cost"] = step_cost
        return {**result_state, "context_variables": cv}
