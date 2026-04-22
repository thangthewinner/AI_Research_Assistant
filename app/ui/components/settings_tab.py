from __future__ import annotations

import gradio as gr

from app.core.hardware import get_hardware_info
from app.ui.state_helpers import load_db_settings


def build_settings_tab() -> dict:
    """Build Tab 3 — LLM settings, API keys, execution config, hardware info."""
    s = load_db_settings()

    with gr.Tab("⚙ Settings"):
        gr.Markdown("### LLM Configuration")
        with gr.Row():
            heavy_model = gr.Textbox(
                label="Heavy Model  (complex: architecture design, paper writing…)",
                value=s.get("llm_model_heavy", "openai/gpt-4o"),
                placeholder="openai/gpt-4o, anthropic/claude-opus-4...",
            )
            fast_model = gr.Textbox(
                label="Fast Model  (simple: search planning, EDA…)",
                value=s.get("llm_model_fast", "openai/gpt-4o-mini"),
                placeholder="openai/gpt-4o-mini, anthropic/claude-haiku...",
            )
        api_base = gr.Textbox(
            label="Custom API Base URL  (leave blank for default OpenAI / Anthropic)",
            value=s.get("llm_api_base", ""),
            placeholder="https://api.openai.com/v1",
        )

        gr.Markdown("### API Keys")
        gr.Markdown(
            "> Keys are written to `.env` only — **never stored in the database**."
        )
        with gr.Row():
            openai_key    = gr.Textbox(
                label="OpenAI API Key",
                type="password",
                placeholder="sk-…",
            )
            anthropic_key = gr.Textbox(
                label="Anthropic API Key",
                type="password",
                placeholder="sk-ant-…",
            )

        gr.Markdown("### Execution Settings")
        with gr.Row():
            exec_timeout = gr.Number(
                label="Code Exec Timeout (sec)",
                value=int(s.get("code_exec_timeout", "300")),
                precision=0,
                minimum=30,
                maximum=7200,
            )
            docker_image = gr.Textbox(
                label="Docker ML Image",
                value=s.get("docker_image", "ai-researcher-ml:latest"),
            )
            latex_compiler = gr.Dropdown(
                choices=["pdflatex", "xelatex", "lualatex"],
                label="LaTeX Compiler",
                value=s.get("latex_compiler", "pdflatex"),
            )

        with gr.Row():
            save_btn    = gr.Button("💾 Save Settings", variant="primary")
            save_status = gr.Markdown("")

        gr.Markdown("### Hardware Info")
        hw_info = gr.JSON(
            label="Detected Hardware",
            value=get_hardware_info,  # callable — Gradio calls on load
        )

    return dict(
        heavy_model=heavy_model,
        fast_model=fast_model,
        api_base=api_base,
        openai_key=openai_key,
        anthropic_key=anthropic_key,
        exec_timeout=exec_timeout,
        docker_image=docker_image,
        latex_compiler=latex_compiler,
        save_btn=save_btn,
        save_status=save_status,
        hw_info=hw_info,
    )
