from __future__ import annotations

import gradio as gr

AGENT_CHOICES = [
    ("🔍 Deep Survey", "@deep-survey"),
    ("💡 Idea Spark", "@idea-spark"),
    ("📐 Method Design", "@method-design"),
    ("🧪 Auto Experiment", "@auto-experiment"),
    ("📊 Data Analysis", "@data-analysis"),
    ("📄 Reproduce Paper", "@reproduce-paper"),
    ("✍  Paper Writing", "@paper-writing"),
]


def build_research_tab(session: gr.State) -> dict:  # noqa: ARG001
    """Build Tab 2 — Workspace layout: Left (context) + Center (chat) + Right (files)."""
    with gr.Tab("🔬 Research"):
        with gr.Row():
            # ── LEFT: Project context + controls ───────────────────
            with gr.Column(scale=1):
                gr.Markdown("### 📁 Project")

                # Project context display (read from session)
                project_name_disp = gr.Markdown(
                    "**No project selected**\n\n*Create or open one in Projects tab*",
                    label="Current Project",
                )
                project_topic_disp = gr.Markdown("*No topic*")

                with gr.Row():
                    new_proj_btn = gr.Button("✚ New", size="sm", variant="secondary")
                    open_proj_btn = gr.Button("📂 Open", size="sm", variant="secondary")

                gr.Markdown("---")
                gr.Markdown("**🤖 Agent**")
                agent_sel = gr.Dropdown(
                    choices=AGENT_CHOICES,
                    value="@deep-survey",
                    label="Agent",
                    filterable=False,
                )

                gr.Markdown("---")
                gr.Markdown("**🧹 Session**")
                clear_btn = gr.Button("🗑 Clear Chat", variant="secondary", size="sm")

            # ── CENTER: Chat + Composer ────────────────────────────────
            with gr.Column(scale=3):
                chatbot = gr.Chatbot(
                    label="Research Chat",
                    height=550,
                    placeholder="Select a project and an agent, then describe your task.",
                )

                with gr.Row():
                    msg_input = gr.Textbox(
                        placeholder="Describe your task…",
                        label="Message",
                        scale=4,
                        lines=1,
                        max_lines=3,
                    )
                    send_btn = gr.Button("Send ▶", variant="primary", scale=1)

                with gr.Row():
                    stop_btn = gr.Button(
                        "⏹ Stop", variant="stop", scale=1, visible=False
                    )

                run_status = gr.Textbox(
                    label="Agent Status",
                    interactive=False,
                    max_lines=2,
                    placeholder="Idle",
                )

                # HITL gate panel — hidden until a gate fires
                with gr.Group(visible=False) as hitl_row:
                    gr.Markdown("---")
                    hitl_msg = gr.Markdown(
                        "**⚡ Agent paused — human review required**"
                    )
                    with gr.Row():
                        approve_btn = gr.Button(
                            "✓ Approve & Continue", variant="primary"
                        )
                        reject_btn = gr.Button("✗ Reject & Stop", variant="stop")

            # ── RIGHT: Workspace file browser (collapsible) ───────────────────
            with gr.Column(scale=1) as right_panel:
                with gr.Row():
                    gr.Markdown("### 📂 Files")
                    toggle_files_btn = gr.Button("◀", size="sm", variant="secondary")
                refresh_files_btn = gr.Button("⟳ Refresh", size="sm")

                file_list = gr.Dropdown(
                    choices=[],
                    label="Select File",
                    allow_custom_value=False,
                    filterable=True,
                    value=None,
                )

                file_viewer = gr.Code(
                    label="File Content",
                    language="markdown",
                    interactive=False,
                    lines=20,
                    wrap_lines=True,
                )

                with gr.Row(visible=False) as download_row:
                    download_btn = gr.DownloadButton(
                        label="⬇ Download", variant="secondary"
                    )

    # Quick-start prompts row
    with gr.Row():
        gr.Markdown("**Quick:**")
        quick_survey_btn = gr.Button("🔍 Survey", variant="secondary", size="sm")
        quick_ideas_btn = gr.Button("💡 Ideas", variant="secondary", size="sm")
        quick_method_btn = gr.Button("📐 Method", variant="secondary", size="sm")

    return dict(
        project_name_disp=project_name_disp,
        project_topic_disp=project_topic_disp,
        new_proj_btn=new_proj_btn,
        open_proj_btn=open_proj_btn,
        chatbot=chatbot,
        agent_sel=agent_sel,
        msg_input=msg_input,
        send_btn=send_btn,
        stop_btn=stop_btn,
        clear_btn=clear_btn,
        run_status=run_status,
        hitl_row=hitl_row,
        hitl_msg=hitl_msg,
        approve_btn=approve_btn,
        reject_btn=reject_btn,
        refresh_files_btn=refresh_files_btn,
        file_list=file_list,
        file_viewer=file_viewer,
        download_row=download_row,
        download_btn=download_btn,
        right_panel=right_panel,
        toggle_files_btn=toggle_files_btn,
        quick_survey_btn=quick_survey_btn,
        quick_ideas_btn=quick_ideas_btn,
        quick_method_btn=quick_method_btn,
    )
