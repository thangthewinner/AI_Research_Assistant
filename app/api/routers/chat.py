from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from app.agents.orchestrator import run_agent
from app.core.config import get_settings
from app.ui.state_helpers import create_project, persist_message

router = APIRouter()


def _derive_project_name(msg: str) -> str:
    words = msg.strip().split()
    if len(words) <= 5:
        return " ".join(words)
    return " ".join(words[:5]) + "..."


class ChatPayload(BaseModel):
    agent_key: str
    message: str
    project_uuid: str | None = None
    mode: Literal["ask", "plan", "execute"] = "ask"


@router.post("/chat")
async def chat_stream(payload: ChatPayload) -> EventSourceResponse:
    """Stream agent execution via Server-Sent Events."""
    settings = get_settings()
    agent_name = payload.agent_key.lstrip("@").replace("-", "_")
    if not agent_name:
        agent_name = "ask"
    message = payload.message
    workspace_root = settings.workspace_root
    mode = payload.mode

    project_uuid = payload.project_uuid
    if not project_uuid:
        name = _derive_project_name(message)
        pid, _ = create_project(name, "")
        project_uuid = pid

    async def event_generator():
        try:
            persist_message(project_uuid, agent_name, message, "user")
        except Exception:
            pass
        if not payload.project_uuid:
            yield {
                "event": "project",
                "data": json.dumps(
                    {"type": "project_created", "uuid": project_uuid, "name": _derive_project_name(message)}
                ),
            }
        try:
            async for raw_chunk in run_agent(agent_name, message, project_uuid, workspace_root, mode):
                parsed = json.loads(raw_chunk)
                evt_type = parsed.get("type", "result")
                if evt_type == "log":
                    yield {"event": "log", "data": raw_chunk}
                elif evt_type == "result":
                    yield {"event": "result", "data": raw_chunk}
                    result_text = parsed.get("text", "")
                    if result_text:
                        persist_message(project_uuid, agent_name, result_text, "assistant")
                elif evt_type == "project":
                    project_name = parsed.get("name", "")
                    if project_name:
                        persist_message(project_uuid, agent_name, project_name, "assistant")
        except Exception as exc:
            yield {
                "event": "result",
                "data": json.dumps({"type": "result", "text": f"✗ Error: {exc}"}),
            }

    return EventSourceResponse(event_generator())
