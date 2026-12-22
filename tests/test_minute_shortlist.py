"""Research 238: the five minute-level cards' signals, on made-up bars."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, timedelta

import numpy as np

from eulerlab.intraday import crypto_sr as sr
from eulerlab.strategies.studies import auction_and_adr as india
from eulerlab.strategies.studies import crypto_fast_window as fast

T0 = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp() * 1000)


def _bars(returns: np.ndarray, volume: np.ndarray | None = None) -> sr.Bars:
    c = 100.0 * np.exp(np.cumsum(returns))
    o = np.r_[100.0, c[:-1]]
    t = T0 + np.arange(len(c), dtype=np.int64) * sr.MINUTE_MS
    v = np.ones(len(c)) if volume is None else volume
    return sr.Bars(t, o, np.maximum(o, c), np.minimum(o, c), c, v, sr.MINUTE_MS)


def test_offer_cost_is_one_taker_fee_and_two_slippages() -> None:
    assert math.isclose(fast.OFFER_ROUND_TRIP_BPS, 7.9)


def test_flush_is_faded_and_out_before_the_free_close_window_ends() -> None:
    r = np.zeros(1700)
    v = np.ones(1700)
    r[1500:1505], v[1500:1505] = -0.004, 20.0
    bars = _bars(r, v)
    (tick, signal), *rest = fast.flush_entries("SOLUSDT", bars)
    assert not rest
    assert tick.now_ms == int(bars.t[1505])
    assert signal.plan.side == 1
    assert signal.plan.target is None
    assert signal.plan.hold_ms == 14 * sr.MINUTE_MS
    assert fast.flush_entries("ETHUSDT", bars)[0][1].plan.hold_ms == 29 * sr.MINUTE_MS


def test_close_reversal_follows_new_york_daylight_saving() -> None:
    days = 100  # 1 January to 10 April 2026: the clocks change on 8 March
    r = np.random.default_rng(1).normal(0, 1e-5, days * 1440)
    for day, hour in ((70, 20), (62, 21)):  # after the change 16:00 is 20:00 UTC, before it 21:00
        r[day * 1440 + hour * 60 + 10] = 0.02
    found = fast.close_reversal_entries(_bars(r))
    big = [(t.now_ms, s.plan.side) for t, s in found if abs(r[t.k - 25 : t.k + 1].max()) > 0.01]
    assert big == [
        (T0 + (62 * 1440 + 21 * 60 + 30) * sr.MINUTE_MS, -1),
        (T0 + (70 * 1440 + 20 * 60 + 30) * sr.MINUTE_MS, -1),
    ]


def test_laggard_needs_btc_to_jump_and_the_coin_to_stay_behind() -> None:
    rng = np.random.default_rng(2)
    btc = rng.normal(0, 3e-4, 3000)
    coin = btc + rng.normal(0, 1e-5, 3000)
    btc[2000] = coin[2000] = 0.01  # both jump: no lag
    btc[2500] = 0.01  # only BTC jumps
    found = fast.laggard_entries(_bars(btc), _bars(coin))
    assert found
    assert {t.k for t, _ in found} <= {2500, 2501, 2502}
    assert all(s.plan.side == 1 for _, s in found)


def _bar(price: float, volume: float = 1.0) -> tuple[float, float, float, float, float]:
    return price, price, price, price, volume


def test_reference_uses_the_last_quarter_hour_before_the_auction() -> None:
    session = {"14:59": _bar(1.0), "15:00": _bar(100.0, 1), "15:14": _bar(104.0, 3)}
    session["15:20"] = _bar(200.0)
    assert india.reference(session, date(2026, 9, 1)) == 103.0
    assert india.reference(session, date(2026, 12, 8)) == 200.0


def test_nights_drop_ex_dates_and_charge_delivery_costs() -> None:
    d1, d2, d3 = date(2026, 9, 1), date(2026, 9, 2), date(2026, 9, 3)
    minutes = {"A": {d: {"15:00": _bar(100.0), "09:20": _bar(101.0)} for d in (d1, d2, d3)}}
    closes = {"A": {d1: 98.0, d2: 98.0, d3: 98.0}}
    found = india.nights(minutes, closes, {("A", d3)})
    assert [(n.day, round(n.away, 4)) for n in found] == [(d1, -0.02)]
    trade = india.auction_trade(found[0])
    assert 0.0022 < trade.gross - trade.net < 0.0030


def test_implied_price_uses_only_earlier_ratios() -> None:
    days = [date(2024, 1, 1) + timedelta(days=i) for i in range(22)]
    nse = dict.fromkeys(days, 100.0)
    adr = dict.fromkeys(days, 10.0)
    adr[days[20]] = 10.5
    implied = india.implied_prices(nse, adr)
    assert math.isclose(implied[days[20]], 105.0)
    assert min(implied) == days[20]


def test_holdout_sessions_are_not_loaded(tmp_path: object) -> None:
    from pathlib import Path

    path = Path(str(tmp_path)) / "m.csv"
    path.write_text(
        "symbol,day,time,open,high,low,close,volume\n"
        "A,2026-12-04,09:20,1,1,1,1,1\nA,2026-12-07,09:20,1,1,1,1,1\n"
    )
    assert list(india.load_minutes(path, india.AUCTION_LAST)["A"]) == [date(2026, 12, 4)]


def test_a_missing_minute_day_drops_the_night_instead_of_spanning_it() -> None:
    d1, d2, d3 = date(2026, 9, 1), date(2026, 9, 2), date(2026, 9, 3)
    minutes = {"A": {d: {"15:00": _bar(100.0), "09:20": _bar(101.0)} for d in (d1, d3)}}
    assert india.nights(minutes, {"A": {d1: 98.0, d2: 98.0, d3: 98.0}}, set()) == []


def test_bars_on_another_price_basis_are_dropped() -> None:
    d1, d2 = date(2026, 9, 1), date(2026, 9, 2)
    minutes = {"A": {d1: {"09:15": _bar(95.0)}, d2: {"09:15": _bar(100.1)}}}
    assert india.drop_scaled(minutes, {"A": {d1: 100.0, d2: 100.0}}) == [f"A {d1}"]
    assert list(minutes["A"]) == [d2]
