"""Unexplained price jumps, the hand-added factors in both stores, and the
stored corrected series (ADR-227)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from eulerlab.corp_actions import jump_audit as ja
from eulerlab.corp_actions.jump_audit import Bar


def _h(symbol: str, rows: list[tuple[str, str, float]]) -> list[Bar]:
    return [Bar(date.fromisoformat(d), symbol, i, c) for d, i, c in rows]


def test_a_demerger_the_feed_never_listed_is_unexplained() -> None:
    hist = {
        "SIEMENS": _h(
            "SIEMENS",
            [("2025-04-04", "INE003A010", 4928.15), ("2025-04-07", "INE003A010", 2812.45)],
        )
    }
    [f] = ja.findings(hist, lambda i, d: 1.0, {})
    assert f.bucket == "unexplained"
    assert f.move == pytest.approx(2812.45 / 4928.15, abs=1e-6)


def test_a_feed_factor_explains_its_split_and_a_wrong_one_is_reported() -> None:
    hist = {
        "KMEW": _h(
            "KMEW", [("2026-11-05", "INE0KMEW01", 3143.3), ("2026-11-06", "INE0KMEW01", 652.8)]
        )
    }
    assert ja.findings(hist, lambda i, d: 5.0, {}) == []
    [f] = ja.findings(hist, lambda i, d: 1.2, {})
    assert f.bucket == "feed"


def test_a_feed_date_off_by_days_and_a_gap_are_their_own_buckets() -> None:
    hist = {"U": _h("U", [("2025-10-10", "INE000U010", 100.0), ("2025-10-13", "INE000U010", 35.0)])}
    [f] = ja.findings(hist, lambda i, d: 1.0, {"INE000U010": [date(2025, 10, 9)]})
    assert f.bucket == "feed-near"
    gap = {"G": _h("G", [("2020-01-01", "INE000G010", 100.0), ("2020-03-01", "INE000G010", 30.0)])}
    assert [f.bucket for f in ja.findings(gap, lambda i, d: 1.0, {})] == ["gap"]


def test_a_factor_is_looked_up_under_the_symbols_latest_isin() -> None:
    # NIFTYBEES 1:10: the factor sits on the ISIN the symbol trades under now,
    # which is how readers look it up, though both bars carry the old one.
    hist = {
        "NIFTYBEES": _h(
            "NIFTYBEES",
            [
                ("2019-12-18", "INF732E01011", 1292.54),
                ("2019-12-19", "INF732E01011", 130.20),
                ("2019-12-20", "INF204KB14I2", 131.0),
            ],
        )
    }
    known = {("INF204KB14I2", "2019-12-19"): 10.0}
    assert ja.findings(hist, lambda i, d: known.get((i, d), 1.0), {}) == []


def _write(path: Path, rows: list[tuple[str, str, float]]) -> None:
    path.write_text(
        "".join(
            json.dumps(
                {
                    "isin": i,
                    "event_time": f"{d}T15:30:00+05:30",
                    "knowledge_time": f"{d}T15:30:00+05:30",
                    "factor": f,
                }
            )
            + "\n"
            for i, d, f in rows
        )
    )


def test_both_live_stores_read_the_hand_added_factors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eulerlab.features import panel

    price, tr, manual = tmp_path / "p.jsonl", tmp_path / "tr.jsonl", tmp_path / "m.jsonl"
    _write(price, [("INE001A01011", "2020-01-01", 2.0)])
    _write(tr, [("INE001A01011", "2020-01-01", 2.0), ("INE001A01011", "2021-01-01", 1.02)])
    _write(manual, [("INF204KB14I2", "2019-12-19", 10.0)])
    monkeypatch.setattr(panel, "PRICE_FACTORS", price)
    monkeypatch.setattr(panel, "TOTAL_RETURN_FACTORS", tr)
    monkeypatch.setattr(panel, "MANUAL_PRICE_FACTORS", manual)
    far = datetime(2999, 1, 1, tzinfo=UTC)
    for path, n in ((price, 2), (tr, 3)):
        records = list(panel.load_price_factor_store(path).query(as_of=far))
        assert len(records) == n
        assert sum(r.value == 10.0 for r in records) == 1
    other = tmp_path / "elsewhere.jsonl"
    _write(other, [("INE001A01011", "2020-01-01", 2.0)])
    assert len(list(panel.load_price_factor_store(other).query(as_of=far))) == 1


def test_the_stored_series_divides_out_every_factor_and_keeps_raw_recoverable() -> None:
    from eulerlab.backtest.vector import build_adjusted_index
    from eulerlab.bitemporal.store import BitemporalStore, Record
    from eulerlab.corp_actions.adjusted_panel import adjusted_rows
    from eulerlab.features.panel import PanelRow

    when = datetime.fromisoformat("2026-11-06T15:30:00+05:30")
    store = BitemporalStore([Record(when, when, "INE0KMEW01", 5.0)])
    rows = [
        PanelRow(
            date(2026, 11, 5),
            "KMEW",
            3143.3,
            100.0,
            1.0,
            "INE0KMEW01",
            open=3100.0,
            high=3150.0,
            low=3090.0,
        ),
        PanelRow(
            date(2026, 11, 6),
            "KMEW",
            652.8,
            600.0,
            1.0,
            "INE0KMEW01",
            open=640.0,
            high=660.0,
            low=630.0,
        ),
    ]
    out = list(adjusted_rows(rows, build_adjusted_index(rows, factor_store=store)))
    assert [r["c"] for r in out] == [628.66, 652.8]
    assert out[0]["h"] == 630.0 and out[0]["v"] == 500.0 and out[0]["f"] == 5.0
    assert out[1]["f"] == 1.0
    assert float(str(out[0]["c"])) * float(str(out[0]["f"])) == pytest.approx(3143.3)


def test_a_hand_added_row_may_name_a_companys_instrument_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eulerlab.features import panel

    price, manual = tmp_path / "p.jsonl", tmp_path / "m.jsonl"
    _write(price, [])
    _write(manual, [("INE003A010", "2025-04-07", 1.75), ("NOTANISIN", "2025-04-07", 9.0)])
    monkeypatch.setattr(panel, "PRICE_FACTORS", price)
    monkeypatch.setattr(panel, "MANUAL_PRICE_FACTORS", manual)
    far = datetime(2999, 1, 1, tzinfo=UTC)
    [record] = panel.load_price_factor_store(price).query(as_of=far)
    assert (record.key, record.value) == ("INE003A010", 1.75)


def test_every_hand_added_factor_in_the_repo_is_read_and_sourced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A row the loader cannot key is dropped without a word, which is a missed
    split: every line of the shipped file must load, and each names its source."""
    from eulerlab.features import panel

    shipped = Path(__file__).parents[1] / "config" / "manual_price_factors.jsonl"
    lines = [line for line in shipped.read_text(encoding="utf-8").splitlines() if line.strip()]
    monkeypatch.setattr(panel, "MANUAL_PRICE_FACTORS", shipped)
    monkeypatch.setattr(panel, "PRICE_FACTORS", tmp_path / "price_factors.jsonl")
    store = panel.load_price_factor_store(tmp_path / "price_factors.jsonl")
    assert len(list(store.query(as_of=datetime(2100, 1, 1, tzinfo=UTC)))) == len(lines)
    for line in lines:
        row = json.loads(line)
        assert row["factor"] > 0
        assert "http" in row["note"] or "A-043" in row["note"], row["note"]
