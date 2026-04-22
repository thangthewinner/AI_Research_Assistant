from __future__ import annotations
import asyncio
import os
import pytest
from app.core.workspace import create_workspace


@pytest.mark.asyncio
async def test_write_and_read(tmp_path):
    from app.tools.filesystem_tool import read_file, write_file

    project_uuid = "test-project-filesystem"
    create_workspace(project_uuid, str(tmp_path))

    # Write
    await write_file(project_uuid, "test.txt", "hello world", str(tmp_path))

    # Read
    content = await read_file(project_uuid, "test.txt", str(tmp_path))
    assert content == "hello world"


@pytest.mark.asyncio
async def test_read_not_found(tmp_path):
    from app.tools.filesystem_tool import read_file

    project_uuid = "test-project-filesystem"
    create_workspace(project_uuid, str(tmp_path))

    with pytest.raises(FileNotFoundError):
        await read_file(project_uuid, "nonexistent.txt", str(tmp_path))


@pytest.mark.asyncio
async def test_path_traversal_blocked(tmp_path):
    from app.tools.filesystem_tool import write_file

    project_uuid = "test-project-filesystem"
    create_workspace(project_uuid, str(tmp_path))

    with pytest.raises(ValueError, match="Path traversal"):
        await write_file(project_uuid, "../secret.txt", "data", str(tmp_path))


def test_list_excludes_hidden(tmp_path):
    from app.tools.filesystem_tool import list_workspace_files

    project_uuid = "test-project-filesystem"
    create_workspace(project_uuid, str(tmp_path))

    # Create hidden file
    os.makedirs(os.path.join(tmp_path, project_uuid, ".hidden"), exist_ok=True)
    with open(os.path.join(tmp_path, project_uuid, ".hidden", "file"), "w") as f:
        f.write("data")

    files = list_workspace_files(project_uuid, str(tmp_path), exclude_hidden=True)
    assert all(".hidden" not in f["path"] for f in files)
