"""The Ideas page: what the long-term and the swing model hold today, and why (ADR-136, ADR-261).

`build` loads the price panel once, builds today's view exactly as the engine
builds a decision date's view (rows adjusted for corporate actions known by
then), runs the two models named in `config/screener.yaml` on it, and writes `OUT`:

- for each model: the stocks it holds, each with a rating and the reasons
  (`research/idea_models.py`), and how its stored reports did year by year;
- for each of the liquid 250 and every stock listed: momentum, trend, liquidity,
  and, when known, quality and value ranks, F-score, ROE, P/E and P/B from the
  annual statements known by today, its sector and its news tone;
- the market brief's sectors and likely movers.

A list is what a model holds, not advice. Nothing here trades, spends a trial or
reads the holdout.
"""

from __future__ import annotations

import argparse
import json
import math
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from eulerlab.backtest.event_driven import FAR_FUTURE
from eulerlab.backtest.strategy import MarketView
from eulerlab.features.panel import PanelRow
from eulerlab.paths import data_path
from eulerlab.research import idea_models

OUT = data_path("derived/screener.json")
HISTORY = data_path("derived/screener_history.jsonl")
BENCHMARK = "NIFTYBEES"
LOOKBACK = 791
"""Sessions of history: three years of results days for the movers' typical move."""


def isin_map(rows: Sequence[PanelRow]) -> dict[str, str]:
    """Each ticker's ISIN on its latest panel row (the ticker as it is listed now)."""
    out: dict[str, tuple[date, str]] = {}
    for r in rows:
        if r.isin and (r.symbol not in out or r.day >= out[r.symbol][0]):
            out[r.symbol] = (r.day, r.isin)
    return {s: isin for s, (_, isin) in out.items()}


def adjusted_view(
    histories: Mapping[str, Sequence[PanelRow]],
    day: date,
    lookback: int,
    events: Mapping[str, Sequence[tuple[date, float]]],
) -> MarketView:
    """The view a strategy deciding on `day` gets in `event_driven.run`: rows to `day`,
    the last `lookback`, each divided by the factors of actions after it and by `day`."""
    out: dict[str, list[PanelRow]] = {}
    for symbol, rows in histories.items():
        end = bisect_right([r.day for r in rows], day)
        if end == 0:
            continue
        window = list(rows[max(0, end - lookback) : end])
        known = [e for e in events.get(window[-1].isin, []) if e[0] <= day]
        if not known:
            out[symbol] = window
            continue
        adjusted: list[PanelRow] = []
        cumulative, cursor = 1.0, len(known) - 1
        for row in reversed(window):
            while cursor >= 0 and known[cursor][0] > row.day:
                cumulative *= known[cursor][1]
                cursor -= 1
            adjusted.append(row.adjusted(cumulative))
        adjusted.reverse()
        out[symbol] = adjusted
    return MarketView(as_of=day, history=out)


def _events() -> dict[str, list[tuple[date, float]]]:
    from eulerlab.features.panel import load_price_factor_store

    out: dict[str, list[tuple[date, float]]] = {}
    for record in load_price_factor_store().query(as_of=FAR_FUTURE):
        out.setdefault(record.key, []).append((record.event_time.date(), float(record.value)))
    for ev in out.values():
        ev.sort()
    return out


def _rank_pct(values: Mapping[str, float]) -> dict[str, float]:
    order = sorted(values, key=lambda s: (values[s], s))
    n = len(order)
    return {s: round(i / (n - 1) * 100) if n > 1 else 50.0 for i, s in enumerate(order)}


def reasons(view: MarketView, names: Sequence[str]) -> dict[str, dict[str, Any]]:
    """The facts a trader reads for each stock, from the same view the models saw."""
    from eulerlab.strategies.daily import screener as sm
    from eulerlab.strategies.daily.india_papers import MONTH, YEAR, nearness_to_52w_high

    out: dict[str, dict[str, Any]] = {}
    facts: dict[str, dict[str, float]] = {}
    for s in names:
        rows = view.history[s]
        c = [r.close for r in rows]
        last = rows[-1]
        turn = sorted(r.turnover for r in rows[-60:])
        s200 = sum(c[-200:]) / 200 if len(c) >= 200 else None
        rsi2 = sm.rsi(c)
        row: dict[str, Any] = {
            "close": round(last.close, 2),
            "change_1m": round(c[-1] / c[-1 - MONTH] - 1, 4) if len(c) > MONTH else None,
            "momentum_12_1": round(c[-1 - MONTH] / c[-1 - YEAR] - 1, 4) if len(c) > YEAR else None,
            "near_high": round(nh, 4) if (nh := nearness_to_52w_high(rows)) is not None else None,
            "above_200d": round(c[-1] / s200 - 1, 4) if s200 else None,
            "rsi2": round(rsi2, 1) if rsi2 is not None else None,
            "turnover_cr": round(turn[len(turn) // 2] / 1e7, 2) if turn else None,
        }
        f = sm.facts(last.isin, view.as_of, last.close)
        if f:
            facts[s] = f
            row |= {
                "fscore": int(f["fscore"]) if "fscore" in f else None,
                "roe": round(f["roe"], 4) if "roe" in f else None,
                "pe": round(1 / f["earnings_yield"], 1) if f.get("earnings_yield", 0) > 0 else None,
                "pb": round(1 / f["book_yield"], 2) if f.get("book_yield", 0) > 0 else None,
                "debt_equity": round(f["leverage"], 2) if "leverage" in f else None,
            }
        out[s] = row
    q = _rank_pct(sm.quality(facts))
    value = sm._mean_of(
        [
            sm._z({s: v["earnings_yield"] for s, v in facts.items() if "earnings_yield" in v}),
            sm._z({s: v["book_yield"] for s, v in facts.items() if "book_yield" in v}),
        ],
        facts,
    )
    vp = _rank_pct(value)
    for s in out:
        out[s]["quality_pct"] = q.get(s)
        out[s]["value_pct"] = vp.get(s)
    return out


# --- the selection history --------------------------------------------------------------------


def history(path: Path | None = None) -> list[dict[str, Any]]:
    p = path or HISTORY
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def record(
    lists: Sequence[Mapping[str, Any]], as_of: str, now: datetime, path: Path | None = None
) -> int:
    """Append each model's picks for `as_of` once. Returns how many were added.

    A model whose entries carry a `day` is recorded by what it buys next, so a stock is
    measured once, from the day the model bought it."""
    p = path or HISTORY
    have = {(str(r["as_of"]), str(r["model"])) for r in history(p)}
    fresh = {
        str(item["id"]): [i["symbol"] for i in item.get("ideas") or [] if i.get("day", 0) == 0]
        for item in lists
    }
    rows = [
        {
            "as_of": as_of,
            "model": item["id"],
            "kind": item["kind"],
            "hold": item["hold"],
            "picks": fresh[str(item["id"])],
            "event_time": as_of,
            "knowledge_time": now.isoformat(),
        }
        for item in lists
        if (as_of, str(item["id"])) not in have and fresh[str(item["id"])]
    ]
    if rows:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as handle:
            for r in rows:
                handle.write(json.dumps(r, sort_keys=True) + "\n")
    return len(rows)


def _closes(view: MarketView, symbol: str) -> tuple[list[date], list[float]]:
    rows = view.history.get(symbol) or []
    return [r.day for r in rows], [r.close for r in rows]


def outcome(
    view: MarketView, picks: Sequence[str], as_of: date, hold: int
) -> dict[str, Any] | None:
    """Equal-weight return of `picks` from the session after `as_of` (the engine's fill) over
    `hold` sessions, or to the latest close when fewer have passed, against NIFTYBEES.
    Prices are today's view, adjusted for every action since, so splits do not read as losses."""
    bdays, bclose = _closes(view, BENCHMARK)
    i = bisect_right(bdays, as_of)
    if i >= len(bdays):
        return None
    j = min(i + hold, len(bdays) - 1)
    start, end = bdays[i], bdays[j]
    rets = []
    for s in picks:
        days, close = _closes(view, s)
        a, b = bisect_right(days, start) - 1, bisect_right(days, end) - 1
        if a >= 0 and b >= a and days[a] == start and close[a] > 0:
            rets.append(close[b] / close[a] - 1)
    if not rets:
        return None
    bench = bclose[j] / bclose[i] - 1
    mean = sum(rets) / len(rets)
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "sessions": j - i,
        "complete": j - i >= hold,
        "return": round(mean, 4),
        "nifty": round(bench, 4),
        "excess": round(mean - bench, 4),
        "beat_nifty": round(sum(r > bench for r in rets) / len(rets), 3),
        "priced": len(rets),
    }


def track(
    view: MarketView, past: Sequence[Mapping[str, Any]], last: int = 12
) -> dict[str, dict[str, Any]]:
    """Each model's past selections and how they did, newest first, with a summary of complete ones."""
    by: dict[str, list[dict[str, Any]]] = {}
    for r in past:
        if date.fromisoformat(str(r["as_of"])) >= view.as_of:
            continue
        got = outcome(
            view, r["picks"], date.fromisoformat(str(r["as_of"])), int(r.get("hold") or 21)
        )
        if got is not None:
            by.setdefault(str(r["model"]), []).append(
                {"as_of": r["as_of"], "n": len(r["picks"])} | got
            )
    out = {}
    for model, rows in by.items():
        rows.sort(key=lambda x: str(x["as_of"]), reverse=True)
        done = [x for x in rows if x["complete"]]
        out[model] = {
            "selections": rows[:last],
            "complete": len(done),
            "mean_excess": round(sum(x["excess"] for x in done) / len(done), 4) if done else None,
            "beat_nifty_share": round(sum(x["excess"] > 0 for x in done) / len(done), 3)
            if done
            else None,
        }
    return out


def top_down(
    view: MarketView, names: Sequence[str], table: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """Today's sector and industry ranking (research 182), and each stock's place in it."""
    from eulerlab.backtest import topdown

    rk = topdown.rank(view, names)
    members: dict[str, list[str]] = {}
    for s, ind in rk.industry_of.items():
        members.setdefault(ind, []).append(s)
        row = table.setdefault(s, {})
        row["sector"] = rk.sector_of[s]
        row["industry"] = ind.split(" / ", 1)[1]
        row["top_sector"] = rk.in_top_sectors(s)
        row["strong_industry"] = ind in rk.strong_industries
    count = {k: sum(1 for v in rk.sector_of.values() if v == k) for k in rk.sector_score}
    sectors = [
        {
            "sector": k,
            "return_6m": round(v, 4),
            "members": count[k],
            "rank": i + 1,
            "top": k in rk.top_sectors,
        }
        for i, (k, v) in enumerate(sorted(rk.sector_score.items(), key=lambda x: (-x[1], x[0])))
    ]
    industries = [
        {
            "sector": ind.split(" / ", 1)[0],
            "industry": ind.split(" / ", 1)[1],
            "return_6m": round(rk.industry_score[ind], 4),
            "strong": ind in rk.strong_industries,
            "stocks": sorted(members.get(ind, [])),
            "own_score": len(members.get(ind, [])) >= topdown.MIN_MEMBERS,
        }
        for ind in sorted(rk.industry_score, key=lambda k: (-rk.industry_score[k], k))
        if ind.split(" / ", 1)[0] in rk.top_sectors
    ]
    return {
        "top_sectors": list(rk.top_sectors),
        "sectors": sectors,
        "industries": industries,
        "rule": (
            "Sector and industry score: equal-weighted 126-session return of their members among "
            "today's liquid 250, counted with 3 or more; top 5 sectors; an industry is strong above "
            "the median industry (research 182). Tags are today's screener.in classification (A-128)."
        ),
    }


def _news_tone() -> dict[str, Any]:
    path = data_path("derived/stock_news_tone.json")
    if not path.exists():
        return {}
    got = json.loads(path.read_text(encoding="utf-8"))
    return dict(got.get("stocks") or {}) if isinstance(got, dict) else {}


def _benchmark(
    histories: Mapping[str, Sequence[PanelRow]],
    day: date,
    events: Mapping[str, Sequence[tuple[date, float]]],
) -> dict[str, float]:
    """NIFTYBEES's whole history in today's units, by day."""
    rows = histories.get(BENCHMARK) or []
    view = adjusted_view({BENCHMARK: rows}, day, len(rows), events)
    return {r.day.isoformat(): r.close for r in view.history.get(BENCHMARK) or []}


def build(*, now: datetime | None = None, out: Path | None = None) -> dict[str, Any]:
    """Today's lists. Loads the panel (about 1.8 GB in memory)."""
    from eulerlab import movers
    from eulerlab.features.panel import by_symbol, read_panel, trading_days
    from eulerlab.strategies.daily.india_papers import liquid_universe

    now = now or datetime.now(UTC)
    models = idea_models.models()
    rows = read_panel()
    histories = by_symbol(rows)
    day = trading_days(rows)[-1]
    del rows
    events = _events()
    view = adjusted_view(histories, day, LOOKBACK, events)
    nifty = _benchmark(histories, day, events)
    del histories
    names = liquid_universe(view)
    table = reasons(view, names)
    funnel = top_down(view, names, table)
    try:
        moving = movers.build(view, names, table)
    except Exception as exc:  # the lists must not fail for want of the movers
        moving = {"error": f"{type(exc).__name__}: {str(exc)[:120]}"}
    items: list[dict[str, Any]] = []
    for model in models:
        item: dict[str, Any] = model.model_dump() | {"ideas": [], "error": ""}
        try:
            if model.source == "promoters":
                item["ideas"], item["disclosures_to"] = idea_models.promoter_ideas(model, day)
            else:
                item["ideas"] = idea_models.strategy_ideas(model, view)
        except Exception as exc:  # one model failing must not empty the page
            item["error"] = f"{type(exc).__name__}: {str(exc)[:120]}"
        item["evidence"] = idea_models.evidence(model, nifty)
        items.append(item)
    listed = {i["symbol"] for item in items for i in item["ideas"]}
    outside = sorted(s for s in listed if s not in table and view.history.get(s))
    # Ranked against the liquid 250 only, so a stock outside it gets no percentile.
    for s, row in reasons(view, outside).items():
        table[s] = row | {"quality_pct": None, "value_pct": None}
    tone = _news_tone()
    due = {str(d["symbol"]): d for d in moving.get("results_due") or []}
    for s, row in table.items():
        row["models"] = [m["id"] for m in items if any(i["symbol"] == s for i in m["ideas"])]
        if t := tone.get(s):
            row["news_tone"] = {"mean": t.get("mean"), "n": t.get("n")}
        if d := due.get(s):
            row["results_on"] = d["meeting"]
    record(items, day.isoformat(), now)
    tracked = track(view, history())
    for item in items:
        item["track"] = tracked.get(str(item["id"])) or {"selections": [], "complete": 0}
    result = {
        "as_of": day.isoformat(),
        "built": now.isoformat(),
        "universe": "the 250 most-traded stocks by median turnover over 60 sessions, as of today",
        "models": items,
        "stocks": dict(sorted(table.items())),
        "topdown": funnel,
        "movers": moving,
        "caveats": [
            "A list is what the model holds, not advice.",
            "The tests bought the whole list. Nobody has tested whether its higher-rated stocks "
            "do better than its lower-rated ones.",
            "Tests are after Indian costs. Fundamentals count from 90 days after each year end "
            "(A-107) and are shown for information: neither model uses them.",
        ],
    }
    p = out or OUT
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(result, sort_keys=True, default=_jsonable), encoding="utf-8")
    return result


def today() -> dict[str, Any]:
    """The page as last built, with each model's paper book as it stands now. {} when unbuilt,
    or when the file is from before the page was cut to two models."""
    if not OUT.exists():
        return {}
    page = json.loads(OUT.read_text(encoding="utf-8"))
    if not isinstance(page, dict) or "models" not in page:
        return {}
    for model in page["models"]:
        model["paper"] = idea_models.paper(model)
    return page


def _jsonable(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(type(value).__name__)


def build_fundamentals() -> dict[str, int]:
    """The annual statements and the sector tags (research 182), both keyed by ISIN."""
    from eulerlab.features.panel import read_panel
    from eulerlab.fundamentals import annual, sectors

    isins = isin_map(read_panel())
    got = annual.build(isins)
    tags = sectors.build(isins)
    return got | {"sector_tags": tags["tagged"]}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="screener")
    parser.add_argument("what", choices=("build", "build-fundamentals"))
    args = parser.parse_args(argv)
    if args.what == "build-fundamentals":
        got = build_fundamentals()
        print(
            f"fundamentals-annual: {got['companies']} companies, {got['years']} years; "
            f"{got['read']} snapshots read, {got['no_isin']} tickers without an ISIN, {got['failed']} unreadable; "
            f"{got['sector_tags']} sector tags"
        )
        return 0
    result = build()
    for item in result["models"]:
        print(f"{item['kind']:5} {item['id']:34} {len(item['ideas']):3} stocks  {item['error']}")
    print(f"screener: {len(result['stocks'])} stocks, as of {result['as_of']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
