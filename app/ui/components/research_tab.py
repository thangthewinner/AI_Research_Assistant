from __future__ import annotations

import gradio as gr

AGENT_CHOICES = [
    ("🔍 Deep Survey",     "@deep-survey"),
    ("💡 Idea Spark",      "@idea-spark"),
    ("📐 Method Design",   "@method-design"),
    ("🧪 Auto Experiment", "@auto-experiment"),
    ("📊 Data Analysis",   "@data-analysis"),
    ("📄 Reproduce Paper", "@reproduce-paper"),
    ("✍  Paper Writing",  "@paper-writing"),
]


def build_research_tab(session: gr.State) -> dict:  # noqa: ARG001
    """Build Tab 2 — Chat (left) + Workspace file viewer (right)."""
    with gr.Tab("🔬 Research"):
        with gr.Row():
            # ── Left: Chat ──────────────────────────────────────────
            with gr.Column(scale=2):
                chatbot = gr.Chatbot(
                    label="Research Chat",
                    height=500,
                    type="messages",
                    show_copy_button=True,
                    bubble_full_width=False,
                    avatar_images=(None, "🤖"),
                    placeholder="Select a project and an agent, then type a task description.",
                )

                with gr.Row():
                    agent_sel = gr.Dropdown(
                        choices=AGENT_CHOICES,
                        value="@deep-survey",
                        label="Agent",
                        scale=1,
                        filterable=False,
                    )
                    msg_input = gr.Textbox(
                        placeholder="Describe your task…",
                        label="Message",
                        scale=4,
                        lines=1,
                        max_lines=3,
                    )

                with gr.Row():
                    send_btn  = gr.Button("Send ▶",   variant="primary",   scale=3)
                    stop_btn  = gr.Button("⏹ Stop",   variant="stop",      scale=1, visible=False)
                    clear_btn = gr.Button("🗑 Clear",  variant="secondary", scale=1)

                run_status = gr.Textbox(
                    label="Agent Status",
                    interactive=False,
                    max_lines=2,
                    placeholder="Idle",
                )

                # HITL gate panel — hidden until a gate fires
                with gr.Group(visible=False) as hitl_row:
                    gr.Markdown("---")
                    hitl_msg    = gr.Markdown("**⚡ Agent paused — human review required**")
                    with gr.Row():
                        approve_btn = gr.Button("✓ Approve & Continue", variant="primary")
                        reject_btn  = gr.Button("✗ Reject & Stop",      variant="stop")

            # ── Right: Workspace file browser ───────────────────────
            with gr.Column(scale=1):
                gr.Markdown("### 📂 Workspace Files")
                refresh_files_btn = gr.Button("⟳ Refresh Files", size="sm")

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
                    lines=28,
                    wrap_lines=True,
                )

                # Download button — visible only after a file is selected
                with gr.Row(visible=False) as download_row:
                    download_btn = gr.DownloadButton(label="⬇ Download", variant="secondary")

    return dict(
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
    )
