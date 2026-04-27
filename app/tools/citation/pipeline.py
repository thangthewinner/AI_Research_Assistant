from __future__ import annotations

import json
import os

from app.tools.citation.search_papers import search_arxiv, search_semantic_scholar
from app.tools.citation.extract_metadata import extract_from_arxiv, extract_from_doi
from app.tools.citation.doi_to_bibtex import doi_to_bibtex
from app.tools.citation.format_bibtex import format_and_dedup
from app.tools.citation.validate_citations import validate_citations


async def run_citation_pipeline(query: str, output_dir: str) -> dict:
    os.makedirs(output_dir, exist_ok=True)

    ss_results = await search_semantic_scholar(query)
    arxiv_results = search_arxiv(query)

    all_papers = {p.get("arxiv_id") or p.get("title"): p for p in ss_results + arxiv_results}.values()

    bibtex_entries: list[str] = []

    for paper in all_papers:
        doi = paper.get("doi")
        arxiv_id = paper.get("arxiv_id")

        if doi:
            bib = await doi_to_bibtex(doi)
            if bib:
                bibtex_entries.append(bib)
                continue

        if arxiv_id:
            meta = await extract_from_arxiv(arxiv_id)
            if meta and meta.get("doi"):
                bib = await doi_to_bibtex(meta["doi"])
                if bib:
                    bibtex_entries.append(bib)
                    continue
            authors = " and ".join(paper.get("authors", []))
            year = paper.get("year", "n.d.")
            title = paper.get("title", "Untitled")
            key = arxiv_id.replace(".", "").replace("/", "") if arxiv_id else "unknown"
            fallback = (
                f"@article{{{key},\n"
                f"  title={{{title}}},\n"
                f"  author={{{authors}}},\n"
                f"  year={{{year}}},\n"
                f"  archivePrefix={{arXiv}},\n"
                f"  eprint={{{arxiv_id}}},\n"
                f"}}"
            )
            bibtex_entries.append(fallback)

    clean_bib = format_and_dedup(bibtex_entries)

    bib_path = os.path.join(output_dir, "references.bib")
    with open(bib_path, "w") as f:
        f.write(clean_bib)

    report = await validate_citations(bib_path, output_dir)

    report_path = os.path.join(output_dir, "verification_report.json")
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)

    return report
