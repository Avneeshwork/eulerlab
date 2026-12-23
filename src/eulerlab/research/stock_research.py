"""The stock research agent's model: many signal families, one forecast, ranked ideas with evidence (ADR-222).

The screener (ADR-136) shows what each of its models would hold. This asks a
different question: given every signal family the platform holds, which
stocks have the best expected return over the next session (intraday) or the
next week (swing), and why? It is built from parts that already exist:

    signals    `config/stock_research.yaml`: technical, flow, fundamental and
               derivatives cores, each a language-v2 expression read after a
               close (`research/lang.py`, `research/pit_fields.py`)
    fit        `research/combine.py` on the discovery data only (to 2023-12-31,
               #152): rank IC weights fitted walk-forward each month, shrunk
               halfway to equal, scaled to returns; the book is screened by the
               engine's own books and costs and recorded once per fingerprint
               in the experiment store, so the bar counts it (one screen, never
               the holdout)
    rank       the latest month's weights on tonight's values, from the live
               data (`rule_engine.LiveData`): each stock's forecast for the next
               session, kept only where it beats the round trip's cost
    evidence   for each idea, every signal's value, z-score and contribution,
               the fundamentals behind it, results due, news tone, its sector,
               and the market around it; and the book's backtest beside it
    forward    every night's list is logged, then scored once its holding period
               has passed (`score_forward`): the only test that cannot be
               fitted

Swing ideas are long only (delivery, 1x). Intraday ideas may be short: a cash
intraday short, squared off the same session, at 1x. Futures data is a signal
only; the instrument is always the cash stock.

A ranked list is what the model forecasts, not advice, and not a gate
verdict. Nothing here places an order, registers a hypothesis or reads the
holdout.
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

import numpy as np
import yaml
from pydantic import BaseModel, ConfigDict, Field

from eulerlab.config import CONFIG_DIR
from eulerlab.features.formula import text_of
from eulerlab.paths import data_path
from eulerlab.research import combine, lang

CONFIG = CONFIG_DIR / "stock_research.yaml"
OUT_DIR = data_path("derived/stock_research")
IDEAS = "ideas.json"
LOG = "ideas_log.jsonl"
SCORED = "ideas_scored.jsonl"
IST = ZoneInfo("Asia/Kolkata")
LIVE_DAYS = 420
"""Calendar days of live data loaded to rank tonight: 250 sessions of look-back and some."""

Family = Literal["technical", "flow", "fundamental", "derivatives", "event", "news", "macro"]


class Signal(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: str
    family: Family
    core: str
    why: str

    def tree(self) -> Any:
        """The book's input, delay(core, 1), compiled: refuses a core that reads ahead."""
        return lang.compile_text(f"delay({self.core}, 1)")

    def formula(self) -> str:
        return text_of(self.tree())


class BookSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: combine.Kind
    hold: int = 0
    top: int = Field(10, ge=1, le=50)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    signals: tuple[Signal, ...]
    books: tuple[BookSpec, ...]
    method: combine.Method = "ic"

    def signal(self, name: str) -> Signal:
        return next(s for s in self.signals if s.name == name)


def load_settings(path: Path = CONFIG) -> Settings:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    settings = Settings.model_validate(raw)
    names = [s.name for s in settings.signals]
    if len(set(names)) != len(names):
        msg = "two signals share a name"
        raise ValueError(msg)
    for s in settings.signals:
        s.tree()
    return settings


# --- the fit -------------------------------------------------------------------------------


def _model_path(kind: str, out_dir: Path) -> Path:
    return out_dir / f"model_{kind}.json"


def load_model(kind: str, out_dir: Path = OUT_DIR) -> dict[str, Any] | None:
    path = _model_path(kind, out_dir)
    if not path.exists():
        return None
    got = json.loads(path.read_text(encoding="utf-8"))
    return got if isinstance(got, dict) else None


def _known_experiment(
    fingerprint: str, rows: Sequence[Mapping[str, Any]], sharpe: Any = None
) -> str | None:
    """The stored row of this same screen: same fingerprint and, when given, the same net
    Sharpe. The same rule on changed data (a fixed sector table) is a new evaluation."""
    for row in rows:
        if row.get("fingerprint") != fingerprint:
            continue
        stored = (row.get("metrics") or {}).get("net_sharpe")
        if sharpe is None or stored is None or stored == sharpe:
            return str(row.get("id") or row.get("experiment") or fingerprint)
    return None


def fit(
    settings: Settings,
    book: BookSpec,
    engine: Any,
    *,
    out_dir: Path = OUT_DIR,
    now: datetime | None = None,
    recorder: Callable[..., str] = combine.record,
    known: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Fit and screen one combined book on `engine`'s data; record it once; keep the model.

    A book whose fingerprint is already in the experiment store is not
    recorded again: the same screen twice is one trial, not two."""
    from eulerlab.research import experiments

    signals = settings.signals
    found = combine.combine(
        engine,
        [s.formula() for s in signals],
        kind=book.kind,
        hold=book.hold,
        method=settings.method,
    )
    rule: combine.Combined = found["rule"]
    fingerprint = rule.fingerprint()
    rows = experiments.rows() if known is None else known
    experiment = _known_experiment(fingerprint, rows, combine.summary(found).get("net_sharpe"))
    if experiment is None:
        experiment = recorder(found, asked_by="stock_research", now=now)
    last = found["months"][-1] if found["months"] else {}
    by_text = dict(zip(rule.inputs, signals, strict=True))
    model = {
        "kind": book.kind,
        "hold": book.hold,
        "top": book.top,
        "fingerprint": fingerprint,
        "experiment": experiment,
        "fitted_at": (now or datetime.now(UTC)).isoformat(),
        "trained_through": engine.store.days[-1].isoformat(),
        "weights_month": last.get("month"),
        "weights": {by_text[t].name: w for t, w in (last.get("weights") or {}).items()},
        "scale": last.get("scale", 0.0),
        "backtest": combine.summary(found),
        "ic_decay": {by_text[t].name: v for t, v in found["ic_decay"].items()},
        "signals": [s.model_dump() for s in signals],
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    _model_path(book.kind, out_dir).write_text(
        json.dumps(model, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8"
    )
    return model


def stale(model: Mapping[str, Any] | None, settings: Settings) -> bool:
    """True when there is no model, or its signals are not tonight's."""
    if not model:
        return True
    return [Signal.model_validate(s) for s in model.get("signals") or []] != list(settings.signals)


# --- tonight's forecast -------------------------------------------------------------------


def _session(store: Any, day: date | None) -> int:
    days = list(store.days)
    if day is None:
        return len(days) - 1
    if day not in days:
        msg = f"{day} is not a session in the data"
        raise ValueError(msg)
    return days.index(day)


def forecast(
    model: Mapping[str, Any], settings: Settings, store: Any, *, day: date | None = None
) -> dict[str, dict[str, Any]]:
    """Each tradable stock's forecast for the session after `day` (default: the last).

    The cores are read at `day`'s close, which is what delay(core, 1) reads on
    the next session: the same z-scores the walk-forward fit was trained on."""
    t = _session(store, day)
    ev = lang.Evaluator(store)
    tradable = store.tradable[t]
    weights: Mapping[str, float] = model.get("weights") or {}
    scale = float(model.get("scale") or 0.0)
    columns: dict[str, tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]] = {}
    for s in settings.signals:
        if s.name not in weights:
            continue
        raw = ev.value(s.tree().args[0])
        z = combine._z(np.where(store.tradable, raw, np.nan))
        columns[s.name] = (raw[t], z[t])
    out: dict[str, dict[str, Any]] = {}
    for j, symbol in enumerate(store.symbols):
        if not tradable[j]:
            continue
        parts: dict[str, dict[str, float | None]] = {}
        total = 0.0
        known = 0
        for name, (raw, z) in columns.items():
            zj = float(z[j])
            if math.isnan(zj):
                parts[name] = {"value": None, "z": None, "bps": 0.0}
                continue
            contribution = float(weights[name]) * zj * scale
            total += contribution
            known += 1
            value = float(raw[j])
            parts[name] = {
                "value": None if math.isnan(value) else round(value, 6),
                "z": round(zj, 3),
                "bps": round(contribution * 1e4, 2),
            }
        if known:
            out[symbol] = {"forecast_bps": round(total * 1e4, 2), "signals": parts, "known": known}
    return out


def families(parts: Mapping[str, Mapping[str, Any]], settings: Settings) -> dict[str, float]:
    """Each family's share of the forecast, in basis points."""
    out: dict[str, float] = {}
    for name, part in parts.items():
        family = settings.signal(name).family
        out[family] = round(out.get(family, 0.0) + float(part["bps"]), 2)
    return dict(sorted(out.items(), key=lambda kv: -abs(kv[1])))


def pick(
    forecasts: Mapping[str, Mapping[str, Any]], kind: str, band_bps: float, top: int
) -> dict[str, list[str]]:
    """The best longs (and, intraday, shorts) whose forecast beats the round trip's cost."""
    order = sorted(forecasts, key=lambda s: (-forecasts[s]["forecast_bps"], s))
    longs = [s for s in order if forecasts[s]["forecast_bps"] > band_bps][:top]
    shorts: list[str] = []
    if kind == "intraday":
        shorts = [s for s in reversed(order) if forecasts[s]["forecast_bps"] < -band_bps][:top]
    return {"long": longs, "short": shorts}


# --- evidence ----------------------------------------------------------------------------


def _isins() -> dict[str, str]:
    from eulerlab.research import pit_fields

    return pit_fields.symbol_isins()


def fundamentals_of(
    symbol: str, day: date, close: float, isins: Mapping[str, str]
) -> dict[str, Any]:
    """P/E, P/B, ROE, debt to equity and F-score from the statements known by `day`."""
    from eulerlab.strategies.daily.screener import common

    f = common.facts(isins.get(symbol, ""), day, close) or {}
    return {
        "pe": round(1 / f["earnings_yield"], 1) if f.get("earnings_yield", 0) > 0 else None,
        "pb": round(1 / f["book_yield"], 2) if f.get("book_yield", 0) > 0 else None,
        "roe": round(f["roe"], 4) if "roe" in f else None,
        "debt_equity": round(f["leverage"], 2) if "leverage" in f else None,
        "fscore": int(f["fscore"]) if "fscore" in f else None,
    }


def _news() -> dict[str, Any]:
    path = data_path("derived/stock_news_tone.json")
    if not path.exists():
        return {}
    got = json.loads(path.read_text(encoding="utf-8"))
    stocks = got.get("stocks") if isinstance(got, dict) else None
    return {
        s: {k: v for k, v in row.items() if k != "items"}
        | {"headlines": [i.get("title") for i in (row.get("items") or [])[:3] if i.get("title")]}
        for s, row in (stocks or {}).items()
    }


def _results_due(today: date) -> dict[str, str]:
    from eulerlab.ingest import board_meetings

    try:
        rows = board_meetings.upcoming(today, days=14)
    except (OSError, ValueError):
        return {}
    return {str(r["symbol"]): str(r["meeting"]) for r in rows if r.get("symbol")}


def _sectors() -> dict[str, str]:
    from eulerlab.fundamentals import sectors

    try:
        return sectors.by_symbol(_isins())
    except (OSError, ValueError):
        return {}


def market(day: date) -> dict[str, Any]:
    """The market around the ideas: index moves, VIX, valuation and FII/DII flows. Context only."""
    from eulerlab import market_context as mc
    from eulerlab.ingest import fii_dii_cash

    out: dict[str, Any] = {}
    try:
        series = mc.indices()
        out["indices"] = mc.index_strip(series)
        out["valuation"] = mc.valuation(series)
    except (OSError, ValueError):
        out["indices"] = {"available": False}
    out["india_macro"] = india_macro(day)
    flows = [r for r in fii_dii_cash.rows() if str(r.get("day")) <= day.isoformat()][-5:]
    out["flows_5d"] = {
        "days": [str(r["day"]) for r in flows],
        "fii_net_cr": round(sum(float(r.get("fii_net") or 0) for r in flows), 2),
        "dii_net_cr": round(sum(float(r.get("dii_net") or 0) for r in flows), 2),
    }
    return out


def india_macro(day: date) -> dict[str, Any]:
    """The India macro series as known before `day`'s next open (T-4736), when that module
    is installed; context only, since the series start too late to backtest (S-077)."""
    import importlib

    try:
        signals = importlib.import_module("eulerlab.india_macro.signals")
    except ImportError:
        return {"available": False, "why": "the India macro data is not installed here yet"}
    try:
        # The end of `day` in India: the list is for the next open, so nothing later may show.
        got = signals.snapshot(as_of=datetime.combine(day, time.max, tzinfo=IST))
    except (OSError, ValueError, KeyError) as exc:
        return {"available": False, "why": f"{type(exc).__name__}: {str(exc)[:120]}"}
    return {"available": True, "as_of": day.isoformat(), "signals": got}


def _close(store: Any, symbol: str, t: int) -> float | None:
    j = list(store.symbols).index(symbol)
    v = float(store.field("close_price", 1)[t, j])
    return None if math.isnan(v) else v


def out_dir_file(name: str, out_dir: Path | None = None) -> dict[str, Any] | None:
    """A JSON file beside the models (the book re-priced at 09:25 fills, research 209)."""
    path = (out_dir or OUT_DIR) / name
    if not path.exists():
        return None
    got = json.loads(path.read_text(encoding="utf-8"))
    return got if isinstance(got, dict) else None


def ideas(
    models: Mapping[str, Mapping[str, Any]],
    settings: Settings,
    store: Any,
    *,
    day: date | None = None,
    band: Callable[[str, date], float] | None = None,
    extras: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Tonight's ranked ideas for each book, each with its evidence and the book's backtest."""
    t = _session(store, day)
    as_of = store.days[t]
    extra = dict(extras) if extras is not None else {}
    isins = extra.get("isins") if "isins" in extra else _isins()
    news = extra.get("news") if "news" in extra else _news()
    due = extra.get("results_due") if "results_due" in extra else _results_due(as_of)
    sector = extra.get("sectors") if "sectors" in extra else _sectors()
    cost: Callable[[Any, date], float] = band or combine.cost_band
    books: dict[str, Any] = {}
    for kind, model in models.items():
        f = forecast(model, settings, store, day=as_of)
        band_bps = round(cost(kind, as_of) * 1e4, 2)
        chosen = pick(f, kind, band_bps, int(model.get("top", 10)))
        rows: list[dict[str, Any]] = []
        for side, names in chosen.items():
            for rank, s in enumerate(names, start=1):
                close = _close(store, s, t)
                rows.append(
                    {
                        "symbol": s,
                        "side": side,
                        "rank": rank,
                        "forecast_bps": f[s]["forecast_bps"],
                        "edge_over_cost_bps": round(abs(f[s]["forecast_bps"]) - band_bps, 2),
                        "families_bps": families(f[s]["signals"], settings),
                        "signals": f[s]["signals"],
                        "signals_known": f"{f[s]['known']} of {len(f[s]['signals'])}",
                        "close": close,
                        "fundamentals": fundamentals_of(s, as_of, close, isins or {})
                        if close
                        else {},
                        "sector": (sector or {}).get(s),
                        "results_due": (due or {}).get(s),
                        "news": (news or {}).get(s),
                    }
                )
        realistic = out_dir_file(f"realistic_{kind}.json")
        books[kind] = {
            "kind": kind,
            "realistic": realistic,
            "hold_sessions": model.get("hold") or 0,
            "for_session_after": as_of.isoformat(),
            "cost_band_bps": band_bps,
            "universe": len(f),
            "ideas": rows,
            "model": {
                k: model.get(k)
                for k in (
                    "fingerprint",
                    "experiment",
                    "fitted_at",
                    "trained_through",
                    "weights_month",
                    "weights",
                    "backtest",
                )
            },
        }
    return {
        "as_of": as_of.isoformat(),
        "built_at": datetime.now(UTC).isoformat(),
        "books": books,
        "market": extra.get("market") if "market" in extra else market(as_of),
        "note": (
            "A forecast, not advice and not a gate verdict. The intraday screen fills at the "
            "official open and close; re-priced at 09:25 to 15:10 with spread and impact it "
            "loses money (research 209), so neither book is tradeable as it stands. "
            "Weights were fitted on 2005-2023 "
            "only and screened once; fundamentals cover surviving companies only (S-077). "
            "Swing ideas are long only; intraday ideas may be cash shorts squared off the same "
            "session. Futures data is a signal; only the cash stock is traded."
        ),
    }


# --- the forward record -------------------------------------------------------------------


def log(found: Mapping[str, Any], out_dir: Path = OUT_DIR) -> int:
    """Append tonight's ideas to the log, once per book and session."""
    path = out_dir / LOG
    seen: set[tuple[str, str]] = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                seen.add((row["as_of"], row["kind"]))
    added = 0
    out_dir.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for kind, book in found["books"].items():
            if (found["as_of"], kind) in seen:
                continue
            row = {
                "as_of": found["as_of"],
                "kind": kind,
                "hold": book["hold_sessions"],
                "cost_band_bps": book["cost_band_bps"],
                "fingerprint": book["model"]["fingerprint"],
                "ideas": [
                    {"symbol": i["symbol"], "side": i["side"], "forecast_bps": i["forecast_bps"]}
                    for i in book["ideas"]
                ],
            }
            handle.write(json.dumps(row, sort_keys=True) + "\n")
            added += 1
    return added


Bars = Mapping[str, Mapping[date, Any]]


def outcome(row: Mapping[str, Any], panel: Bars, sessions: Sequence[date]) -> dict[str, Any] | None:
    """A logged night's ideas against what happened: entry at the next session's open, out
    at the close `hold` sessions later (the same session, intraday); returns net of the
    logged cost band, and against the mean of every stock with both prices."""
    as_of = date.fromisoformat(row["as_of"])
    later = [d for d in sessions if d > as_of]
    hold = max(int(row.get("hold") or 0), 1)
    if len(later) < hold:
        return None
    entry, exit_ = later[0], later[hold - 1]

    def move(symbol: str) -> float | None:
        bars = panel.get(symbol, {})
        a, b = bars.get(entry), bars.get(exit_)
        if a is None or b is None or not a.open or not b.close:
            return None
        r = b.close / a.open - 1
        return r if 0.6 < 1 + r < 1.6 else None

    universe = [m for s in panel if (m := move(s)) is not None]
    if not universe:
        return None
    mean = sum(universe) / len(universe)
    cost = float(row.get("cost_band_bps") or 0.0) / 1e4
    scored = []
    for idea in row["ideas"]:
        r = move(idea["symbol"])
        if r is None:
            continue
        sign = 1 if idea["side"] == "long" else -1
        scored.append(
            {
                "symbol": idea["symbol"],
                "side": idea["side"],
                "forecast_bps": idea["forecast_bps"],
                "return_bps": round(sign * r * 1e4, 1),
                "net_bps": round((sign * r - cost) * 1e4, 1),
                "excess_bps": round(sign * (r - mean) * 1e4, 1),
            }
        )
    net = [x["net_bps"] for x in scored]
    return {
        "as_of": row["as_of"],
        "kind": row["kind"],
        "entry": entry.isoformat(),
        "exit": exit_.isoformat(),
        "fingerprint": row.get("fingerprint"),
        "universe_mean_bps": round(mean * 1e4, 1),
        "ideas": scored,
        "mean_net_bps": round(sum(net) / len(net), 1) if net else None,
        "hit_rate": round(sum(1 for x in scored if x["excess_bps"] > 0) / len(scored), 3)
        if scored
        else None,
    }


def score_forward(panel: Bars, out_dir: Path = OUT_DIR) -> dict[str, Any]:
    """Score every logged night whose holding period has passed and is not scored yet."""
    log_path, scored_path = out_dir / LOG, out_dir / SCORED
    if not log_path.exists():
        return {"scored": 0, "summary": {}}
    done: set[tuple[str, str]] = set()
    kept: list[dict[str, Any]] = []
    if scored_path.exists():
        for line in scored_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                kept.append(row)
                done.add((row["as_of"], row["kind"]))
    sessions = sorted({d for bars in panel.values() for d in bars})
    new = 0
    with scored_path.open("a", encoding="utf-8") as handle:
        for line in log_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if (row["as_of"], row["kind"]) in done:
                continue
            got = outcome(row, panel, sessions)
            if got is None:
                continue
            handle.write(json.dumps(got, sort_keys=True) + "\n")
            kept.append(got)
            new += 1
    return {"scored": new, "summary": forward_summary(kept)}


def forward_summary(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Per book: nights scored, ideas, mean net and excess return per idea, hit rate."""
    out: dict[str, Any] = {}
    for kind in sorted({str(r["kind"]) for r in rows}):
        ideas = [i for r in rows if r["kind"] == kind for i in r["ideas"]]
        if not ideas:
            continue
        out[kind] = {
            "nights": sum(1 for r in rows if r["kind"] == kind),
            "ideas": len(ideas),
            "mean_net_bps": round(sum(i["net_bps"] for i in ideas) / len(ideas), 1),
            "mean_excess_bps": round(sum(i["excess_bps"] for i in ideas) / len(ideas), 1),
            "hit_rate": round(sum(1 for i in ideas if i["excess_bps"] > 0) / len(ideas), 3),
        }
    return out


# --- running it ---------------------------------------------------------------------------


def live_engine(today: date) -> Any:
    """The live data through `today`, scored by the fast evaluator (no disk cache)."""
    from eulerlab.intraday import rule_engine
    from eulerlab.research import fast_eval

    data = rule_engine.LiveData(since=today - timedelta(days=LIVE_DAYS), through=today)
    return fast_eval.FastEngine(data)


def fit_all(settings: Settings, *, out_dir: Path = OUT_DIR, force: bool = False) -> dict[str, Any]:
    """Fit every book whose model is missing or out of date, on the discovery data."""
    from eulerlab import constitution
    from eulerlab.research import agent_tools

    todo = [b for b in settings.books if force or stale(load_model(b.kind, out_dir), settings)]
    if not todo:
        return {b.kind: load_model(b.kind, out_dir) for b in settings.books}
    engine = agent_tools.discovery_engine(constitution.load().periods.discovery_end)
    for book in todo:
        fit(settings, book, engine, out_dir=out_dir)
    return {b.kind: load_model(b.kind, out_dir) for b in settings.books}


def build(
    *, today: date | None = None, out_dir: Path = OUT_DIR, refit: bool = False
) -> dict[str, Any]:
    """Fit if needed, rank tonight, write `ideas.json`, log it and score past nights."""
    settings = load_settings()
    models = {k: m for k, m in fit_all(settings, out_dir=out_dir, force=refit).items() if m}
    engine = live_engine(today or datetime.now(IST).date())
    found = ideas(models, settings, engine.store)
    out_dir.mkdir(parents=True, exist_ok=True)
    found["forward"] = score_forward(engine.data.panel, out_dir)
    log(found, out_dir)
    (out_dir / IDEAS).write_text(
        json.dumps(found, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8"
    )
    return found


def latest(out_dir: Path = OUT_DIR) -> dict[str, Any]:
    """The last list written, for the API and the brief; empty when none."""
    path = out_dir / IDEAS
    if not path.exists():
        return {}
    got = json.loads(path.read_text(encoding="utf-8"))
    return got if isinstance(got, dict) else {}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="make stock-research", description=__doc__)
    parser.add_argument("--refit", action="store_true", help="fit every book again")
    parser.add_argument("--fit-only", action="store_true", help="fit the books, rank nothing")
    args = parser.parse_args(argv)
    if args.fit_only:
        models = fit_all(load_settings(), force=args.refit)
        print(json.dumps({k: (m or {}).get("backtest") for k, m in models.items()}, indent=2))
        return 0
    found = build(refit=args.refit)
    for kind, book in found["books"].items():
        print(f"{kind}: {len(book['ideas'])} ideas for the session after {found['as_of']}")
        for i in book["ideas"]:
            print(f"  {i['side']:5} {i['symbol']:12} {i['forecast_bps']:+7.1f} bps")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
