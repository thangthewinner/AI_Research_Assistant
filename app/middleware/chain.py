from __future__ import annotations

from collections.abc import Awaitable, Callable

from app.agents.runtime.state import AgentState
from app.middleware.base import AgentMiddleware


class MiddlewareChain:
    def __init__(self, middlewares: list[AgentMiddleware] | None = None):
        self._middlewares = list(middlewares or [])

    def add(self, middleware: AgentMiddleware) -> None:
        self._middlewares.append(middleware)

    async def run(
        self,
        state: AgentState,
        agent_fn: Callable[[AgentState], Awaitable[AgentState]],
    ) -> AgentState:
        handler: Callable[[AgentState], Awaitable[AgentState]] = agent_fn
        for m in reversed(self._middlewares):
            handler = _build_handler(m, handler)
        return await handler(state)


def _build_handler(
    middleware: AgentMiddleware,
    next_handler: Callable[[AgentState], Awaitable[AgentState]],
) -> Callable[[AgentState], Awaitable[AgentState]]:
    async def wrapped(state: AgentState) -> AgentState:
        return await middleware.process(state, next_handler)
    return wrapped
