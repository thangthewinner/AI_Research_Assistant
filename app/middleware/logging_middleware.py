from __future__ import annotations

from collections.abc import Awaitable, Callable

from app.agents.runtime.state import AgentState
from app.core.logging import log_event
from app.middleware.base import AgentMiddleware


class LoggingMiddleware(AgentMiddleware):
    def __init__(self, workspace_root: str = "./workspaces"):
        self.workspace_root = workspace_root

    async def process(
        self,
        state: AgentState,
        handler: Callable[[AgentState], Awaitable[AgentState]],
    ) -> AgentState:
        agent_name = state["agent_name"]
        project_uuid = state["project_uuid"]
        step = state.get("current_step", "unknown")

        log_event(
            project_uuid,
            agent_name=agent_name,
            step=step,
            event_type="step_start",
            status="running",
            workspace_root=self.workspace_root,
        )

        try:
            result_state = await handler(state)
        except Exception as exc:
            log_event(
                project_uuid,
                agent_name=agent_name,
                step=step,
                event_type="step_failed",
                status="failed",
                error=str(exc),
                workspace_root=self.workspace_root,
            )
            raise

        result = result_state.get("result")
        status = result["status"] if result else "running"
        log_event(
            project_uuid,
            agent_name=agent_name,
            step=step,
            event_type="step_complete",
            status=status,
            workspace_root=self.workspace_root,
        )

        return result_state
