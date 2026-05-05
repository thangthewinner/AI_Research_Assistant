from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from app.agents.runtime.orchestrator import PipelineStep, run_agent, run_pipeline
from app.agents.runtime.router import route_request
from app.core.config import get_settings
from app.core.database import get_db
from app.core.workspace import preview_kind_for_path, resolve_safe_path
from app.ui.state_helpers import create_project, persist_message

router = APIRouter()

_ALLOWED_ATTACHMENT_EXTENSIONS = {
    ".pdf",
    ".txt",
    ".md",
    ".docx",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".csv",
    ".xlsx",
}
_MAX_ATTACHMENTS = 5
_MAX_ATTACHMENT_SIZE = 10 * 1024 * 1024


class ChatPayload(BaseModel):
    agent_key: str
    message: str
    project_uuid: str | None = None
    session_id: str | None = None


class PipelineStepPayload(BaseModel):
    agent_key: str
    message: str = ""


class PipelinePayload(BaseModel):
    steps: list[PipelineStepPayload]
    project_uuid: str | None = None
    stop_on_failure: bool = True


def _derive_project_name(msg: str) -> str:
    words = msg.strip().split()
    if len(words) <= 5:
        return " ".join(words)
    return " ".join(words[:5]) + "..."


def _load_chat_history(project_uuid: str) -> list[dict]:
    db = get_db()
    rows = db.execute(
        "SELECT role, content, attachments FROM messages WHERE project_uuid=? ORDER BY created_at ASC",
        (project_uuid,),
    ).fetchall()
    db.close()
    return [
        {
            "role": r["role"],
            "content": r["content"],
            "attachments": json.loads(r["attachments"] or "[]"),
        }
        for r in rows
    ]


def _normalize_agent_name(agent_key: str) -> str:
    return agent_key.lstrip("@").replace("-", "_")


def _collect_historical_attachments(chat_history: list[dict]) -> list[dict]:
    attachments: list[dict] = []
    seen_paths: set[str] = set()
    for item in chat_history:
        for attachment in item.get("attachments", []) or []:
            path = str(attachment.get("path", "")).strip()
            if not path or path in seen_paths:
                continue
            attachments.append(attachment)
            seen_paths.add(path)
    return attachments


def _validate_chat_inputs(message: str, attachments: list) -> None:
    if len(attachments) > _MAX_ATTACHMENTS:
        raise HTTPException(status_code=400, detail="Maximum 5 attachments allowed")
    if not message.strip() and not attachments:
        raise HTTPException(status_code=400, detail="Message or attachment is required")


def _get_unique_attachment_path(
    project_uuid: str,
    filename: str,
    reserved_paths: set[str] | None = None,
) -> tuple[str, Path]:
    candidate = Path(filename)
    stem = candidate.stem or "upload"
    suffix = candidate.suffix
    counter = 0
    reserved_paths = reserved_paths or set()

    while True:
        unique_name = filename if counter == 0 else f"{stem}-{counter}{suffix}"
        relative_path = f"user_data/{unique_name}"
        target_path = Path(resolve_safe_path(project_uuid, relative_path))
        if relative_path not in reserved_paths and not target_path.exists():
            return relative_path, target_path
        counter += 1


def _prepare_attachments(project_uuid: str, attachments: list) -> tuple[list[dict], list[tuple[Path, bytes]]]:
    metadata: list[dict] = []
    prepared_files: list[tuple[Path, bytes]] = []
    reserved_names: set[str] = set()

    for attachment in attachments:
        filename = Path(attachment.filename or "upload.bin").name
        extension = Path(filename).suffix.lower()
        if extension not in _ALLOWED_ATTACHMENT_EXTENSIONS:
            raise HTTPException(status_code=400, detail="Unsupported attachment type")

        content = attachment.file.read()
        if len(content) > _MAX_ATTACHMENT_SIZE:
            raise HTTPException(status_code=413, detail="Attachment exceeds 10MB limit")

        relative_path, target_path = _get_unique_attachment_path(project_uuid, filename, reserved_names)
        reserved_names.add(relative_path)

        prepared_files.append((target_path, content))
        metadata.append(
            {
                "name": target_path.name,
                "path": relative_path,
                "preview_kind": preview_kind_for_path(target_path.name),
                "size": len(content),
            }
        )

    return metadata, prepared_files


async def _parse_chat_request(request: Request) -> tuple[ChatPayload, list, bool]:
    content_type = request.headers.get("content-type", "")
    if content_type.startswith("application/json"):
        payload = ChatPayload.model_validate(await request.json())
        return payload, [], False

    form = await request.form()
    payload = ChatPayload(
        agent_key=str(form.get("agent_key", "")),
        message=str(form.get("message", "")),
        project_uuid=str(form.get("project_uuid")) if form.get("project_uuid") else None,
        session_id=str(form.get("session_id")) if form.get("session_id") else None,
    )
    attachments = [
        value
        for value in form.getlist("attachments")
        if hasattr(value, "filename") and hasattr(value, "file")
    ]
    return payload, attachments, True


_FORWARD_EVENTS = frozenset({"log", "step_start", "step_complete", "step_error", "cost"})


@router.post("/chat")
async def chat_stream(request: Request) -> EventSourceResponse:
    payload, uploads, is_multipart = await _parse_chat_request(request)
    settings = get_settings()
    agent_name = _normalize_agent_name(payload.agent_key)
    message = payload.message
    workspace_root = settings.workspace_root

    project_uuid = payload.project_uuid
    if not project_uuid:
        name = _derive_project_name(message) if message.strip() else "New chat"
        pid, _ = create_project(name, "")
        project_uuid = pid

    _validate_chat_inputs(message, uploads)
    attachments: list[dict] = []
    prepared_files: list[tuple[Path, bytes]] = []
    if is_multipart:
        attachments, prepared_files = _prepare_attachments(project_uuid, uploads)

    try:
        persist_message(project_uuid, agent_name, message, "user", attachments=attachments)
        for target_path, content in prepared_files:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(content)
    except Exception:
        for target_path, _ in prepared_files:
            if target_path.exists():
                target_path.unlink()
        raise

    chat_history = _load_chat_history(project_uuid)
    historical_attachments = _collect_historical_attachments(chat_history)
    assistant_routing = route_request(
        message=message,
        agent_name=agent_name,
        attachments=attachments,
        chat_history=chat_history,
    )
    assistant_agent_name = assistant_routing["agent_name"] or ""
    execution_agent_name = assistant_agent_name or agent_name

    async def event_generator():
        if not payload.project_uuid:
            yield {
                "event": "project",
                "data": json.dumps(
                    {"type": "project_created", "uuid": project_uuid, "name": _derive_project_name(message) if message.strip() else "New chat"}
                ),
            }
        try:
            async for raw_chunk in run_agent(
                execution_agent_name,
                message,
                project_uuid,
                workspace_root,
                extra_context={
                    "session_id": payload.session_id or project_uuid,
                    "chat_history": chat_history,
                    "chat_attachments": attachments,
                    "historical_attachments": historical_attachments,
                    "routing": assistant_routing,
                },
            ):
                parsed = json.loads(raw_chunk)
                evt_type = parsed.get("type", "result")
                if evt_type in _FORWARD_EVENTS:
                    yield {"event": evt_type, "data": raw_chunk}
                elif evt_type == "result":
                    yield {"event": "result", "data": raw_chunk}
                    result_text = parsed.get("text", "")
                    if result_text:
                        persist_message(project_uuid, assistant_agent_name, result_text, "assistant")
                elif evt_type == "project":
                    project_name = parsed.get("name", "")
                    if project_name:
                        persist_message(project_uuid, assistant_agent_name, project_name, "assistant")
        except Exception as exc:
            yield {
                "event": "result",
                "data": json.dumps({"type": "result", "text": f"✗ Error: {exc}"}),
            }

    return EventSourceResponse(event_generator())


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
                elif evt_type in _FORWARD_EVENTS:
                    yield {"event": evt_type, "data": raw_chunk}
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
