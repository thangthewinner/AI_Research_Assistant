from __future__ import annotations

from collections.abc import Awaitable, Callable

from app.agents.runtime.state import AgentState
from app.agents.common.base import case_not_resolved
from app.middleware.base import AgentMiddleware

REQUIRED_RESULT_FIELDS = {"status", "output", "files", "error"}


class OutputValidationMiddleware(AgentMiddleware):
    async def process(
        self,
        state: AgentState,
        handler: Callable[[AgentState], Awaitable[AgentState]],
    ) -> AgentState:
        result_state = await handler(state)
        result = result_state.get("result")

        if result is None:
            return case_not_resolved(result_state, "Agent returned no result")

        missing = REQUIRED_RESULT_FIELDS - set(result.keys())
        if missing:
            return case_not_resolved(
                result_state,
                f"Agent result missing required fields: {', '.join(sorted(missing))}",
            )

        if result["status"] not in ("success", "partial", "failed"):
            return case_not_resolved(
                result_state,
                f"Invalid status in agent result: {result['status']}",
            )

        return result_state
