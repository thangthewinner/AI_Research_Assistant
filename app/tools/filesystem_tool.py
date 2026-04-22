from __future__ import annotations
import aiofiles
import os
from app.core.workspace import resolve_safe_path
from app.core.workspace import list_files as workspace_list_files


async def read_file(
    project_uuid: str,
    relative_path: str,
    workspace_root: str = "./workspaces",
) -> str:
    """
    Read file content from project workspace.
    Raises ValueError on path traversal.
    Raises FileNotFoundError if file doesn't exist.
    """
    safe_path = resolve_safe_path(project_uuid, relative_path, workspace_root)
    if not os.path.exists(safe_path):
        raise FileNotFoundError(f"File not found: {relative_path}")
    async with aiofiles.open(safe_path, "r") as f:
        return await f.read()


async def write_file(
    project_uuid: str,
    relative_path: str,
    content: str,
    workspace_root: str = "./workspaces",
) -> str:
    """
    Write content to file in project workspace.
    Creates parent directories if they don't exist.
    Returns absolute path of written file.
    Raises ValueError on path traversal.
    """
    safe_path = resolve_safe_path(project_uuid, relative_path, workspace_root)
    os.makedirs(os.path.dirname(safe_path), exist_ok=True)
    async with aiofiles.open(safe_path, "w") as f:
        await f.write(content)
    return safe_path


def list_workspace_files(
    project_uuid: str,
    workspace_root: str = "./workspaces",
    exclude_hidden: bool = True,
) -> list[dict]:
    """
    List all files in project workspace.
    Returns same format as workspace.list_files().
    Hidden dirs (.chromadb, .checkpoints, .venv) excluded by default.
    """
    return workspace_list_files(project_uuid, workspace_root)
