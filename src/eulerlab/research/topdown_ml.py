"""Top-down machine learning for the stock research agent: market, then sector, then stock.

The stock research agent (ADR-222) adds fourteen stock signals with fixed linear
weights and has no view of the market or the sector. This module asks whether a
top-down model, in the sense the literature uses, earns more after costs:

    market     the state of the whole market, known at the previous close: its
               equal-weighted return over 1, 3, 12 and 24 months, its volatility,
               breadth, cross-sectional dispersion, India VIX, Nifty P/E, FII and
               DII cash flows, and India macro (CPI, IIP, WPI, repo, T-bill, bank
               credit, core sector) as known before 09:15 (`india_macro.signals`).
               Cooper, Gutierrez and Hameed (2004) find momentum pays only after
               the market has risen over two years; Daniel and Moskowitz (2016)
               find momentum crashes after a fall, in high volatility, in a rebound.
    sector     each sector's own return over 1, 6 and 12 months, its breadth and
               its dispersion, and a walk-forward sector model's forecast of the
               sector's next return. Moskowitz and Grinblatt (1999) find industry
               momentum explains much of stock momentum; Molchanov and Stangl
               (2023) find business-cycle sector rotation does not survive costs.
    stock      the agent's fourteen signals, ranked and z-scored per session as
               `combine` does, and each stock's six-month return against its
               sector's.
    model      gradient-boosted trees (scikit-learn's histogram booster), which
               Gu, Kelly and Xiu (2020) and Hanauer and Kalsbach (2023, emerging
               markets) find beat linear forecasts because they model
               interactions: here, a signal's weight that changes with the market.

Walk-forward and point in time: the models are refitted each January on sessions
whose targets closed before that January (`combine.walk_forward`'s rule, with
the holding period purged), and forecast that year. The forecast is put into
return units by a one-number fit on earlier out-of-sample forecasts, then traded
by the engine's own books, costs and checks exactly as `combine` trades its
linear forecast. Hyperparameters are fixed below and were not tuned (A-176).

Nothing here places an order, registers a hypothesis or reads the holdout.
"""

from __future__ import annotations

import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

import numpy as np

from eulerlab.features.formula import FormulaError
from eulerlab.research import combine, feature_registry, lang

Layer = Literal["market", "sector", "stock"]
Variant = Literal["linear", "ml_stock", "ml_topdown", "linear_pca", "mlp", "top_class", "ensemble"]
VARIANTS: tuple[Variant, ...] = ("linear", "ml_stock", "ml_topdown")
"""Research 229's three pre-registered books."""
ROUND_TWO: tuple[Variant, ...] = ("linear_pca", "mlp", "top_class", "ensemble")
"""Research 230's four pre-registered books: PCA residual signals, a neural net, a
top-tenth classifier, and the average of the three."""
LAYERS: tuple[Layer, ...] = ("market", "sector", "stock")
MIN_TRAIN_YEARS = 3
"""Years of history before the first forecast (750 sessions or so)."""
SAMPLE_EVERY = 5
"""Train on every fifth session: overlapping targets add rows, not information."""
SEED = 0
MIN_ROWS = 10_000
"""Training rows a fold needs before it forecasts."""

# ASSUMPTION: A-176 — the booster's settings were chosen once, by hand, for heavy
# regularisation on noisy returns, and were not tuned on the data.
BOOSTER: dict[str, Any] = {
    "max_iter": 200,
    "learning_rate": 0.05,
    "max_leaf_nodes": 15,
    "min_samples_leaf": 2000,
    "l2_regularization": 1.0,
    "early_stopping": False,
    "random_state": SEED,
}
SECTOR_BOOSTER: dict[str, Any] = {**BOOSTER, "min_samples_leaf": 200}

MACRO = (
    "cpi_yoy",
    "iip_yoy",
    "wpi_yoy",
    "repo_rate",
    "tbill_91d",
    "bank_credit_yoy",
    "core_yoy",
)
"""India macro series used as market features, each as known before 09:15 IST."""

Matrix = lang.Matrix


# --- features ----------------------------------------------------------------------------


def _value(ev: lang.Evaluator, text: str) -> Matrix:
    """A language-v2 expression's value, read at each session's open (so no look-ahead)."""
    return np.asarray(ev.value(lang.compile_text(text)), dtype=np.float64)


def _row_mean(x: Matrix) -> np.ndarray[Any, Any]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.asarray(np.nanmean(x, axis=1), dtype=np.float64)


def _row_std(x: Matrix) -> np.ndarray[Any, Any]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.asarray(np.nanstd(x, axis=1), dtype=np.float64)


def _rolling_std(x: np.ndarray[Any, Any], n: int) -> np.ndarray[Any, Any]:
    out = np.full(len(x), np.nan)
    for t in range(n, len(x) + 1):
        w = x[t - n : t]
        w = w[~np.isnan(w)]
        if len(w) > n // 2:
            out[t - 1] = float(w.std())
    return out


def _rolling_sum(x: np.ndarray[Any, Any], n: int) -> np.ndarray[Any, Any]:
    filled = np.nan_to_num(x)
    c = np.concatenate([[0.0], np.cumsum(filled)])
    out = np.full(len(x), np.nan)
    out[n - 1 :] = c[n:] - c[:-n]
    return out


def _by_date(series: Mapping[date, float], days: Sequence[date]) -> np.ndarray[Any, Any]:
    """The value known at the close before each session: the previous session's, carried."""
    out = np.full(len(days), np.nan)
    last = np.nan
    ordered = sorted(series.items())
    k = 0
    for t, day in enumerate(days):
        while k < len(ordered) and ordered[k][0] < day:
            last = ordered[k][1]
            k += 1
        out[t] = last
    return out


def index_series(days: Sequence[date]) -> dict[str, np.ndarray[Any, Any]]:
    """India VIX and Nifty 50 P/E at the close before each session (NSE index file, 2012 on)."""
    from eulerlab import market_context as mc

    try:
        found = mc.indices()
    except (OSError, ValueError):
        return {}
    out: dict[str, np.ndarray[Any, Any]] = {}
    vix = found.get("India VIX") or []
    if vix:
        out["vix"] = _by_date({r.day: r.close for r in vix}, days)
    nifty = found.get(mc.BENCHMARK) or []
    pe = {r.day: r.pe for r in nifty if r.pe}
    if pe:
        out["nifty_pe"] = _by_date({d: float(v) for d, v in pe.items() if v is not None}, days)
    return out


def macro_series(days: Sequence[date]) -> dict[str, np.ndarray[Any, Any]]:
    """Each India macro series as known before 09:15 IST on each session (release-timed)."""
    try:
        from eulerlab.india_macro import signals
    except ImportError:
        return {}
    out: dict[str, np.ndarray[Any, Any]] = {}
    for name in MACRO:
        try:
            got = signals.daily(name, list(days))
        except (OSError, ValueError, KeyError):
            continue
        out[f"macro_{name}"] = np.array([np.nan if v is None else float(v) for _, _, v in got])
    return out


def market_features(store: Any, ev: lang.Evaluator) -> dict[str, np.ndarray[Any, Any]]:
    """One value per session, from what was known at the previous close."""
    tradable = store.tradable
    daily = np.where(tradable, _value(ev, "delay(day_return, 1)"), np.nan)
    mkt = _row_mean(daily)
    out: dict[str, np.ndarray[Any, Any]] = {
        "mkt_ret_21": _rolling_sum(mkt, 21),
        "mkt_ret_63": _rolling_sum(mkt, 63),
        "mkt_ret_250": _rolling_sum(mkt, 250),
        "mkt_ret_500": _rolling_sum(mkt, 500),
        "mkt_vol_20": _rolling_std(mkt, 20),
        "mkt_vol_120": _rolling_std(mkt, 120),
        "mkt_dispersion_21": _rolling_sum(_row_std(daily), 21) / 21,
    }
    r126 = np.where(tradable, _value(ev, "delay(ret(126), 1)"), np.nan)
    with np.errstate(invalid="ignore"):
        out["mkt_breadth_126"] = _row_mean(np.where(np.isnan(r126), np.nan, (r126 > 0) * 1.0))
    out["mkt_vol_ratio"] = out["mkt_vol_20"] / out["mkt_vol_120"]
    for name in ("fii_net", "dii_net"):
        try:
            flow = _row_mean(_value(ev, f"delay(ts_mean({name}, 20), 1)"))
        except (KeyError, FormulaError, ValueError):
            continue
        out[f"{name}_20"] = flow
    out.update(index_series(store.days))
    out.update(macro_series(store.days))
    return out


def _group_stat(x: Matrix, groups: np.ndarray[Any, Any], stat: str) -> Matrix:
    """Each stock's sector's mean (or std) of `x` that session; NaN where the sector is unknown."""
    out = np.full_like(x, np.nan)
    for g in np.unique(groups):
        if g < 0:
            continue
        cols = groups == g
        block = x[:, cols]
        value = _row_mean(block) if stat == "mean" else _row_std(block)
        out[:, cols] = value[:, None]
    return out


def sector_features(store: Any, ev: lang.Evaluator) -> dict[str, Matrix]:
    """Per stock-session, its sector's state, and the stock against its sector."""
    groups = store.groups()
    tradable = store.tradable
    out: dict[str, Matrix] = {}
    for n in (21, 126, 250):
        r = np.where(tradable, _value(ev, f"delay(ret({n}), 1)"), np.nan)
        out[f"sec_ret_{n}"] = _group_stat(r, groups, "mean")
        if n == 126:
            with np.errstate(invalid="ignore"):
                up = np.where(np.isnan(r), np.nan, (r > 0) * 1.0)
            out["sec_breadth_126"] = _group_stat(up, groups, "mean")
            out["sec_dispersion_126"] = _group_stat(r, groups, "std")
            out["stock_vs_sector_126"] = r - out["sec_ret_126"]
    return out


def stock_features(
    store: Any, ev: lang.Evaluator, formulas: Mapping[str, str]
) -> dict[str, Matrix]:
    """The agent's signals as `combine` sees them: ranked and z-scored per session."""
    tradable = store.tradable
    return {
        name: combine._z(np.where(tradable, _value(ev, text), np.nan))
        for name, text in formulas.items()
    }


def restrict_to_top(store: Any, n: int, skip: int = 0) -> None:
    """Keep only the tradable stocks ranked `skip + 1` to `n` by 20-session mean traded value,
    as known at the previous close, on each session: the "top 250" universe, or with
    `skip=100` the midcap band 101-250 (operator, 2026-12-17). Traded value stands in for
    market cap, which the data does not hold point in time."""
    ev = lang.Evaluator(store)
    value = _value(ev, "delay(ts_mean(traded_value, 20), 1)")
    tradable = store.tradable
    keep = np.zeros_like(tradable)
    for t in range(len(store.days)):
        v = np.where(tradable[t] & ~np.isnan(value[t]), value[t], -np.inf)
        top = np.argsort(-v, kind="stable")[skip:n]
        keep[t, top[np.isfinite(v[top])]] = True
    store.__dict__["tradable"] = keep


# --- the walk-forward booster ---------------------------------------------------------------


def _years(days: Sequence[date]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for i, d in enumerate(days):
        if i == 0 or d.year != days[i - 1].year:
            out.append((i, i))
        out[-1] = (out[-1][0], i + 1)
    return out


def _design(
    t: np.ndarray[Any, Any],
    j: np.ndarray[Any, Any],
    market: Mapping[str, np.ndarray[Any, Any]],
    panel: Mapping[str, Matrix],
) -> np.ndarray[Any, Any]:
    """One row per (session t, stock j): market features, then panel features, as float32.
    Built only for the rows asked for, so a 20-year panel fits in memory."""
    x = np.empty((len(t), len(market) + len(panel)), dtype=np.float32)
    for c, v in enumerate(market.values()):
        x[:, c] = v[t]
    for c, m in enumerate(panel.values(), start=len(market)):
        x[:, c] = m[t, j]
    return x


@dataclass
class Fold:
    year: int
    trained_on: int
    rows: int
    scale: float
    importance: dict[str, float]


def _booster(settings: Mapping[str, Any]) -> Any:
    from sklearn.ensemble import HistGradientBoostingRegressor

    return HistGradientBoostingRegressor(**settings)


Learner = Literal["booster", "mlp", "top_class"]

# ASSUMPTION: A-178 — the neural net and classifier settings were chosen once, by hand,
# before any real-data run (research 230), and were not tuned.
MLP: dict[str, Any] = {
    "hidden_layer_sizes": (32, 16, 8),  # Gu, Kelly and Xiu's NN3 shape
    "alpha": 1e-3,
    "batch_size": 2048,
    "learning_rate_init": 1e-3,
    "max_iter": 15,
    "early_stopping": False,
    "shuffle": True,
}
MLP_SEEDS = (0, 1, 2)
"""A neural net's fit depends on its start; Gu, Kelly and Xiu average several."""
TOP_SHARE = 0.1
"""The classifier learns whether a stock lands in the session's top tenth of returns."""
CLASSIFIER: dict[str, Any] = {**BOOSTER}


class _MLPEnsemble:
    """Several small nets from different seeds, averaged; missing inputs read as 0 (the mean
    of a z-score)."""

    def __init__(self) -> None:
        from sklearn.neural_network import MLPRegressor

        self.nets = [MLPRegressor(**MLP, random_state=s) for s in MLP_SEEDS]

    def fit(self, x: Any, y: Any) -> _MLPEnsemble:
        import warnings as w

        from sklearn.exceptions import ConvergenceWarning

        with w.catch_warnings():
            w.simplefilter("ignore", ConvergenceWarning)
            for net in self.nets:
                net.fit(np.nan_to_num(x), y)
        return self

    def predict(self, x: Any) -> Any:
        return np.mean([net.predict(np.nan_to_num(x)) for net in self.nets], axis=0)


class _TopClassifier:
    """The probability of landing in the session's top tenth, as a score."""

    def __init__(self) -> None:
        from sklearn.ensemble import HistGradientBoostingClassifier

        self.model = HistGradientBoostingClassifier(**CLASSIFIER)

    def fit(self, x: Any, y: Any) -> _TopClassifier:
        self.model.fit(x, y)
        return self

    def predict(self, x: Any) -> Any:
        return self.model.predict_proba(x)[:, 1] - TOP_SHARE


def _learner(kind: Learner, settings: Mapping[str, Any]) -> Any:
    if kind == "mlp":
        return _MLPEnsemble()
    if kind == "top_class":
        return _TopClassifier()
    return _booster(settings)


def _top(y: Matrix) -> Matrix:
    """1 where the stock's return is in its session's top `TOP_SHARE`, else 0; NaN kept."""
    r = lang._rank(y)  # (0, 1] within each session
    with np.errstate(invalid="ignore"):
        return np.where(np.isnan(y), np.nan, (r > 1 - TOP_SHARE) * 1.0)


def walk_forward(
    store: Any,
    y: Matrix,
    market: Mapping[str, np.ndarray[Any, Any]],
    panel: Mapping[str, Matrix],
    *,
    horizon: int,
    min_years: int = MIN_TRAIN_YEARS,
    every: int = SAMPLE_EVERY,
    settings: Mapping[str, Any] = BOOSTER,
    min_rows: int = MIN_ROWS,
    learner: Learner = "booster",
) -> tuple[combine.Forecast, list[Fold]]:
    """Refit each January on what had closed before it; forecast that year in return units."""
    days = store.days
    tradable = store.tradable
    names = [*market, *panel]
    z_y = _top(y) if learner == "top_class" else combine._z(y)
    values = np.full(y.shape, np.nan)
    oos_pred: list[np.ndarray[Any, Any]] = []
    oos_true: list[np.ndarray[Any, Any]] = []
    folds: list[Fold] = []
    first = -1
    years = _years(days)
    start_year = days[0].year + min_years
    for start, end in years:
        if days[start].year < start_year:
            continue
        cut = start - horizon + 1
        if cut <= 0:
            continue
        sessions = np.arange(0, cut, every)
        rows = tradable[sessions] & ~np.isnan(z_y[sessions])
        ti, ji = np.nonzero(rows)
        ti = sessions[ti]
        if len(ti) < min_rows:
            continue
        x = _design(ti, ji, market, panel)
        target = z_y[ti, ji]
        # A column with no value yet (VIX before 2012, macro before its first release) is
        # left out of this fold rather than learned as "always missing".
        cols = np.flatnonzero(~np.all(np.isnan(x), axis=0))
        x = x[:, cols]
        model = _learner(learner, settings)
        model.fit(x, target)
        bt, bj = np.nonzero(tradable[start:end])
        bt = bt + start
        pred = np.full(y.shape, np.nan)[start:end]
        if len(bt):
            pred[bt - start, bj] = model.predict(_design(bt, bj, market, panel)[:, cols])
        # Return units: the slope of realised returns on earlier out-of-sample forecasts
        # whose targets had closed; in-sample for the first year, which shrinks it (an
        # in-sample fit looks better than it is).
        if oos_pred:
            p, r = np.concatenate(oos_pred), np.concatenate(oos_true)
        else:
            p, r = model.predict(x), y[ti, ji]
        good = ~np.isnan(p) & ~np.isnan(r)
        den = float(p[good] @ p[good])
        scale = max(float(p[good] @ r[good]) / den, 0.0) if den > 0 else 0.0
        values[start:end] = pred * scale
        first = start if first < 0 else first
        # This year's forecasts feed later years' scale, but only those whose targets close
        # before next January: the last horizon - 1 sessions' targets are still open then.
        closed = max(end - horizon + 1 - start, 0)
        keep = ~np.isnan(pred[:closed]) & ~np.isnan(y[start : start + closed])
        oos_pred.append(pred[:closed][keep])
        oos_true.append(y[start : start + closed][keep])
        thin = slice(None, None, 50)
        folds.append(
            Fold(
                days[start].year,
                int(cut),
                len(ti),
                round(scale, 6),
                _importance(model, x[thin], target[thin], [names[c] for c in cols]),
            )
        )
    return combine.Forecast(values, first, [f.__dict__ for f in folds]), folds


def _importance(model: Any, x: Any, y: Any, names: Sequence[str]) -> dict[str, float]:
    """Permutation importance on a thinned training sample: which inputs the trees lean on."""
    from sklearn.inspection import permutation_importance

    if len(x) < 100:
        return {}

    def corr(est: Any, xs: Any, ys: Any) -> float:
        p = est.predict(xs)
        return float(np.corrcoef(p, ys)[0, 1]) if np.std(p) > 0 else 0.0

    got = permutation_importance(model, x, y, scoring=corr, n_repeats=2, random_state=SEED)
    ranked = sorted(zip(names, got.importances_mean, strict=True), key=lambda kv: -kv[1])
    return {k: round(float(v), 5) for k, v in ranked[:12]}


def sector_forecast(
    store: Any,
    y: Matrix,
    market: Mapping[str, np.ndarray[Any, Any]],
    sector: Mapping[str, Matrix],
    *,
    horizon: int,
    min_rows: int = 1_000,
) -> Matrix:
    """The middle layer: a booster on one row per sector-session, forecasting the sector's
    mean forward return (net of the market's) from market and sector state. Out of sample
    only; broadcast back to each stock in the sector. NaN before its first year."""
    groups = store.groups()
    codes = [g for g in np.unique(groups) if g >= 0]
    if not codes:
        return np.full(y.shape, np.nan)
    first_col = {g: int(np.flatnonzero(groups == g)[0]) for g in codes}
    # One column per sector: the sector panel is constant across its stocks.
    sec_y = np.column_stack([_row_mean(y[:, groups == g]) for g in codes])
    sec_x = {k: np.column_stack([v[:, first_col[g]] for g in codes]) for k, v in sector.items()}

    class _Sectors:
        days = store.days
        symbols = codes
        tradable = ~np.isnan(sec_x["sec_ret_21"])

    found, _ = walk_forward(
        _Sectors(),
        sec_y,
        market,
        sec_x,
        horizon=horizon,
        every=1,
        settings=SECTOR_BOOSTER,
        min_rows=min_rows,
    )
    out = np.full(y.shape, np.nan)
    for k, g in enumerate(codes):
        out[:, groups == g] = found.values[:, k][:, None]
    return out


# --- the book ------------------------------------------------------------------------------


def forecast(
    store: Any, formulas: Mapping[str, str], *, variant: Variant, horizon: int, warm: int
) -> tuple[combine.Forecast, tuple[str, ...], list[Fold]]:
    """One variant's walk-forward forecast in return units, and the names of its inputs."""
    ev = lang.Evaluator(store)
    groups = store.groups()
    if variant in ROUND_TWO:
        return _round_two(store, ev, formulas, variant=variant, horizon=horizon, warm=warm)
    if variant == "linear":
        trees = [lang.compile_text(feature_registry.expand(t)) for t in formulas.values()]
        fit = combine.walk_forward(
            store, trees, horizon=horizon, min_train=warm, names=tuple(formulas)
        )
        return fit, tuple(formulas), []
    y = combine.forward_returns(store, horizon)
    panel = stock_features(store, ev, formulas)
    market: dict[str, np.ndarray[Any, Any]] = {}
    if variant == "ml_stock":
        # As the linear book: the target net of the sector, so only stock selection counts.
        y = combine.neutral_target(y, groups)
    else:
        market = market_features(store, ev)
        sector = sector_features(store, ev)
        panel = {**panel, **sector}
        panel["sector_forecast"] = sector_forecast(store, y, market, sector, horizon=horizon)
    fit, folds = walk_forward(store, y, market, panel, horizon=horizon)
    return fit, (*market, *panel), folds


_MEMO: dict[tuple[int, str, int], tuple[combine.Forecast, tuple[str, ...], list[Fold]]] = {}
"""Round-two forecasts by (store, variant, horizon), so the ensemble reuses its parts."""


def _round_two(
    store: Any,
    ev: lang.Evaluator,
    formulas: Mapping[str, str],
    *,
    variant: Variant,
    horizon: int,
    warm: int,
) -> tuple[combine.Forecast, tuple[str, ...], list[Fold]]:
    """Research 230: the 14 signals plus two PCA-residual signals, through a linear IC fit, a
    neural net, or a top-tenth classifier; or the average of those three forecasts."""
    from eulerlab.research import pca_residuals

    key = (id(store), variant, horizon)
    if key in _MEMO:
        return _MEMO[key]
    if variant == "ensemble":
        parts = [
            _round_two(store, ev, formulas, variant=v, horizon=horizon, warm=warm)
            for v in ("linear_pca", "mlp", "top_class")
        ]
        stacked = np.stack([p[0].values for p in parts])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            values = np.where(np.isnan(stacked).any(axis=0), np.nan, stacked.mean(axis=0))
        first = max(p[0].first for p in parts)
        values[:first] = np.nan
        joined: tuple[combine.Forecast, tuple[str, ...], list[Fold]] = (
            combine.Forecast(values, first, []),
            ("ensemble", *parts[0][1]),
            [],
        )
        _MEMO[key] = joined
        return joined
    panel = stock_features(store, ev, formulas)
    resid = pca_residuals.build(store)
    panel.update({k: combine._z(np.where(store.tradable, v, np.nan)) for k, v in resid.items()})
    names = tuple(panel)
    if variant == "linear_pca":
        fit = combine.walk_forward_z(
            store, np.stack(list(panel.values())), horizon=horizon, min_train=warm, names=names
        )
        got: tuple[combine.Forecast, tuple[str, ...], list[Fold]] = (fit, names, [])
    else:
        # As the linear book: the target net of the sector, so only stock selection counts.
        y = combine.forward_returns(store, horizon)
        groups = store.groups()
        y = combine.neutral_target(y, groups)
        learner: Learner = "mlp" if variant == "mlp" else "top_class"
        fit, folds = walk_forward(store, y, {}, panel, horizon=horizon, learner=learner)
        got = (fit, names, folds)
    _MEMO[key] = got
    return got


def run(
    engine: Any,
    formulas: Mapping[str, str],
    *,
    variant: Variant,
    kind: combine.Kind = "swing",
    hold: int = 20,
    prices: Any = None,
    universe: str = "",
) -> dict[str, Any]:
    """Fit one book (linear baseline, stock-only ML, or top-down ML) and screen it twice:
    at official fills, and with spread and impact when `prices` is given.

    Every variant starts forecasting in the same year, so the screens cover the same
    sessions. `universe` names a restricted one, so that its screens count as their own trials."""
    store = engine.store
    horizon = 1 if kind == "intraday" else hold + 1
    first_year = store.days[0].year + MIN_TRAIN_YEARS
    warm = next(i for i, d in enumerate(store.days) if d.year >= first_year)
    fit, inputs, folds = forecast(store, formulas, variant=variant, horizon=horizon, warm=warm)
    if fit.first < 0:
        msg = "not enough history to fit"
        raise ValueError(msg)
    method = {"linear": "ic", "linear_pca": "ic+pca"}.get(variant, f"ml:{variant}") + (
        f"@{universe}" if universe else ""
    )
    rule = combine.Combined(kind, hold, store.days[fit.first], inputs, method, 0.0, warm)
    found = combine.screen_book(engine, fit, rule, kind)
    if prices is not None:
        found["realistic"] = combine.screen_book(engine, fit, rule, kind, prices)
    found["folds"] = [f.__dict__ for f in folds]
    found["ic"] = combine.information_coefficient(
        fit.values, combine.forward_returns(store, horizon), horizon
    )
    found["forecast"] = fit
    return found


def main(argv: Sequence[str] | None = None) -> int:
    """Run the pre-registered books (research 229's three, then research 230's four) on the
    discovery data and record each once in the experiment store (`combine.record`), so the bar
    counts them."""
    import argparse
    import json

    from eulerlab import constitution
    from eulerlab.intraday import fill_price
    from eulerlab.research import agent_tools, stock_research

    parser = argparse.ArgumentParser(prog="make topdown-ml", description=__doc__)
    parser.add_argument("--variant", action="append", choices=[*VARIANTS, *ROUND_TWO], default=[])
    parser.add_argument("--no-record", action="store_true", help="screen only; record nothing")
    parser.add_argument("--top", type=int, default=0, help="only the N most traded stocks")
    parser.add_argument("--skip", type=int, default=0, help="leave out the first SKIP of those")
    args = parser.parse_args(argv)
    engine = agent_tools.discovery_engine(constitution.load().periods.discovery_end)
    if args.top:
        restrict_to_top(getattr(engine, "store"), args.top, args.skip)  # noqa: B009 - a FastEngine
    formulas = {s.name: s.formula() for s in stock_research.load_settings().signals}
    prices = fill_price.PriceModel(engine.data)
    universe = f"top{args.skip + 1}-{args.top}" if args.top else ""
    out: dict[str, Any] = {}
    for variant in args.variant or (*VARIANTS, *ROUND_TWO):
        found = run(engine, formulas, variant=variant, prices=prices, universe=universe)
        row = (
            None
            if args.no_record
            else combine.record(found, asked_by="operator", formulas=formulas)
        )
        out[variant] = {
            "experiment": row,
            "official": combine.summary(found),
            "realistic": combine.summary(found["realistic"]),
            "ic": found["ic"],
        }
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
