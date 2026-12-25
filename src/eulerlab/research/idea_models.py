"""The two stock models on the Ideas page: what each picks today, and why (ADR-261).

    config/screener.yaml ─► models()          which model is long-term, which is swing
    the day's prices     ─► trend_ideas()     Stocks on the Move, each with a rating
    NSE SAST disclosures ─► promoter_book()   H-0162's open positions, each with a rating
    stored reports       ─► evidence()        every year against Nifty, never typed in
    paper deployments    ─► paper()           how it is doing with paper money

A rating restates what the model itself ranks on, from 0 to 100. It is not a second
model: **the backtests bought the whole list**, and nobody has tested whether the
higher-rated half of it does better. The page says so.
"""

from __future__ import annotations

import json
import math
import statistics
from bisect import bisect_left, bisect_right
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from eulerlab.backtest.strategy import MarketView
from eulerlab.config import CONFIG_DIR
from eulerlab.features.panel import PanelRow
from eulerlab.strategies.studies import daily_universe as du

Idea = dict[str, Any]
SLOTS = 10
TREND_DAYS = 125


class Evidence(BaseModel):
    """One stored report. `configuration: "*"` takes the newest one of that strategy."""

    model_config = ConfigDict(extra="forbid")

    strategy: str
    configuration: str
    label: str


class IdeaModel(BaseModel):
    """One entry of `config/screener.yaml`."""

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: Literal["long", "swing"]
    source: Literal["strategy", "promoters"]
    title: str
    hold: int = Field(gt=0)
    what: str
    how: list[str] = Field(min_length=1)
    rating: str
    weak: list[str] = Field(min_length=1)
    evidence: list[Evidence] = Field(min_length=1)
    gate: str
    books: list[str] = []


class IdeaModels(BaseModel):
    model_config = ConfigDict(extra="forbid")

    models: list[IdeaModel]

    @model_validator(mode="after")
    def one_of_each(self) -> IdeaModels:
        kinds = [m.kind for m in self.models]
        if len(set(kinds)) != len(kinds):
            raise ValueError("config/screener.yaml: at most one model of each kind")
        return self


def models() -> list[IdeaModel]:
    raw = yaml.safe_load((CONFIG_DIR / "screener.yaml").read_text(encoding="utf-8"))
    return IdeaModels.model_validate(raw).models


def share_below(value: float, others: Sequence[float]) -> int:
    """0 to 100: how much of the rest of `others` is under `value`, ties counted as half."""
    ranked = sorted(others)
    low, high = bisect_left(ranked, value), bisect_right(ranked, value)
    rest = len(ranked) - 1
    return round(100 * (low + (high - low - 1) / 2) / rest) if rest > 0 else 50


# --- long term: the trend -----------------------------------------------------------------


def trend(rows: Sequence[PanelRow]) -> tuple[float, float]:
    """(yearly pace of the 125-day trend line, how closely the price kept to it from 0 to 1):
    the two halves of `clenow_score`."""
    logs = [math.log(r.close) for r in rows[-TREND_DAYS:]]
    xs = range(len(logs))
    slope = statistics.linear_regression(xs, logs).slope
    return math.exp(slope) ** 252 - 1.0, statistics.correlation(xs, logs) ** 2


def trend_ideas(view: MarketView, weights: Mapping[str, float]) -> list[Idea]:
    """What the model holds, best score first, rated against every stock that qualified."""
    from eulerlab.strategies.daily.evidence.nse_github_stocks_on_the_move import clenow_score
    from eulerlab.strategies.daily.india_papers import liquid_universe

    scores = {
        s: score
        for s in liquid_universe(view)
        if (score := clenow_score(view.history[s])) is not None
    }
    out = []
    for s in sorted(weights, key=lambda s: (-scores.get(s, 0.0), s)):
        pace, smooth = trend(view.history[s])
        closes = [r.close for r in view.history[s]]
        above = closes[-1] / statistics.fmean(closes[-100:]) - 1
        out.append(
            {
                "symbol": s,
                "rating": share_below(scores[s], list(scores.values())) if s in scores else None,
                "weight": round(weights[s], 4),
                "reasons": [
                    {"label": "Trend pace", "value": f"{pace:+.0%} a year"},
                    {"label": "Smoothness", "value": f"{smooth * 100:.0f} of 100"},
                    {"label": "Over 100-day average", "value": f"{above:+.0%}"},
                ],
            }
        )
    return out


def weight_ideas(weights: Mapping[str, float]) -> list[Idea]:
    """Any other strategy: rated by how much of the book it gives each stock."""
    ranked = sorted(weights, key=lambda s: (-weights[s], s))
    return [
        {
            "symbol": s,
            "rating": share_below(weights[s], list(weights.values())),
            "weight": round(weights[s], 4),
            "reasons": [{"label": "Weight in the book", "value": f"{weights[s]:.1%}"}],
        }
        for s in ranked
    ]


def strategy_ideas(model: IdeaModel, view: MarketView) -> list[Idea]:
    from eulerlab.backtest.strategy import decide
    from eulerlab.strategies.daily.published import BUILDERS

    strategy = BUILDERS[model.id]()
    lookback = int(getattr(strategy, "lookback", 0) or 0)
    narrowed = MarketView(
        as_of=view.as_of,
        history={s: list(h[-lookback:]) if lookback else list(h) for s, h in view.history.items()},
    )
    longs, _ = decide(strategy, narrowed)
    if model.id == "nse_github_stocks_on_the_move":
        return trend_ideas(view, longs)
    return weight_ideas(longs)


# --- swing: promoters who bought -----------------------------------------------------------


class Disclosure(BaseModel):
    """One promoter acquisition as NSE published it."""

    symbol: str
    when: datetime
    share: float
    """Percent of the company acquired."""
    who: str = ""
    how: str = ""


def disclosures(text: str) -> list[Disclosure]:
    """The acquisitions `nse_reports.promoter_buys` reads, with who and how for the page."""
    from eulerlab.strategies.studies import nse_reports as rep

    return [
        Disclosure(
            symbol=symbol,
            when=when,
            share=share,
            who=str(row.get("acquirerName") or "").strip(),
            how=str(row.get("acquisitionMode") or "").strip(),
        )
        for row in json.loads(text).get("data") or []
        for symbol, when, share in rep.promoter_buys(json.dumps({"data": [row]}))
    ]


def _next_liquid(panel: Mapping[str, Mapping[date, du.Bar]], last: date) -> frozenset[str]:
    """`du.liquid_sets` for the session after `last`, which has no prices yet."""
    ranked = []
    for symbol, bars in panel.items():
        days = sorted(bars)[-du.VALUE_DAYS :]
        if len(days) == du.VALUE_DAYS and days[-1] == last:
            ranked.append((-sum(bars[d].value for d in days), symbol))
    return frozenset(s for _, s in sorted(ranked)[: du.TOP])


def promoter_book(
    panel: Mapping[str, Mapping[date, du.Bar]], found: Sequence[Disclosure], *, hold: int = 20
) -> list[Idea]:
    """H-0162's book after the last session in `panel`: what it holds, and what it buys at
    the next open. The rule is `daily_books.promoter_trades`; that one books a position
    when it closes, and this one shows the ones still open."""
    from eulerlab.intraday import cross_section as cs
    from eulerlab.strategies.studies import nse_reports as rep

    sessions = sorted({d for bars in panel.values() for d in bars})
    if not sessions:
        return []
    index = {d: i for i, d in enumerate(sessions)}
    liquid = du.liquid_sets(panel, sessions)
    upcoming = _next_liquid(panel, sessions[-1])
    # The largest of a stock's disclosures for one entry, as `nse_reports.promoter_events`.
    events: dict[tuple[date, str], Disclosure] = {}
    for d in found:
        entry = rep.session_after(sessions, d.when) or date.max
        allowed = upcoming if entry == date.max else liquid.get(entry, frozenset())
        held = events.get((entry, d.symbol))
        if d.symbol in allowed and (held is None or d.share > held.share):
            events[entry, d.symbol] = d
    sizes = [d.share for d in events.values()]
    book: list[tuple[str, date]] = []
    out: list[Idea] = []
    for (entry, symbol), d in sorted(events.items(), key=lambda e: (e[0][0], -e[1].share, e[0][1])):
        book = [(s, leaves) for s, leaves in book if leaves >= entry]
        if len(book) >= SLOTS or any(s == symbol for s, _ in book):
            continue
        new = entry == date.max
        at = len(sessions) if new else index[entry]
        leaves = sessions[at + hold] if at + hold < len(sessions) else date.max
        bars = panel[symbol]
        window = sessions[at : at + hold + 1]
        if any(s not in bars for s in window) or not du._clean(bars, window):
            continue
        price = bars[max(bars)].close if new else bars[entry].open
        if price < cs.MIN_PRICE:
            continue
        book.append((symbol, leaves))
        if leaves != date.max:
            continue
        day = 0 if new else len(sessions) - at
        out.append(
            {
                "symbol": symbol,
                "rating": share_below(d.share, sizes),
                "day": day,
                "days": hold,
                "bought_on": None if new else entry.isoformat(),
                "bought_at": None if new else round(price, 2),
                "since": None if new else round(bars[max(bars)].close / price - 1, 4),
                "reasons": [
                    {"label": "Stake added", "value": f"{d.share:.2f}%"},
                    {"label": "How", "value": d.how or "not stated"},
                    {"label": "Disclosed", "value": f"{d.when.day} {d.when:%b %Y}"},
                    {"label": "Who", "value": d.who or "not named"},
                ],
            }
        )
    # What can still be bought as the model buys it comes first, then the newest.
    return sorted(out, key=lambda x: (x["day"], -x["rating"], x["symbol"]))


def promoter_ideas(model: IdeaModel, through: date) -> tuple[list[Idea], str]:
    """(the open book, the last day with a disclosure file). Reads nothing in the holdout."""
    from eulerlab.deploy.intraday_book import holdout_end
    from eulerlab.strategies.studies import nse_reports as rep

    since = holdout_end()
    if since is None:
        raise RuntimeError("mandate.yaml names no holdout end, so this rule may not run forward")
    panel = du.load_panel(start=since + timedelta(days=1), end=through)
    files = rep._parsed("sast", disclosures, since + timedelta(days=1), date.max)
    found = [d for _, day in files for d in day]
    return promoter_book(panel, found, hold=model.hold), files[-1][0].isoformat() if files else ""


# --- how each has done ---------------------------------------------------------------------


def yearly(
    days: Sequence[str], values: Sequence[float], start: float, nifty: Mapping[str, float]
) -> list[dict[str, Any]]:
    """Each calendar year's return, and Nifty's between the same two days."""
    ends: dict[str, tuple[str, float]] = {}
    for d, v in zip(days, values, strict=True):
        ends[d[:4]] = (d, v)
    priced = sorted(nifty)

    def at(day: str) -> float | None:
        i = bisect_right(priced, day)
        return nifty[priced[i - 1]] if i else None

    out = []
    before, was = days[0], start
    for year, (last, value) in sorted(ends.items()):
        a, b = at(before), at(last)
        out.append(
            {
                "year": int(year),
                "return": round(value / was - 1, 4),
                "nifty": round(b / a - 1, 4) if a and b else None,
                "to": last,
            }
        )
        before, was = last, value
    return out


def evidence(model: IdeaModel, nifty: Mapping[str, float]) -> list[dict[str, Any]]:
    """The model's stored reports, each with its years. A missing one says so."""
    from eulerlab import reports
    from eulerlab.workspace import DEFAULT_ID, Workspace

    place = Workspace(DEFAULT_ID)
    out = []
    for e in model.evidence:
        configuration = e.configuration
        if configuration == "*":
            folder = place.root / "reports" / e.strategy
            held = sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime)
            configuration = held[-1].stem if held else ""
        report = reports.load(place, e.strategy, configuration)
        base = {"label": e.label, "strategy": e.strategy}
        if report is None or not (report.get("equity") or {}).get("values"):
            out.append(base | {"error": "this report is not stored on this machine"})
            continue
        m, curve = report["metrics"], report["equity"]
        years = yearly(curve["days"], curve["values"], float(report["starting_cash"]), nifty)
        compared = [y for y in years if y["nifty"] is not None]
        out.append(
            base
            | {
                "window": [curve["days"][0], curve["days"][-1]],
                "sharpe": m.get("sharpe"),
                "total_return": m.get("total_return"),
                "annualised": m.get("annualised"),
                "max_drawdown": (m.get("drawdown") or {}).get("depth"),
                "years": years,
                "years_up": sum(y["return"] > 0 for y in years),
                "years_ahead": sum(y["return"] > y["nifty"] for y in compared),
                "years_compared": len(compared),
            }
        )
    return out


def paper(model: Mapping[str, Any]) -> dict[str, Any] | None:
    """The model's own paper book, read now: the newest active one of `books`."""
    from eulerlab.deploy import deployments as store

    mine = [
        d
        for d in store.all_deployments()
        if d.strategy_id in (model.get("books") or []) and d.mode == "paper"
    ]
    mine.sort(key=lambda d: (d.status == "active", str(d.start)))
    state = store.read_state(mine[-1]) if mine else None
    if not state or state.get("total_return") is None:
        return None
    return {
        "id": mine[-1].id,
        "since": str(mine[-1].start),
        "as_of": state.get("as_of"),
        "total_return": state["total_return"],
    }


# --- in words, for the assistant -----------------------------------------------------------


def _where(idea: Mapping[str, Any]) -> str:
    """How far through its holding a stock is, for a model that holds for a set time."""
    if idea.get("day") == 0:
        return "new, bought at the next open"
    if idea.get("day"):
        return f"day {idea['day']} of {idea['days']}, {idea['since']:+.1%} since it was bought"
    return ""


def say_lists(page: Mapping[str, Any]) -> str:
    """Both models' lists, a line a model."""
    out = [f"Lists of {page['as_of']}. Each number is the stock's rating out of 100."]
    for m in page["models"]:
        kind = "Long term" if m["kind"] == "long" else "Swing"
        names = ", ".join(f"{i['symbol']} {i['rating']}" for i in m["ideas"])
        out.append(f"{kind}, {m['title']}: {names or m['error'] or 'holds nothing today'}.")
    return "\n".join(out)


def say_stock(page: Mapping[str, Any], symbol: str) -> str:
    """Why one stock is on a list, or that it is on neither."""
    out = []
    for m in page["models"]:
        for place, idea in enumerate(m["ideas"], 1):
            if idea["symbol"] != symbol:
                continue
            why = "; ".join(f"{r['label'].lower()}: {r['value']}" for r in idea["reasons"])
            held = f" It is {where}." if (where := _where(idea)) else ""
            out.append(
                f"{symbol} is number {place} of {len(m['ideas'])} on the "
                f"{'long-term' if m['kind'] == 'long' else 'swing'} list ({m['title']}), "
                f"rated {idea['rating']} of 100. {why[:1].upper()}{why[1:]}.{held}"
            )
    if not out:
        return f"{symbol} is on neither list of {page['as_of']}."
    row = page["stocks"].get(symbol) or {}
    if row.get("results_on"):
        out.append(f"Its results are due on {row['results_on']}, so expect a large move then.")
    return "\n".join(out)


def say_both(page: Mapping[str, Any]) -> str:
    """The stocks both models hold."""
    held = [{i["symbol"] for i in m["ideas"]} for m in page["models"]]
    both = sorted(set.intersection(*held)) if len(held) > 1 else []
    if not both:
        return f"No stock is on both lists of {page['as_of']}."
    return f"On both lists of {page['as_of']}: {', '.join(both)}."
