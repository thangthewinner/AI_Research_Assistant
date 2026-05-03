from __future__ import annotations
import os
import shutil
import subprocess


def compile_pdf(
    latex_dir: str,
    compiler: str = "pdflatex",
    timeout: int = 120,
) -> tuple[bool, str]:
    """
    Compile LaTeX project. Runs compiler twice for correct references.
    Returns (success: bool, log: str).
    """
    if shutil.which(compiler) is None:
        return (False, f"Compiler not found: {compiler}")

    cmd = [compiler, "-interaction=nonstopmode", "-halt-on-error", "main.tex"]
    full_log = ""

    for _ in range(2):
        result = subprocess.run(
            cmd,
            cwd=latex_dir,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        full_log += result.stdout + result.stderr
        if result.returncode != 0:
            return (False, full_log)

    pdf_path = os.path.join(latex_dir, "main.pdf")
    success = os.path.exists(pdf_path)
    return (success, full_log)


def copy_template_to_project(template_dir: str, target_dir: str) -> None:
    """Copy base LaTeX template to project's writing_space/latex/."""
    os.makedirs(target_dir, exist_ok=True)
    for root, _dirs, files in os.walk(template_dir):
        rel_root = os.path.relpath(root, template_dir)
        dst_root = target_dir if rel_root == "." else os.path.join(target_dir, rel_root)
        os.makedirs(dst_root, exist_ok=True)
        for fname in files:
            src = os.path.join(root, fname)
            dst = os.path.join(dst_root, fname)
            shutil.copy2(src, dst)


def write_section(latex_dir: str, section_name: str, content: str) -> None:
    """Write a generated LaTeX section to sections/{section_name}.tex."""
    sections_dir = os.path.join(latex_dir, "sections")
    os.makedirs(sections_dir, exist_ok=True)
    section_path = os.path.join(sections_dir, f"{section_name}.tex")
    with open(section_path, "w") as f:
        f.write(content)


def generate_bib(papers: list[dict], latex_dir: str) -> str:
    """
    Generate references.bib from papers list.
    Each paper: {title, authors, year, arxiv_id, url}
    Returns bib file content as string (also writes to latex_dir/references.bib).
    """
    bib_entries = []
    for paper in papers:
        arxiv_id = paper.get("arxiv_id", "")
        authors = " and ".join(paper.get("authors", []))
        year = paper.get("year", "n.d.")
        title = paper.get("title", "Untitled")
        url = paper.get("url", "")
        key = arxiv_id if arxiv_id else title[:30].replace(" ", "_")

        entry = f"""@article{{{key},
  title={{{title}}},
  author={{{authors}}},
  year={{{year}}},
  url={{{url}}},
}}"""
        bib_entries.append(entry)

    bib_content = "\n\n".join(bib_entries)
    bib_path = os.path.join(latex_dir, "references.bib")
    with open(bib_path, "w") as f:
        f.write(bib_content)
    return bib_content
