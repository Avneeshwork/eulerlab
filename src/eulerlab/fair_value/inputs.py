"""One company's figures per share, the same for the page, the nightly fit and the past-years test.

Everything is per share in today's share units: screener restates EPS for later
splits, and the prices used are adjusted the same way. Working per share also
keeps the minority's profit out: "Net Profit" includes it and EPS does not
(Grasim's is about half), so `shares` corrects by today's market value and price.
"""

from __future__ import annotations

import math
import statistics
from bisect import bisect_left
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from eulerlab.fair_value.industry import Group, Industry
from eulerlab.fundamentals import annual

ROE_YEARS = 5
CYCLE_YEARS = 10
HISTORY_YEARS = 5
THIN_MARGIN = 0.01


@dataclass(frozen=True)
class YearFigures:
    fy_end: date
    known_from: date
    eps: float
    book: float
    sales: float | None
    cash: float | None
    payout: float | None


@dataclass(frozen=True)
class Company:
    symbol: str
    industry: Industry
    price: float
    years: tuple[YearFigures, ...]
    """Oldest first; only years public on the valuation day."""
    eps: float
    """The last four quarters when held, else the last year."""
    book: float
    closes: tuple[tuple[date, float], ...] = ()
    beta: float = 1.0
    size: float = 0.0
    """Total yearly sales (a lender's equity) in Rs crore: larger companies trade at higher multiples."""

    @property
    def group(self) -> Group:
        return self.industry.group

    def roes(self) -> list[float]:
        """Yearly return on average equity, last `ROE_YEARS`."""
        out = []
        for before, now in zip(self.years, self.years[1:], strict=False):
            average = (before.book + now.book) / 2
            if average > 0 and (now.fy_end - before.fy_end).days < 400:
                out.append(now.eps / average)
        return out[-ROE_YEARS:]

    def roe(self) -> float | None:
        held = self.roes()
        return statistics.median(held) if held else None

    def growth(self, key: str, years: int, back: int = 0) -> float | None:
        """Compound yearly growth of `key` over `years`, ending `back` years ago."""
        end = len(self.years) - 1 - back
        if end - years < 0:
            return None
        first, last = getattr(self.years[end - years], key), getattr(self.years[end], key)
        if first is None or last is None or first <= 0 or last <= 0:
            return None
        return float((last / first) ** (1 / years) - 1)

    def margin(self) -> float | None:
        """Median net margin over the cycle held."""
        held = [y.eps / y.sales for y in self.years[-CYCLE_YEARS:] if y.sales and y.sales > 0]
        return statistics.median(held) if len(held) >= 3 else None

    def cycle_eps(self) -> float | None:
        """Profit at the cycle's median margin on the latest sales."""
        margin = self.margin()
        sales = self.years[-1].sales if self.years else None
        return margin * sales if margin is not None and sales else None

    def barely_earns(self) -> bool:
        """A loss, or a profit under 1% of sales: a multiple of it would mean nothing."""
        sales = self.years[-1].sales if self.years else None
        return self.eps <= 0 or (sales is not None and self.eps < THIN_MARGIN * sales)

    def payout(self) -> float:
        held = [y.payout for y in self.years[-ROE_YEARS:] if y.payout is not None]
        return min(1.0, max(0.0, statistics.median(held) / 100)) if held else 0.2


def shares_correction(
    net_profit: float | None, eps: float | None, market_cap: float | None, price: float | None
) -> float:
    """Net profit / EPS over the real share count: 1 with no minority, about 2 for Grasim."""
    if not net_profit or not eps or not market_cap or not price or net_profit / eps <= 0:
        return 1.0
    ratio = (net_profit / eps) / (market_cap / 1e7 / price)
    # Under 1 the share count changed since; a wild ratio is a bad EPS, not a minority.
    return ratio if 1.0 < ratio < 4.0 else 1.0


def year_figures(
    rows: Sequence[tuple[date, date, Mapping[str, float]]], correction: float = 1.0
) -> tuple[YearFigures, ...]:
    """Per-share years from (year end, known from, values in Rs crore)."""
    out = []
    for fy_end, known_from, v in sorted(rows, key=lambda r: r[0]):
        eps, profit = v.get("eps"), v.get("net_profit")
        equity = v.get("equity_capital", 0.0) + v.get("reserves", 0.0)
        if not eps or not profit or profit / eps <= 0:
            continue
        shares = profit / eps / correction
        sales, cash = v.get("sales"), v.get("cfo")
        out.append(
            YearFigures(
                fy_end, known_from, eps, equity / shares,
                sales / shares if sales is not None else None,
                cash / shares if cash is not None else None,
                v.get("payout"),
            )
        )  # fmt: skip
    return tuple(out)


def from_annual(years: Sequence[annual.Year], correction: float = 1.0) -> tuple[YearFigures, ...]:
    return year_figures([(y.fy_end, y.known_from, y.values) for y in years], correction)


def past_multiples(company: Company, key: str) -> list[float]:
    """The median price over `key` ("eps" or "book") in each year after a result was public."""
    days = [d for d, _ in company.closes]
    out = []
    years = company.years[-HISTORY_YEARS - 1 :]
    for at, year in enumerate(years):
        base = getattr(year, key)
        until = years[at + 1].known_from if at + 1 < len(years) else date.max
        held = [
            c for _, c in company.closes[bisect_left(days, year.known_from) : bisect_left(days, until)]
        ]  # fmt: skip
        if base > 0 and held:
            out.append(statistics.median(held) / base)
    return [m for m in out if math.isfinite(m) and m > 0]
