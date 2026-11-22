"""Compare filing values with the Screener snapshots, and fill the blanks.

The only module of fundamental_live that reads Screener data. It runs at build
time; the API never imports it and never opens a Screener file.

Two outputs:

* **Fills.** A (line, period) the filings have no value for, inside the served
  window and on the same basis (consolidated or standalone), takes Screener's
  value with method ``screener`` and a link to the Screener page. Operator
  decision 2026-11-21 (ADR-220); `fill_from_screener: false` turns it off.
* **Mismatches.** Where both have a value and they differ by more than the
  tolerance, a private record. The filing value is what is served; a mismatch
  is first suspected to be our parser's mistake, so the report groups them by
  line to show which mappings to look at. It is written under
  ``derived/fundamental_live/private/``, which the API never reads.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from eulerlab.fundamental_live.config import Tolerance
from eulerlab.fundamental_live.lines import BY_KEY

SECTIONS = {
    "quarters": "quarters",
    "profit-loss": "profit_loss",
    "balance-sheet": "balance_sheet",
    "cash-flow": "cash_flow",
    "ratios": "ratios",
    "shareholding": "shareholding",
}
LABELS: dict[str, str] = {
    "Sales": "sales",
    "Revenue": "sales",
    "Expenses": "expenses",
    "Operating Profit": "operating_profit",
    "Financing Profit": "operating_profit",
    "OPM %": "opm_pct",
    "Financing Margin %": "opm_pct",
    "Other Income": "other_income",
    "Interest": "interest",
    "Depreciation": "depreciation",
    "Profit before tax": "profit_before_tax",
    "Tax %": "tax_pct",
    "Net Profit": "net_profit",
    "EPS in Rs": "eps",
    "Equity Capital": "equity_capital",
    "Reserves": "reserves",
    "Deposits": "deposits",
    "Borrowings": "borrowings",
    "Borrowing": "borrowings",
    "Other Liabilities": "other_liabilities",
    "Total Liabilities": "total_liabilities",
    "Fixed Assets": "fixed_assets",
    "CWIP": "cwip",
    "Investments": "investments",
    "Other Assets": "other_assets",
    "Total Assets": "total_assets",
    "Cash from Operating Activity": "cash_from_operating",
    "Cash from Investing Activity": "cash_from_investing",
    "Cash from Financing Activity": "cash_from_financing",
    "Net Cash Flow": "net_cash_flow",
    "Free Cash Flow": "free_cash_flow",
    "Debtor Days": "debtor_days",
    "Inventory Days": "inventory_days",
    "Days Payable": "days_payable",
    "Cash Conversion Cycle": "cash_conversion_cycle",
    "Working Capital Days": "working_capital_days",
    "ROCE %": "roce_pct",
    "Promoters": "promoters_pct",
    "FIIs": "fii_pct",
    "DIIs": "dii_pct",
    "Government": "government_pct",
    "Public": "public_pct",
    "No. of Shareholders": "shareholders",
}


@dataclass(frozen=True)
class ScreenerCell:
    table: str
    line: str
    period_end: date
    value: float
    basis: str
    knowledge_time: str


def cells(symbol: str, columns: Mapping[str, Sequence[Any]], since: date) -> list[ScreenerCell]:
    """Screener's cells for our lines and window, from one snapshot's columns."""
    out: list[ScreenerCell] = []
    n = len(columns.get("section", []))
    for i in range(n):
        table = SECTIONS.get(str(columns["section"][i]))
        line = LABELS.get(str(columns["row_label"][i]).strip())
        value = columns["value"][i]
        if table is None or line is None or value is None or (table, line) not in BY_KEY:
            continue
        try:
            period = date.fromisoformat(str(columns["period"][i])[:10])
        except ValueError:
            continue
        if period < since:
            continue
        consolidated = columns.get("consolidated", [True] * n)[i]
        out.append(
            ScreenerCell(
                table=table,
                line=line,
                period_end=period,
                value=float(value),
                basis="consolidated" if consolidated else "standalone",
                knowledge_time=str(columns.get("knowledge_time", [""] * n)[i]),
            )
        )
    return out


def page_url(symbol: str, basis: str) -> str:
    suffix = "consolidated/" if basis == "consolidated" else ""
    return f"https://www.screener.in/company/{symbol}/{suffix}"


def agrees(a: float, b: float, unit: str, tol: Tolerance) -> bool:
    absolute = {"inr_crore": tol.money_abs, "percent": tol.percent_abs}.get(unit, tol.other_abs)
    if unit == "count":
        absolute = 0.0
    return abs(a - b) <= max(absolute, tol.relative * max(abs(a), abs(b)))


@dataclass
class Reconciled:
    fills: list[dict[str, Any]] = field(default_factory=list)
    mismatches: list[dict[str, Any]] = field(default_factory=list)
    compared: int = 0
    matched: int = 0
    other_basis: int = 0


def reconcile(
    symbol: str,
    served: Iterable[Mapping[str, Any]],
    screener: Iterable[ScreenerCell],
    *,
    basis: str,
    identity: Mapping[str, str],
    tol: Tolerance,
    fill: bool,
) -> Reconciled:
    """Compare one company's served filing rows with its Screener cells."""
    ours = {(r["table"], r["line"], r["period_end"]): r for r in served}
    out = Reconciled()
    for cell in screener:
        line = BY_KEY[(cell.table, cell.line)]
        key = (cell.table, cell.line, cell.period_end.isoformat())
        same_basis = cell.table == "shareholding" or cell.basis == basis
        have = ours.get(key)
        if have is not None:
            if not same_basis:
                out.other_basis += 1
                continue
            out.compared += 1
            if agrees(float(have["value"]), cell.value, line.unit, tol):
                out.matched += 1
            else:
                out.mismatches.append(
                    {
                        "symbol": symbol,
                        "table": cell.table,
                        "line": cell.line,
                        "period_end": key[2],
                        "filing": have["value"],
                        "screener": cell.value,
                        "method": have["method"],
                        "source_url": have["source_url"],
                    }
                )
            continue
        if not fill or not same_basis:
            if not same_basis:
                out.other_basis += 1
            continue
        out.fills.append(
            {
                **identity,
                "basis": basis,
                "table": cell.table,
                "line": cell.line,
                "period_end": key[2],
                "value": cell.value,
                "unit": line.unit,
                "method": "screener",
                "source_url": page_url(symbol, cell.basis),
                "knowledge_time": cell.knowledge_time,
            }
        )
    return out


def load_columns(symbol: str) -> dict[str, list[Any]] | None:
    """The newest Screener snapshot for a company, or None."""
    from eulerlab.features import company_page

    relative = company_page.latest_file(symbol)
    if relative is None:
        return None
    return company_page.read_columns(relative)
