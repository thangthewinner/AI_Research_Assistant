from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path

from app.agents.common._helpers import llm_call, strip_code_fences, workspace_root
from app.agents.common.base import case_not_resolved, case_resolved
from app.agents.common.prompts import format_prompt, load_prompt
from app.agents.runtime.state import AgentState
from app.core.config import get_settings


def _parse_paper_refs(task_input: str) -> list[str]:
    refs = []
    for line in task_input.strip().split("\n"):
        line = line.strip()
        if line:
            refs.append(line)
    if not refs:
        refs = [task_input]
    return refs


def _clean_paper_id(ref: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]", "_", ref)[:50]


async def _resolve_paper(state: AgentState) -> AgentState:
    refs = _parse_paper_refs(state["task_input"])
    return {
        **state,
        "context_variables": {**state["context_variables"], "paper_refs": refs},
        "current_step": "resolve_paper",
    }


async def _read_papers(state: AgentState) -> AgentState:
    from app.tools.search.paper_reader_tool import (
        download_pdf,
        extract_math_blocks,
        extract_text_from_pdf,
        split_into_chunks,
    )

    refs: list[str] = state["context_variables"].get("paper_refs", [])
    pdf_dir = f"{state['workspace_path']}/pdfs"
    Path(pdf_dir).mkdir(parents=True, exist_ok=True)

    results = []
    for ref in refs[:5]:
        ref = ref.strip()
        if not ref:
            continue
        paper_id = _clean_paper_id(ref)
        pdf_path = os.path.join(pdf_dir, f"{paper_id}.pdf")

        if ref.endswith(".pdf") and os.path.exists(ref):
            import shutil
            shutil.copy(ref, pdf_path)
        elif re.match(r"https?://", ref):
            ok = await download_pdf(ref, pdf_path)
            if not ok:
                continue
        elif "arxiv" in ref.lower() or "/abs/" in ref:
            pdf_url = ref.replace("/abs/", "/pdf/")
            if not pdf_url.endswith(".pdf"):
                pdf_url += ".pdf"
            ok = await download_pdf(pdf_url, pdf_path)
            if not ok:
                continue
        elif os.path.exists(ref):
            import shutil
            shutil.copy(ref, pdf_path)
        else:
            continue

        raw_text = extract_text_from_pdf(pdf_path)
        if not raw_text or len(raw_text) < 200:
            continue

        chunks = split_into_chunks(raw_text)
        math_blocks = extract_math_blocks(raw_text)

        results.append({
            "paper_id": paper_id,
            "pdf_path": pdf_path,
            "text": raw_text,
            "chunks": chunks,
            "math_blocks": math_blocks,
        })

    return {
        **state,
        "context_variables": {**state["context_variables"], "read_papers": results},
        "current_step": "read_papers",
    }


async def _extract_notes(state: AgentState) -> AgentState:
    settings = get_settings()
    papers: list[dict] = state["context_variables"].get("read_papers", [])

    for paper in papers:
        text_sample = paper["text"][:8000]
        try:
            prompt = load_prompt("paper_reader", "extract_notes")
            p = format_prompt(prompt, title=paper["paper_id"], text=text_sample)
            raw = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
            raw = strip_code_fences(raw)
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            data = json.loads(match.group()) if match else {}
        except Exception:
            data = {}

        paper["notes"] = {
            "paper_id": paper["paper_id"],
            "title": paper["paper_id"],
            "math_formulas": data.get("math_formulas", paper.get("math_blocks", [])),
            "definitions": data.get("definitions", []),
            "methodology": data.get("methodology", ""),
            "key_components": data.get("key_components", []),
            "extracted_at": __import__("datetime").datetime.now().isoformat(),
        }

    return {**state, "current_step": "extract_notes"}


async def _save_notes(state: AgentState) -> AgentState:
    from app.memory.memory_cache import get_paper_memory
    from app.tools.filesystem_tool import write_file

    papers: list[dict] = state["context_variables"].get("read_papers", [])
    ws_root = workspace_root(state["workspace_path"])
    pid = state["project_uuid"]
    loop = asyncio.get_running_loop()

    saved_files = []
    for paper in papers:
        paper_id = paper["paper_id"]
        notes = paper.get("notes", {})
        if notes:
            rel_path = f"paper_notes/{paper_id}.json"
            await write_file(pid, rel_path, json.dumps(notes, indent=2), ws_root)
            saved_files.append(rel_path)

        pm = get_paper_memory(state["workspace_path"])
        for i, chunk in enumerate(paper.get("chunks", [])[:5]):
            chunk_id = f"{paper_id}_chunk_{i}"
            chunk_meta = {"paper_id": paper_id, "chunk_index": i}
            await loop.run_in_executor(
                None, pm.upsert, pm.COLLECTION, [chunk], [chunk_id], [chunk_meta]
            )

    return {
        **state,
        "context_variables": {**state["context_variables"], "paper_notes_files": saved_files},
        "current_step": "save_notes",
    }


async def run(state: AgentState) -> AgentState:
    try:
        state = await _resolve_paper(state)
        state = await _read_papers(state)
        state = await _extract_notes(state)
        state = await _save_notes(state)

        notes_files = state["context_variables"].get("paper_notes_files", [])
        return case_resolved(
            state,
            f"Paper reader complete: {len(notes_files)} papers processed.",
            notes_files,
        )
    except Exception as exc:
        return case_not_resolved(state, f"Paper reader failed: {exc}")


from app.agents import registry
registry.register("paper_reader", run)
