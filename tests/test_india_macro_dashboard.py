"""India → Economy: the tab's data is as of the request, and release days are matched right."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

from eulerlab.india_macro import dashboard, study
from eulerlab.india_macro.release import IST


def _row(series: str, period: str, value: float, known: str) -> dict[str, object]:
    return {
        "series": series,
        "dataset": series.split("_")[0],
        "base": "",
        "period": period,
        "value": value,
        "unit": "%",
        "event_time": f"{period}-28T23:59:59+05:30",
        "knowledge_time": known,
        "time_basis": "rule",
        "vintage": "first_seen",
        "source": "test",
        "landing": "x",
    }


def _store(tmp_path: Path) -> Path:
    cpi = "cpi_2024:combined/cpi_general:yoy"
    rows = [
        _row(cpi, "2026-09", 5.54, "2026-10-12T17:30:00+05:30"),
        _row(cpi, "2026-10", 6.09, "2026-11-12T17:30:00+05:30"),
        _row(cpi, "2026-11", 7.0, "2026-12-14T17:30:00+05:30"),  # not yet public on 28 Nov
    ]
    root = tmp_path / "derived"
    root.mkdir()
    (root / "t.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return root


def test_the_tab_shows_only_what_was_public(tmp_path: Path) -> None:
    root = _store(tmp_path)
    got = dashboard.payload(datetime(2026, 11, 28, 12, tzinfo=UTC), root=root)
    assert got["available"]
    inflation = got["regime"]["inflation"]
    assert inflation["cpi"] == 6.09 and inflation["band"] == "above"
    card = next(c for g in got["groups"] for c in g["cards"] if c["name"] == "cpi_yoy")
    assert card["history"]["periods"] == ["2026-09", "2026-10"]
    due = [u for u in got["upcoming"] if u["release"] == "CPI"]
    assert due[0]["period"] == "2026-11" and due[0]["due"].startswith("2026-12-14")
    assert all(u["due"] > "2026-11-28" for u in got["upcoming"])
    assert any(u["release"] == "RBI weekly statistics" for u in got["upcoming"])


def test_an_empty_store_says_so(tmp_path: Path) -> None:
    empty = tmp_path / "none"
    empty.mkdir()
    assert dashboard.payload(datetime(2026, 11, 28, tzinfo=UTC), root=empty)["available"] is False


def test_the_regime_bands() -> None:
    assert (
        dashboard._band(6.5) == "above"
        and dashboard._band(4.0) == "inside"
        and dashboard._band(1.0) == "below"
    )
    assert (
        dashboard._trend(0.5) == "rising"
        and dashboard._trend(-0.5) == "falling"
        and dashboard._trend(0.0) == "steady"
    )


def test_reaction_session_is_the_first_close_after_the_release() -> None:
    sessions = [date(2026, 11, 12), date(2026, 11, 13), date(2026, 11, 16)]
    after_close = datetime(2026, 11, 12, 17, 30, tzinfo=IST)
    assert study.reaction_session(after_close, sessions) == date(2026, 11, 13)
    noon = datetime(2026, 11, 13, 12, 0, tzinfo=IST)  # WPI at noon reacts the same day
    assert study.reaction_session(noon, sessions) == date(2026, 11, 13)
    friday_evening = datetime(2026, 11, 13, 17, 30, tzinfo=IST)
    assert study.reaction_session(friday_evening, sessions) == date(2026, 11, 16)
    assert study.reaction_session(datetime(2026, 11, 20, tzinfo=IST), sessions) is None


def test_summarise_compares_release_days_with_the_rest() -> None:
    days = [date(2026, 1, d) for d in range(1, 21)]
    returns = {"Nifty 50": {d: (0.02 if d.day in (5, 10) else 0.005) for d in days}}
    out = study.summarise([(date(2026, 1, 5), "rose"), (date(2026, 1, 10), "fell")], returns, {})
    assert out["events"] == 2
    assert out["Nifty 50"]["ratio"] == 4.0
    assert out["nifty_by_direction"]["rose"]["n"] == 1
