"""The read-only fundamental_live API for MarketMatrix (ADR-220).

It serves the six company-page tables from ``derived/fundamental_live/
served.parquet`` and ``companies.json``, and reads nothing else: no Screener
module is imported, and the private reconciliation folder is never opened
(`tests/test_fundamental_live.py` checks both). Every number comes with its
source link, how it was obtained, and when it became public. There is no fair
value and no write route.

Run: ``make fundamental-live-api`` (port 8010 from config).

``as_of`` (YYYY-MM-DD) answers with what was public by the end of that day,
using each value's knowledge time.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from eulerlab.fundamental_live.lines import LINES, TABLES
from eulerlab.paths import data_path

VERSION = "1"


class Cell(BaseModel):
    value: float
    method: str
    """xbrl: read straight from the filing. derived: arithmetic on that filing's
    own numbers. extracted: read from the filing's PDF."""
    source_url: str
    known_at: str
    """When the exchange disseminated the filing (ISO 8601, IST)."""


class Row(BaseModel):
    line: str
    label: str
    unit: str
    cells: list[Cell | None]


class TableOut(BaseModel):
    name: str
    periods: list[str]
    rows: list[Row]


class Company(BaseModel):
    symbol: str
    name: str
    isin: str
    instrument_id: str
    basis: str


class CompanyPage(BaseModel):
    company: Company
    as_of: str | None
    tables: list[TableOut]


class LineSchema(BaseModel):
    table: str
    line: str
    label: str
    unit: str


class Schema(BaseModel):
    version: str
    tables: list[str]
    lines: list[LineSchema]
    methods: dict[str, str]
    units: dict[str, str]


def root() -> Path:
    return data_path("derived/fundamental_live")


@dataclass
class _Store:
    mtime: float = -1.0
    rows: list[dict[str, Any]] | None = None
    companies: dict[str, dict[str, Any]] | None = None


_store = _Store()
_lock = threading.Lock()


def _load() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    served = root() / "served.parquet"
    if not served.exists():
        return [], {}
    mtime = served.stat().st_mtime
    with _lock:
        if _store.rows is None or _store.mtime != mtime:
            table = pq.read_table(served)
            _store.rows = table.to_pylist()
            listing = root() / "companies.json"
            companies = json.loads(listing.read_text(encoding="utf-8")) if listing.exists() else []
            _store.companies = {c["symbol"]: c for c in companies}
            _store.mtime = mtime
        return _store.rows or [], _store.companies or {}


def _known_by(knowledge_time: str, as_of: date | None) -> bool:
    if as_of is None:
        return True
    try:
        return datetime.fromisoformat(knowledge_time).date() <= as_of
    except ValueError:
        return False


def page(symbol: str, as_of: date | None = None) -> CompanyPage | None:
    rows, companies = _load()
    company = companies.get(symbol.upper())
    if company is None:
        return None
    mine = [
        r
        for r in rows
        if r["symbol"] == company["symbol"]
        and r["method"] != "screener"
        and _known_by(str(r["knowledge_time"]), as_of)
    ]
    # Several filings can report one period (an original and its revision);
    # serve the latest known by `as_of`.
    best: dict[tuple[str, str, str], dict[str, Any]] = {}
    for r in mine:
        key = (r["table"], r["line"], r["period_end"])
        if key not in best or r["knowledge_time"] > best[key]["knowledge_time"]:
            best[key] = r
    tables: list[TableOut] = []
    for name in TABLES:
        cells = {(k[1], k[2]): v for k, v in best.items() if k[0] == name}
        periods = sorted({p for _, p in cells})
        out_rows = []
        for line in (ln for ln in LINES if ln.table == name):
            values = [cells.get((line.id, p)) for p in periods]
            if not any(values):
                continue
            out_rows.append(
                Row(
                    line=line.id,
                    label=line.label,
                    unit=line.unit,
                    cells=[
                        None
                        if v is None
                        else Cell(
                            value=float(v["value"]),
                            method=str(v["method"]),
                            source_url=str(v["source_url"]),
                            known_at=str(v["knowledge_time"]),
                        )
                        for v in values
                    ],
                )
            )
        tables.append(TableOut(name=name, periods=periods, rows=out_rows))
    return CompanyPage(
        company=Company(**{k: str(company.get(k, "")) for k in Company.model_fields}),
        as_of=None if as_of is None else as_of.isoformat(),
        tables=tables,
    )


app = FastAPI(title="fundamental_live", version=VERSION, docs_url="/v1/docs")


@app.get("/v1/health")
def health() -> dict[str, Any]:
    rows, companies = _load()
    return {"ok": bool(rows), "companies": len(companies), "values": len(rows)}


@app.get("/v1/schema", response_model=Schema)
def schema() -> Schema:
    return Schema(
        version=VERSION,
        tables=list(TABLES),
        lines=[
            LineSchema(table=ln.table, line=ln.id, label=ln.label, unit=ln.unit) for ln in LINES
        ],
        methods={
            "xbrl": "read straight from the exchange XBRL filing",
            "derived": "arithmetic on numbers of the same filing (e.g. operating profit)",
            "extracted": "read from the filing's PDF where no XBRL exists",
        },
        units={
            "inr_crore": "rupees crore",
            "inr": "rupees",
            "percent": "percent",
            "days": "days",
            "count": "count",
        },
    )


@app.get("/v1/companies", response_model=list[Company])
def companies() -> list[Company]:
    _, listing = _load()
    return [
        Company(**{k: str(c.get(k, "")) for k in Company.model_fields})
        for _, c in sorted(listing.items())
    ]


@app.get("/v1/companies/{symbol}", response_model=CompanyPage)
def company(symbol: str, as_of: date | None = None) -> CompanyPage:
    result = page(symbol, as_of)
    if result is None:
        raise HTTPException(status_code=404, detail=f"no fundamentals for {symbol}")
    return result


@app.get("/v1/companies/{symbol}/{table}", response_model=TableOut)
def company_table(symbol: str, table: str, as_of: date | None = None) -> TableOut:
    if table not in TABLES:
        raise HTTPException(status_code=404, detail=f"unknown table {table}; one of {list(TABLES)}")
    result = page(symbol, as_of)
    if result is None:
        raise HTTPException(status_code=404, detail=f"no fundamentals for {symbol}")
    return next(t for t in result.tables if t.name == table)
