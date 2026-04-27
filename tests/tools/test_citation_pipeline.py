from __future__ import annotations

import json
import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# --- search_papers tests ---

@pytest.mark.asyncio
async def test_search_semantic_scholar():
    from app.tools.citation.search_papers import search_semantic_scholar

    with patch("app.tools.citation.search_papers._ss_search") as mock_ss:
        mock_ss.return_value = [
            {"title": "Paper A", "authors": ["Alice"], "year": 2023, "arxiv_id": "2301.001"}
        ]
        results = await search_semantic_scholar("test")
        assert len(results) == 1
        assert results[0]["title"] == "Paper A"
        assert results[0]["source"] == "semantic_scholar"


@pytest.mark.asyncio
async def test_search_arxiv_citation():
    from app.tools.citation.search_papers import search_arxiv

    with patch("app.tools.citation.search_papers._arxiv_search") as mock_arxiv:
        mock_arxiv.return_value = [
            {"title": "Paper B", "authors": ["Bob"], "year": 2022, "arxiv_id": "2201.002"}
        ]
        results = search_arxiv("test")
        assert len(results) == 1
        assert results[0]["source"] == "arxiv"


# --- extract_metadata tests ---

@pytest.mark.asyncio
async def test_extract_from_doi_success():
    from app.tools.citation.extract_metadata import extract_from_doi

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "message": {
            "title": ["Test Title"],
            "author": [{"given": "John", "family": "Doe"}],
            "published-print": {"date-parts": [[2023]]},
            "publisher": "ACM",
            "container-title": ["Test Journal"],
            "URL": "https://doi.org/10.1234/test",
        }
    }

    with patch("httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_cls.return_value.__aenter__.return_value = mock_client

        result = await extract_from_doi("10.1234/test")
        assert result is not None
        assert result["doi"] == "10.1234/test"
        assert result["title"] == "Test Title"
        assert result["authors"] == ["John Doe"]
        assert result["year"] == 2023


@pytest.mark.asyncio
async def test_extract_from_doi_not_found():
    from app.tools.citation.extract_metadata import extract_from_doi

    with patch("httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get.return_value = MagicMock(status_code=404)
        mock_cls.return_value.__aenter__.return_value = mock_client

        result = await extract_from_doi("10.1234/missing")
        assert result is None


@pytest.mark.asyncio
async def test_extract_from_arxiv_success():
    from app.tools.citation.extract_metadata import extract_from_arxiv

    xml_response = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>Test ArXiv Paper</title>
    <author><name>Alice Smith</name></author>
    <published>2023-06-15T00:00:00Z</published>
  </entry>
</feed>"""

    with patch("httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get.return_value = MagicMock(status_code=200, text=xml_response)
        mock_cls.return_value.__aenter__.return_value = mock_client

        result = await extract_from_arxiv("2306.12345")
        assert result is not None
        assert result["title"] == "Test ArXiv Paper"
        assert result["authors"] == ["Alice Smith"]
        assert result["year"] == 2023


# --- doi_to_bibtex tests ---

@pytest.mark.asyncio
async def test_doi_to_bibtex_success():
    from app.tools.citation.doi_to_bibtex import doi_to_bibtex

    bibtex = """@article{test2023,
  author = {John Doe},
  title = {Test Title},
  year = {2023},
}"""

    with patch("httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get.return_value = MagicMock(status_code=200, text=bibtex)
        mock_cls.return_value.__aenter__.return_value = mock_client

        result = await doi_to_bibtex("10.1234/test")
        assert result == bibtex.strip()


@pytest.mark.asyncio
async def test_doi_to_bibtex_failure():
    from app.tools.citation.doi_to_bibtex import doi_to_bibtex

    with patch("httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get.return_value = MagicMock(status_code=500)
        mock_cls.return_value.__aenter__.return_value = mock_client

        result = await doi_to_bibtex("10.1234/bad")
        assert result is None


# --- format_bibtex tests ---

def test_format_and_dedup_removes_duplicate_doi():
    from app.tools.citation.format_bibtex import format_and_dedup

    entries = [
        "@article{key1,\n  doi = {10.1234/one},\n  title = {First},\n}",
        "@article{key2,\n  doi = {10.1234/one},\n  title = {First copy},\n}",
    ]
    result = format_and_dedup(entries)
    assert result.count("10.1234/one") == 1


def test_format_and_dedup_removes_duplicate_key():
    from app.tools.citation.format_bibtex import format_and_dedup

    entries = [
        "@article{samekey,\n  title = {First},\n}",
        "@article{samekey,\n  title = {Second},\n}",
    ]
    result = format_and_dedup(entries)
    assert result.count("@article{samekey,") == 1


def test_format_and_dedup_empty():
    from app.tools.citation.format_bibtex import format_and_dedup

    assert format_and_dedup([]) == ""


# --- validate_citations tests ---

@pytest.mark.asyncio
async def test_validate_citations_verified_doi(tmp_path):
    from app.tools.citation.validate_citations import validate_citations

    bib_file = tmp_path / "refs.bib"
    bib_file.write_text(
        "@article{key2023,\n  doi = {10.1234/verified},\n  title = {Verified Paper},\n}"
    )

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "message": {"title": ["Verified Paper"]}
    }

    with patch("httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_cls.return_value.__aenter__.return_value = mock_client

        report = await validate_citations(str(bib_file))
        assert report["verified_count"] == 1
        assert report["unverified_count"] == 0
        assert report["citations"][0]["status"] == "verified"


@pytest.mark.asyncio
async def test_validate_citations_unverified(tmp_path):
    from app.tools.citation.validate_citations import validate_citations

    bib_file = tmp_path / "refs.bib"
    bib_file.write_text(
        "@article{unknown,\n  title = {No DOI paper},\n}"
    )

    report = await validate_citations(str(bib_file))
    assert report["verified_count"] == 0
    assert report["unverified_count"] == 1
    assert report["citations"][0]["status"] == "unverified"


@pytest.mark.asyncio
async def test_validate_citations_title_match_from_papers(tmp_path):
    from app.tools.citation.validate_citations import validate_citations

    bib_file = tmp_path / "refs.bib"
    bib_file.write_text(
        "@article{found,\n  title = {Matching Paper},\n}"
    )

    papers_dir = tmp_path / "papers"
    papers_dir.mkdir()
    (papers_dir / "p1.json").write_text(
        json.dumps([{"title": "Matching Paper"}])
    )

    report = await validate_citations(str(bib_file), str(papers_dir))
    assert report["citations"][0]["status"] == "verified_by_title"


@pytest.mark.asyncio
async def test_validate_citations_doi_fails_mismatch(tmp_path):
    from app.tools.citation.validate_citations import validate_citations

    bib_file = tmp_path / "refs.bib"
    bib_file.write_text(
        "@article{mismatch,\n  doi = {10.1234/other},\n  title = {Completely Different},\n}"
    )

    with patch("httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get.return_value = MagicMock(
            status_code=200,
            json=lambda: {"message": {"title": ["Something Else"]}},
        )
        mock_cls.return_value.__aenter__.return_value = mock_client

        report = await validate_citations(str(bib_file))
        assert report["citations"][0]["status"] == "title_mismatch"


# --- pipeline end-to-end tests ---

@pytest.mark.asyncio
async def test_run_citation_pipeline(tmp_path):
    from app.tools.citation.pipeline import run_citation_pipeline

    mock_ss_result = [
        {"title": "Paper One", "authors": ["Alice"], "year": 2023, "doi": "10.1234/one", "arxiv_id": None}
    ]
    mock_arxiv_result = [
        {"title": "Paper Two", "authors": ["Bob"], "year": 2022, "doi": None, "arxiv_id": "2201.001"}
    ]

    with (
        patch("app.tools.citation.pipeline.search_semantic_scholar", return_value=mock_ss_result),
        patch("app.tools.citation.pipeline.search_arxiv", return_value=mock_arxiv_result),
        patch("app.tools.citation.pipeline.doi_to_bibtex", return_value="@article{key2023,\n  title={Paper One},\n}"),
        patch("app.tools.citation.pipeline.validate_citations") as mock_validate,
    ):
        mock_validate.return_value = {
            "verified_count": 2,
            "unverified_count": 0,
            "citations": [
                {"key": "key1", "status": "verified", "doi": "10.1234/one", "title_match": 1.0},
                {"key": "key2", "status": "verified", "doi": None, "title_match": 0.95},
            ],
        }

        report = await run_citation_pipeline("test query", str(tmp_path))

        bib_path = tmp_path / "references.bib"
        report_path = tmp_path / "verification_report.json"

        assert bib_path.exists()
        assert report_path.exists()
        assert report["verified_count"] == 2

        with open(report_path) as f:
            saved = json.load(f)
            assert saved["verified_count"] == 2


@pytest.mark.asyncio
async def test_run_citation_pipeline_no_results(tmp_path):
    from app.tools.citation.pipeline import run_citation_pipeline

    with (
        patch("app.tools.citation.pipeline.search_semantic_scholar", return_value=[]),
        patch("app.tools.citation.pipeline.search_arxiv", return_value=[]),
    ):
        report = await run_citation_pipeline("empty query", str(tmp_path))

        bib_path = tmp_path / "references.bib"
        assert bib_path.exists()
        with open(bib_path) as f:
            content = f.read()
        assert content.strip() == ""

        assert report["verified_count"] == 0
        assert report["unverified_count"] == 0
