"""`make schedule` — install (or remove) the daily ingest, or the gap signal, as a launchd job.

`make daily` has existed for a while and nothing has ever run it. "Data updated
regularly and mirrored to cloud" was a command somebody had to remember to
type, which is not a property of a system — it is a property of a person's
memory, and it fails silently the first busy week.

**launchd, not cron.** On macOS cron is deprecated and, more importantly, a
cron job simply does not fire if the laptop was asleep at the appointed minute.
launchd's `StartCalendarInterval` catches up: if the machine was asleep at
19:30 it runs the job on wake. For a daily data pull that is the difference
between a gap and no gap, and gaps in market history cannot be bought back
later.

**It writes a plist and tells you the command.** Loading it is left to the
operator: installing a background job that runs on their machine daily and
makes network requests is their decision to take deliberately, not a side
effect of running a make target.

**It runs `tools/daily_guard.sh`, not `make daily` directly.** The job failed
at 19:30 every evening for six days and reported to nobody — it wrote stderr to
a log file and the first signal was a human noticing a stale date on screen. A
job that runs unattended and writes only to a file is logged, not monitored, so
the wrapper turns a non-zero exit into a message.

**PATH is set explicitly.** launchd starts with a minimal environment and
`zsh -lc` does not source `.zshrc`, so `uv` was not on PATH and every step died
with "uv: No such file or directory". Relying on shell init files means relying
on a thing that differs between an interactive terminal and an agent.

**Keep the repo out of ~/Documents, ~/Desktop and ~/Downloads.** macOS TCC
denies a launchd agent access to all three, and the failure is obscure: the
shell cannot even `getcwd`, so `make` runs somewhere else and reports "No rule
to make target". That was the original six-day outage.

**The job table lives in `eulerlab.jobs`** (ADR-164): the same fourteen
jobs run on a server through `eulerlab.scheduler`, and this file only writes
them as plists. **Four jobs, originally.** `india-live` runs `make india-live` at 15:31 on weekdays: the
Indian data from one minute after the close, retried until it is in (ADR-079). `fundamentals` runs `make fundamentals-update` on Sunday at
10:00: it left the nightly job on 2026-10-13 because it takes hours. `daily`
runs `make daily` every evening. `gap-signal` runs
`make gap-signal SCHEDULED=1` at 15:20 on weekdays: the Nifty gap strategy's
decision, sent to Telegram ten minutes before the close (T-4047). The catch-up
that suits the daily pull does not suit a message tied to a clock, so that
command itself says nothing when it runs far from 15:20, on a weekend or on an
NSE holiday.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from xml.sax.saxutils import escape

from eulerlab.jobs import JOBS as JOBS
from eulerlab.jobs import Job as Job
from eulerlab.paths import data_path

LOG_DIR = data_path("logs")

LABEL = JOBS["daily"].label
PLIST_PATH = JOBS["daily"].plist_path


def _when(job: Job, hour: int, minute: int) -> str:
    """`StartCalendarInterval`: one entry, or one per weekday."""

    def entry(weekday: int | None, pad: str) -> str:
        day = f"{pad}  <key>Weekday</key><integer>{weekday}</integer>\n" if weekday else ""
        return (
            f"{pad}<dict>\n{day}"
            f"{pad}  <key>Hour</key><integer>{hour}</integer>\n"
            f"{pad}  <key>Minute</key><integer>{minute}</integer>\n"
            f"{pad}</dict>\n"
        )

    if job.hours:
        return (
            "  <array>\n"
            + "".join(
                f"    <dict>\n      <key>Hour</key><integer>{h}</integer>\n"
                f"      <key>Minute</key><integer>{m}</integer>\n    </dict>\n"
                for h in job.hours
                for m in job.minutes or (minute,)
            )
            + "  </array>\n"
        )
    if not job.weekdays:
        return entry(None, "  ")
    return "  <array>\n" + "".join(entry(day, "    ") for day in job.weekdays) + "  </array>\n"


def plist(repo: Path, *, hour: int, minute: int, job: Job = JOBS["daily"]) -> str:
    """The job definition.

    `RunAtLoad` is false on purpose: loading the agent should not immediately
    start a multi-hour backfill.

    `caffeinate -i -s` holds the Mac awake while the job runs. Without it the
    Mac (sleep after 1 minute) ran each evening job in two-second dark wakes,
    and the network dropped mid-run: B2 "could not connect", Groq "could not
    reach", paper books left waiting (HISTORY 2026-11-28). `Nice` keeps it out of the way of interactive
    work, since this runs on the operator's own laptop rather than a server.
    """
    log = repo / LOG_DIR
    home = Path.home()
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>{job.label}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/caffeinate</string>
    <string>-i</string>
    <string>-s</string>
    <string>/bin/zsh</string>
    <string>-lc</string>
    <string>{escape(job.command.format(repo=repo))}</string>
  </array>
  <key>WorkingDirectory</key><string>{repo}</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>{home}/.local/bin:/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
  <key>StartCalendarInterval</key>
{_when(job, hour, minute)}  <key>RunAtLoad</key><false/>
  <key>Nice</key><integer>5</integer>
  <key>StandardOutPath</key><string>{log}/{job.log}.log</string>
  <key>StandardErrorPath</key><string>{log}/{job.log}.err</string>
</dict>
</plist>
"""


def install(repo: Path, *, hour: int, minute: int, job: Job = JOBS["daily"]) -> int:
    (repo / LOG_DIR).mkdir(parents=True, exist_ok=True)
    path = job.plist_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(plist(repo, hour=hour, minute=minute, job=job), encoding="utf-8")

    print(f"wrote {path}")
    print(f"  runs: {job.what}, at {hour:02d}:{minute:02d} local time")
    print(f"  logs: {repo / LOG_DIR}/{job.log}.log")
    print()
    print("It is NOT loaded yet. To start it:")
    print(f"  launchctl load -w {path}")
    print()
    print("To check it is registered, and to stop it:")
    print(f"  launchctl list | grep {job.label}")
    print(f"  launchctl unload -w {path}")
    print()
    print(job.why_then)
    return 0


def uninstall(job: Job = JOBS["daily"]) -> int:
    path = job.plist_path
    if not path.exists():
        print(f"{path} does not exist; nothing to remove")
        return 0
    subprocess.run(
        ["/bin/launchctl", "unload", "-w", str(path)],
        check=False,
        capture_output=True,
    )
    path.unlink()
    print(f"removed {path} and unloaded {job.label}")
    return 0


def status(job: Job = JOBS["daily"]) -> int:
    path = job.plist_path
    print(f"plist: {'present' if path.exists() else 'not installed'} at {path}")
    result = subprocess.run(["/bin/launchctl", "list"], check=False, capture_output=True, text=True)
    rows = [line for line in result.stdout.splitlines() if job.label in line]
    if rows:
        print(f"loaded: yes — {rows[0].strip()}")
        print("  columns are PID, last exit status, label. Exit status 0 is a clean run.")
    else:
        print("loaded: no")
    log = Path(LOG_DIR) / f"{job.log}.log"
    if log.exists():
        size = log.stat().st_size
        print(f"log:    {log} ({size:,} bytes)")
    else:
        print(f"log:    {log} (nothing yet)")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Schedule the daily ingest, the gap signal or the weekly fundamentals."
    )
    parser.add_argument(
        "action", choices=["install", "uninstall", "status"], nargs="?", default="status"
    )
    parser.add_argument("--job", choices=sorted(JOBS), default="daily")
    parser.add_argument("--hour", type=int, default=None)
    parser.add_argument("--minute", type=int, default=None)
    args = parser.parse_args(argv)
    job = JOBS[args.job]
    hour = job.hour if args.hour is None else args.hour
    minute = job.minute if args.minute is None else args.minute

    if sys.platform != "darwin" and args.action == "install":
        print("launchd is macOS only. On Linux use a systemd timer running the same command.")
        return 2

    repo = Path(__file__).resolve().parents[1]
    if args.action == "install":
        return install(repo, hour=hour, minute=minute, job=job)
    if args.action == "uninstall":
        return uninstall(job)
    return status(job)


if __name__ == "__main__":
    raise SystemExit(main())
