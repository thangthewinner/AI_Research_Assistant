from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.database import get_db
from app.ui.state_helpers import (
    create_project,
    delete_project_by_uuid,
    load_message_history,
    load_projects,
)

router = APIRouter()


class CreateProjectPayload(BaseModel):
    name: str
    topic: str


@router.get("/projects")
def list_projects() -> list[list]:
    return load_projects()


@router.post("/projects")
def create_new_project(payload: CreateProjectPayload) -> dict:
    pid, _ = create_project(payload.name, payload.topic)
    return {"uuid": pid, "name": payload.name, "topic": payload.topic}


@router.get("/projects/{project_uuid}")
def get_project(project_uuid: str) -> dict:
    db = get_db()
    row = db.execute(
        "SELECT * FROM projects WHERE uuid=?", (project_uuid,)
    ).fetchone()
    db.close()
    if not row:
        raise HTTPException(status_code=404, detail="Project not found")
    return {
        "project": dict(row),
        "messages": load_message_history(project_uuid),
    }


@router.delete("/projects/{project_uuid}")
def delete_project(project_uuid: str) -> dict:
    delete_project_by_uuid(project_uuid)
    return {"deleted": project_uuid}
