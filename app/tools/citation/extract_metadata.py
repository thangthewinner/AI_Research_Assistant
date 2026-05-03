from __future__ import annotations

import httpx

CROSSREF_API = "https://api.crossref.org/works"


async def extract_from_doi(doi: str) -> dict | None:
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{CROSSREF_API}/{doi}")
            if resp.status_code != 200:
                return None
            data = resp.json()
            msg = data.get("message", {})
            author_list = msg.get("author", [])
            authors = [a.get("given", "") + " " + a.get("family", "") for a in author_list if a.get("family")]
            return {
                "doi": doi,
                "title": (msg.get("title") or [""])[0],
                "authors": authors,
                "year": msg.get("published-print", {}).get("date-parts", [[None]])[0][0]
                or msg.get("created", {}).get("date-parts", [[None]])[0][0],
                "publisher": msg.get("publisher", ""),
                "journal": msg.get("container-title", [""])[0] if msg.get("container-title") else "",
                "url": msg.get("URL", ""),
            }
    except Exception:
        return None


async def extract_from_arxiv(arxiv_id: str) -> dict | None:
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"http://export.arxiv.org/api/query?id_list={arxiv_id}",
                headers={"Accept": "application/xml"},
            )
            if resp.status_code != 200:
                return None
            import xml.etree.ElementTree as ET

            root = ET.fromstring(resp.text)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            entry = root.find("atom:entry", ns)
            if entry is None:
                return None
            title = entry.findtext("atom:title", "", ns).strip()
            authors = [a.findtext("atom:name", "", ns) for a in entry.findall("atom:author", ns)]
            published = entry.findtext("atom:published", "", ns)
            year = int(published[:4]) if len(published) >= 4 else None
            doi_elem = entry.find("arxiv:doi", {"arxiv": "http://arxiv.org/schemas/atom"})
            doi = doi_elem.text if doi_elem is not None else None
            return {
                "doi": doi,
                "arxiv_id": arxiv_id,
                "title": title,
                "authors": authors,
                "year": year,
                "publisher": "arXiv",
                "journal": "arXiv",
                "url": f"https://arxiv.org/abs/{arxiv_id}",
            }
    except Exception:
        return None
