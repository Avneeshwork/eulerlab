"""Fetch NSE's filing listings and XBRL files into raw landing.

Three NSE listings, each asked one company at a time (research 203):

* ``corporates-financial-results`` (period=Quarterly): every results filing
  from 2005; XBRL links from mid-2018. The March row's file is also the annual.
* ``integrated-filing-results`` (type "Integrated Filing- Financials"): results
  from the December 2024 quarter, when SEBI moved filings to this format.
* ``corporate-share-holdings-master``: shareholding patterns with XBRL links.

Each listing lands once a day per company as received, under
``landing/nse_xbrl/listings/<kind>/<SYMBOL>/<date>.json``. Each XBRL file lands
once, ever, under ``landing/nse_xbrl/files/`` by its own file name: a filing's
URL names one immutable document, so a file already held is never fetched
again. Nothing here edits or deletes a landed file.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

from eulerlab.ingest.fetch import Fetcher, FetchPolicy, Outcome, UrllibTransport
from eulerlab.paths import data_path

IST = ZoneInfo("Asia/Kolkata")
API = "https://www.nseindia.com/api"
Kind = Literal["results", "integrated", "shareholding"]
KINDS: tuple[Kind, ...] = ("results", "integrated", "shareholding")


def landing_root() -> Path:
    return data_path("landing/nse_xbrl")


def listing_url(kind: Kind, symbol: str) -> str:
    s = quote(symbol)
    if kind == "results":
        return f"{API}/corporates-financial-results?index=equities&symbol={s}&period=Quarterly"
    if kind == "integrated":
        return (
            f"{API}/integrated-filing-results?index=equities&symbol={s}"
            "&type=Integrated%20Filing-%20Financials&page=1&size=500"
        )
    return f"{API}/corporate-share-holdings-master?index=equities&symbol={s}"


@dataclass(frozen=True)
class Filing:
    """One row of a listing that points at an XBRL file."""

    kind: Kind
    symbol: str
    isin: str
    name: str
    period_end: date
    basis: Literal["consolidated", "standalone", "none"]
    xbrl_url: str
    filed_at: datetime
    """When NSE disseminated it: the first moment anyone outside could know."""

    @property
    def file_name(self) -> str:
        return Path(urlparse(self.xbrl_url).path).name


def _rows(payload: Any) -> list[Mapping[str, Any]]:
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, Mapping)]
    if isinstance(payload, Mapping):
        data = payload.get("data")
        if isinstance(data, list):
            return [r for r in data if isinstance(r, Mapping)]
    return []


def _day(text: Any) -> date | None:
    try:
        return datetime.strptime(str(text).strip()[:11], "%d-%b-%Y").replace(tzinfo=IST).date()
    except ValueError:
        return None


def _moment(text: Any) -> datetime | None:
    raw = str(text or "").strip()
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%d-%b-%Y"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=IST)
        except ValueError:
            continue
    return None


def _is_file(url: Any) -> bool:
    text = str(url or "").strip()
    return text.lower().endswith(".xml") and text.startswith("https://")


def _basis(text: Any) -> Literal["consolidated", "standalone"]:
    return "consolidated" if str(text).strip().lower() == "consolidated" else "standalone"


def parse_listing(kind: Kind, symbol: str, payload: Any) -> list[Filing]:
    """The rows of one landed listing that carry an XBRL file."""
    out: list[Filing] = []
    for row in _rows(payload):
        if not _is_file(row.get("xbrl")):
            continue
        if kind == "results":
            period, filed = _day(row.get("toDate")), _moment(row.get("broadCastDate"))
            basis: Literal["consolidated", "standalone", "none"] = _basis(row.get("consolidated"))
            name = str(row.get("companyName") or "")
        elif kind == "integrated":
            period, filed = _day(row.get("qe_Date")), _moment(row.get("broadcast_Date"))
            basis = _basis(row.get("consolidated"))
            name = str(row.get("cmName") or "")
        else:
            period, filed = _day(row.get("date")), _moment(row.get("broadcastDate"))
            basis = "none"
            name = str(row.get("name") or "")
        if period is None or filed is None:
            continue
        out.append(
            Filing(
                kind=kind,
                symbol=str(row.get("symbol") or symbol),
                isin=str(row.get("isin") or ""),
                name=name,
                period_end=period,
                basis=basis,
                xbrl_url=str(row["xbrl"]).strip(),
                filed_at=filed,
            )
        )
    return out


def missing_xbrl(
    results_payload: Any, filings: Iterable[Filing], since: date
) -> list[dict[str, str]]:
    """Results filings in the window that NSE lists with no XBRL file.

    These are the only candidates for PDF reading: the old listing names the
    filing but gives no file, and no integrated filing covers that period and
    basis either.
    """
    have = {(f.period_end, f.basis) for f in filings if f.kind != "shareholding"}
    out: list[dict[str, str]] = []
    seen: set[tuple[date, str]] = set()
    for row in _rows(results_payload):
        period = _day(row.get("toDate"))
        basis = _basis(row.get("consolidated"))
        if period is None or period < since or _is_file(row.get("xbrl")):
            continue
        if (period, basis) in have or (period, basis) in seen:
            continue
        seen.add((period, basis))
        out.append(
            {
                "symbol": str(row.get("symbol") or ""),
                "period_end": period.isoformat(),
                "basis": basis,
                "filed": str(row.get("broadCastDate") or ""),
            }
        )
    return out


def choose(filings: Iterable[Filing], since: date) -> list[Filing]:
    """The filings to read for one company: in the window, one basis.

    Consolidated when the company filed any consolidated results in the window,
    standalone otherwise, the way Indian company pages choose. Shareholding has
    no basis and is always kept. Revisions are kept; the build serves the latest.
    """
    rows = [f for f in filings if f.period_end >= since]
    results = [f for f in rows if f.kind != "shareholding"]
    basis = "consolidated" if any(f.basis == "consolidated" for f in results) else "standalone"
    picked = [f for f in rows if f.kind == "shareholding" or f.basis == basis]
    return sorted(set(picked), key=lambda f: (f.kind, f.period_end, f.filed_at, f.file_name))


class Landing:
    """The raw landing tree: listings by day, XBRL files by name.

    The nightly upload copies landing trees to B2 and prunes the local copies
    (it removed the first 4,519 files on 2026-11-22). So "held" means listed in
    this tree's manifest, not present on disk, and reads go through
    `landing_reader`, which fetches a pruned file back from the bucket. Without
    this a re-run would download every pruned file again.
    """

    TREE = "nse_xbrl"

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or landing_root()
        self._held: set[str] | None = None

    def _manifest(self) -> set[str]:
        if self._held is None:
            self._held = set()
            path = self.root / "manifest.jsonl"
            if path.exists():
                for line in path.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        held = json.loads(line).get("path")
                        if isinstance(held, str):
                            self._held.add(held)
        return self._held

    def held(self, path: Path) -> bool:
        return path.exists() or str(path.relative_to(self.root)) in self._manifest()

    def read(self, path: Path) -> bytes:
        if path.exists():
            return path.read_bytes()
        from eulerlab.ingest import landing_reader

        relative = f"{self.TREE}/{path.relative_to(self.root)}"
        return landing_reader.read(relative, cache=False)

    def listing_path(self, kind: Kind, symbol: str, day: str) -> Path:
        return self.root / "listings" / kind / symbol / f"{day}.json"

    def latest_listing(self, kind: Kind, symbol: str) -> Path | None:
        prefix = f"listings/{kind}/{symbol}/"
        names = {p[len(prefix) :] for p in self._manifest() if p.startswith(prefix)}
        folder = self.root / "listings" / kind / symbol
        if folder.exists():
            names.update(p.name for p in folder.glob("*.json"))
        return folder / max(names) if names else None

    def file_path(self, name: str) -> Path:
        return self.root / "files" / name

    def symbols(self) -> list[str]:
        found = {p.split("/")[2] for p in self._manifest() if p.startswith("listings/results/")}
        folder = self.root / "listings" / "results"
        if folder.exists():
            found.update(p.name for p in folder.iterdir())
        return sorted(found)

    def filings(self, symbol: str) -> list[Filing]:
        out: list[Filing] = []
        for kind in KINDS:
            path = self.latest_listing(kind, symbol)
            if path is not None:
                out.extend(parse_listing(kind, symbol, json.loads(self.read(path))))
        return out

    def write_once(self, path: Path, payload: bytes) -> None:
        """Land bytes at a path that does not exist yet. Never overwrites."""
        if self.held(path):
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(payload)
        tmp.replace(path)
        with (self.root / "manifest.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {
                        "path": str(path.relative_to(self.root)),
                        "bytes": len(payload),
                        "knowledge_time": datetime.now(UTC).isoformat(),
                    }
                )
                + "\n"
            )
        self._manifest().add(str(path.relative_to(self.root)))


@dataclass
class FetchStats:
    listings: int = 0
    listings_held: int = 0
    files: int = 0
    files_held: int = 0
    failed: int = 0


class Client:
    """NSE's API and archive behind the project's polite fetcher."""

    def __init__(self, *, api_interval_s: float = 1.5, file_interval_s: float = 0.6) -> None:
        transport = UrllibTransport()
        transport.establish_session()
        self._transport = transport
        self.api = Fetcher(transport, FetchPolicy(min_interval_s=api_interval_s))
        self.files = Fetcher(transport, FetchPolicy(min_interval_s=file_interval_s))

    def refresh_session(self) -> None:
        self._transport.establish_session()


def fetch_company(
    client: Client,
    landing: Landing,
    symbol: str,
    *,
    since: date,
    today: str,
    stats: FetchStats,
) -> None:
    """Land today's three listings for one company, then every XBRL file it needs."""
    for kind in KINDS:
        path = landing.listing_path(kind, symbol, today)
        if landing.held(path):
            stats.listings_held += 1
            continue
        result = client.api.get(listing_url(kind, symbol))
        if result.outcome is Outcome.OK and result.payload is not None:
            try:
                json.loads(result.payload)
            except ValueError:
                # NSE answers an expired session with an HTML page; refresh once.
                client.refresh_session()
                result = client.api.get(listing_url(kind, symbol))
        if result.outcome is not Outcome.OK or result.payload is None:
            stats.failed += 1
            continue
        try:
            json.loads(result.payload)
        except ValueError:
            stats.failed += 1
            continue
        landing.write_once(path, result.payload)
        stats.listings += 1

    for filing in choose(landing.filings(symbol), since):
        target = landing.file_path(filing.file_name)
        if landing.held(target):
            stats.files_held += 1
            continue
        result = client.files.get(filing.xbrl_url)
        if result.outcome is not Outcome.OK or result.payload is None:
            stats.failed += 1
            continue
        landing.write_once(target, result.payload)
        stats.files += 1


def fetch_all(symbols: Sequence[str], *, since: date, limit: int = 0) -> FetchStats:
    landing = Landing()
    client = Client()
    stats = FetchStats()
    today = datetime.now(IST).date().isoformat()
    chosen = list(symbols)[:limit] if limit else list(symbols)
    for index, symbol in enumerate(chosen, start=1):
        fetch_company(client, landing, symbol, since=since, today=today, stats=stats)
        if index % 25 == 0 or index == len(chosen):
            print(
                f"  {index}/{len(chosen)} companies: listings {stats.listings} new / "
                f"{stats.listings_held} held, files {stats.files} new / {stats.files_held} held, "
                f"failed {stats.failed}",
                flush=True,
            )
    return stats
