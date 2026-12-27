"""Fair value by industry (ADR-293): the equations, the inputs' dates, and what a page is told."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from eulerlab.assistant import more_tables
from eulerlab.fair_value import industry, inputs, market, models, study, valuation
from eulerlab.fair_value.inputs import Company, YearFigures
from eulerlab.ingest import nse_reports

DAY = date(2026, 12, 15)


def _months(last: date, count: int, price: float = 100.0) -> tuple[tuple[date, float], ...]:
    out = []
    year, month = last.year, last.month
    for _ in range(count):
        out.append((date(year, month, 15), price))
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return tuple(reversed(out))


def _years(eps: float = 5.0, growth: float = 0.10, book: float = 30.0) -> tuple[YearFigures, ...]:
    return tuple(
        YearFigures(
            date(y, 3, 31), date(y, 6, 29),
            eps * (1 + growth) ** (y - 2026), book * (1 + growth) ** (y - 2026),
            50 * (1 + growth) ** (y - 2026), eps, 30.0,
        )
        for y in range(2016, 2027)
    )  # fmt: skip


def _company(name: str = "Healthcare", **over: Any) -> Company:
    given: dict[str, Any] = {
        "symbol": "ME", "industry": industry.Industry(name, "test"), "price": 100.0,
        "years": _years(), "eps": 5.0, "book": 30.0, "closes": _months(DAY, 72), "size": 1000.0,
    }  # fmt: skip
    return Company(**(given | over))


# --- industry ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "labels", "nse", "expected"),
    [
        ("Tata Consultancy", ["Information Technology", "IT - Software"], "", "Software and IT services"),
        ("KRBL", ["Agricultural Food & other Products", "Other Agricultural Products"], "", "Farm products"),
        ("Bajaj Holdings", ["Financial Services", "Finance", "Investment Company"], "", "Holding companies"),
        ("Axis Bank Ltd.", ["", ""], "Financial Services", "Banks"),
        ("Bajaj Finance Ltd.", [], "Financial Services", "Lenders"),
        ("SBI Life Insurance Company Ltd.", [], "Financial Services", "Insurance"),
        ("Bajaj Holdings & Investment Ltd.", [], "Financial Services", "Holding companies"),
        ("BSE Ltd.", [], "Financial Services", "Capital markets"),
        ("Bharti Airtel Ltd.", [], "Telecommunication", "Telecom"),
        ("Unknown Ltd.", [], "", ""),
    ],
)  # fmt: skip
def test_an_industry_is_found_in_every_source_s_words(
    name: str, labels: list[str], nse: str, expected: str
) -> None:
    assert industry.resolve(name, labels, nse).name == expected


def test_every_industry_has_a_model_and_every_limited_one_says_why() -> None:
    assert set(industry.LABELS.values()) == set(industry.GROUP_OF)
    assert {k for k, g in industry.GROUP_OF.items() if g == "limited"} == set(industry.WHY_LIMITED)
    assert industry.Industry("", "none").group == "limited"


def test_nse_s_list_gives_the_industry_of_each_symbol() -> None:
    payload = b"Company Name,Industry,Symbol,Series,ISIN Code\nAxis Bank Ltd.,Financial Services,AXISBANK,EQ,INE238A01034\n"
    assert nse_reports.industries(payload) == {"AXISBANK": "Financial Services"}
    assert nse_reports.REPORTS["nifty500_list"].snapshot


# --- the equations -------------------------------------------------------------------------


def test_country_risk_is_counted_once_and_beta_is_held_in_range() -> None:
    one = models.cost_of_equity(0.0727, 1.0)
    assert one == pytest.approx(0.0727 - models.DEFAULT_SPREAD + models.INDIA_ERP)
    assert models.cost_of_equity(0.0727, 9.0) == models.cost_of_equity(0.0727, 1.5)


def test_a_lender_that_earns_its_cost_is_worth_its_book() -> None:
    assert models.excess_return(100, 0.12, 0.12, 0.3, 0.12) == pytest.approx(100)
    assert models.excess_return(100, 0.16, 0.16, 0.3, 0.12) > 110
    assert models.excess_return(100, 0.08, 0.08, 0.3, 0.12) < 95


def test_growing_profit_matches_the_perpetuity_when_nothing_changes() -> None:
    # Growth and return already at their long-run rates: next year's payout over (rate - growth).
    g, rate = models.LONG_RUN_GROWTH, 0.12
    expected = 5 * (1 + g) * (1 - g / 0.14) / (rate - g)
    assert models.growing_profit(5, g, 0.14, rate, 12, 0.14) == pytest.approx(expected)


def test_each_kind_of_business_gets_its_own_model() -> None:
    got = {
        name: models.by_industry(_company(name), 0.12)
        for name in ("Healthcare", "Capital goods", "Metals and mining", "Banks", "Insurance")
    }
    assert got["Insurance"] is None
    values = [v for v in got.values() if v is not None]
    assert len({round(v, 2) for v in values}) == 4


def test_a_cyclical_company_is_not_valued_on_a_peak_year() -> None:
    peak = _company("Metals and mining", eps=15.0)
    assert models.base_profit(peak) == pytest.approx(0.5 * 15 + 0.5 * 5)
    assert models.base_profit(_company("Healthcare", eps=15.0)) == 15.0


def test_own_history_is_its_usual_multiple_on_today_s_profit() -> None:
    company = _company()
    usual = sorted(inputs.past_multiples(company, "eps"))
    assert len(usual) >= 3
    assert models.by_own_history(company) == pytest.approx(5 * usual[len(usual) // 2], rel=0.15)
    assert models.by_own_history(_company(closes=_months(DAY, 6))) is None


# --- inputs --------------------------------------------------------------------------------


def test_the_minority_s_share_of_profit_is_taken_out() -> None:
    # Net profit 200, EPS 10 over 10 crore shares: half the profit is not the shareholders'.
    correction = inputs.shares_correction(200, 10, 1000 * 1e7, 100)
    assert correction == pytest.approx(2.0)
    row = {
        "net_profit": 200.0,
        "eps": 10.0,
        "equity_capital": 10.0,
        "reserves": 990.0,
        "sales": 2000.0,
    }
    year = inputs.year_figures([(date(2026, 3, 31), date(2026, 6, 29), row)], correction)[0]
    assert year.book == pytest.approx(100)
    assert year.sales == pytest.approx(200)
    assert inputs.shares_correction(200, 10, None, 100) == 1.0


def _listed(symbol: str, at: int, count: int = 72) -> market.Listed:
    names = ("Healthcare", "Capital goods", "Metals and mining", "Banks")
    years = _years(eps=2 + at % 7, growth=0.04 + 0.01 * (at % 9), book=20 + at % 11)
    price = (2 + at % 7) * (15 + at % 9)
    return market.Listed(
        symbol=symbol, name=symbol, industry=industry.Industry(names[at % 4], "test"), years=years,
        totals={y.fy_end.year: 500.0 + at for y in years},
        closes=tuple((d, price * (1 + 0.01 * ((i * (at + 3)) % 7))) for i, (d, _) in enumerate(_months(DAY, count))),
        turnover={d.isoformat()[:7]: 5e7 for d, _ in _months(DAY, count)},
    )  # fmt: skip


def test_nothing_published_after_the_day_is_used() -> None:
    one = _listed("ME", 1)
    company = market.at(one, date(2026, 6, 20))
    assert company is not None
    assert company.years[-1].fy_end == date(2025, 3, 31)  # March 2026 is public from 29 June
    assert company.closes[-1][0] <= date(2026, 6, 20)
    assert market.at(one, date(2027, 6, 1)) is None  # no price for months: not valued


# --- the market fit and the page -----------------------------------------------------------


@pytest.fixture(scope="module")
def built() -> market.Market:
    return market.build([_listed(f"C{i}", i) for i in range(200)], DAY, 0.07)


def test_the_fit_is_the_same_every_time_and_survives_the_file(
    built: market.Market, tmp_path: Any
) -> None:
    again = market.build([_listed(f"C{i}", i) for i in range(200)], DAY, 0.07)
    assert again.model_copy(update={"built": built.built}) == built
    assert market.load(market.save(built, tmp_path / "m.json")) == built
    assert market.load(tmp_path / "none.json") is None
    assert set(built.fits) == {"profit", "book", "sales"} and len(built.values) == 200


def test_it_is_rebuilt_every_two_weeks_and_a_broken_build_is_not_kept(
    built: market.Market,
) -> None:
    held = built.model_copy(update={"built": "2026-12-01T14:00:00+00:00"})
    assert market.due(None, date(2026, 12, 1))
    assert not market.due(held, date(2026, 12, 14)) and market.due(held, date(2026, 12, 15))
    few = built.model_copy(update={"values": dict(list(built.values.items())[:50])})
    assert market.thinner(few, built) and not market.thinner(built, built)
    assert market.thinner(market.Market(as_of=""), None)
    nightly = Path("Makefile").read_text(encoding="utf-8").split("\ndaily-run:\n", 1)[1]
    assert "fair-value-market DUE=1" in nightly.split("\n\n", 1)[0]


def test_a_page_says_when_the_comparison_is_old(built: market.Market) -> None:
    old = built.model_copy(update={"as_of": "2026-11-01"})
    assert any("1 November 2026" in note for note in _page(old)["warnings"])
    assert not any("last rebuilt" in note for note in _page(built)["warnings"])


def test_the_i_button_opens_the_guide_that_exists() -> None:
    page = Path("web/app/terminal/company/[symbol]/page.tsx").read_text(encoding="utf-8")
    assert "/handbook.html#fair-value-estimate" in page
    assert Path("docs/METRICS/fundamentals/fair-value-estimate.md").exists()


def _page(built: market.Market | None, eps: float = 5.0, **over: Any) -> dict[str, Any]:
    periods = [f"{y}-03-31" for y in range(2016, 2027)]
    grown = [1.1 ** (y - 2026) for y in range(2016, 2027)]

    def table(rows: dict[str, float]) -> dict[str, Any]:
        return {
            "periods": periods,
            "rows": [{"label": k, "values": [v * g for g in grown]} for k, v in rows.items()],
        }

    given: dict[str, Any] = {
        "symbol": "ME", "name": "Me Limited", "fundamentals_as_of": "2026-12-13",
        "fundamentals_path": "fundamentals/ME/2026-12-13.parquet",
        "profile": {
            "price": 100.0, "market_cap": 1000 * 1e7, "book_value": 30.0, "consolidated": True,
            "sector_levels": ["Healthcare", "Pharmaceuticals & Biotechnology"],
        },
        "metrics": {"eps_ttm": eps},
        "tables": {
            "profit-loss": table({"Sales": 500.0, "Net Profit": 10 * eps, "EPS in Rs": eps}),
            "balance-sheet": table({"Equity Capital": 10.0, "Reserves": 290.0}),
        },
        "price": {
            "day": DAY.isoformat(), "close": 100.0,
            "series": [[d.isoformat(), c] for d, c in _months(DAY, 60)],
        },
        "built": built,
    }  # fmt: skip
    return valuation.build(**(given | over))


def test_a_page_gets_three_estimates_their_blend_and_the_range(built: market.Market) -> None:
    got = _page(built)
    held = got["models"]
    assert got["status"] == "available" and set(held) == {"industry_model", "similar", "history"}
    assert got["fair_value_per_share"] == pytest.approx(models.blend(list(held.values())))
    assert got["model_range"] == {"low": min(held.values()), "high": max(held.values())}
    assert got["industry"] == "Healthcare" and got["typical_gap"] == built.typical_gap
    worked = got["assumptions"]
    assert worked["textbook_plus_1pp"] < worked["textbook_value"] < worked["textbook_minus_1pp"]


def test_a_company_that_loses_money_is_only_compared_on_sales(built: market.Market) -> None:
    got = _page(built, eps=-2.0)
    assert set(got["models"]) == {"similar"} and got["similar_on"] == "sales"
    assert got["confidence"] == "low"
    assert got["model_range"]["low"] < got["fair_value_per_share"] < got["model_range"]["high"]
    assert any("almost no profit" in note for note in got["warnings"])


def test_an_insurer_says_what_is_missing(built: market.Market) -> None:
    profile = {
        "price": 100.0,
        "market_cap": 1e10,
        "sector_levels": ["Financial Services", "Insurance"],
    }
    got = _page(built, profile=profile)
    assert "industry_model" not in got["models"]
    assert any("embedded value" in note for note in got["warnings"])


def test_a_bonus_issue_after_the_results_does_not_halve_the_price_against_them(
    built: market.Market,
) -> None:
    before = _page(built)
    price = {
        "day": DAY.isoformat(), "close": 50.0,
        "series": [[d.isoformat(), c / 2] for d, c in _months(DAY, 60)],
    }  # fmt: skip
    after = _page(built, price=price, fundamentals_as_of=DAY.isoformat())
    assert after["fair_value_per_share"] == pytest.approx(
        before["fair_value_per_share"] / 2, rel=0.02
    )


def test_no_market_file_or_no_results_is_said_not_guessed(built: market.Market) -> None:
    assert "make fair-value-market" in _page(None)["reason"]
    got = _page(built, tables={})
    assert got["status"] == "unavailable" and "yearly results" in got["reason"]


def test_the_chat_reads_the_new_model_only(
    built: market.Market, tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(valuation, "SNAPSHOTS", tmp_path)
    monkeypatch.setattr(market, "load", lambda: built)
    valuation.save_snapshot(_page(built))
    old = {"symbol": "OLD", "upside": -0.8, "model_version": "india-common-residual-income-v4.1"}
    valuation.save_snapshot(old)
    rows = {row[0]: row for row in more_tables.fair_values()}
    assert "OLD" not in rows and len(rows) == 201
    assert rows["ME"][8] == "Healthcare" and rows["C0"][3] is not None


def test_the_study_leaves_a_company_out_of_its_own_comparison(built: market.Market) -> None:
    listed = [_listed(f"C{i}", i) for i in range(200)]
    companies = market.universe(listed, DAY)
    fair = study.left_out(companies, built)
    assert set(fair) == {c.symbol for c in companies}
    assert any(fair[c.symbol] != market.value(c, built).fair for c in companies)
    assert study.rank_correlation([1, 2, 3], [10, 20, 30]) == pytest.approx(1)
    assert study.later_return(listed[0], date(2026, 8, 31)) is None
