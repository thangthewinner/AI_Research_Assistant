from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from app.core.runtime_history import list_project_run_events, list_session_run_events
from app.core.workspace import preview_kind_for_path, resolve_safe_path
from app.tools.filesystem_tool import list_workspace_files

router = APIRouter()

_UPLOAD_CHUNK_SIZE = 1024 * 1024


async def _write_upload_file(target: Path, file: UploadFile) -> None:
    with target.open("wb") as output:
        while True:
            chunk = await file.read(_UPLOAD_CHUNK_SIZE)
            if not chunk:
                break
            output.write(chunk)


@router.get("/projects/{project_uuid}/files")
def list_files(project_uuid: str) -> dict:
    files = list_workspace_files(project_uuid)
    return {"files": files}


def _require_file(path_obj: Path) -> None:
    if not path_obj.exists() or not path_obj.is_file():
        raise HTTPException(status_code=404, detail="File not found")


@router.get("/projects/{project_uuid}/files/{file_path:path}/content")
def read_file_content(project_uuid: str, file_path: str):
    try:
        safe_path = resolve_safe_path(project_uuid, file_path)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    path_obj = Path(safe_path)
    _require_file(path_obj)

    return FileResponse(path_obj)


@router.get("/projects/{project_uuid}/files/{file_path:path}")
def read_file(project_uuid: str, file_path: str) -> dict:
    try:
        safe_path = resolve_safe_path(project_uuid, file_path)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    path_obj = Path(safe_path)
    _require_file(path_obj)

    preview_kind = preview_kind_for_path(path_obj.name)
    content = ""
    if preview_kind in {"text", "notebook"}:
        content = path_obj.read_text(encoding="utf-8", errors="replace")

    return {
        "path": file_path,
        "name": path_obj.name,
        "preview_kind": preview_kind,
        "content": content,
        "asset_url": f"/api/projects/{project_uuid}/files/{quote(file_path, safe='/')}/content",
    }


@router.get("/projects/{project_uuid}/runtime-events")
def get_project_runtime_events(project_uuid: str, session_id: str | None = Query(default=None)) -> dict:
    if session_id:
        return {"events": list_session_run_events(project_uuid, session_id)}
    return {"events": list_project_run_events(project_uuid)}


@router.post("/projects/{project_uuid}/files/upload")
async def upload_file(
    project_uuid: str,
    file: UploadFile = File(...),
    directory: str = Form(""),
) -> dict:
    try:
        project_root = Path(resolve_safe_path(project_uuid, "."))
        target_dir = Path(resolve_safe_path(project_uuid, directory or "."))
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    target_dir.mkdir(parents=True, exist_ok=True)
    filename = Path(file.filename or "upload.bin").name
    target = target_dir / filename
    await _write_upload_file(target, file)

    return {
        "path": target.relative_to(project_root).as_posix(),
        "name": filename,
    }


@router.delete("/projects/{project_uuid}/files/{file_path:path}")
def delete_file(project_uuid: str, file_path: str) -> dict:
    try:
        safe_path = resolve_safe_path(project_uuid, file_path)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    path_obj = Path(safe_path)
    _require_file(path_obj)
    path_obj.unlink()
    return {"deleted": file_path}
