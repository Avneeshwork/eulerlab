"""Statistical factors by PCA, and each stock's return net of them (research 230).

Avellaneda and Lee (2010) take the leading principal components of a year of
daily returns as the market's statistical factors, and trade each stock's
return net of them (its residual). Blitz, Huij and Martens (2011) rank stocks
on residual returns instead of total returns, and find momentum earns about
twice the risk-adjusted return, more steadily. This module builds the residuals
point in time and two signals from them.

    loadings   at each month's first session s: the top `K` principal components
               of the stocks' daily returns over the `WINDOW` sessions before s
               (each stock standardised; a stock needs `MIN_DAYS` returns there),
               and each stock's loading on them by least squares
    factors    each session: the factor returns that best explain that session's
               cross-section of returns given the month's loadings
    residual   each stock's return less its loadings times the factor returns

Row t of every matrix here uses returns through the close before session t
(`delay(day_return, 1)`), so a signal read at row t is known at t's open.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from eulerlab.research import lang

K = 5
WINDOW = 250
MIN_DAYS = 200
# ASSUMPTION: A-177 — five factors over 250 sessions, refitted monthly, were chosen by hand
# from Avellaneda and Lee's set-up (15 factors on about 1,400 US stocks, 252 days), scaled
# down for a smaller universe; not tuned.

Matrix = lang.Matrix


def _months(days: Any) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for i, d in enumerate(days):
        if i == 0 or (d.year, d.month) != (days[i - 1].year, days[i - 1].month):
            out.append((i, i))
        out[-1] = (out[-1][0], i + 1)
    return out


def residuals(returns: Matrix, days: Any, k: int = K, window: int = WINDOW) -> Matrix:
    """Each stock-session's return net of the PCA factors fitted on the window before its month.
    `returns[t]` must already be known at t's open. NaN where the stock had too few returns."""
    out = np.full(returns.shape, np.nan)
    for start, end in _months(days):
        if start < window:
            continue
        past = returns[start - window : start]
        have = (~np.isnan(past)).sum(axis=0) >= MIN_DAYS
        if have.sum() <= k * 4:
            continue
        x = np.nan_to_num(past[:, have])
        mean, std = x.mean(axis=0), x.std(axis=0)
        std[std == 0] = 1.0
        _, _, vt = np.linalg.svd((x - mean) / std, full_matrices=False)
        factors = ((x - mean) / std) @ vt[:k].T  # (window, k) factor returns
        loadings, *_ = np.linalg.lstsq(factors, x - mean, rcond=None)  # (k, stocks)
        b = loadings.T  # (stocks, k)
        cols = np.flatnonzero(have)
        for t in range(start, end):
            r = returns[t, cols]
            ok = ~np.isnan(r)
            if ok.sum() <= k * 4:
                continue
            f, *_ = np.linalg.lstsq(b[ok], r[ok] - mean[ok], rcond=None)
            out[t, cols[ok]] = r[ok] - mean[ok] - b[ok] @ f
    return out


def _rolling(x: Matrix, n: int, fn: str) -> Matrix:
    out = np.full(x.shape, np.nan)
    filled = np.nan_to_num(x)
    count = np.cumsum(np.vstack([np.zeros((1, x.shape[1])), ~np.isnan(x)]), axis=0)
    total = np.cumsum(np.vstack([np.zeros((1, x.shape[1])), filled]), axis=0)
    sq = np.cumsum(np.vstack([np.zeros((1, x.shape[1])), filled * filled]), axis=0)
    for t in range(n - 1, len(x)):
        c = count[t + 1] - count[t + 1 - n]
        s = total[t + 1] - total[t + 1 - n]
        enough = c >= n * 0.8
        if fn == "sum":
            out[t] = np.where(enough, s, np.nan)
        else:
            v = (sq[t + 1] - sq[t + 1 - n]) / np.maximum(c, 1) - (s / np.maximum(c, 1)) ** 2
            out[t] = np.where(enough, np.sqrt(np.maximum(v, 0)), np.nan)
    return out


def signals(resid: Matrix) -> dict[str, Matrix]:
    """Residual momentum (12-1 months, per unit of residual volatility, Blitz-Huij-Martens) and
    residual 5-day reversal (Avellaneda-Lee's mean reversion), each read at the session's open."""
    year = _rolling(resid, 250, "sum")
    month = _rolling(resid, 21, "sum")
    vol = _rolling(resid, 250, "std")
    with np.errstate(invalid="ignore", divide="ignore"):
        momentum = np.where(vol > 0, (year - month) / (vol * np.sqrt(229)), np.nan)
    return {"resid_momentum": momentum, "resid_reversal_5d": -_rolling(resid, 5, "sum")}


def build(store: Any) -> dict[str, Matrix]:
    """The two residual signals on a research store, from the tradable stocks' returns."""
    ev = lang.Evaluator(store)
    r = np.where(
        store.tradable, np.asarray(ev.value(lang.compile_text("delay(day_return, 1)"))), np.nan
    )
    return signals(residuals(np.asarray(r, dtype=np.float64), store.days))
