"""Read one exchange XBRL instance into plain facts.

NSE serves four results taxonomies (Ind-AS companies, banks, NBFCs, and from
the December 2024 quarter SEBI's "Integrated Filing - Financials") plus the
shareholding pattern. They use different namespaces (``in-bse-fin``,
``in-capmkt``) but the same element names for the same line items, so this
reader keys facts on the element's local name and ignores the namespace.

What was found by reading real files (research 203), not assumed:

* A results file holds the current period only, no comparatives. The contexts
  are a three-month duration (the quarter), a year-to-date duration, and an
  instant at the period end for the balance sheet, which only the September
  and March filings carry.
* Line items without an axis sit in contexts with no ``scenario``. Contexts
  with a scenario break a line into members (segments, "other expenses 1",
  shareholder categories). Results lines read only the plain contexts;
  shareholding reads named category contexts (``InstitutionsForeign_ContextI``).
* Money is in rupees with ``decimals`` telling the rounding (-7 is crores).

Files with a DOCTYPE are refused: an exchange filing has no reason to declare
entities, and refusing them closes the entity-expansion hole in the stdlib
parser.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date

_XBRLI = "{http://www.xbrl.org/2003/instance}"


class NotXbrl(ValueError):
    """The bytes are not an XBRL instance this reader accepts."""


@dataclass(frozen=True)
class Context:
    id: str
    start: date | None
    end: date | None
    instant: date | None
    dimensional: bool

    @property
    def months(self) -> int:
        """Whole months a duration covers (3, 6, 9, 12); 0 for an instant."""
        if self.start is None or self.end is None:
            return 0
        days = (self.end - self.start).days + 1
        return round(days / 30.44)

    @property
    def as_of(self) -> date | None:
        return self.instant or self.end


@dataclass(frozen=True)
class Fact:
    name: str
    context: Context
    value: float | None
    text: str


@dataclass(frozen=True)
class Instance:
    facts: tuple[Fact, ...]

    def text(self, name: str) -> str:
        """The first non-empty text value of a dimensionless fact, or ''."""
        for fact in self.facts:
            if fact.name == name and not fact.context.dimensional and fact.text:
                return fact.text
        return ""

    def plain(self) -> list[Fact]:
        """Numeric facts in contexts with no axis."""
        return [f for f in self.facts if f.value is not None and not f.context.dimensional]

    def in_context(self, context_id: str) -> dict[str, float]:
        """Numeric facts of one named context, by element name."""
        out: dict[str, float] = {}
        for fact in self.facts:
            if fact.context.id == context_id and fact.value is not None:
                out.setdefault(fact.name, fact.value)
        return out


def _date(text: str | None) -> date | None:
    if not text:
        return None
    return date.fromisoformat(text.strip()[:10])


def _number(text: str) -> float | None:
    cleaned = text.strip().replace(",", "")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse(payload: bytes) -> Instance:
    head = payload[:4096]
    if b"<!DOCTYPE" in head or b"<!ENTITY" in payload:
        msg = "refusing an XBRL file that declares a DOCTYPE or entities"
        raise NotXbrl(msg)
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        msg = f"not XML: {exc}"
        raise NotXbrl(msg) from exc
    if root.tag != f"{_XBRLI}xbrl":
        msg = f"root element is {root.tag}, not xbrli:xbrl"
        raise NotXbrl(msg)

    contexts: dict[str, Context] = {}
    for node in root.findall(f"{_XBRLI}context"):
        period = node.find(f"{_XBRLI}period")
        if period is None:
            continue
        cid = node.get("id", "")
        contexts[cid] = Context(
            id=cid,
            start=_date(period.findtext(f"{_XBRLI}startDate")),
            end=_date(period.findtext(f"{_XBRLI}endDate")),
            instant=_date(period.findtext(f"{_XBRLI}instant")),
            dimensional=node.find(f"{_XBRLI}scenario") is not None
            or node.find(f"{_XBRLI}entity/{_XBRLI}segment") is not None,
        )

    facts: list[Fact] = []
    for node in root:
        ref = node.get("contextRef")
        if ref is None or ref not in contexts:
            continue
        name = node.tag.rsplit("}", 1)[-1]
        text = (node.text or "").strip()
        numeric = node.get("unitRef") is not None
        facts.append(Fact(name, contexts[ref], _number(text) if numeric else None, text))
    return Instance(tuple(facts))
