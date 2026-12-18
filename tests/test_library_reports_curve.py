"""The stored report's equity curve: day trades add, a portfolio book compounds (HISTORY 2026-12-18)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pytest

from eulerlab.research import full_history as fh
from eulerlab.research import library_reports as lr
from eulerlab.validation.intraday import BookDay, IntradayRun

DAYS = [date(2024, 1, d) for d in (1, 2, 3)]


@dataclass(frozen=True)
class _DayTrade:
    symbol: str
    day: date
    gross: float
    costs: float


def test_portfolio_book_compounds() -> None:
    # +10% twice on the book's own equity is +21%, not +20%.
    trades = [BookDay("x", DAYS[1], 110_000.0, 10_000.0), BookDay("x", DAYS[2], 100_000.0, 0.0)]
    run = IntradayRun(trades, [], DAYS, 1_000_000.0)
    _, equity = lr.curve(run)
    assert equity == pytest.approx([1_000_000.0, 1_100_000.0, 1_210_000.0])
    summary = fh.summarise(DAYS, equity)
    assert summary["total_return"] == pytest.approx(0.21)


def test_day_trades_still_add() -> None:
    trades = [_DayTrade("a", DAYS[1], 1_000.0, 100.0), _DayTrade("b", DAYS[2], 500.0, 0.0)]
    run = IntradayRun(trades, [], DAYS, 100_000.0)
    _, equity = lr.curve(run)
    assert equity == pytest.approx([100_000.0, 100_900.0, 101_400.0])
