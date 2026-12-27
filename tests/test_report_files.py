"""One report's files, read several at once, come back in order with their own day."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from eulerlab.ingest import landing_reader
from eulerlab.strategies.studies import nse_reports


def test_files_read_together_keep_their_days(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    days = [date(2024, 1, n) for n in range(1, 21)]
    lines = [
        json.dumps({"segment": "bulk_deals", "path": f"b/{d}.csv", "trade_date": d.isoformat()})
        for d in [*days, days[0]]
    ]
    manifest = tmp_path / "manifest.jsonl"
    manifest.write_text("\n".join(lines), encoding="utf-8")
    monkeypatch.setattr(nse_reports, "MANIFEST", manifest)
    monkeypatch.setattr(landing_reader, "read", lambda path: path.encode())
    found = list(nse_reports.report_files("bulk_deals", days[0], days[-1]))
    assert found == [(d, f"nse_reports/b/{d}.csv") for d in days]
