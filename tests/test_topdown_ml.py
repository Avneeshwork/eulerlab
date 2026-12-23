"""Top-down machine learning for the stock research agent (ADR-227, research 229)."""

from __future__ import annotations

import random
from datetime import date
from typing import Any

import numpy as np
import pytest

from eulerlab.intraday import rule_engine as engine
from eulerlab.research import combine, fast_eval, lang, topdown_ml
from test_research_autopilot import _data

STOCKS = 30
SESSIONS = 1100  # a little over four years from 2022-01-03: three to train, one to forecast


def _planted(seed: int = 5) -> engine.Data:
    """Yesterday's move reverses a little, but only while the market's last 20 sessions are up:
    a signal whose weight depends on the market, which a linear book cannot express."""
    rng = random.Random(seed)
    closes = {f"S{k:02d}": [100.0] for k in range(STOCKS)}
    opens = {f"S{k:02d}": [100.0] for k in range(STOCKS)}
    last = dict.fromkeys(closes, 0.0)
    market: list[float] = []
    for _ in range(1, SESSIONS):
        m = rng.gauss(0, 0.01)
        up = sum(market[-20:]) > 0
        market.append(m)
        for s in closes:
            o = closes[s][-1]
            move = m + (-0.4 * last[s] if up else 0.0) + rng.gauss(0, 0.01)
            opens[s].append(o)
            closes[s].append(o * (1 + move))
            last[s] = move
    return _data(closes, opens)


def _store(data: engine.Data) -> fast_eval.Store:
    return fast_eval.FastEngine(data, fast_eval.Store(engine.Engine(data))).store


SIGNALS = {"reversal": "neg(delay(day_return, 1))", "momentum": "delay(ret(20), 1)"}


def test_market_features_are_one_value_a_session_known_at_the_previous_close() -> None:
    store = _store(_planted())
    ev = lang.Evaluator(store)
    found = topdown_ml.market_features(store, ev)
    assert {"mkt_ret_21", "mkt_vol_20", "mkt_breadth_126", "mkt_ret_500"} <= set(found)
    for v in found.values():
        assert v.shape == (len(store.days),)
    # The first session knows no earlier close, so it has no market return.
    assert np.isnan(found["mkt_ret_21"][0])


def test_the_walk_forward_booster_never_reads_the_future() -> None:
    data = _planted()
    store = _store(data)
    ev = lang.Evaluator(store)
    y = combine.forward_returns(store, 1)
    panel = topdown_ml.stock_features(store, ev, SIGNALS)
    market = topdown_ml.market_features(store, ev)
    before, _ = topdown_ml.walk_forward(store, y, market, panel, horizon=1, every=1, min_rows=500)
    assert before.first > 0
    cut = before.first + 60
    for bars in data.panel.values():
        for d in data.sessions[cut:]:
            bars[d] = type(bars[d])(bars[d].open, bars[d].close * 1.5, bars[d].value)
    store2 = _store(data)
    ev2 = lang.Evaluator(store2)
    after, _ = topdown_ml.walk_forward(
        store2,
        combine.forward_returns(store2, 1),
        topdown_ml.market_features(store2, ev2),
        topdown_ml.stock_features(store2, ev2, SIGNALS),
        horizon=1,
        every=1,
        min_rows=500,
    )
    # Forecasts before the change are the same: fitted on the past, read at the open.
    assert np.array_equal(before.values[:cut], after.values[:cut], equal_nan=True)


def test_the_booster_finds_a_signal_that_works_only_in_one_market_state() -> None:
    store = _store(_planted())
    ev = lang.Evaluator(store)
    y = combine.forward_returns(store, 1)
    panel = topdown_ml.stock_features(store, ev, SIGNALS)
    market = topdown_ml.market_features(store, ev)
    fit, folds = topdown_ml.walk_forward(store, y, market, panel, horizon=1, every=1, min_rows=500)
    ic = combine.information_coefficient(fit.values, y, 1)
    assert ic["mean_ic"] is not None and ic["mean_ic"] > 0.1
    assert folds and folds[0].scale > 0
    assert "reversal" in folds[0].importance


def test_the_sector_layer_forecasts_each_sector_and_broadcasts_it() -> None:
    store = _store(_planted())
    groups = np.array([k % 3 for k in range(STOCKS)])
    store.groups = lambda: groups  # type: ignore[method-assign]
    ev = lang.Evaluator(store)
    y = combine.forward_returns(store, 1)
    found = topdown_ml.sector_forecast(
        store,
        y,
        topdown_ml.market_features(store, ev),
        topdown_ml.sector_features(store, ev),
        horizon=1,
        min_rows=200,
    )
    assert found.shape == y.shape
    t = len(store.days) - 5
    for g in range(3):
        values = found[t, groups == g]
        assert np.all(values == values[0])
    assert np.isnan(found[0]).all()


def test_macro_series_are_known_before_the_open(monkeypatch: pytest.MonkeyPatch) -> None:
    from eulerlab.india_macro import signals

    def fake(name: str, days: list[date]) -> list[tuple[date, str | None, float | None]]:
        return [(d, None, None) if d < date(2022, 2, 1) else (d, "2022-01", 5.0) for d in days]

    monkeypatch.setattr(signals, "daily", fake)
    days = [date(2022, 1, 31), date(2022, 2, 1)]
    found = topdown_ml.macro_series(days)
    assert set(found) == {f"macro_{n}" for n in topdown_ml.MACRO}
    assert np.isnan(found["macro_cpi_yoy"][0]) and found["macro_cpi_yoy"][1] == 5.0


def test_a_series_by_date_carries_the_previous_sessions_value() -> None:
    days = [date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 3)]
    got = topdown_ml._by_date({date(2024, 1, 1): 10.0, date(2024, 1, 3): 30.0}, days)
    assert np.isnan(got[0]) and got[1] == 10.0 and got[2] == 10.0


# --- research 230: PCA residuals, a neural net, a top-tenth classifier ---------------------


def test_pca_residuals_remove_a_common_factor() -> None:
    from eulerlab.research import pca_residuals

    rng = np.random.default_rng(0)
    days = [date(2022, 1, 3) + __import__("datetime").timedelta(days=i) for i in range(400)]
    factor = rng.normal(0, 0.01, 400)
    beta = rng.uniform(0.5, 1.5, 60)
    own = rng.normal(0, 0.005, (400, 60))
    returns = factor[:, None] * beta[None, :] + own
    resid = pca_residuals.residuals(returns, days, k=1, window=250)
    later = ~np.isnan(resid[:, 0])
    assert later.sum() > 100 and not later[:250].any()
    # What is left is close to each stock's own part, not the common factor.
    r = resid[later]
    assert abs(np.corrcoef(r.mean(axis=1), factor[later])[0, 1]) < 0.3
    assert np.corrcoef(r[:, 0], own[later, 0])[0, 1] > 0.8
    sig = pca_residuals.signals(resid)
    assert set(sig) == {"resid_momentum", "resid_reversal_5d"}


def test_a_stock_without_a_sector_keeps_its_target() -> None:
    y = np.array([[0.01, 0.03, -0.02, 0.05]])
    groups = np.array([0, 0, -1, -1])
    got = combine.neutral_target(y, groups)
    assert np.allclose(got[0, :2], [-0.01, 0.01])
    assert np.allclose(got[0, 2:], [-0.02, 0.05])


def test_the_top_tenth_label_marks_each_sessions_best() -> None:
    y = np.array([np.arange(20, dtype=float), np.arange(20, dtype=float)[::-1]])
    top = topdown_ml._top(y)
    assert top[0, -2:].tolist() == [1.0, 1.0] and top[0].sum() == 2
    assert top[1, :2].tolist() == [1.0, 1.0]


@pytest.mark.parametrize("learner", ["mlp", "top_class"])
def test_the_net_and_the_classifier_find_the_planted_signal(learner: str) -> None:
    store = _store(_planted())
    ev = lang.Evaluator(store)
    y = combine.forward_returns(store, 1)
    panel = topdown_ml.stock_features(store, ev, SIGNALS)
    fit, folds = topdown_ml.walk_forward(
        store,
        y,
        {},
        panel,
        horizon=1,
        every=1,
        min_rows=500,
        learner=learner,  # type: ignore[arg-type]
    )
    ic = combine.information_coefficient(fit.values, y, 1)
    assert ic["mean_ic"] is not None and ic["mean_ic"] > 0.05
    assert folds and folds[0].importance


@pytest.mark.parametrize("variant", ["linear", "linear_pca"])
def test_a_book_of_named_signals_can_be_recorded(
    variant: topdown_ml.Variant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its inputs are names. Read as formulas they raised, so no run was ever stored
    (HISTORY 2026-12-23)."""
    from eulerlab.research import experiments

    rows: list[dict[str, Any]] = []

    def store_row(**kw: Any) -> str:
        rows.append(kw)
        return "id"

    monkeypatch.setattr(experiments, "record", store_row)
    data = _planted()
    made = fast_eval.FastEngine(data, fast_eval.Store(engine.Engine(data)))
    for universe in ("", "top1-250"):
        found = topdown_ml.run(made, SIGNALS, variant=variant, hold=5, universe=universe)
        assert combine.record(found, asked_by="test", formulas=SIGNALS) == "id"
    family = str(rows[0]["family"])
    assert "day_return" in family and family.endswith("learned") == (variant == "linear_pca")
    assert rows[0]["fingerprint"] != rows[1]["fingerprint"], "each universe is its own trial"
