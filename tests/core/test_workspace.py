from __future__ import annotations

import os

import pytest

from app.core.workspace import create_workspace, list_files, resolve_safe_path


def test_create_workspace_creates_expected_dirs(tmp_path):
    workspace_root = str(tmp_path)
    ws = create_workspace("proj-1", workspace_root)

    assert os.path.isdir(ws)
    assert os.path.isdir(os.path.join(ws, "search_results"))
    assert os.path.isdir(os.path.join(ws, "user_data"))
    assert os.path.isdir(os.path.join(ws, "writing_space", "latex"))


def test_list_files_excludes_hidden(tmp_path):
    ws_root = tmp_path
    ws = create_workspace("proj-1", str(ws_root))
    visible = os.path.join(ws, "user_data", "note.txt")
    hidden = os.path.join(ws, ".hidden.txt")
    with open(visible, "w") as f:
        f.write("ok")
    with open(hidden, "w") as f:
        f.write("secret")

    rows = list_files("proj-1", str(ws_root))
    paths = {r["path"] for r in rows}
    assert "user_data/note.txt" in paths
    assert ".hidden.txt" not in paths


def test_resolve_safe_path_allows_inside_workspace(tmp_path):
    ws_root = tmp_path
    create_workspace("proj-1", str(ws_root))
    p = resolve_safe_path("proj-1", "user_data/a.txt", str(ws_root))
    assert p.endswith("user_data/a.txt")


def test_resolve_safe_path_blocks_traversal(tmp_path):
    ws_root = tmp_path
    create_workspace("proj-1", str(ws_root))
    with pytest.raises(ValueError):
        resolve_safe_path("proj-1", "../../etc/passwd", str(ws_root))
