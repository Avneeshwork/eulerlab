"""Core sector (OEA), GST (GSTN) and power (Grid-India): parsed right and timed by their own dates (ADR-226)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from eulerlab.india_macro import dashboard, dated, signals, store
from eulerlab.india_macro.release import IST, release_time
from eulerlab.ingest import grid_india, gstn, oea, rbi
from eulerlab.ingest.landing import Landing

# Text as pypdf reads it from the real releases (trimmed): OEA 20 Nov 2026
# (2022-23 base, month label split from its numbers) and OEA June 2011 (2004-05
# base, header broken over lines).
OEA_2026 = """EMBARGO ADVISORY
This press release is embargoed against circulation, telecast or publication on internet till 5:00 PM of 20th
November 2026.
Index of Eight Core Industries for the month of October 2026 (Base
Year 2022-23)
Table 1: Index of Core Industries for last 13 months
Sector Coal Natural Gas Crude Oil Refinery Products Fertilizers Steel Cement Electricity Iron Ore Overall Index
Weight 5.596 3.841 7.43 22.572 2.731 17.584 4.41 30.932 4.905 100.00
Sep-26 101.3 96.1 92.0 107.6 96.7 140.4 121.2 129.7 108.3 118.6
Oct-26
(P)
128.1 96.0 92.6 112.6 103.2 141.3 133.2 127.0 146.2 123.1
Data for October 2026 is Provisional
Annexure-II
Table 2: YoY Growth Rate of ICI for last 13 months
Sector Coal Natural Gas  Crude Oil Refinery Products Fertilizers  Steel  Cement Electricity Iron Ore  Overall Index
Weight 5.596 3.841 7.43 22.572 2.731 17.584 4.41 30.932 4.905 100.00
Sep-26 10.7 -4.6 -1.4 8.7 -11.7 5.6 10.1 12.6 18.4 8.2
Oct-26
(P)
23.1 -7.6 -4.1 3.4 -12.2 7.3 15.4 21.6 26.4 10.9
Data for October 2026 is Provisional
"""

OEA_2011 = """PERFORMANCE OF EIGHT CORE INDUSTRIES
MONTHLY INDEX & GROWTH RATE
BASE YEAR 2004-05=100
Index
Sector
Overall
Index Coal
Crude
Oil
Natural
Gas
Refinery
Products Fertilizers Steel Cement Electricity
Weight 37.90 4.38 5.22 1.71 5.94 1.25 6.68 2.41 10.32
May-11 142.45 129.53 114.04 156.55 135.74 102.73 157.61 166.47 153.23
Jun-11 138.98 122.28 111.79 150.18 133.45 102.40 162.74 162.91 144.61
Growth  rates
Sector Overall Index Coal
Crude
Oil Natural Gas
Refinery
Products Fertilizers Steel Cement Electricity
Weight 37.90 4.38 5.22 1.71 5.94 1.25 6.68 2.41 10.32
Jun-11 5.2 -3.3 7.7 -11.7 4.7 -2.4 12.5 0.8 8.2
"""


def test_oea_reads_the_new_base_with_split_month_rows() -> None:
    got = {(r.series, r.period): r for r in oea.readings(OEA_2026)}
    overall = got[("ici_2022:overall:index", "2026-10")]
    assert overall.value == 123.1 and overall.first_print
    assert got[("ici_2022:overall:yoy", "2026-10")].value == 10.9
    assert got[("ici_2022:iron_ore:index", "2026-10")].value == 146.2
    assert not got[("ici_2022:overall:index", "2026-09")].first_print
    assert overall.basis == "release_date" and overall.known.startswith("2026-11-20T17:00")


def test_oea_reads_a_header_broken_over_lines_and_times_an_undated_release_by_rule() -> None:
    got = {(r.series, r.period): r for r in oea.readings(OEA_2011, fallback=(2011, 6))}
    assert got[("ici_2004:overall:index", "2011-06")].value == 138.98
    assert got[("ici_2004:coal:index", "2011-06")].value == 122.28
    assert got[("ici_2004:electricity:yoy", "2011-06")].value == 8.2
    june = got[("ici_2004:overall:yoy", "2011-06")]
    # No date in the release: the last day of the next month, after the close
    # (31 July 2011 was a Sunday, so the next session).
    assert june.basis == "rule" and june.known.startswith("2011-08-01T17:30")


def test_oea_release_dates() -> None:
    dated_line = oea.release_moment("New Delhi, Dated: July31, 2023")
    assert dated_line is not None and dated_line[0] == datetime(2023, 7, 31, 17, 30, tzinfo=IST)
    embargo = oea.release_moment("till 5.00 PM today i.e. 20th April 2026.")
    assert embargo is not None and embargo[1] == "embargo"
    assert oea.release_moment("no date here") is None


GST_PAGE = """GST Collections Oct-25 Oct-26 % Growth Oct-25 Oct-26 % Growth
A.1. Domestic
Gross Domestic Revenue 1,37,328  1,59,044  15.8%   9,61,790      10,33,411 7.4%
Gross Import Revenue 50,796      72,246      42.2% 3,43,423      4,44,158      29.3%
Total Gross GST Revenue 1,88,125  2,31,290  22.9% 13,05,213   14,77,569   13.2%
B.3. Total Refund (B.1+B.2)
Total Refund 26,225   27,934   6.5% 1,77,982  2,08,083  16.9%
Total Net GST Revenue 1,61,900  2,03,356  25.6% 11,27,355   12,69,486   12.6%
"""


def test_gst_report_month_and_year_ago() -> None:
    assert gstn.reference(GST_PAGE) == ((2025, 10), (2026, 10))
    assert gstn.amounts(GST_PAGE)["gross_total"] == (188125.0, 231290.0)
    assert gstn.amounts(GST_PAGE)["refund_total"] == (26225.0, 27934.0)
    old = "GST Collections June 23 June 24 % Growth YTD June 2023 YTD June 2024 % Growth"
    assert gstn.reference(old) == ((2023, 6), (2024, 6))


def test_gst_is_observed_when_landed_soon_after_release_else_ruled() -> None:
    soon = datetime(2026, 11, 2, 1, tzinfo=UTC)
    got = {(r.series, r.period): r for r in gstn.readings(GST_PAGE, soon)}
    oct26 = got[("gst:gross_total:inr_cr", "2026-10")]
    assert oct26.basis == "observed" and oct26.first_print
    assert not got[("gst:gross_total:inr_cr", "2025-10")].first_print
    late = {
        (r.series, r.period): r for r in gstn.readings(GST_PAGE, datetime(2026, 11, 29, tzinfo=UTC))
    }
    ruled = late[("gst:gross_total:inr_cr", "2026-10")]
    assert ruled.basis == "rule" and ruled.known == release_time("gst", "", 2026, 10).isoformat()


def test_gst_names_cover_the_patterns_seen() -> None:
    seen = {
        (2024, 10): "revenue_report_oct24.pdf",
        (2025, 6): "approved_monthly_gst_data_for_publishing_june_2025.pdf",
        (2025, 10): "net_revvenue_gst_oct_2025.pdf",
        (2026, 4): "for_publishing_monthly_gst_data_for_apr_2026.pdf",
        (2026, 5): "final_monthly_gst_data_for_may_2026_for_publishing.pdf",
        (2026, 7): "final_for_publishing_july_2026_monthly_gst_revenue_report.pdf",
        (2026, 8): "aug_2026_gst_revenue_report_final_for_publishing_monthly.pdf",
        (2026, 9): "final_gst_revenue_report_for_publishing_monthly_sep_2026.pdf",
        (2026, 10): "gst_revenue_report_final_for_publishing_oct_2026.pdf",
    }
    for (year, month), name in seen.items():
        assert name in gstn.names(year, month), name


def test_gst_capture_tries_names_until_one_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []
    page = GST_PAGE.encode()

    def get(url: str) -> bytes:
        asked.append(url)
        if url.endswith("gst_revenue_report_final_for_publishing_oct_2026.pdf"):
            return page
        raise rbi.NotFound(url)

    landing = Landing(tmp_path / "gstn")
    monkeypatch.setattr(gstn, "text_of", lambda payload: payload.decode())
    counts = gstn.capture(get, landing, today=date(2026, 11, 29))
    assert counts["landed"] == 1
    assert {seg for _, seg in landing.entries()} == {"gst-2026-10"}
    assert counts["missing"] == 2  # August and September not found under these fake names


PSP_2026 = """29-Nov-2026
NR WR SR ER NER TOTAL
60062 67366 52050 23640 2930 206048
335 0 0 0 40 375
1248 1560 1252 483 53 4595
108 40 44 20 18 230
17 103 84 - - 204
231.84 227.96 149.52 5.41 1.84 617
2.55 0.00 0.00 0.00 0.22 2.77
65190 84238 61125 24641 3154 234035
09:44 09:41 09:29 17:57 17:11 09:44
Region FVI < 49.7
"""

PSP_2014 = """1-Jan-14
NR WR SR ER NER Total
34776 38153 31623 14917 1861 121330
2425 97 1178 355 199 4254
724 862 745 288 32 2651
102 46 80 21 7 256
10 34 29 ---------- ---------- 73
Region <49.2 49.2-49.5
"""


def test_power_summary_by_position() -> None:
    assert grid_india.summary(PSP_2026) == {
        "evening_peak_demand_met": 206048.0,
        "peak_shortage": 375.0,
        "energy_met": 4595.0,
        "max_demand_met": 234035.0,
    }
    old = grid_india.summary(PSP_2014)
    assert old["energy_met"] == 2651.0 and "max_demand_met" not in old


def test_power_summary_refuses_implausible_numbers() -> None:
    assert "energy_met" not in grid_india.summary(PSP_2026.replace(" 4595", " 45950"))


def test_power_timing_uses_the_upload_stamp_only_when_it_is_fresh() -> None:
    day = date(2026, 11, 28)
    fresh = datetime(2026, 11, 29, 11, 22, tzinfo=IST)
    assert grid_india.known_for(day, fresh) == (fresh, "observed")
    bulk = datetime(2025, 4, 11, 18, 32, tzinfo=IST)
    known, basis = grid_india.known_for(date(2014, 1, 1), bulk)
    assert basis == "rule" and known == datetime(2014, 1, 2, 17, 30, tzinfo=IST)


def _day(day: date, value: float, known: str) -> dated.Reading:
    return dated.Reading(
        "grid_india:all_india/energy_met:mu", day.isoformat(), value, "MU", known, "rule"
    )


def test_a_month_of_power_is_written_only_when_every_day_is_held() -> None:
    feb = [_day(date(2026, 2, d), 100.0, f"2026-02-{d:02d}T17:30:00+05:30") for d in range(1, 28)]
    assert grid_india.monthly(feb) == []
    full = [*feb, _day(date(2026, 2, 28), 100.0, "2026-03-01T17:30:00+05:30")]
    (month,) = grid_india.monthly(full)
    assert month.period == "2026-02" and month.value == 2800.0
    assert month.known == "2026-03-01T17:30:00+05:30"


def test_dated_rows_first_print_revision_and_repeated_column() -> None:
    source = dated.DatedSource("t", "t", "t", lambda e: True, lambda e, b: [])
    readings = [
        ("b", dated.Reading("s", "2026-01", 2.0, "%", "2026-03-20T17:00:00+05:30", "release_date")),
        ("a", dated.Reading("s", "2026-01", 1.0, "%", "2026-02-20T17:00:00+05:30", "release_date")),
        (
            "c",
            dated.Reading(
                "s", "2025-01", 5.0, "%", "2026-02-20T17:00:00+05:30", "release_date", False
            ),
        ),
        ("d", dated.Reading("s", "2026-01", 2.0, "%", "2026-04-20T17:00:00+05:30", "release_date")),
    ]
    rows = dated.rows(source, readings)
    got = [(r["period"], r["value"], r["vintage"]) for r in rows]
    assert got == [
        ("2025-01", 5.0, "backfill_latest"),
        ("2026-01", 1.0, "first_seen"),
        ("2026-01", 2.0, "revision"),
    ]
    # The same set in any order gives the same table.
    assert dated.rows(source, list(reversed(readings))) == rows


def test_dated_build_parses_each_landing_once_and_refuses_the_future(tmp_path: Path) -> None:
    landing = Landing(tmp_path / "oea")
    landing.write(
        trade_date=date(2026, 11, 20),
        segment="ici-2026-10",
        file_format="pdf",
        url="u",
        payload=OEA_2026.encode(),
        rows=1,
        inner_name="ici",
        suffix="pdf",
    )
    calls: list[str] = []

    def parse(entry: object, payload: bytes) -> list[dated.Reading]:
        calls.append("x")
        return oea.readings(payload.decode())

    source = dated.DatedSource("oea", "oea", "ici", lambda e: True, parse)
    root = tmp_path / "derived"
    now = datetime(2026, 11, 29, tzinfo=UTC)
    first = dated.build(source, landing, now=now, root=root)
    again = dated.build(source, landing, now=now, root=root)
    assert first == again and first > 0 and calls == ["x"]
    assert not list(root.glob("*.readings.jsonl"))  # the cache is not a table
    held = store.history("ici_2022:overall:yoy", as_of=now, root=root)
    assert held[-1][:2] == ("2026-10", 10.9)
    assert (
        store.history(
            "ici_2022:overall:yoy", as_of=datetime(2026, 11, 20, 11, tzinfo=UTC), root=root
        )
        == []
    )
    with pytest.raises(ValueError):
        dated.build(source, landing, now=datetime(2026, 11, 1, tzinfo=UTC), root=root, rebuild=True)


SCHEDULE_PAGE = """<p>Dates of meetings of Monetary Policy Committee for 2026-27</p>
<p>April 6, 7 and 8, 2026</p><p>June 3, 4 and 5, 2026</p><p>December 2, 3 and 4, 2026</p>
<p>February 3, 4 and 5, 2027</p>"""
MOVED_PAGE = """As announced, the next meeting was scheduled during August 5 \u2013 7, 2025.
Due to administrative exigencies, the MPC meeting has been rescheduled to August 4 \u2013 6, 2025."""


def test_mpc_schedule_and_a_moved_meeting() -> None:
    assert rbi.meetings(SCHEDULE_PAGE) == [
        date(2026, 4, 8),
        date(2026, 6, 5),
        date(2026, 12, 4),
        date(2027, 2, 5),
    ]
    assert rbi.meetings(MOVED_PAGE) == [date(2025, 8, 6)]
    plan = "Dates of meetings: August 5, 6 and 7, 2025 October 1, 2 and 3, 2025"
    got = rbi.schedule([(date(2025, 3, 26), plan), (date(2025, 6, 20), MOVED_PAGE)])
    assert got == [date(2025, 8, 6), date(2025, 10, 3)]
    assert rbi.is_mpc_schedule("Meeting Schedule of the Monetary Policy Committee for 2026-2027")
    assert rbi.is_mpc_schedule("Meeting of the Monetary Policy Committee \u2013 Rescheduled")
    assert not rbi.is_mpc("Meeting Schedule of the Monetary Policy Committee for 2026-2027")


def test_the_calendar_lists_the_next_policy_decision(tmp_path: Path) -> None:
    root = tmp_path / "derived"
    root.mkdir()
    (root / "rbi.jsonl").write_text("")
    (root / rbi.SCHEDULE.name).write_text(json.dumps({"decisions": ["2026-10-07", "2026-12-04"]}))
    due = dashboard.upcoming(datetime(2026, 11, 29, tzinfo=UTC), root=root)
    policy = [u for u in due if u["release"] == "RBI policy decision"]
    assert [u["due"][:16] for u in policy] == ["2026-12-04T10:00"]


def test_every_signal_has_a_section_and_a_label() -> None:
    for signal in signals.SIGNALS:
        assert signal.group in signals.GROUP_LABELS, signal.name
        assert signal.label, signal.name
        assert signal.good in {"", "up", "down"}, signal.name


def test_a_new_signal_reaches_the_tab_without_a_page_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "derived"
    root.mkdir()
    rows = [
        {
            "series": "test:x:value",
            "dataset": "t",
            "base": "",
            "period": "2026-10",
            "value": 3.0,
            "unit": "%",
            "event_time": "2026-10-31T23:59:59+05:30",
            "knowledge_time": "2026-11-01T17:30:00+05:30",
            "time_basis": "rule",
            "vintage": "first_seen",
            "source": "t",
            "landing": "",
        }
    ]
    (root / "t.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    extra = signals.Signal("brand_new", ("test:x:value",), label="Brand new", group="activity")
    monkeypatch.setattr(signals, "SIGNALS", (*signals.SIGNALS, extra))
    monkeypatch.setattr(signals, "BY_NAME", {s.name: s for s in signals.SIGNALS})
    got = dashboard.payload(datetime(2026, 11, 29, tzinfo=UTC), root=root)
    activity = next(g for g in got["groups"] if g["key"] == "activity")
    card = next(c for c in activity["cards"] if c["name"] == "brand_new")
    assert card["label"] == "Brand new" and card["value"] == 3.0
