"""The form of a term, whatever the university calls it: its name, dates and courses with when they
meet. It edits a term, makes a new one, and is the second step of setup. What it does to the record
and the folders is in compendium/term_edit.py, and what the page does in pages/term.js."""

from __future__ import annotations

import datetime as dt
import json

from compendium import resolve, term_edit
from compendium.library.addresses import EDIT, NEW, Addresses, TermAddress
from compendium.library.courses import read_term
from compendium.library.forms import Refused, day, field, panel_page, posted, text_of, word
from compendium.library.views import esc, icon, part, unread
from compendium.term_edit import Filled, Taken, Time

NUMBERS = 20  # terms of a degree to choose from, or more once there are more
LONGEST = 200


def ordinal(n: int) -> str:
    return f"{n}{'th' if n % 100 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def form(lib, at: TermAddress | None = None, fresh: bool = False) -> str:
    """What stands in the form: of a term, or empty for a new one. A change to one that is fresh always applies from its start."""
    today, called = lib.addresses.now.date(), word(lib)
    raw = (at.folder / "Term.yaml").read_bytes() if at else b""
    record = resolve.loads(raw.decode("utf-8")) if at else {}
    term = resolve.load(at.folder, record) if at else None
    others = {t.number for t in lib.addresses.terms if t is not at}
    number = at.number if at else max(others, default=0) + 1
    numbers = [n for n in range(1, max(NUMBERS, number, *others) + 1) if n not in others]
    first, last = (term.first_class, term.last_class) if term else (None, None)
    choose = "" if at or others else '<option value="">Choose</option>'  # of the first term, nothing says which it is
    listed = choose + "".join(
        f'<option value="{n}"{" selected" if n == number and not choose else ""}>{ordinal(n)}</option>' for n in numbers
    )
    data = {
        "version": term_edit.version(raw) if at else "",
        "today": str(today),
        "word": called,
        "fresh": fresh,
        "name": term.name if term else "",
        "courses": term_edit.view(term, record, today) if term else [],
    }
    unset = "Not recorded" if at and not first else "Choose a date"
    return (
        '<div class="panel fields is-term">'
        + field("Name", "name", term.name if term else "", placeholder=f"Such as Fall {today.year}")
        + f'<label class="field"><span>{esc(called.capitalize())} of your degree</span><select class="input" name="number" data-picker required>{listed}</select></label>'
        + day("First day of classes", "first", first, unset, required=not at or first is not None)
        + day("Last day of classes", "last", last, "Not known yet")
        + f'<section class="field is-whole taken" data-term="{esc(json.dumps(data, ensure_ascii=False))}"><h2>Courses</h2></section></div>'
        + f"<template data-clip>{icon('clip')}</template>"
    )


def foot(empty: str, filled: str) -> str:
    """The form's button: a quiet one while it holds no course, and else the one that is the way on."""
    return f'<button class="btn btn-quiet" data-without hidden>{esc(empty)}</button><button class="btn btn-primary" data-with>{esc(filled)}</button>'


def script() -> str:
    return part("give.js") + "\n" + part("term.js")


def edit_page(lib, slug: str) -> str | None:
    at = lib.addresses.by_slug.get(slug)
    if at is None or not (at.folder / "Term.yaml").is_file():
        return None
    title, up = f"Edit {word(lib)}", ("Home", "/") if at in lib.addresses.visible else (at.name, at.href)
    if (shown := read_term(lib, at)).error:
        return panel_page(lib, title, unread(shown), up=up)
    return panel_page(lib, title, posted(f"{EDIT}/{slug}", form(lib, at), foot("Save", "Save")), up=up, script=script())


def new_page(lib) -> str:
    called = word(lib)
    return panel_page(
        lib,
        f"New {called}",
        posted(NEW, form(lib), foot("Create without courses", f"Create {called}")),
        up=("Home", "/"),
        script=script(),
    )


# ---------------------------------------------------------------- saving


def date_of(sent: dict, name: str) -> dt.date | None:
    text = text_of(sent, name)
    try:
        return resolve.date(text) if text else None
    except ValueError:
        raise Refused("Compendium couldn’t read the request.") from None


def filled(sent: dict) -> Filled:
    try:
        courses = []
        for c in sent["courses"]:
            rows = [
                Time(
                    [int(d) for d in t["days"] if 0 <= int(d) < 7],
                    text_of(t, "start"),
                    text_of(t, "end"),
                    text_of(t, "room"),
                    None if t.get("was") is None else int(t["was"]),
                    bool(t.get("gone")),
                    date_of(t, "since") or term_edit.START,
                )
                for t in c["times"]
            ]
            courses.append(
                Taken(
                    text_of(c, "code"),
                    text_of(c, "name"),
                    text_of(c, "was"),
                    [t for t in rows if t.was is not None or t.days or t.start or t.end or t.room],
                    date_of(c, "since") or term_edit.START,
                    date_of(c, "dropped"),
                    [resolve.date(d) for d in c.get("unplanned", [])],
                )
            )
        number = text_of(sent, "number")
        if number and not (number.isdecimal() and 0 < int(number) < 1000):
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError):
        raise Refused("Compendium couldn’t read the request.") from None
    return Filled(
        text_of(sent, "name", "The name"), int(number or 0), date_of(sent, "first"), date_of(sent, "last"), courses
    )


def save(lib, slug: str | None, sent: dict) -> dict | None:
    """The form of the term at a slug, or without one of a new term, saved, and the reply. None for an address without one."""
    want, seen = filled(sent), date_of(sent, "today") or lib.addresses.now.date()
    at = None if slug is None else lib.addresses.by_slug.get(slug)
    if slug is not None and at is None:
        return None
    if term_edit.recover(lib.data):
        raise Refused(
            "Compendium restored the old folder names after an interruption. Reload the page and reapply your changes."
        )
    if not want.number:
        raise Refused(f"Choose which {word(lib)} of your degree this is.", "number")
    try:
        raw = (at.folder / "Term.yaml").read_bytes() if at else b""
        if at and term_edit.version(raw) != sent.get("version"):
            raise Refused("Your courses changed while this page was open. Reload the page and reapply your changes.")
        record = resolve.loads(raw.decode("utf-8")) if at else {}
        if not want.first and not (at and "first_class" not in record):
            raise Refused("The first day of classes is missing.", "first")
        new, codes = term_edit.changed(record, resolve.load(at.folder, record) if at else None, want, seen)
        with lib.ask.news:  # no agent begins meanwhile
            folder = term_edit.write(lib.data, at and at.folder, raw, new, codes, lib.ask.busy())
    except term_edit.Refused as e:
        raise Refused(str(e), e.at) from None
    lib.addresses = Addresses(lib.data)
    now = next(t for t in lib.addresses.terms if t.folder == folder)
    return {"go": "/" if now in lib.addresses.visible else now.href}
