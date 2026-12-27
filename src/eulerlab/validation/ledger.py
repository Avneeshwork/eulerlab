"""A trial log that cannot be quietly edited.

`CLAUDE.md`: *Every strategy configuration evaluated increments the trial
counter in the append-only log. Never bypass it, never reset it.*

Sprint 8 built the append-only part. Append-only is a convention, though, not
a property: the file is plain JSONL on a disk anyone can write to, and the
tempting edit is not adding a fake row — it is **deleting a few real ones**.
Every statistic in this sprint gets more favourable as the trial count falls.
Deflated Sharpe rises. Minimum backtest length shrinks. The multiple-testing
correction weakens. So the one number the whole battery rests on is also the
one with the strongest incentive to shrink, and "we promised not to touch it"
is not a control.

Hash chaining fixes that. Each entry carries the hash of the entry before it,
so altering or removing any row breaks every link after it. That does not make
tampering impossible — anyone can rewrite the whole chain — but it makes it
**detectable and deliberate** rather than quiet, which is the difference
between an accident and a decision. `verify_chain` is what `make validate`
runs before it will report anything.

The genesis hash is a fixed constant rather than a random seed, so the chain
is reproducible from the file alone and two people can independently confirm
it.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from eulerlab.db.stream import parse_time, stream_for
from eulerlab.filecache import FileMemo
from eulerlab.ingest import filelock
from eulerlab.paths import data_path

LEDGER_PATH = data_path("derived/trial_ledger.jsonl")
GENESIS = "0" * 64
"""The chain's anchor. Fixed and public so the whole chain is verifiable from
the file with no external secret."""

EXPLAINED_FORKS: dict[tuple[str, str], str] = dict.fromkeys(
    (
        (
            "6ee438bcccb3338fc1b7d9a997ebd99a580a99643247e36bbb9827d8e79efd8d",
            "aead86aeccf7eee7740654c7289aa843dfa052c45d21cf2384c5c79b00ae7546",
        ),
        (
            "71384908116e6b9296f202611c9a887240d1aac278463df66c286c0913cd35fe",
            "20dca625d663cdfa13d559dbec99110a7999bdf599cef1d5b4184ed0ea379390",
        ),
        (
            "20dca625d663cdfa13d559dbec99110a7999bdf599cef1d5b4184ed0ea379390",
            "10d6bdd2bd89c5bb9f31dffd37e4b766e0aafbb8a6471be73dd164766e1d6316",
        ),
    ),
    "two runs logged at the same moment on 2026-12-24 (ADR-294)",
)
"""Forks accepted by name: (hash of the row before, hash of the row itself).

Two processes each read the last row and then both appended, so two rows name
the same predecessor. No row was lost or changed. Both hashes are pinned, so
the pair stands only while those exact rows sit side by side: removing or
editing either one, or the row between, is still refused. `append` takes a lock
since ADR-294, so this list should never grow; adding to it is a decision for
the operator, not a repair."""


@dataclass(frozen=True)
class LedgerEntry:
    """One evaluated configuration, linked to its predecessor."""

    seq: int
    logged_at: str
    kind: str
    """What was evaluated: 'ic', 'backtest', 'validation'. Kept free-form
    rather than an enum because a new kind of trial must never be *harder* to
    log than to skip."""

    subject: str
    """Feature name, strategy id, or hypothesis id."""

    params: dict[str, object]
    outcome: dict[str, object]
    prev_hash: str
    entry_hash: str
    data_version: str | None = None
    """The research data's content hash when the trial ran (`data_manifest`, #154).
    None on entries logged before 2026-11-16."""

    code: dict[str, object] | None = None
    """The commit and dirty flag that ran the trial (#154). None before 2026-11-16."""

    def payload(self) -> dict[str, object]:
        """Exactly the fields the hash covers.

        The stamps are covered only when present, so entries logged before they
        existed hash as they always did and the chain still verifies (ADR-216).
        """
        out: dict[str, object] = {
            "seq": self.seq,
            "logged_at": self.logged_at,
            "kind": self.kind,
            "subject": self.subject,
            "params": self.params,
            "outcome": self.outcome,
            "prev_hash": self.prev_hash,
        }
        if self.data_version is not None:
            out["data_version"] = self.data_version
        if self.code is not None:
            out["code"] = self.code
        return out


def compute_hash(payload: dict[str, object]) -> str:
    """Hash a payload deterministically.

    `sort_keys` matters: dict ordering must not change the hash, or a chain
    would fail to verify after a harmless refactor and the check would be
    switched off.
    """
    material = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(material.encode()).hexdigest()


KIND = "trial_ledger"
"""The ledger's kind in the database's append-only log (ADR-165)."""


def _lines(path: Path) -> list[str]:
    """The ledger's lines: from Postgres when the database is on (`db/stream.py`),
    else from the file. One place decides, so every reader below agrees."""
    stream = stream_for(path, KIND)
    if stream is not None:
        return stream.read()
    if not path.exists():
        return []
    return path.read_text(encoding="utf-8").splitlines()


def _entry(line: str) -> LedgerEntry:
    row = json.loads(line)
    return LedgerEntry(
        seq=int(row["seq"]),
        logged_at=str(row["logged_at"]),
        kind=str(row["kind"]),
        subject=str(row["subject"]),
        params=dict(row["params"]),
        outcome=dict(row["outcome"]),
        prev_hash=str(row["prev_hash"]),
        entry_hash=str(row["entry_hash"]),
        data_version=row.get("data_version"),
        code=row.get("code"),
    )


def read(path: Path = LEDGER_PATH) -> list[LedgerEntry]:
    return [_entry(line) for line in _lines(path) if line.strip()]


def _read_file(path: Path) -> tuple[LedgerEntry, ...]:
    return tuple(read(path))


_held: FileMemo[tuple[LedgerEntry, ...]] = FileMemo(_read_file, size=8)


def held(path: Path = LEDGER_PATH) -> Sequence[LedgerEntry]:
    """`read`, parsed again only when the file has changed (2026-12-24).

    For screens, which asked for the whole ledger once per strategy row: the
    strategy list took 7 s, and over a minute beside other work. Appending and
    checking the chain use `read`, which never trusts a copy. The
    entries are shared: read them, never change them."""
    return read(path) if stream_for(path, KIND) is not None else _held(path)


def append(
    *,
    kind: str,
    subject: str,
    params: dict[str, object],
    outcome: dict[str, object],
    path: Path = LEDGER_PATH,
) -> LedgerEntry:
    """Add one trial, linked to whatever came before. Returns the new entry.

    Each entry carries the same data and code stamps as an experiment-store row
    (#154, ADR-216), so a trial can be traced to what it ran on.

    There is deliberately no update, no delete, and no way to write a
    `seq` or a `prev_hash` from outside — both are derived from the existing
    chain, so a caller cannot insert a row in the middle even by accident.
    """

    from eulerlab.research import data_manifest

    stamps = data_manifest.stamp()

    def build(last: str | None, seq: int) -> LedgerEntry:
        payload: dict[str, object] = {
            "seq": seq,
            "logged_at": datetime.now(UTC).isoformat(),
            "kind": kind,
            "subject": subject,
            "params": params,
            "outcome": outcome,
            "prev_hash": _entry(last).entry_hash if last else GENESIS,
            **stamps,
        }
        return LedgerEntry(**payload, entry_hash=compute_hash(payload))  # type: ignore[arg-type]

    stream = stream_for(path, KIND)
    if stream is not None:
        # Built under the stream's lock, from the row that really came last,
        # so two processes logging at once cannot fork the chain.
        def line(last: str | None, seq: int) -> tuple[str, datetime]:
            entry = build(last, seq)
            return json.dumps(asdict(entry), sort_keys=True), parse_time(entry.logged_at)

        return _entry(stream.append(line))

    # Read and written under one lock: two runs that both read the same last row
    # forked the chain on 2026-12-24 and stopped every validation (ADR-294).
    with filelock.exclusive(path.stem, what="append", directory=path.parent / ".locks"):
        existing = read(path)
        entry = build(json.dumps(asdict(existing[-1])) if existing else None, len(existing) + 1)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(asdict(entry), sort_keys=True) + "\n")
    return entry


@dataclass(frozen=True)
class ChainStatus:
    intact: bool
    entries: int
    broken_at: int | None
    detail: str


def verify_chain(path: Path = LEDGER_PATH) -> ChainStatus:
    """Walk the chain and report the first break.

    Reports the *first* break rather than counting them, because after one
    broken link every subsequent hash mismatches too — a count would suggest
    widespread corruption when the truth is one edited row.
    """
    entries = read(path)
    if not entries:
        return ChainStatus(True, 0, None, "empty ledger; nothing has been evaluated yet")

    expected_prev = GENESIS
    forks = 0
    for position, entry in enumerate(entries, 1):
        explained = (expected_prev, entry.entry_hash) in EXPLAINED_FORKS
        forks += explained
        if entry.prev_hash != expected_prev and not explained:
            return ChainStatus(
                False,
                len(entries),
                entry.seq,
                f"entry {entry.seq} points at {entry.prev_hash[:12]}... but the previous "
                f"entry hashes to {expected_prev[:12]}... — a row was edited or removed",
            )
        recomputed = compute_hash(entry.payload())
        if recomputed != entry.entry_hash:
            return ChainStatus(
                False,
                len(entries),
                entry.seq,
                f"entry {entry.seq} has been modified: its contents hash to "
                f"{recomputed[:12]}... but it records {entry.entry_hash[:12]}...",
            )
        # A forked row repeats the number of the row it raced; the next one counts on.
        if entry.seq != position - explained:
            return ChainStatus(False, len(entries), None, "sequence numbers are not contiguous")
        expected_prev = entry.entry_hash

    known = f" ({forks} explained forks, ADR-294)" if forks else ""
    return ChainStatus(
        True, len(entries), None, f"{len(entries)} entries, chain intact from genesis{known}"
    )


def count(path: Path = LEDGER_PATH) -> int:
    """How many configurations have ever been evaluated.

    The denominator of every multiple-testing correction in this sprint. It is
    read from the chain rather than tracked separately so it cannot drift from
    the evidence.
    """
    stream = stream_for(path, KIND)
    return stream.count() if stream is not None else len(held(path))


SHARPE_KEY = "sharpe"
"""The canonical place a trial records the Sharpe it realised.

New writers use this. `sharpe_of` also accepts the older
`best_full_sample_sharpe`, because the ledger is append-only and hash-chained:
renaming a key in the eleven entries that already exist would rewrite history
and break every link after it, which is precisely the tampering the chain is
built to expose. Old rows keep their old key forever.
"""

_LEGACY_SHARPE_KEYS = ("best_full_sample_sharpe",)


def sharpe_of(entry: LedgerEntry) -> float | None:
    """The Sharpe this trial realised, or None when it never produced one.

    None is a real answer, not a gap to paper over. An `ic` trial measures rank
    correlation between a feature and forward returns; it has no Sharpe to
    report, and inventing one would be worse than admitting the absence.
    """
    for key in (SHARPE_KEY, *_LEGACY_SHARPE_KEYS):
        value = entry.outcome.get(key)
        if isinstance(value, int | float) and not isinstance(value, bool):
            return float(value)
    return None


MIN_SUBJECTS_FOR_DISPERSION = 5
"""Distinct strategies needed before a dispersion of Sharpes means anything.

A judgement, not a result. A standard deviation exists at two points and is
worthless there; five is the point at which it stops being an artefact of which
two things happened to be measured. Set deliberately so that refusing is the
default — the failure this guards against is quoting a confident sigma computed
from almost nothing, which would scale the entire noise bar.
"""


@dataclass(frozen=True)
class Dispersion:
    """How much the Sharpes of distinct evaluated strategies vary.

    This is sigma_SR in the expected-maximum-Sharpe correction, where it scales
    the whole bar. `usable` is False far more often than people expect, and the
    honest response to that is to say so rather than to return a number anyway.
    """

    observations: int
    """Ledger entries carrying a Sharpe at all."""

    subjects: int
    """Distinct subjects among them. This is the number that matters."""

    sigma: float | None
    usable: bool
    reason: str


def sharpe_dispersion(path: Path = LEDGER_PATH) -> Dispersion:
    """Measure sigma_SR from the ledger, or explain why it cannot be measured.

    **One Sharpe per subject, not one per entry.** H-0001 appears three times
    with Sharpes 1.0088, 1.0088 and 1.2667 — that is one hypothesis measured at
    three stages, not three strategies. Averaging them into a sample of three
    would report the noise of our own re-measurement as if it were the spread
    between different ideas, and it would shrink sigma toward zero, which lowers
    the bar. The flattering direction is exactly the one to distrust.

    The last value per subject wins, being the most complete evaluation.
    """
    entries = held(path)
    scored = [(e.subject, s) for e in entries if (s := sharpe_of(e)) is not None]

    by_subject: dict[str, float] = {}
    for subject, value in scored:
        by_subject[subject] = value

    observations, subjects = len(scored), len(by_subject)
    if subjects < MIN_SUBJECTS_FOR_DISPERSION:
        return Dispersion(
            observations=observations,
            subjects=subjects,
            sigma=None,
            usable=False,
            reason=(
                f"{observations} entr{'y' if observations == 1 else 'ies'} carry a Sharpe, "
                f"covering {subjects} distinct subject{'' if subjects == 1 else 's'}; "
                f"{MIN_SUBJECTS_FOR_DISPERSION} are needed before a dispersion means anything. "
                f"Until then the bar's assumed sigma is an assumption, not a measurement (A-021)"
            ),
        )

    values = list(by_subject.values())
    mean = sum(values) / len(values)
    sigma = (sum((v - mean) ** 2 for v in values) / (len(values) - 1)) ** 0.5
    return Dispersion(
        observations=observations,
        subjects=subjects,
        sigma=sigma,
        usable=True,
        reason=f"measured across {subjects} distinct subjects",
    )


def migrate_from_trials(source: Path, path: Path = LEDGER_PATH) -> int:
    """Fold Sprint 8's unchained `trials.jsonl` into the chain.

    Those trials really happened, so dropping them would understate the count
    in the flattering direction — the exact failure the ledger exists to
    prevent. They are marked `migrated` in their params, because a chain built
    over rows that were never hash-linked can only attest to what it has held
    since, and claiming otherwise would be the same dishonesty one layer up.
    """
    from eulerlab.features import trials

    rows = trials.lines(source)
    if not rows or read(path):
        return 0
    added = 0
    for line in rows:
        row = json.loads(line)
        append(
            kind="ic",
            subject=str(row.get("feature", "unknown")),
            params={
                "horizon_days": row.get("horizon_days"),
                "step_days": row.get("step_days"),
                "panel_start": row.get("panel_start"),
                "panel_end": row.get("panel_end"),
                "migrated": True,
            },
            outcome={
                "n_periods": row.get("n_periods"),
                "mean_ic": row.get("mean_ic"),
                "t_stat": row.get("t_stat"),
            },
            path=path,
        )
        added += 1
    return added
