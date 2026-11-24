"""Turn one results or shareholding filing into company-page lines.

The six tables and their lines are fixed here so the API schema, the build and
the reconciliation agree on one list. Line names follow what a reader of an
Indian company page expects (Sales, Operating Profit, Reserves, ...); the
values come only from the filing in hand.

Each value carries a method:

* ``xbrl``: one element read straight from the filing.
* ``derived``: arithmetic on elements of the same filing (operating profit =
  sales - expenses, tax %), so its source is still that one filing.

Banks file a different format (interest earned and expended, provisions, no
"revenue from operations"), so their lines are built from those elements: the
revenue line is interest earned and operating profit is the financing profit,
which is how Indian company pages show banks.

Money is in ₹ crore, EPS in ₹, percentages in percent.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Literal

from eulerlab.fundamental_live.xbrl import Context, Instance

Table = Literal["quarters", "profit_loss", "balance_sheet", "cash_flow", "ratios", "shareholding"]
TABLES: tuple[Table, ...] = (
    "quarters",
    "profit_loss",
    "balance_sheet",
    "cash_flow",
    "ratios",
    "shareholding",
)
Unit = Literal["inr_crore", "inr", "percent", "days", "count"]
CRORE = 1e7


@dataclass(frozen=True)
class Line:
    table: Table
    id: str
    label: str
    unit: Unit


def _lines(table: Table, *rows: tuple[str, str, Unit]) -> tuple[Line, ...]:
    return tuple(Line(table, i, label, unit) for i, label, unit in rows)


_PNL: tuple[tuple[str, str, Unit], ...] = (
    ("sales", "Sales", "inr_crore"),
    ("expenses", "Expenses", "inr_crore"),
    ("operating_profit", "Operating Profit", "inr_crore"),
    ("opm_pct", "OPM %", "percent"),
    ("other_income", "Other Income", "inr_crore"),
    ("interest", "Interest", "inr_crore"),
    ("depreciation", "Depreciation", "inr_crore"),
    ("profit_before_tax", "Profit before tax", "inr_crore"),
    ("tax_pct", "Tax %", "percent"),
    ("net_profit", "Net Profit", "inr_crore"),
    ("eps", "EPS in Rs", "inr"),
)

LINES: tuple[Line, ...] = (
    *_lines("quarters", *_PNL),
    *_lines("profit_loss", *_PNL),
    *_lines(
        "balance_sheet",
        ("equity_capital", "Equity Capital", "inr_crore"),
        ("reserves", "Reserves", "inr_crore"),
        ("deposits", "Deposits", "inr_crore"),
        ("borrowings", "Borrowings", "inr_crore"),
        ("other_liabilities", "Other Liabilities", "inr_crore"),
        ("total_liabilities", "Total Liabilities", "inr_crore"),
        ("fixed_assets", "Fixed Assets", "inr_crore"),
        ("cwip", "CWIP", "inr_crore"),
        ("investments", "Investments", "inr_crore"),
        ("other_assets", "Other Assets", "inr_crore"),
        ("total_assets", "Total Assets", "inr_crore"),
    ),
    *_lines(
        "cash_flow",
        ("cash_from_operating", "Cash from Operating Activity", "inr_crore"),
        ("cash_from_investing", "Cash from Investing Activity", "inr_crore"),
        ("cash_from_financing", "Cash from Financing Activity", "inr_crore"),
        ("net_cash_flow", "Net Cash Flow", "inr_crore"),
        ("free_cash_flow", "Free Cash Flow", "inr_crore"),
    ),
    *_lines(
        "ratios",
        ("debtor_days", "Debtor Days", "days"),
        ("inventory_days", "Inventory Days", "days"),
        ("days_payable", "Days Payable", "days"),
        ("cash_conversion_cycle", "Cash Conversion Cycle", "days"),
        ("working_capital_days", "Working Capital Days", "days"),
        ("roce_pct", "ROCE %", "percent"),
    ),
    *_lines(
        "shareholding",
        ("promoters_pct", "Promoters", "percent"),
        ("fii_pct", "FIIs", "percent"),
        ("dii_pct", "DIIs", "percent"),
        ("government_pct", "Government", "percent"),
        ("public_pct", "Public", "percent"),
        ("shareholders", "No. of Shareholders", "count"),
    ),
)
BY_KEY: dict[tuple[str, str], Line] = {(line.table, line.id): line for line in LINES}

INPUTS = "inputs"
"""Balance-sheet detail kept only to compute ratios; not one of the six tables."""


@dataclass(frozen=True)
class Value:
    table: str
    line: str
    period_end: date
    value: float
    method: Literal["xbrl", "derived"]


class _Facts:
    """Numeric facts of one period, with tracking of which lines were derived."""

    def __init__(self, values: Mapping[str, float]) -> None:
        self.values = values

    def get(self, *names: str) -> float | None:
        for name in names:
            if name in self.values:
                return self.values[name]
        return None

    def total(self, *names: str) -> float | None:
        present = [self.values[n] for n in names if n in self.values]
        return sum(present) if present else None


def _money(value: float | None) -> float | None:
    return None if value is None else value / CRORE


def _minus(a: float | None, *rest: float | None) -> float | None:
    if a is None:
        return None
    return a - sum(r for r in rest if r is not None)


def _pct(top: float | None, bottom: float | None) -> float | None:
    if top is None or bottom is None or bottom == 0:
        return None
    return top / bottom * 100


Row = tuple[str, float | None, Literal["xbrl", "derived"]]


def is_bank(facts: Mapping[str, float]) -> bool:
    return "InterestEarned" in facts and "InterestExpended" in facts


def _pnl(f: _Facts, bank: bool) -> list[Row]:
    if bank:
        sales = _money(f.get("InterestEarned"))
        interest = _money(f.get("InterestExpended"))
        expenses = _money(f.total("OperatingExpenses", "ProvisionsOtherThanTaxAndContingencies"))
        operating = _minus(sales, interest, expenses)
        depreciation = None
        pbt = _money(f.get("ProfitLossFromOrdinaryActivitiesBeforeTax", "ProfitBeforeTax"))
        net = _money(
            f.get(
                "ProfitLossAfterTaxesMinorityInterestAndShareOfProfitLossOfAssociates",
                "ProfitLossForThePeriod",
            )
        )
        eps = f.get("BasicEarningsPerShareAfterExtraordinaryItems")
        other = _money(f.get("OtherIncome"))
    else:
        sales = _money(f.get("RevenueFromOperations"))
        interest = _money(f.get("FinanceCosts"))
        depreciation = _money(f.get("DepreciationDepletionAndAmortisationExpense"))
        expenses = _minus(_money(f.get("Expenses")), interest, depreciation)
        operating = _minus(sales, expenses)
        pbt = _money(f.get("ProfitBeforeTax"))
        net = _money(f.get("ProfitLossForPeriod"))
        eps = f.get(
            "BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations",
            "BasicEarningsLossPerShareFromContinuingOperations",
        )
        # Exceptional items go into Other Income, so that operating profit +
        # other income - interest - depreciation = profit before tax, as on
        # Indian company pages (batch 1 check, 2026-11-24).
        other = _money(f.total("OtherIncome", "ExceptionalItemsBeforeTax"))
    tax = _money(f.get("TaxExpense"))
    return [
        ("sales", sales, "xbrl"),
        ("expenses", expenses, "derived"),
        ("operating_profit", operating, "derived"),
        ("opm_pct", _pct(operating, sales), "derived"),
        ("other_income", other, "derived"),
        ("interest", interest, "xbrl"),
        ("depreciation", depreciation, "xbrl"),
        ("profit_before_tax", pbt, "xbrl"),
        # Over the size of the profit: a tax charge on a loss reads as a positive rate.
        ("tax_pct", _pct(tax, None if pbt is None else abs(pbt)), "derived"),
        ("net_profit", net, "xbrl"),
        ("eps", eps, "xbrl"),
    ]


def _balance_sheet(f: _Facts, bank: bool) -> list[Row]:
    if bank:
        capital = _money(f.get("Capital"))
        reserves = _money(f.get("ReservesAndSurplus"))
        deposits = _money(f.get("Deposits"))
        borrowings = _money(f.get("Borrowings"))
        total_l = _money(f.get("CapitalAndLiabilities"))
        fixed = _money(f.get("FixedAssets"))
        cwip = None
        investments = _money(f.get("Investments"))
    else:
        capital = _money(f.get("EquityShareCapital"))
        reserves = _money(f.get("OtherEquity"))
        nbfc = "DebtSecurities" in f.values or "SubordinatedLiabilities" in f.values
        deposits = _money(f.get("Deposits")) if nbfc else None
        borrowings = _money(
            f.total("DebtSecurities", "Borrowings", "SubordinatedLiabilities")
            if nbfc
            else f.total("BorrowingsNoncurrent", "BorrowingsCurrent")
        )
        total_l = _money(f.get("EquityAndLiabilities"))
        fixed = _money(
            f.total(
                "PropertyPlantAndEquipment",
                "Goodwill",
                "OtherIntangibleAssets",
                "InvestmentProperty",
            )
        )
        cwip = _money(f.get("CapitalWorkInProgress"))
        investments = _money(
            f.get("Investments")
            if nbfc
            else f.total(
                "NoncurrentInvestments",
                "CurrentInvestments",
                "InvestmentsAccountedForUsingEquityMethod",
            )
        )
    # A bank's total assets once came without a unit, so the parser reads it as
    # text; its balance sheet balances, so total liabilities stands in.
    total_a = _money(f.get("Assets", "CapitalAndLiabilities", "EquityAndLiabilities"))
    other_l = _minus(total_l, capital, reserves, deposits, borrowings)
    other_a = _minus(total_a, fixed, cwip, investments)
    return [
        ("equity_capital", capital, "xbrl"),
        ("reserves", reserves, "xbrl"),
        ("deposits", deposits, "xbrl"),
        ("borrowings", borrowings, "derived"),
        ("other_liabilities", other_l, "derived"),
        ("total_liabilities", total_l, "xbrl"),
        ("fixed_assets", fixed, "derived"),
        ("cwip", cwip, "xbrl"),
        ("investments", investments, "derived"),
        ("other_assets", other_a, "derived"),
        ("total_assets", total_a, "xbrl"),
    ]


def _inputs(f: _Facts) -> list[Row]:
    return [
        (
            "trade_receivables",
            _money(
                f.total("TradeReceivablesCurrent", "TradeReceivablesNoncurrent", "TradeReceivables")
            ),
            "derived",
        ),
        ("inventories", _money(f.get("Inventories")), "xbrl"),
        (
            "trade_payables",
            _money(f.total("TradePayablesCurrent", "TradePayablesNoncurrent")),
            "derived",
        ),
        ("current_assets", _money(f.get("CurrentAssets")), "xbrl"),
        ("current_liabilities", _money(f.get("CurrentLiabilities")), "xbrl"),
    ]


def _cash_flow(f: _Facts) -> list[Row]:
    cfo = _money(f.get("CashFlowsFromUsedInOperatingActivities"))
    cfi = _money(f.get("CashFlowsFromUsedInInvestingActivities"))
    cff = _money(f.get("CashFlowsFromUsedInFinancingActivities"))
    net = None if None in (cfo, cfi, cff) else (cfo or 0) + (cfi or 0) + (cff or 0)
    capex = _money(
        f.total(
            "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
            "PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities",
        )
    )
    return [
        ("cash_from_operating", cfo, "xbrl"),
        ("cash_from_investing", cfi, "xbrl"),
        ("cash_from_financing", cff, "xbrl"),
        ("net_cash_flow", net, "derived"),
        ("free_cash_flow", _minus(cfo, capex) if capex is not None else None, "derived"),
    ]


def _group(instance: Instance, keep: Callable[[Context], bool]) -> dict[date, dict[str, float]]:
    out: dict[date, dict[str, float]] = {}
    # The "One" contexts are the period itself. Some filers date the
    # year-to-date context ("Four") like the quarter (3IINFOLTD Dec-2024), so
    # where two facts share a period the "One" fact must win.
    facts = sorted(instance.plain(), key=lambda f: not f.context.id.startswith("One"))
    for fact in facts:
        ctx = fact.context
        if not keep(ctx) or ctx.as_of is None or fact.value is None:
            continue
        out.setdefault(ctx.as_of, {}).setdefault(fact.name, fact.value)
    return out


def results_values(instance: Instance) -> list[Value]:
    """Every line a results filing supports, for every period it reports."""
    out: list[Value] = []

    def emit(table: str, period: date, rows: list[Row]) -> None:
        out.extend(
            Value(table, line, period, round(v, 4), m) for line, v, m in rows if v is not None
        )

    quarters = _group(instance, lambda c: c.instant is None and c.months == 3)
    years = _group(instance, lambda c: c.instant is None and c.months == 12)
    instants = _group(instance, lambda c: c.instant is not None)
    bank = any(is_bank(v) for v in (*quarters.values(), *years.values()))
    for period, values in quarters.items():
        emit("quarters", period, _pnl(_Facts(values), bank))
    for period, values in years.items():
        facts = _Facts(values)
        emit("profit_loss", period, _pnl(facts, bank))
        emit("cash_flow", period, _cash_flow(facts))
    for period, values in instants.items():
        facts = _Facts(values)
        if facts.get("Assets", "CapitalAndLiabilities", "EquityAndLiabilities") is None:
            continue
        emit("balance_sheet", period, _balance_sheet(facts, bank))
        emit(INPUTS, period, _inputs(facts))
    return out


def _category(instance: Instance, base: str) -> dict[str, float] | None:
    """One shareholder category's facts, whichever taxonomy named its context.

    Since mid-2025 the contexts are ``<Category>_ContextI``; before that
    ``<Category>I``. Read in real files (research 203).
    """
    for cid in (f"{base}_ContextI", f"{base}I"):
        facts = instance.in_context(cid)
        if facts:
            return facts
    return None


def _shares(instance: Instance, *bases: str) -> float | None:
    for base in bases:
        facts = _category(instance, base)
        if facts is not None and "NumberOfShares" in facts:
            return facts["NumberOfShares"]
    return None


def shareholding_values(instance: Instance) -> list[Value]:
    """Promoter, FII, DII, government and other public holdings, in percent.

    Percentages are computed from share counts, not read: the filed percentage
    is a fraction (0.497) in some years and a percent (71.77) in others, while
    share counts mean the same thing in all three taxonomies. Before the
    September 2022 taxonomy institutions were one block with foreign portfolio
    investors inside it, so DIIs are that block less the FPIs. "Public" is what
    is left after the other four, the way company pages show it.
    """
    public = _shares(instance, "PublicShareholding")
    if public is None:
        return []
    # A company with no promoter (HDFC Bank since the 2023 merger) may file no
    # promoter block at all; that is a holding of zero, not a missing number.
    promoter = _shares(instance, "ShareholdingOfPromoterAndPromoterGroup") or 0.0
    period = next(
        (
            f.context.instant
            for f in instance.facts
            if f.context.id.startswith(("PublicShareholding", "MainI"))
            and f.context.instant is not None
        ),
        None,
    )
    if period is None:
        return []
    other = _shares(instance, "SharesHeldByNonPromoterNonPublicShareholders") or 0.0
    total = _shares(instance, "ShareholdingPattern")
    if total is None and public is not None:
        total = promoter + public + other
    if not total:
        return []
    fii = _shares(instance, "InstitutionsForeign", "InstitutionsForeignPortfolioInvestor")
    dii = _shares(instance, "InstitutionsDomestic")
    if dii is None:
        block = _shares(instance, "Institutions")
        dii = None if block is None else block - (fii or 0.0)
    government = _shares(
        instance, "Governments", "CentralGovernmentOrStateGovernmentSOrPresidentOfIndia"
    )
    if government is None:
        parts = [
            _shares(instance, "CentralGovernmentOrPresidentOfIndia"),
            _shares(instance, "StateGovernmentsOrGovernors"),
        ]
        government = None if all(p is None for p in parts) else sum(p or 0.0 for p in parts)

    def pct(n: float | None) -> float | None:
        return None if n is None else round(n / total * 100, 4)

    shares = {
        "promoters_pct": pct(promoter),
        "fii_pct": pct(fii),
        "dii_pct": pct(dii),
        "government_pct": pct(government),
    }
    out = [
        Value("shareholding", k, period, v, "derived") for k, v in shares.items() if v is not None
    ]
    rest = 100 - sum(v for v in shares.values() if v is not None)
    out.append(Value("shareholding", "public_pct", period, round(rest, 4), "derived"))
    holders = (_category(instance, "ShareholdingPattern") or {}).get("NumberOfShareholders")
    if holders is None:
        counts = [
            (_category(instance, b) or {}).get("NumberOfShareholders")
            for b in ("ShareholdingOfPromoterAndPromoterGroup", "PublicShareholding")
        ]
        holders = None if any(c is None for c in counts) else sum(c or 0.0 for c in counts)
    if holders is not None:
        out.append(Value("shareholding", "shareholders", period, holders, "xbrl"))
    return out
