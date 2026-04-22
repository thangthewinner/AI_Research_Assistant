from __future__ import annotations

import uuid as _uuid

from app.core.config import get_settings
from app.core.database import get_db
from app.core.workspace import create_workspace

# ---------------------------------------------------------------------------
# Per-session state template — stored in gr.State, one copy per browser tab.
# ---------------------------------------------------------------------------

DEFAULT_SESSION: dict = {
    "project_uuid": None,  # str | None — currently open project
    "project_name": "",
    "project_topic": "",
    "pending_gate_uuid": None,  # str | None — HITL gate waiting for decision
}


# ---------------------------------------------------------------------------
# Project helpers
# ---------------------------------------------------------------------------


def load_projects() -> list[list]:
    """Return rows for gr.Dataframe: [[uuid, name, topic, status, created_at]]."""
    db = get_db()
    rows = db.execute(
        "SELECT uuid, name, topic, status, created_at FROM projects ORDER BY created_at DESC"
    ).fetchall()
    db.close()
    return [
        [r["uuid"], r["name"], r["topic"], r["status"], r["created_at"]] for r in rows
    ]


def create_project(name: str, topic: str) -> tuple[str, list[list]]:
    """Insert project row, create workspace, return (project_uuid, updated_rows)."""
    pid = str(_uuid.uuid4())
    settings = get_settings()
    workspace_path = create_workspace(pid, settings.workspace_root)
    db = get_db()
    db.execute(
        "INSERT INTO projects (uuid, name, topic, workspace_path) VALUES (?,?,?,?)",
        (pid, name.strip(), topic.strip(), workspace_path),
    )
    db.commit()
    db.close()
    return pid, load_projects()


def delete_project_by_uuid(project_uuid: str) -> list[list]:
    """Remove project row by UUID. Returns updated rows."""
    db = get_db()
    db.execute("DELETE FROM projects WHERE uuid=?", (project_uuid,))
    db.commit()
    db.close()
    return load_projects()


def get_project_by_name(name: str) -> dict | None:
    """Fetch a single project dict by name."""
    db = get_db()
    row = db.execute("SELECT * FROM projects WHERE name=?", (name,)).fetchone()
    db.close()
    return row  # already a dict via _dict_factory


def get_project_by_uuid(project_uuid: str) -> dict | None:
    """Fetch a single project dict by UUID."""
    db = get_db()
    row = db.execute("SELECT * FROM projects WHERE uuid=?", (project_uuid,)).fetchone()
    db.close()
    return row


# ---------------------------------------------------------------------------
# Settings helpers
# ---------------------------------------------------------------------------


def save_settings_to_db(
    heavy: str,
    fast: str,
    openai_key: str,
    anthropic_key: str,
    api_base: str,
    exec_timeout: int,
    docker_image: str,
    latex_compiler: str,
) -> str:
    """Persist settings to DB; write API keys to .env (never in DB)."""
    db = get_db()
    for k, v in [
        ("llm_model_heavy", heavy),
        ("llm_model_fast", fast),
        ("llm_api_base", api_base),
        ("code_exec_timeout", str(int(exec_timeout))),
        ("docker_image", docker_image),
        ("latex_compiler", latex_compiler),
    ]:
        db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (k, v))
    db.commit()
    db.close()

    # Write API keys to .env (python-dotenv required)
    try:
        import pathlib
        import dotenv

        env_path = pathlib.Path(".env")
        if openai_key.strip():
            dotenv.set_key(str(env_path), "OPENAI_API_KEY", openai_key.strip())
        if anthropic_key.strip():
            dotenv.set_key(str(env_path), "ANTHROPIC_API_KEY", anthropic_key.strip())
    except ImportError:
        pass  # python-dotenv not available; keys unchanged

    return "✓ Settings saved"


def load_db_settings() -> dict:
    """Load all settings rows into a plain dict."""
    db = get_db()
    rows = {
        r["key"]: r["value"]
        for r in db.execute("SELECT key,value FROM settings").fetchall()
    }
    db.close()
    return rows


# ---------------------------------------------------------------------------
# File content
# ---------------------------------------------------------------------------

_LANG_MAP: dict[str, str] = {
    "py": "python",
    "md": "markdown",
    "json": "json",
    "tex": "latex",
    "bib": "latex",
    "yaml": "yaml",
    "yml": "yaml",
    "txt": "markdown",
    "sh": "shell",
    "toml": "toml",
    "csv": "markdown",
}


def get_file_content(file_path: str, project_uuid: str) -> tuple[str, str]:
    """Read workspace file. Returns (content, language) for gr.Code viewer."""
    import asyncio
    from app.tools.filesystem_tool import read_file

    settings = get_settings()
    try:
        content = asyncio.run(
            read_file(project_uuid, file_path, settings.workspace_root)
        )
    except FileNotFoundError:
        return "File not found.", "markdown"
    except ValueError:
        return "Access denied (path traversal detected).", "markdown"
    except Exception as exc:  # noqa: BLE001
        return f"Error reading file: {exc}", "markdown"

    ext = file_path.rsplit(".", 1)[-1].lower() if "." in file_path else ""
    return content, _LANG_MAP.get(ext, "markdown")


def is_image_file(file_path: str) -> bool:
    return file_path.lower().rsplit(".", 1)[-1] in {
        "png",
        "jpg",
        "jpeg",
        "gif",
        "svg",
        "webp",
    }


# ---------------------------------------------------------------------------
# Message persistence
# ---------------------------------------------------------------------------


def persist_message(
    project_uuid: str,
    agent_name: str,
    content: str,
    role: str = "assistant",
) -> None:
    """Save chat message to messages table."""
    db = get_db()
    db.execute(
        "INSERT INTO messages (uuid, project_uuid, role, content, agent_name) VALUES (?,?,?,?,?)",
        (str(_uuid.uuid4()), project_uuid, role, content, agent_name),
    )
    db.commit()
    db.close()


def load_message_history(project_uuid: str) -> list[dict]:
    """Load previous messages for a project from DB in Gradio chatbot format.

    Returns list of ``{"role": "user"|"assistant", "content": "..."}`` dicts,
    compatible with ``gr.Chatbot(type="messages")``.
    """
    db = get_db()
    rows = db.execute(
        "SELECT role, content FROM messages WHERE project_uuid=? ORDER BY rowid",
        (project_uuid,),
    ).fetchall()
    db.close()
    return [{"role": r["role"], "content": r["content"]} for r in rows]
