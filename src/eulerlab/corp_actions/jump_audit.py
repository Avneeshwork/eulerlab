"""`make adjust-audit`: every large one-day move the factors do not explain
(ADR-228).

NSE's corporate-actions feed misses actions: it has no demerger kind, and ETF
unit splits and consolidations are not in it. A missed action reads as a
crash or a spike in every adjusted series. This lists each such move, after
every known factor (feed and hand-added), so it can be checked against a
published source and, if it was an action, added with that source to
`config/manual_price_factors.jsonl`. Nothing is adjusted here.

NSE's previous close cannot do this job: it is not adjusted for corporate
actions in the bhavcopy (A-179 was wrong; HISTORY 2026-12-18).

Each move gets one bucket in `adjustment_audit.json`:

- ``feed``: the feed has a factor that day, and the move is still large.
- ``feed-near``: the feed has a factor for the instrument within a week, on
  another day (a feed date a day or two off).
- ``gap``: more than `GAP_DAYS` calendar days since the previous row
  (suspension, relisting); a move over a gap is often real.
- ``unexplained``: none of these; the list to check.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from itertools import pairwise
from pathlib import Path

from eulerlab.paths import data_path

AUDIT_PATH = data_path("derived/adjustment_audit.json")
LOW, HIGH = 0.6, 1.67
"""A close ratio outside this, after known factors, is listed. Splits and
bonuses of 3:2 or more, and most demergers, fall outside it."""
NEAR_DAYS = 7
GAP_DAYS = 10


@dataclass(frozen=True, slots=True)
class Bar:
    day: date
    symbol: str
    isin: str
    close: float
    turnover: float = 0.0


@dataclass(frozen=True, slots=True)
class Finding:
    symbol: str
    isin: str
    day: str
    prev_day: str
    prev_close: float
    close: float
    known_factor: float
    move: float
    """close / prev_close * known_factor: what is left unexplained."""
    turnover: float
    bucket: str


def findings(
    histories: Mapping[str, Sequence[Bar]],
    known: Callable[[str, str], float],
    factor_days: Mapping[str, Sequence[date]],
    *,
    low: float = LOW,
    high: float = HIGH,
) -> list[Finding]:
    """Walked by symbol, not by ISIN: an ETF's unit split can change its ISIN
    outright (NIFTYBEES, A-043), and keyed by ISIN the jump would fall between
    two histories and never be seen. Factors are looked up under the symbol's
    latest ISIN, as the readers do."""
    out: list[Finding] = []
    for symbol, bars in histories.items():
        # Readers key a symbol's factors by its latest ISIN (`vector.
        # _build_factor_adjusted_index`), so the audit does the same.
        latest = bars[-1].isin if bars else ""
        for before, bar in pairwise(bars):
            if before.close <= 0 or bar.close <= 0:
                continue
            day = bar.day.isoformat()
            factor = known(latest, day)
            move = bar.close / before.close * factor
            if low <= move <= high:
                continue
            if factor != 1.0:
                bucket = "feed"
            elif any(abs((d - bar.day).days) <= NEAR_DAYS for d in factor_days.get(latest, ())):
                bucket = "feed-near"
            elif (bar.day - before.day).days > GAP_DAYS:
                bucket = "gap"
            else:
                bucket = "unexplained"
            out.append(
                Finding(
                    symbol,
                    bar.isin,
                    day,
                    before.day.isoformat(),
                    before.close,
                    bar.close,
                    factor,
                    round(move, 6),
                    bar.turnover,
                    bucket,
                )
            )
    return out


def summary(found: Iterable[Finding]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for f in found:
        counts[f.bucket] = counts.get(f.bucket, 0) + 1
    return dict(sorted(counts.items()))


def known_factors(paths: Iterable[Path]) -> dict[tuple[str, str], float]:
    """(instrument, ex-date) -> product of the price factors in `paths`."""
    from eulerlab.corp_actions.prices import instrument_key

    out: dict[tuple[str, str], float] = {}
    for path in paths:
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                raw = str(row["isin"])
                key = (instrument_key(raw) or raw, str(row["event_time"])[:10])
                out[key] = out.get(key, 1.0) * float(row["factor"])
    return out


def main(argv: Sequence[str] | None = None) -> int:
    from eulerlab.corp_actions.build_factors import PRICE_FACTORS
    from eulerlab.features.panel import MANUAL_PRICE_FACTORS, by_symbol, read_panel

    parser = argparse.ArgumentParser(prog="adjust-audit")
    parser.add_argument("--audit", type=Path, default=AUDIT_PATH)
    parser.add_argument(
        "--price-factors",
        type=Path,
        default=PRICE_FACTORS,
        help="the feed's price factor file to read (a staged rebuild, say)",
    )
    args = parser.parse_args(argv)

    price = known_factors([args.price_factors, MANUAL_PRICE_FACTORS])
    days: dict[str, list[date]] = {}
    for isin, day in price:
        days.setdefault(isin, []).append(date.fromisoformat(day))
    histories = {
        s: [Bar(r.day, r.symbol, r.isin, r.close, r.turnover) for r in rows]
        for s, rows in by_symbol(read_panel()).items()
    }
    found = findings(histories, lambda isin, day: price.get((isin, day), 1.0), days)
    found.sort(key=lambda f: (f.bucket, -f.turnover))
    args.audit.parent.mkdir(parents=True, exist_ok=True)
    args.audit.write_text(
        json.dumps(
            {"summary": summary(found), "findings": [asdict(f) for f in found]},
            indent=1,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    for bucket, n in summary(found).items():
        print(f"  {bucket:12} {n:,}")
    print(f"written: {args.audit}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
