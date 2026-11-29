"""RBI pages, India macro signals and checks.

The RBI pages here are small hand-written copies of the real layout (tables
and labels as read from rbi.org.in on 2026-11-28, research 210), not saved
RBI pages: the site's disclaimer prohibits caching its content (ADR-224).
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from eulerlab.india_macro import quality, signals
from eulerlab.india_macro.release import IST
from eulerlab.ingest import rbi
from eulerlab.ingest.landing import Landing


def _table(*rows: list[str]) -> str:
    return (
        "<table>"
        + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
        + "</table>"
    )


def wss_page(*, billions: bool = False, total_usd: str = "700898") -> str:
    unit = "₹ Bn." if billions else "₹ Cr."
    money_unit = "(₹ Billion)" if billions else "(₹ Crore)"
    return (
        "<p>Date : Nov 27, 2026</p>"
        + _table(
            ["2. Foreign Exchange Reserves*"],
            ["Item", "As on November 20, 2026", "Variation over"],
            ["Week", "End-March 2026", "Year"],
            [unit, "US$ Mn.", unit, "US$ Mn."],
            [
                "1 Total Reserves",
                "6,497.956" if billions else "6497956",
                total_usd,
                "\u2013149856",
                "-4443",
            ],
            ["1.1 Foreign Currency Assets #", "5406553", "583186", "-92478", "-266"],
            ["1.2 Gold", "876256", "94519", "\u2013", "\u2013"],
            ["* Difference, if any, is due to rounding off."],
        )
        + _table(
            ["4. Scheduled Commercial Banks - Business in India"],
            [money_unit],
            ["Item", "Outstanding as on Nov. 15, 2026", "Variation over"],
            ["2.1 Aggregate Deposits", "28046926", "-204150"],
            ["2.1a Growth (Per cent)", "", "-0.7"],
            ["7 Bank Credit", "23111541", "-71139"],
            ["7a.2 Non\u2013food credit", "22974751", "-84662"],
        )
        + _table(
            ["6. Money Stock: Components and Sources"],
            [money_unit],
            ["Item", "Outstanding as on", "Variation over"],
            ["2026", "Fortnight^", "Financial Year so far"],
            ["Mar. 31", "Nov. 15", "Amount", "%"],
            ["M3", "31453126", "33644451", "-123965", "-0.4"],
        )
    )


def test_wss_readings_are_first_prints_in_crore() -> None:
    got = {(r.series, r.as_on): r.value for r in rbi.wss_readings(wss_page())}
    assert got[("rbi_wss:forex/total:usd_mn", date(2026, 11, 20))] == 700898.0
    assert got[("rbi_wss:forex/gold:inr_cr", date(2026, 11, 20))] == 876256.0
    assert got[("rbi_wss:banks/bank_credit:inr_cr", date(2026, 11, 15))] == 23111541.0
    assert got[("rbi_wss:banks/non_food_credit:inr_cr", date(2026, 11, 15))] == 22974751.0
    assert got[("rbi_wss:money/m3:inr_cr", date(2026, 11, 15))] == 33644451.0
    assert ("rbi_wss:banks/growth_per_cent:inr_cr", date(2026, 11, 15)) not in got


def test_billions_become_crore() -> None:
    got = {r.series: r.value for r in rbi.wss_readings(wss_page(billions=True))}
    assert got["rbi_wss:forex/total:inr_cr"] == pytest.approx(649795.6)
    assert got["rbi_wss:money/m3:inr_cr"] == 3364445100.0


def test_release_date_and_numbers() -> None:
    assert rbi.release_date(wss_page()) == date(2026, 11, 27)
    assert rbi.release_date("<p>nothing</p>") is None
    assert rbi.number("\u2013140.4") == -140.4
    assert rbi.number("27,981.4") == 27981.4
    assert rbi.number("\u2013") is None


def test_mpc_titles_and_rate() -> None:
    assert rbi.is_mpc(
        "Monetary Policy Statement, 2026-27 Resolution of the Monetary Policy Committee October 5 to 7, 2026"
    )
    assert not rbi.is_mpc("Minutes of the Monetary Policy Committee Meeting, October 5 to 7, 2026")
    assert rbi.is_wss(
        "Reserve Bank of India \u2013 Bulletin Weekly Statistical Supplement \u2013 Extract"
    )
    page = "<p>the MPC voted to increase the policy repo rate under the LAF by 25 bps to 5.50 per cent.</p>"
    assert rbi.mpc_repo_rate(page) == 5.5
    held = "<p>keep the policy repo rate under the liquidity adjustment facility (LAF) unchanged at 6.5 per cent</p>"
    assert rbi.mpc_repo_rate(held) == 6.5


def test_home_rates() -> None:
    page = (
        "<div>Policy Repo Rate : 5.50% Standing Deposit Facility Rate : 5.25% Marginal Standing Facility Rate : 5.75%"
        " Bank Rate : 5.75% Fixed Reverse Repo Rate : 3.35% CRR : 3.00% SLR : 18.00% 91 day T-bills : 5.8846%*</div>"
    )
    got = rbi.home_rates(page)
    assert (
        got["policy_repo"] == 5.5
        and got["fixed_reverse_repo"] == 3.35
        and got["tbill_91d"] == 5.8846
    )
    assert "tbill_364d" not in got


def test_listing() -> None:
    page = (
        "<a href='BS_PressReleaseDisplay.aspx?prid=63890'>Reserve Bank of India \u2013 Bulletin Weekly Statistical Supplement \u2013 Extract</a>"
        "<a href='BS_PressReleaseDisplay.aspx?prid=63742'>Monetary Policy Statement, 2026-27</a>"
    )
    assert rbi.listing(page) == [
        (63742, "Monetary Policy Statement, 2026-27"),
        (
            63890,
            "Reserve Bank of India \u2013 Bulletin Weekly Statistical Supplement \u2013 Extract",
        ),
    ]


class FakeRbi:
    def __init__(self) -> None:
        self.posts: list[tuple[str, str]] = []

    def get(self, url: str) -> bytes:
        if url == rbi.HOME:
            return b"<div>Policy Repo Rate : 5.50%</div>"
        if url.endswith("prid=2"):
            return wss_page().encode()
        if url.endswith("prid=3"):
            return b"<p>Date : Oct 07, 2026</p><p>policy repo rate ... to 5.50 per cent</p>"
        return b'<input name="__VIEWSTATE" id="__VIEWSTATE" value="abc" />'

    def post(self, url: str, form: dict[str, str]) -> bytes:
        self.posts.append((form["hdnYear"], form["hdnMonth"]))
        return (
            b"<a href='x?prid=2'>Weekly Statistical Supplement - Extract</a>"
            b"<a href='x?prid=3'>Resolution of the Monetary Policy Committee</a>"
        )


def test_capture_lands_once_and_builds_rows(tmp_path: Path) -> None:
    landing = Landing(tmp_path / "rbi")
    client = FakeRbi()
    counts = rbi.capture(
        client, landing, today=date(2026, 11, 28), first=(2026, 10), log=lambda _: None
    )
    assert counts == {"lists": 2, "wss": 1, "mpc": 1, "mpcsched": 0, "home": 1, "failed": 0}
    assert client.posts == [("2026", "10"), ("2026", "11")]
    again = rbi.capture(
        FakeRbi(),
        Landing(landing.root),
        today=date(2026, 11, 28),
        first=(2026, 10),
        log=lambda _: None,
    )
    assert again["wss"] == again["mpc"] == again["home"] == 0
    out = tmp_path / "rbi.jsonl"
    rows = rbi.build(Landing(landing.root), path=out)
    held = [json.loads(line) for line in out.read_text().splitlines()]
    assert rows == len(held)
    repo = next(r for r in held if r["series"] == "rbi_mpc:policy_repo:pct")
    assert repo["knowledge_time"] == "2026-10-07T12:00:00+05:30"
    forex = next(r for r in held if r["series"] == "rbi_wss:forex/total:usd_mn")
    assert (
        forex["period"] == "2026-11-20" and forex["knowledge_time"] == "2026-11-27T17:30:00+05:30"
    )
    first = out.read_bytes()
    assert rbi.build(Landing(landing.root), path=out) == 0
    assert out.read_bytes() == first
    rbi.build(Landing(landing.root), path=out, rebuild=True)
    assert out.read_bytes() == first


# --- signals and checks ------------------------------------------------------------


def _row(
    series: str, period: str, value: float, known: str, dataset: str = "cpi"
) -> dict[str, object]:
    end = f"{period}-28T23:59:59+05:30" if len(period) == 7 else f"{period}T23:59:59+05:30"
    return {
        "series": series,
        "dataset": dataset,
        "base": "",
        "period": period,
        "value": value,
        "unit": "%",
        "event_time": end,
        "knowledge_time": known,
        "time_basis": "rule",
        "vintage": "first_seen",
        "source": "test",
        "landing": "x",
    }


def _write(root: Path, rows: list[dict[str, object]]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "test.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return root


NEW, OLD = "cpi_2024:combined/cpi_general:yoy", "cpi_2012:combined/general_overall:yoy"


def test_a_new_base_takes_over_only_once_published(tmp_path: Path) -> None:
    root = _write(
        tmp_path / "s",
        [
            _row(OLD, "2025-12", 1.3, "2026-01-12T17:30:00+05:30"),
            _row(NEW, "2025-12", 1.1, "2026-02-12T17:30:00+05:30"),
            _row(NEW, "2026-01", 2.0, "2026-02-12T17:30:00+05:30"),
        ],
    )
    before = signals.history("cpi_yoy", as_of=datetime(2026, 2, 1, tzinfo=IST), root=root)
    assert [(p, v) for p, v, _ in before] == [("2025-12", 1.3)]
    after = signals.history("cpi_yoy", as_of=datetime(2026, 2, 13, tzinfo=IST), root=root)
    assert [(p, v) for p, v, _ in after] == [("2025-12", 1.1), ("2026-01", 2.0)]
    snap = signals.snapshot(as_of=datetime(2026, 2, 13, tzinfo=IST), names=["cpi_yoy"], root=root)[
        "cpi_yoy"
    ]
    assert (snap["period"], snap["value"], snap["change_1m"]) == ("2026-01", 2.0, 0.9)


def test_daily_values_wait_for_the_next_open(tmp_path: Path) -> None:
    root = _write(tmp_path / "d", [_row(OLD, "2025-10", 0.25, "2025-11-12T17:30:00+05:30")])
    got = signals.daily("cpi_yoy", [date(2025, 11, 12), date(2025, 11, 13)], root=root)
    assert got == [(date(2025, 11, 12), None, None), (date(2025, 11, 13), "2025-10", 0.25)]
    with pytest.raises(ValueError, match="ascending"):
        signals.daily("cpi_yoy", [date(2025, 11, 13), date(2025, 11, 12)], root=root)


def test_yoy_from_a_dated_series(tmp_path: Path) -> None:
    series = "rbi_wss:banks/bank_credit:inr_cr"
    root = _write(
        tmp_path / "w",
        [
            _row(series, "2025-11-14", 100.0, "2025-11-21T17:30:00+05:30", "rbi"),
            _row(series, "2026-11-15", 112.0, "2026-11-27T17:30:00+05:30", "rbi"),
        ],
    )
    snap = signals.snapshot(
        as_of=datetime(2026, 11, 28, tzinfo=IST), names=["bank_credit_yoy"], root=root
    )
    assert snap["bank_credit_yoy"]["value"] == pytest.approx(12.0)


def test_snapshot_needs_a_zone(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="time zone"):
        signals.snapshot(as_of=datetime(2026, 1, 1), root=tmp_path)  # noqa: DTZ001


def test_every_signal_has_sources_and_a_description() -> None:
    assert len(signals.BY_NAME) == len(signals.SIGNALS)
    for item in signals.describe():
        assert item["sources"] and item["about"]


def test_checks_find_late_impossible_and_gaps() -> None:
    now = datetime(2026, 11, 28, 12, tzinfo=UTC)
    rows = [
        _row("cpi_2024:combined/cpi_general:yoy", "2026-08", 5.0, "2026-09-12T17:30:00+05:30"),
        _row("cpi_2024:combined/cpi_general:yoy", "2026-09", 55.0, "2026-10-12T17:30:00+05:30"),
        _row("cpi_2024:combined/cpi_general:yoy", "2026-06", 4.0, "2026-07-13T17:30:00+05:30"),
    ]
    found = {(f.check, f.severity.value) for f in quality.check(rows, now=now)}
    assert ("range", "ERROR") in found  # 55 % inflation
    assert ("gap", "WARN") in found  # July missing
    assert ("late", "WARN") in found  # October was due 12 Nov
    very_late = {
        (f.check, f.severity.value) for f in quality.check(rows, now=now + timedelta(days=60))
    }
    assert ("late", "ERROR") in very_late


# --- PPAC --------------------------------------------------------------------------

PPAC_FIXTURE = Path(__file__).parent / "fixtures" / "ppac_consumption_2026-2027.json"


def test_ppac_products_and_months() -> None:
    from eulerlab.ingest import ppac

    got = {
        (p.series, p.year, p.month): p.value for p in ppac.points(2026, PPAC_FIXTURE.read_bytes())
    }
    assert got[("ppac:consumption/lpg:kt", 2026, 4)] == 2192.0
    assert ("ppac:consumption/total:kt", 2026, 10) in got
    assert not any(k[2] == 11 for k in got)  # November not yet published: blank, not zero
    assert ppac.current_fy(date(2027, 3, 31)) == 2026 and ppac.current_fy(date(2027, 4, 1)) == 2027


def test_ppac_capture_and_build(tmp_path: Path) -> None:
    from eulerlab.india_macro import store
    from eulerlab.ingest import ppac

    body = PPAC_FIXTURE.read_bytes()
    calls: list[dict[str, str]] = []

    def post(url: str, form: dict[str, str]) -> bytes:
        calls.append(form)
        return body if form["financialYear"] == "2026-2027" else b'{"result": []}'

    landing = Landing(tmp_path / "ppac")
    assert ppac.capture(post, landing, today=date(2026, 11, 28), log=lambda _: None) == 1
    assert [c["financialYear"] for c in calls] == [
        "2023-2024",
        "2024-2025",
        "2025-2026",
        "2026-2027",
    ]
    root = tmp_path / "derived"
    added = store.build(ppac.SOURCE, Landing(landing.root), now=datetime.now(UTC), root=root)
    assert added > 50
    october = store.history("ppac:consumption/hsd:kt", as_of=datetime.now(UTC), root=root)[-1]
    assert october[0] == "2026-10" and october[2] == "2026-11-10T17:30:00+05:30"


def test_a_failed_page_leaves_its_month_to_retry(tmp_path: Path) -> None:
    class Flaky(FakeRbi):
        def get(self, url: str) -> bytes:
            if url.endswith("prid=3"):
                raise rbi.RbiError("timed out")
            return super().get(url)

    landing = Landing(tmp_path / "rbi")
    counts = rbi.capture(
        Flaky(), landing, today=date(2026, 11, 28), first=(2026, 10), log=lambda _: None
    )
    assert counts["failed"] == 2 and counts["lists"] == 0 and counts["wss"] == 1
    again = rbi.capture(
        FakeRbi(),
        Landing(landing.root),
        today=date(2026, 11, 28),
        first=(2026, 10),
        log=lambda _: None,
    )
    assert again["mpc"] == 1 and again["wss"] == 0 and again["lists"] == 2
