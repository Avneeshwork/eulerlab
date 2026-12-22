"""Event timing, gaps, the bar and the leverage arithmetic of research 240."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from eulerlab.strategies.studies import event_day_rules as ev
from eulerlab.strategies.studies.news import IST

DAYS = [d for i in range(120) if (d := date(2022, 1, 3) + timedelta(days=i)).weekday() < 5]


def market(prices: dict[str, dict[date, dict[int, float]]] | None = None) -> ev.Market:
    daily = {
        s: {d: ev.Daily(100.0 + i % 2, 100.0, 6e9, "EQ") for i, d in enumerate(DAYS)}
        for s in ("AAA", "BBB", "CCC")
    }
    flat = {d: {4: 100.0, 5: 100.0, 355: 100.0} for d in DAYS}
    bars: ev.Sessions = {}
    for s in daily:
        given = {**flat, **(prices or {}).get(s, {})}
        bars[s] = {d: {m: (p, p, p, p, 1.0) for m, p in v.items()} for d, v in given.items()}
    nifty = {"NIFTY 50": {d: {m: (p, p, p, p, 0.0) for m, p in v.items()} for d, v in flat.items()}}
    return ev.Market(bars, daily, nifty)


def test_unlock_is_first_session_from_day_thirty() -> None:
    m = market()
    ipos = [
        {"symbol": "AAA", "allotment_date": "2022-01-13", "listing_date": "2022-01-18"},
        {"symbol": "BBB", "allotment_date": "", "listing_date": "2022-01-18"},
        {"symbol": "CCC", "allotment_date": "2022-01-13", "listing_date": "x", "anchor_book": "no"},
    ]
    out = ev.unlock_events(ipos, m)
    # 13 Jan + 30 = Saturday 12 Feb, so Monday the 14th.
    assert out[0] == (ev.Event("AAA", date(2022, 2, 14), -1), True)
    assert out[1] == (ev.Event("BBB", date(2022, 2, 14), -1), False)
    assert len(out) == 2


def test_launch_uses_the_next_session_and_ignores_repeats_and_in_hours() -> None:
    def row(symbol: str, when: str, text: str) -> dict[str, str]:
        return {"symbol": symbol, "exchdisstime": when, "desc": "General", "attchmntText": text}

    text = "Qualified Institutions Placement: floor price fixed"
    out = ev.launch_events(
        [
            row("AAA", "14-Jan-2022 18:00:00", text),
            row("AAA", "20-Jan-2022 18:00:00", text),
            row("BBB", "14-Jan-2022 11:00:00", text),
            row("CCC", "14-Jan-2022 08:00:00", text),
            row("CCC", "13-Jan-2022 18:00:00", "Board approves QIP"),
        ],
        market(),
    )
    assert sorted((e.symbol, e.day) for e in out) == [
        ("AAA", date(2022, 1, 17)),
        ("CCC", date(2022, 1, 14)),
    ]


def test_index_change_trades_the_session_before_and_nifty_50_wins() -> None:
    def row(index: str, action: str, told: str = "2022-02-24") -> dict[str, str]:
        return {
            "index": index,
            "symbol": "AAA",
            "action": action,
            "announced_date": told,
            "effective_date": "2022-03-31",
        }

    both = [row("Nifty Next 50", "deletion"), row("Nifty 50", "addition")]
    assert ev.index_events(both, market()) == [ev.Event("AAA", date(2022, 3, 30), 1)]
    assert ev.index_events([row("Nifty 50", "addition", "2022-03-30")], market()) == []


def test_fill_charges_costs_and_takes_the_side() -> None:
    day = DAYS[40]
    m = market({"AAA": {day: {4: 100.0, 5: 100.0, 355: 98.0}}})
    f = m.fill(ev.Event("AAA", day, -1))
    assert f is not None
    assert f.gross == pytest.approx(0.02)
    assert 0.0005 < f.cost < 0.01
    assert m.fill(ev.Event("AAA", DAYS[0], -1)) is None  # no liquidity history


def test_gap_survives_a_later_split_scaling_the_minute_bars() -> None:
    day = DAYS[40]
    half = {d: {4: 50.0, 5: 50.0, 355: 50.0 + 0.5 * (i % 2)} for i, d in enumerate(DAYS)}
    half[day] = {4: 55.0, 5: 55.0, 355: 55.0}
    m = market({"AAA": half})
    previous = m.daily["AAA"][DAYS[39]].close
    assert ev.gap("AAA", day, m) == pytest.approx(110 / previous - 1, abs=0.006)


def test_spillover_fades_the_quiet_peer_only() -> None:
    day = DAYS[41]
    level = 100.0
    up = {4: level * 1.08, 5: level * 1.08, 355: level * 1.08}
    peer = {4: level * 1.03, 5: level * 1.03, 355: level * 1.03}
    m = market({"AAA": {day: up}, "BBB": {day: peer}, "CCC": {day: peer}})
    told = datetime.combine(DAYS[40], datetime.min.time(), tzinfo=IST).replace(hour=18)
    closes = dict.fromkeys(DAYS, 100.0)
    chosen, control = ev.spillover_events(
        m, dict.fromkeys(["AAA", "BBB", "CCC"], "x"), {"AAA": [told]}, {"CCC": [told]}, closes, day
    )
    assert [e for e in chosen if e.day == day] == [ev.Event("BBB", day, -1)]
    assert [e for e in control if e.day == day] == []


def test_verdict_needs_every_check() -> None:
    fills = [
        ev.Fill("A", d, -1, 100, 99, 0.01 + 0.001 * (i % 3), 0.001, 0.0) for i, d in enumerate(DAYS)
    ]
    weak = [ev.Fill("A", DAYS[0], -1, 100, 100, 0.0, 0.001, 0.0)]
    good = ev.verdict(fills, weak, DAYS[0], DAYS[-1])
    assert good["pass"] is True
    bad = ev.verdict(fills, fills, DAYS[0], DAYS[-1])
    assert bad["checks"]["gross_above_control"] is False
    assert bad["pass"] is False


def test_leverage_multiplies_the_move_and_closes_out_a_run_against_it() -> None:
    day = DAYS[0]
    win = ev.Position("A", day, 1, 100.0, 102.0, 2.0, (101.0,))
    one = ev.leverage_run([win], 1, 1e6, [day])
    four = ev.leverage_run([win], 4, 1e6, [day])
    assert one["end"] == pytest.approx(1e6 * (1 + 0.1 * 0.02), abs=200)
    assert four["end"] - 1e6 > 3.9 * (one["end"] - 1e6)
    lose = ev.Position("A", day, -1, 100.0, 100.0, 2.0, (110.0, 121.0, 100.0))
    assert ev.leverage_run([lose], 4, 1e6, [day])["closed_out"] == 1
    assert ev.leverage_run([lose], 3, 1e6, [day])["closed_out"] == 0


def test_the_export_files_are_read_as_they_are_written(tmp_path: Path) -> None:
    results = tmp_path / "results.csv"
    results.write_text("symbol,knowledge_time\nAAA,2022-01-13T18:05:00+05:30\n")
    old = tmp_path / "old.csv"
    old.write_text("symbol,time\nAAA,2019-01-14 11:02:03\n")
    assert ev.times(results, keep=lambda _: True) == {
        "AAA": [datetime(2022, 1, 13, 18, 5, tzinfo=IST)]
    }
    assert ev.times(old, keep=lambda _: True) == {
        "AAA": [datetime(2019, 1, 14, 11, 2, 3, tzinfo=IST)]
    }
    index = tmp_path / "nifty.csv"
    index.write_text("day,time,open,high,low,close\n2022-01-13,09:20,1,2,0.5,1.5\n")
    assert ev.load_sessions(index, date(2023, 1, 1))["NIFTY 50"][date(2022, 1, 13)] == {
        5: (1.0, 2.0, 0.5, 1.5, 0.0)
    }
