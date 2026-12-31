"""Calendar: the term's classes, exams and deadlines at a secret address of the student's GitHub account,
which a phone's calendar subscribes to. It is in Settings and the last step of setup.

What the page asks for (save()) goes to GitHub, so it runs without lib.writing and takes it only to write a file."""

from __future__ import annotations

import re
import threading
from functools import lru_cache
from pathlib import Path
from time import monotonic

from compendium import config, edits, folders, ical, resolve, term_edit
from compendium.dates import time
from compendium.library.forms import Refused, copied
from compendium.library.views import esc, listing, part
from compendium.resolve import Term

TITLE = "Calendar"
LEAD = "Your classes, exams and deadlines in your phone’s calendar."
ADDRESS = "/settings/calendar"
KINDS = {"Assessment": "Quizzes and assessments", "Deadline": "Assignments and deadlines", "Exam": "Exams"}
DAYS = ((), (1,), (2,), (3,), (7,), (3, 1), (7, 1))  # before an event, to choose from
TIMES = tuple(f"{hour:02}:00" for hour in range(6, 23))
busy = threading.Lock()  # one change of the published calendar at a time
BEHIND = "The calendar on your phone is not up to date."
AGAIN = 600  # seconds until what could not be published is tried again


def summary(lib) -> str:
    if not config.read(lib.data)[0].get("calendar", {}).get("gist"):
        return "Off"
    return "Not up to date" if lib.calendar_fault else "On"


def script() -> str:
    return part("calendar.js")


def form(lib, setup: bool = False) -> str:
    """In setup it is not said how to turn it off."""
    gist = config.read(lib.data)[0].get("calendar", {}).get("gist")
    state = "on" if gist else ical.gh_state()
    return (
        f"<style>\n{part('calendar.css')}\n</style>\n"
        f'<div data-calendar="{ADDRESS}" data-state="{state}">{on(lib, gist, setup) if gist else off(state)}</div>'
    )


# ---------------------------------------------------------------- while it is off


def off(state: str) -> str:
    """How to turn it on, without the steps that are done. state is ical.gh_state()."""
    site = '<a class="act" href="https://cli.github.com" target="_blank" rel="noopener">cli.github.com</a>'
    steps, waits = {
        "missing": (f"<p>1. Install it: {site}</p><p>2. Open a terminal and sign in:</p>", "GitHub CLI not found"),
        "old": (f"<p>1. Update it: {site}</p><p>2. Open a terminal and sign in:</p>", "GitHub CLI out of date"),
        "signed out": ("<p>Open a terminal and sign in:</p>", "Not signed in yet"),
    }.get(state, ("", ""))
    kept = "Compendium saves your calendar at a secret address in your GitHub account."
    button = '<button type="button" class="btn btn-primary" data-on{}>Turn on</button>'
    if not steps:
        return f'<div class="panel is-off cal-ready"><p>{kept}</p>{button.format("")}</div>'
    needs = {"missing": " You’ll need the GitHub CLI.", "old": " You’ll need a newer version of the GitHub CLI."}.get(
        state, ""
    )
    return (
        f'<div class="panel cal-off"><p>{kept}{needs}</p>{steps}{copied("gh auth login")}'
        f'<div class="cal-turn"><span role="status">{waits}</span>{button.format(" disabled")}</div></div>'
    )


# ---------------------------------------------------------------- while it is on


@lru_cache(maxsize=16)
def address(gist: str) -> str:
    """The address to subscribe to, which GitHub is asked for once."""
    return ical.raw_url(gist)


def on(lib, gist: str, setup: bool = False) -> str:
    try:
        where = copied(address(gist))
    except ical.CalendarError as e:
        where = f'<p class="cal-fault">{esc(plain(lib, e))}</p>'
    if lib.calendar_fault:
        where += f'<p class="cal-fault">{BEHIND} {esc(lib.calendar_fault)}</p>'
        republish(lib)
    rem = ical.reminders(config.read(lib.data)[0])
    rows = "".join(picker(name, kind, choices(sorted_days(rem[kind]))) for kind, name in KINDS.items())
    clock = [(t, time(t), t == rem["time"]) for t in sorted({*TIMES, rem["time"]})]
    return (
        '<div class="panel"><h2>Add it to your phone</h2><p>Subscribe to this address in your calendar app. Anyone with the address can see your calendar, so keep it private.</p>'
        f"{where}{note(lib)}</div>"
        f'<div class="panel cal-remind"><h2>Reminders</h2>{rows}{picker("Time of day", "time", clock)}</div>'
        + (
            ""
            if setup
            else '<div class="panel is-off"><div><h2>Turn off calendar</h2><p>The calendar on your phone stops updating.</p></div>'
            '<button type="button" class="btn btn-small" data-off>Turn off</button></div>'
        )
    )


def picker(name: str, kind: str, options: list[tuple[str, str, bool]]) -> str:
    listed = "".join(
        f'<option value="{value}"{" selected" if chosen else ""}>{text}</option>' for value, text, chosen in options
    )
    return f'<label class="line"><span>{name}</span><select class="input" name="{kind}" data-picker data-picker-align="end">{listed}</select></label>'


def sorted_days(remind: list[str]) -> tuple[int, ...]:
    return tuple(sorted({int(r[:-1]) for r in remind}, reverse=True))


def choices(now: tuple[int, ...]) -> list[tuple[str, str, bool]]:
    """What a kind's reminders can be, and what they are when that is something else."""
    return [
        (" ".join(f"{n}d" for n in days), words(days), days == now)
        for days in (*DAYS, *(() if now in DAYS else (now,)))
    ]


def words(days: tuple[int, ...]) -> str:
    """3 days and 1 day before."""

    def said(n: int) -> str:
        count, unit = (n // 7, "week") if n and n % 7 == 0 else (n, "day")
        return f"{count} {unit}{'' if count == 1 else 's'}"

    before = [said(n) for n in days if n]
    out = listing(before) + " before" if before else ""
    return " and ".join(filter(None, (out, "on the day" if 0 in days else ""))).capitalize() or "None"


def note(lib) -> str:
    """That a term's classes are not in the calendar yet, with the way to add its last day."""
    waiting = ical.without_last_day(lib.data)
    if not waiting or not waiting[0].first_class:
        return ""
    term = waiting[0]
    first = waiting[0].first_class + resolve.dt.timedelta(days=1)
    near = max([first, resolve.today_in(lib.data), *(e.end for e in term.events)])
    return (
        '<p class="cal-note">Your calendar includes exams and deadlines. To include classes, enter the last day of classes. '
        f'<button type="button" class="act" data-last="{esc(term.dir.name)}" data-min="{first}" data-near="{near}" aria-haspopup="dialog" aria-expanded="false">Add date</button></p>'
    )


def save_last_day(lib, term: Term, day: resolve.dt.date) -> None:
    try:
        term_edit.set_last_day(lib.data, term, day)
    except term_edit.Refused as e:
        raise Refused(str(e)) from None


# ---------------------------------------------------------------- what the page asks for


def plain(lib, e: ical.CalendarError) -> str:
    """What went wrong with the calendar, for the student."""
    said = str(e).replace(str(lib.data), "").lstrip("/\\")
    if isinstance(e, ical.GitHubError):
        if "not installed" in said:
            return "Install the GitHub CLI from cli.github.com."
        if "another GitHub account" in said:
            return "Your calendar belongs to a different GitHub account. Use gh auth login to sign in to the account that owns it."
        if "in time" in said or re.search(r"error connecting|dial tcp|lookup|timeout|HTTP 5\d\d", said):
            return "GitHub could not be reached. Try again later."
        if re.search(r"HTTP 40[13]|auth login|authentication", said):
            return "GitHub did not accept your sign-in. Open a terminal and sign in again with gh auth login."
        if "HTTP 404" in said:
            return "GitHub no longer has this calendar. Turn it off and on again to get a new address."
        return "The GitHub CLI failed: " + said.splitlines()[0].partition("failed: ")[2].rstrip(".") + "."
    return f"There is a problem to fix first: {said.splitlines()[0].rstrip('.')}."


def save(lib, sent: dict) -> dict:
    """What the page asks for, by "do", and what it is told: "check" for what is still to do before it can be
    turned on, "on", "off", "remind" with a "kind" and its "value", or "last" with a "term" and its last "day". Raises Refused."""
    do = sent.get("do")
    if do == "check":
        state = ical.gh_state()
        return {"state": state, "panel": off(state)}
    with busy:
        try:
            if do == "on":
                if not ical.calendar_gist(lib.data):
                    ical.turn_on(lib.data, lib.writing)
                return {}
            if do == "off":
                ical.turn_off(lib.data, lib.writing)
                return {}
        except ical.CalendarError as e:
            raise Refused(plain(lib, e)) from None
        with lib.writing:
            if do == "remind":
                save_reminders(lib, sent.get("kind"), sent.get("value"))
            elif do == "last":
                term = next((s for s in ical.without_last_day(lib.data) if s.dir.name == sent.get("term")), None)
                try:
                    day = resolve.date(sent["day"])
                except (KeyError, TypeError, ValueError):
                    day = None
                if not term or not day:
                    raise Refused("Compendium couldn’t read the request.")
                save_last_day(lib, term, day)
            else:
                raise Refused("Compendium couldn’t read the request.")
        update(lib)
        return {"note": note(lib)} | (
            {"fault": f"Saved, but the calendar on your phone is not up to date. {lib.calendar_fault}"}
            if lib.calendar_fault
            else {}
        )


def made_from(data: Path) -> tuple:
    """What the calendar is made from, as it is now: the files, by their times and sizes, and the day, which says which terms are in it."""
    files = [data / config.CONFIG, data / "Degree.yaml", *(d / "Term.yaml" for _, d in folders.term_dirs(data))]
    stats = [(f, f.stat()) for f in files if f.is_file()]
    return resolve.today_in(data), *((f, s.st_mtime_ns, s.st_size) for f, s in stats)


def follow(lib) -> bool:
    """Publish the calendar in the background when what it is made from is no longer what it was, whoever changed it, or
    when that failed a while ago. The server calls it every few seconds, and publishes once two calls in a row find
    the same, as a change often comes in several steps. Returns whether there is more to do soon."""
    now = made_from(lib.data)
    if now == lib.calendar_made and not (lib.calendar_fault and monotonic() > lib.calendar_again):
        return busy.locked()
    if now == lib.calendar_seen:
        lib.calendar_made = now  # also while the calendar is off
        republish(lib)
    lib.calendar_seen = now
    return True


def update(lib) -> None:
    """Publish the calendar if it is on and has changed. lib.calendar_fault is then what went wrong, "" for nothing."""
    lib.calendar_made, lib.calendar_again = made_from(lib.data), monotonic() + AGAIN
    try:
        if ical.calendar_gist(lib.data):
            ical.publish(lib.data)
        lib.calendar_fault = ""
    except ical.CalendarError as e:
        lib.calendar_fault = plain(lib, e)


def republish(lib) -> None:
    """update() in the background, after a change to what the calendar is made from."""

    def run():
        with busy:
            update(lib)

    if config.read(lib.data)[0].get("calendar", {}).get("gist"):
        threading.Thread(target=run, daemon=True).start()


def save_reminders(lib, kind, value) -> None:
    """Set the reminders of a kind of event, or their time, unless they are so already."""
    if (
        not isinstance(value, str)
        or kind not in (*KINDS, "time")
        or not (
            re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value)
            if kind == "time"
            else re.fullmatch(r"(\d+d( \d+d)*)?", value)
        )
    ):
        raise Refused("Compendium couldn’t read the request.")
    had = config.read(lib.data)[0]
    new, now = value if kind == "time" else value.split(), ical.reminders(had)[kind]
    if (new == now) if kind == "time" else sorted_days(new) == sorted_days(now):
        return
    try:
        config.change(lib.data, calendar={"reminders": had.get("calendar", {}).get("reminders", {}) | {kind: new}})
    except (edits.Unchanged, edits.Changed):
        raise
    except ValueError as e:
        raise Refused(f"There is a problem to fix first: {str(e).splitlines()[0]}.") from None
