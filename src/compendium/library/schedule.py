"""What a term has on its days: its classes and events as entries, which Home lists as
Today and Coming up and a course's page as its dates."""

from __future__ import annotations

import datetime as dt
import html
from dataclasses import dataclass

from compendium import dates, resolve
from compendium.dates import short
from compendium.library.addresses import slug
from compendium.library.courses import Course, Term

esc = html.escape
TENTATIVE = '<span class="uncertain">Tentative</span>'
# The kinds of event listed, in the order of those of one day that have no time.
KINDS = ("Closure", "Exam period", "Exam", "Assessment", "Deadline", "Admin", "Note")
TIMED = ("Exam", "Assessment", "Deadline")  # those that say so when they have no time


def week(rec: resolve.Term, today: dt.date) -> str:
    """Where today falls in the term's teaching weeks."""
    if not rec.first_class:
        return ""
    if today < rec.first_class:
        return f"Classes start {short(rec.first_class)}"
    if rec.last_class and today > rec.last_class:
        return "Classes have ended"
    n = (today - rec.first_class).days // 7 + 1
    total = (rec.last_class - rec.first_class).days // 7 + 1 if rec.last_class else 0
    return f"Week {n}" + (f" of {total}" if total else "")


def meets(term: Term, c: Course, today: dt.date) -> str:
    """When a course meets each week, as on today (within the term): its days by time
    and room, in the order of the term's week."""
    rec = term.record
    if not c.record or not rec:
        return ""
    d = today
    if rec.first_class and d < rec.first_class:
        d = rec.first_class
    if rec.last_class and d > rec.last_class:
        d = rec.last_class
    start = rec.first_class.weekday() if rec.first_class else 0
    groups: dict[tuple, list[int]] = {}
    for s in sorted(c.record.slots_on(d), key=lambda s: ((s.day - start) % 7, s.start)):
        groups.setdefault((s.start, s.end, s.room, s.every), []).append(s.day)
    return "; ".join(
        ", ".join(resolve.DAYS[x] for x in days)
        + f" {dates.times(a, b)}"
        + (f" every {every} weeks" if every > 1 else "")
        + (f" · {room}" if room else "")
        for (a, b, room, every), days in groups.items()
    )


def altered(c: resolve.Class) -> list[str]:
    """What sets a class apart from its weekly slot, in words."""
    if c.moved_from:
        return [f"Moved from {short(c.moved_from)}"]
    if c.extra:
        return ["Extra class"]
    s = c.slot
    if not c.changed or not s:
        return []
    return ["Time changed"] * ((s.start, s.end) != (c.start, c.end)) + ["Room changed"] * (s.room != c.room)


def event_key(e: resolve.Event) -> str:
    """Names an event in the address of its course's page, which then shows it as the next one."""
    return f"{slug(e.title)}-{e.start}"


@dataclass
class Entry:
    """Something on a day: a class, or an event or changed class, which stand out."""

    date: dt.date
    time: str  # when it starts, or ""
    title: str
    href: str
    about: list[str]  # the line under the title, as HTML
    kind: str  # "class", as every week; "changed", a class at another time or place; or its event's kind
    codes: list[str]  # its courses
    # what names it in the address of its course's page: its event's event_key, or a changed class's time
    event: str = ""
    tentative: bool = False
    over: bool = False
    order: int = 0
    details: str = ""

    @property
    def key(self) -> tuple:
        return self.date, self.time, self.order, self.title


def class_entry(term: Term, c: resolve.Class, now: dt.datetime, label: list[str]) -> Entry:
    """A class, under the name of the quiz or test in it, if any."""
    course = term.course(c.course.code)
    href, where, change = course.href if course else "", [esc(c.room)] if c.room else [], altered(c)
    if c.assessments:
        e = c.assessments[0]
        where = [esc(room)] if (room := e.room or c.room) else []
        return Entry(
            c.date,
            resolve.hours(e.time)[0] or c.start or "",
            " and ".join(x.title for x in c.assessments),
            href + "?event=" + event_key(e),
            [esc(c.course.name), ", ".join(["in class", *where]), *map(esc, change), *label],
            e.kind,
            [c.course.code],
            event_key(e),
            tentative=any(x.tentative for x in c.assessments),
            over=c.ended(now),
            details=" ".join(x.details for x in c.assessments if x.details),
        )
    key = f"class-{c.date}" + (f"-{c.start.replace(':', '')}" if c.start else "") if change else ""
    return Entry(
        c.date,
        c.start or "",
        c.course.name,
        href + (f"?event={key}" if key and href else ""),
        [*map(esc, change), *where, *label],
        "changed" if change else "class",
        [c.course.code],
        key,
        over=c.ended(now),
    )


def event_entry(term: Term, e: resolve.Event, now: dt.datetime, label: list[str]) -> Entry:
    today = now.date()
    courses = [c for code in e.scope or () if (c := term.course(code))]
    if e.kind == "Closure":
        about = [
            "No classes" if not e.scope else f"No {esc(', '.join(c.name for c in courses) or ', '.join(e.scope))} class"
        ]
    else:
        about = [", ".join(esc(c.name) for c in courses) or esc(", ".join(e.scope or ())) or "All courses"]
    about += ([esc(e.room)] if e.room else []) + (label if e.scope else [])
    time, _, end = (e.time or "").partition("-")
    if e.end > e.start:
        about.append(f"until {short(e.end)}")
    elif not time and e.kind in TIMED:
        about.append("no time set")
    over = e.end == today and bool(time) and (end or time) <= f"{now:%H:%M}"
    href = f"{courses[0].href}?event={event_key(e)}" if len(courses) == 1 else ""
    return Entry(
        max(e.start, today),
        time,
        e.title,
        href,
        about,
        e.kind,
        e.scope or [],
        event_key(e),
        tentative=e.tentative,
        over=over,
        order=1 + KINDS.index(e.kind),
        details=e.details or "",
    )


def entries(terms: list[Term], now: dt.datetime, days: int = 366) -> list[Entry]:
    """What is on from today for a number of days, in order: each class that takes place, one with
    a quiz in it as the quiz, and each event. A closure that several terms record is one."""
    today, end = now.date(), now.date() + dt.timedelta(days=days)
    out, seen = [], set()
    for term in terms:
        rec, label = term.record, [esc(term.name)] if len(terms) > 1 else []
        if not rec:
            continue
        classes = rec.classes(today, end)
        out += [class_entry(term, c, now, label) for c in classes]
        held = {id(e) for c in classes for e in c.assessments}
        exams = [e for e in rec.events if e.kind == "Exam"]
        for e in rec.events_between(today, end):
            same = (e.start, e.end, e.title, e.kind)
            if (
                e.kind not in KINDS
                or id(e) in held
                or (e.scope is None and same in seen)
                or (e.kind == "Exam period" and any(e.start <= x.start <= e.end for x in exams))
            ):
                continue
            seen.add(same)
            out.append(event_entry(term, e, now, label))
    return sorted(out, key=lambda e: e.key)
