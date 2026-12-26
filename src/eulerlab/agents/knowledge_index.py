"""One searchable index of everything the platform knows: papers, cards, decisions, results, data.

`data/agents/knowledge/index.json`. Rebuilt when any source file is newer
than the index, so a paper added at noon is searchable at noon.

**The whole of every file (ADR-283).** A file is held as passages of about
1,500 characters, each under its own heading. Until 2026-12-26 only a file's
first 1,500 characters were held: 46% of the records, and 1% of HISTORY and
ARCHITECTURE. A hit names the passage's place, so `read_document` can open there.

`search` is plain term scoring (BM25 with the usual constants), and `find` joins it with
search by meaning (`agents/meaning.py`). The best passage speaks for its file. A question in Hindi
or Hinglish is searched in English words too (`asked`), and a word no record
holds is searched by its nearest spelling. `make find-eval` scores it.
"""

from __future__ import annotations

import difflib
import json
import math
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Any

import yaml

from eulerlab.agents.spec import home
from eulerlab.paths import data_path

SOURCES: tuple[tuple[str, str, str], ...] = (
    ("paper", "research/papers", "*.yaml"),
    ("hypothesis", "hypotheses", "*.yaml"),
    ("research note", "docs/RESEARCH", "*.md"),
    ("decision", "docs/DECISIONS", "*.md"),
    ("runbook", "docs/RUNBOOKS", "*.md"),
    ("record", "docs", "HISTORY.md"),
    ("record", "docs", "ARCHITECTURE.md"),
    ("record", "docs", "ASSUMPTIONS.md"),
    ("record", "docs", "STUBS.md"),
    ("record", ".", "STATE.md"),
    ("metric", "docs/METRICS", "*/*.md"),
    ("metric", "docs/METRICS", "HOW_TO_ANSWER.md"),
    ("record", "docs", "GLOSSARY.md"),
    ("record", "docs", "quant_platform_playbook.md"),
    ("record", "docs/EVENTS", "*.md"),
    ("record", "docs/READING", "*.md"),
)
EXTRA = (data_path("quality/grades.json"),)
SNIPPET = 1500
"""Characters in one passage."""
WORD = re.compile(r"[a-z0-9][a-z0-9_\-]{1,}")
STOP = frozenset(
    [
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "are",
        "was",
        "were",
        "has",
        "have",
        "not",
        "but",
        "its",
        "their",
        "into",
        "over",
        "than",
        "then",
        "they",
        "them",
        "our",
        "you",
        "any",
        "can",
        "all",
        "one",
        "two",
        "out",
        "per",
    ]
)


@dataclass(frozen=True)
class Entry:
    kind: str
    path: str
    title: str
    text: str
    mtime: float
    offset: int = 0
    """Where the passage starts in its file. 0 is the first, so counting those counts files."""


def _files(base: Path) -> Iterable[tuple[str, Path]]:
    for kind, folder, pattern in SOURCES:
        directory = base / folder
        if directory.is_dir():
            for path in sorted(directory.glob(pattern)):
                yield kind, path


def _title(kind: str, path: Path, text: str) -> str:
    if path.suffix == ".yaml":
        try:
            spec = yaml.safe_load(text) or {}
        except yaml.YAMLError:
            spec = {}
        if isinstance(spec, dict):
            ident = str(spec.get("id") or path.stem)
            title = str(spec.get("title") or "")
            status = str(spec.get("status") or "")
            return f"{ident}: {title}" + (f" ({status})" if status else "")
    for line in text.splitlines():
        if line.startswith("#"):
            return line.lstrip("# ").strip()[:160]
    return path.stem


HEADING = re.compile(r"^#{1,4} +(.+)$", re.MULTILINE)
BREAK = re.compile(r"\n(?=#{1,4} )|\n\s*\n|\n(?=[-|] )")


def passages(text: str, size: int = SNIPPET) -> list[tuple[int, str]]:
    """(offset, passage): the whole text in order, cut at headings and blank lines."""
    cuts = [0, *(m.end() for m in BREAK.finditer(text)), len(text)]
    out: list[tuple[int, str]] = []
    start = 0
    for here, after in pairwise(cuts):
        heading = HEADING.match(text, here) is not None
        if here > start and (after - start > size or (heading and here - start > size // 3)):
            out.append((start, text[start:here]))
            start = here
        while after - start > size:
            out.append((start, text[start : start + size]))
            start += size
    if text[start:].strip() or not out:
        out.append((start, text[start:]))
    return out


def _entries(kind: str, path: Path, base: Path) -> list[Entry]:
    """A file's passages. Each carries the file's title and the heading it is under."""
    text = path.read_text(encoding="utf-8", errors="replace")
    relative = str(path.relative_to(base)) if path.is_relative_to(base) else str(path)
    title, mtime = _title(kind, path, text), path.stat().st_mtime
    headings = [(m.start(), m[1].strip()) for m in HEADING.finditer(text)]
    if path.suffix != ".md":
        headings = []
    out = []
    for offset, piece in passages(text):
        under = [h for at, h in headings if at <= offset]
        named = title if not under or under[-1][:160] == title else f"{title} > {under[-1][:120]}"
        out.append(Entry(kind, relative, named, piece, mtime, offset))
    return out


def _grade_entries(base: Path) -> list[Entry]:
    out: list[Entry] = []
    for path in EXTRA:
        full = base / path
        if not full.exists():
            continue
        try:
            grades = json.loads(full.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        for g in grades if isinstance(grades, list) else []:
            checks = "; ".join(
                f"{c['name']} {c['state']}: {c['detail']}" for c in g.get("checks", [])
            )
            out.append(
                Entry(
                    "dataset",
                    str(path),
                    f"{g.get('name')}: grade {g.get('grade')}, freshness {g.get('freshness')}",
                    checks[:SNIPPET],
                    full.stat().st_mtime,
                )
            )
    return out


def _quantpedia_entries(base: Path) -> list[Entry]:
    from eulerlab.research import quantpedia

    out: list[Entry] = []
    for e in quantpedia.catalogue(base / quantpedia.LANDING):
        text = (
            f"{e['description']}\nkeywords: {e['keywords']}\nmarkets: {e['markets']}\n"
            f"Sharpe in the paper: {e['sharpe_paper']}; recalculated: {e['sharpe_recalculated']}\n"
            f"paper: {e['paper']}\n{e['abstract']}"
        )
        path = Path(e["path"])
        out.append(
            Entry(
                "quantpedia",
                str(path.relative_to(base)) if path.is_relative_to(base) else str(path),
                f"Quantpedia {e['id']}: {e['name']}",
                text[:SNIPPET],
                path.stat().st_mtime,
            )
        )
    return out


def _index_path(root: Path) -> Path:
    return root / "knowledge" / "index.json"


def newest_source(base: Path = Path()) -> float:
    stamps = [p.stat().st_mtime for _, p in _files(base)]
    stamps += [(base / p).stat().st_mtime for p in EXTRA if (base / p).exists()]
    stamps += [
        p.stat().st_mtime
        for p in (base / data_path("landing/quantpedia")).glob("*/strategy/*.json")
    ]
    return max(stamps, default=0.0)


def build(base: Path = Path(), root: Path | None = None) -> list[Entry]:
    root = home(root)
    entries = (
        [e for kind, path in _files(base) for e in _entries(kind, path, base)]
        + _grade_entries(base)
        + _quantpedia_entries(base)
    )
    target = _index_path(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps([asdict(e) for e in entries]), encoding="utf-8")
    return entries


def load(base: Path = Path(), root: Path | None = None) -> list[Entry]:
    """The index, rebuilt first if a source changed since it was written."""
    root = home(root)
    target = _index_path(root)
    if not target.exists() or target.stat().st_mtime < newest_source(base):
        return build(base, root)
    held = _read(target, target.stat().st_mtime_ns)
    if any(e.offset for e in held):
        return held
    return build(base, root)  # written before files were held whole


@lru_cache(maxsize=2)
def _read(target: Path, _mtime_ns: int) -> list[Entry]:
    return [Entry(**row) for row in json.loads(target.read_text(encoding="utf-8"))]


SAME: dict[str, tuple[str, ...]] = {
    "reversal": (
        "reversal", "reversals", "reverse", "reverses", "reversion", "fade", "fades",
        "fading", "faded", "contrarian", "bounce", "bounces", "rebound", "rebounds",
    ),
    "results": (
        "results", "result", "earnings", "earning", "quarterly", "eps", "pead",
    ),
    "momentum": ("momentum", "continuation", "drift", "persistence", "trend"),
    "gap": ("gap", "gaps", "gapped", "overnight"),
    "volume": ("volume", "volumes", "turnover"),
    "promoter": ("promoter", "promoters", "insider", "insiders", "sast"),
    "bulk": ("bulk", "block"),
}  # fmt: skip
"""Words that name one idea, searched as one (#159): "fade results gap" finds a card
written as "reversal after quarterly earnings". Plain, small and checked by hand: no
embeddings and no new dependency."""
_CANONICAL = {word: head for head, words in SAME.items() for word in words}


# Trade words as they are said in Hindi, in the English the records use. The rest of an
# everyday question is `assistant.hindi`'s table.
TRADE: dict[str, str] = {
    "sona": "gold", "sone": "gold", "chandi": "silver", "kharidna": "buy", "kharidne": "buy",
    "kharidari": "buying", "kharide": "buy", "khareed": "buy", "bechna": "short selling",
    "bechne": "short selling", "lagat": "cost", "kharcha": "cost", "natija": "result",
    "nateeja": "result", "nivesh": "invest", "girawat": "fall", "giravat": "fall",
    "badhna": "rise", "badhta": "rise", "kagaz": "paper", "jokhim": "risk", "byaj": "interest",
    "khabar": "news", "vapas": "back", "wapas": "back", "galti": "wrong", "nakli": "paper",
}  # fmt: skip
DEVANAGARI = re.compile(r"[\u0900-\u097f]+")
CLOSE = 0.74
"""How alike a word no record holds must be to the one searched in its place."""


def _terms(text: str) -> list[str]:
    return [_CANONICAL.get(w, w) for w in WORD.findall(text.lower()) if w not in STOP]


def asked(query: str) -> list[str]:
    """The words to look for: the question's own and, for Hindi or Hinglish, their English."""
    from eulerlab.assistant import hindi

    if hindi.language(query) not in (hindi.HI, hindi.HINGLISH):
        return _terms(query)
    plain = DEVANAGARI.sub(lambda m: hindi.roman(m[0]), hindi.english(query))
    words = [w for w in WORD.findall(plain.lower()) if hindi.language(w) != hindi.HINGLISH]
    return _terms(" ".join(TRADE.get(w, w) for w in words))


@dataclass(frozen=True)
class _Words:
    """What a search needs of a list of entries, worked out once."""

    counts: list[Counter[str]]
    lengths: list[int]
    average: float
    held: dict[str, list[int]]


def _count(entries: list[Entry]) -> _Words:
    counts, lengths = [], []
    held: dict[str, list[int]] = {}
    for index, e in enumerate(entries):
        found = _terms(f"{e.title} {e.title} {e.title} {e.text}")
        counts.append(Counter(found))
        lengths.append(len(found))
        for word in counts[-1]:
            held.setdefault(word, []).append(index)
    return _Words(counts, lengths, max(sum(lengths) / max(len(lengths), 1), 1), held)


_LAST: list[tuple[list[Entry], _Words]] = []
"""The index searched last, counted: 3,000 passages take half a second to count."""


def _words_of(entries: list[Entry]) -> _Words:
    if _LAST and _LAST[0][0] is entries and len(_LAST[0][1].counts) == len(entries):
        return _LAST[0][1]
    counted = _count(entries)
    if len(entries) > 500:
        _LAST[:] = [(entries, counted)]
    return counted


def _nearest(word: str, held: dict[str, list[int]]) -> str:
    """The word itself, or the held one spelled most like it: "bitakoin" is "bitcoin"."""
    if word in held or len(word) < 5 or any(c.isdigit() for c in word):
        return word
    near = [w for w in held if w[0] == word[0] and abs(len(w) - len(word)) <= 3 and w.isalpha()]
    return next(iter(difflib.get_close_matches(word, near, n=1, cutoff=CLOSE)), word)


def _snippet(text: str, wanted: set[str], size: int = 400) -> str:
    """The part of a passage that holds most of the words asked for."""
    if len(text) <= size:
        return text
    starts = [0, *(m.end() for m in re.finditer(r"\n|\. ", text[:-size]))]
    return max(
        (text[at : at + size] for at in starts),
        key=lambda part: len(wanted & set(_terms(part))),
    )


def _file(e: Entry) -> tuple[str, str]:
    return e.path, "" if e.kind != "dataset" else e.title  # grades share one file


def _joined(
    ranked: list[tuple[float, int]], near: Sequence[Sequence[int]], entries: list[Entry]
) -> list[tuple[float, int]]:
    """Ranked lists as one, each file once in each."""
    places: dict[tuple[str, str], list[tuple[int, int]]] = {}
    by_words = [index for _, index in ranked[: len(near[0])]]
    for one in (by_words, *near):
        seen: set[tuple[str, str]] = set()
        for index in one:
            key = _file(entries[index])
            if key not in seen:
                places.setdefault(key, []).append((len(seen), index))
                seen.add(key)
    total = [(sum(1 / (JOIN + p) for p, _ in at), min(at)[1]) for at in places.values()]
    return sorted(total, key=lambda t: (-t[0], t[1]))


def find(query: str, limit: int = 8, root: Path | None = None) -> list[dict[str, Any]]:
    """The records that answer a question, by its words and its meaning together."""
    from eulerlab.agents import meaning
    from eulerlab.assistant import hindi

    entries = load(root=root)
    # Hinglish is not a language the model learned: "sone" (gold) read as it stands lost the
    # gold record to others. So the English words found for it are compared too (ADR-283).
    said = [query] if hindi.language(query) == hindi.EN else [query, " ".join(asked(query))]
    near = [meaning.nearest(one, entries, root) for one in said]
    return search(query, entries, limit, [one for one in near if one])


def held(root: Path | None = None) -> bool:
    return _index_path(home(root)).exists()


def whole(
    query: str, limit: int = 3, root: Path | None = None, *, entries: list[Entry] | None = None
) -> list[Entry]:
    """The passages `find` would show, whole. With `entries`, by words alone among those."""
    among = entries if entries is not None else load(root=root)
    found = search(query, among, limit) if entries is not None else find(query, limit, root)
    by_place = {(e.path, e.title, e.offset): e for e in among}
    return [by_place[h["path"], h["title"], h["offset"]] for h in found]


JOIN = 10
"""How much a place in a list counts: 1 / (JOIN + place). Chosen on the shown questions of
`make find-eval`: 10 found all 30, 20 lost two and the usual 60 three."""


def search(
    query: str, entries: list[Entry], limit: int = 8, near: Sequence[Sequence[int]] = ()
) -> list[dict[str, Any]]:
    """Files ranked by BM25 over title (counted three times) and text, each by its best passage.

    `near` is lists of the passages nearest in meaning (`meaning.nearest`). With them, a file's
    rank is its places in every list added up, and the passage shown is the best placed one."""
    if not entries:
        return []
    words = _words_of(entries)
    wanted = [_nearest(term, words.held) for term in asked(query)]
    n = len(entries)
    scores: dict[int, float] = {}
    for term in wanted:
        among = words.held.get(term, [])
        idf = math.log(1 + (n - len(among) + 0.5) / (len(among) + 0.5))
        for index in among:
            tf = words.counts[index][term]
            size = 0.25 + 0.75 * words.lengths[index] / words.average
            scores[index] = scores.get(index, 0.0) + idf * tf * 2.2 / (tf + 1.2 * size)
    best: dict[tuple[str, str], tuple[float, int]] = {}
    for index, score in scores.items():
        key = _file(entries[index])
        best[key] = max(best.get(key, (0.0, -1)), (score, index))
    ranked = sorted(best.values(), reverse=True)
    if near:
        ranked = _joined(ranked, near, entries)
    out = []
    for score, index in ranked[:limit]:
        e = entries[index]
        out.append(
            {
                "kind": e.kind,
                "path": e.path,
                "title": e.title,
                "score": round(score, 4),
                "snippet": _snippet(e.text, set(wanted)),
                "offset": e.offset,
            }
        )
    return out
