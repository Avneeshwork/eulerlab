"""When each official Indian statistic was first published: the release calendar.

Used only for numbers published *before* our capture began. A number we saw
land ourselves takes the landing time instead (`store.build`).

Every rule here errs late. A knowledge time a day after the real release
costs a backtest one day of the signal; a knowledge time a day before it
manufactures a return out of information nobody had. So a release that falls
on a weekend or an NSE holiday is moved to the next session, a release whose
hour is not certain is put after the close, and a new base series counts as
known only from its launch.

Sources and the uncertain parts are in research 210 and `docs/ASSUMPTIONS.md`
(A-165 to A-168).
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

AFTER_CLOSE = time(17, 30)
"""Releases at 16:00 IST (CPI, IIP) are stamped 17:30: after the close either way,
and late enough that a release delayed by an hour is still behind it."""

WPI_TIME = time(12, 0)
"""WPI is released at noon IST on the 14th (A-165). Inside the session, so an
intraday strategy may use it from 12:00."""

GST_TIME = time(20, 0)
"""GSTN's monthly report, the 1st of the next month (A-174)."""

IIP_FAST_FROM = (2025, 3)
"""From March 2025's data, IIP is released on the 28th of the next month at
16:00 (MoSPI, 17 Apr 2025). Before it, the 12th of the month after next."""

# ASSUMPTION: base launch dates (A-166). A new base is published once, with its
# back data; none of its numbers could be known before that day.
BASE_LAUNCH: dict[tuple[str, str], date] = {
    ("cpi", "2012"): date(2015, 2, 12),
    ("cpi", "2024"): date(2026, 2, 12),
    ("iip", "2011-12"): date(2017, 5, 12),
    ("iip", "2022-23"): date(2026, 6, 1),
    ("wpi", "2011-12"): date(2017, 5, 15),
    ("wpi", "2022-23"): date(2026, 6, 15),
    ("nas", "2011-12"): date(2015, 1, 30),
    ("nas", "2022-23"): date(2026, 2, 27),
}


def _add_months(year: int, month: int, months: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + months
    return index // 12, index % 12 + 1


def next_session(day: date, holidays: frozenset[date] = frozenset()) -> date:
    """`day` itself if it is a weekday and not an NSE holiday, else the next one.

    Government holidays are not the same list as NSE's, so this is a
    weekday-and-exchange rule, which is what a trading reader cares about.
    """
    while day.weekday() >= 5 or day in holidays:
        day += timedelta(days=1)
    return day


def period_end(year: int, month: int) -> datetime:
    """The last moment of a calendar month, IST. A month's number is about this."""
    ny, nm = _add_months(year, month, 1)
    return datetime(ny, nm, 1, tzinfo=IST) - timedelta(microseconds=1)


def release_time(
    dataset: str,
    base: str,
    year: int,
    month: int,
    holidays: frozenset[date] = frozenset(),
) -> datetime:
    """The estimated first publication of one month's number, IST, erring late."""
    if dataset == "cpi":
        ry, rm = _add_months(year, month, 1)
        day, at = date(ry, rm, 12), AFTER_CLOSE
    elif dataset == "wpi":
        ry, rm = _add_months(year, month, 1)
        day, at = date(ry, rm, 14), WPI_TIME
    elif dataset == "iip":
        if (year, month) >= IIP_FAST_FROM:
            ry, rm = _add_months(year, month, 1)
            day = date(ry, rm, 28)
        else:
            ry, rm = _add_months(year, month, 2)
            day = date(ry, rm, 12)
        at = AFTER_CLOSE
    elif dataset == "nas":
        # Quarterly GDP: the last working day of the second month after the
        # quarter at 16:00. Stamped on the last calendar day and moved forward
        # past a weekend, which errs late (A-165).
        ry, rm = _add_months(year, month, 3)
        day, at = date(ry, rm, 1) - timedelta(days=1), AFTER_CLOSE
    elif dataset == "ppac":
        # ASSUMPTION: PPAC posts a month's fuel consumption by the 10th of the
        # next month (October 2026's on 6 November). Erring late (A-170).
        ry, rm = _add_months(year, month, 1)
        day, at = date(ry, rm, 10), AFTER_CLOSE
    elif dataset == "ici":
        # The core-sector index: the 20th of the next month at 17:00 since
        # 2025 (OEA's release calendar; older releases carry their own date,
        # `ingest.oea`). Stamped 17:30 to err late.
        ry, rm = _add_months(year, month, 1)
        day, at = date(ry, rm, 20), AFTER_CLOSE
    elif dataset == "gst":
        # ASSUMPTION: GSTN's report is out by 20:00 on the 1st of the next
        # month, weekend or not (A-174).
        ry, rm = _add_months(year, month, 1)
        return datetime.combine(date(ry, rm, 1), GST_TIME, tzinfo=IST)
    elif dataset == "power":
        # ASSUMPTION: the month's last daily power report is up by 17:30 on the
        # 1st of the next month (A-175); the month total is known then.
        ry, rm = _add_months(year, month, 1)
        return datetime.combine(date(ry, rm, 1), AFTER_CLOSE, tzinfo=IST)
    elif dataset == "rbi":
        # ASSUMPTION: RBI's monthly tables reach MoSPI with the RBI Bulletin,
        # about the 20th of the second month after (A-167). Erring late.
        ry, rm = _add_months(year, month, 2)
        day, at = date(ry, rm, 28), AFTER_CLOSE
    else:
        msg = f"no release rule for dataset {dataset!r}"
        raise ValueError(msg)
    launch = BASE_LAUNCH.get((dataset, base))
    if launch is not None and launch > day:
        day, at = launch, AFTER_CLOSE
    return datetime.combine(next_session(day, holidays), at, tzinfo=IST)
