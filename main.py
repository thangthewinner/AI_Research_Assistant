"""
AI Research Assistant — entrypoint.

Usage:
    uv run python main.py
    # → http://localhost:7860
"""
from __future__ import annotations

from app.ui.gradio_app import create_app


def main() -> None:
    """Launch AI Research Assistant Gradio app."""
    demo = create_app()
    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        show_api=False,
        share=False,
    )


if __name__ == "__main__":
    main()
