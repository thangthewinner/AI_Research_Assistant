from __future__ import annotations

from collections.abc import Awaitable, Callable

from app.agents.runtime.state import AgentState


class AgentMiddleware:
    async def process(
        self,
        state: AgentState,
        handler: Callable[[AgentState], Awaitable[AgentState]],
    ) -> AgentState:
        return await handler(state)
