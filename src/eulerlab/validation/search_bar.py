"""The Sharpe bar from what was searched, not from how many rows the ledger has (ADR-108).

Research 138. The deflated Sharpe (ARCHITECTURE 5.3) compares a strategy with
the best of N worthless ones. Until 2026-10-31, N was the number of ledger
rows and the spread of Sharpes was assumed to be 1.0 (A-021), so a tenth
variant of one idea raised the bar as much as a new idea, and the assumed
spread was about twice the measured one. The operator chose to replace that
with two checks, both of which still correct for the search:

1. **Families (López de Prado and Lewis 2019).** Every strategy ever tested is
   clustered by return correlation; N is the number of families and sigma_SR is
   the measured spread of the families' annualised Sharpes. The deflated
   Sharpe is computed against that bar.
2. **Romano-Wolf StepM (2005).** The candidate's daily return over Nifty is
   tested jointly with every other strategy's, by a stationary block
   bootstrap of all of them together. The critical value comes from the
   bootstrap distribution of the maximum statistic, so correlation between
   strategies is accounted for and no N or sigma is assumed. The candidate passes
   only if StepM rejects "no edge over Nifty" for it at the mandate's level.

"Everything tested" is every stored India equity report (one configuration per
strategy, `research/strategy_map.collect`) plus the candidate hypothesis's own
configurations. Sweeps that store no daily returns are invisible to both
checks (T-4301); that is the main way this bar can be too low.

Families are formed with equal weight inside a family, not the paper's
minimum-variance weights, and by average-linkage clustering, not ONC (S-057).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import threading
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from eulerlab.paths import data_path
from eulerlab.research import strategy_map
from eulerlab.validation.statistics import expected_max_sharpe

SEED = 20261031
"""Fixed so the same returns give the same verdict (determinism rule)."""

TRADING_DAYS = 252.0
MIN_COVERAGE = 0.9
"""A strategy joins the Romano-Wolf set only if it traded on at least this
share of the candidate's days; the test needs one common window."""


@dataclass(frozen=True)
class FamilyBar:
    strategies: int
    families: int
    sigma: float
    bar: float


@dataclass(frozen=True)
class RomanoWolf:
    passed: bool
    alpha: float
    candidate_sharpe: float
    critical_sharpe: float
    strategies: int
    days: int
    first_day: str
    last_day: str
    block_days: int
    draws: int


def family_bar(universe: Sequence[Mapping[date, float]], *, join_at: float) -> FamilyBar | None:
    """N = families at `join_at`, sigma = spread of family Sharpes, bar = expected max."""
    series = [dict(s) for s in universe if len(s) >= 2]
    if len(series) < 2:
        return None
    groups = strategy_map.families(strategy_map.matrix(series), join_at=join_at)
    sharpes = []
    for group in groups:
        blended = strategy_map.book([series[i] for i in group], [list(range(len(group)))])
        value = strategy_map.sharpe(list(blended.values()))
        if value is not None:
            sharpes.append(value)
    if len(sharpes) < 2:
        return None
    sigma = float(np.std(sharpes, ddof=1))
    bar = expected_max_sharpe(len(groups), variance_of_sharpes=sigma * sigma)
    return FamilyBar(len(series), len(groups), round(sigma, 4), round(bar, 4))


def _stationary_indices(rng: np.random.Generator, length: int, block: int) -> np.ndarray:
    """Politis-Romano stationary bootstrap: blocks of geometric length, mean `block`."""
    jumps = rng.random(length) < 1.0 / block
    jumps[0] = True
    starts = rng.integers(length, size=length)
    group = np.cumsum(jumps) - 1
    first = np.flatnonzero(jumps)
    offset = np.arange(length) - first[group]
    return (starts[first][group] + offset) % length


def romano_wolf(
    candidate: Mapping[date, float],
    others: Sequence[Mapping[date, float]],
    market: Mapping[date, float],
    *,
    alpha: float,
    block_days: int,
    draws: int,
    seed: int = SEED,
) -> RomanoWolf | None:
    """StepM on daily returns over the market; does it reject for the candidate?

    Statistic: the studentised mean, sqrt(T) * mean / sd. Index 0 is the
    candidate. Steps down until no further strategy is rejected.
    """
    days = [d for d in sorted(candidate) if d in market]
    if len(days) < 2 * block_days:
        return None
    wanted = set(days)
    members = [o for o in others if len(wanted & o.keys()) >= MIN_COVERAGE * len(days)]
    for member in members:
        wanted &= member.keys()
    common = sorted(wanted)
    if len(common) < 2 * block_days:
        return None
    columns = [candidate, *members]
    excess = np.array([[c[d] - market[d] for c in columns] for d in common], dtype=float)
    length = len(common)
    mean = excess.mean(0)
    sd = excess.std(0, ddof=1)
    sd[sd == 0] = np.inf
    stat = math.sqrt(length) * mean / sd

    rng = np.random.default_rng(seed)
    boots = np.empty((draws, excess.shape[1]))
    for b in range(draws):
        sample = excess[_stationary_indices(rng, length, block_days)]
        s_sd = sample.std(0, ddof=1)
        s_sd[s_sd == 0] = np.inf
        boots[b] = math.sqrt(length) * (sample.mean(0) - mean) / s_sd

    rejected = np.zeros(len(stat), dtype=bool)
    critical = float("inf")
    while not rejected.all():
        remaining = ~rejected
        critical = float(np.quantile(boots[:, remaining].max(1), 1 - alpha))
        newly = remaining & (stat > critical)
        if not newly.any():
            break
        rejected |= newly
    scale = math.sqrt(TRADING_DAYS / length)
    return RomanoWolf(
        passed=bool(rejected[0]),
        alpha=alpha,
        candidate_sharpe=round(float(stat[0]) * scale, 4),
        critical_sharpe=round(critical * scale, 4) if math.isfinite(critical) else critical,
        strategies=len(columns),
        days=length,
        first_day=common[0].isoformat(),
        last_day=common[-1].isoformat(),
        block_days=block_days,
        draws=draws,
    )


def stored_universe(root: Path = strategy_map.WORKSPACES) -> list[dict[date, float]]:
    """Every stored India equity strategy's daily returns, one configuration each."""
    return [s.returns for s in strategy_map.collect(root)]


def assess(
    candidate: Mapping[date, float],
    siblings: Sequence[Mapping[date, float]],
    rules: Mapping[str, Any],
    *,
    universe: Sequence[Mapping[date, float]] | None = None,
    market: Mapping[date, float] | None = None,
) -> dict[str, Any]:
    """The evidence pack's `search` block. Missing pieces stay missing; the gate fails them."""
    stored = stored_universe() if universe is None else list(universe)
    everything = [*stored, dict(candidate), *siblings]
    out: dict[str, Any] = {"method": None, "strategies_seen": len(everything)}
    bar = family_bar(everything, join_at=float(rules["family_join_correlation"]))
    if bar is not None:
        out["method"] = "families"
        out["families"] = asdict(bar)
    nifty = strategy_map.nifty_returns() if market is None else market
    if nifty:
        test = romano_wolf(
            candidate,
            [*stored, *siblings],
            nifty,
            alpha=float(rules["romano_wolf_alpha"]),
            block_days=int(rules["romano_wolf_block_days"]),
            draws=int(rules["romano_wolf_draws"]),
        )
        if test is not None:
            out["romano_wolf"] = asdict(test)
    return out


@dataclass(frozen=True)
class ShownBar:
    """The bar the workbench draws every Sharpe against: the gate's own (ADR-108).

    `families` is None when fewer than two stored strategies exist; the value
    is then the old ledger-count bar, and `basis` says so.
    """

    value: float
    basis: str
    families: FamilyBar | None


_SHOWN: dict[tuple[int, int, float, tuple[tuple[str, float], ...]], FamilyBar | None] = {}


_SHOWN_LOCK = threading.Lock()
_KEPT_VERSION = 1
"""Raise it when `family_bar` would give a different answer for the same reports."""


def _kept_folder() -> Path:
    return data_path("cache", "family_bar")


def _kept_path(root: Path, key: tuple[Any, ...]) -> Path:
    named = json.dumps([_KEPT_VERSION, str(root), *key], sort_keys=True)
    digest = hashlib.sha256(named.encode()).hexdigest()[:16]
    return _kept_folder() / f"{digest}.json"


def _kept(root: Path, key: tuple[Any, ...]) -> FamilyBar | None:
    """The bar worked out for these exact reports before the last restart."""
    try:
        return FamilyBar(**json.loads(_kept_path(root, key).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return None


def _keep(root: Path, key: tuple[Any, ...], bar: FamilyBar) -> None:
    path = _kept_path(root, key)
    with contextlib.suppress(OSError):
        path.parent.mkdir(parents=True, exist_ok=True)
        for old in sorted(path.parent.glob("*.json"), key=lambda p: p.stat().st_mtime)[:-8]:
            old.unlink(missing_ok=True)
        part = path.with_suffix(".part")
        part.write_text(json.dumps(asdict(bar)), encoding="utf-8")
        part.replace(path)


def _reports_stamp(root: Path) -> tuple[int, int]:
    paths = list(root.glob("*/reports/*/*.json"))
    newest = max((p.stat().st_mtime_ns for p in paths), default=0)
    return len(paths), newest


def stored_family_bar(
    *,
    join_at: float,
    root: Path = strategy_map.WORKSPACES,
    sharpes: Mapping[str, float] | None = None,
) -> FamilyBar | None:
    """`family_bar` over every stored report, cached until a report changes.

    The library, the dashboard and the deploy checks all ask for it on every
    request, and reading 68 reports and clustering them each time would cost
    seconds; a new or rewritten report changes the stamp and the bar is redone.

    `sharpes` is for the Strategies page's luck bar only (ADR-205): a strategy
    named in it has its daily returns shifted by a constant to that Sharpe
    (`realistic_sharpe.shift_to`) before the families are measured. The gate
    never passes it (`assess` does not call this), so its bar is unchanged.
    """
    from eulerlab.research import realistic_sharpe

    chosen = tuple(sorted((sharpes or {}).items()))
    key = (*_reports_stamp(root), join_at, chosen)
    # One at a time: after a new report, every page open at that moment asked at
    # once and each did the whole work beside the others (2026-12-24).
    with _SHOWN_LOCK:
        if key not in _SHOWN:
            if len(_SHOWN) > 8:
                _SHOWN.clear()
            kept = _kept(root, key)
            if kept is not None:
                _SHOWN[key] = kept
                return kept
            override = dict(chosen)
            universe = [
                realistic_sharpe.shift_to(s.returns, override[s.strategy_id])
                if s.strategy_id in override
                else s.returns
                for s in strategy_map.collect(root)
            ]
            bar = _SHOWN[key] = family_bar(universe, join_at=join_at)
            if bar is not None:
                _keep(root, key, bar)
        return _SHOWN[key]


def shown_bar(
    rules: Mapping[str, Any],
    *,
    ledger_bar: float,
    root: Path = strategy_map.WORKSPACES,
    sharpes: Mapping[str, float] | None = None,
) -> ShownBar:
    """The families bar when there is one, else the ledger bar, labelled as such.

    With `sharpes` it is the page's luck bar at realistic fills (ADR-205), and
    `basis` says so.
    """
    bar = stored_family_bar(
        join_at=float(rules["family_join_correlation"]), root=root, sharpes=sharpes
    )
    if bar is None:
        return ShownBar(
            value=ledger_bar,
            basis=(
                "Fewer than two stored strategy reports, so the gate's family bar cannot be "
                "measured yet; this is the old bar from the trial count (ADR-108)."
            ),
            families=None,
        )
    if sharpes:
        return ShownBar(
            value=bar.bar,
            basis=(
                f"Luck bar (realistic fills, ADR-205): the best Sharpe luck would give among "
                f"{bar.families} idea families, clustered from {bar.strategies} stored strategies "
                f"(daily returns correlated above {rules['family_join_correlation']}). Each one "
                f"with a realistic-fill Sharpe ({len(sharpes)} on file) counts at that Sharpe, "
                f"so the measured spread is {bar.sigma}. Display only: the gate's own test is "
                f"unchanged."
            ),
            families=bar,
        )
    return ShownBar(
        value=bar.bar,
        basis=(
            f"The gate's bar (ADR-108): the best of {bar.families} idea families, found by "
            f"clustering {bar.strategies} stored strategies whose daily returns correlate "
            f"above {rules['family_join_correlation']}, with the spread of their Sharpes "
            f"measured ({bar.sigma}). Variants of one idea count once."
        ),
        families=bar,
    )


def bar_if_new(bar: FamilyBar, new: int) -> float:
    """The bar if every one of `new` configurations turned out to be a new family.

    An upper bound: a variant of a stored idea joins its family and moves nothing.
    """
    return expected_max_sharpe(bar.families + max(new, 0), variance_of_sharpes=bar.sigma**2)
