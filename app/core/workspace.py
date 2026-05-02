from __future__ import annotations

import os

WORKSPACE_DIRS = [
    "search_results",
    "user_data",
    "notebook",
    "writing_space/drafts",
    "writing_space/latex",
    "figures",
    "deliverables",
    ".chromadb",
    ".checkpoints",
]

TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".json",
    ".tex",
    ".bib",
    ".csv",
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".yaml",
    ".yml",
    ".log",
}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}


def preview_kind_for_path(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return "pdf"
    if ext == ".ipynb":
        return "notebook"
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in TEXT_EXTENSIONS:
        return "text"
    return "unsupported"


def create_workspace(project_uuid: str, workspace_root: str = "./workspaces") -> str:
    path = os.path.join(workspace_root, project_uuid)
    for d in WORKSPACE_DIRS:
        os.makedirs(os.path.join(path, d), exist_ok=True)
    return os.path.abspath(path)


def list_files(project_uuid: str, workspace_root: str = "./workspaces") -> list[dict]:
    root = os.path.join(workspace_root, project_uuid)
    if not os.path.isdir(root):
        return []
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for fname in filenames:
            if fname.startswith("."):
                continue
            full = os.path.join(dirpath, fname)
            rel = os.path.relpath(full, root)
            files.append({
                "name": fname,
                "path": rel,
                "size": os.path.getsize(full),
                "ext": os.path.splitext(fname)[1].lstrip("."),
                "preview_kind": preview_kind_for_path(rel),
            })
    return files


def resolve_safe_path(project_uuid: str, relative_path: str, workspace_root: str = "./workspaces") -> str:
    root = os.path.realpath(os.path.join(workspace_root, project_uuid))
    full = os.path.realpath(os.path.join(root, relative_path))
    if not full.startswith(root + os.sep) and full != root:
        raise ValueError(f"Path traversal detected: {relative_path}")
    return full
