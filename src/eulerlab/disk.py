"""Room on the disk: how much is left, and a reserve to close positions with (ADR-255).

No order can be sent on a full disk: each one is written to the journal first
(`oms/journal.py`), and that includes the order that closes a position. So the
trading process keeps a `Reserve`, a file of nothing, and deletes it when the
disk fills. What that frees is enough for the journal lines of a day's exits.
"""

from __future__ import annotations

import contextlib
import errno
import shutil
from pathlib import Path

GB = 1e9
# ASSUMPTION: A-232 — the sizes below are chosen by hand, not measured.
LOW_GB = 5.0
"""Below this `make health` is red: one evening's data run can use as much."""
TRADE_GB = 1.0
"""Below this no live session is armed and no live entry is sent."""
RESERVE_BYTES = 16_000_000


def free_gb(path: Path) -> float:
    """Free space where `path` is, or will be."""
    while not path.exists() and path != path.parent:
        path = path.parent
    return shutil.disk_usage(path).free / GB


def is_full(exc: BaseException) -> bool:
    return isinstance(exc, OSError) and exc.errno in (errno.ENOSPC, errno.EDQUOT)


class Reserve:
    def __init__(self, folder: Path) -> None:
        self.path = folder / "disk.reserve"

    def keep(self) -> None:
        """Put the reserve in place, when there is plenty of room for it."""
        if self.path.exists() or free_gb(self.path) < TRADE_GB:
            return
        with contextlib.suppress(OSError):
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_bytes(bytes(RESERVE_BYTES))

    def release(self) -> None:
        with contextlib.suppress(OSError):
            self.path.unlink(missing_ok=True)
