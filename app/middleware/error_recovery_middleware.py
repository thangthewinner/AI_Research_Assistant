from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime, timezone

import litellm

from app.agents.runtime.state import AgentState
from app.agents.common.base import case_partial, case_not_resolved
from app.agents.common.lesson_store import Lesson, LessonStore
from app.middleware.base import AgentMiddleware

RETRYABLE_EXCEPTIONS: tuple[type[Exception], ...] = (
    litellm.RateLimitError,
    litellm.APIConnectionError,
    litellm.Timeout,
    litellm.ServiceUnavailableError,
    litellm.InternalServerError,
)

MAX_RETRIES = 3

CRITICAL_ERROR_KEYWORDS = ("invalid state", "security", "unauthorized", "forbidden")


def _is_retryable(exc: Exception) -> bool:
    return isinstance(exc, RETRYABLE_EXCEPTIONS)


def _is_critical(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(kw in msg for kw in CRITICAL_ERROR_KEYWORDS)


class ErrorRecoveryMiddleware(AgentMiddleware):
    async def process(
        self,
        state: AgentState,
        handler: Callable[[AgentState], Awaitable[AgentState]],
    ) -> AgentState:
        retries = 0
        last_exception: Exception | None = None

        while retries <= MAX_RETRIES:
            try:
                return await handler(state)
            except Exception as exc:
                last_exception = exc
                retries += 1

                if _is_critical(exc):
                    break
                if _is_retryable(exc) and retries <= MAX_RETRIES:
                    state = {**state, "retry_count": state.get("retry_count", 0) + 1}
                    continue
                break

        workspace_path = state.get("workspace_path", "")
        if workspace_path:
            store = LessonStore(workspace_path)
            store.add(Lesson(
                agent_name=state["agent_name"],
                error_type="recovered" if _is_retryable(last_exception) else "failed",
                error_summary=str(last_exception)[:500],
                context=state.get("task_input", "")[:300],
                timestamp=datetime.now(timezone.utc).isoformat(),
            ))

        if _is_critical(last_exception):
            return case_not_resolved(state, str(last_exception))
        return case_partial(
            state,
            f"Recovered from error: {last_exception}",
            str(last_exception),
            [],
        )
