from __future__ import annotations

import gradio as gr

from app.core.database import init_db
from app.ui.components.project_tab import build_project_tab
from app.ui.components.research_tab import build_research_tab
from app.ui.components.settings_tab import build_settings_tab
from app.ui.event_handlers import (
    _update_project_display,
    check_hitl_gate,
    handle_approve,
    handle_clear_chat,
    handle_create_project,
    handle_delete_project,
    handle_open_project,
    handle_quick_start,
    handle_reject,
    handle_row_select,
    handle_save_settings,
    handle_send,
    handle_view_file,
    refresh_file_list,
)
from app.ui.state_helpers import DEFAULT_SESSION, load_projects


def create_app() -> gr.Blocks:
    """Assemble and return the Gradio app. Call init_db() before building UI."""
    init_db()

    with gr.Blocks(
        title="AI Research Assistant",
    ) as demo:
        gr.Markdown(
            "# 🔬 AI Research Assistant\n"
            "*An autonomous AI system for end-to-end research — from literature survey to paper draft.*"
        )

        session = gr.State(DEFAULT_SESSION.copy())

        # ── Build tabs ────────────────────────────────────────────────────
        p = build_project_tab(session)
        r = build_research_tab(session)
        s = build_settings_tab()

        # ── Tab 1: Project events ─────────────────────────────────────────

        p["create_btn"].click(
            handle_create_project,
            inputs=[p["new_name"], p["new_topic"], session],
            outputs=[session, p["project_table"], p["status_msg"]],
        )

        # Row click → open project + refresh file list + load history
        p["project_table"].select(
            handle_row_select,
            inputs=[p["project_table"], session],
            outputs=[session, p["status_msg"], r["chatbot"]],
        ).then(
            refresh_file_list,
            inputs=[session],
            outputs=[r["file_list"]],
        )

        # Open button (opens first row as fallback)
        p["open_btn"].click(
            handle_open_project,
            inputs=[p["project_table"], session],
            outputs=[session, p["status_msg"], r["chatbot"]],
        ).then(
            refresh_file_list,
            inputs=[session],
            outputs=[r["file_list"]],
        )

        p["delete_btn"].click(
            handle_delete_project,
            inputs=[p["project_table"], session],
            outputs=[session, p["project_table"], p["status_msg"]],
        )

        p["refresh_btn"].click(
            load_projects,
            outputs=[p["project_table"]],
        )

        # ── Tab 2: Research - Project context updates ─────────────────────
        # When project is opened/selected, update context display
        p["project_table"].select(
            handle_row_select,
            inputs=[p["project_table"], session],
            outputs=[session, p["status_msg"], r["chatbot"]],
        ).then(
            _update_project_display,
            inputs=[session],
            outputs=[r["project_name_disp"], r["project_topic_disp"]],
        )

        p["open_btn"].click(
            handle_open_project,
            inputs=[p["project_table"], session],
            outputs=[session, p["status_msg"], r["chatbot"]],
        ).then(
            _update_project_display,
            inputs=[session],
            outputs=[r["project_name_disp"], r["project_topic_disp"]],
        ).then(
            refresh_file_list,
            inputs=[session],
            outputs=[r["file_list"]],
        )

        # ── Tab 2: Streaming chat events ──────────────────────────────────

        send_event = (
            r["send_btn"]
            .click(
                handle_send,
                inputs=[r["msg_input"], r["agent_sel"], r["chatbot"], session],
                outputs=[r["chatbot"], r["run_status"], r["send_btn"], r["stop_btn"]],
            )
            .then(
                check_hitl_gate,
                inputs=[session],
                outputs=[r["hitl_row"], r["hitl_msg"]],
            )
            .then(
                refresh_file_list,
                inputs=[session],
                outputs=[r["file_list"]],
            )
        )

        # Enter key also triggers send
        r["msg_input"].submit(
            handle_send,
            inputs=[r["msg_input"], r["agent_sel"], r["chatbot"], session],
            outputs=[r["chatbot"], r["run_status"], r["send_btn"], r["stop_btn"]],
        ).then(
            check_hitl_gate,
            inputs=[session],
            outputs=[r["hitl_row"], r["hitl_msg"]],
        ).then(
            refresh_file_list,
            inputs=[session],
            outputs=[r["file_list"]],
        )

        # Stop cancels the streaming send_event
        r["stop_btn"].click(fn=None, cancels=[send_event])

        r["clear_btn"].click(
            handle_clear_chat,
            inputs=[session],
            outputs=[r["chatbot"], r["run_status"]],
        )

        # HITL gate decisions
        r["approve_btn"].click(
            handle_approve,
            inputs=[session, r["chatbot"]],
            outputs=[session, r["chatbot"], r["hitl_row"]],
        )
        r["reject_btn"].click(
            handle_reject,
            inputs=[session, r["chatbot"]],
            outputs=[session, r["chatbot"], r["hitl_row"]],
        )

        # File explorer
        r["refresh_files_btn"].click(
            refresh_file_list,
            inputs=[session],
            outputs=[r["file_list"]],
        )
        r["file_list"].change(
            handle_view_file,
            inputs=[r["file_list"], session],
            outputs=[r["file_viewer"], r["download_btn"], r["download_row"]],
        )

        # Quick-start buttons → pre-fill message input
        r["quick_survey_btn"].click(
            handle_quick_start,
            inputs=[r["agent_sel"], session],
            outputs=[r["msg_input"], r["run_status"]],
        )
        r["quick_ideas_btn"].click(
            handle_quick_start,
            inputs=[r["agent_sel"], session],
            outputs=[r["msg_input"], r["run_status"]],
        )
        r["quick_method_btn"].click(
            handle_quick_start,
            inputs=[r["agent_sel"], session],
            outputs=[r["msg_input"], r["run_status"]],
        )

        # ── Tab 3: Settings events ────────────────────────────────────────

        s["save_btn"].click(
            handle_save_settings,
            inputs=[
                s["heavy_model"],
                s["fast_model"],
                s["openai_key"],
                s["anthropic_key"],
                s["api_base"],
                s["exec_timeout"],
                s["docker_image"],
                s["latex_compiler"],
            ],
            outputs=[s["save_status"]],
        )

    return demo
