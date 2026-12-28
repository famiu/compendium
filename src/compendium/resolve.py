"""Answer questions about a term from its Term.yaml.

Usage: compendium term COMMAND TERM_DIR [options]

Commands:
  classes [--course CODE ...] [--from DATE] [--to DATE]
      every class in the range (default: first class to today) with its time,
      room and status: transcript, admin only, not transcribed (its notes are
      filed), no notes, no new material, missed (the user was not there and
      nobody's notes are filed, so what it covered is unknown), no notes filed
      (over) or upcoming (not over yet). A
      missed class with another status is marked missed after it. Someone else's
      notes are marked with whose they are. Notes are filed by date, so on a day with several
      classes of a course they count for each of them.
  schedule [DATE]
      each course's teacher and weekly slots in effect on DATE (default: today)
  events [--course CODE ...] [--from DATE] [--to DATE]
      events overlapping the range (default: from today on), notes included

A term without first_class has no classes; classes and schedule say so.

Today is the date in the time zone of Degree.yaml, two folders above
TERM_DIR, or in the system's time zone when that file is not there.

Term.yaml is described in the skill's references/term.schema.json. Term and
course folders are named by folders in .compendium/config.yaml, two folders above
TERM_DIR (references/config.schema.json). These commands assume both files
are valid (compendium term check) and never write anything.
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import pickle
import re
import sys
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

from compendium import folders, loaders

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]  # index = date.weekday()
NO_NOTES = ("No notes", "No new material")  # the class ran; no notes are expected
ASSESSED = ("Exam period", "Exam", "Assessment", "Deadline")  # event kinds that keep a term going after last_class
NO_CLASSES = "no classes recorded (no first_class)"
ORIGINALS, TRANSCRIBED = "Class Notes/Originals", "Class Notes/Transcribed"  # in a course's folder
SLOT = re.compile(
    r"(Sun|Mon|Tue|Wed|Thu|Fri|Sat) (\d{2}:\d{2})-(\d{2}:\d{2})"
    r"(?: every (\d+) weeks from (\d{4}-\d{2}-\d{2}))?(?: @ (\S.*))?"
)


# ---- class notes ----------------------------------------------------------------


def note_date(name: str) -> dt.date | None:
    """The date of the class whose notes a file holds, by its name: <YYYY-MM-DD>[_<whose>].<ext>;
    None for notes named by what they are about, <topic>[_<whose>].<ext>."""
    m = re.match(r"(\d{4}-\d{2}-\d{2})(?=[_.]|$)", name)
    try:
        return date(m[1]) if m else None
    except ValueError:
        return None


def note_topic(name: str) -> str:
    """What the notes in a file named by topic are about, or "" for one named by date."""
    return "" if note_date(name) else Path(name).stem.partition("_")[0]


def note_writer(name: str) -> str:
    """Whose notes a file holds: "" for the user's own, else a name, or External without one."""
    return Path(name).stem.partition("_")[2].replace("_", " ")


def note_files(course: Path, kind: str) -> list[Path]:
    """The files of a course's class notes: kind ORIGINALS, the files the notes were handed
    in as, or TRANSCRIBED, their transcripts. A transcript has the name of its originals."""
    folder = course / kind
    if not folder.is_dir():
        return []
    return sorted(
        f
        for f in folder.iterdir()
        if f.is_file()
        and not f.name.startswith(".")
        and f.stem
        and (f.suffix == ".md" if kind == TRANSCRIBED else f.suffix)
    )


def main_file(files: list[Path]) -> Path:
    """Of files holding the same notes, the one to show: the PDF, else the first."""
    return next((f for f in files if f.suffix.lower() == ".pdf"), files[0])


class Loader(loaders.Unique, yaml.SafeLoader):
    """Reads every plain value as a string, except true and false."""


Loader.yaml_implicit_resolvers = {}
Loader.add_implicit_resolver("tag:yaml.org,2002:bool", re.compile(r"^(?:true|false)$"), list("tf"))


@lru_cache(maxsize=256)
def parsed(raw: bytes, name: str) -> bytes:
    """The data of a YAML file that holds raw, pickled; an error in it names the file."""
    stream = io.BytesIO(raw)
    stream.name = name
    return pickle.dumps(yaml.load(stream, Loader=Loader))


def read(path: Path) -> dict:
    """A record as it is now. What a file holds is parsed once, and each call gives a copy of its own."""
    return pickle.loads(parsed(path.read_bytes(), str(path)))


def loads(text: str) -> Any:
    """What a record that holds text reads as."""
    return yaml.load(text, Loader=Loader)


def hours(time: str | None) -> tuple[str | None, str | None]:
    """When a time of the record, such as 09:00-10:30, 09:00 or none, starts and ends."""
    start, _, end = (time or "").partition("-")
    return start or None, end or None


def date(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def now_in(data: Path) -> dt.datetime:
    """Now in the time zone of the compendium folder's `Degree.yaml`, or in the system's time
    zone when that file is not there."""
    path = data / "Degree.yaml"
    if not path.is_file():
        return dt.datetime.now()
    return dt.datetime.now(ZoneInfo(read(path)["timezone"]))


def today_in(data: Path) -> dt.date:
    return now_in(data).date()


def local_now(term_dir: Path) -> dt.datetime:
    """Now for a term folder, two levels below its compendium folder (now_in)."""
    return now_in(term_dir.parent.parent)


@dataclass
class Slot:
    day: int
    start: str
    end: str
    room: str | None  # None while it is not known
    every: int = 1  # weeks from one class to the next
    since: dt.date | None = None  # the first class, when every is more than 1

    def on(self, d: dt.date) -> bool:
        """Whether the slot has a class on d."""
        if d.weekday() != self.day:
            return False
        return self.since is None or (d >= self.since and (d - self.since).days % (7 * self.every) == 0)

    def __str__(self) -> str:
        weeks = f" every {self.every} weeks from {self.since}" if self.since else ""
        return f"{DAYS[self.day]} {self.start}-{self.end}{weeks}" + (f" @ {self.room}" if self.room else "")


def slot(s: str) -> Slot:
    m = SLOT.fullmatch(s)
    if not m:
        raise ValueError(f"bad slot {s!r}, expected e.g. 'Mon 09:40-11:10 @ 3102'")
    return Slot(DAYS.index(m[1]), m[2], m[3], m[6], int(m[4] or 1), date(m[5]) if m[5] else None)


@dataclass
class Course:
    """A course the user takes."""

    code: str
    name: str
    group: str | None  # courses with the same group are studied together
    folder: str  # from folders.course in the config
    teacher: str | None
    slots: list[Slot]  # none for a course without weekly classes
    grade: str | None = None
    section: str | None = None
    changes: list[tuple[dt.date, str, Any]] = field(default_factory=list)
    added: dt.date | None = None
    dropped: dt.date | None = None

    def active(self, d: dt.date) -> bool:
        return (self.added is None or d >= self.added) and (self.dropped is None or d <= self.dropped)

    def slots_on(self, d: dt.date) -> list[Slot]:
        """The weekly schedule in effect on d, by day and time."""
        slots = self.slots
        for when, kind, value in self.changes:
            if when > d:
                break
            if kind == "Slots":
                slots = value
            elif kind == "Slot":
                slots = [s for s in slots if s.day != value.day] + [value]
        return sorted(slots, key=lambda s: (s.day, s.start))

    def teacher_on(self, d: dt.date) -> str | None:
        teacher = self.teacher
        for when, kind, value in self.changes:
            if when <= d and kind == "Teacher":
                teacher = value
        return teacher


@dataclass
class Event:
    start: dt.date
    end: dt.date
    scope: list[str] | None  # None = All
    kind: str
    title: str
    time: str | None = None
    room: str | None = None
    in_class: bool = False
    tentative: bool = False
    remind: list[int] | None = None  # days before; None = the kind's default
    details: str | None = None

    def covers(self, code: str, d: dt.date) -> bool:
        return self.start <= d <= self.end and (self.scope is None or code in self.scope)


@dataclass
class Exception_:
    date: dt.date
    course: str
    kind: str
    at: str | None = None  # when the class starts, on a date with several of the course
    to: dt.date | None = None
    time: str | None = None
    room: str | None = None


@dataclass
class Class:
    course: Course
    date: dt.date
    start: str | None  # None for an extra class with no time
    end: str | None
    room: str | None
    teacher: str | None
    slot: Slot | None = None  # the weekly slot it is of; None for an extra class
    moved_from: dt.date | None = None
    changed: bool = False
    extra: bool = False
    exception: Exception_ | None = None  # No notes, No new material or Admin only
    missed: bool = False  # the user was not there; someone else's notes may still be filed
    assessments: list[Event] = field(default_factory=list)

    @property
    def notes_expected(self) -> bool:
        return not (self.missed or (self.exception and self.exception.kind in NO_NOTES))

    def is_at(self, at: str | None) -> bool:
        """Whether an exception that gives the time at (or none) may mean this class: the time
        it starts, or was to start."""
        return at is None or at in (self.start, self.slot and self.slot.start)

    def during(self, time: str | None) -> bool:
        """Whether a time is in the class."""
        begins = hours(time)[0]
        return bool(begins and self.start and self.end) and self.start <= begins < self.end

    def ended(self, now: dt.datetime) -> bool:
        """Whether the class is over. One of today with no time counts as over."""
        return (self.date, self.end or "00:00") <= (now.date(), f"{now:%H:%M}")


@dataclass
class Term:
    dir: Path
    name: str
    number: int
    first_class: dt.date | None  # None when the term's classes are not recorded
    last_class: dt.date | None
    courses: dict[str, Course]
    events: list[Event]
    exceptions: list[Exception_]
    notes: dict[tuple[str, str], list[Path]] = field(default_factory=dict)  # read once: by course and kind (note_files)

    def closed(self, code: str, d: dt.date) -> bool:
        return any(e.kind in ("Closure", "Exam period") and e.covers(code, d) for e in self.events)

    def events_between(self, start: dt.date, end: dt.date, codes: list[str] | None = None) -> list[Event]:
        """Events overlapping start to end (inclusive) whose scope is All or includes one of codes (any, without codes)."""
        return [
            e
            for e in self.events
            if e.end >= start and e.start <= end and (not codes or e.scope is None or set(e.scope) & set(codes))
        ]

    def classes(self, start: dt.date, end: dt.date, codes: list[str] | None = None) -> list[Class]:
        """Every class from start to end (inclusive), in date and time order."""
        if self.first_class is None:
            return []
        if self.last_class:
            end = min(end, self.last_class)
        start = max(start, self.first_class)
        out: list[Class] = []
        for p in self.courses.values():
            if codes and p.code not in codes:
                continue
            excs = [x for x in self.exceptions if x.course == p.code]

            def exception(d: dt.date, kind: str, s: Slot, excs=excs) -> Exception_ | None:
                return next((x for x in excs if (x.date, x.kind) == (d, kind) and x.at in (None, s.start)), None)

            d = start
            while d <= end:
                for s in p.slots_on(d) if p.active(d) and not self.closed(p.code, d) else ():
                    if not s.on(d) or exception(d, "Cancelled", s) or exception(d, "Moved", s):
                        continue
                    c = Class(p, d, s.start, s.end, s.room, p.teacher_on(d), s)
                    ch = exception(d, "Changed", s)
                    if ch:
                        if ch.time:
                            c.start, c.end = hours(ch.time)
                        c.room = ch.room or c.room
                        c.changed = True
                    out.append(c)
                d += dt.timedelta(days=1)
            for x in excs:
                if x.kind == "Moved" and x.to and start <= x.to <= end and p.active(x.to):
                    s = next((s for s in p.slots_on(x.date) if s.on(x.date) and x.at in (None, s.start)), None)
                    a, b = (s.start, s.end) if s and not x.time else hours(x.time)
                    out.append(
                        Class(
                            p, x.to, a, b, x.room or (s.room if s else None), p.teacher_on(x.to), s, moved_from=x.date
                        )
                    )
                elif x.kind == "Extra" and start <= x.date <= end:
                    a, b = hours(x.time)
                    out.append(Class(p, x.date, a, b, x.room, p.teacher_on(x.date), extra=True))
        several = {k for k, n in Counter((c.course.code, c.date) for c in out).items() if n > 1}
        for c in out:
            of = [x for x in self.exceptions if (x.course, x.date) == (c.course.code, c.date) and c.is_at(x.at)]
            c.exception = next((x for kind in ("Admin only", *NO_NOTES) for x in of if x.kind == kind), None)
            c.missed = any(x.kind == "Missed" for x in of)
            c.assessments = [
                e
                for e in self.events
                if e.in_class
                and e.covers(c.course.code, c.date)
                and ((c.course.code, c.date) not in several or c.during(e.time))
            ]
        return sorted(out, key=lambda c: (c.date, c.start or "", c.course.code))

    def admin_only(self, p: Course) -> set[dt.date]:
        """The days whose notes have nothing to transcribe."""
        return {x.date for x in self.exceptions if x.course == p.code and x.kind == "Admin only"}

    def files(self, p: Course, kind: str) -> list[Path]:
        """A course's class notes (note_files)."""
        if (p.code, kind) not in self.notes:
            self.notes[p.code, kind] = note_files(self.dir / p.folder, kind)
        return self.notes[p.code, kind]

    def filed(self, p: Course, kind: str = ORIGINALS) -> dict[dt.date, list[Path]]:
        """The files of a course's class notes that are named by date, by their date."""
        out: dict[dt.date, list[Path]] = {}
        for f in self.files(p, kind):
            if d := note_date(f.name):
                out.setdefault(d, []).append(f)
        return out

    def status(self, c: Class, now: dt.datetime) -> str:
        if c.exception and c.exception.kind in NO_NOTES:
            return c.exception.kind.lower()
        if c.date in self.filed(c.course, TRANSCRIBED):
            return "transcript"
        if c.exception and c.exception.kind == "Admin only":
            return "admin only"
        if c.date in self.filed(c.course):
            return "not transcribed"
        if c.missed:
            return "missed"
        return "upcoming" if not c.ended(now) else "no notes filed"

    def without_notes(self, now: dt.datetime, until: dt.date, codes: list[str] | None = None) -> list[Class]:
        """The classes that are over and nobody's notes are filed of, but for those marked as having
        none to come."""
        if self.first_class is None:
            return []
        return [
            c
            for c in self.classes(self.first_class, until, codes)
            if c.ended(now) and self.status(c, now) in ("no notes filed", "missed")
        ]

    def writers(self, c: Class) -> list[str]:
        """Whose notes of the class are filed, by the names of its transcripts, or of its
        originals while it has none. Empty when they are all the user's own."""
        files = self.filed(c.course, TRANSCRIBED).get(c.date) or self.filed(c.course).get(c.date, [])
        names = list(dict.fromkeys(note_writer(f.name) for f in files))
        return [{"": "the user", "External": "someone else"}.get(n, n) for n in names] if any(names) else []


def load(term_dir: Path, raw: dict | None = None, whole: bool = False) -> Term:
    """The term in a folder, from its Term.yaml, or from raw when that is already read. What is recorded
    of a course after the day it was dropped is left out, unless whole."""
    if raw is None:
        raw = read(term_dir / "Term.yaml")
    template = folders.folder_templates(term_dir.parent.parent)["course"]
    courses: dict[str, Course] = {}
    for c in raw["courses"]:
        courses[c["code"]] = Course(
            c["code"],
            c["name"],
            c.get("group"),
            folders.course_folder(template, c),
            c.get("teacher"),
            [slot(x) for x in c.get("slots", [])],
            c.get("grade"),
            None if c.get("section") is None else str(c["section"]),
        )
    for c in raw.get("changes", []):
        p = courses.get(c["course"])
        if not p:  # records.entry_errors reports it
            continue
        when = date(c["date"])
        kind = c["kind"]
        if kind == "Added":
            p.added = when
        elif kind == "Dropped":
            p.dropped = when
        else:
            value = {
                "Slots": lambda c: [slot(x) for x in c["slots"]],
                "Slot": lambda c: slot(c["slot"]),
                "Teacher": lambda c: c["teacher"],
            }[kind](c)
            p.changes.append((when, kind, value))
    for p in courses.values():
        p.changes.sort(key=lambda t: t[0])
    events = [
        Event(
            date(e["date"]),
            date(e.get("to", e["date"])),
            None if e["scope"] == "All" else e["scope"],
            e["kind"],
            e["title"],
            e.get("time"),
            e.get("room"),
            e.get("in_class", False),
            e.get("tentative", False),
            [int(r[:-1]) for r in e["remind"]] if "remind" in e else None,
            e.get("details"),
        )
        for e in raw.get("events", [])
    ]
    exceptions = [
        Exception_(
            date(x["date"]),
            x["course"],
            x["kind"],
            x.get("at"),
            date(x["to"]) if "to" in x else None,
            x.get("time"),
            x.get("room"),
        )
        for x in raw.get("exceptions", [])
    ]
    if not whole and any(p.dropped for p in courses.values()):

        def taken(code: str, d: dt.date) -> bool:
            p = courses.get(code)
            return not (p and p.dropped and d > p.dropped)

        for e in events:
            e.scope = e.scope and [code for code in e.scope if taken(code, e.start)]
        events = [e for e in events if e.scope != []]
        exceptions = [x for x in exceptions if taken(x.course, x.date)]
    return Term(
        term_dir,
        raw["name"],
        int(raw["number"]),
        date(raw["first_class"]) if "first_class" in raw else None,
        date(raw["last_class"]) if "last_class" in raw else None,
        courses,
        events,
        exceptions,
    )


# ---- terms by date ---------------------------------------------------------


@dataclass
class Selection:
    """The terms to show on a date."""

    state: str  # active, upcoming, archive or none
    terms: list[Term]  # every active one, the latest started first; else the one shown instead, if any

    @property
    def current(self) -> Term | None:
        """The one term to show where only one fits."""
        return self.terms[0] if self.terms else None


def last_day(term: Term, terms: Iterable[Term]) -> dt.date | None:
    """The last day of a term's classes and dated assessments, or None without first_class.
    Without last_class its classes run until the next of terms to start."""
    if term.first_class is None:
        return None
    later = [s.first_class for s in terms if s.first_class and s.first_class > term.first_class]
    end = term.last_class or (min(later) - dt.timedelta(days=1) if later else dt.date.max)
    return max([end] + [e.end for e in term.events if e.kind in ASSESSED])


def over(term: Term, terms: Iterable[Term], today: dt.date) -> bool:
    """Whether a term's last_day is past, which it never is without first_class."""
    last = last_day(term, terms)
    return last is not None and last < today


def select(terms: Iterable[Term], today: dt.date) -> Selection:
    """The terms to show on today. Active: those that have started and whose classes or dated
    assessments are not over. Without one, upcoming: the next to start. Without that,
    archive: the highest-numbered past term. A term without first_class is never
    active; where other terms have dates, it is past once it has a grade."""
    terms = list(terms)
    dated = [(s.first_class, s) for s in terms if s.first_class]
    active = [s for first, s in dated if first <= today and not over(s, terms, today)]
    if active:
        return Selection("active", sorted(active, key=lambda s: (s.first_class, s.number), reverse=True))
    ahead = [s for first, s in dated if first > today]
    if ahead:
        return Selection("upcoming", [min(ahead, key=lambda s: (s.first_class, s.number))])
    past = [s for s in terms if s.first_class or not dated or any(c.grade for c in s.courses.values())]
    if past:
        return Selection("archive", [max(past, key=lambda s: s.number)])
    return Selection("none", [])


def load_all(data: Path) -> tuple[list[Term], dict[Path, str]]:
    """Every term of the compendium folder that has a Term.yaml, by number, and what is wrong
    with each Term.yaml that does not load, by its path."""
    loaded, unread = [], {}
    for _, folder in folders.term_dirs(data):
        path = folder / "Term.yaml"
        if path.is_file():
            try:
                loaded.append(load(folder))
            except Exception as e:  # any fault in the record is reported, not raised
                unread[path] = f"{type(e).__name__}: {e}"
    return loaded, unread


def describe(e: Event) -> str:
    when = f"{e.start}" + (f" to {e.end}" if e.end != e.start else "")
    scope = "All" if e.scope is None else ", ".join(e.scope)
    extra = [
        x
        for x in (e.time, e.room and f"@ {e.room}", e.in_class and "in class", e.tentative and "tentative", e.details)
        if x
    ]
    return f"{when} | {scope} | {e.kind} | {e.title}" + "".join(f" | {x}" for x in extra)


def named(term: Term, codes: list[str] | None) -> list[Course]:
    """The courses a command is given, all of the term without any; exits on one the term does not have."""
    if unknown := [c for c in codes or [] if c not in term.courses]:
        sys.exit(f"not a course taken this term: {', '.join(unknown)}")
    return [p for p in term.courses.values() if not codes or p.code in codes]


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(prog="compendium term", usage=__doc__)
    ap.add_argument("command", choices=["classes", "schedule", "events"])
    ap.add_argument("term_dir")
    ap.add_argument("date", nargs="?", type=date, help="schedule only")
    ap.add_argument("--course", nargs="+")
    ap.add_argument("--from", dest="start", type=date)
    ap.add_argument("--to", dest="end", type=date)
    a = ap.parse_args(argv)
    term_dir = Path(a.term_dir).expanduser().resolve()
    term = load(term_dir)
    now = local_now(term_dir)
    today = now.date()
    named(term, a.course)
    if a.command == "events":
        for e in term.events_between(a.start or today, a.end or dt.date.max, a.course):
            print(describe(e))
    elif term.first_class is None:
        print(NO_CLASSES)
    elif a.command == "classes":
        for c in term.classes(a.start or term.first_class, a.end or today, a.course):
            time = f"{c.start}-{c.end}" if c.start else "time not set"
            status, writers = term.status(c, now), term.writers(c)
            notes = [
                n
                for n in (
                    c.missed and status != "missed" and "missed",
                    writers and f"notes by {' and '.join(writers)}",
                    c.moved_from and f"moved from {c.moved_from}",
                    c.extra and "extra class",
                    c.changed and "changed",
                )
                if n
            ]
            notes += [f"{e.title}{' (tentative)' if e.tentative else ''}" for e in c.assessments]
            print(
                f"{c.date} {DAYS[c.date.weekday()]} | {c.course.code} | {time} @ {c.room or '?'} | "
                f"{status}" + "".join(f" | {n}" for n in notes)
            )
    else:
        d = a.date or today
        for p in term.courses.values():
            if p.active(d):
                slots = "; ".join(str(s) for s in sorted(p.slots_on(d), key=lambda s: ((s.day + 1) % 7, s.start)))
                print(f"{p.code} | {p.name} | {p.folder} | {p.teacher_on(d) or '?'} | {slots}")
