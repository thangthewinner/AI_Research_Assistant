from __future__ import annotations

import os

import gradio as gr

from app.agents.hitl_gate import HITLGateManager
from app.agents.orchestrator import run_agent
from app.core.config import get_settings
from app.tools.filesystem_tool import list_workspace_files
from app.ui.state_helpers import (
    DEFAULT_SESSION,
    create_project,
    delete_project,
    get_file_content,
    get_project_by_name,
    is_image_file,
    load_message_history,
    persist_message,
    save_settings_to_db,
)


# ---------------------------------------------------------------------------
# Project tab
# ---------------------------------------------------------------------------


def handle_create_project(name: str, topic: str, session: dict):
    if not name.strip() or not topic.strip():
        return session, gr.update(), "⚠ Both **Name** and **Topic** are required."
    pid, rows = create_project(name, topic)
    session = {**session, "project_uuid": pid, "project_name": name.strip(), "project_topic": topic.strip()}
    return session, rows, f"✓ Created project: **{name.strip()}**"


def handle_open_project(table_data, session: dict):
    """Called by Open Selected button — reads first row as fallback."""
    if table_data is None or len(table_data) == 0:
        return session, "⚠ No projects available.", []
    name = table_data.iloc[0]["Name"] if hasattr(table_data, "iloc") else table_data[0][0]
    proj = get_project_by_name(name)
    if not proj:
        return session, f"⚠ Project '{name}' not found in database.", []
    session = {**session, "project_uuid": proj["uuid"], "project_name": proj["name"], "project_topic": proj["topic"]}
    history = load_message_history(proj["uuid"])
    return session, f"✓ Opened: **{proj['name']}** — {proj['topic']}", history


def handle_row_select(evt: gr.SelectData, table_data, session: dict):
    """Primary open path — triggered by clicking a table row."""
    try:
        row_idx = evt.index[0]
        name = table_data.iloc[row_idx]["Name"]
    except (IndexError, KeyError, TypeError, AttributeError):
        return session, "⚠ Could not read row — try clicking again.", []
    proj = get_project_by_name(name)
    if not proj:
        return session, f"⚠ Project '{name}' not found.", []
    session = {**session, "project_uuid": proj["uuid"], "project_name": proj["name"], "project_topic": proj["topic"]}
    history = load_message_history(proj["uuid"])
    return session, f"✓ Opened: **{proj['name']}**", history


def handle_delete_project(table_data, session: dict):
    if table_data is None or len(table_data) == 0:
        return session, gr.update(), "⚠ No project selected."
    name = table_data.iloc[0]["Name"] if hasattr(table_data, "iloc") else table_data[0][0]
    rows = delete_project(name)
    if session.get("project_name") == name:
        session = DEFAULT_SESSION.copy()
    return session, rows, f"✓ Deleted: **{name}**"


# ---------------------------------------------------------------------------
# Research tab — streaming chat
# ---------------------------------------------------------------------------


async def handle_send(message: str, agent: str, history: list, session: dict):
    """Async generator — yields (chatbot, status, send_btn, stop_btn) tuples."""
    pid = session.get("project_uuid")
    if not pid:
        history = list(history)
        history.append({"role": "assistant", "content": "⚠ Open a project first (📁 Projects tab)."})
        yield history, "No project open", gr.update(visible=True), gr.update(visible=False)
        return

    if not message.strip():
        yield history, "Empty message", gr.update(visible=True), gr.update(visible=False)
        return

    # Persist user message
    persist_message(pid, "user", message, role="user")

    history = list(history)
    history.append({"role": "user", "content": f"`[{agent}]` {message}"})
    history.append({"role": "assistant", "content": "⏳ Starting…"})
    yield history, f"Starting {agent}…", gr.update(visible=False), gr.update(visible=True)

    full_output = ""
    settings = get_settings()
    try:
        agent_key = agent.lstrip("@").replace("-", "_")
        async for chunk in run_agent(agent_key, message, pid, workspace_root=settings.workspace_root):
            full_output += chunk
            history[-1]["content"] = full_output
            yield history, f"Running {agent}…", gr.update(visible=False), gr.update(visible=True)
    except Exception as exc:  # noqa: BLE001
        full_output += f"\n\n❌ Error: {exc}"
        history[-1]["content"] = full_output

    persist_message(pid, agent, full_output)
    yield history, "✓ Done", gr.update(visible=True), gr.update(visible=False)


def handle_clear_chat(_session: dict):
    return [], "Cleared"


# ---------------------------------------------------------------------------
# Research tab — HITL gates
# ---------------------------------------------------------------------------


def check_hitl_gate(session: dict):
    """Check for pending HITL gate after agent run. Returns (group_visibility, msg)."""
    pid = session.get("project_uuid")
    if not pid:
        return gr.update(visible=False), ""
    gm = HITLGateManager()
    pending_list = gm.get_pending(pid)
    if pending_list:
        pending = pending_list[0]  # take the first pending gate
        session["pending_gate_uuid"] = pending["uuid"]
        gate_label = pending["gate_name"].replace("_", " ").title()
        return (
            gr.update(visible=True),
            f"**⚡ {gate_label} gate** — review the agent output above, then approve or reject.",
        )
    return gr.update(visible=False), ""


def handle_approve(session: dict, history: list):
    gate_uuid = session.pop("pending_gate_uuid", None)
    if gate_uuid:
        HITLGateManager().approve(gate_uuid)
        history = list(history)
        history.append({"role": "assistant", "content": "✅ Gate **approved** — you may run the next agent."})
    return session, history, gr.update(visible=False)


def handle_reject(session: dict, history: list):
    gate_uuid = session.pop("pending_gate_uuid", None)
    if gate_uuid:
        HITLGateManager().reject(gate_uuid, feedback="Rejected via UI")
        history = list(history)
        history.append({"role": "assistant", "content": "🛑 Gate **rejected** — workflow stopped at this checkpoint."})
    return session, history, gr.update(visible=False)


# ---------------------------------------------------------------------------
# Research tab — file explorer
# ---------------------------------------------------------------------------


def refresh_file_list(session: dict):
    pid = session.get("project_uuid")
    if not pid:
        return gr.update(choices=[], value=None)
    settings = get_settings()
    files = list_workspace_files(pid, settings.workspace_root)
    choices = [f["path"] for f in files]
    return gr.update(choices=choices, value=None)


def handle_view_file(file_path: str, session: dict):
    pid = session.get("project_uuid")
    if not pid or not file_path:
        return gr.update(value=""), gr.update(visible=False), gr.update(visible=False)

    if is_image_file(file_path):
        # For images, return a note (separate image preview is post-MVP)
        return (
            gr.update(value=f"Image file: `{file_path}` — use download button to view."),
            gr.update(language="markdown"),
            gr.update(visible=True),
        )

    content, lang = get_file_content(file_path, pid)
    # Also prepare the download path
    settings = get_settings()
    from app.core.workspace import resolve_safe_path
    try:
        abs_path = resolve_safe_path(pid, file_path, settings.workspace_root)
        download_update = gr.update(visible=True, value=abs_path) if os.path.exists(abs_path) else gr.update(visible=False)
    except ValueError:
        download_update = gr.update(visible=False)

    return gr.update(value=content, language=lang), download_update, gr.update(visible=True)


# ---------------------------------------------------------------------------
# Settings tab
# ---------------------------------------------------------------------------


def handle_save_settings(
    heavy: str,
    fast: str,
    openai_key: str,
    anthropic_key: str,
    api_base: str,
    exec_timeout: int,
    docker_image: str,
    latex_compiler: str,
) -> str:
    return save_settings_to_db(
        heavy, fast, openai_key, anthropic_key, api_base,
        int(exec_timeout), docker_image, latex_compiler,
    )
