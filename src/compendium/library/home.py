"""The Library's home: a term, with its courses, what is on today and what is
coming up. / shows the terms of now, and an earlier
term's address shows that one, with its grades and without a schedule."""

from __future__ import annotations

import datetime as dt

from compendium import dates, degree
from compendium.dates import short
from compendium.library.addresses import DEGREE, EDIT, INBOX, NEW, TermAddress
from compendium.library.courses import DASH, Course, Term, is_new, read_term
from compendium.library.forms import word
from compendium.library.schedule import TENTATIVE, Entry, entries, week
from compendium.library.views import esc, icon, page, part, unread

AHEAD = 60  # how many days ahead the next day with something is looked for
COMING_DAYS = 14  # how far Coming up goes past that day
CLASS_DAYS = 7  # how far the folded list of ordinary classes goes


# ---------------------------------------------------------------- the schedule


def row(e: Entry, when: str) -> str:
    title = (
        f'<a class="title" href="{esc(e.href)}">{esc(e.title)}</a>'
        if e.href
        else f'<span class="title">{esc(e.title)}</span>'
    )
    return (
        f'<li class="meeting"><span>{when}</span><div>{title}{f" {TENTATIVE}" if e.tentative else ""}'
        + (f"<small>{DASH.join(e.about)}</small>" if e.about else "")
        + (f'<small class="details">{esc(e.details)}</small>' if e.details else "")
        + "</div></li>"
    )


def dated(some: list[Entry]) -> str:
    """Entries of several days, each with its date, and its time under its title."""
    for e in some:
        e.about = (
            [e.about[0], *[dates.time(e.time)] * bool(e.time), *e.about[1:]]
            if e.about
            else [dates.time(e.time)] * bool(e.time)
        )
    return f'<ul class="dates">{"".join(row(e, short(e.date)) for e in some)}</ul>'


def schedule(terms: list[Term], now: dt.datetime) -> tuple[str, str]:
    """Today, or the next day that has something once today is over, and what is coming up;
    both "" when nothing is recorded."""
    today = now.date()
    found = entries(terms, now, AHEAD + COMING_DAYS)
    ahead = [e for e in found if not e.over]
    if not ahead or (ahead[0].date - today).days > AHEAD:
        return "", ""
    day = ahead[0].date
    name = {0: "Today", 1: f'Tomorrow<span class="count">{short(day)}</span>'}.get((day - today).days, short(day))
    earlier = [e for e in found if e.over and e.date == day]
    first = (
        f'<section class="now"><h2 class="label">{name}</h2>'
        f"<ul>{''.join(row(e, dates.time(e.time)) for e in ahead if e.date == day)}</ul>"
        + (
            f'<details class="more"><summary>Earlier today</summary><ul>{"".join(row(e, dates.time(e.time)) for e in earlier)}</ul></details>'
            if earlier
            else ""
        )
        + "</section>"
    )
    coming = [e for e in ahead if e.kind != "class" and day < e.date <= day + dt.timedelta(days=COMING_DAYS)]
    classes = [e for e in ahead if e.kind == "class" and day < e.date <= today + dt.timedelta(days=CLASS_DAYS)]
    if not coming and not classes:
        return first, ""
    return first, (
        '<section class="coming"><h2 class="label">Coming up</h2>'
        + (dated(coming) if coming else '<p class="empty">No other events in the next two weeks.</p>')
        + (
            f'<details class="more"><summary>Classes in the next week</summary>{dated(classes)}</details>'
            if classes
            else ""
        )
        + "</section>"
    )


# ---------------------------------------------------------------- the rest of the page


def course_row(lib, c: Course) -> str:
    """A course: its name, whose link covers the row, its code, whether its materials are new, and its grade."""
    about = [esc(c.code)] * bool(c.code)
    if c.record and c.record.dropped and c.record.dropped <= lib.addresses.now.date():
        about.append(f"Dropped {dates.day(c.record.dropped)}")
    if any(is_new(c, i) for i in c.materials):
        about.append(f'<a href="{esc(c.href)}#materials">New materials</a>')
    if (now := lib.ask.transcribing(c.folder.relative_to(lib.data).as_posix())) and now.asks:
        about.append(f'<a href="{esc(c.href)}#notes">Waiting for you</a>')
    grade = f'<span class="grade">{esc(c.record.grade)}</span>' if c.record and c.record.grade else ""
    return (
        f'<li><div><h3><a href="{esc(c.href)}">{esc(c.name)}</a></h3>'
        + (f"<p>{' · '.join(about)}</p>" if about else "")
        + f"</div>{grade}{icon('next')}</li>"
    )


def course_list(lib, term: Term, heading: str) -> str:
    rows = "".join(course_row(lib, c) for c in term.courses)
    return f'<section><h2 class="label has-link">{esc(heading)}<a href="{EDIT}/{esc(term.address.slug)}">Edit</a></h2><ul class="courses">{rows}</ul></section>'


def gpa(lib, term: Term) -> str:
    """A term's GPA or average with its name, or "" without one or while the degree's files fail their checks."""
    if not (lib.data / "Curriculum.yaml").is_file():
        return ""
    d, _ = degree.read(lib.data, shown=True)
    if d is None:
        return ""
    g = degree.gpa(d, [a for a in d.attempts() if a.term.dir == term.dir])
    return f'{d.grades.mean} <span class="grade">{g[0]}</span>' if g else ""


def heading(lib, shown: list[Term]) -> str:
    """The term's name, which opens a menu of the others."""
    name = f"<h1>{' and '.join(esc(s.name) for s in shown)}</h1>"
    current = lib.addresses.visible
    here = {s.address.slug for s in shown}
    links = "".join(
        f'<a href="{esc("/" if [s] == current else s.href)}"{' aria-current="page"' if s.slug in here else ""}>{esc(s.name)}</a>'
        for s in reversed(lib.addresses.terms)
    )
    called = word(lib)
    edits = "".join(
        f'<a class="do" href="{EDIT}/{esc(s.address.slug)}">{icon("pencil")}Edit {esc(called if len(shown) == 1 else s.name)}</a>'
        for s in shown
    )
    links += f'<hr>{edits}<a class="do" href="{NEW}">{icon("plus")}New {esc(called)}</a>'
    return f'<details class="terms"><summary title="Earlier and later courses">{name}</summary><nav aria-label="Earlier and later courses">{links}</nav></details>'


def welcome(at: TermAddress | None) -> str:
    """What stands in the place of courses while there are none, in the term at or in any."""
    return (
        f'<div class="welcome"><p>There are no courses here yet.</p><p class="btns"><a class="btn btn-primary" href="{esc(f"{EDIT}/{at.slug}" if at else NEW)}">Add courses</a>'
        f'<a class="btn" href="{INBOX}">Add files</a></p></div>'
    )


CONTINUE = (
    '<div class="continue" id="continue-reading" hidden><a href="#"><span>Continue reading</span><b></b><small></small></a>'
    f'<button type="button" class="icon-btn" title="Dismiss" aria-label="Dismiss">{icon("close")}</button></div>'
)  # home.js fills it in


def home(lib, at: TermAddress | None = None) -> str:
    """The page of the terms of now, or of the one at."""
    now = lib.addresses.now
    today = now.date()
    terms = [read_term(lib, s) for s in ([at] if at else lib.addresses.visible)]
    running = [s for s in terms if s.record and s.address in lib.addresses.visible]
    weeks = [w for s in running if s.record and (w := week(s.record, today))]
    kicker = (
        f'<p class="kicker">{DASH.join([dates.long(today), *map(esc, weeks[:1])])}</p>' if running or not terms else ""
    )
    mean = gpa(lib, terms[0]) if at and not running else ""
    head = (
        f'<header class="head is-split"><div>{kicker}{heading(lib, terms) if terms else "<h1>Your courses</h1>"}</div>'
        + (f'<p class="meta"><span><a href="{DEGREE}#grades">{mean}</a></span></p>' if mean else "")
        + "</header>"
    )
    notices = "".join(
        unread(read_term(lib, s))
        for s in lib.addresses.terms
        if s.folder in lib.addresses.unreadable and (not at or s is at)
    )
    if not any(s.courses for s in terms):
        return page(
            lib,
            "",
            head + notices + welcome(terms[0].address if terms else None),
            "home",
            subject={"starts": ["Set up my courses"]},
        )
    first, coming = schedule(running, now) if running else ("", "")
    lists = "".join(course_list(lib, s, "Courses" if len(terms) == 1 else s.name) for s in terms)
    body = (
        head
        + notices
        + (CONTINUE if running else "")
        + (
            f'<div class="home{"" if first else " is-plain"}">{first}<div class="terms-courses">{lists}</div>{coming}</div>'
        )
    )
    return page(
        lib,
        "" if running else terms[0].name,
        body,
        "home",
        script=part("home.js"),
        subject={"starts": ["What should I do first today?", "Add a date or a change to my schedule"]}
        if running
        else None,
    )
