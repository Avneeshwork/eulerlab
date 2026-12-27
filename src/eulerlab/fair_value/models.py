"""The valuation equations, one per kind of business (ADR-293, research 315).

Every function takes and returns amounts per share. `USUAL_GROWTH` and
`OWN_GROWTH` were first guesses and were replaced by measured rates after one
run of the past-years test in `study.py`, which hardly moved (research 315).
"""

from __future__ import annotations

import math
import statistics

from eulerlab.fair_value.inputs import Company, past_multiples

# ASSUMPTION: A-260 — India's default spread is 1.87% (Damodaran, January 2026). The
# premium below already holds country risk, so it comes off the bond yield (research 315).
DEFAULT_SPREAD = 0.0187
INDIA_ERP = 0.06920182533929162
INDIA_ERP_AS_OF = "2026-07-01"
# ASSUMPTION: A-261 — after the forecast years, profits grow 6% a year in rupees for ever.
LONG_RUN_GROWTH = 0.06
# ASSUMPTION: A-262 — how much of a company's past growth lasts, and what its kind usually manages.
# Measured on 890 companies, years to 2020 and 2021 against the five that followed: 0.1 to 0.3 of
# a company's difference from its kind carried over, and these are the middle sales growth rates
# that followed (research 315).
OWN_GROWTH = 0.3
USUAL_GROWTH = {"growth": 0.10, "industrial": 0.13, "cyclical": 0.11}
FADE_YEARS = {"growth": 15, "industrial": 12, "cyclical": 10}
STEADY_FADE_YEARS = 20
STEADY_ROE, STEADY_SPREAD = 0.20, 0.08
"""A growth company with this return on equity, within this spread over five years, fades slower."""
KEPT_EXCESS = 0.35
"""The part of a lender's or utility's return above its cost that never fades."""
BETA_LIMITS = (0.7, 1.5)
MULTIPLE_DRIFT = (0.7, 1.2)
"""How far a changed growth rate or return may move a company's own past multiple."""


def cost_of_equity(bond_yield: float, beta: float) -> float:
    """Rupee risk-free rate plus beta times India's whole equity premium."""
    return bond_yield - DEFAULT_SPREAD + min(BETA_LIMITS[1], max(BETA_LIMITS[0], beta)) * INDIA_ERP


def excess_return(book: float, now: float, normal: float, payout: float, rate: float) -> float:
    """Book value plus the discounted return earned above its cost, over 15 years and after."""
    years, value, held = 15, book, book
    kept = rate + KEPT_EXCESS * max(normal - rate, -0.05)
    roe = normal
    for year in range(1, years + 1):
        near = now + (normal - now) * min(1.0, year / 3)
        fade = max(0.0, (year - 3) / (years - 3))
        growth = min(0.16, max(0.0, near) * (1 - payout))
        growth += (LONG_RUN_GROWTH - growth) * fade
        roe = near + (kept - near) * fade
        value += (roe - rate) * held / (1 + rate) ** year
        held *= 1 + growth
    return value + (roe - rate) * held / (rate - LONG_RUN_GROWTH) / (1 + rate) ** years


def growing_profit(
    eps: float, growth: float, roe: float, rate: float, years: int, last_return: float
) -> float:
    """Profits that grow for three years, then fade to the long-run rate.

    What is not needed to pay for the growth (growth / return on equity) is paid out.
    """
    value, profit = 0.0, eps
    for year in range(1, years + 1):
        fade = max(0.0, (year - 3) / (years - 3))
        g = growth + (LONG_RUN_GROWTH - growth) * fade
        on_new = roe + (last_return - roe) * fade
        profit *= 1 + g
        value += profit * min(1.0, max(0.0, 1 - g / on_new)) / (1 + rate) ** year
    profit *= 1 + LONG_RUN_GROWTH
    paid = profit * (1 - LONG_RUN_GROWTH / last_return)
    return value + paid / (rate - LONG_RUN_GROWTH) / (1 + rate) ** years


def expected_growth(company: Company) -> float:
    """Past five-year growth of sales (and profit, where it is steady), pulled to the usual rate."""
    keys = ("sales", "eps") if company.group == "growth" else ("sales",)
    held = [
        g for key in keys if (g := company.growth(key, 5) or company.growth(key, 3)) is not None
    ]
    past = min(0.25, max(0.02, statistics.fmean(held))) if held else USUAL_GROWTH[company.group]
    return OWN_GROWTH * past + (1 - OWN_GROWTH) * USUAL_GROWTH[company.group]


def base_profit(company: Company) -> float:
    """The profit a forecast starts from: half mid-cycle for a cyclical business."""
    cycle = company.cycle_eps() if company.group == "cyclical" else None
    return 0.5 * cycle + 0.5 * company.eps if cycle is not None else company.eps


def by_industry(company: Company, rate: float) -> float | None:
    """The industry's own model, or None where it has none or the figures do not support it."""
    roe = company.roe()
    if company.group == "limited" or roe is None or rate <= LONG_RUN_GROWTH + 0.01:
        return None
    if company.group in ("lender", "regulated"):
        if company.book <= 0:
            return None
        top = 0.25 if company.group == "lender" else 0.20
        now = min(top + 0.05, max(-0.10, company.eps / company.book))
        value = excess_return(
            company.book, now, min(top, max(0.0, roe)), min(0.7, company.payout()), rate
        )
        return value if value > 0 else None
    eps = base_profit(company)
    if eps <= 0:
        return None
    normal = min(0.60, max(0.08, roe))
    growth = min(expected_growth(company), 0.9 * normal)
    years, edge = FADE_YEARS[company.group], 0.02
    roes = company.roes()
    steady = len(roes) >= 4 and statistics.pstdev(roes) < STEADY_SPREAD
    if company.group == "growth" and normal > STEADY_ROE and steady:
        years, edge = STEADY_FADE_YEARS, 0.05
    return growing_profit(eps, growth, normal, rate, years, rate + edge)


def _drift(ratio: float) -> float:
    return min(MULTIPLE_DRIFT[1], max(MULTIPLE_DRIFT[0], ratio))


def uses_book(company: Company) -> bool:
    """Whether the market prices this kind of company on book value rather than profit."""
    return company.group in ("lender", "regulated") or company.industry.name == "Property"


def by_own_history(company: Company) -> float | None:
    """The company's own usual multiple, moved for how its growth or return has changed."""
    if uses_book(company):
        held = past_multiples(company, "book")
        if len(held) < 3 or company.book <= 0:
            return None
        roe, now = company.roe(), company.eps / company.book
        drift = _drift(now / roe) if roe and roe > 0 and now > 0 else 1.0
        return statistics.median(held) * drift * company.book
    held = past_multiples(company, "eps")
    eps = base_profit(company)
    if len(held) < 3 or eps <= 0:
        return None
    recent, before = company.growth("sales", 3), company.growth("sales", 3, back=3)
    drift = 1.0
    if company.group != "cyclical" and recent is not None and before is not None:
        drift = _drift(((1 + recent) / (1 + before)) ** 5)
    return min(80.0, statistics.median(held)) * drift * eps


def blend(values: list[float]) -> float:
    """The geometric mean: twice the price and half the price average to the price."""
    return math.exp(statistics.fmean(math.log(v) for v in values))
