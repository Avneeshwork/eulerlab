"""The low-fee cards (research 240): clock times, sides, costs and the account."""

from __future__ import annotations

import math
from datetime import date

import numpy as np

from eulerlab.intraday import crypto_sr as sr
from eulerlab.strategies.studies import low_fee_scalps as lf

MIN = sr.MINUTE_MS


def _bars(start: int, prices: np.ndarray, volume: float = 1.0) -> sr.Bars:
    t = start + MIN * np.arange(len(prices), dtype=np.int64)
    return sr.Bars(t, prices, prices, prices, prices, np.full(len(prices), volume), MIN)


def _weekend(move: float, monday: float) -> sr.Bars:
    """Friday 9 October 2026 at 100, the weekend at `move`, Monday 09:35 New York at `monday`."""
    start = lf._ny_ms(date(2026, 10, 9), 12, 0)
    n = 4 * 1440
    p = np.full(n, 100.0)
    p[(lf._ny_ms(date(2026, 10, 9), 20, 0) - start) // MIN :] = move
    p[(lf._ny_ms(date(2026, 10, 12), 9, 35) - start) // MIN :] = monday
    return _bars(start, p)


def test_stock_weekend_fades_a_one_percent_move_only() -> None:
    found = lf.weekend_trades(_weekend(102.0, 101.0), "X", lf.STOCK_WEEKEND, lf.STOCK, frozenset())
    assert [(r.side, r.cluster) for r in found.rows] == [(-1, "2026-10-09")]
    assert math.isclose(found.rows[0].gross, 1 / 102, rel_tol=1e-9)
    assert 10.7 < (found.rows[0].gross - found.rows[0].net) * 1e4 < 12.7
    small = lf.weekend_trades(_weekend(100.9, 101.0), "X", lf.STOCK_WEEKEND, lf.STOCK, frozenset())
    assert small.rows == []


def test_a_holiday_weekend_is_skipped() -> None:
    monday = frozenset({date(2026, 10, 12)})
    found = lf.weekend_trades(_weekend(102.0, 101.0), "X", lf.STOCK_WEEKEND, lf.STOCK, monday)
    assert found.rows == []


def test_gold_weekend_follows() -> None:
    found = lf.weekend_trades(_weekend(99.0, 98.0), "G", lf.GOLD_WEEKEND, lf.GOLD, frozenset())
    assert [r.side for r in found.rows] == [-1]


def test_pair_buys_the_cheap_contract_and_pays_for_both_legs() -> None:
    n = 2000
    xaut = np.full(n, 4000.0)
    paxg = 4000.0 * (1 + 1e-5 * np.where(np.arange(n) % 2, 1, -1))
    paxg[1700:1710] *= 1 - 0.0020
    found = lf.pair_trades(_bars(0, xaut), _bars(0, paxg))
    row = found.rows[0]
    assert (row.side, row.entry_ms, row.exit_ms) == (1, 1701 * MIN, 1712 * MIN)
    assert 18 < row.gross * 1e4 < 22
    assert math.isclose((row.gross - row.net) * 1e4, 6.72 + 2 * 3 * 11 / 1440, abs_tol=0.01)


def test_metal_flush_baseline_excludes_the_bar() -> None:
    rng = np.random.default_rng(1)
    p = 100 * np.exp(np.cumsum(rng.normal(0, 1e-4, 2000)))
    o = np.r_[100.0, p[:-1]]
    v = np.ones(2000)
    p[1804], v[1800:1805] = o[1800] * 1.01, 10.0
    bars = sr.Bars(MIN * np.arange(2000), o, np.maximum(o, p), np.minimum(o, p), p, v, MIN)
    entries = lf.metal_flush(bars)
    assert next((t.now_ms, s.plan.side) for t, s in entries) == (1805 * MIN, -1)


def _row(net: float, worst: float, entry: int = 0) -> lf.Row:
    return lf.Row("X", "d", entry, entry + 10, 1, net, net, net, worst)


def test_account_stakes_ten_percent_caps_ten_open_and_liquidates() -> None:
    assert lf.account([_row(0.01, 0.0)], 5)["end_of_100"] == 100.5
    assert lf.account([_row(0.01, 0.10)], 10)["end_of_100"] == 90.0
    assert lf.account([_row(0.01, 0.0, i % 5) for i in range(12)], 1)["taken"] == 10


def test_spot_files_in_microseconds_are_read_as_milliseconds(tmp_path: object) -> None:
    import zipfile
    from pathlib import Path

    from eulerlab.strategies.studies import crypto_flush_versions as flush

    path = Path(str(tmp_path)) / "a.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("a.csv", "1735689600000000,1,1,1,1,1\n1735689660000000,1,1,1,1,1\n")
    assert flush.read_bars([path]).t.tolist() == [1735689600000, 1735689660000]
