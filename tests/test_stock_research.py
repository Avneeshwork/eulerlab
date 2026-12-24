"""The stock research agent's model (ADR-222): point-in-time fields, the fit, tonight's
forecast, the ranked ideas and the forward record."""

from __future__ import annotations

import json
import random
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from eulerlab.features.formula import FormulaError
from eulerlab.fundamentals import annual
from eulerlab.intraday import rule_engine as engine
from eulerlab.research import combine, lang, pit_fields, stock_research
from eulerlab.strategies.daily.screener import common
from eulerlab.strategies.studies import daily_universe as du
from test_research_autopilot import _data
from test_research_bench import _fast

NOW = datetime(2026, 11, 28, 12, tzinfo=UTC)


def _planted(n: int = 400, stocks: int = 40, seed: int = 5) -> engine.Data:
    """Each session's open-to-close move fades the session before's move, a little."""
    rng = random.Random(seed)
    closes: dict[str, list[float]] = {}
    opens: dict[str, list[float]] = {}
    for k in range(stocks):
        c, o, last = [100.0], [100.0], 0.0
        for _ in range(1, n):
            o.append(c[-1] * (1 + rng.gauss(0, 0.004)))
            move = -0.3 * last + rng.gauss(0, 0.01)
            c.append(o[-1] * (1 + move))
            last = c[-1] / c[-2] - 1
        closes[f"S{k:02d}"], opens[f"S{k:02d}"] = c, o
    return _data(closes, opens)


SETTINGS = stock_research.Settings(
    signals=(
        stock_research.Signal(name="fade", family="technical", core="neg(day_return)", why="w"),
        stock_research.Signal(name="noise", family="flow", core="ret(5)", why="w"),
    ),
    books=(stock_research.BookSpec(kind="intraday", hold=0, top=5),),
)


# --- point-in-time fields -----------------------------------------------------------------


def test_new_fields_are_known_only_after_the_close() -> None:
    for name in pit_fields.WHAT:
        assert lang.FIELDS[name].min_lag == 1
        with pytest.raises(lang.LookAhead):
            lang.compile_text(name)
        lang.compile_text(f"delay({name}, 1)")


def test_fundamentals_start_on_the_day_the_statement_is_known(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    years = [
        annual.Year(
            "INE1",
            "AAA",
            date(2022, 3, 31),
            date(2022, 6, 29),
            "x",
            {
                "eps": 10.0,
                "net_profit": 100.0,
                "equity_capital": 10.0,
                "reserves": 490.0,
                "sales": 1000.0,
                "total_assets": 900.0,
                "borrowings": 50.0,
                "op_profit": 150.0,
            },
        ),
        annual.Year(
            "INE1",
            "AAA",
            date(2023, 3, 31),
            date(2023, 6, 29),
            "x",
            {
                "eps": 12.0,
                "net_profit": 120.0,
                "equity_capital": 10.0,
                "reserves": 590.0,
                "sales": 1200.0,
                "total_assets": 1000.0,
                "borrowings": 40.0,
                "op_profit": 190.0,
            },
        ),
    ]
    monkeypatch.setattr(annual, "load", lambda path=None: {"INE1": years})
    monkeypatch.setattr(common, "units", lambda isin, day: 1.0)
    days = [date(2022, 6, 28), date(2022, 6, 29), date(2023, 6, 28), date(2023, 6, 29)]
    panel = {"AAA": {d: du.Bar(100.0, 200.0, 1e9) for d in days}}
    ey = pit_fields.table("earnings_yield", days, ["AAA"], panel, isins={"AAA": "INE1"})
    assert np.isnan(ey[0, 0])
    assert ey[1, 0] == pytest.approx(10 / 200) and ey[2, 0] == pytest.approx(10 / 200)
    assert ey[3, 0] == pytest.approx(12 / 200)
    growth = pit_fields.table("sales_growth", days, ["AAA"], panel, isins={"AAA": "INE1"})
    assert np.isnan(growth[2, 0]) and growth[3, 0] == pytest.approx(0.2)
    fscore = pit_fields.table("fscore", days, ["AAA"], panel, isins={"AAA": "INE1"})
    assert np.isnan(fscore[2, 0]) and fscore[3, 0] >= 5
    # Joined on ISIN: a symbol without one gets nothing, whatever its ticker.
    none = pit_fields.table("roe", days, ["AAA"], panel, isins={})
    assert np.isnan(none).all()


def test_futures_oi_and_the_isin_map_read_their_files(tmp_path: Path) -> None:
    fo = tmp_path / "fo.jsonl"
    fo.write_text(
        json.dumps({"d": "2024-01-02", "oi": {"AAA": 500.0, "NIFTY": 9.0}, "pin": {}}) + "\n"
    )
    days = [date(2024, 1, 1), date(2024, 1, 2)]
    t = pit_fields.table("fut_oi", days, ["AAA", "BBB"], {}, fo_path=fo)
    assert np.isnan(t[0]).all() and t[1, 0] == 500.0 and np.isnan(t[1, 1])
    panel = tmp_path / "panel.jsonl"
    panel.write_text(
        '{"c": 1, "d": "2024-01-01", "isin": "INE9", "o": 1, "s": "AAA"}\n'
        '{"c": 1, "d": "2024-01-02", "isin": "INE8", "o": 1, "s": "AAA"}\n'
    )
    assert pit_fields.symbol_isins(panel) == {"AAA": "INE8"}
    with pytest.raises(KeyError):
        pit_fields.table("price", days, ["AAA"], {})


# --- the fit and the forecast -------------------------------------------------------------


def test_settings_load_and_every_core_compiles() -> None:
    settings = stock_research.load_settings()
    assert {s.family for s in settings.signals} >= {"technical", "fundamental", "flow"}
    assert {b.kind for b in settings.books} == {"swing", "intraday"}
    with pytest.raises(FormulaError):
        stock_research.Signal(name="x", family="flow", core="delay(open_price, -1)", why="w").tree()


def test_a_book_is_recorded_once_per_fingerprint(tmp_path: Path) -> None:
    fast = _fast(_planted())
    calls: list[str] = []

    def recorder(found: dict[str, Any], **_: Any) -> str:
        calls.append(found["rule"].fingerprint())
        return "exp1"

    book = SETTINGS.books[0]
    model = stock_research.fit(
        SETTINGS, book, fast, out_dir=tmp_path, now=NOW, recorder=recorder, known=[]
    )
    assert calls == [model["fingerprint"]] and model["experiment"] == "exp1"
    assert set(model["weights"]) == {"fade", "noise"} and model["weights"]["fade"] > 0
    assert model["backtest"]["count"] > 0
    again = stock_research.fit(
        SETTINGS,
        book,
        fast,
        out_dir=tmp_path,
        now=NOW,
        recorder=recorder,
        known=[{"fingerprint": model["fingerprint"], "id": "exp1"}],
    )
    assert calls == [model["fingerprint"]] and again["experiment"] == "exp1"
    assert stock_research.load_model("intraday", tmp_path) == json.loads(
        json.dumps(again, default=str)
    )
    assert not stock_research.stale(again, SETTINGS)
    other = SETTINGS.model_copy(update={"signals": SETTINGS.signals[:1]})
    assert stock_research.stale(again, other) and stock_research.stale(None, SETTINGS)


def test_tonights_forecast_is_what_the_walk_forward_trades_next_session(tmp_path: Path) -> None:
    fast = _fast(_planted())
    store = fast.store
    model = stock_research.fit(
        SETTINGS, SETTINGS.books[0], fast, out_dir=tmp_path, recorder=lambda f, **_: "e", known=[]
    )
    fit = combine.walk_forward(store, [s.tree() for s in SETTINGS.signals], horizon=1)
    last = fit.months[-1]["month"]
    t = next(i for i, d in enumerate(store.days) if d.strftime("%Y-%m") == last)
    got = stock_research.forecast(model, SETTINGS, store, day=store.days[t])
    for j, symbol in enumerate(store.symbols):
        expected = fit.values[t + 1, j]
        if not np.isnan(expected) and symbol in got:
            assert got[symbol]["forecast_bps"] == pytest.approx(expected * 1e4, abs=0.01)
    one = next(iter(got.values()))
    assert sum(p["bps"] for p in one["signals"].values()) == pytest.approx(
        one["forecast_bps"], abs=0.05
    )


def test_pick_keeps_only_what_beats_the_cost_and_swing_is_long_only() -> None:
    f = {s: {"forecast_bps": v} for s, v in {"A": 30.0, "B": 5.0, "C": -25.0, "D": -2.0}.items()}
    assert stock_research.pick(f, "intraday", 10.0, 5) == {"long": ["A"], "short": ["C"]}
    assert stock_research.pick(f, "swing", 10.0, 5) == {"long": ["A"], "short": []}
    assert stock_research.pick(f, "intraday", 50.0, 5) == {"long": [], "short": []}


def test_ideas_carry_their_evidence_and_the_books_backtest(tmp_path: Path) -> None:
    fast = _fast(_planted())
    model = stock_research.fit(
        SETTINGS, SETTINGS.books[0], fast, out_dir=tmp_path, recorder=lambda f, **_: "e", known=[]
    )
    extras = {
        "isins": {},
        "news": {"S01": {"mean": 0.5, "n": 2}},
        "results_due": {"S02": "2026-12-01"},
        "sectors": {"S01": "Banks"},
        "market": {"flows_5d": {}},
    }
    found = stock_research.ideas(
        {"intraday": model}, SETTINGS, fast.store, band=lambda k, d: 0.0001, extras=extras
    )
    book = found["books"]["intraday"]
    assert book["ideas"] and book["cost_band_bps"] == 1.0
    assert {i["side"] for i in book["ideas"]} == {"long", "short"}
    first = book["ideas"][0]
    assert set(first["families_bps"]) == {"technical", "flow"}
    assert first["edge_over_cost_bps"] > 0 and first["close"] > 0
    assert book["model"]["experiment"] == "e" and "net_sharpe" in book["model"]["backtest"]
    assert found["as_of"] == fast.store.days[-1].isoformat()


# --- the forward record -------------------------------------------------------------------


def _bars(prices: dict[str, list[tuple[float, float]]], days: list[date]) -> dict[str, Any]:
    return {
        s: {d: du.Bar(o, c, 1e9) for d, (o, c) in zip(days, p, strict=True)}
        for s, p in prices.items()
    }


def test_the_log_is_once_a_night_and_outcomes_are_net_of_cost(tmp_path: Path) -> None:
    found = {
        "as_of": "2026-11-27",
        "books": {
            "intraday": {
                "hold_sessions": 0,
                "cost_band_bps": 10.0,
                "model": {"fingerprint": "f"},
                "ideas": [
                    {"symbol": "A", "side": "long", "forecast_bps": 20.0},
                    {"symbol": "B", "side": "short", "forecast_bps": -20.0},
                ],
            }
        },
    }
    assert stock_research.log(found, tmp_path) == 1
    assert stock_research.log(found, tmp_path) == 0
    days = [date(2026, 11, 27), date(2026, 11, 30)]
    panel = _bars(
        {
            "A": [(100, 100), (100, 102)],
            "B": [(100, 100), (100, 99)],
            "C": [(100, 100), (100, 100)],
        },
        days,
    )
    got = stock_research.score_forward(panel, tmp_path)
    assert got["scored"] == 1
    row = json.loads((tmp_path / stock_research.SCORED).read_text())
    a, b = row["ideas"]
    assert a["return_bps"] == pytest.approx(200) and a["net_bps"] == pytest.approx(190)
    assert b["return_bps"] == pytest.approx(100) and b["net_bps"] == pytest.approx(90)
    assert row["hit_rate"] == 1.0 and got["summary"]["intraday"]["ideas"] == 2
    assert stock_research.score_forward(panel, tmp_path)["scored"] == 0


def test_a_night_is_not_scored_before_its_holding_period_ends() -> None:
    row = {"as_of": "2026-11-27", "kind": "swing", "hold": 5, "ideas": []}
    days = [date(2026, 11, 27), date(2026, 11, 30)]
    assert stock_research.outcome(row, _bars({"A": [(1, 1), (1, 1)]}, days), days) is None


# --- the agent ----------------------------------------------------------------------------


def _found() -> dict[str, Any]:
    idea = {
        "symbol": "AAA",
        "side": "long",
        "forecast_bps": 42.5,
        "edge_over_cost_bps": 12.5,
        "families_bps": {"technical": 30.1, "fundamental": 12.4},
        "fundamentals": {"pe": 18.2},
    }
    book = {
        "kind": "swing",
        "hold_sessions": 5,
        "cost_band_bps": 30.0,
        "ideas": [idea, {**idea, "symbol": "BBB"}],
        "model": {"backtest": {"net_sharpe": 1.1}},
    }
    return {"as_of": "2026-11-27", "books": {"swing": book}, "forward": {"summary": {}}}


def _agent_ctx(tmp_path: Path, answers: list[str]) -> Any:
    from eulerlab.agents import runtime
    from eulerlab.agents.spec import AgentSpec, effective

    spec = AgentSpec(
        name="stock_research",
        title="Stock research",
        job="ranks stocks",
        worker="eulerlab.agents.workers.stock_research",
        uses_model=True,
        daily_requests=6,
        provider="groq",
        options={"notes_per_book": 2},
    )
    ctx = runtime.Context(
        agent=effective(spec, None),
        brief="",
        brief_ids=[],
        out_dir=tmp_path / "out",
        root=tmp_path,
        now=NOW,
        budget_left=6,
    )
    ctx.asker = lambda system, user, accept: answers.pop(0)
    return ctx


def test_a_note_with_a_number_not_in_the_evidence_is_dropped(tmp_path: Path) -> None:
    from eulerlab.agents.workers import stock_research as worker

    found = _found()
    ctx = _agent_ctx(
        tmp_path,
        ["Technical signals add 30.1 bps and fundamentals 12.4 bps.", "It will rise 25% by March."],
    )
    assert worker.notes(ctx, found) == 1
    first, second = found["books"]["swing"]["ideas"]
    assert first["note"]["grounded"] and "30.1" in first["note"]["text"]
    assert "note" not in second
    assert [i["symbol"] for i in found["books"]["swing"]["ideas"]] == ["AAA", "BBB"]


def test_the_agent_reports_each_book_and_its_forward_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eulerlab.agents.workers import stock_research as worker

    found = _found()
    found["forward"]["summary"] = {
        "swing": {"ideas": 40, "mean_net_bps": 12.0, "hit_rate": 0.55, "nights": 8}
    }
    monkeypatch.setattr(stock_research, "build", lambda refit=False: found)
    monkeypatch.setattr(stock_research, "OUT_DIR", tmp_path)
    ctx = _agent_ctx(tmp_path, ["Technical signals add 30.1 bps.", "Fundamentals add 12.4 bps."])
    result = worker.run(ctx)
    assert result.summary.startswith("2 ranked ideas")
    (item,) = result.items
    assert "Forward so far: 40 ideas" in item.body and "net Sharpe 1.1" in item.body
    saved = json.loads((tmp_path / stock_research.IDEAS).read_text())
    assert saved["books"]["swing"]["ideas"][0]["note"]["grounded"]


def test_sectors_join_on_isin_not_ticker() -> None:
    from eulerlab.fundamentals import sectors

    tags = {
        "INE1": sectors.Tag(symbol="OLDNAME", broad="b", sector="Banks", industry="i", basic="")
    }
    assert sectors.by_symbol({"AAA": "INE1", "BBB": "INE2"}, tags) == {"AAA": "Banks"}


def test_the_same_rule_with_a_different_result_is_a_new_row() -> None:
    rows = [{"fingerprint": "f", "id": "old", "metrics": {"net_sharpe": 2.3}}]
    assert stock_research._known_experiment("f", rows, 2.3) == "old"
    assert stock_research._known_experiment("f", rows, 1.1) is None
    assert stock_research._known_experiment("g", rows, 2.3) is None


def test_macro_context_is_optional_and_never_fails_the_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import importlib

    real = importlib.import_module

    def missing(name: str, *a: Any) -> Any:
        if name == "eulerlab.india_macro.signals":
            raise ImportError(name)
        return real(name, *a)

    monkeypatch.setattr(importlib, "import_module", missing)
    assert stock_research.india_macro(date(2026, 11, 27))["available"] is False


def test_macro_context_stops_at_the_end_of_the_day_in_india(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real `snapshot` refuses a moment with no time zone; a plain date crashed the list."""
    from eulerlab.india_macro import signals

    known = datetime(2026, 11, 27, 18, 0, tzinfo=stock_research.IST)
    source = signals.SIGNALS[0].sources[0]

    def row(when: datetime, period: str, value: float) -> dict[str, Any]:
        return {
            "series": source,
            "knowledge_time": when.isoformat(),
            "period": period,
            "value": value,
        }

    stored = [
        row(known, "2026-10", 1.0),
        row(known + timedelta(hours=7), "2026-11", 2.0),  # 01:00 the next morning
    ]
    monkeypatch.setattr(
        signals, "series_rows", lambda name, root: [r for r in stored if r["series"] == name]
    )
    monkeypatch.setattr(
        signals, "SIGNALS", (signals.Signal("one", (source,), about="", label="", group="money"),)
    )
    got = stock_research.india_macro(date(2026, 11, 27))
    assert got["available"] is True
    assert got["signals"]["one"]["period"] == "2026-10", "the next morning's print is not known yet"
