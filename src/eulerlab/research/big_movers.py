"""Which NSE stocks will move 10% or more tomorrow? (research 236, ADR-228)

Operator, 2026-12-17: "everyday some stocks move 10-15% ... what can be earlier
signal ... build some model which analyze by what behaviour we can predict
their move"; then "ok we will take trade on day before". So the trade is
entered at today's close and held to tomorrow's close, and every input must be
known by about 15:25 today.

**Labels.** Tomorrow's close over today's close, from the raw price panel. A
session where a corporate action goes ex is dropped: the factor store
(`derived/price_factors.jsonl`) names the ex-date, and a move whose open gap
sits on a common split or bonus ratio is dropped as a likely action the store
lacks (A-180). `up` is +10% or more, `down` is -10% or less. They are two
separate models, because direction is what a trade needs.

**When each input is known.** Two kinds:

- ``close``: today's own prices and volume, known live at about 15:25 (the
  close itself is the 15:00-15:30 average, so an entry at 15:25 sees a price
  close to it; A-181).
- ``evening``: anything NSE publishes after the close: delivery, F&O open
  interest, the trade-for-trade list for tomorrow. These are lagged one
  session, so today's row reads yesterday's evening files.

Results announcements carry their own `knowledge_time`; only those known
before 15:25 today count (`results_today`, `days_since_results`).

**Testing.** Walk-forward, refitted each January on every earlier year, one
session embargo. Discovery years are 2017-2023 (the constitution's
`discovery_end`); 2024-2025 are read once after the spec is frozen
(`--selection`), 2026 is the forward test and is never read here except to
rank tonight's list. Everything is scored against the base rate.

`make big-movers` writes `derived/big_movers.json`: the walk-forward report
and tonight's ranked lists.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

from eulerlab import constitution
from eulerlab.costs.model import round_trip
from eulerlab.costs.schedule import Segment
from eulerlab.paths import data_path

SEED = 20261217
THRESHOLD = 0.10
MIN_TURNOVER = 1e7
"""₹1 crore 20-session mean traded value, the project's liquidity floor (ADR-112)."""
MIN_PRICE = 20.0
_PERIODS = constitution.load().periods
DISCOVERY_END = _PERIODS.discovery_end
SELECTION_END = _PERIODS.backtest_end
"""Discovery to `discovery_end`; 2024-2025 read once; the forward test never (constitution)."""
FIRST_TEST_YEAR = 2017
TRADE_VALUE = 100_000.0
SLIPPAGE_BPS = 10.0
"""Per side, on top of charges: a 15:25 entry and a closing-session exit (A-181)."""
TOP_K = (5, 10, 20)

Side = Literal["up", "down"]
SIDES: tuple[Side, ...] = ("up", "down")

# Common bonus and split ratios (new price over old): 1:2, 1:3, 1:5 and 1:10 bonuses,
# 1:1 and 2:1 bonuses, 1:2, 2:5, 1:5 and 1:10 splits. Not 0.8, 0.9 or 0.95: those
# are where a stock opens locked at its lower band, and a first version that
# matched any ratio a/(a+b) dropped about 14,000 real crash days (HISTORY).
_ACTION_RATIOS = (2 / 3, 3 / 4, 5 / 6, 10 / 11, 1 / 2, 1 / 3, 2 / 5, 1 / 5, 1 / 10)
_ACTION_TOL = 0.002
MAX_GAP = 0.30
"""An open more than 30% from the previous close is taken as a corporate action
(demerger, special dividend, relisting): NSE price bands stop at 20% (A-180)."""


@dataclass(frozen=True)
class Feature:
    name: str
    known: Literal["close", "evening", "event"]
    why: str


FEATURES: tuple[Feature, ...] = (
    # Today's move and its shape (Lee 2012: jumps cluster; Savor 2012).
    Feature("r1", "close", "today's return"),
    Feature("abs_r1", "close", "size of today's move"),
    Feature("gap1", "close", "today's open gap"),
    Feature("intraday1", "close", "today's open-to-close return"),
    Feature("close_loc", "close", "where today closed in its range (1 = at the high)"),
    Feature("range_atr", "close", "today's range over its 20-session average"),
    Feature("upper_lock", "close", "closed at the high, up 4.9% or more: a likely upper circuit"),
    Feature("lower_lock", "close", "closed at the low, down 4.9% or more: a likely lower circuit"),
    Feature("r5", "close", "five-session return"),
    Feature("r20", "close", "20-session return"),
    Feature("r60", "close", "60-session return"),
    # Lottery and jump history (Bali, Cakici and Whitelaw 2011; Lee 2012).
    Feature("max20", "close", "largest daily return in 20 sessions"),
    Feature("min20", "close", "smallest daily return in 20 sessions"),
    Feature("big_up_60", "close", "sessions up 10% or more in the last 60"),
    Feature("big_dn_60", "close", "sessions down 10% or more in the last 60"),
    Feature("big_any_250", "close", "sessions moving 10% either way in the last 250"),
    Feature("max_abs_250", "close", "largest move in 250 sessions: a price-band proxy"),
    Feature("band_hits_60", "close", "sessions in 60 that closed within 0.1% of a 5/10/20% limit"),
    # Volatility, squeeze and expansion.
    Feature("vol5", "close", "five-session return volatility"),
    Feature("vol20", "close", "20-session return volatility"),
    Feature("vol60", "close", "60-session return volatility"),
    Feature("vol_ratio", "close", "vol5 over vol60: below 1 is a squeeze"),
    Feature("park20", "close", "20-session Parkinson high-low volatility"),
    # Volume and attention (Gervais, Kaniel and Mingelgrin 2001; Parthasarathy 2019).
    Feature("vol_surge", "close", "today's volume over its 20-session mean"),
    Feature("vol_surge5", "close", "five-session volume over its 60-session mean"),
    Feature("log_turnover", "close", "log 20-session mean traded value: size and liquidity"),
    Feature("log_price", "close", "log price"),
    Feature("dist_52w_high", "close", "close over the 250-session high"),
    Feature("dist_52w_low", "close", "close over the 250-session low"),
    Feature("new_20_high", "close", "closed at a 20-session high"),
    # Evening files, lagged one session.
    Feature("deliv_pct", "evening", "yesterday's delivery percentage"),
    Feature("deliv_ratio", "evening", "yesterday's delivery % over its 20-session mean"),
    Feature(
        "deliv_qty_surge", "evening", "yesterday's delivered quantity over its 20-session mean"
    ),
    Feature("t2t", "evening", "on the trade-for-trade list"),
    Feature("in_fo", "evening", "has F&O contracts"),
    Feature("oi_chg1", "evening", "yesterday's change in futures open interest"),
    Feature("oi_chg5", "evening", "five-session change in futures open interest"),
    # Results (Lee 2012: earnings releases predict jumps).
    Feature("results_today", "event", "results filed today before 15:25"),
    Feature("days_since_results", "event", "sessions since the last results filing known by 15:25"),
    # Market and sector, as at today's close.
    Feature("mkt_r1", "close", "Nifty 50 today"),
    Feature("small_r1", "close", "Nifty Smallcap 100 today"),
    Feature("vix", "close", "India VIX level"),
    Feature("vix_chg", "close", "India VIX change today"),
    Feature("sector_r1", "close", "mean return today of the stock's sector, itself excluded"),
    Feature("sector_movers", "close", "share of the sector moving 5% or more today"),
    Feature("mkt_movers", "close", "share of liquid stocks moving 5% or more today"),
    Feature("rel_r1", "close", "today's return over the sector's"),
    Feature("dow", "close", "weekday"),
)
FAMILIES: dict[str, tuple[str, ...]] = {
    "today's move": (
        "r1",
        "abs_r1",
        "gap1",
        "intraday1",
        "close_loc",
        "range_atr",
        "upper_lock",
        "lower_lock",
        "rel_r1",
    ),
    "trend and 52-week levels": (
        "r5",
        "r20",
        "r60",
        "dist_52w_high",
        "dist_52w_low",
        "new_20_high",
    ),
    "jump history and bands": (
        "max20",
        "min20",
        "big_up_60",
        "big_dn_60",
        "big_any_250",
        "max_abs_250",
        "band_hits_60",
    ),
    "volatility": ("vol5", "vol20", "vol60", "vol_ratio", "park20"),
    "volume, size and price": ("vol_surge", "vol_surge5", "log_turnover", "log_price"),
    "delivery, lists and F&O": (
        "deliv_pct",
        "deliv_ratio",
        "deliv_qty_surge",
        "t2t",
        "in_fo",
        "oi_chg1",
        "oi_chg5",
    ),
    "results": ("results_today", "days_since_results"),
    "market and sector": (
        "mkt_r1",
        "small_r1",
        "vix",
        "vix_chg",
        "sector_r1",
        "sector_movers",
        "mkt_movers",
        "dow",
    ),
}
"""Feature groups for the drop-one test (`family_test`)."""

NAMES: tuple[str, ...] = tuple(f.name for f in FEATURES)
assert sorted(sum(FAMILIES.values(), ())) == sorted(f.name for f in FEATURES)
CORE: tuple[str, ...] = tuple(f.name for f in FEATURES if f.known != "event")


# --- loading ------------------------------------------------------------------------------


def _dir(root: Path | None) -> Path:
    return root if root is not None else data_path("derived")


def load_prices(root: Path | None = None) -> pd.DataFrame:
    """Daily bars of NSE equity shares (ISIN INE...), sorted by symbol and day."""
    cache = _dir(root) / "big_movers_panel.parquet"
    source = _dir(root) / "price_panel.jsonl"
    if cache.exists() and cache.stat().st_mtime >= source.stat().st_mtime:
        frame = pd.read_parquet(cache)
    else:
        frame = pd.read_json(source, lines=True, dtype={"isin": str, "s": str})
        frame["d"] = pd.to_datetime(frame["d"])
        frame.to_parquet(cache)
    frame = frame[frame["isin"].astype(str).str.startswith("INE")]
    return frame.sort_values(["s", "d"]).reset_index(drop=True)


def load_action_days(root: Path | None = None) -> set[tuple[str, pd.Timestamp]]:
    """(10-character ISIN, ex-date) of every corporate action with a price factor."""
    out: set[tuple[str, pd.Timestamp]] = set()
    path = _dir(root) / "price_factors.jsonl"
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if abs(float(row["factor"]) - 1.0) < 1e-3:
            continue
        out.add((str(row["isin"])[:10], pd.Timestamp(str(row["event_time"])[:10])))
    return out


def load_delivery(root: Path | None = None) -> pd.DataFrame:
    """Per symbol and day: deliverable quantity and delivery %."""
    rows: list[tuple[pd.Timestamp, str, float, float]] = []
    path = _dir(root) / "delivery.jsonl"
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.startswith('{"d": "20') or line[7:11] < "2014":
                continue
            row = json.loads(line)
            day = pd.Timestamp(row["d"])
            for sym, vals in row["stocks"].items():
                if vals is None or len(vals) < 3 or vals[2] is None:
                    continue
                rows.append((day, sym, float(vals[1] or 0.0), float(vals[2])))
    return pd.DataFrame(rows, columns=["d", "s", "deliv_qty", "deliv_pct"])


def load_t2t(root: Path | None = None) -> set[tuple[str, pd.Timestamp]]:
    out: set[tuple[str, pd.Timestamp]] = set()
    path = _dir(root) / "trade_for_trade.jsonl"
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        day = pd.Timestamp(row["d"])
        out.update((s, day) for s in row.get("t2t", []))
    return out


def load_fo(root: Path | None = None) -> pd.DataFrame:
    rows: list[tuple[pd.Timestamp, str, float]] = []
    path = _dir(root) / "stock_fo_daily.jsonl"
    if not path.exists():
        return pd.DataFrame(columns=["d", "s", "oi"])
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        day = pd.Timestamp(row["d"])
        rows.extend((day, s, float(v)) for s, v in row.get("oi", {}).items() if v is not None)
    return pd.DataFrame(rows, columns=["d", "s", "oi"])


def load_results(root: Path | None = None) -> pd.DataFrame:
    """Results filings: symbol and the moment the market knew."""
    path = _dir(root) / "nse_earnings_announcements.jsonl"
    rows: list[tuple[str, pd.Timestamp]] = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row.get("symbol"):
                rows.append((str(row["symbol"]), pd.Timestamp(row["knowledge_time"])))
    return pd.DataFrame(rows, columns=["s", "known"])


def load_market(root: Path | None = None) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    path = _dir(root) / "index_history.jsonl"
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            idx = row["indices"]

            def close(name: str, idx: dict[str, Any] = idx) -> float:
                val = (idx.get(name) or {}).get("c")
                return float(val) if val is not None else np.nan

            rows.append(
                {
                    "d": pd.Timestamp(row["d"]),
                    "nifty": close("Nifty 50"),
                    "small": close("Nifty Smallcap 100"),
                    "vix": close("India VIX"),
                }
            )
    frame = pd.DataFrame(rows).sort_values("d").drop_duplicates("d")
    frame["mkt_r1"] = frame["nifty"].pct_change()
    frame["small_r1"] = frame["small"].pct_change()
    frame["vix_chg"] = frame["vix"].diff()
    return frame[["d", "mkt_r1", "small_r1", "vix", "vix_chg"]]


def load_sectors(root: Path | None = None) -> dict[str, str]:
    """10-character ISIN to sector; a blank sector falls back to the broad group, then none."""
    path = _dir(root) / "sectors.json"
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {k[:10]: str(v.get("sector") or v.get("broad") or "") for k, v in raw.items()}


# --- features and labels ------------------------------------------------------------------


def likely_action(gap_ratio: pd.Series) -> pd.Series:
    """True where an open over the previous close sits on a split or bonus ratio."""
    arr = gap_ratio.to_numpy(dtype=float)
    hit = np.zeros(len(arr), dtype=bool)
    for ratio in _ACTION_RATIOS:
        hit |= np.abs(arr - ratio) <= _ACTION_TOL
    return pd.Series(hit, index=gap_ratio.index)


def _roll(g: Any, n: int, how: str, min_periods: int | None = None) -> pd.Series:
    r = g.rolling(n, min_periods=min_periods or max(2, n // 2))
    out = getattr(r, how)()
    return cast(pd.Series, out.reset_index(level=0, drop=True))


def build(
    prices: pd.DataFrame,
    *,
    actions: set[tuple[str, pd.Timestamp]] | None = None,
    delivery: pd.DataFrame | None = None,
    t2t: set[tuple[str, pd.Timestamp]] | None = None,
    fo: pd.DataFrame | None = None,
    results: pd.DataFrame | None = None,
    market: pd.DataFrame | None = None,
    sectors: dict[str, str] | None = None,
) -> pd.DataFrame:
    """One row per stock and session: the features known by 15:25 and tomorrow's labels.

    Rows are every session; the liquidity filter is a column (`eligible`) so a
    rolling window never skips a day."""
    df = prices[["s", "isin", "d", "o", "h", "l", "c", "v", "t"]].copy()
    df = df.sort_values(["s", "d"]).reset_index(drop=True)
    df["isin10"] = df["isin"].astype(str).str[:10]
    g = df.groupby("s", sort=False)
    prev_c = g["c"].shift(1)
    df["gap_ratio"] = df["o"] / prev_c
    # A stock locked at a band all day (high = low) is a real move, not an action.
    traded = df["h"] > df["l"]
    acted = (likely_action(df["gap_ratio"]) & traded) | ((df["gap_ratio"] - 1.0).abs() > MAX_GAP)
    if actions:
        keys = pd.Series(list(zip(df["isin10"], df["d"], strict=True)), index=df.index)
        acted |= keys.isin(actions)
    df["action"] = acted
    raw_r = df["c"] / prev_c - 1.0
    df["r1"] = raw_r.where(~acted)
    df["gap1"] = (df["gap_ratio"] - 1.0).where(~acted)
    df["intraday1"] = df["c"] / df["o"] - 1.0
    span = (df["h"] - df["l"]).replace(0.0, np.nan)
    df["close_loc"] = ((df["c"] - df["l"]) / span).fillna(0.5)
    df["abs_r1"] = df["r1"].abs()
    df["upper_lock"] = ((df["c"] >= df["h"]) & (df["r1"] >= 0.049)).astype(float)
    df["lower_lock"] = ((df["c"] <= df["l"]) & (df["r1"] <= -0.049)).astype(float)
    near_band = np.zeros(len(df), dtype=bool)
    for lim in (0.05, 0.10, 0.20):
        near_band |= (df["abs_r1"] - lim).abs().to_numpy() <= 0.001
    df["band_hit"] = near_band.astype(float)

    g = df.groupby("s", sort=False)
    gr = g["r1"]
    # Compounded returns ignore action days (their r1 is NaN, filled with 0).
    logr = np.log1p(df["r1"].fillna(0.0))
    df["_logr"] = logr
    gl = df.groupby("s", sort=False)["_logr"]
    for n in (5, 20, 60):
        df[f"r{n}"] = np.expm1(_roll(gl, n, "sum", n))
    df["max20"] = _roll(gr, 20, "max")
    df["min20"] = _roll(gr, 20, "min")
    df["_bu"] = (df["r1"] >= THRESHOLD).astype(float)
    df["_bd"] = (df["r1"] <= -THRESHOLD).astype(float)
    df["big_up_60"] = _roll(df.groupby("s", sort=False)["_bu"], 60, "sum", 20)
    df["big_dn_60"] = _roll(df.groupby("s", sort=False)["_bd"], 60, "sum", 20)
    df["_ba"] = df["_bu"] + df["_bd"]
    df["big_any_250"] = _roll(df.groupby("s", sort=False)["_ba"], 250, "sum", 60)
    df["max_abs_250"] = _roll(df.groupby("s", sort=False)["abs_r1"], 250, "max", 60)
    df["band_hits_60"] = _roll(df.groupby("s", sort=False)["band_hit"], 60, "sum", 20)
    df["vol5"] = _roll(gr, 5, "std", 4)
    df["vol20"] = _roll(gr, 20, "std")
    df["vol60"] = _roll(gr, 60, "std")
    df["vol_ratio"] = df["vol5"] / df["vol60"]
    hl = np.log(df["h"] / df["l"]) ** 2 / (4 * np.log(2))
    df["_hl"] = hl
    df["park20"] = np.sqrt(_roll(df.groupby("s", sort=False)["_hl"], 20, "mean"))
    df["_rng"] = (df["h"] - df["l"]) / df["c"]
    rng20 = _roll(df.groupby("s", sort=False)["_rng"], 20, "mean")
    df["range_atr"] = df["_rng"] / rng20
    gv = df.groupby("s", sort=False)["v"]
    v20 = _roll(gv, 20, "mean")
    v60 = _roll(gv, 60, "mean")
    df["vol_surge"] = df["v"] / v20
    df["vol_surge5"] = _roll(gv, 5, "mean", 4) / v60
    df["tv20"] = _roll(df.groupby("s", sort=False)["t"], 20, "mean", 10)
    df["log_turnover"] = np.log10(df["tv20"].clip(lower=1.0))
    df["log_price"] = np.log10(df["c"].clip(lower=0.01))
    # 52-week levels on raw prices would break across splits: use the compounded return path.
    df["_lvl"] = np.exp(gl.cumsum())
    gl2 = df.groupby("s", sort=False)["_lvl"]
    df["dist_52w_high"] = df["_lvl"] / _roll(gl2, 250, "max", 60)
    df["dist_52w_low"] = df["_lvl"] / _roll(gl2, 250, "min", 60)
    df["new_20_high"] = (df["_lvl"] >= _roll(gl2, 20, "max", 10) * 0.9999).astype(float)
    df["dow"] = df["d"].dt.dayofweek.astype(float)

    # Labels: tomorrow.
    g = df.groupby("s", sort=False)
    nxt_c = g["c"].shift(-1)
    nxt_o = g["o"].shift(-1)
    nxt_d = g["d"].shift(-1)
    nxt_action = g["action"].shift(-1).fillna(True).astype(bool)
    fwd = (nxt_c / df["c"] - 1.0).where(~nxt_action)
    df["fwd"] = fwd
    df["fwd_gap"] = (nxt_o / df["c"] - 1.0).where(~nxt_action)
    df["fwd_intraday"] = (nxt_c / nxt_o - 1.0).where(~nxt_action)
    df["next_d"] = nxt_d
    df["next_action"] = nxt_action & nxt_d.notna()
    df["up"] = (fwd >= THRESHOLD).astype(float).where(fwd.notna())
    df["down"] = (fwd <= -THRESHOLD).astype(float).where(fwd.notna())
    df["eligible"] = (df["tv20"] >= MIN_TURNOVER) & (df["c"] >= MIN_PRICE)
    # Closed at the day's high on a rise: possibly locked at its upper band, when
    # there is no seller at 15:25 and a buy order does not fill (A-184).
    # A day with high equal to low (a lock all session) counts: its close_loc is 0.5.
    df["buyable"] = ~((df["c"] >= df["h"]) & (df["r1"] > 0))

    df = _add_evening(df, delivery, t2t, fo)
    df = _add_results(df, results)
    df = _add_market(df, market, sectors or {})
    return df.drop(columns=[c for c in df.columns if c.startswith("_")])


def _add_evening(
    df: pd.DataFrame,
    delivery: pd.DataFrame | None,
    t2t: set[tuple[str, pd.Timestamp]] | None,
    fo: pd.DataFrame | None,
) -> pd.DataFrame:
    """Files published after the close, moved forward one session per stock."""
    if delivery is not None and len(delivery):
        df = df.merge(delivery, on=["s", "d"], how="left")
        g = df.groupby("s", sort=False)
        pct20 = _roll(g["deliv_pct"], 20, "mean", 5)
        qty20 = _roll(g["deliv_qty"], 20, "mean", 5)
        df["_dp"] = df["deliv_pct"]
        df["_dr"] = df["deliv_pct"] / pct20
        df["_dq"] = df["deliv_qty"] / qty20
        g = df.groupby("s", sort=False)
        df["deliv_pct"] = g["_dp"].shift(1)
        df["deliv_ratio"] = g["_dr"].shift(1)
        df["deliv_qty_surge"] = g["_dq"].shift(1)
        df = df.drop(columns=["deliv_qty"])
    else:
        for col in ("deliv_pct", "deliv_ratio", "deliv_qty_surge"):
            df[col] = np.nan
    if t2t:
        keys = pd.Series(list(zip(df["s"], df["d"], strict=True)), index=df.index)
        # The list for day d is NSE's for that session, published before it opens.
        df["t2t"] = keys.isin(t2t).astype(float)
        days = {d for _, d in t2t}
        df.loc[~df["d"].isin(days), "t2t"] = np.nan
    else:
        df["t2t"] = np.nan
    if fo is not None and len(fo):
        fo = fo.sort_values(["s", "d"])
        gf = fo.groupby("s", sort=False)["oi"]
        fo = fo.assign(_c1=gf.pct_change(), _c5=gf.pct_change(5))
        df = df.merge(fo[["s", "d", "_c1", "_c5", "oi"]], on=["s", "d"], how="left")
        g = df.groupby("s", sort=False)
        df["oi_chg1"] = g["_c1"].shift(1)
        df["oi_chg5"] = g["_c5"].shift(1)
        fo_days = set(fo["d"].unique())
        df["in_fo"] = g["oi"].shift(1).notna().astype(float)
        df.loc[~df["d"].isin(fo_days), "in_fo"] = np.nan
        df = df.drop(columns=["oi"])
    else:
        for col in ("oi_chg1", "oi_chg5", "in_fo"):
            df[col] = np.nan
    return df


ENTRY_CUTOFF = pd.Timedelta(hours=15, minutes=25)


def _add_results(df: pd.DataFrame, results: pd.DataFrame | None) -> pd.DataFrame:
    """`results_today`: a filing known after yesterday's 15:25 and by today's 15:25.
    `days_since_results`: sessions since the last filing known by today's 15:25.
    Both are blank outside the filings' coverage."""
    df["results_today"] = np.nan
    df["days_since_results"] = np.nan
    if results is None or not len(results):
        return df
    known = results["known"].dt.tz_localize(None) if results["known"].dt.tz else results["known"]
    # The session whose 15:25 cutoff a filing first beats.
    day = known.dt.normalize()
    after = (known - day) > ENTRY_CUTOFF
    sessions = np.sort(df["d"].unique())
    first = day + pd.to_timedelta(after.astype(int), unit="D")
    idx = np.searchsorted(sessions, first.to_numpy(), side="left")
    ok = idx < len(sessions)
    ev = pd.DataFrame({"s": results["s"][ok].to_numpy(), "d": sessions[idx[ok]]}).drop_duplicates()
    ev["_ev"] = 1.0
    lo, hi = ev["d"].min(), ev["d"].max()
    df = df.merge(ev, on=["s", "d"], how="left")
    cover = (df["d"] >= lo) & (df["d"] <= hi)
    df.loc[cover, "results_today"] = df.loc[cover, "_ev"].fillna(0.0)
    # Sessions since the last event: a per-stock counter that resets on an event day.
    df["_n"] = df.groupby("s", sort=False).cumcount()
    df["_last"] = df["_n"].where(df["_ev"] == 1.0)
    df["_last"] = df.groupby("s", sort=False)["_last"].ffill()
    df.loc[cover, "days_since_results"] = (df["_n"] - df["_last"])[cover]
    return df.drop(columns=["_ev", "_n", "_last"])


def _add_market(
    df: pd.DataFrame, market: pd.DataFrame | None, sectors: dict[str, str]
) -> pd.DataFrame:
    if market is not None and len(market):
        df = df.merge(market, on="d", how="left")
    else:
        for col in ("mkt_r1", "small_r1", "vix", "vix_chg"):
            df[col] = np.nan
    df["sector"] = df["isin10"].map(sectors).fillna("")
    elig = df["eligible"] & df["r1"].notna()
    base = df[elig].assign(_m=lambda x: (x["abs_r1"] >= 0.05).astype(float))
    keyed = base[base["sector"] != ""]
    sums = keyed.groupby(["d", "sector"]).agg(
        _sr=("r1", "sum"), _sm=("_m", "sum"), _sn=("r1", "size")
    )
    df = df.merge(sums, left_on=["d", "sector"], right_index=True, how="left")
    own = elig & (df["sector"] != "")
    own_r = df["r1"].where(own, 0.0)
    own_m = (df["abs_r1"] >= 0.05).astype(float).where(own, 0.0)
    n_other = df["_sn"] - own.astype(float)
    df["sector_r1"] = ((df["_sr"] - own_r) / n_other).where(n_other > 0)
    df["sector_movers"] = ((df["_sm"] - own_m) / n_other).where(n_other > 0)
    breadth = base.groupby("d")["_m"].mean().rename("mkt_movers")
    df = df.merge(breadth, left_on="d", right_index=True, how="left")
    # No sector: compared to the market (as the ML ranker thread does).
    df["sector_r1"] = df["sector_r1"].fillna(df["mkt_r1"])
    df["rel_r1"] = df["r1"] - df["sector_r1"]
    return df.drop(columns=["_sr", "_sm", "_sn"])


def load_all(root: Path | None = None) -> pd.DataFrame:
    """Every input from the data directory, built into one frame."""
    return build(
        load_prices(root),
        actions=load_action_days(root),
        delivery=load_delivery(root),
        t2t=load_t2t(root),
        fo=load_fo(root),
        results=load_results(root),
        market=load_market(root),
        sectors=load_sectors(root),
    )


# --- models and walk-forward -------------------------------------------------------------

Model = Literal["trees", "logistic", "regress"]


def make_model(kind: Model) -> Any:
    """Settings fixed before any real-data run (A-182); not tuned."""
    if kind == "trees":
        return HistGradientBoostingClassifier(
            max_iter=300,
            learning_rate=0.05,
            max_leaf_nodes=31,
            min_samples_leaf=400,
            l2_regularization=1.0,
            early_stopping=False,
            random_state=SEED,
        )
    if kind == "regress":
        # Tomorrow's return, clipped at the 20% band so a few relistings do not steer it.
        return HistGradientBoostingRegressor(
            loss="absolute_error",
            max_iter=300,
            learning_rate=0.05,
            max_leaf_nodes=31,
            min_samples_leaf=400,
            l2_regularization=1.0,
            early_stopping=False,
            random_state=SEED,
        )
    return LogisticRegression(C=0.1, max_iter=2000)


def _varies(col: pd.Series) -> bool:
    """A column a model can split on: not blank and not one value throughout."""
    vals = col.dropna()
    return bool(len(vals)) and bool(vals.min() != vals.max())


def _matrix(frame: pd.DataFrame, cols: Sequence[str], kind: Model) -> np.ndarray:
    x = frame[list(cols)].to_numpy(dtype=float)
    if kind == "logistic":
        # Ranks within the day, scaled to [-0.5, 0.5]; blanks at the middle.
        ranked = frame[list(cols)].groupby(frame["d"]).rank(pct=True) - 0.5
        x = ranked.fillna(0.0).to_numpy(dtype=float)
    return x


def walk_forward(
    df: pd.DataFrame,
    *,
    side: Side,
    kind: Model = "trees",
    cols: Sequence[str] = NAMES,
    first_year: int = FIRST_TEST_YEAR,
    last_day: date = DISCOVERY_END,
    buyable_only: bool = False,
) -> pd.DataFrame:
    """Out-of-sample probabilities: each year scored by a model fitted on every earlier
    eligible row, the last training session dropped (its label is in the test year)."""
    data = df[df["eligible"] & df[side].notna()]
    if buyable_only:
        data = data[data["buyable"]]
    data = data[data["d"] <= pd.Timestamp(last_day)]
    out: list[pd.DataFrame] = []
    last_year = min(int(data["d"].dt.year.max()), last_day.year)
    for year in range(first_year, last_year + 1):
        start = pd.Timestamp(year=year, month=1, day=1)
        train = data[data["d"] < start]
        if len(train):
            train = train[train["d"] < train["d"].max()]
        test = data[(data["d"] >= start) & (data["d"].dt.year == year)]
        if not len(test) or train[side].sum() < 20:
            continue
        # A field the training years never saw (filings start in 2021) is left out.
        use = [c for c in cols if _varies(train[c])]
        model = make_model(kind)
        if kind == "regress":
            model.fit(_matrix(train, use, kind), train["fwd"].clip(-0.2, 0.2).to_numpy())
            prob = model.predict(_matrix(test, use, kind))
        else:
            model.fit(_matrix(train, use, kind), train[side].to_numpy())
            prob = model.predict_proba(_matrix(test, use, kind))[:, 1]
        out.append(
            test[
                ["d", "s", "fwd", "fwd_gap", "fwd_intraday", "up", "down", "tv20", "c", "r1"]
            ].assign(p=prob, year=year)
        )
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def baseline(
    df: pd.DataFrame, *, side: Side, rule: str, last_day: date = DISCOVERY_END
) -> pd.DataFrame:
    """A one-line rule as a score, over the same rows the models are tested on."""
    data = df[df["eligible"] & df[side].notna()]
    data = data[(data["d"].dt.year >= FIRST_TEST_YEAR) & (data["d"] <= pd.Timestamp(last_day))]
    score = {
        "abs_r1": data["abs_r1"],
        "big_any_250": data["big_any_250"] + data["abs_r1"].fillna(0) / 10,
        "vol20": data["vol20"],
        "vol_surge": data["vol_surge"],
        "upper_lock": data["upper_lock"] + data["r1"].fillna(0) / 10,
        "lower_lock": data["lower_lock"] - data["r1"].fillna(0) / 10,
        "results_today": data["results_today"].fillna(0) + data["vol20"].fillna(0),
    }[rule]
    return cast(
        pd.DataFrame,
        data[["d", "s", "fwd", "fwd_gap", "fwd_intraday", "up", "down", "tv20", "c", "r1"]].assign(
            p=score.fillna(-1.0).to_numpy(), year=data["d"].dt.year
        ),
    )


# --- scoring ------------------------------------------------------------------------------


def score(preds: pd.DataFrame, side: Side) -> dict[str, Any]:
    """Ranking quality against the base rate."""
    y = preds[side].to_numpy()
    p = preds["p"].to_numpy()
    out: dict[str, Any] = {
        "rows": len(preds),
        "sessions": int(preds["d"].nunique()),
        "events": int(y.sum()),
        "base_rate": float(y.mean()),
        "auc": float(roc_auc_score(y, p)) if 0 < y.sum() < len(y) else None,
        "avg_precision": float(average_precision_score(y, p)) if y.sum() else None,
    }
    ranked = preds.assign(_rk=preds.groupby("d")["p"].rank(ascending=False, method="first"))
    per_day_events = preds.groupby("d")[side].sum()
    for k in TOP_K:
        top = ranked[ranked["_rk"] <= k]
        hits = top.groupby("d")[side].sum()
        out[f"precision_at_{k}"] = float(top[side].mean())
        out[f"lift_at_{k}"] = float(top[side].mean() / y.mean()) if y.mean() else None
        out[f"recall_at_{k}"] = (
            float(hits.sum() / per_day_events.sum()) if per_day_events.sum() else None
        )
        out[f"days_with_a_hit_at_{k}"] = float((hits > 0).mean())
    by_year: dict[str, Any] = {}
    for year, grp in ranked.groupby("year"):
        top = grp[grp["_rk"] <= 10]
        yy = grp[side].to_numpy()
        by_year[str(year)] = {
            "base_rate": float(yy.mean()),
            "precision_at_10": float(top[side].mean()),
            "auc": float(roc_auc_score(yy, grp["p"])) if 0 < yy.sum() < len(yy) else None,
        }
    out["by_year"] = by_year
    return out


def cost_rate(day: date, price: float = 500.0) -> float:
    """Delivery round trip of ₹1 lakh as a fraction, charges only (plus DP, ₹15.93)."""
    qty = max(1, int(TRADE_VALUE // price))
    cb = round_trip(
        trade_date=day,
        segment=Segment.EQUITY_DELIVERY,
        entry_price=Decimal(str(price)),
        exit_price=Decimal(str(price)),
        quantity=qty,
    )
    total = float(cb.brokerage + cb.stt + cb.stamp_duty + cb.exchange_txn + cb.sebi_fee + cb.gst)
    return (total + 15.93) / (qty * price)


def trade_check(
    preds: pd.DataFrame, *, k: int = 10, slippage_bps: float = SLIPPAGE_BPS
) -> dict[str, Any]:
    """Buy the top `k` by up-probability at today's close, sell at tomorrow's close.

    Net of delivery charges and `slippage_bps` a side. Long only: an overnight
    short in cash shares is not possible (A-183)."""
    ranked = preds.assign(_rk=preds.groupby("d")["p"].rank(ascending=False, method="first"))
    top = ranked[ranked["_rk"] <= k].copy()
    rates = {y: cost_rate(date(int(y), 6, 30)) for y in top["year"].unique()}
    top["net"] = top["fwd"] - top["year"].map(rates) - 2 * slippage_bps / 1e4
    daily = top.groupby("d")["net"].mean()
    sharpe = float(daily.mean() / daily.std() * np.sqrt(250)) if daily.std() > 0 else None
    by_year = {
        str(y): {"mean_net_bps": float(g["net"].mean() * 1e4), "hit_10pct": float(g["up"].mean())}
        for y, g in top.groupby("year")
    }
    return {
        "k": k,
        "trades": len(top),
        "mean_gross_bps": float(top["fwd"].mean() * 1e4),
        "mean_net_bps": float(top["net"].mean() * 1e4),
        "median_net_bps": float(top["net"].median() * 1e4),
        "win_rate": float((top["net"] > 0).mean()),
        "mean_gap_bps": float(top["fwd_gap"].mean() * 1e4),
        "mean_intraday_bps": float(top["fwd_intraday"].mean() * 1e4),
        "daily_sharpe": sharpe,
        "by_year": by_year,
    }


def importance(
    df: pd.DataFrame, *, side: Side, cols: Sequence[str] = NAMES, last_day: date = DISCOVERY_END
) -> dict[str, float]:
    """Permutation importance (drop in average precision) on the last discovery year,
    for a model fitted on the years before it."""
    from sklearn.inspection import permutation_importance

    data = df[df["eligible"] & df[side].notna() & (df["d"] <= pd.Timestamp(last_day))]
    start = pd.Timestamp(year=last_day.year, month=1, day=1)
    train = data[data["d"] < start]
    test = data[data["d"] >= start]
    model = make_model("trees").fit(train[list(cols)].to_numpy(float), train[side].to_numpy())
    res = permutation_importance(
        model,
        test[list(cols)].to_numpy(float),
        test[side].to_numpy(),
        scoring="average_precision",
        n_repeats=3,
        random_state=SEED,
    )
    pairs = sorted(zip(cols, res.importances_mean, strict=True), key=lambda kv: -kv[1])
    return {name: float(val) for name, val in pairs}


def family_test(
    df: pd.DataFrame,
    *,
    side: Side,
    train_end: date = date(2021, 12, 31),
    last_day: date = DISCOVERY_END,
) -> dict[str, Any]:
    """Fit on sessions to `train_end`, test on the rest of discovery: the full model, the
    model without each family, and each family alone. Average precision and top-10 hits.
    Trained to 2021 by default so the results and F&O fields (from July 2021) are seen."""
    data = df[df["eligible"] & df[side].notna() & (df["d"] <= pd.Timestamp(last_day))]
    train = data[data["d"] < pd.Timestamp(train_end)]
    test = data[data["d"] > pd.Timestamp(train_end)]

    def fit(cols: Sequence[str]) -> dict[str, float] | None:
        use = [c for c in cols if _varies(train[c])]
        if not use:
            return None
        model = make_model("trees").fit(train[use].to_numpy(float), train[side].to_numpy())
        p = model.predict_proba(test[use].to_numpy(float))[:, 1]
        res = score(test[["d", side]].assign(p=p, year=test["d"].dt.year), side)
        return {
            "avg_precision": res["avg_precision"],
            "auc": res["auc"],
            "precision_at_10": res["precision_at_10"],
        }

    out: dict[str, Any] = {
        "train_to": train_end.isoformat(),
        "full": fit(NAMES),
        "without": {},
        "alone": {},
    }
    for fam, cols in FAMILIES.items():
        out["without"][fam] = fit([c for c in NAMES if c not in cols])
        out["alone"][fam] = fit(cols)
    return out


def lift_table(df: pd.DataFrame, *, last_day: date = DISCOVERY_END) -> dict[str, Any]:
    """Plain conditional rates: how often a 10% move follows each behaviour."""
    data = df[df["eligible"] & df["up"].notna() & (df["d"] <= pd.Timestamp(last_day))]
    data = data[data["d"].dt.year >= FIRST_TEST_YEAR]
    conds = {
        "all": pd.Series(True, index=data.index),
        "today up 10%+": data["r1"] >= 0.10,
        "today down 10%+": data["r1"] <= -0.10,
        "upper circuit lock today": data["upper_lock"] == 1,
        "lower circuit lock today": data["lower_lock"] == 1,
        "volume 5x its mean": data["vol_surge"] >= 5,
        "3+ moves of 10% in 60 sessions": (data["big_up_60"] + data["big_dn_60"]) >= 3,
        "squeeze (vol5 < half vol60)": data["vol_ratio"] < 0.5,
        "results filed today": data["results_today"] == 1,
        "delivery under half its mean (yesterday)": data["deliv_ratio"] < 0.5,
        "trade-for-trade list": data["t2t"] == 1,
        "at a 52-week high": data["dist_52w_high"] >= 0.999,
        "sector had 20%+ of names move 5%": data["sector_movers"] >= 0.2,
    }
    out: dict[str, Any] = {}
    for name, mask in conds.items():
        sub = data[mask.fillna(False)]
        out[name] = {
            "rows": len(sub),
            "up_rate": float(sub["up"].mean()) if len(sub) else None,
            "down_rate": float(sub["down"].mean()) if len(sub) else None,
        }
    return out


def tonight(
    df: pd.DataFrame, *, cols: Sequence[str] = NAMES, train_end: date = SELECTION_END, n: int = 20
) -> dict[str, Any]:
    """Fit on every eligible row to `train_end` and rank the latest session."""
    last = df["d"].max()
    today = df[(df["d"] == last) & df["eligible"]]
    out: dict[str, Any] = {"session": str(last.date()), "trained_to": train_end.isoformat()}
    for side in SIDES:
        data = df[df["eligible"] & df[side].notna() & (df["d"] < pd.Timestamp(train_end))]
        model = make_model("trees").fit(data[list(cols)].to_numpy(float), data[side].to_numpy())
        prob = model.predict_proba(today[list(cols)].to_numpy(float))[:, 1]
        ranked = today.assign(p=prob).sort_values("p", ascending=False).head(n)
        out[side] = [
            {
                "symbol": r.s,
                "probability": round(float(r.p), 4),
                "base_rate": round(float(data[side].mean()), 4),
                "today_return": None if pd.isna(r.r1) else round(float(r.r1), 4),
                "volume_surge": None if pd.isna(r.vol_surge) else round(float(r.vol_surge), 2),
                "moves_10pct_last_250": None if pd.isna(r.big_any_250) else int(r.big_any_250),
            }
            for r in ranked.itertuples()
        ]
    return out


def fingerprint(cols: Sequence[str], kind: Model) -> str:
    body = json.dumps(
        {"cols": list(cols), "kind": kind, "model": repr(make_model(kind)), "th": THRESHOLD}
    )
    return hashlib.sha256(body.encode()).hexdigest()[:12]


def report(df: pd.DataFrame, *, last_day: date = DISCOVERY_END) -> dict[str, Any]:
    out: dict[str, Any] = {
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "window": [f"{FIRST_TEST_YEAR}-01-01", last_day.isoformat()],
        "threshold": THRESHOLD,
        "lift_table": lift_table(df, last_day=last_day),
        "models": {},
    }
    for side in SIDES:
        res: dict[str, Any] = {}
        for kind in ("trees", "logistic"):
            preds = walk_forward(df, side=side, kind=kind, last_day=last_day)
            res[kind] = {"fingerprint": fingerprint(NAMES, kind), **score(preds, side)}
            if side == "up":
                res[kind]["trade_top10"] = trade_check(preds, k=10)
                res[kind]["trade_top5"] = trade_check(preds, k=5)
        core = walk_forward(df, side=side, cols=CORE, last_day=last_day)
        res["trees_no_results"] = score(core, side)
        for rule in (
            "abs_r1",
            "big_any_250",
            "vol20",
            "vol_surge",
            "upper_lock" if side == "up" else "lower_lock",
        ):
            res[f"rule_{rule}"] = score(baseline(df, side=side, rule=rule, last_day=last_day), side)
        res["importance"] = importance(df, side=side, last_day=last_day)
        out["models"][side] = res
    return out


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--selection", action="store_true", help="score 2024-2025 once (spec frozen)"
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="the derived-data directory (default: the data directory's derived/)",
    )
    parser.add_argument("--no-tonight", action="store_true")
    args = parser.parse_args(argv)
    df = load_all(args.root)
    last = SELECTION_END if args.selection else DISCOVERY_END
    out = report(df, last_day=last)
    if not args.no_tonight:
        out["tonight"] = tonight(df)
    path = _dir(args.root) / ("big_movers_selection.json" if args.selection else "big_movers.json")
    path.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
