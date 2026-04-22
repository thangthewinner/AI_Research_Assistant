from __future__ import annotations

from pathlib import Path


def test_latex_template_structure_exists():
    root = Path(__file__).resolve().parents[1]
    template_root = root / "app" / "templates" / "latex"
    sections = template_root / "sections"

    assert (template_root / "main.tex").exists()
    assert (template_root / "references.bib").exists()
    assert sections.exists()

    for name in [
        "abstract.tex",
        "introduction.tex",
        "related_work.tex",
        "methodology.tex",
        "experiments.tex",
        "conclusion.tex",
    ]:
        assert (sections / name).exists()


def test_latex_sections_have_expected_markers():
    root = Path(__file__).resolve().parents[1]
    sections = root / "app" / "templates" / "latex" / "sections"

    expected_markers = {
        "abstract.tex": "\\begin{abstract}",
        "introduction.tex": "\\section{Introduction}",
        "related_work.tex": "\\section{Related Work}",
        "methodology.tex": "\\section{Methodology}",
        "experiments.tex": "\\section{Experiments}",
        "conclusion.tex": "\\section{Conclusion}",
    }

    for filename, marker in expected_markers.items():
        content = (sections / filename).read_text()
        assert marker in content
