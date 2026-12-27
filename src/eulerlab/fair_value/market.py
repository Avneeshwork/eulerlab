"""What the market pays for companies like this one: `make fair-value-market` (ADR-293).

A regression over the most valuable traded NSE companies: the log of the
multiple on growth, return on equity, its steadiness, margin, payout, size and
industry. The industry part is shrunk, so an industry of two companies leans on
the whole market. A company is then priced at the multiple its own figures earn,
not at a raw industry median. The fit, each company's industry and its beta are
kept in one file, so a page values a company without reading 2,000 others.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel

from eulerlab.fair_value import industry, inputs, models
from eulerlab.fair_value.inputs import Company
from eulerlab.paths import data_path

OUT = data_path("derived/fair_value_market.json")
UNIVERSE = 600
MIN_TURNOVER = 1e7
"""Rs a day over six months: below it a close says little about what a share is worth."""
MIN_FIT = 40
BETA_MONTHS, MIN_BETA_MONTHS = 60, 24
OWN_BETA = 0.35
"""The company's own weight against its industry's median beta."""
RIDGE, INDUSTRY_RIDGE = 2.0, 4.0
CLOSE = 2.0
"""Three estimates whose highest is under twice the lowest earn "medium" confidence."""
KINDS = ("profit", "book", "sales")
NORM_YEARS = 5
NORM_TOP = 250
"""The largest companies: mid-sized ones trade far above any model and would lift every norm."""
NORM_PULL = 10
"""An industry of ten companies counts half its own norm and half the market's."""
REBUILD_DAYS = 14
FIRST_NORM = 2016
"""Prices start in 2015; a year of them is needed for turnover and betas."""

Array = NDArray[np.float64]


class Fit(BaseModel):
    names: list[str]
    mean: list[float]
    spread: list[float]
    weights: list[float]
    level: float
    industries: dict[str, float]
    error: float
    """Standard deviation of the log multiple left unexplained."""
    companies: int


class Row(BaseModel):
    price: float
    fair: float
    low: float
    high: float
    confidence: str
    models: dict[str, float]


class Market(BaseModel):
    as_of: str
    built: str = ""
    fits: dict[str, Fit] = {}
    industries: dict[str, tuple[str, str]] = {}
    """symbol -> (industry, where the label came from)."""
    betas: dict[str, float] = {}
    norms: dict[str, float] = {}
    """Industry -> the usual ratio of its model's value to the price; "" is the whole market."""
    bond_yield: float = 0.0
    values: dict[str, Row] = {}
    """symbol -> its fair value, for every company of the universe: the chat reads these."""
    typical_gap: float | None = None
    """Fair value over price less one, for the middle company of the universe."""


@dataclass(frozen=True)
class Listed:
    """One company's raw record before it is cut to a valuation day."""

    symbol: str
    name: str
    industry: industry.Industry
    years: tuple[inputs.YearFigures, ...]
    totals: Mapping[int, float]
    """Year -> total sales, or equity where no sales are reported (Rs crore)."""
    closes: tuple[tuple[date, float], ...]
    """Month-end closes in today's share units."""
    turnover: Mapping[str, float]
    """"YYYY-MM" -> average rupees traded a day."""


def features(company: Company, kind: str) -> dict[str, float] | None:
    """What should move the multiple, or None where this kind of multiple does not apply."""
    base = {"profit": company.eps, "book": company.book}.get(
        kind, (company.years[-1].sales or 0.0) if company.years else 0.0
    )
    if base <= 0 or (kind != "sales" and (kind == "book") != models.uses_book(company)):
        return None
    roe, held = company.roe(), company.roes()
    if roe is None and kind != "sales":
        return None
    growth = company.growth("sales", 5) or company.growth("sales", 3) or company.growth("book", 3)
    margin, cycle = company.margin(), company.cycle_eps()
    out = {
        "growth": min(0.40, max(-0.10, growth if growth is not None else 0.10)),
        "size": math.log(max(1.0, company.size)),
        "margin": min(0.5, max(-0.2, margin or 0.0)),
        "payout": company.payout(),
    }
    if kind == "sales":
        return out
    out["return"] = math.log(min(0.80, max(0.02, roe or 0.0)))
    out["unsteady"] = min(0.30, statistics.pstdev(held)) if len(held) > 2 else 0.05
    if kind == "book":
        now = company.eps / company.book
        out["return now"] = math.log(min(0.80, max(0.01, now)))
    else:
        # Profit well under the cycle's: the market looks through it, so the multiple is high.
        out["against cycle"] = (
            min(1.5, max(-1.5, math.log(company.eps / cycle))) if cycle and cycle > 0 else 0.0
        )
    return out


def _base(company: Company, kind: str) -> float:
    if kind == "sales":
        return company.years[-1].sales or 0.0
    return company.eps if kind == "profit" else company.book


def fit(companies: Sequence[Company], kind: str) -> Fit | None:
    rows = [
        (c, f, math.log(c.price / _base(c, kind)))
        for c in companies
        if (f := features(c, kind)) is not None and c.price > 0
    ]
    if len(rows) < MIN_FIT:
        return None
    logs = np.array([y for *_, y in rows])
    low, high = np.quantile(logs, [0.01, 0.99])
    rows = [r for r in rows if low <= r[2] <= high]
    names = list(rows[0][1])
    x: Array = np.array([[f[n] for n in names] for _, f, _ in rows])
    y: Array = np.array([r[2] for r in rows])
    mean, spread = x.mean(axis=0), x.std(axis=0)
    spread = np.where(spread > 1e-9, spread, 1.0)
    kinds = sorted({c.industry.name for c, *_ in rows})
    dummies: Array = np.array([[float(c.industry.name == k) for k in kinds] for c, *_ in rows])
    design = np.column_stack([np.ones(len(rows)), (x - mean) / spread, dummies])
    ridge = np.diag([0.0] + [RIDGE] * len(names) + [INDUSTRY_RIDGE] * len(kinds))
    # Larger companies count for more: their figures are steadier and they are what is looked up.
    root: Array = np.sqrt([max(1.0, c.size) for c, *_ in rows])
    pull = design.T * np.minimum(root / np.median(root), 4.0)
    beta = np.linalg.solve(pull @ design + ridge, pull @ y)
    left = y - design @ beta
    return Fit(
        names=names,
        mean=[float(v) for v in mean],
        spread=[float(v) for v in spread],
        weights=[float(v) for v in beta[1 : 1 + len(names)]],
        level=float(beta[0]),
        industries={k: float(v) for k, v in zip(kinds, beta[1 + len(names) :], strict=True)},
        error=float(left.std()),
        companies=len(rows),
    )


def by_similar(company: Company, fits: Mapping[str, Fit], kind: str) -> float | None:
    """The price at the multiple the market pays for these figures."""
    held, got = fits.get(kind), features(company, kind)
    if held is None or got is None:
        return None
    log = held.level + held.industries.get(company.industry.name, 0.0)
    for name, mean, spread, weight in zip(
        held.names, held.mean, held.spread, held.weights, strict=True
    ):
        log += weight * (got[name] - mean) / spread
    return math.exp(log) * _base(company, kind)


# --- building it ---------------------------------------------------------------------------


def betas(listed: Sequence[Listed], day: date) -> dict[str, float]:
    """Five years of monthly moves against the 300 most traded, pulled to the industry's median."""
    since = day - timedelta(days=31 * BETA_MONTHS)
    moves: dict[str, dict[str, float]] = {}
    for one in listed:
        cut = [(d, c) for d, c in one.closes if since <= d <= day and c > 0]
        moves[one.symbol] = {
            d.isoformat()[:7]: min(0.6, max(-0.6, math.log(b / a)))
            for (_, a), (d, b) in pairwise(cut)
        }
    ranked = sorted(listed, key=lambda one: -traded(one, day))[:300]
    by_month: dict[str, list[float]] = {}
    for one in ranked:
        for month, move in moves[one.symbol].items():
            by_month.setdefault(month, []).append(move)
    market = {m: statistics.fmean(v) for m, v in by_month.items() if len(v) >= min(50, len(ranked))}
    own: dict[str, float] = {}
    for one in listed:
        pairs = [(v, market[m]) for m, v in moves[one.symbol].items() if m in market]
        if len(pairs) >= MIN_BETA_MONTHS:
            stock, index = (np.array(side) for side in zip(*pairs, strict=True))
            if index.var() > 0:
                own[one.symbol] = float(np.cov(stock, index)[0, 1] / index.var(ddof=1))
    groups: dict[str, list[float]] = {}
    for one in listed:
        if one.symbol in own:
            groups.setdefault(one.industry.name, []).append(own[one.symbol])
    middle = {k: statistics.median(v) if len(v) >= 5 else 1.0 for k, v in groups.items()}
    out = {}
    for one in listed:
        usual = middle.get(one.industry.name, 1.0)
        out[one.symbol] = OWN_BETA * own.get(one.symbol, usual) + (1 - OWN_BETA) * usual
    return out


def traded(one: Listed, day: date) -> float:
    """Average rupees a day over the six months to `day`."""
    months = [(day.replace(day=1) - timedelta(days=28 * k)).isoformat()[:7] for k in range(6)]
    held = [one.turnover[m] for m in set(months) if m in one.turnover]
    return statistics.fmean(held) if held else 0.0


def at(one: Listed, day: date, beta: float = 1.0) -> Company | None:
    """The company as it stood on `day`: only results public by then and closes to then."""
    years = tuple(y for y in one.years if y.known_from <= day)
    closes = tuple((d, c) for d, c in one.closes if d <= day)
    if not years or not closes or (day - closes[-1][0]).days > 40:
        return None
    if (day - years[-1].fy_end).days > 600 or years[-1].book <= 0:
        return None
    return Company(
        symbol=one.symbol,
        industry=one.industry,
        price=closes[-1][1],
        years=years,
        eps=years[-1].eps,
        book=years[-1].book,
        closes=closes,
        beta=beta,
        size=one.totals.get(years[-1].fy_end.year, 0.0),
    )


def universe(listed: Sequence[Listed], day: date, top: int = UNIVERSE) -> list[Company]:
    """The most valuable companies that traded enough, as of `day`."""
    beta = betas(listed, day)
    found = []
    for one in listed:
        company = at(one, day, beta[one.symbol])
        if company is not None and traded(one, day) >= MIN_TURNOVER and company.size > 0:
            # Size is a total and book is per share: their ratio gives the share count.
            last = company.years[-1]
            per_share = last.sales or last.book
            if per_share > 0:
                found.append((company.price * company.size / per_share, company))
    found.sort(key=lambda pair: (-pair[0], pair[1].symbol))
    return [company for _, company in found[:top]]


def fits_for(companies: Sequence[Company]) -> dict[str, Fit]:
    return {kind: got for kind in KINDS if (got := fit(companies, kind)) is not None}


def norms(listed: Sequence[Listed], day: date, bond_yield: float) -> dict[str, float]:
    """What each industry's model usually says over the price, over the five Augusts before `day`.

    At a textbook cost of equity the models value the market at about half its
    price in every year since 2017. A gap that never closes is the model's, not
    the market's, so each value is read against its industry's usual gap.
    """
    yearly: dict[str, list[float]] = {}
    counts: dict[str, list[int]] = {}
    for year in range(day.year - NORM_YEARS, day.year + 1):
        when = date(year, 8, 31)
        if year < FIRST_NORM or when >= day - timedelta(days=60):
            continue
        ratios: dict[str, list[float]] = {}
        for company in universe(listed, when, NORM_TOP):
            value = models.by_industry(company, models.cost_of_equity(bond_yield, company.beta))
            if value is not None:
                ratios.setdefault(company.industry.name, []).append(math.log(value / company.price))
        everyone = [r for held in ratios.values() for r in held]
        if not everyone:
            continue
        yearly.setdefault("", []).append(statistics.median(everyone))
        for name, held in ratios.items():
            yearly.setdefault(name, []).append(statistics.median(held))
            counts.setdefault(name, []).append(len(held))
    if "" not in yearly:
        return {}
    whole = statistics.fmean(yearly[""])
    out = {"": math.exp(whole)}
    for name, logs in yearly.items():
        if name:
            share = statistics.fmean(counts[name]) / (statistics.fmean(counts[name]) + NORM_PULL)
            out[name] = math.exp(share * statistics.fmean(logs) + (1 - share) * whole)
    return out


def load_listed() -> list[Listed]:
    """Every company with annual figures and a price, from the held tables."""
    from eulerlab.backtest.vector import build_adjusted_index
    from eulerlab.features import company as digest
    from eulerlab.features.panel import read_panel
    from eulerlab.fundamentals import annual, sectors

    rows = read_panel()
    adjusted = build_adjusted_index(rows)
    closes: dict[str, dict[str, tuple[date, float]]] = {}
    turnover: dict[str, dict[str, list[float]]] = {}
    for row in rows:
        month = row.day.isoformat()[:7]
        close = adjusted.get(row.symbol, {}).get(row.day, row.close)
        held = closes.setdefault(row.isin, {}).get(month)
        if held is None or row.day >= held[0]:
            closes[row.isin][month] = (row.day, close)
        turnover.setdefault(row.isin, {}).setdefault(month, []).append(row.turnover)
    return assemble(
        annual.load(),
        {i: tuple(sorted(m.values())) for i, m in closes.items()},
        {i: {m: statistics.fmean(v) for m, v in months.items()} for i, months in turnover.items()},
        digest.load_digest(),
        {isin: (t.broad, t.sector, t.industry, t.basic) for isin, t in sectors.load().items()},
        nse_industries(),
        _names(),
    )


def assemble(
    years: Mapping[str, Sequence[Any]],
    closes: Mapping[str, tuple[tuple[date, float], ...]],
    turnover: Mapping[str, Mapping[str, float]],
    companies: Mapping[str, Any],
    tags: Mapping[str, Sequence[str]],
    nse: Mapping[str, str],
    names: Mapping[str, str],
) -> list[Listed]:
    out = []
    for isin in sorted(set(years) & set(closes)):
        rows = years[isin]
        symbol = rows[-1].symbol
        held = companies.get(symbol)
        labels = [*(tags.get(isin) or ())]
        if held is not None:
            labels = [held.sector, held.industry, *labels]
        last = rows[-1].values
        correction = inputs.shares_correction(
            last.get("net_profit"), last.get("eps"),
            held.market_cap if held else None, held.price if held else None,
        )  # fmt: skip
        out.append(
            Listed(
                symbol=symbol,
                name=names.get(symbol, ""),
                industry=industry.resolve(names.get(symbol, ""), labels, nse.get(symbol, "")),
                years=inputs.from_annual(rows, correction),
                totals={
                    y.fy_end.year: y.values.get("sales")
                    or y.values.get("equity_capital", 0.0) + y.values.get("reserves", 0.0)
                    for y in rows
                },
                closes=closes[isin],
                turnover=turnover.get(isin, {}),
            )
        )
    return out


def nse_industries() -> dict[str, str]:
    """Symbol -> industry from the newest landed Nifty 500 list; empty before the first one."""
    from eulerlab.ingest import landing_reader, nse_reports

    files = landing_reader.available("nse_reports", "nifty500_list/*/*/*_raw.csv")
    return nse_reports.industries(landing_reader.read(max(files))) if files else {}


def _names() -> dict[str, str]:
    path = data_path("derived/nse_names.json")
    if not path.exists():
        return {}
    return {str(k): str(v) for k, v in json.loads(path.read_text(encoding="utf-8")).items()}


def bond_yield() -> tuple[float, str]:
    """India's 10-year yield and its day, from the held macro snapshots."""
    from eulerlab.fair_value import factors

    held = factors.current_risk_free()
    # ASSUMPTION: A-263 — 7% when no yield is held (it was 7.27% on 2026-12-26).
    return (float(held["rate"]), str(held["as_of"])[:10]) if held else (0.07, "")


def build(listed: Sequence[Listed], day: date, rate: float) -> Market:
    """The fits, industries, betas and usual gaps for `day`, at a bond yield of `rate`."""
    traded_all = universe(listed, day, len(listed))
    market = Market(
        as_of=max((c.closes[-1][0] for c in traded_all), default=day).isoformat(),
        built=datetime.now(UTC).isoformat(timespec="seconds"),
        # Every traded company, not the largest only: a list cut by value holds a small
        # company only if it is dear, and that taught the fit that size lowers a multiple.
        fits=fits_for(traded_all),
        industries={o.symbol: (o.industry.name, o.industry.source) for o in listed},
        betas={s: round(b, 4) for s, b in betas(listed, day).items()},
        norms=norms(listed, day, rate),
        bond_yield=rate,
    )
    rows = {}
    for company in traded_all[:UNIVERSE]:
        got = value(company, market)
        if got.fair is not None and got.span is not None:
            rows[company.symbol] = Row(
                price=company.price, fair=got.fair, low=got.span[0], high=got.span[1],
                confidence=got.confidence, models=got.held,
            )  # fmt: skip
    gaps = [row.fair / row.price - 1 for row in rows.values()]
    typical = statistics.median(gaps) if gaps else None
    return market.model_copy(update={"values": rows, "typical_gap": typical})


@dataclass(frozen=True)
class Value:
    """The three estimates of one company and their blend, all in rupees a share."""

    industry_model: float | None
    similar: float | None
    history: float | None
    textbook: float | None
    """The industry model before it is read against its industry's usual gap."""
    kind: str
    """What `similar` was priced on: "profit", "book" or "sales"."""
    rate: float
    error: float
    """Log error of the similar-company estimate, the band when it stands alone."""

    @property
    def held(self) -> dict[str, float]:
        named = {"industry_model": self.industry_model, "similar": self.similar, "history": self.history}  # fmt: skip
        return {k: v for k, v in named.items() if v is not None and v > 0}

    @property
    def fair(self) -> float | None:
        return models.blend(list(self.held.values())) if self.held else None

    @property
    def confidence(self) -> str:
        held = sorted(self.held.values())
        return "medium" if len(held) == 3 and held[-1] / held[0] < CLOSE else "low"

    @property
    def span(self) -> tuple[float, float] | None:
        held = sorted(self.held.values())
        if len(held) > 1:
            return held[0], held[-1]
        # ASSUMPTION: A-264 — one estimate alone may be out by one standard error of the fit.
        return (held[0] * math.exp(-self.error), held[0] * math.exp(self.error)) if held else None


def value(company: Company, market: Market) -> Value:
    """Value one company; one that barely earns gets only the sales-based estimate."""
    rate = models.cost_of_equity(market.bond_yield, company.beta)
    kind = "book" if models.uses_book(company) else "profit"
    thin = company.barely_earns()
    if thin and (kind == "profit" or company.book <= 0):
        kind = "sales"
    norm = market.norms.get(company.industry.name, market.norms.get("", 1.0))
    raw = None if thin else models.by_industry(company, rate)
    fitted = market.fits.get(kind)
    return Value(
        industry_model=raw / norm if raw is not None else None,
        similar=by_similar(company, market.fits, kind),
        history=None if thin else models.by_own_history(company),
        textbook=raw,
        kind=kind,
        rate=rate,
        error=fitted.error if fitted else 0.6,
    )


def save(market: Market, path: Path = OUT) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_text(market.model_dump_json(), encoding="utf-8")
    partial.replace(path)
    return path


@lru_cache(maxsize=2)
def _read(path: Path, stamp: int) -> Market:
    return Market.model_validate_json(path.read_text(encoding="utf-8"))


def load(path: Path = OUT) -> Market | None:
    """The last build, or None before the first one."""
    try:
        return _read(path, path.stat().st_mtime_ns)
    except (OSError, ValueError):
        return None


def due(held: Market | None, today: date) -> bool:
    """Whether the last build is missing or two weeks old."""
    if held is None or not held.built:
        return True
    return (today - datetime.fromisoformat(held.built).date()).days >= REBUILD_DAYS


def thinner(new: Market, held: Market | None) -> bool:
    """Whether a build lost so much that its inputs must be broken, so the last one is better."""
    if "profit" not in new.fits or not new.values:
        return True
    return held is not None and len(new.values) < len(held.values) / 2


def newest_day(listed: Sequence[Listed]) -> date:
    return max(one.closes[-1][0] for one in listed)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fair-value-market")
    parser.add_argument("--study", action="store_true", help="also test it, by industry and year")
    parser.add_argument("--due", action="store_true", help="only when the last is two weeks old")
    args = parser.parse_args(argv)
    last = load()
    if args.due and last is not None and not due(last, datetime.now(UTC).date()):
        print(f"fair value market: built {last.built[:10]}, not due yet")
        return 0
    listed = load_listed()
    rate, _ = bond_yield()
    market = build(listed, newest_day(listed), rate)
    if thinner(market, last):
        print(f"fair value market: only {len(market.values)} companies valued, so the last is kept")
        return 1
    print(
        f"fair value market: {market.as_of}, {len(market.industries)} companies -> {save(market)}"
    )
    for kind, held in market.fits.items():
        print(f"  price to {kind}: {held.companies} companies, error {held.error:.2f} (log)")
    if args.study:
        from eulerlab.fair_value import study

        print(study.write(study.run(listed, rate)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
