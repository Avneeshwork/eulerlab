"""Point-in-time stock fields the engine does not have: fundamentals and futures open interest (ADR-222).

The formula language (`research/lang.py`) read prices, delivery, deals,
results and market-wide flows. A stock research model also needs what a
company reports and how derivatives traders are positioned in it. Each field
here is a table, sessions down and stocks across, filled only with what was
public by that session:

    earnings_yield  EPS / close              annual statements known by the session (A-107)
    book_yield      book per share / close   same
    roe             net profit / equity      same
    leverage        borrowings / equity      same
    op_assets       operating profit / total assets
    fscore          Piotroski F-score, 8 of 9 signals
    sales_growth    latest year's sales / the year before, minus 1
    fut_oi          the stock's futures open interest, from the F&O bhavcopy

**Known after the close.** Every field has `min_lag` 1: a value placed on
session t may be read from session t+1's open. Annual statements already
count only from 90 days after the year end (`fundamentals/annual.py`), and the
F&O bhavcopy is published the evening of its date (A-137). The yields divide
by the session's own close, which is why they wait for it.

**Joined on ISIN.** Each panel symbol's ISIN comes from the price panel itself
(`symbol_isins`); fundamentals are keyed by ISIN. Futures OI is keyed by the
symbol NSE printed that day, the same symbol the panel uses that day.

**Two biases from the source, not removed here** (`fundamentals/annual.py`):
values carry later restatements, and only companies fetched since August 2026
have any, so a fundamental signal can only rank survivors (S-077). Futures OI
covers 2021-07-01 to the file's last day only; elsewhere it is missing, which
the combined forecast treats as no information.

Not cached on disk: the feature store's version names the price inputs only,
so a cached table would not notice a new fundamentals file.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from eulerlab.paths import data_path

Matrix = NDArray[np.float64]

FUNDAMENTAL = ("earnings_yield", "book_yield", "roe", "leverage", "op_assets", "fscore")
"""Fields read from `strategies.daily.screener.common.facts`, the screener's own definitions."""

WHAT: dict[str, str] = {
    "earnings_yield": "EPS of the latest annual statement known / the session's close",
    "book_yield": "book value per share of the latest known statement / the session's close",
    "roe": "net profit / shareholders' equity, latest known annual statement",
    "leverage": "borrowings / shareholders' equity, latest known annual statement",
    "op_assets": "operating profit / total assets, latest known annual statement",
    "fscore": "Piotroski F-score (8 of 9 signals) from the two latest known statements",
    "sales_growth": "latest known year's sales / the year before, minus 1",
    "fut_oi": "the stock's futures open interest (all expiries), F&O bhavcopy of the session",
}
"""Each field and what it means: `lang.FIELDS` adds these with min_lag 1."""

PANEL = data_path("derived/price_panel.jsonl")
_ROW = re.compile(r'"isin": "([^"]+)".*?"s": "([^"]+)"')


def symbol_isins(path: Path = PANEL) -> dict[str, str]:
    """Each panel symbol's latest ISIN, read from the whole panel once and kept in memory."""
    return dict(_symbol_isins(str(path)))


@cache
def _symbol_isins(path: str) -> tuple[tuple[str, str], ...]:
    out: dict[str, str] = {}
    p = Path(path)
    if not p.exists():
        return ()
    with p.open(encoding="utf-8") as handle:
        for line in handle:
            m = _ROW.search(line)
            if m:
                out[m.group(2)] = m.group(1)
    return tuple(sorted(out.items()))


def _fundamentals(
    name: str,
    days: Sequence[date],
    symbols: Sequence[str],
    closes: Callable[[str], Mapping[date, float]],
    isins: Mapping[str, str],
) -> Matrix:
    from eulerlab.fundamentals import annual
    from eulerlab.strategies.daily.screener import common

    book = annual.load()
    out = np.full((len(days), len(symbols)), np.nan)
    for j, symbol in enumerate(symbols):
        isin = isins.get(symbol, "")
        years = book.get(isin)
        if not years:
            continue
        bars = closes(symbol)
        first = years[0].known_from
        for t, day in enumerate(days):
            price = bars.get(day)
            if price is None or day < first:
                continue
            if name == "sales_growth":
                known = annual.known(years, day)
                if len(known) > 1:
                    now, before = known[-1].get("sales"), known[-2].get("sales")
                    if now is not None and before:
                        out[t, j] = now / before - 1
                continue
            got = common.facts(isin, day, price)
            if got and name in got:
                out[t, j] = got[name]
    return out


FO_DAILY = data_path("derived/stock_fo_daily.jsonl")


def _fo_rows(path: Path) -> dict[date, Mapping[str, float]]:
    out: dict[date, Mapping[str, float]] = {}
    if not path.exists():
        return out
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            out[date.fromisoformat(row["d"])] = row.get("oi") or {}
    return out


def _futures_oi(days: Sequence[date], symbols: Sequence[str], path: Path) -> Matrix:
    rows = _fo_rows(path)
    out = np.full((len(days), len(symbols)), np.nan)
    col = {s: j for j, s in enumerate(symbols)}
    for t, day in enumerate(days):
        oi = rows.get(day)
        if not oi:
            continue
        for symbol, value in oi.items():
            j = col.get(symbol)
            if j is not None and value and value > 0:
                out[t, j] = float(value)
    return out


def table(
    name: str,
    days: Sequence[date],
    symbols: Sequence[str],
    panel: Mapping[str, Mapping[date, Any]],
    *,
    isins: Mapping[str, str] | None = None,
    fo_path: Path | None = None,
) -> Matrix:
    """The field's table over these sessions and symbols; NaN where nothing was known."""
    if name not in WHAT:
        msg = f"not a point-in-time stock field: {name}"
        raise KeyError(msg)
    if name == "fut_oi":
        return _futures_oi(days, symbols, fo_path or FO_DAILY)

    def closes(symbol: str) -> dict[date, float]:
        return {d: float(b.close) for d, b in panel.get(symbol, {}).items() if b.close > 0}

    return _fundamentals(name, days, symbols, closes, symbol_isins() if isins is None else isins)
