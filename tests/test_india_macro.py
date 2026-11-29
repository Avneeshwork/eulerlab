"""India macro: MoSPI pages land whole, numbers carry release times, reads cannot see ahead.

Payloads in tests/fixtures/mospi are real API responses fetched 2026-11-28
(research 210), one page each.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from eulerlab.india_macro import release, store
from eulerlab.ingest import mospi
from eulerlab.ingest.fetch import Fetcher, FetchPolicy
from eulerlab.ingest.landing import Landing, ManifestEntry, sha256_of

FIXTURES = Path(__file__).parent / "fixtures" / "mospi"
IST = release.IST


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes().strip()


# --- release calendar -------------------------------------------------------------


def test_cpi_is_known_after_the_close_on_the_12th() -> None:
    assert release.release_time("cpi", "2024", 2026, 10) == datetime(
        2026, 11, 12, 17, 30, tzinfo=IST
    )


def test_a_weekend_release_moves_to_the_next_session() -> None:
    # 12 Nov 2022 was a Saturday; MoSPI released October's CPI on Monday the 14th.
    assert release.release_time("cpi", "2012", 2022, 10).date() == date(2022, 11, 14)
    # WPI for October 2026: the 14th is a Saturday, so Monday the 16th at noon.
    assert release.release_time("wpi", "2022-23", 2026, 10) == datetime(
        2026, 11, 16, 12, 0, tzinfo=IST
    )


def test_an_nse_holiday_also_moves_it() -> None:
    holidays = frozenset({date(2025, 4, 14)})
    # February 2025's IIP: the 12th of April was a Saturday, the 14th a holiday.
    assert release.release_time("iip", "2011-12", 2025, 2, holidays).date() == date(2025, 4, 15)


def test_iip_moved_to_the_28th_from_march_2025_data() -> None:
    assert release.release_time("iip", "2011-12", 2025, 3).date() == date(2025, 4, 28)
    assert release.release_time("iip", "2011-12", 2024, 12).date() == date(2025, 2, 12)


def test_a_new_base_is_unknown_before_its_launch() -> None:
    # The 2024-base CPI for January 2025 was published with the new series in 2026.
    assert release.release_time("cpi", "2024", 2025, 1).date() == date(2026, 2, 12)
    assert release.release_time("wpi", "2011-12", 2013, 6).date() == date(2017, 5, 15)


def test_unknown_dataset_is_refused() -> None:
    with pytest.raises(ValueError, match="no release rule"):
        release.release_time("gdp", "", 2026, 1)


# --- parsing --------------------------------------------------------------------


def _points(query: str, fixture: str) -> dict[tuple[str, int, int], float]:
    payload = _fixture(fixture)
    return {
        (p.series, p.year, p.month): p.value
        for record in mospi.records(payload)
        for p in store.points(mospi.BY_NAME[query], record)
    }


def test_cpi_2012_headline_and_food() -> None:
    got = _points("cpi_2012", "cpi_2012_2025-10.json")
    assert ("cpi_2012:combined/general_overall:yoy", 2025, 10) in got
    assert ("cpi_2012:combined/consumer_food_price_overall:index", 2025, 10) in got


def test_cpi_2024_names_carry_the_code() -> None:
    got = _points("cpi_2024", "cpi_2024_2026-10_p1.json")
    assert got[("cpi_2024:combined/cpi_general:yoy", 2026, 10)] == 6.09
    assert got[("cpi_2024:combined/01_food_and_beverages:yoy", 2026, 10)] == 8.51


def test_iip_general_and_sectors() -> None:
    got = _points("iip_2022", "iip_2022_2026-09.json")
    assert got[("iip_2022:general/general:index", 2026, 9)] == 124.3
    assert got[("iip_2022:general/general:yoy", 2026, 9)] == 6.7
    assert any(k[0].startswith("iip_2022:sectoral/manufacturing/") for k in got)


def test_wpi_headline() -> None:
    got = _points("wpi_2022", "wpi_2022_headline.json")
    assert got[("wpi_2022:wholesale_price_index:index", 2026, 10)] == 113.3


def test_rbi_financial_year_maps_to_calendar_months() -> None:
    got = _points("rbi_foreign_trade_usd", "rbi_trade_2025-26.json")
    assert got[("rbi_foreign_trade_usd:exports:value", 2025, 6)] == 35144.30


def test_missing_values_are_not_zero() -> None:
    assert store.number("-") is None
    assert store.number(None) is None
    assert store.number("1,234.5") == 1234.5
    record = {
        "year": 2026,
        "month": "May",
        "type": "General",
        "category": "General",
        "index": None,
        "growth_rate": "-",
    }
    assert list(store.points(mospi.BY_NAME["iip_2022"], record)) == []


def test_financial_year_months() -> None:
    assert store.year_month({"year": "2025-26", "month": "March"}) == (2026, 3)
    assert store.year_month({"year": "2025-26", "month": "April"}) == (2025, 4)
    assert store.year_month({"year": "x", "month": "April"}) is None


# --- fetching -------------------------------------------------------------------


def _page(records: list[dict[str, object]], *, total_pages: int, page: int = 1) -> bytes:
    body = {
        "data": records,
        "meta_data": {
            "page": page,
            "totalRecords": 3,
            "totalPages": total_pages,
            "recordPerPage": 2,
        },
        "msg": "Data fetched successfully",
        "statusCode": True,
    }
    return json.dumps(body).encode()


class Pages:
    def __init__(self, bodies: dict[int, tuple[int, bytes]]) -> None:
        self.bodies = bodies
        self.urls: list[str] = []

    def get(self, url: str, *, timeout: float) -> tuple[int, bytes]:
        self.urls.append(url)
        page = int(url.rsplit("page=", 1)[1])
        return self.bodies[page]


def _fetcher(transport: object) -> Fetcher:
    return Fetcher(transport, FetchPolicy(min_interval_s=0.0, max_attempts=1), sleep=lambda _: None)  # type: ignore[arg-type]


IIP = {
    "year": 2026,
    "month": "September",
    "type": "General",
    "category": "General",
    "sub_category": "",
}


def test_every_page_is_fetched_and_kept_byte_for_byte() -> None:
    one = _page([{**IIP, "index": "1"}, {**IIP, "index": "2"}], total_pages=2)
    two = _page([{**IIP, "index": "3"}], total_pages=2, page=2)
    transport = Pages({1: (200, one), 2: (200, two)})
    bodies = mospi.fetch_pages(_fetcher(transport), mospi.BY_NAME["iip_2022"], None)
    assert bodies == [one, two]
    assert "limit=200" in transport.urls[0]


def test_cpi_2024_asks_for_100_a_page() -> None:
    assert "limit=100" in mospi.url(mospi.BY_NAME["cpi_2024"], page=1, month=(2026, 10))
    assert "year=2026&month_code=10" in mospi.url(
        mospi.BY_NAME["cpi_2024"], page=1, month=(2026, 10)
    )


def test_an_unpublished_month_lands_nothing() -> None:
    empty = json.dumps({"data": [], "msg": "No Data Found", "statusCode": True}).encode()
    assert (
        mospi.fetch_pages(_fetcher(Pages({1: (200, empty)})), mospi.BY_NAME["iip_2022"], None) == []
    )


def test_a_failed_or_odd_page_fails_the_whole_query() -> None:
    one = _page([{**IIP, "index": "1"}], total_pages=2)
    with pytest.raises(mospi.PageError):
        mospi.fetch_pages(
            _fetcher(Pages({1: (200, one), 2: (500, b"")})), mospi.BY_NAME["iip_2022"], None
        )
    refused = b'{"error":"Limit parameter too large. Maximum allowed is 100."}'
    with pytest.raises(mospi.PageError, match="not a success page"):
        mospi.fetch_pages(_fetcher(Pages({1: (200, refused)})), mospi.BY_NAME["iip_2022"], None)


def test_plan_fetches_a_closed_base_once() -> None:
    query = mospi.BY_NAME["cpi_2012"]
    assert mospi.plan(query, {}, today=date(2026, 11, 28), backfill=False) == [None]
    assert (
        mospi.plan(query, {"cpi_2012": date(2026, 11, 1)}, today=date(2026, 11, 28), backfill=False)
        == []
    )


def test_plan_refetches_recent_months_of_an_open_base() -> None:
    query = mospi.BY_NAME["wpi_2022"]
    held = {
        mospi.segment(query, m): date(2026, 11, 20)
        for m in mospi.months_between((2023, 4), (2026, 9))
    }
    got = mospi.plan(query, held, today=date(2026, 11, 28), backfill=False)
    assert got == [(2026, 7), (2026, 8), (2026, 9), (2026, 10)]


def test_plan_spaces_out_rbi_tables() -> None:
    query = mospi.BY_NAME["rbi_forex_reserves"]
    assert (
        mospi.plan(
            query, {query.name: date(2026, 11, 25)}, today=date(2026, 11, 28), backfill=False
        )
        == []
    )
    assert mospi.plan(
        query, {query.name: date(2026, 11, 20)}, today=date(2026, 11, 28), backfill=False
    ) == [None]


def test_capture_lands_one_file_per_query(tmp_path: Path) -> None:
    landing = Landing(tmp_path / "mospi")
    body = _fixture("iip_2022_2026-09.json")
    transport = Pages({1: (200, body)})
    counts = mospi.capture(
        _fetcher(transport), landing, today=date(2026, 11, 28), names=["iip_2022"], log=False
    )
    assert counts == {"landed": 1, "empty": 0, "failed": 0}
    entry = landing.entries()[("2026-11-28", "iip_2022")]
    assert (landing.root / entry.path).read_bytes() == body + b"\n"
    again = mospi.capture(
        _fetcher(transport), landing, today=date(2026, 11, 28), names=["iip_2022"], log=False
    )
    assert again["landed"] == 0


# --- the store ------------------------------------------------------------------


def _land(landing: Landing, segment: str, query: str, payload: bytes, known: datetime) -> None:
    """A landing at a chosen knowledge time, as `Landing.write` would record it."""
    rel = Path(segment, f"{known.date().isoformat()}_pages.jsonl")
    target = landing.root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    landing.append(
        ManifestEntry(
            trade_date=known.date().isoformat(),
            segment=segment,
            file_format="pages",
            url="https://api.mospi.gov.in/x",
            path=str(rel),
            sha256=sha256_of(payload),
            size_bytes=len(payload),
            rows=1,
            inner_name=query,
            knowledge_time=known.isoformat(),
        )
    )


def _iip(year: int, month: str, index: str) -> dict[str, object]:
    return {
        "year": year,
        "month": month,
        "type": "General",
        "category": "General",
        "sub_category": "",
        "index": index,
        "growth_rate": None,
    }


CAPTURE = datetime(2026, 11, 28, 14, 0, tzinfo=UTC)
SERIES = "iip_2022:general/general:index"


def _two_landings(tmp_path: Path) -> Landing:
    landing = Landing(tmp_path / "landing")
    first = _page([_iip(2026, "August", "120.0")], total_pages=1)
    _land(landing, "iip_2022", "iip_2022", first + b"\n", CAPTURE)
    later = _page([_iip(2026, "August", "121.5"), _iip(2026, "October", "130.0")], total_pages=1)
    _land(landing, "iip_2022", "iip_2022", later + b"\n", CAPTURE + timedelta(days=31))
    return landing


def test_backfill_is_timed_by_rule_and_later_numbers_by_landing(tmp_path: Path) -> None:
    landing = _two_landings(tmp_path)
    root = tmp_path / "derived"
    added = store.build_mospi(landing, now=CAPTURE + timedelta(days=40), root=root)
    assert added == 3
    rows = {(r["period"], r["vintage"]): r for r in store.all_rows(root)}
    august = rows[("2026-08", "backfill_latest")]
    assert august["time_basis"] == "rule"
    assert (
        august["knowledge_time"] == "2026-09-28T17:30:00+05:30"
    )  # IIP: the 28th of the next month
    assert rows[("2026-08", "revision")]["value"] == 121.5
    assert rows[("2026-10", "first_seen")]["time_basis"] == "observed"


def test_history_shows_only_what_was_known(tmp_path: Path) -> None:
    landing = _two_landings(tmp_path)
    root = tmp_path / "derived"
    store.build_mospi(landing, now=CAPTURE + timedelta(days=40), root=root)
    before_release = datetime(2026, 9, 28, 12, 0, tzinfo=IST)
    assert store.history(SERIES, as_of=before_release, root=root) == []
    at_capture = CAPTURE + timedelta(hours=1)
    assert [(p, v) for p, v, _ in store.history(SERIES, as_of=at_capture, root=root)] == [
        ("2026-08", 120.0)
    ]
    later = CAPTURE + timedelta(days=32)
    assert [(p, v) for p, v, _ in store.history(SERIES, as_of=later, root=root)] == [
        ("2026-08", 121.5),
        ("2026-10", 130.0),
    ]
    assert [
        (p, v) for p, v, _ in store.history(SERIES, as_of=later, first_print=True, root=root)
    ] == [
        ("2026-08", 121.5),
        ("2026-10", 130.0),
    ]
    assert store.latest(SERIES, as_of=later, root=root) is not None
    with pytest.raises(ValueError, match="time zone"):
        store.history(SERIES, as_of=datetime(2026, 12, 1), root=root)  # noqa: DTZ001


def test_incremental_build_equals_rebuild_and_rebuild_is_byte_identical(tmp_path: Path) -> None:
    landing = Landing(tmp_path / "landing")
    first = _page([_iip(2026, "August", "120.0")], total_pages=1)
    _land(landing, "iip_2022", "iip_2022", first + b"\n", CAPTURE)
    root = tmp_path / "derived"
    store.build_mospi(landing, now=CAPTURE + timedelta(days=40), root=root)
    later = _page([_iip(2026, "August", "121.5"), _iip(2026, "October", "130.0")], total_pages=1)
    _land(
        Landing(landing.root), "iip_2022", "iip_2022", later + b"\n", CAPTURE + timedelta(days=31)
    )
    assert (
        store.build_mospi(Landing(landing.root), now=CAPTURE + timedelta(days=40), root=root) == 2
    )
    incremental = (root / "mospi.jsonl").read_bytes()
    store.build_mospi(
        Landing(landing.root), now=CAPTURE + timedelta(days=40), root=root, rebuild=True
    )
    assert (root / "mospi.jsonl").read_bytes() == incremental
    store.build_mospi(
        Landing(landing.root), now=CAPTURE + timedelta(days=40), root=root, rebuild=True
    )
    assert (root / "mospi.jsonl").read_bytes() == incremental


def test_a_row_known_after_the_build_is_refused(tmp_path: Path) -> None:
    landing = _two_landings(tmp_path)
    with pytest.raises(ValueError, match="after the build"):
        store.build_mospi(landing, now=CAPTURE + timedelta(days=1), root=tmp_path / "derived")


def test_catalog_lists_series(tmp_path: Path) -> None:
    landing = _two_landings(tmp_path)
    root = tmp_path / "derived"
    store.build_mospi(landing, now=CAPTURE + timedelta(days=40), root=root)
    (entry,) = store.catalog(root)
    assert entry["series"] == SERIES
    assert (entry["count"], entry["first"], entry["last"]) == (2, "2026-08", "2026-10")


def test_queries_are_unique_and_named_for_their_dataset() -> None:
    assert len(mospi.BY_NAME) == len(mospi.QUERIES)
    for query in mospi.QUERIES:
        assert query.name.startswith(query.dataset)
        assert replace(query).name == query.name


def test_gdp_quarters_and_release() -> None:
    assert store.quarter_end({"year": "2026-27", "quarter": "Q1"}) == (2026, 6)
    assert store.quarter_end({"year": "2025-26", "quarter": "Q4"}) == (2026, 3)
    # Q1 2026-27 (April-June): the last day of August, a Monday.
    assert release.release_time("nas", "2022-23", 2026, 6) == datetime(
        2026, 8, 31, 17, 30, tzinfo=IST
    )
    # Q3 2024-25 ended Feb 2025 + 2 months: 28 Feb 2025, a Friday.
    assert release.release_time("nas", "2011-12", 2024, 12).date() == date(2025, 2, 28)
    got = _points("nas_2022_gdp", "nas_2022_gdp.json")
    assert got[("nas_2022_gdp:gross_domestic_product:real", 2026, 6)] == 8136153.0
    assert got[("nas_2022_gdp:gross_domestic_product:nominal", 2026, 6)] == 8826871.0


def test_a_zero_index_is_not_available() -> None:
    record = {
        "year": 2024,
        "month": "October",
        "majorgroup": "Primary articles",
        "item": "Mango",
        "index_value": "0",
    }
    assert list(store.points(mospi.BY_NAME["wpi_2011"], record)) == []
    growth = {
        "year": 2026,
        "month": "May",
        "type": "General",
        "category": "General",
        "index": "120",
        "growth_rate": "0",
    }
    assert [p.value for p in store.points(mospi.BY_NAME["iip_2022"], growth)] == [120.0, 0.0]
