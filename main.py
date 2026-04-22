"""
AI Research Assistant — entrypoint.

Usage:
    uv run python main.py
    # → http://localhost:7860
"""
from __future__ import annotations

import gradio as gr
from app.ui.gradio_app import create_app


def main() -> None:
    """Launch AI Research Assistant Gradio app."""
    demo = create_app()
    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        theme=gr.themes.Soft(primary_hue="indigo", neutral_hue="slate"),
        css=".gradio-container { max-width: 1440px !important; margin: 0 auto; }",
    )


if __name__ == "__main__":
    main()
