from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.core.workspace import resolve_safe_path
from app.tools.filesystem_tool import list_workspace_files

router = APIRouter()


@router.get("/projects/{project_uuid}/files")
def list_files(project_uuid: str) -> dict:
    files = list_workspace_files(project_uuid)
    return {"files": files}


@router.get("/projects/{project_uuid}/files/{file_path:path}")
def read_file(project_uuid: str, file_path: str) -> dict:
    try:
        safe_path = resolve_safe_path(project_uuid, file_path)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    path_obj = Path(safe_path)
    if not path_obj.exists():
        raise HTTPException(status_code=404, detail="File not found")
    content = path_obj.read_text(encoding="utf-8", errors="replace")
    return {"path": file_path, "content": content}


@router.delete("/projects/{project_uuid}/files/{file_path:path}")
def delete_file(project_uuid: str, file_path: str) -> dict:
    try:
        safe_path = resolve_safe_path(project_uuid, file_path)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    path_obj = Path(safe_path)
    if not path_obj.exists():
        raise HTTPException(status_code=404, detail="File not found")
    path_obj.unlink()
    return {"deleted": file_path}
