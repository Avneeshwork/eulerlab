"""The Library page's strategies, ranked by whatever the question asks for (ADR-260).

    asked(question) ─► which figure, and which end of it
    rows()          ─► the strategies the page shows, with their stored figures
    ranked()        ─► the ones that can be compared on that figure, best (or worst) first

"Which strategy has the best annual return" was answered "not held": the model's tools list
no annual return, and the page works it out as it is shown. Both read it from here now.
Nothing is run and nothing is counted as a trial: these are figures already stored.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

LEAST_YEARS = 3.0
"""A shorter test says little about a year's return, so it is not ranked on one."""


@dataclass(frozen=True)
class Row:
    id: str
    title: str
    sharpe: float
    """At fills an order could get, where that was measured (ADR-205), as the page leads with."""
    beats: bool
    annual: float | None
    fall: float | None
    """The worst fall from a high, as a positive share."""
    wins: float | None
    trades: int | None
    start: date | None
    end: date | None
    nifty: float | None
    """What Nifty made in all over the same days."""
    repriced: bool
    """Its stored return is at the official open or close, and its Sharpe was measured again
    at prices an order could get. So the two are not about the same trades."""
    costed: bool
    market: str = ""
    kind: str = ""
    run: str = ""
    """The stored run its figures come from."""

    @property
    def years(self) -> float:
        return (self.end - self.start).days / 365.25 if self.start and self.end else 0.0

    @property
    def comparable(self) -> bool:
        """Its return is after costs, at real prices, and it never lost all its money."""
        return self.costed and not self.repriced and (self.fall is None or self.fall < 1)


@dataclass(frozen=True)
class Measure:
    name: str
    field: str
    high: bool
    """Whether more of it is better."""
    long: bool = False
    """Whether it needs a test of `LEAST_YEARS` at prices an order could get."""
    means: str = ""


MEASURES = {
    "annual_return": Measure("annual return", "annual", True, True),
    "worst_fall": Measure("fall", "fall", False, True),
    "win_rate": Measure("win rate", "wins", True),
    "trades": Measure("trades", "trades", True),
    "sharpe": Measure("Sharpe", "sharpe", True, means=" (return for the risk taken)"),
}

_BEST = r"best|top|strongest|safest|better"
_WORST = r"worst|weakest|poorest|riskiest"
_MOST = r"most|highest|high|biggest|largest|greatest|maximum|max"
_LEAST = r"least|lowest|low|smallest|minimum|min|fewest"
_RISK = r"risk[- ]adjusted|sharpe"
_FALL = r"draw ?downs?|falls?|safest|riskiest|risk|risky"
_RETURN = (
    r"annual\w*|yearly|cagr|returns?|profit\w*|money|earn\w*|gains?|gained|per year|a year"
    r"|los(?:s|ses|t|e|es)"
)
_WINS = r"win(?:s|ning|ners?)?|won|hit rate"
_ABOUT = re.compile(r"\bstrateg(?:y|ies)\b|\bcagr\b|\b(?:annual|yearly) returns?\b")
_NOT = re.compile(
    r"\b(?:paper|live|books?|portfolio|deploy\w*|running|stocks?|sectors?|today|yesterday|week"
    r"|month|luck|options?|crypto|intraday|us|nifty|sensex|index|funds?)\b"
)
"""Another list, a shorter time, or only some of the strategies: not this table as it stands."""
_PLAIN = (
    r"which|what|whats|what's|is|are|was|has|have|had|having|with|the|my|our|of|in|by|on|to|a|an"
    r"|and|me|show|tell|give|gives|gave|list|name|did|does|do|made|make|makes|got|get|gets|so far"
    r"|ever|all|over|time|after|costs?|back ?test(?:ed|s)?|tested|rank(?:ed)?|\d{1,2}|library|ones?"
    r"|that|it|its|please|uh|um|rate|ratio|perform\w*|trading|strateg(?:y|ies)|till|until|now"
    r"|two|three|five|ten|number"
)


def plain(text: str) -> bool:
    """Whether the question is the ranking and no more: "best in 2024" is not."""
    known = "|".join((_PLAIN, _BEST, _WORST, _MOST, _LEAST, _RISK, _FALL, _RETURN))
    known += rf"|{_WINS}|hit|trades?|traded|often|frequently"
    return not re.sub(rf"\b(?:{known})\b|[^\w\s]", " ", text).strip()


def _has(words: str, text: str) -> bool:
    return re.search(rf"\b(?:{words})\b", text) is not None


def asked(text: str) -> tuple[str, bool] | None:
    """The figure a ranking question is about and whether it wants the worst end, or None."""
    if not _ABOUT.search(text) or _NOT.search(text):
        return None
    if not _has("|".join((_BEST, _WORST, _MOST, _LEAST)), text):
        return None
    least, worst = _has(_LEAST, text), _has(_WORST, text)
    if _has(_RISK, text):
        return "sharpe", worst or least
    if _has(_WINS, text):
        return "win_rate", worst or least
    if _has(_FALL, text):
        big = worst or _has(_MOST, text)
        return "worst_fall", big and not least
    if _has(_RETURN, text):
        lost = _has(r"los(?:s|ses|t|e|es)", text)
        return "annual_return", worst or least or lost
    if _has(r"trades?|traded", text):
        return "trades", worst or least
    return "sharpe", worst or least


def rows() -> tuple[float, list[Row]]:
    """The luck bar, and each backtested strategy the Library page shows."""
    from eulerlab.api import server

    found = server.fleet()
    return float(found["bar"]), [
        _row(s)
        for s in found["strategies"]
        if s["table"]["verdict"] != "not_run"
        # What the page puts away (`isAway` in web/lib/strategyDesk.ts) is not counted.
        and not s.get("archived")
        and (s.get("kind") == "builder" or s["table"]["period"][0])
        and str(s.get("gate_verdict") or "").upper() != "KILL"
    ]


def _row(item: dict[str, Any]) -> Row:
    table, result = item["table"], item.get("result") or {}
    real = item.get("realistic") or {}
    start, end = table["period"]
    fall = result.get("max_drawdown")
    return Row(
        id=str(item["id"]),
        title=re.sub(r"^H-[0-9]+ · ", "", str(item["title"])).rstrip(".;"),
        sharpe=float(real.get("sharpe", item.get("sharpe")) or 0),
        beats=table["verdict"] == "beats_bar",
        annual=table.get("annual_return"),
        fall=abs(float(fall)) if fall is not None else None,
        wins=table.get("win_rate"),
        trades=table.get("trades"),
        start=date.fromisoformat(start) if start else None,
        end=date.fromisoformat(end) if end else None,
        nifty=table.get("nifty_return"),
        repriced=real.get("basis", "gated") != "gated",
        costed=result.get("cost_mode", "realistic") == "realistic",
        market=str(item.get("asset_class") or ""),
        kind=str(item.get("kind") or ""),
        run=str(result.get("configuration") or ""),
    )


def why_not(row: Row) -> str | None:
    """Why its yearly return is not ranked with the others, or None when it is."""
    if row.repriced:
        return "stored at the official open or close, which an order does not get"
    if not row.costed:
        return "before costs"
    if row.fall is not None and row.fall >= 1:
        return "lost all its money at one point"
    if row.years < LEAST_YEARS:
        return f"tested for under {LEAST_YEARS:.0f} years"
    return None


def ranked(by: str, worst: bool = False) -> tuple[float, list[Row], list[Row]]:
    """The bar, the rows from the asked end, and those left out as not comparable."""
    measure = MEASURES[by]
    bar, every = rows()
    fair = [
        r
        for r in every
        if getattr(r, measure.field) is not None and (not measure.long or why_not(r) is None)
    ]
    fair.sort(key=lambda r: getattr(r, measure.field), reverse=measure.high != worst)
    return bar, fair, [r for r in every if r not in fair]


def figures(row: Row, *, brief: bool = False) -> str:
    """One strategy's stored figures in a line; `brief` for the ones after the first."""
    money = [
        f"{row.annual:.1%} a year after costs" if row.annual is not None else "",
        f"worst fall {row.fall:.0%}" if row.fall is not None else "",
    ]
    said = [
        *(money if row.comparable else []),
        f"Sharpe {row.sharpe:.2f}",
    ]
    said += (
        []
        if brief
        else [
            f"{row.wins:.0%} of trades won" if row.wins is not None else "",
            f"{row.trades:,} trades" if row.trades is not None else "",
            f"tested {row.start:%B %Y} to {row.end:%B %Y}" if row.start and row.end else "",
        ]
    )
    return ", ".join(x for x in said if x)


_ENDS = {"worst_fall": ("smallest", "largest"), "trades": ("most", "fewest")}


def answer(by: str, worst: bool = False, show: int = 3) -> str:
    """Which strategy is at that end, the next ones, and what the figure does not say."""
    bar, fair, left = ranked(by, worst)
    if not fair:
        return ""
    measure, first = MEASURES[by], fair[0]
    end = _ENDS.get(by, ("best", "worst"))[worst]
    lines = [
        f"{first.title} has the {end} {measure.name}{measure.means} of the {len(fair)} backtested strategies "
        f"compared: {figures(first)}."
    ]
    if by == "annual_return" and first.nifty is not None and first.years > 0:
        same = (1 + first.nifty) ** (1 / first.years) - 1
        lines.append(f"Nifty made {same:.1%} a year over the same time.")
    named = by not in ("win_rate", "trades")
    lines += [
        f"{i}. {r.title}: {figures(r, brief=named)}" for i, r in enumerate(fair[1:show], start=2)
    ]
    if not worst:
        word = "beats" if first.beats else "does not beat"
        tail = "" if first.beats else ", so its result could still be luck"
        lines.append(f"The first one {word} the luck bar, a Sharpe of {bar:.2f}{tail}.")
    lines += _left_out(measure, worst, first, left)
    return "\n".join(lines)


def _left_out(measure: Measure, worst: bool, first: Row, left: list[Row]) -> list[str]:
    """What the page shows higher and why it is not the answer, then how many more there are."""
    if not measure.long or not left:
        return []
    lines = []
    flattered = [r for r in left if r.repriced and (r.annual or 0) > (first.annual or 0)]
    if measure.field == "annual" and not worst and flattered:
        top = max(flattered, key=lambda r: r.annual or 0)
        lines.append(
            f"The Library page shows {top.annual:.1%} for {top.title}, but that is at the "
            f"official open or close. At prices an order could get, its Sharpe is {top.sharpe:.2f}."
        )
    lines.append(
        f"{len(left)} are left out: tested for under {LEAST_YEARS:.0f} years, stored at prices "
        "an order could not get, or once down by all their money."
    )
    return lines
