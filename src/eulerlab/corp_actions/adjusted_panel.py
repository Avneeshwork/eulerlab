"""`make adjusted-panel`: the stored, corrected price series (T-4621, ADR-227).

`price_panel.jsonl` holds what the exchange printed and stays as it is: fills,
costs and the point-in-time rule need raw prices (operator, 2026-12-18). This
writes beside it one table in which every split, bonus, rights issue,
demerger and ETF unit split is already divided out, using every factor known
today (the feed's and the hand-added ones, via `load_price_factor_store`). It is what a chart, an export or a person checking
a stock should read.

**It is adjusted as of today, so it is not for signals.** A price level in
it depends on actions that happened later: a 2018 close is divided by a bonus
that went ex in 2022. A strategy must still adjust per decision date
(`MarketView`); a ratio of two nearby prices is the same either way.

Each row is the panel row with prices divided and volume multiplied by `f`,
the divisor applied, so the raw value is always `price * f`.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable, Iterator, Mapping, Sequence
from datetime import date
from pathlib import Path

from eulerlab.features.panel import PanelRow
from eulerlab.paths import data_path

ADJUSTED_PATH = data_path("derived/price_panel_adjusted.jsonl")


def adjusted_rows(
    rows: Iterable[PanelRow], adjusted_close: Mapping[str, Mapping[date, float]]
) -> Iterator[dict[str, object]]:
    """The stored row for each panel row: prices divided by the divisor that
    `build_adjusted_index` applied to its close (one rule, not two)."""
    for row in rows:
        adj = adjusted_close.get(row.symbol, {}).get(row.day)
        divisor = row.close / adj if adj and row.close > 0 else 1.0
        if abs(divisor - 1.0) < 1e-12:
            divisor = 1.0
        a = row.adjusted(divisor)
        yield {
            "d": row.day.isoformat(),
            "s": row.symbol,
            "isin": row.isin,
            "o": round(a.open, 6),
            "h": round(a.high, 6),
            "l": round(a.low, 6),
            "c": round(a.close, 6),
            "v": round(a.volume, 3),
            "t": row.turnover,
            "f": round(divisor, 10),
        }


def write_jsonl(path: Path, rows: Iterable[dict[str, object]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    n = 0
    with tmp.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
            n += 1
    tmp.replace(path)
    return n


def main(argv: Sequence[str] | None = None) -> int:
    from eulerlab.backtest.vector import build_adjusted_index
    from eulerlab.features.panel import read_panel

    parser = argparse.ArgumentParser(prog="adjusted-panel")
    parser.add_argument("--out", type=Path, default=ADJUSTED_PATH)
    args = parser.parse_args(argv)
    rows = read_panel()
    index = build_adjusted_index(rows)
    n = write_jsonl(args.out, adjusted_rows(rows, index))
    print(f"written: {args.out} ({n:,} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
