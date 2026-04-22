from __future__ import annotations
import os
import pytest
from unittest.mock import MagicMock, patch


def test_compile_success(tmp_path):
    from app.tools.latex_tool import compile_pdf

    latex_dir = tmp_path / "latex"
    latex_dir.mkdir()
    (latex_dir / "main.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\nTest\\end{document}"
    )

    with patch("shutil.which", return_value="/usr/bin/pdflatex"):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
            (latex_dir / "main.pdf").write_text("dummy pdf")
            success, log = compile_pdf(str(latex_dir))
            assert success is True


def test_compile_failure():
    from app.tools.latex_tool import compile_pdf

    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=1, stdout="Error", stderr="Error")
        success, log = compile_pdf("/nonexistent")
        assert success is False


def test_compiler_not_found():
    from app.tools.latex_tool import compile_pdf

    with patch("shutil.which", return_value=None):
        success, log = compile_pdf("/tmp")
        assert success is False
        assert "not found" in log.lower()


def test_write_section(tmp_path):
    from app.tools.latex_tool import write_section

    write_section(str(tmp_path), "introduction", "\\section{Intro}")
    sections_dir = tmp_path / "sections"
    assert (sections_dir / "introduction.tex").exists()
    assert (sections_dir / "introduction.tex").read_text() == "\\section{Intro}"


def test_generate_bib_arxiv_key():
    from app.tools.latex_tool import generate_bib

    papers = [
        {
            "arxiv_id": "2310.12345",
            "title": "Test",
            "authors": ["A"],
            "year": 2023,
            "url": "http://example.com",
        }
    ]
    bib = generate_bib(papers, "/tmp")
    assert "2310.12345" in bib
    assert "@article{2310.12345" in bib


def test_generate_bib_title_key():
    from app.tools.latex_tool import generate_bib

    papers = [
        {
            "title": "This is a title about something",
            "authors": ["A", "B"],
            "year": 2023,
            "url": "http://example.com",
        }
    ]
    bib = generate_bib(papers, "/tmp")
    assert "@article{This_is_a_title_about_somethin," in bib
    assert "A and B" in bib
