"""fundamental_live: real NSE XBRL files in, company-page tables out (ADR-220).

The fixtures are real filings fetched 2026-11-21 (research 203): TCS Sep-2024
(Ind-AS), HDFC Bank Sep-2024 (banking format), Valecha Engineering Sep-2026
(SEBI integrated filing) and Alkem Sep-2026 (shareholding pattern).
"""

from __future__ import annotations

import ast
import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from eulerlab.fundamental_live import build, lines, screener_fill, sources, xbrl
from eulerlab.fundamental_live.config import Config, Tolerance, load

FIXTURES = Path(__file__).parent / "fixtures" / "fundamental_live"
PACKAGE = Path(__file__).parents[1] / "src" / "eulerlab" / "fundamental_live"


def _values(name: str) -> dict[tuple[str, str], float]:
    instance = xbrl.parse((FIXTURES / name).read_bytes())
    found = (
        lines.shareholding_values(instance)
        if name.startswith("shp")
        else lines.results_values(instance)
    )
    return {(v.table, v.line): v.value for v in found}


def test_indas_quarter_and_balance_sheet() -> None:
    v = _values("indas_tcs_2024-09.xml")
    assert v[("quarters", "sales")] == pytest.approx(64259.0)
    assert v[("quarters", "net_profit")] == pytest.approx(11955.0)
    assert v[("quarters", "operating_profit")] == pytest.approx(64259.0 - 47528.0)
    assert v[("balance_sheet", "total_assets")] == pytest.approx(161124.0)
    # A September filing holds six months of cash flow, which is not an annual figure.
    assert ("cash_flow", "cash_from_operating") not in v
    assert ("profit_loss", "sales") not in v


def test_bank_format_uses_interest_lines() -> None:
    v = _values("banking_hdfcbank_2024-09.xml")
    assert v[("quarters", "sales")] == pytest.approx(83001.72)
    assert v[("quarters", "interest")] == pytest.approx(45414.21)
    # The bank's total assets has no unit in the file; total liabilities stands in.
    assert v[("balance_sheet", "total_assets")] == pytest.approx(
        v[("balance_sheet", "total_liabilities")]
    )
    assert v[("balance_sheet", "deposits")] > 0


def test_integrated_filing_reads_like_the_old_format() -> None:
    v = _values("integrated_valechaeng_2026-09.xml")
    assert v[("quarters", "sales")] == pytest.approx(8.2)
    assert ("balance_sheet", "total_assets") in v


def test_shareholding_from_share_counts() -> None:
    v = _values("shp_alkem_2026-09.xml")
    assert v[("shareholding", "promoters_pct")] == pytest.approx(49.7, abs=0.01)
    assert v[("shareholding", "fii_pct")] == pytest.approx(10.32, abs=0.01)
    assert sum(
        v[("shareholding", k)]
        for k in ("promoters_pct", "fii_pct", "dii_pct", "government_pct", "public_pct")
    ) == pytest.approx(100.0)


def test_entity_declarations_are_refused() -> None:
    with pytest.raises(xbrl.NotXbrl):
        xbrl.parse(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x/>')


def _filing(kind: sources.Kind, basis: str, period: date, name: str) -> sources.Filing:
    return sources.Filing(
        kind=kind,
        symbol="X",
        isin="INE000A01010",
        name="X Ltd",
        period_end=period,
        basis=basis,  # type: ignore[arg-type]
        xbrl_url=f"https://nsearchives.nseindia.com/corporate/xbrl/{name}.xml",
        filed_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def test_choose_prefers_consolidated_inside_the_window() -> None:
    rows = [
        _filing("results", "consolidated", date(2024, 6, 30), "a"),
        _filing("results", "standalone", date(2024, 6, 30), "b"),
        _filing("results", "standalone", date(2019, 6, 30), "c"),
        _filing("shareholding", "none", date(2024, 6, 30), "d"),
    ]
    picked = {f.file_name for f in sources.choose(rows, date(2021, 3, 31))}
    assert picked == {"a.xml", "d.xml"}


def test_listing_skips_rows_without_a_file() -> None:
    payload = [
        {
            "symbol": "X",
            "toDate": "30-Sep-2024",
            "broadCastDate": "10-Oct-2024 18:00:01",
            "consolidated": "Consolidated",
            "xbrl": "https://nsearchives.nseindia.in/corporate/xbrl/-",
        },
        {
            "symbol": "X",
            "toDate": "30-Sep-2024",
            "broadCastDate": "10-Oct-2024 18:00:01",
            "consolidated": "Consolidated",
            "xbrl": "https://nsearchives.nseindia.in/corporate/xbrl/A.xml",
        },
    ]
    found = sources.parse_listing("results", "X", payload)
    assert [f.file_name for f in found] == ["A.xml"]
    assert found[0].filed_at.utcoffset() is not None


def test_latest_keeps_the_revision() -> None:
    base = {"table": "quarters", "line": "sales", "period_end": "2024-06-30"}
    rows = [
        {**base, "value": 1.0, "knowledge_time": "2024-07-10T10:00:00+05:30", "source_url": "a"},
        {**base, "value": 2.0, "knowledge_time": "2024-08-01T10:00:00+05:30", "source_url": "b"},
    ]
    assert build.latest(rows)[0]["value"] == 2.0


def test_screener_never_fills_by_default() -> None:
    assert Config().fill_from_screener is False
    assert load().fill_from_screener is False
    cell = screener_fill.ScreenerCell(
        "quarters", "sales", date(2024, 6, 30), 10.0, "consolidated", "t"
    )
    rec = screener_fill.reconcile(
        "X", [], [cell], basis="consolidated", identity={}, tol=Tolerance(), fill=False
    )
    assert rec.fills == []


def test_mismatch_is_reported_not_served() -> None:
    ours = [
        {
            "table": "quarters",
            "line": "sales",
            "period_end": "2024-06-30",
            "value": 100.0,
            "method": "xbrl",
            "source_url": "u",
        }
    ]
    cell = screener_fill.ScreenerCell(
        "quarters", "sales", date(2024, 6, 30), 120.0, "consolidated", "t"
    )
    rec = screener_fill.reconcile(
        "X", ours, [cell], basis="consolidated", identity={}, tol=Tolerance(), fill=False
    )
    assert rec.compared == 1 and len(rec.mismatches) == 1
    assert ours[0]["value"] == 100.0


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{a.name}" for a in node.names)
        elif isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
    return names


def test_api_reads_no_screener_data() -> None:
    imported = _imports(PACKAGE / "api.py")
    banned = ("screener", "fundamentals", "company_page")
    assert not [m for m in imported if any(b in m for b in banned)]
    assert "private" not in (PACKAGE / "api.py").read_text(encoding="utf-8").replace(
        "the private reconciliation folder is never opened", ""
    )


def test_api_serves_tables_with_sources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from eulerlab.fundamental_live import api

    monkeypatch.setenv("EULERLAB_DATA_DIR", str(tmp_path))
    out = tmp_path / "derived" / "fundamental_live"
    identity = {
        "instrument_id": "INE467B",
        "symbol": "TCS",
        "isin": "INE467B01029",
        "basis": "consolidated",
    }
    rows = [
        {
            **identity,
            "table": "quarters",
            "line": "sales",
            "period_end": "2024-09-30",
            "value": 64259.0,
            "unit": "inr_crore",
            "method": "xbrl",
            "source_url": "https://x/a.xml",
            "knowledge_time": "2024-10-10T18:00:00+05:30",
        },
        {
            **identity,
            "table": "quarters",
            "line": "sales",
            "period_end": "2024-12-31",
            "value": 63973.0,
            "unit": "inr_crore",
            "method": "xbrl",
            "source_url": "https://x/b.xml",
            "knowledge_time": "2025-01-09T18:00:00+05:30",
        },
        {
            **identity,
            "table": "quarters",
            "line": "net_profit",
            "period_end": "2024-12-31",
            "value": 1.0,
            "unit": "inr_crore",
            "method": "screener",
            "source_url": "https://www.screener.in/",
            "knowledge_time": "2025-01-09T18:00:00+05:30",
        },
    ]
    build._write(rows, out / "served.parquet")
    (out / "companies.json").write_text(json.dumps([{**identity, "name": "TCS Ltd"}]))
    client = TestClient(api.app)

    page = client.get("/v1/companies/TCS").json()
    quarters = next(t for t in page["tables"] if t["name"] == "quarters")
    assert quarters["periods"] == ["2024-09-30", "2024-12-31"]
    assert [r["line"] for r in quarters["rows"]] == ["sales"]  # the Screener row is never served
    assert quarters["rows"][0]["cells"][0]["source_url"] == "https://x/a.xml"

    earlier = client.get("/v1/companies/TCS/quarters", params={"as_of": "2024-11-01"}).json()
    assert earlier["periods"] == ["2024-09-30"]
    assert client.get("/v1/companies/NOPE").status_code == 404
    assert len(client.get("/v1/schema").json()["tables"]) == 6
