"""How dates and times are written for the student: with the day or the month first, and with 24 or
12 hours, as site.dates in the config says. Files, their names and what agents read have ISO dates
and 24 hours whatever it says. assets/shared/dates.js does the same on the pages.

use() makes a compendium folder's setting that of the thread, which each request and each run starts with.
"""

from __future__ import annotations

import datetime as dt
import re
from contextvars import ContextVar
from pathlib import Path

from compendium import config

FORMATS = ("day-month 24-hour", "day-month 12-hour", "month-day 24-hour", "month-day 12-hour")
_format: ContextVar[str] = ContextVar("dates", default=FORMATS[0])


def use(data: Path) -> None:
    _format.set(config.site(data)["dates"])


def current() -> str:
    return _format.get()


def _date(d: dt.date, weekday: str, month: str, year: bool) -> str:
    if current().startswith("month"):
        return (f"{weekday}, " if weekday else "") + f"{month} {d.day}" + (f", {d.year}" if year else "")
    return (f"{weekday} " if weekday else "") + f"{d.day} {month}" + (f" {d.year}" if year else "")


def short(d: dt.date, year: bool = False) -> str:
    """Wed 10 Feb, or Wed, Feb 10."""
    return _date(d, f"{d:%a}", f"{d:%b}", year)


def day(d: dt.date) -> str:
    """10 Feb, or Feb 10."""
    return _date(d, "", f"{d:%b}", False)


def long(d: dt.date, weekday: bool = True, year: bool = False) -> str:
    """Wednesday 10 February, or Wednesday, February 10."""
    return _date(d, f"{d:%A}" if weekday else "", f"{d:%B}", year)


def time(t: str | dt.time) -> str:
    """14:00, or 2:00 PM, of a time as a record has it or of a clock's."""
    t = t if isinstance(t, str) else f"{t:%H:%M}"
    if not current().endswith("12-hour") or not (m := re.fullmatch(r"(\d\d):(\d\d)", t)):
        return t
    return f"{int(m[1]) % 12 or 12}:{m[2]} {'PM' if int(m[1]) > 11 else 'AM'}"


def times(start: str, end: str) -> str:
    """09:00–10:30, or 9:00–10:30 AM."""
    a, b = time(start), time(end)
    return f"{a[:-3] if a[-2:] == b[-2:] and a.endswith('M') else a}–{b}"


def told(data: Path) -> str:
    """What an agent is told of how to write dates to the student."""
    use(data)
    return f"Write dates and times to the student like {short(dt.date(2027, 2, 10))}, {time('14:00')}. Files keep YYYY-MM-DD and 24 hours."


def in_page(html: str) -> str:
    """The page of a document with its date as the setting says."""
    if current() == FORMATS[0]:
        return html
    return re.sub(
        r'(<time datetime="(\d{4}-\d\d-\d\d)">)[^<]*',
        lambda m: m[1] + long(dt.date.fromisoformat(m[2]), year=True),
        html,
    )
