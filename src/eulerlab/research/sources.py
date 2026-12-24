"""Where a strategy came from: links that open, and the research note itself.

The library page used to turn every citation into a Google Scholar search,
including the 400-odd that only say "research 245" (HISTORY, 2026-12-24). A
search box is not a source. This reads what the project already holds, in
order: the strategy's own paper link, the papers in the library that name it,
the ids inside the citation, its hypothesis card, and the links in its note.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml

from eulerlab.research import library

NOTES = Path("docs/RESEARCH")
CARDS = Path("hypotheses")

GONE = frozenset({"https://github.com/abeer555/Trend-Radar"})
"""Sources that no longer open (404 on 2026-12-24). Named, never linked."""

MAX_LINKS = 12
_TAG = re.compile(
    r"^\[(?:paper|github|practitioner|adaptation|literature|screen)\]\s*", re.IGNORECASE
)
_URL = re.compile(r"https?://[^\s)>\]|\"'`]+")
_NOTE = re.compile(r"\bresearch\s+(\d{1,3})\b", re.IGNORECASE)


def _add(links: list[dict[str, str]], label: str, url: str) -> None:
    url = url.rstrip(".,;:")
    if url and url not in GONE and all(link["url"] != url for link in links):
        links.append({"label": label, "url": url})


def _from_text(links: list[dict[str, str]], text: str) -> None:
    for found in re.findall(r"arXiv:?\s*(\d{4}\.\d{4,5})", text, re.IGNORECASE):
        _add(links, f"arXiv {found}", f"https://arxiv.org/abs/{found}")
    for found in re.findall(r"SSRN\s*(\d{5,8})", text, re.IGNORECASE):
        _add(links, f"SSRN {found}", f"https://papers.ssrn.com/sol3/papers.cfm?abstract_id={found}")
    for found in re.findall(r"([\w.-]+/[\w.-]+)\s*(?:`[^`]*`\s*)?\(GitHub", text, re.IGNORECASE):
        _add(links, found, f"https://github.com/{found}")
    for found in _URL.findall(text):
        _add(links, _site(found), found)


def _site(url: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", url).split("/")[0]


def card(strategy_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"H-\d{4}", strategy_id):
        return {}
    path = CARDS / f"{strategy_id}.yaml"
    if not path.exists():
        return {}
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    source = loaded.get("source") if isinstance(loaded, dict) else None
    if isinstance(source, str):
        return {"text": source}
    return source if isinstance(source, dict) else {}


def note(number: str) -> dict[str, str] | None:
    """One research note, by its number."""
    if not re.fullmatch(r"\d{1,3}", number):
        return None
    for path in sorted(NOTES.glob(f"{int(number):03d}-*.md")):
        text = path.read_text(encoding="utf-8")
        heading = text.split("\n", 1)[0].lstrip("# ").strip()
        return {"number": f"{int(number):03d}", "title": heading, "text": text}
    return None


def of(strategy_id: str, citation: str, paper_url: str = "") -> dict[str, Any]:
    """The citation, every link that opens, and the note it was built from."""
    links: list[dict[str, str]] = []
    text = _TAG.sub("", citation).strip()
    if paper_url:
        _add(links, "The paper", paper_url)
    held = card(strategy_id)
    named = str(held.get("paper") or "")
    for paper in library.all_papers():
        if paper.id == named or any(link.id == strategy_id for link in paper.strategies):
            year = f" ({paper.year})" if paper.year else ""
            _add(links, f"{paper.title}{year}", paper.open_access_url or paper.source_url)
    _from_text(links, text)
    _add(links, _site(str(held.get("url") or "")), str(held.get("url") or ""))

    asked = _NOTE.search(text)
    number = asked.group(1) if asked else str(held.get("research") or "")
    found = note(number)
    if found:
        for url in _URL.findall(found["text"]):
            _add(links, _site(url), url)
    written = [part.strip() for part in text.split(";") if re.search(r"\(\d{4}\)", part)]
    if not links and written:
        search = f"https://scholar.google.com/scholar?q={quote(written[0][:160])}"
        links.append({"label": "Search for this paper", "url": search})
    return {
        "ok": True,
        "id": strategy_id,
        "citation": text,
        "links": links[:MAX_LINKS],
        "note": found,
        "written_by": str(held.get("written_by") or held.get("generated_by") or ""),
        "day": str(held.get("day") or ""),
    }
