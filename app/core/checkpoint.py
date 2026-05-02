from __future__ import annotations

import os

from langgraph.checkpoint.sqlite import SqliteSaver


def get_checkpointer(project_path: str) -> SqliteSaver:
    """Create the LangGraph SQLite checkpointer under a project's .checkpoints directory."""
    checkpoint_dir = os.path.join(project_path, ".checkpoints")
    os.makedirs(checkpoint_dir, exist_ok=True)
    checkpoint_db = os.path.join(checkpoint_dir, "langgraph.db")
    return SqliteSaver.from_conn_string(checkpoint_db)
