"""Build the fundamental_live tables from the landed filings.

Outputs, under ``derived/fundamental_live/``:

* ``facts.parquet``: every value read from every landed filing, revisions
  included. One row per (company, basis, table, line, period, filing).
* ``served.parquet``: what the API serves. Per (company, basis, table, line,
  period) the latest filing's value, the ratios computed from those, then any
  Screener fill. Each row carries ``event_time`` (the period end) and
  ``knowledge_time`` (when NSE disseminated the filing, or when Screener was
  read), so the API can answer "as known on a date".
* ``companies.json``: symbol, name, ISIN, internal id and basis.
* ``private/mismatches.jsonl`` and ``private/summary.json``: the
  reconciliation with Screener. Never served.
"""

from __future__ import annotations

import dataclasses
import json
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from eulerlab.fundamental_live import lines, screener_fill, sources, xbrl
from eulerlab.fundamental_live.config import Config
from eulerlab.master.identity import InstrumentId, NotAnIsin
from eulerlab.paths import data_path

COLUMNS = (
    "instrument_id",
    "symbol",
    "isin",
    "basis",
    "table",
    "line",
    "period_end",
    "value",
    "unit",
    "method",
    "source_url",
    "knowledge_time",
)


def out_dir() -> Path:
    return data_path("derived/fundamental_live")


def _identity(filings: Sequence[sources.Filing], symbol: str) -> dict[str, str]:
    isin = next(
        (f.isin for f in sorted(filings, key=lambda f: f.filed_at, reverse=True) if f.isin), ""
    )
    try:
        instrument = str(InstrumentId.from_isin(isin)) if isin else ""
    except NotAnIsin:
        instrument = ""
    return {"instrument_id": instrument, "symbol": symbol, "isin": isin}


def filing_rows(
    filing: sources.Filing, payload: bytes, *, since: date, identity: Mapping[str, str], basis: str
) -> list[dict[str, Any]]:
    """The rows one landed XBRL file yields inside the window."""
    instance = xbrl.parse(payload)
    values = (
        lines.shareholding_values(instance)
        if filing.kind == "shareholding"
        else lines.results_values(instance)
    )
    out: list[dict[str, Any]] = []
    for v in values:
        if v.period_end < since:
            continue
        line = lines.BY_KEY.get((v.table, v.line))
        out.append(
            {
                **identity,
                "basis": basis,
                "table": v.table,
                "line": v.line,
                "period_end": v.period_end.isoformat(),
                "value": v.value,
                "unit": line.unit if line else "inr_crore",
                "method": v.method,
                "source_url": filing.xbrl_url,
                "knowledge_time": filing.filed_at.isoformat(),
            }
        )
    return out


def _quarter_end(day: str) -> bool:
    return day[5:] in ("03-31", "06-30", "09-30", "12-31")


def latest(rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Per (table, line, period) the row from the latest filing."""
    best: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in rows:
        if row["table"] == "shareholding" and not _quarter_end(row["period_end"]):
            # Off-cycle patterns (filed before a merger or a buyback) stay in
            # facts.parquet; the page shows quarters.
            continue
        key = (row["table"], row["line"], row["period_end"])
        held = best.get(key)
        if held is None or (row["knowledge_time"], row["source_url"]) > (
            held["knowledge_time"],
            held["source_url"],
        ):
            best[key] = dict(row)
    return [best[k] for k in sorted(best)]


def _days(top: float | None, bottom: float | None) -> float | None:
    if top is None or bottom is None or bottom == 0:
        return None
    return top / bottom * 365


def ratios(served: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Annual ratios from one company's served annual P&L and year-end balance sheet."""
    by: dict[str, dict[str, Mapping[str, Any]]] = defaultdict(dict)
    for row in served:
        if row["table"] in ("profit_loss", "balance_sheet", lines.INPUTS):
            by[row["period_end"]][f"{row['table']}.{row['line']}"] = row

    def val(period: str, key: str) -> float | None:
        row = by.get(period, {}).get(key)
        return None if row is None else float(row["value"])

    out: list[dict[str, Any]] = []
    periods = sorted(p for p, rows in by.items() if "profit_loss.sales" in rows)
    for index, period in enumerate(periods):
        sales = val(period, "profit_loss.sales")
        expenses = val(period, "profit_loss.expenses")
        debtor = _days(val(period, "inputs.trade_receivables"), sales)
        inventory = _days(val(period, "inputs.inventories"), expenses)
        payable = _days(val(period, "inputs.trade_payables"), expenses)
        ca, cl = val(period, "inputs.current_assets"), val(period, "inputs.current_liabilities")
        wc = _days(None if ca is None or cl is None else ca - cl, sales)
        ccc = (
            None
            if debtor is None or inventory is None or payable is None
            else debtor + inventory - payable
        )

        def employed(p: str) -> float | None:
            parts = [val(p, f"balance_sheet.{k}") for k in ("equity_capital", "reserves")]
            if any(x is None for x in parts):
                return None
            return sum(x or 0 for x in parts) + (val(p, "balance_sheet.borrowings") or 0)

        now = employed(period)
        before = employed(periods[index - 1]) if index else None
        base = now if before is None or now is None else (now + before) / 2
        pbt, interest = (
            val(period, "profit_loss.profit_before_tax"),
            val(period, "profit_loss.interest"),
        )
        roce = (
            None
            if pbt is None or base is None or base <= 0
            else (pbt + (interest or 0)) / base * 100
        )
        source = by[period]["profit_loss.sales"]
        for line, value in (
            ("debtor_days", debtor),
            ("inventory_days", inventory),
            ("days_payable", payable),
            ("cash_conversion_cycle", ccc),
            ("working_capital_days", wc),
            ("roce_pct", roce),
        ):
            if value is None:
                continue
            out.append(
                {
                    **{k: source[k] for k in ("instrument_id", "symbol", "isin", "basis")},
                    "table": "ratios",
                    "line": line,
                    "period_end": period,
                    "value": round(value, 4),
                    "unit": lines.BY_KEY[("ratios", line)].unit,
                    "method": "derived",
                    "source_url": source["source_url"],
                    "knowledge_time": source["knowledge_time"],
                }
            )
    return out


def _write(rows: Sequence[Mapping[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    schema = pa.schema([(c, pa.float64() if c == "value" else pa.string()) for c in COLUMNS])
    table = pa.table({c: [r.get(c) for r in rows] for c in COLUMNS}, schema=schema)
    tmp = path.with_suffix(".parquet.part")
    pq.write_table(table, tmp, compression="zstd")
    tmp.replace(path)


def run(config: Config, *, only: Sequence[str] | None = None) -> dict[str, Any]:
    landing = sources.Landing()
    symbols = list(only) if only else landing.symbols()
    facts: list[dict[str, Any]] = []
    served: list[dict[str, Any]] = []
    mismatches: list[dict[str, Any]] = []
    companies: list[dict[str, Any]] = []
    counts: dict[str, int] = defaultdict(int)
    gaps: list[dict[str, str]] = []
    by_line: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for symbol in sorted(symbols):
        filings = landing.filings(symbol)
        chosen = sources.choose(filings, config.since)
        identity = _identity(filings, symbol)
        results = [f for f in chosen if f.kind != "shareholding"]
        basis = results[0].basis if results else "consolidated"
        rows: list[dict[str, Any]] = []
        for filing in chosen:
            path = landing.file_path(filing.file_name)
            if not landing.held(path):
                counts["files_missing"] += 1
                continue
            try:
                rows.extend(
                    filing_rows(
                        filing,
                        landing.read(path),
                        since=config.since,
                        identity=identity,
                        basis=basis,
                    )
                )
                counts["files_read"] += 1
            except xbrl.NotXbrl:
                counts["files_unreadable"] += 1
        facts.extend(rows)
        listing = landing.latest_listing("results", symbol)
        if listing is not None:
            for gap in sources.missing_xbrl(
                json.loads(landing.read(listing)), filings, config.since
            ):
                if gap["basis"] == basis:
                    gaps.append(gap)
        company = latest(rows)
        company.extend(ratios(company))

        columns = screener_fill.load_columns(symbol)
        if columns is not None:
            if not results and columns.get("consolidated"):
                basis = "consolidated" if columns["consolidated"][0] else "standalone"
            cells = screener_fill.cells(symbol, columns, config.since)
            if results and basis == "standalone":
                # The company filed no consolidated results in the window, yet
                # the Screener snapshot can still be flagged consolidated
                # (4 of 10 in batch 2): its numbers are the standalone ones.
                cells = [dataclasses.replace(c, basis="standalone") for c in cells]
            rec = screener_fill.reconcile(
                symbol,
                company,
                cells,
                basis=basis,
                identity=identity,
                tol=config.tolerance,
                fill=config.fill_from_screener,
            )
            company.extend(rec.fills)
            mismatches.extend(rec.mismatches)
            counts["compared"] += rec.compared
            counts["matched"] += rec.matched
            counts["filled"] += len(rec.fills)
            counts["other_basis"] += rec.other_basis
            for m in rec.mismatches:
                by_line[f"{m['table']}.{m['line']}"]["mismatched"] += 1
            for f in rec.fills:
                by_line[f"{f['table']}.{f['line']}"]["filled"] += 1
        else:
            counts["no_screener_snapshot"] += 1

        company = [r for r in company if r["table"] != lines.INPUTS]
        for row in company:
            counts[f"served_{row['method']}"] += 1
        served.extend(company)
        if company:
            name = next((f.name for f in filings if f.name), "")
            companies.append({**identity, "name": name, "basis": basis})

    root = out_dir()
    _write(facts, root / "facts.parquet")
    _write(served, root / "served.parquet")
    (root / "companies.json").write_text(
        json.dumps(sorted(companies, key=lambda c: c["symbol"]), indent=1), encoding="utf-8"
    )
    private = root / "private"
    private.mkdir(parents=True, exist_ok=True)
    with (private / "mismatches.jsonl").open("w", encoding="utf-8") as handle:
        for m in mismatches:
            handle.write(json.dumps(m) + "\n")
    with (root / "gaps.jsonl").open("w", encoding="utf-8") as handle:
        for gap in gaps:
            handle.write(json.dumps(gap) + "\n")
    summary = {
        "since": config.since.isoformat(),
        "filings_without_xbrl": len(gaps),
        "companies": len(companies),
        **dict(sorted(counts.items())),
        "mismatches": len(mismatches),
        "mismatch_rate": round(len(mismatches) / counts["compared"], 4)
        if counts["compared"]
        else None,
        "by_line": {k: dict(v) for k, v in sorted(by_line.items())},
    }
    (private / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return summary
