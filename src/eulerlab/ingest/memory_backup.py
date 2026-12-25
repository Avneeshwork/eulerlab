"""`make agents-backup` / `make agents-restore`: the agents' memory, kept in B2 (ADR-128).

Operator, 2026-11-03: "all things memory should be retained and store in B2".
Since ADR-255 also the order journals, the paper books and the commits that
exist only on this machine. What the agents know lives in four places, none of them in git and, until
now, none of them in the bucket:

    data/agents/              every run's output, the lab's memory of each idea
                              tested, tasks, the hash-chained log, plans
    research/agent_drafts/    the research agent's drafts and each run's record
    research/papers/          the library, which the research agent adds to daily
    data/derived/trials.jsonl the trial ledger every test is logged in first

**The database and the kill-switch logs (T-4562).** With the database on
(ADR-165), the ledger, the trials counter, the agent log and the order
journals are rows, so `backup` first exports them to `db_export/`
(`db/export.py`) and sends that tree; `make db-restore` loads it back into an
empty database. The kill-switch logs stay files on purpose (ADR-166) and are
sent with the folders they are in.

**Compared by content, not size.** The landing-zone mirror compares sizes and
refuses to replace a bucket copy with a smaller file, which is right for raw
data that only grows. Memory files are rewritten (a plan, a task's state) and
can shrink, so here a file is sent when its MD5 differs from the bucket's
ETag (one listing per tree, `S3ObjectStore.list_md5`). Nothing in the bucket is
ever deleted; B2 keeps the earlier version of an overwritten file (A-098).

**Restore never overwrites.** `restore` writes a tree only into a folder that
is missing or empty, so a slip cannot replace today's memory with yesterday's.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from eulerlab.ingest.cloud import MissingCredentials, load_storage_config
from eulerlab.ingest.landing import sha256_of
from eulerlab.paths import data_path

DEFAULT_CONFIG = Path("config/storage.yaml")


@dataclass(frozen=True)
class Tree:
    name: str
    root: Path
    key: str
    """Under the bucket's prefix. The ledger keeps `make sync-derived`'s key."""
    pattern: str = "**/*"


TREES: tuple[Tree, ...] = (
    Tree("agents", data_path("agents"), "memory/agents/"),
    Tree("drafts", Path("research/agent_drafts"), "memory/research/agent_drafts/"),
    Tree("papers", Path("research/papers"), "memory/research/papers/"),
    Tree("ledger", data_path("derived"), "derived/", pattern="trials.jsonl"),
    Tree("database", data_path("db_export"), "memory/database/"),
    # Orders and books (ADR-255): what was traded, on paper and for real.
    Tree("oms", data_path("oms"), "memory/oms/"),
    Tree("books", data_path("deployments"), "memory/deployments/"),
    Tree("live", data_path("live_money"), "memory/live_money/"),
    Tree("chart", data_path("manual"), "memory/manual/"),
    Tree("desk", data_path("desk"), "memory/desk/"),
    Tree("jobs", data_path("jobs"), "memory/jobs/"),
    Tree("commits", data_path("git_backup"), "memory/git/"),
)
STAMP = data_path("backup/last.json")
BUNDLE = data_path("git_backup/unpushed.bundle")
WORK_REF = "refs/backup/work-in-progress"

SKIP_PARTS = frozenset({"worktrees", "__pycache__", ".git"})
"""Folders never sent: the engineering agent's temporary git checkouts, caches."""
SKIP_SUFFIXES = (".lock", ".partial", ".tmp", ".reserve")
SKIP_NAMES = frozenset({"heartbeat.json", "deadman_beat.json", "KILL_SWITCH"})
"""Signs of life, stale at once. The switch itself: a restore must not trip or clear it."""


class Store(Protocol):
    def list_md5(self, prefix: str) -> dict[str, str]: ...
    def put(self, key: str, payload: bytes, sha256: str) -> None: ...
    def get(self, key: str) -> bytes: ...


@dataclass
class Result:
    tree: str
    sent: int = 0
    same: int = 0
    failed: list[str] = field(default_factory=list)


def files(tree: Tree) -> list[Path]:
    """The tree's files worth keeping, sorted."""
    if not tree.root.is_dir():
        return []
    return sorted(
        p
        for p in tree.root.glob(tree.pattern)
        if p.is_file()
        and not SKIP_PARTS & set(p.relative_to(tree.root).parts)
        and not p.name.endswith(SKIP_SUFFIXES)
        and p.name not in SKIP_NAMES
    )


def backup(
    store: Store, prefix: str, trees: Sequence[Tree] = TREES, *, dry_run: bool = False
) -> list[Result]:
    """Send every file whose content differs from the bucket's copy. Deletes nothing."""
    out: list[Result] = []
    for tree in trees:
        result = Result(tree.name)
        remote = store.list_md5(prefix + tree.key)
        for path in files(tree):
            key = f"{prefix}{tree.key}{path.relative_to(tree.root).as_posix()}"
            try:
                payload = path.read_bytes()
                if remote.get(key) == hashlib.md5(payload, usedforsecurity=False).hexdigest():
                    result.same += 1
                    continue
                if not dry_run:
                    store.put(key, payload, sha256_of(payload))
                result.sent += 1
            except Exception as exc:  # one file must not stop the rest
                result.failed.append(f"{path}: {type(exc).__name__}: {str(exc)[:120]}")
        out.append(result)
    return out


def restore(store: Store, prefix: str, trees: Sequence[Tree] = TREES) -> list[Result]:
    """Download each tree into its folder, only when that folder is missing or empty."""
    out: list[Result] = []
    for tree in trees:
        result = Result(tree.name)
        if files(tree):
            result.failed.append(f"{tree.root} is not empty; restore only into an empty folder")
            out.append(result)
            continue
        for key, md5 in sorted(store.list_md5(prefix + tree.key).items()):
            relative = key[len(prefix + tree.key) :]
            target = (tree.root / relative).resolve()
            if not relative or tree.root.resolve() not in target.parents:
                result.failed.append(f"{key}: outside {tree.root}; skipped")
                continue
            payload = store.get(key)
            if hashlib.md5(payload, usedforsecurity=False).hexdigest() != md5:
                result.failed.append(f"{key}: arrived damaged; not written")
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
            result.sent += 1
        out.append(result)
    return out


def bundle_commits(repo: Path = Path(), bundle: Path | None = None) -> str:
    """Put what GitHub does not have in one file for the backup, and say what that was.

    Commits on local branches that no branch of `origin` holds, and tracked files
    changed since the last commit. The bucket is private; the repository is not,
    so these are never pushed. New files git was never told about are left out.
    To get them back: clone from GitHub, then
    `git fetch <file> 'refs/*:refs/restored/*'`.
    """
    bundle = bundle or BUNDLE

    def git(*args: str) -> str:
        done = subprocess.run(
            ["git", *args], cwd=repo, capture_output=True, text=True, check=False, timeout=300
        )
        if done.returncode:
            raise RuntimeError(f"git {args[0]}: {done.stderr.strip()[-200:]}")
        return done.stdout.strip()

    work = git("stash", "create")  # a commit of the changed files; moves nothing
    if work:
        git("update-ref", WORK_REF, work)
    which = ["--branches", *([WORK_REF] if work else []), "--not", "--remotes=origin"]
    count = int(git("rev-list", "--count", *which))
    if not count:
        bundle.unlink(missing_ok=True)
        return "nothing that GitHub lacks"
    bundle.parent.mkdir(parents=True, exist_ok=True)
    tmp = bundle.with_suffix(".tmp")
    git("bundle", "create", "-q", str(tmp.resolve()), *which)
    tmp.replace(bundle)
    return f"{count} commits that GitHub lacks"


def export_database() -> None:
    """With the database on, write its streams to `db_export/` for the backup."""
    from eulerlab import db

    if not db.configured():
        return
    from eulerlab.db.export import export

    streams, changed = export()
    print(f"database: exported {streams} streams, {changed} files changed")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agents-backup", description=__doc__)
    parser.add_argument("--restore", action="store_true", help="download into empty folders")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args(argv)
    from eulerlab.ingest.cloud import S3ObjectStore

    config = load_storage_config(args.config)
    try:
        store = S3ObjectStore(config)
    except MissingCredentials as exc:
        print(f"agents-backup: {exc}")
        return 2
    problems = 0
    if not args.restore:
        export_database()
        try:
            print(f"commits: {bundle_commits()}")
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            problems += 1
            print(f"commits: NOT backed up: {exc}")
    results = (
        restore(store, config.prefix)
        if args.restore
        else backup(store, config.prefix, dry_run=args.dry_run)
    )
    verb = "restored" if args.restore else ("would send" if args.dry_run else "sent")
    for r in results:
        print(f"{r.tree:<7} {verb} {r.sent}, unchanged {r.same}, failed {len(r.failed)}")
        for problem in r.failed[:10]:
            print(f"  {problem}")
    problems += sum(len(r.failed) for r in results)
    if not problems and not args.restore and not args.dry_run:
        STAMP.parent.mkdir(parents=True, exist_ok=True)
        STAMP.write_text(json.dumps({"at": datetime.now(UTC).isoformat(timespec="seconds")}))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
