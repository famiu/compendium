"""Your studies: the university, the program, what it calls a term, the time zone, how dates look and what
the compendium is called. It is in Settings and the first step of setup."""

from __future__ import annotations

from functools import cache
from zoneinfo import available_timezones

from compendium import config, dates, edits, term_edit
from compendium.library.forms import Refused, changed_degree, degree_of, field, text_of
from compendium.library.views import esc, part

TITLE = "Your studies"
WORDS = ("semester", "term", "trimester", "quarter")
LOOKS = dict(
    zip(
        dates.FORMATS,
        ("Wed 10 Feb, 14:00", "Wed 10 Feb, 2:00 PM", "Wed, Feb 10, 14:00", "Wed, Feb 10, 2:00 PM"),
        strict=True,
    )
)
AREAS = (
    "Africa/",
    "America/",
    "Antarctica/",
    "Arctic/",
    "Asia/",
    "Atlantic/",
    "Australia/",
    "Europe/",
    "Indian/",
    "Pacific/",
)


@cache
def zones() -> list[str]:
    return [*sorted(z for z in available_timezones() if z.startswith(AREAS)), "UTC"]


def summary(lib) -> str:
    d = degree_of(lib)
    return ", ".join(filter(None, (d.get("university"), d.get("program")))) or "Not set up yet"


def form(lib) -> str:
    d, site, written = degree_of(lib), config.site(lib.data), config.read(lib.data)[0].get("site") or {}
    term, zone = d.get("term", "semester"), d.get("timezone", "")
    own = term if term not in WORDS else ""
    words = "".join(
        f'<label><input type="radio" name="term" value="{w}"{" checked" if w == term else ""}>{w.capitalize()}</label>'
        for w in WORDS
    )
    known = zones() if not zone or zone in zones() else [zone, *zones()]
    listed = ("" if zone else '<option value="">Choose</option>') + "".join(
        f'<option value="{esc(z)}"{" selected" if z == zone else ""}>{esc(z.replace("_", " "))}</option>' for z in known
    )
    looks = "".join(
        f'<option value="{k}"{" selected" if k == site["dates"] else ""}>{v}</option>' for k, v in LOOKS.items()
    )
    return (
        '<div class="panel fields is-studies">'
        + field("University", "university", d.get("university", ""), "is-long")
        + field("Short name", "short", d.get("university_short", ""), "is-short")
        + field("Program", "program", d.get("program", ""), "is-whole")
        + f'<fieldset class="field is-whole"><legend>What your university calls a term</legend><div class="seg">{words}'
        f'<label><input type="radio" name="term" value=""{" checked" if own else ""}>Other</label></div>'
        f'<input class="input" name="own" value="{esc(own)}" maxlength="30" placeholder="Such as block" aria-label="What your university calls a term" required{"" if own else " hidden disabled"}></fieldset>'
        + f'<label class="field"><span>Time zone</span><select class="input" name="zone" data-picker="find" data-picker-find="Find a city" required>{listed}</select></label>'
        f'<label class="field"><span>Dates and times</span><select class="input" name="dates" data-picker>{looks}</select></label>'
        + field("Compendium name", "name", written.get("name", ""), "is-whole", lib.data.name, True, 80)
        + f'<input type="hidden" name="version" value="{version(lib)}"></div>'
    )


def script() -> str:
    return part("studies.js")


def version(lib) -> str:
    """Of the files the form is made from."""
    return term_edit.version(
        b"\0".join(p.read_bytes() if p.is_file() else b"" for p in (lib.data / "Degree.yaml", lib.data / config.CONFIG))
    )


def save(lib, sent: dict) -> None:
    if sent.get("version") != version(lib):
        raise Refused("Your study settings changed while this page was open. Reload the page and reapply your changes.")
    term = text_of(sent, "term") or text_of(sent, "own", "What your university calls a term", 30)
    zone, look, name = text_of(sent, "zone", "The time zone"), text_of(sent, "dates"), text_of(sent, "name", longest=80)
    if zone not in available_timezones() or look not in dates.FORMATS:
        raise Refused("Compendium couldn’t read the request.")
    degree = changed_degree(
        lib,
        {
            "university": text_of(sent, "university", "The university"),
            "university_short": text_of(sent, "short", "The short name"),
            "program": text_of(sent, "program", "The program"),
            "term": None if term.lower() == "semester" else term.lower(),
            "timezone": zone,
        },
    )
    site = {"name": None if name in ("", lib.data.name) else name}
    if look != config.site(lib.data)["dates"]:
        site["dates"] = look
    edits.save(config.changed(lib.data, site=site), degree)
