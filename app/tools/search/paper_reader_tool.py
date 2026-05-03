from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

import httpx
from pdfminer.high_level import extract_text


async def download_pdf(url: str, dest_path: str, timeout: float = 60.0) -> bool:
    try:
        Path(dest_path).parent.mkdir(parents=True, exist_ok=True)
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            response = await client.get(url)
            if response.status_code != 200:
                return False
            with open(dest_path, "wb") as f:
                f.write(response.content)
        return True
    except Exception:
        return False


def extract_text_from_pdf(pdf_path: str, max_pages: int = 0) -> str:
    try:
        if max_pages > 0:
            from pdfminer.high_level import extract_pages
            from pdfminer.layout import LAParams
            pages = list(extract_pages(pdf_path, max_pages=max_pages, laparams=LAParams()))
            from pdfminer.converter import PDFPageAggregator
            from pdfminer.layout import LAParams, LTTextContainer
            from pdfminer.pdfpage import PDFPage
            from pdfminer.pdfinterp import PDFResourceManager, PDFPageInterpreter
            output = []
            rsrcmgr = PDFResourceManager()
            for page in pages:
                device = PDFPageAggregator(rsrcmgr, laparams=LAParams())
                interpreter = PDFPageInterpreter(rsrcmgr, device)
                interpreter.process_page(page)
                layout = device.get_result()
                for element in layout:
                    if isinstance(element, LTTextContainer):
                        output.append(element.get_text())
            return "\n".join(output)
        return extract_text(pdf_path)
    except Exception:
        return ""


def split_into_chunks(text: str, chunk_size: int = 4096) -> list[str]:
    paragraphs = re.split(r"\n{2,}", text)
    chunks, current = [], ""
    for para in paragraphs:
        if len(current) + len(para) <= chunk_size:
            current += "\n" + para
        else:
            if current:
                chunks.append(current.strip())
            current = para
    if current:
        chunks.append(current.strip())
    return [c for c in chunks if len(c) > 100]


MATH_PATTERNS = [
    r"\$\$?[^$]+\$\$?",
    r"\\\[.*?\\\]",
    r"\\begin\{(equation|align|gather|multline)\}.*?\\end\{\1\}",
]


def extract_math_blocks(text: str) -> list[str]:
    blocks = []
    for pattern in MATH_PATTERNS:
        blocks.extend(re.findall(pattern, text, re.DOTALL))
    return blocks


def extract_sections(text: str) -> dict[str, str]:
    section_pattern = r"(?m)^(?:section|§)\s*(\d+)|(?m)^\d+\.\s+([A-Z][^\n]+)|(?m)^(?:introduction|related work|methodology|experiments|conclusion|background|background|related)\s*\n"
    sections = {}
    parts = re.split(r"(?=\n\s*(?:SECTION\s*\d+|\d+\.\s+[A-Z][^\n]+|Introduction|Related Work|Methodology|Experiments|Conclusion|Background))\s*\n", text, flags=re.IGNORECASE)
    current_title = "preface"
    current_content = []
    for part in parts[1:]:
        title_match = re.match(r"(?:SECTION\s*(\d+)|\d+\.\s+([A-Z][^\n]+)|(Introduction|Related Work|Methodology|Experiments|Conclusion|Background))", part, re.IGNORECASE)
        if title_match:
            title = title_match.group(1) or title_match.group(2) or title_match.group(3) or "unknown"
            if current_content:
                sections[current_title.lower()] = "\n".join(current_content)
            current_title = title
            current_content = [re.sub(r"^\S+\s+", "", part[:500])]
        else:
            current_content.append(part[:2000])
    if current_content:
        sections[current_title.lower()] = "\n".join(current_content)
    if not sections:
        sections["content"] = text
    return sections