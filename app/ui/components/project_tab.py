from __future__ import annotations

import gradio as gr

from app.ui.state_helpers import load_projects


def build_project_tab(session: gr.State) -> dict:  # noqa: ARG001
    """Build Tab 1 — Projects CRUD. Returns component dict for event wiring."""
    with gr.Tab("📁 Projects"):
        with gr.Row():
            new_name = gr.Textbox(
                label="Project Name",
                placeholder="e.g. Attention Improvements",
                scale=2,
            )
            new_topic = gr.Textbox(
                label="Research Topic",
                placeholder="e.g. Efficient transformer attention mechanisms",
                scale=3,
            )
            create_btn = gr.Button("✚ Create Project", variant="primary", scale=1)

        project_table = gr.Dataframe(
            headers=["Name", "Topic", "Status", "Created At"],
            datatype=["str", "str", "str", "str"],
            interactive=False,
            label="Your Projects  (click a row to open)",
            value=load_projects,  # Gradio calls this function on page load
            row_count=(5, "dynamic"),
        )

        with gr.Row():
            open_btn    = gr.Button("▶ Open Selected",   variant="secondary")
            delete_btn  = gr.Button("🗑 Delete Selected", variant="stop")
            refresh_btn = gr.Button("⟳ Refresh",         variant="secondary")

        status_msg = gr.Markdown("")

    return dict(
        new_name=new_name,
        new_topic=new_topic,
        create_btn=create_btn,
        project_table=project_table,
        open_btn=open_btn,
        delete_btn=delete_btn,
        refresh_btn=refresh_btn,
        status_msg=status_msg,
    )
