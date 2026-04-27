from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from app.agents.orchestrator import PipelineStep, run_agent, run_pipeline
from app.core.config import get_settings
from app.core.database import get_db
from app.ui.state_helpers import create_project, persist_message

router = APIRouter()


def _derive_project_name(msg: str) -> str:
    words = msg.strip().split()
    if len(words) <= 5:
        return " ".join(words)
    return " ".join(words[:5]) + "..."


def _load_chat_history(project_uuid: str, agent_name: str) -> list[dict]:
    db = get_db()
    rows = db.execute(
        "SELECT role, content FROM messages WHERE project_uuid=? AND agent_name=? ORDER BY rowid",
        (project_uuid, agent_name),
    ).fetchall()
    db.close()
    return [{"role": r["role"], "content": r["content"]} for r in rows]


_FORWARD_EVENTS = frozenset({"log", "step_start", "step_complete", "step_error", "cost"})


class ChatPayload(BaseModel):
    agent_key: str
    message: str
    project_uuid: str | None = None
    mode: Literal["ask", "plan", "execute"] = "ask"


@router.post("/chat")
async def chat_stream(payload: ChatPayload) -> EventSourceResponse:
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

    chat_history = _load_chat_history(project_uuid, agent_name)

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
            async for raw_chunk in run_agent(
                agent_name, message, project_uuid, workspace_root, mode,
                extra_context={"chat_history": chat_history},
            ):
                parsed = json.loads(raw_chunk)
                evt_type = parsed.get("type", "result")
                if evt_type in _FORWARD_EVENTS:
                    yield {"event": evt_type, "data": raw_chunk}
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


class PipelineStepPayload(BaseModel):
    agent_key: str
    message: str = ""
    mode: Literal["ask", "plan", "execute"] = "execute"


class PipelinePayload(BaseModel):
    steps: list[PipelineStepPayload]
    project_uuid: str | None = None
    stop_on_failure: bool = True


@router.post("/chat/pipeline")
async def pipeline_stream(payload: PipelinePayload) -> EventSourceResponse:
    """Run a sequence of agents with context carryover via SSE."""
    settings = get_settings()
    workspace_root = settings.workspace_root

    project_uuid = payload.project_uuid
    if not project_uuid:
        name = _derive_project_name(payload.steps[0].message if payload.steps else "Pipeline run")
        pid, _ = create_project(name, "")
        project_uuid = pid

    steps = [
        PipelineStep(
            agent_name=s.agent_key.lstrip("@").replace("-", "_"),
            task_input=s.message,
            mode=s.mode,
        )
        for s in payload.steps
    ]

    async def event_generator():
        if not payload.project_uuid:
            yield {
                "event": "project",
                "data": json.dumps(
                    {"type": "project_created", "uuid": project_uuid, "name": _derive_project_name(payload.steps[0].message if payload.steps else "Pipeline run")}
                ),
            }
        try:
            async for raw_chunk in run_pipeline(project_uuid, steps, workspace_root, payload.stop_on_failure):
                parsed = json.loads(raw_chunk)
                evt_type = parsed.get("type", "result")
                if evt_type == "pipeline":
                    yield {"event": "pipeline", "data": raw_chunk}
                elif evt_type == "log":
                    yield {"event": "log", "data": raw_chunk}
                elif evt_type == "result":
                    yield {"event": "result", "data": raw_chunk}
                elif evt_type == "cost":
                    yield {"event": "cost", "data": raw_chunk}
        except Exception as exc:
            yield {
                "event": "result",
                "data": json.dumps({"type": "result", "text": f"✗ Pipeline error: {exc}"}),
            }

    return EventSourceResponse(event_generator())
