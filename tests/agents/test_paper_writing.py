from __future__ import annotations

import pytest

from app.agents.writing.paper_writing import _assemble_latex


@pytest.mark.asyncio
async def test_assemble_template_replaces_title(tmp_path):
    workspace = tmp_path / "workspace"
    latex_dir = workspace / "writing_space" / "latex"
    latex_dir.mkdir(parents=True, exist_ok=True)

    state = {
        "project_uuid": "p1",
        "workspace_path": str(workspace),
        "project_topic": "Graph Neural Networks",
        "hardware_info": {},
        "task_input": "",
        "agent_name": "paper_writing",
        "messages": [],
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
    }

    out = await _assemble_latex(state)
    latex_main = latex_dir / "main.tex"
    assert latex_main.exists()
    content = latex_main.read_text()
    assert "PAPER_TITLE" not in content
    assert "Graph Neural Networks" in content
    assert out["current_step"] == "assemble_latex"
