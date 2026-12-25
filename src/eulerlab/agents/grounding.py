"""Is every number and name in a model's answer in what it was given? Checked by code (ADR-088).

A model that checks its own answer without outside evidence does not get
more accurate (Huang et al. 2023, research 126). So the check here reads the
evidence, not the model: the tool results the knowledge agent received, or the
brief the market brief's commentary was written under.

What is checked, in the answer outside its "Sources:" part:

- **numbers** — any with a decimal point, a thousands comma or a percent sign,
  and any whole number of two digits or more. A number counts as supported
  when the evidence holds the same value, or a value that rounds to it at the
  answer's precision, or the same share written as a fraction (12% for 0.12).
- **ids and paths** — `H-0001`, `ADR-084`, `T-4170`, `A-066`, `S-041`, and
  file paths ending .md, .yaml, .py or .json.

A loss is held as -42.96 and said as "lost 42.96%": a figure without its minus counts only
beside a word for a loss (ADR-267).

Single digits are not checked: list numbers and "two of three" would make
every answer fail, and a wrong single digit is the case this misses.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from dataclasses import dataclass, field

NUMBER = re.compile(r"(?<![\w.\-/])-?\d(?:,?\d)*(?:\.\d+)?%?(?![\w])")
MINUS = re.compile(r"(?<![\w%])[\u2011\u2012\u2013\u2212](?=[\u20b9$]?\d)")
"""The dashes models write for a minus. Between two numbers a dash is a range."""
INDEX_NAME = re.compile(
    r"\b(nifty|midcap|smallcap|largemidcap|microcap|next|bse|nse) (?:30|50|100|150|200|250|400|500)\b"
    r"(?![,.%]\d)",
    re.IGNORECASE,
)
"""The 50 in "Nifty 50" is a name. It was called a made-up figure (ADR-267)."""
_MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
DAY = re.compile(
    rf"\b(?:(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? {_MONTH}|{_MONTH} (\d{{1,2}})(?:st|nd|rd|th)?)\b"
    r"(?:,? (\d{4})\b)?",
    re.IGNORECASE,
)
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
LOSS = re.compile(
    r"\b(?:los(?:s|ses|t|e|es|ing)|down|f[ae]ll\w*|dropp?\w*|declin\w*|worst|negative|minus|below"
    r"|sold|sell\w*|outflows?|slip\w*|slump\w*|crash\w*|shed|gir\w*|nuks?aa?n|ghaa?t\w+|nee?che|bech\w*|bik\w*|nikal\w*|doob\w*)\b"
    # No word edges in Hindi: Python does not count its vowel signs as letters.
    r"|गिर|नुकसान|नुक़सान|घाट|माइनस|नीचे|बेच|बिक|निकाल|डूब|लुढ़क|खोय|खोए",
    re.IGNORECASE,
)
NEAR = 80
"""Characters either side of a figure in which the word for a loss must stand."""
IDENT = re.compile(r"\b(?:H|ADR|T|A|S)-\d{3,4}\b")
PATH = re.compile(r"\b[\w\-./]+\.(?:md|yaml|py|json)\b")
SOURCES = re.compile(r"^\s*sources(?:\s*\([^)]*\))?\s*:", re.IGNORECASE | re.MULTILINE)


@dataclass(frozen=True)
class Grounding:
    checked: int
    unsupported: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.unsupported


def body_of(answer: str) -> str:
    """The answer without its Sources part, which only names where it looked."""
    found = SOURCES.search(answer)
    return answer[: found.start()] if found else answer


def _value(token: str) -> tuple[float, int, bool] | None:
    raw = token.replace(",", "")
    percent = raw.endswith("%")
    raw = raw.rstrip("%")
    try:
        value = float(raw)
    except ValueError:
        return None
    decimals = len(raw.split(".", 1)[1]) if "." in raw else 0
    return value, decimals, percent


def _worth_checking(token: str) -> bool:
    if any(c in token for c in ".,%"):
        return True
    digits = token.lstrip("-")
    return len(digits) >= 2


def _supported(token: str, evidence_values: list[float], *, loss: bool = False) -> bool:
    parsed = _value(token)
    if parsed is None:
        return True
    value, decimals, percent = parsed
    if loss and value > 0 and _supported(f"-{token}", evidence_values):
        return True
    candidates = [(value, decimals)] + ([(value / 100, decimals + 2)] if percent else [])
    for seen in evidence_values:
        for want, places in candidates:
            if round(seen, places) == round(want, places):
                return True
    return False


def without_held_days(text: str, pool: str) -> str:
    """The text less each date the evidence holds as 2020-03-23, however it is written."""

    def held(found: re.Match[str]) -> str:
        day, month = found[1] or found[4], (found[2] or found[3]).lower()
        iso = f"{_MONTHS.index(month) + 1:02d}-{int(day):02d}"
        year = found[5] or r"\d{4}"
        return " " if re.search(rf"\b{year}-{iso}\b", pool) else found[0]

    return DAY.sub(held, text)


_SCALE = re.compile(
    r"\s?(?:(lakhs?|lacs?|लाख)|(crores?|cr\b|करोड़)|(thousand|hazaa?r|हज़ार|हज़ार|हजार))",
    re.IGNORECASE,
)
_SCALES = (1e5, 1e7, 1e3)
_HINDI_MONTHS = tuple(
    zip(
        ("जनवरी", "फरवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"),
        _MONTHS,
        strict=True,
    )
)  # fmt: skip


def _in_english(text: str) -> str:
    """Hindi month names in English, so that a date is read as one."""
    text = text.replace("फ़रवरी", "फरवरी").replace("म्बर", "ंबर")
    for hindi, english in _HINDI_MONTHS:
        text = text.replace(hindi, english)
    return text


def _scaled(value: str, scale: re.Match[str], seen: list[float]) -> bool:
    """Whether "7.6 lakh" is the evidence's 760,664."""
    size = next(s for s, said in zip(_SCALES, scale.groups(), strict=True) if said)
    return _supported(value, [v / size for v in seen if abs(v) >= size / 10])


def check(answer: str, evidence: Iterable[str], question: str = "") -> Grounding:
    text = _in_english(MINUS.sub("-", body_of(answer)))
    pool = "\n".join([*evidence, question])
    # A dash in the evidence may be a minus or only a dash, so both readings count.
    pool = f"{pool}\n{signed}" if (signed := MINUS.sub("-", pool)) != pool else pool
    pool_lower = pool.lower()
    values = [p[0] for p in (_value(t) for t in NUMBER.findall(pool)) if p is not None]
    unsupported: list[str] = []
    checked = 0
    names = [*IDENT.findall(text), *PATH.findall(text)]
    bare = IDENT.sub(" ", PATH.sub(" ", text))
    bare = without_held_days(INDEX_NAME.sub(r"\1", bare), pool)
    for found in NUMBER.finditer(bare):
        token = found[0]
        if not _worth_checking(token):
            continue
        checked += 1
        around = bare[max(0, found.start() - NEAR) : found.end() + NEAR]
        loss = LOSS.search(around) is not None
        held = token in pool or _supported(token, values, loss=loss)
        if not held and (scale := _SCALE.match(bare, found.end())):
            held = _scaled(token, scale, values) or (loss and _scaled(f"-{token}", scale, values))
        if not held and token not in unsupported:
            unsupported.append(token)
    for token in names:
        checked += 1
        if token.lower() not in pool_lower and token not in unsupported:
            unsupported.append(token)
    return Grounding(checked, unsupported)


def prompt_version(*parts: str) -> str:
    """A short fingerprint of the instructions a model ran under, kept with each output."""
    return hashlib.sha256("\n\x00".join(parts).encode()).hexdigest()[:12]
