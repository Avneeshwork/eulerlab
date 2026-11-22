"""`python -m eulerlab.fundamental_live fetch|build|serve` (ADR-220).

* ``fetch``: land NSE listings and XBRL files for the companies (resumable;
  a file already held is never fetched again).
* ``build``: read the landed files into the facts table, fill gaps from the
  Screener snapshots, write the private mismatch report and the served table.
* ``serve``: the read-only API on its own port.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence

from eulerlab.fundamental_live.config import load


def checklist_symbols() -> list[str]:
    """Companies in the Screener snapshots: the list of whom to fetch.

    Only the symbol names are read here, never a value.
    """
    from eulerlab.paths import data_path

    manifest = data_path("landing/fundamentals/manifest.jsonl")
    symbols: dict[str, None] = {}
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if line.strip():
                symbol = json.loads(line).get("symbol")
                if isinstance(symbol, str):
                    symbols[symbol] = None
    return sorted(symbols)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fundamental_live")
    sub = parser.add_subparsers(dest="command", required=True)
    fetch = sub.add_parser("fetch")
    fetch.add_argument("--limit", type=int, default=0)
    fetch.add_argument("--symbols", default="", help="comma-separated, default: the checklist")
    build = sub.add_parser("build")
    build.add_argument("--symbols", default="")
    sub.add_parser("serve")
    args = parser.parse_args(argv)
    config = load()

    if args.command == "fetch":
        from eulerlab.fundamental_live import sources

        symbols = args.symbols.split(",") if args.symbols else checklist_symbols()
        print(f"fundamental_live fetch: {len(symbols)} companies, periods from {config.since}")
        stats = sources.fetch_all(symbols, since=config.since, limit=args.limit)
        print(stats)
        return 0 if stats.failed == 0 else 1

    if args.command == "build":
        from eulerlab.fundamental_live import build as builder

        only = args.symbols.split(",") if args.symbols else None
        summary = builder.run(config, only=only)
        print(json.dumps(summary, indent=2))
        return 0

    import uvicorn

    uvicorn.run(
        "eulerlab.fundamental_live.api:app", host=config.host, port=config.port, log_level="info"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
