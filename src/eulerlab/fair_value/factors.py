"""Reader for the landed IIMA Indian factor files, and the held India 10-year yield."""

from __future__ import annotations

import csv
import hashlib
import io
from functools import lru_cache
from typing import Any

TREE = "india_factors"
DAILY_SEGMENT = "iima_daily_survivorship_adjusted"
MONTHLY_SEGMENT = "iima_monthly_survivorship_adjusted"


def _latest_path(segment: str) -> str:
    """The newest landed release of one factor file.

    Looked up on every call, so a new release is used without a restart. It
    was cached with the parsed file for the server's lifetime. A screen's
    listing (`stale_ok`): the first company page after a restart waited 1.5 s
    for a live one (2026-10-27). The release used is recorded with every
    valuation (path and SHA-256)."""
    from eulerlab.ingest import landing_reader

    paths = landing_reader.available(TREE, f"{segment}/*/*/*.csv", stale_ok=True)
    if not paths:
        raise FileNotFoundError(f"No IIMA factor file is held under {TREE}/{segment}")
    return max(paths)


def _read_release(relative: str) -> tuple[str, str, list[dict[str, str]]]:
    from eulerlab.ingest import landing_reader

    payload = landing_reader.read(relative)
    rows = list(csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))))
    if not rows or set(rows[0]) != {"Date", "SMB", "HML", "WML", "MF", "RF"}:
        raise ValueError(f"Unexpected IIMA factor schema in {relative}")
    return relative, hashlib.sha256(payload).hexdigest(), rows


FactorRow = tuple[str, float | None, float | None, float | None, float | None, float | None]
"""Date, then MF, SMB, HML, WML and RF as decimals (None where not published)."""


@lru_cache(maxsize=4)
def _cached(relative: str) -> tuple[str, str, tuple[FactorRow, ...]]:
    """One release, parsed. Keyed by path: a landed file never changes."""
    relative, digest, rows = _read_release(relative)
    compact: list[FactorRow] = []
    for row in rows:
        values: list[float | None] = []
        for key in ("MF", "SMB", "HML", "WML", "RF"):
            raw = row.get(key, "").strip()
            try:
                values.append(None if not raw or raw.upper() == "NA" else float(raw) / 100)
            except ValueError:
                values.append(None)
        mf, smb, hml, wml, rf = values
        compact.append((row.get("Date", ""), mf, smb, hml, wml, rf))
    return relative, digest, tuple(compact)


def current_risk_free() -> dict[str, Any] | None:
    """Most recent held India 10-year yield from the platform's macro snapshots."""
    from eulerlab import macro

    readings = macro.series("INDIA 10Y", days=120)
    if not readings:
        return None
    at, percent = readings[-1]
    return {"rate": percent / 100, "as_of": at, "source": "TVC:IN10Y held macro snapshot"}
