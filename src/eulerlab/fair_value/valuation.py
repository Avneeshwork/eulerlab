"""One company's fair value for its page, the chat and the stored record (ADR-292).

Three estimates, each from a different kind of evidence, and their blend:

- the model for its industry (`models.by_industry`), read against how far that
  industry's model usually sits from the price (`market.norms`);
- what the market pays for companies with the same figures (`market.by_similar`);
- the company's own usual multiple (`models.by_own_history`).

The range runs from the lowest estimate to the highest. It shows how far the
methods disagree; it is not a probability.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import UTC, date, datetime
from typing import Any

from eulerlab.fair_value import industry, inputs, market, models
from eulerlab.fundamentals import annual
from eulerlab.paths import data_path

MODEL_VERSION = "india-industry-blend-v5"
STALE_DAYS = 21
"""Half a period past the two-weekly rebuild: it has failed for a week."""
SNAPSHOTS = data_path("derived/fair_value")
WIDE = 2.5
SPLIT_LIKE = (0.77, 1.3)


def _number(value: Any) -> float | None:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed == parsed and abs(parsed) != float("inf") else None


def _years(tables: Mapping[str, Any]) -> list[tuple[date, date, dict[str, float]]]:
    """The page's annual tables as (year end, public from, values in Rs crore)."""
    by: dict[date, dict[str, float]] = {}
    for (section, label), key in annual.FIELDS.items():
        table = tables.get(section) or {}
        for row in table.get("rows", []):
            if row.get("label") != label:
                continue
            for period, raw in zip(table.get("periods", []), row.get("values", []), strict=False):
                value = _number(raw)
                try:
                    day = date.fromisoformat(str(period))
                except ValueError:
                    continue
                if value is not None:
                    by.setdefault(day, {})[key] = value
    return [(day, annual.known_from(day), v) for day, v in sorted(by.items()) if "net_profit" in v]


def _closes(price: Mapping[str, Any]) -> tuple[tuple[date, float], ...]:
    return tuple(
        (date.fromisoformat(str(day)), float(close))
        for day, close in price.get("series") or []
        if close and float(close) > 0
    )


def _split_since(
    closes: tuple[tuple[date, float], ...], as_of: str, page_price: float | None
) -> float:
    """The share-unit change since the figures were fetched: 0.5 after a one-for-one bonus."""
    before = [c for d, c in closes if d.isoformat() <= as_of]
    if not before or not page_price:
        return 1.0
    ratio = before[-1] / page_price
    return 1.0 if SPLIT_LIKE[0] <= ratio <= SPLIT_LIKE[1] else ratio


def _company(
    symbol: str,
    name: str,
    as_of: str,
    profile: Mapping[str, Any],
    metrics: Mapping[str, Any],
    tables: Mapping[str, Any],
    price: Mapping[str, Any],
    built: market.Market | None,
) -> tuple[inputs.Company | None, str, list[str]]:
    """The company's figures, or None and the reason."""
    notes: list[str] = []
    closes = _closes(price)
    latest = _number(price.get("close")) or _number(profile.get("price"))
    if latest is None or latest <= 0:
        return None, "No price is held for this company.", notes
    rows = [r for r in _years(tables) if r[1].isoformat() <= (str(price.get("day") or "9999"))]
    last = rows[-1][2] if rows else {}
    years = inputs.year_figures(
        rows,
        inputs.shares_correction(
            last.get("net_profit"), last.get("eps"),
            _number(profile.get("market_cap")), _number(profile.get("price")),
        ),
    )  # fmt: skip
    if not years:
        return None, "No yearly results with earnings per share are held.", notes
    unit = _split_since(closes, as_of, _number(profile.get("price")))
    eps = _number(metrics.get("eps_ttm"))
    if eps is None:
        eps = years[-1].eps
        notes.append("The last four quarters are not all held, so the last full year is used.")
    book = _number(profile.get("book_value"))
    if book is None or not 0.4 < (book / years[-1].book if years[-1].book > 0 else 0) < 2.5:
        book = years[-1].book
    if unit != 1.0:
        notes.append(
            "Earnings and book value were restated for a split or bonus since the results."
        )
        years = tuple(
            inputs.YearFigures(
                y.fy_end, y.known_from, y.eps * unit, y.book * unit,
                None if y.sales is None else y.sales * unit,
                None if y.cash is None else y.cash * unit, y.payout,
            )
            for y in years
        )  # fmt: skip
        eps, book = eps * unit, book * unit
    known = built.industries.get(symbol) if built else None
    found = (
        industry.Industry(*known)
        if known and known[0]
        else industry.resolve(name, [str(v) for v in profile.get("sector_levels") or []])
    )
    size = last.get("sales") or last.get("equity_capital", 0.0) + last.get("reserves", 0.0)
    company = inputs.Company(
        symbol=symbol,
        industry=found,
        price=latest,
        years=years,
        eps=eps,
        book=book,
        closes=closes,
        beta=built.betas.get(symbol, 1.0) if built else 1.0,
        size=size,
    )
    return company, "", notes


def _unavailable(reason: str, base: dict[str, Any], notes: list[str]) -> dict[str, Any]:
    return {
        **base,
        "status": "unavailable",
        "reason": reason,
        "confidence": "low",
        "warnings": notes,
    }


def build(
    *,
    symbol: str,
    name: str,
    fundamentals_as_of: str,
    fundamentals_path: str,
    profile: Mapping[str, Any],
    metrics: Mapping[str, Any],
    tables: Mapping[str, Any],
    price: Mapping[str, Any],
    built: market.Market | None,
) -> dict[str, Any]:
    """The fair value of one company, with every number a reader needs to check it."""
    base: dict[str, Any] = {
        "model_version": MODEL_VERSION,
        "symbol": symbol,
        "fundamentals_as_of": fundamentals_as_of,
        "fundamentals_path": fundamentals_path,
        "price_as_of": str(price.get("day") or ""),
        "market_as_of": built.as_of if built else "",
    }
    if built is None:
        return _unavailable("The market comparison has not been built yet: run `make fair-value-market`.", base, [])  # fmt: skip
    company, reason, notes = _company(
        symbol, name, fundamentals_as_of, profile, metrics, tables, price, built
    )
    if company is None:
        return _unavailable(reason, base, notes)
    got = market.value(company, built)
    group = company.group
    base |= {
        "current_price": company.price,
        "industry": company.industry.name,
        "industry_source": company.industry.source,
        "sector_model": group,
        "valuation_method": industry.GROUP_WORDS[group],
    }
    if got.fair is None or got.span is None:
        return _unavailable("The results held do not support an estimate.", base, notes)
    if company.barely_earns():
        notes.append(
            "It made a loss or almost no profit, so it is only compared with similar companies."
        )
    elif got.industry_model is None and group != "limited":
        notes.append("The results held do not support the industry's own model.")
    if group == "limited":
        notes.append(
            industry.WHY_LIMITED.get(company.industry.name, "No source names its industry.")
        )
    if got.history is None and not company.barely_earns():
        notes.append("Fewer than three years of its own prices and profits are held.")
    if group == "cyclical":
        notes.append(
            "Half the profit used is at the usual margin of the years held, not this year's."
        )
    if profile.get("consolidated") is False:
        notes.append("Only the company's own results are held, without its subsidiaries.")
    if got.span[1] / got.span[0] > WIDE:
        notes.append("The estimates disagree widely. Read the range, not the single figure.")
    made = date.fromisoformat(built.as_of)
    if (company.closes[-1][0] - made).days > STALE_DAYS:
        notes.append(
            f"The market comparison was last rebuilt on prices of {made.day} {made:%B %Y}. "
            "It should be rebuilt every two weeks."
        )
    up, down = (
        models.by_industry(company, got.rate + step) if got.textbook is not None else None
        for step in (0.01, -0.01)
    )
    return {
        **base,
        "status": "available",
        "reason": "",
        "fair_value_per_share": got.fair,
        "upside": got.fair / company.price - 1,
        "typical_gap": built.typical_gap,
        "confidence": got.confidence,
        "confidence_reason": (
            "Three estimates within a factor of two of each other."
            if got.confidence == "medium"
            else "Fewer than three estimates, or they are far apart."
        ),
        "models": got.held,
        "model_range": {"low": got.span[0], "high": got.span[1]},
        "similar_on": got.kind,
        "cost_of_equity": {
            "rate": got.rate,
            "bond_yield": built.bond_yield,
            "default_spread": models.DEFAULT_SPREAD,
            "premium": models.INDIA_ERP,
            "premium_as_of": models.INDIA_ERP_AS_OF,
            "beta": min(models.BETA_LIMITS[1], max(models.BETA_LIMITS[0], company.beta)),
        },
        "assumptions": {
            "eps": company.eps,
            "profit_used": models.base_profit(company),
            "book_value": company.book,
            "return_on_equity": company.roe(),
            "growth": models.expected_growth(company) if group in models.USUAL_GROWTH else None,
            "textbook_value": got.textbook,
            "textbook_plus_1pp": up,
            "textbook_minus_1pp": down,
            "usual_gap": built.norms.get(company.industry.name, built.norms.get("")),
        },
        "warnings": notes,
    }


def save_snapshot(result: dict[str, Any]) -> str:
    """Persist each distinct input/output combination as an immutable JSON run."""
    encoded = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
    run_id = hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:16]
    target = SNAPSHOTS / str(result["symbol"]) / f"{run_id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        payload = {**result, "run_id": run_id, "stored_at": datetime.now(UTC).isoformat()}
        temporary = target.with_suffix(".partial")
        temporary.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
        temporary.replace(target)
        target.chmod(0o444)
    return run_id
