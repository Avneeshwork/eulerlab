"""India macro signals: named, base-spliced, and read only as of a time.

What a strategy or the stock research agent asks for. Each signal names the
stored series it is made from, newest base first, so `cpi_yoy` is the 2024-base
CPI where a reader at `as_of` already had it and the 2012 base before that.
Nothing here can return a number published after `as_of`: every value comes
from rows whose `knowledge_time` is at or before it (`store`).

Three read shapes:

* `snapshot(as_of)` — every signal's latest period, value, the change on the
  month before and on three months before, and when it became known. What the
  research agent reads.
* `daily(name, days, at=...)` — one value per trading day, the newest period
  known before `at` on that day. What a backtest joins to prices. Default
  09:15 IST: a number released after the close is first usable the next open.
* `history(name, as_of)` — (period, value, known_at) for charts and studies.

Signals stay signals: they condition trades in stocks and index ETFs, never
trade anything themselves (project scope, 2026-11-07).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from eulerlab.india_macro.release import IST
from eulerlab.india_macro.store import DERIVED, all_rows


@dataclass(frozen=True)
class Signal:
    name: str
    sources: tuple[str, ...]
    """Stored series, newest base first. A newer base wins every period it covers."""
    transform: str = "level"
    """`level`: the stored value. `yoy`: % change on the same month a year before,
    from an index, within one base (a ratio across bases is meaningless)."""
    unit: str = "%"
    about: str = ""
    label: str = ""
    """The name a person reads on the dashboard."""
    group: str = "other"
    """Which section of the Economy tab it sits in (`GROUP_LABELS`)."""
    sectors: str = ""
    """Which stocks it is usually read for: context written by hand (A-172),
    none of these links tested here."""
    good: str = ""
    """`up` or `down`: which way is broadly good news for Indian equities;
    empty when it depends."""


GROUP_LABELS: dict[str, str] = {
    "inflation": "Inflation",
    "growth": "Growth",
    "activity": "Activity: core sector, power, GST",
    "money": "Money & rates",
    "external": "External",
    "other": "Other",
}
"""The Economy tab's sections, in order. A signal names its group; a new signal
shows up on the tab with no change to the page."""


SIGNALS: tuple[Signal, ...] = (
    Signal(
        "cpi_yoy",
        ("cpi_2024:combined/cpi_general:yoy", "cpi_2012:combined/general_overall:yoy"),
        about="CPI inflation, all India, combined. RBI's target variable.",
        label="CPI inflation",
        group="inflation",
        sectors="Rate-sensitive: banks, NBFCs, real estate, autos",
        good="down",
    ),
    Signal(
        "cpi_food_yoy",
        (
            "cpi_2024:combined/01_food_and_beverages:yoy",
            "cpi_2012:combined/food_and_beverages_overall:yoy",
        ),
        about="Food and beverages inflation. Drives rural demand and FMCG margins.",
        label="Food inflation",
        group="inflation",
        sectors="Rural demand, FMCG, agri inputs",
        good="down",
    ),
    Signal(
        "cpi_rural_yoy",
        ("cpi_2024:rural/cpi_general:yoy", "cpi_2012:rural/general_overall:yoy"),
        about="Rural CPI inflation.",
        label="Rural CPI",
        group="inflation",
        sectors="Rural demand: two-wheelers, FMCG, tractors",
        good="down",
    ),
    Signal(
        "iip_yoy",
        ("iip_2022:general/general:yoy", "iip_2011:general/general:yoy"),
        about="Industrial production growth.",
        label="Industrial output (IIP)",
        group="growth",
        sectors="Industrials",
        good="up",
    ),
    Signal(
        "iip_manufacturing_yoy",
        ("iip_2022:sectoral/manufacturing:yoy", "iip_2011:sectoral/manufacturing:yoy"),
        about="Manufacturing output growth.",
        label="IIP manufacturing",
        group="growth",
        sectors="Manufacturing",
        good="up",
    ),
    Signal(
        "iip_capital_goods_yoy",
        (
            "iip_2022:use_based_category/capital_goods:yoy",
            "iip_2011:use_based_category/capital_goods:yoy",
        ),
        about="Capital goods output growth: the investment cycle.",
        label="IIP capital goods",
        group="growth",
        sectors="Capital goods, engineering",
        good="up",
    ),
    Signal(
        "iip_consumer_durables_yoy",
        (
            "iip_2022:use_based_category/consumer_durables:yoy",
            "iip_2011:use_based_category/consumer_durables:yoy",
        ),
        about="Consumer durables output growth: discretionary demand.",
        label="IIP consumer durables",
        group="growth",
        sectors="Consumer durables, electronics",
        good="up",
    ),
    Signal(
        "wpi_yoy",
        ("wpi_2022:wholesale_price_index:index", "wpi_2011:wholesale_price_index:index"),
        transform="yoy",
        about="Wholesale inflation, computed from the index.",
        label="WPI inflation",
        group="inflation",
        sectors="Input costs for manufacturers",
        good="down",
    ),
    Signal(
        "wpi_fuel_power_yoy",
        ("wpi_2022:fuel_power:index", "wpi_2011:fuel_power:index"),
        transform="yoy",
        about="Wholesale fuel and power inflation.",
        label="WPI fuel & power",
        group="inflation",
        sectors="Oil marketing, airlines, paints, chemicals",
    ),
    Signal(
        "wpi_manufactured_yoy",
        ("wpi_2022:manufactured_products:index", "wpi_2011:manufactured_products:index"),
        transform="yoy",
        about="Wholesale manufactured-products inflation: producers' pricing power.",
        label="WPI manufactured",
        group="inflation",
        sectors="Pricing power of manufacturers",
    ),
    Signal(
        "gdp_real_yoy",
        ("nas_2022_gdp:gross_domestic_product:real", "nas_2011_gdp:gross_domestic_product:real"),
        transform="yoy",
        about="Real GDP growth, quarterly, on the same quarter a year before.",
        label="Real GDP growth",
        group="growth",
        sectors="Broad market earnings",
        good="up",
    ),
    Signal(
        "gfcf_real_yoy",
        (
            "nas_2022_gfcf:gross_fixed_capital_formation:real",
            "nas_2011_gfcf:gross_fixed_capital_formation:real",
        ),
        transform="yoy",
        about="Real investment growth (gross fixed capital formation): capital goods and cement.",
        label="Investment (GFCF)",
        group="growth",
        sectors="Capital goods, cement, steel, infra",
        good="up",
    ),
    Signal(
        "pfce_real_yoy",
        (
            "nas_2022_pfce:private_final_consumption_expenditure:real",
            "nas_2011_pfce:private_final_consumption_expenditure:real",
        ),
        transform="yoy",
        about="Real private consumption growth: consumer staples and discretionary.",
        label="Private consumption",
        group="growth",
        sectors="Consumer staples and discretionary",
        good="up",
    ),
    Signal(
        "diesel_demand_yoy",
        ("ppac:consumption/hsd:kt",),
        transform="yoy",
        about="Diesel consumption growth: trucking, freight and farm activity.",
        label="Diesel demand",
        group="activity",
        sectors="Logistics, commercial vehicles, OMCs",
        good="up",
    ),
    Signal(
        "petrol_demand_yoy",
        ("ppac:consumption/ms:kt",),
        transform="yoy",
        about="Petrol consumption growth: personal mobility and two-wheeler use.",
        label="Petrol demand",
        group="activity",
        sectors="Two-wheelers, passenger vehicles, OMCs",
        good="up",
    ),
    Signal(
        "core_yoy",
        ("ici_2022:overall:yoy", "ici_2011:overall:yoy", "ici_2004:overall:yoy"),
        about="Eight (from the 2022-23 base nine) core industries' output growth, as OEA printed it. "
        "About 40% of IIP, out a week or more before it.",
        label="Core sector output",
        group="activity",
        sectors="Coal, oil, gas, refiners, fertilizers, steel, cement, power",
        good="up",
    ),
    Signal(
        "core_cement_yoy",
        ("ici_2022:cement:yoy", "ici_2011:cement:yoy", "ici_2004:cement:yoy"),
        about="Cement production growth, from the core-sector release.",
        label="Cement output",
        group="activity",
        sectors="Cement, construction, real estate",
        good="up",
    ),
    Signal(
        "core_steel_yoy",
        ("ici_2022:steel:yoy", "ici_2011:steel:yoy", "ici_2004:steel:yoy"),
        about="Steel production growth, from the core-sector release.",
        label="Steel output",
        group="activity",
        sectors="Metals, capital goods, autos",
        good="up",
    ),
    Signal(
        "core_electricity_yoy",
        ("ici_2022:electricity:yoy", "ici_2011:electricity:yoy", "ici_2004:electricity:yoy"),
        about="Electricity generation growth, from the core-sector release.",
        label="Electricity generation",
        group="activity",
        sectors="Power utilities, coal",
        good="up",
    ),
    Signal(
        "power_demand_yoy",
        ("grid_india:all_india/energy_met_month:mu",),
        transform="yoy",
        about="All-India electricity consumed (energy met) in the month on the same month a year "
        "before, summed from Grid-India's daily reports. Known the day after the month ends.",
        label="Power demand",
        group="activity",
        sectors="Power utilities, coal, industrial activity",
        good="up",
    ),
    Signal(
        "peak_demand_mw",
        ("grid_india:all_india/max_demand_met:mw",),
        unit="MW",
        about="All-India maximum demand met in a day, from Grid-India's daily report (from 2018).",
        label="Peak power demand",
        group="activity",
        sectors="Power utilities, transmission",
    ),
    Signal(
        "gst_gross_yoy",
        ("gst:gross_total:inr_cr",),
        transform="yoy",
        about="Gross GST collections in the month on the same month a year before, from GSTN's "
        "report on the 1st. Rate cuts (September 2025) move it as well as demand.",
        label="GST collections",
        group="activity",
        sectors="Consumption, formal economy",
        good="up",
    ),
    Signal(
        "gst_gross_inr_cr",
        ("gst:gross_total:inr_cr",),
        unit="₹ crore",
        about="Gross GST collections in the month, ₹ crore.",
        label="GST collected",
        group="activity",
        sectors="Consumption, formal economy",
        good="up",
    ),
    Signal(
        "repo_rate",
        ("rbi_rates:policy_repo:pct", "rbi_mpc:policy_repo:pct"),
        about="RBI policy repo rate: each MPC decision, and the home page daily from 2026-11-28.",
        label="Repo rate",
        group="money",
        sectors="Banks, NBFCs, housing finance, real estate",
    ),
    Signal(
        "tbill_91d",
        ("rbi_rates:tbill_91d:pct",),
        about="91-day T-bill cut-off at the last auction (captured daily from 2026-11-28).",
        label="91-day T-bill",
        group="money",
        sectors="Short-term funding costs: NBFCs",
    ),
    Signal(
        "fx_reserves_usd",
        ("rbi_wss:forex/total:usd_mn",),
        unit="US$ mn",
        about="Foreign exchange reserves, weekly, as first printed. Falls when RBI defends the rupee.",
        label="Forex reserves",
        group="external",
        sectors="Rupee stability: importers, IT exporters",
        good="up",
    ),
    Signal(
        "bank_credit_yoy",
        ("rbi_wss:banks/bank_credit:inr_cr",),
        transform="yoy",
        about="Scheduled banks' credit growth, fortnightly, first prints.",
        label="Bank credit growth",
        group="money",
        sectors="Banks and NBFCs: loan growth",
        good="up",
    ),
    Signal(
        "deposit_growth_yoy",
        ("rbi_wss:banks/aggregate_deposits:inr_cr",),
        transform="yoy",
        about="Scheduled banks' deposit growth. Credit running ahead of deposits squeezes bank margins.",
        label="Deposit growth",
        group="money",
        sectors="Banks: funding and margins",
    ),
    Signal(
        "m3_yoy",
        ("rbi_wss:money/m3:inr_cr",),
        transform="yoy",
        about="Broad money growth.",
        label="Money supply (M3)",
        group="money",
        sectors="System liquidity",
    ),
    Signal(
        "rbi_net_usd_purchase",
        ("rbi_usd_sale_purchase:net_purchase_sale_of_foreign_currency_us_millions:value",),
        unit="US$ mn",
        about="RBI's net dollar purchase in the month (positive: buying dollars).",
        label="RBI net dollar buying",
        group="external",
        sectors="Rupee: RBI buying dollars holds it down",
    ),
    Signal(
        "trade_balance",
        ("rbi_foreign_trade_usd:trade_balance:value",),
        unit="US$ mn",
        about="Merchandise trade balance.",
        label="Trade balance",
        group="external",
        sectors="Rupee and current account",
    ),
)
BY_NAME = {s.name: s for s in SIGNALS}


def _aware(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        msg = "as_of must carry a time zone"
        raise ValueError(msg)
    return moment


def _versions(signal: Signal, root: Path) -> list[tuple[datetime, int, str, float]]:
    """(knowledge_time, base rank, period, value), oldest knowledge first."""
    rank = {name: i for i, name in enumerate(signal.sources)}
    out = [
        (
            datetime.fromisoformat(r["knowledge_time"]),
            rank[r["series"]],
            str(r["period"]),
            float(r["value"]),
        )
        for r in all_rows(root)
        if r["series"] in rank
    ]
    out.sort()
    return out


def _add_months(period: str, months: int) -> str:
    year, month = int(period[:4]), int(period[5:7])
    index = year * 12 + month - 1 + months
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


DATE_SLACK_DAYS = 10
"""A dated series (weekly, fortnightly) compares with the observation nearest the
target, at most this many days either side."""


def _back(period: str, months: int, held: Iterable[str]) -> str | None:
    """The period `months` before: a month for `YYYY-MM`; for a dated series the
    observation nearest that date, or else the newest one before it."""
    if len(period) == 7:
        return _add_months(period, -months)
    target = date.fromisoformat(period) - timedelta(days=round(months * 365.25 / 12))
    low = (target - timedelta(days=DATE_SLACK_DAYS)).isoformat()
    high = min(
        target + timedelta(days=DATE_SLACK_DAYS), date.fromisoformat(period) - timedelta(days=1)
    )
    candidates = [p for p in held if low <= p <= high.isoformat()]
    # The nearest to the target: bank fortnights moved from alternate Fridays to
    # the 15th and month end in December 2025, so a year back may be either side.
    if candidates:
        return min(candidates, key=lambda p: abs(date.fromisoformat(p) - target))
    # A rate that changes only at meetings (the repo) has no observation near
    # the target: the one in force then is the newest before it.
    earlier = [p for p in held if p <= target.isoformat()]
    return max(earlier) if earlier else None


class _Known:
    """What a reader held at one moment: per period, the best-ranked base's value."""

    def __init__(self, signal: Signal) -> None:
        self.signal = signal
        self.by_base: dict[int, dict[str, float]] = {}
        self.known_at: dict[tuple[int, str], datetime] = {}

    def learn(self, known: datetime, rank: int, period: str, value: float) -> None:
        self.by_base.setdefault(rank, {})[period] = value
        self.known_at.setdefault((rank, period), known)

    def value(self, period: str) -> tuple[float, datetime] | None:
        for rank in sorted(self.by_base):
            values = self.by_base[rank]
            if period not in values:
                continue
            if self.signal.transform == "yoy":
                earlier = _back(period, 12, values)
                before = values.get(earlier) if earlier else None
                if before is None or before == 0:
                    continue
                return 100.0 * (values[period] / before - 1.0), self.known_at[(rank, period)]
            return values[period], self.known_at[(rank, period)]
        return None

    def periods(self) -> list[str]:
        return sorted({p for values in self.by_base.values() for p in values})

    def newest(self) -> tuple[str, float, datetime] | None:
        for period in reversed(self.periods()):
            got = self.value(period)
            if got is not None:
                return period, got[0], got[1]
        return None


def _known(signal: Signal, as_of: datetime, root: Path) -> _Known:
    held = _Known(signal)
    for known, rank, period, value in _versions(signal, root):
        if known > as_of:
            break
        held.learn(known, rank, period, value)
    return held


def history(name: str, *, as_of: datetime, root: Path = DERIVED) -> list[tuple[str, float, str]]:
    """(period, value, known_at) as a reader at `as_of` saw the signal."""
    held = _known(BY_NAME[name], _aware(as_of), root)
    out = []
    for period in held.periods():
        got = held.value(period)
        if got is not None:
            out.append((period, got[0], got[1].astimezone(IST).isoformat()))
    return out


def snapshot(
    *, as_of: datetime, names: Iterable[str] = (), root: Path = DERIVED
) -> dict[str, dict[str, Any]]:
    """Every signal's newest value at `as_of`, with its 1- and 3-month changes."""
    cutoff = _aware(as_of)
    out: dict[str, dict[str, Any]] = {}
    for signal in SIGNALS:
        if names and signal.name not in names:
            continue
        held = _known(signal, cutoff, root)
        newest = held.newest()
        if newest is None:
            out[signal.name] = {"available": False, "about": signal.about}
            continue
        period, value, known = newest

        def change(
            months: int, period: str = period, value: float = value, held: _Known = held
        ) -> float | None:
            earlier = _back(period, months, held.periods())
            got = held.value(earlier) if earlier else None
            return None if got is None else round(value - got[0], 4)

        out[signal.name] = {
            "available": True,
            "period": period,
            "value": round(value, 4),
            "unit": signal.unit,
            "change_1m": change(1),
            "change_3m": change(3),
            "known_at": known.astimezone(IST).isoformat(),
            "about": signal.about,
        }
    return out


def daily(
    name: str,
    days: Sequence[date],
    *,
    at: time = time(9, 15),
    root: Path = DERIVED,
) -> list[tuple[date, str | None, float | None]]:
    """(day, period, value) for each day: the newest period known before `at` IST.

    `days` must be ascending. One pass over the stored versions, so a decade of
    sessions costs about as much as one read.
    """
    signal = BY_NAME[name]
    versions = _versions(signal, root)
    held = _Known(signal)
    out: list[tuple[date, str | None, float | None]] = []
    index = 0
    previous: date | None = None
    for day in days:
        if previous is not None and day < previous:
            msg = "days must be ascending"
            raise ValueError(msg)
        previous = day
        cutoff = datetime.combine(day, at, tzinfo=IST)
        while index < len(versions) and versions[index][0] <= cutoff:
            held.learn(*versions[index])
            index += 1
        newest = held.newest()
        out.append((day, newest[0], newest[1]) if newest else (day, None, None))
    return out


def describe() -> list[Mapping[str, str]]:
    """The signal list, for the research agent's tool description and the docs."""
    return [
        {"name": s.name, "unit": s.unit, "about": s.about, "sources": ", ".join(s.sources)}
        for s in SIGNALS
    ]


def main(argv: Sequence[str] | None = None) -> int:
    """`make india-macro-signals`: today's snapshot, one line per signal."""
    import argparse

    parser = argparse.ArgumentParser(description="India macro signals as of now (or --as-of)")
    parser.add_argument(
        "--as-of", default="", help="ISO time with zone, e.g. 2024-06-01T09:15:00+05:30"
    )
    parser.add_argument("--root", type=Path, default=DERIVED)
    args = parser.parse_args(argv)
    as_of = datetime.fromisoformat(args.as_of) if args.as_of else datetime.now(IST)
    for name, item in snapshot(as_of=as_of, root=args.root).items():
        if not item["available"]:
            print(f"{name:<28} not held")
            continue
        print(
            f"{name:<28} {item['period']}  {item['value']:>10} {item['unit']:<7}"
            f" 1m {item['change_1m']!s:>8}  3m {item['change_3m']!s:>8}  known {item['known_at'][:16]}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
