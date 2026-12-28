"""The calendar of the terms' classes, exams and deadlines, and its publishing to a secret gist with GitHub's command.

An app knows an entry again by its UID, which is made from what identifies a class or an event in Term.yaml, so
that it stays when anything else about it changes:

- a class: its course, the date it is scheduled on, and which of the course's classes of that day it is;
- an event: its scope, kind and title, and which of those that share them it is, in order of date. One held in
  class has an entry for each course, and one at a time on several days has one for each day.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
import subprocess
import sys
import tempfile
from collections import Counter
from contextlib import AbstractContextManager, nullcontext
from pathlib import Path
from zoneinfo import ZoneInfo

from compendium import config, programs, records, resolve
from compendium.config import CONFIG
from compendium.resolve import Class, Event, Term

GIST_FILE = "university.ics"
CALENDAR_KINDS = ("Exam", "Assessment", "Deadline", "Admin")  # event kinds shown in the calendar
# Reminders for each kind in CALENDAR_KINDS, as days before the event, at time on that day;
# calendar.reminders in the config replaces any of them. Exams have none: their dates are
# known weeks ahead.
REMINDERS = {"time": "09:00", "Exam": [], "Assessment": ["1d"], "Deadline": ["3d", "1d"], "Admin": ["3d", "1d"]}


GH_SECONDS = 30  # the longest a call of GitHub's command may take


class CalendarError(Exception):
    """Why the calendar cannot be made, published or turned off, for whoever asked."""


class GitHubError(CalendarError):
    """What GitHub's command could not do."""


def esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line: str) -> str:
    out = []
    while len(line) > 75:
        out.append(line[:75])
        line = " " + line[75:]
    return "\r\n".join([*out, line])


def utc(d: dt.date, hhmm: str, tz: ZoneInfo) -> str:
    """Local date and time as an iCalendar UTC timestamp."""
    local = dt.datetime.combine(d, dt.time.fromisoformat(hhmm), tz)
    return f"{local.astimezone(dt.UTC):%Y%m%dT%H%M%S}Z"


def numbered(seen: Counter, *key) -> tuple:
    """What identifies an entry that shares key with others: key, and how many had it before."""
    seen[key] += 1
    return *key, seen[key]


def vevent(
    identity: tuple,
    tz: ZoneInfo,
    d: dt.date,
    end_date: dt.date,
    start: str | None,
    end: str | None,
    summary: str,
    location: str | None,
    description: list[str],
    remind: list[int],
    remind_at: str,
    tentative: bool,
) -> list[str]:
    if start:
        when = [f"DTSTART:{utc(d, start, tz)}", f"DTEND:{utc(end_date, end or start, tz)}"]
    else:
        when = [f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{end_date + dt.timedelta(days=1):%Y%m%d}"]
    body = [*when, f"SUMMARY:{esc(summary)}"]
    if location:
        body.append(f"LOCATION:{esc(location)}")
    if description:
        body.append(f"DESCRIPTION:{esc(chr(10).join(description))}")
    body.append(f"STATUS:{'TENTATIVE' if tentative else 'CONFIRMED'}")
    for n in sorted(set(remind), reverse=True):
        body += [
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            f"DESCRIPTION:{esc(summary)}",
            f"TRIGGER;VALUE=DATE-TIME:{utc(d - dt.timedelta(days=n), remind_at, tz)}",
            "END:VALARM",
        ]
    uid = hashlib.sha1("\n".join(map(str, identity)).encode()).hexdigest()[:24]
    return ["BEGIN:VEVENT", f"UID:{uid}@compendium", *body, "END:VEVENT"]


def class_entry(tz: ZoneInfo, term: Term, c: Class, seen: Counter) -> list[str]:
    summary = c.course.name
    desc = [f"Teacher: {c.teacher}"] if c.teacher else []
    if c.moved_from:
        desc.append(f"Moved from {c.moved_from}")
    if c.extra:
        desc.append("Extra class")
    if c.changed:
        desc.append("Time or room changed for this class")
    if c.slot is None:  # an extra class
        identity = numbered(seen, term.number, "Extra class", c.course.code, c.date)
    else:
        day = c.moved_from or c.date
        identity = (
            term.number,
            "Class",
            c.course.code,
            day,
            [s for s in c.course.slots_on(day) if s.on(day)].index(c.slot),
        )
    return vevent(identity, tz, c.date, c.date, c.start, c.end, summary, c.room, desc, [], "", False)


def reminders(cfg: dict) -> dict:
    """The built-in reminders with the config's calendar.reminders applied."""
    return REMINDERS | cfg.get("calendar", {}).get("reminders", {})


def remind_days(e: Event, rem: dict) -> list[int]:
    return e.remind if e.remind is not None else [int(r[:-1]) for r in rem.get(e.kind, [])]


def in_class_entries(tz: ZoneInfo, term: Term, e: Event, rem: dict, seen: Counter) -> list[list[str]]:
    """An in-class assessment: one entry per course in scope, at that course's class unless time or room say otherwise."""
    out = []
    for c in term.classes(e.start, e.start, e.scope):
        if e not in c.assessments:
            continue  # on a day with several classes it is during another
        start, end = resolve.hours(e.time) if e.time else (c.start, c.end)
        summary = f"{e.title}: {c.course.name}" + (" (tentative)" if e.tentative else "")
        out.append(
            vevent(
                (*numbered(seen, term.number, e.kind, c.course.code, e.title), 0),
                tz,
                c.date,
                c.date,
                start,
                end,
                summary,
                e.room or c.room,
                [e.details] if e.details else [],
                remind_days(e, rem),
                rem["time"],
                e.tentative,
            )
        )
    return out


def event_entries(tz: ZoneInfo, term: Term, e: Event, rem: dict, seen: Counter) -> list[list[str]]:
    names = [] if e.scope is None else [term.courses[c].name for c in e.scope]
    summary = e.title + (f": {', '.join(names)}" if names else "") + (" (tentative)" if e.tentative else "")
    remind, details = remind_days(e, rem), [e.details] if e.details else []
    start, end = resolve.hours(e.time)
    identity = numbered(seen, term.number, e.kind, "All" if e.scope is None else " ".join(sorted(e.scope)), e.title)
    out = []
    for n in range((e.end - e.start).days + 1 if start else 1):
        first = e.start + dt.timedelta(days=n)
        last = first if start else e.end
        out.append(
            vevent(
                (*identity, n),
                tz,
                first,
                last,
                start,
                end,
                summary,
                e.room,
                details,
                remind,
                rem["time"],
                e.tentative,
            )
        )
    return out


def calendar_terms(terms: list[Term], today: dt.date) -> list[Term]:
    """The terms in the calendar: the latest two with a first_class and any other under way."""
    dated = [s for s in terms if s.first_class]
    selection = resolve.select(dated, today)
    chosen = {s.dir for s in dated[-2:] + (selection.terms if selection.state == "active" else [])}
    return [s for s in dated if s.dir in chosen]


def without_last_day(data_dir: Path) -> list[Term]:
    """The terms in the calendar that are not over and whose last day of classes is not known, the first to start first."""
    terms, today = resolve.load_all(data_dir)[0], resolve.today_in(data_dir)
    return [s for s in calendar_terms(terms, today) if not s.last_class and not resolve.over(s, terms, today)]


def calendar_text(data_dir: Path) -> str:
    """The calendar as it is published. A term without last_class has its dated events in it and not
    its weekly classes, whose end is unknown. Raises CalendarError for a record with an error."""
    deg, errors = records.read_degree(data_dir)
    cfg, config_errors = config.read(data_dir)
    if deg is None or config_errors:
        raise CalendarError("\n".join(errors + config_errors))
    terms, unread = resolve.load_all(data_dir)
    if unread:
        raise CalendarError("\n".join(f"{path}: {e}" for path, e in unread.items()))
    rem, tz = reminders(cfg), ZoneInfo(deg["timezone"])
    chosen = calendar_terms(terms, resolve.today_in(data_dir))
    entries: list[list[str]] = []
    seen: Counter = Counter()
    for s in chosen:
        term, errors = records.check(s.dir)
        if errors or term is None:
            raise CalendarError("\n".join(errors))
        if term.first_class and term.last_class:
            entries += [class_entry(tz, term, c, seen) for c in term.classes(term.first_class, term.last_class)]
        for e in term.events:
            if e.in_class:
                entries += in_class_entries(tz, term, e, rem, seen)
            elif e.kind in CALENDAR_KINDS:
                entries += event_entries(tz, term, e, rem, seen)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Compendium//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{esc(deg['university_short'])}",
        f"X-WR-TIMEZONE:{deg['timezone']}",
        "REFRESH-INTERVAL;VALUE=DURATION:PT1H",
        "X-PUBLISHED-TTL:PT1H",
    ]
    # Of two entries with one UID, an app takes the one with the later DTSTAMP (RFC 5546, section 2.1.5).
    made = f"DTSTAMP:{dt.datetime.now(dt.UTC):%Y%m%dT%H%M%SZ}"
    for ev in entries:
        lines += [*ev[:2], made, *ev[2:]]
    lines.append("END:VCALENDAR")
    return "".join(fold(line) + "\r\n" for line in lines)


def calendar(data_dir: Path) -> str:
    """The calendar for a command: names on stderr each term whose weekly classes it leaves out, and
    exits on a record with an error."""
    try:
        text = calendar_text(data_dir)
    except CalendarError as e:
        sys.exit(str(e))
    for s in calendar_terms(resolve.load_all(data_dir)[0], resolve.today_in(data_dir)):
        if not s.last_class:
            print(
                f"{s.dir / 'Term.yaml'}: last_class is not set; the calendar leaves this term's weekly classes out until it is",
                file=sys.stderr,
            )
    return text


def gh(*args: str) -> str:
    """What GitHub's command prints; raises GitHubError."""
    try:
        r = subprocess.run(
            [programs.find("gh") or "gh", *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=GH_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except FileNotFoundError:
        raise GitHubError("GitHub's command, gh, is not installed") from None
    except subprocess.TimeoutExpired:
        raise GitHubError("GitHub did not answer in time") from None
    except OSError as e:
        raise GitHubError(f"GitHub's command, gh, did not run: {e}") from None
    if r.returncode:
        raise GitHubError(f"gh {' '.join(args[:2])} failed: {r.stderr.strip() or r.stdout.strip()}")
    return r.stdout


def gh_state() -> str:
    """Whether GitHub's command can be used: "missing", "old", "signed out" or "ready"."""
    if not programs.find("gh"):
        return "missing"
    try:
        gh("auth", "token")
    except GitHubError as e:  # gh has this command since 2.17, and some systems still install an older one
        said = str(e)
        if "not installed" in said or "did not run" in said:
            return "missing"
        return "old" if "unknown command" in said else "signed out"
    return "ready"


def raw_url(gist: str) -> str:
    """The address of the calendar in the gist; raises GitHubError."""
    return f"https://gist.githubusercontent.com/{gh('api', f'gists/{gist}', '-q', '.owner.login').strip()}/{gist}/raw/{GIST_FILE}"


def in_gist(gist: str) -> str:
    """The calendar in the gist, as uploaded; raises GitHubError."""
    return gh("api", f"gists/{gist}", "-q", f'.files["{GIST_FILE}"].content')


def published(gist: str) -> str:
    """The calendar in the gist for a command, which exits when GitHub does not give it."""
    try:
        return in_gist(gist)
    except GitHubError as e:
        sys.exit(str(e))


def same(a: str, b: str) -> bool:
    """Whether two calendars say the same, whenever each was made."""
    a, b = (re.sub(r"^DTSTAMP:.*\n", "", x.replace("\r\n", "\n"), flags=re.M).strip() for x in (a, b))
    return a == b


def calendar_gist(data_dir: Path) -> str | None:
    """The gist the calendar is published to, or None while it is off; raises CalendarError."""
    cfg, errors = config.read(data_dir)
    if errors:
        raise CalendarError("\n".join(errors))
    return cfg.get("calendar", {}).get("gist")


def upload(text: str, *args: str) -> str:
    """Run gh with args and a file that holds the calendar."""
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / GIST_FILE
        f.write_bytes(text.encode())
        return gh(*args, str(f))


def turn_on(data_dir: Path, writing: AbstractContextManager | None = None) -> str:
    """Publish the calendar to a new secret gist and set calendar.gist to it, which is returned. The
    config is written within writing. Raises CalendarError, and leaves no gist behind."""
    if gist := calendar_gist(data_dir):
        raise CalendarError(f"already set up: {raw_url(gist)}")
    url = upload(calendar_text(data_dir), "gist", "create", "--desc", "University calendar").strip().splitlines()[-1]
    gist = url.rstrip("/").rsplit("/", 1)[-1]
    try:
        with writing or nullcontext():
            config.change(data_dir, calendar={"gist": gist})
    except (OSError, ValueError) as e:
        try:
            delete(gist)
        except GitHubError as left:
            raise CalendarError(f"{e}\nThe gist {gist} could not be deleted again: {left}") from None
        raise CalendarError(str(e)) from None
    return gist


def publish(data_dir: Path) -> bool:
    """Upload the calendar when it differs from the published one, and say whether it did. Raises CalendarError."""
    gist = calendar_gist(data_dir)
    if not gist:
        raise CalendarError(f"calendar.gist is not set in {data_dir / CONFIG}; run publish --init first")
    text = calendar_text(data_dir)
    if same(in_gist(gist), text):
        return False
    upload(text, "gist", "edit", gist, "--filename", GIST_FILE)
    return True


def delete(gist: str) -> None:
    """Delete a gist; one that is gone already is no error, but one of another account is. Raises GitHubError."""
    try:
        gh("api", "--method", "DELETE", f"gists/{gist}")
    except GitHubError as e:
        if "HTTP 404" not in str(e):
            raise
        try:
            gh("api", f"gists/{gist}", "-q", ".id")
        except GitHubError as gone:
            if "HTTP 404" in str(gone):
                return
            raise
        raise GitHubError("the calendar belongs to another GitHub account than the one gh is signed in to") from None


def turn_off(data_dir: Path, writing: AbstractContextManager | None = None) -> None:
    """Delete the gist, whose address then stops working, and take calendar.gist out of the config,
    within writing. Raises CalendarError."""
    if gist := calendar_gist(data_dir):
        delete(gist)
        try:
            with writing or nullcontext():
                config.change(data_dir, calendar={"gist": None})
        except (OSError, ValueError) as e:
            raise CalendarError(str(e)) from None


def cmd_publish(data_dir: Path, init: bool) -> None:
    try:
        if init:
            gist = turn_on(data_dir)
            print(f"Created gist {gist} and set calendar.gist to it in {data_dir / CONFIG}")
            print(f"Subscribe to: {raw_url(gist)}")
        else:
            print("calendar published" if publish(data_dir) else "calendar unchanged")
    except CalendarError as e:
        sys.exit(str(e))
