from __future__ import annotations

import json
import os
from pathlib import Path

import pytest


def _base_state() -> dict:
    return {
        "project_uuid": "p1",
        "workspace_path": "/tmp/ws/p1",
        "project_topic": "paper reading",
        "hardware_info": {},
        "task_input": "https://arxiv.org/pdf/2301.12345.pdf",
        "agent_name": "paper_reader",
        "messages": [],
        "context_variables": {},
        "current_step": "",
        "step_outputs": {},
        "result": None,
        "retry_count": 0,
        "token_log": [],
    }


def test_parse_paper_refs():
    from app.agents.discovery.paper_reader import _parse_paper_refs

    assert _parse_paper_refs("single ref") == ["single ref"]
    assert _parse_paper_refs("ref1\nref2\n") == ["ref1", "ref2"]
    assert _parse_paper_refs("") == [""]
    assert _parse_paper_refs("  spaced  ") == ["spaced"]


def test_clean_paper_id():
    from app.agents.discovery.paper_reader import _clean_paper_id

    assert _clean_paper_id("2301.12345") == "2301.12345"
    assert _clean_paper_id("http://arxiv.org/pdf/2301.12345.pdf") == "http___arxiv.org_pdf_2301.12345.pdf"
    assert len(_clean_paper_id("a" * 100)) == 50


@pytest.mark.asyncio
async def test_resolve_paper_sets_refs():
    from app.agents.discovery.paper_reader import _resolve_paper

    state = _base_state()
    result = await _resolve_paper(state)
    assert "paper_refs" in result["context_variables"]
    assert result["context_variables"]["paper_refs"] == ["https://arxiv.org/pdf/2301.12345.pdf"]
    assert result["current_step"] == "resolve_paper"


@pytest.mark.asyncio
async def test_read_papers_with_mocked_pdf(monkeypatch):
    from app.agents.discovery.paper_reader import _read_papers

    def mock_extract(pdf_path, max_pages=0):
        return (
            "Abstract: This paper proposes a novel method.\n\n"
            "Introduction: We present a new approach to machine learning.\n\n"
            "The key formula is: f(x) = wx + b\n\n"
            "Conclusion: Our method achieves excellent results.\n"
            "This extra text ensures we exceed the 200-character minimum.\n"
        )

    def mock_chunks(text, size=4096):
        return [text[:200], text[200:]]

    def mock_math(text):
        return ["f(x) = wx + b"]

    async def mock_download(url, path, timeout=60.0):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text("fake pdf content")
        return True

    import app.tools.search.paper_reader_tool as prt
    monkeypatch.setattr(prt, "extract_text_from_pdf", mock_extract)
    monkeypatch.setattr(prt, "split_into_chunks", mock_chunks)
    monkeypatch.setattr(prt, "extract_math_blocks", mock_math)
    monkeypatch.setattr(prt, "download_pdf", mock_download)

    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "test.pdf")
        Path(pdf_path).write_text("dummy")
        state = _base_state()
        state["task_input"] = pdf_path
        state["workspace_path"] = tmpdir
        state["context_variables"]["paper_refs"] = [pdf_path]
        result = await _read_papers(state)
        papers = result["context_variables"].get("read_papers", [])
        assert len(papers) == 1
        paper_id = papers[0]["paper_id"]
        assert paper_id.endswith("_test.pdf")
        assert "f(x) = wx + b" in papers[0]["math_blocks"]
        assert len(papers[0]["text"]) > 200
        assert len(papers[0]["chunks"]) > 0


@pytest.mark.asyncio
async def test_extract_notes_no_llm_fallback(monkeypatch):
    from app.agents.discovery.paper_reader import _extract_notes

    papers = [{
        "paper_id": "test_paper",
        "pdf_path": "/tmp/test.pdf",
        "text": "Sample paper text with math formula f(x).",
        "chunks": ["sample chunk"],
        "math_blocks": ["f(x)"],
    }]

    state = _base_state()
    state["context_variables"]["read_papers"] = papers
    result = await _extract_notes(state)

    updated = result["context_variables"].get("read_papers", [])
    assert len(updated) == 1
    notes = updated[0].get("notes", {})
    assert notes["paper_id"] == "test_paper"
    assert len(notes["math_formulas"]) >= 1 or notes["math_formulas"] == []
    assert "extracted_at" in notes


@pytest.mark.asyncio
async def test_save_notes_creates_files(tmp_path, monkeypatch):
    from app.agents.discovery.paper_reader import _save_notes

    papers = [{
        "paper_id": "2301.12345",
        "pdf_path": str(tmp_path / "test.pdf"),
        "text": "paper content",
        "chunks": ["chunk1"],
        "math_blocks": [],
        "notes": {
            "paper_id": "2301.12345",
            "title": "Test Paper",
            "math_formulas": [],
            "definitions": [{"term": "ML", "definition": "Machine Learning"}],
            "methodology": "Test methodology",
            "key_components": ["component1"],
            "extracted_at": "2024-01-01T00:00:00",
        },
    }]

    pm_mock_notes = []

    class MockPaperMemory:
        COLLECTION = "papers"

        def upsert(self, collection, docs, ids, metadatas):
            pm_mock_notes.append((collection, ids))

    monkeypatch.setattr("app.memory.memory_cache.get_paper_memory", lambda ws: MockPaperMemory())
    monkeypatch.setattr("app.agents.discovery.paper_reader.workspace_root", lambda ws: str(tmp_path))

    state = _base_state()
    state["workspace_path"] = str(tmp_path)
    state["context_variables"]["read_papers"] = papers
    result = await _save_notes(state)

    files = result["context_variables"].get("paper_notes_files", [])
    assert len(files) == 1
    assert "paper_notes/2301.12345.json" in files[0]

    notes_path = tmp_path / "p1" / "paper_notes" / "2301.12345.json"
    assert notes_path.exists()
    data = json.loads(notes_path.read_text())
    assert data["paper_id"] == "2301.12345"
    assert data["definitions"][0]["term"] == "ML"
    assert data["methodology"] == "Test methodology"

    assert len(pm_mock_notes) == 1


@pytest.mark.asyncio
async def test_run_success_flow(monkeypatch):
    from app.agents.discovery.paper_reader import run

    calls = []

    async def mock_resolve(s):
        calls.append("resolve")
        return {**s, "context_variables": {**s["context_variables"], "paper_refs": ["test_ref"]}}

    async def mock_read(s):
        calls.append("read")
        return {**s, "context_variables": {**s["context_variables"], "read_papers": [{"paper_id": "p1", "text": "x", "chunks": [], "math_blocks": []}]}}

    async def mock_extract(s):
        calls.append("extract")
        return s

    async def mock_save(s):
        calls.append("save")
        return {**s, "context_variables": {**s["context_variables"], "paper_notes_files": ["paper_notes/p1.json"]}}

    monkeypatch.setattr("app.agents.discovery.paper_reader._resolve_paper", mock_resolve)
    monkeypatch.setattr("app.agents.discovery.paper_reader._read_papers", mock_read)
    monkeypatch.setattr("app.agents.discovery.paper_reader._extract_notes", mock_extract)
    monkeypatch.setattr("app.agents.discovery.paper_reader._save_notes", mock_save)

    out = await run(_base_state())
    assert out["result"]["status"] == "success"
    assert "Paper reader complete" in out["result"]["output"]["summary"]
    assert len(out["result"]["files"]) == 1
    assert calls == ["resolve", "read", "extract", "save"]


@pytest.mark.asyncio
async def test_run_failure_handling(monkeypatch):
    from app.agents.discovery.paper_reader import run

    async def mock_fail(s):
        raise ValueError("Simulated failure")

    monkeypatch.setattr("app.agents.discovery.paper_reader._resolve_paper", mock_fail)

    out = await run(_base_state())
    assert out["result"]["status"] == "failed"
    assert "Simulated failure" in out["result"]["error"]


@pytest.mark.asyncio
async def test_read_papers_empty_refs(monkeypatch):
    from app.agents.discovery.paper_reader import _read_papers

    import app.tools.search.paper_reader_tool as prt
    monkeypatch.setattr(prt, "download_pdf", lambda url, path, timeout=60.0: None)

    state = _base_state()
    state["context_variables"]["paper_refs"] = []
    result = await _read_papers(state)
    assert result["context_variables"].get("read_papers", []) == []


@pytest.mark.asyncio
async def test_extract_notes_no_papers():
    from app.agents.discovery.paper_reader import _extract_notes

    state = _base_state()
    state["context_variables"]["read_papers"] = []
    result = await _extract_notes(state)
    assert result["current_step"] == "extract_notes"


@pytest.mark.asyncio
async def test_save_notes_no_notes(monkeypatch):
    from app.agents.discovery.paper_reader import _save_notes

    papers = [{"paper_id": "p1", "text": "x", "chunks": [], "math_blocks": []}]
    state = _base_state()
    state["context_variables"]["read_papers"] = papers

    mock_pm_calls = []

    class MockPM:
        COLLECTION = "papers"
        def upsert(self, collection, docs, ids, metadatas):
            mock_pm_calls.append(ids)

    monkeypatch.setattr("app.memory.memory_cache.get_paper_memory", lambda ws: MockPM())
    monkeypatch.setattr("app.agents.discovery.paper_reader.workspace_root", lambda ws: "/tmp")

    result = await _save_notes(state)
    assert result["context_variables"].get("paper_notes_files", []) == []


@pytest.mark.asyncio
async def test_run_registration():
    from app.agents import registry
    fn = registry.get("paper_reader")
    assert fn is not None
