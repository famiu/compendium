"""The Reports page: every job of the student's agent that is over (ask.JOBS), and what was processed from the Inbox in no
job, with what became of the files and what the agent said at the end."""

from __future__ import annotations

import datetime as dt
import functools
from collections.abc import Callable
from pathlib import Path

from compendium import dates, inbox, resolve
from compendium.dates import short
from compendium.library.addresses import INBOX
from compendium.library.ask import JOBS, closing, first, render
from compendium.library.courses import course_name
from compendium.library.teaching import plural
from compendium.library.views import esc, icon, page, part, review_marks, trail

LISTED = 50  # how many reports the page lists
SHOWN = 3  # how many files of a course a report shows until it is asked for the rest


def transcript(lib, rel: str) -> Path | None:
    """Where the transcript of a file goes, when the file is class notes as they were handed over."""
    parts, path = rel.split("/"), lib.data / rel
    return path.parents[1] / "Transcribed" / (path.stem + ".md") if parts[3:5] == ["Class Notes", "Originals"] else None


def filed(lib, rel: str) -> tuple[str, str, int]:
    """Where a file was filed: its course, or else its term or its folder; its name, linked; and for
    class notes how many places of their transcript there are to check."""
    parts, path = rel.split("/"), lib.data / rel
    term = lib.addresses.by_folder.get(parts[1]) if parts[0] == "Terms" and len(parts) > 2 else None
    place, name, marks = "/".join(parts[:-1]) or "Compendium", path.name, 0
    if term:
        place = course_name(lib, term, parts[2]) if len(parts) > 3 else term.name
    if term and rel.split("/", 3)[-1].startswith("Class Notes/"):
        d = resolve.note_date(path.name)
        name = f"Notes of {short(d) if d else resolve.note_topic(path.name)}"
        typed = transcript(lib, rel)
        if typed and typed.is_file():
            rel = typed.relative_to(lib.data).as_posix()
            marks = review_marks(lib, rel) or 0
    address = lib.addresses.checked(rel) if (lib.data / rel).is_file() else None
    if not address:
        return place, esc(name), marks
    check = f' <a class="uncertain" href="{esc(address)}">{plural(marks, "place")} to check</a>' if marks else ""
    return place, f'<a href="{esc(address)}">{esc(name)}</a>{check}', marks


@functools.lru_cache(LISTED)
def rendered(renderer, text: str) -> str:
    return render(renderer, text)


def listed(names: list[str]) -> str:
    """The first of the names, and the rest once it is opened."""
    lines = [f"<p>{n}</p>" for n in names]
    if len(lines) <= SHOWN + 1:
        return "".join(lines)
    return (
        "".join(lines[:SHOWN])
        + f'<details class="more"><summary>{len(lines) - SHOWN} more</summary>{"".join(lines[SHOWN:])}</details>'
    )


def row(name: str, files: str) -> str:
    return f"<li><span>{name}</span><div>{files}</div></li>"


def outcomes(lib, items: list[inbox.Item]) -> tuple[str, int]:
    """A row for each course that files of the Inbox went to, with those files, and one for the files
    left in the Inbox, with why; and how many places there are to check."""
    places: dict[str, list[tuple[str, int]]] = {}
    left: dict[str, list[str]] = {}
    for rel in dict.fromkeys(r for i in items for r in i.became):
        place, name, marks = filed(lib, rel)
        places.setdefault(place, []).append((name, marks))
    for i in items:
        if not i.became:
            left.setdefault(i.left, []).append(esc(i.file))
    rows = [
        (place, listed([name for name, _ in sorted(files, key=lambda f: not f[1])])) for place, files in places.items()
    ]
    if left:
        rows.append(
            (
                "Not processed",
                "".join(
                    listed(files) + (f'<p class="stayed">{esc(why)}</p>' if why else "") for why, files in left.items()
                ),
            )
        )
    return (
        "".join(row(esc(place), files) for place, files in rows),
        sum(marks for files in places.values() for _, marks in files),
    )


def to_check(marks: int) -> str:
    return f", {plural(marks, 'place')} to check" if marks else ""


def report(
    lib, chat, at: dt.datetime, name: str, count: str = "", rows: str = "", path: str = "", about: str = ""
) -> str:
    """A job, chat, or without one what else became of files, which opens to the rows of what became of them and what the agent
    said, or else why the job ended. path and about are what a question about it is about."""
    end = next(e for e in reversed(first(chat.events)) if "resume" not in e) if chat else {}
    said = closing(chat.events) if chat else ""
    if not said and end.get("end") != "done":
        said = end.get("error") or ("The job stopped before it finished." if end else "")
    day = "Today" if at.date() == lib.addresses.now.date() else short(at)
    count = f'<span class="count">{count}</span>' if count else ""
    text = f'<div class="ask-said">{rendered(lib.renderer, said)}</div>' if said else ""
    ask = (
        f'<button type="button" class="btn btn-small needs-js" data-ask="{esc(path)}" data-title="{esc(name)}" data-selection="{esc("\n\n".join(filter(None, (about, said))))}">'
        f"{icon('ask')}Ask about this</button>"
    )
    return (
        f'<details class="fold batch" data-key="{at:%Y-%m-%d %H:%M:%S}"{f' data-run="{chat.path.stem}" data-job="{chat.job}"' if chat else ""}><summary><b>{esc(name)}</b>{count}<time>{day}, {dates.time(at.time())}</time></summary>'
        + (f"<ul>{rows}</ul>" if rows else "")
        + f'<div class="told">{text}{ask}</div></details>'
    )


def files_report(lib, chat, at: dt.datetime, batches: list[inbox.Batch]) -> str:
    """The report of what was processed from the Inbox, in a job or not."""
    items = [i for b in batches for i in b.items]
    rows, marks = outcomes(lib, items)
    left = sum(not i.became for i in items)
    count = plural(len(items), "file") + (f", {left} not processed" if left else "") + to_check(marks) if items else ""
    return report(
        lib,
        chat,
        at,
        JOBS["inbox"],
        count,
        rows,
        inbox.INBOX,
        "\n".join(f"{i.file}: {', '.join(i.became) or i.left or 'not processed'}" for i in items),
    )


def notes_report(lib, chat, at: dt.datetime, made: list[str]) -> str:
    """The report of a job that transcribed a course's notes, named by the file of each."""
    path = chat.events[0]["about"][0]["path"]
    parts = path.split("/")
    term = lib.addresses.by_folder.get(parts[1]) if len(parts) == 3 else None
    kind = "class" if all(resolve.note_date(f) for f in made) else "note"
    count = (
        f"{len(made)} {kind}{('es' if kind == 'class' else 's') if len(made) > 1 else ''} transcribed"
        if made
        else "Nothing transcribed"
    )
    typed = [f"{path}/{resolve.TRANSCRIBED}/{f}.md" for f in made]
    marks = sum(review_marks(lib, rel) or 0 for rel in typed if (lib.data / rel).is_file())
    return report(
        lib,
        chat,
        at,
        course_name(lib, term, parts[2]) if term else chat.title,
        count + to_check(marks),
        "",
        path,
        count,
    )


def coursework_report(lib, chat, at: dt.datetime, copied: list[str]) -> str:
    """The report of a job that copied coursework, with a row for each course."""
    courses: dict[tuple[str, str], list[str]] = {}
    for rel in copied:
        place, name, _ = filed(lib, rel)
        term = lib.addresses.by_folder.get(rel.split("/")[1])
        courses.setdefault((place, term.name if term else ""), []).append(name)
    rows = "".join(
        row(f"{esc(course)}<small>{esc(term)}</small>", listed(files)) for (course, term), files in courses.items()
    )
    return report(
        lib,
        chat,
        at,
        JOBS["coursework"],
        f"{plural(len(copied), 'file')} copied" if copied else "Nothing copied",
        rows,
        "Terms",
        "\n".join(copied),
    )


def reported(lib) -> list:
    """What gives each report, the latest first: of each job that is over, except one that was stopped before it did anything, and
    of the files processed in no job."""
    now, zone = lib.ask.processing(), resolve.now_in(lib.data).tzinfo
    of: dict[str, list[inbox.Batch]] = {}
    out = []
    for batch in reversed(inbox.batches(lib.data)):
        if now and batch.path.stat().st_mtime >= now.began:
            continue  # it is under way
        try:  # its name has the seconds too
            started = dt.datetime.strptime(batch.path.stem, "%Y-%m-%d %H%M%S")
        except ValueError:
            started = batch.started
        started = started.replace(tzinfo=zone)
        if chat := lib.ask.began(started.timestamp()):
            of.setdefault(chat.path.stem, []).append(batch)
        else:
            out.append((started, functools.partial(files_report, lib, None, started, [batch])))
    for chat in lib.ask.ended(*JOBS):
        events, kind = first(chat.events), chat.events[0]["aside"]
        end, at = events[-1], dt.datetime.fromtimestamp(events[-1]["at"], zone)
        if kind == "inbox":
            what = of.get(chat.path.stem, [])
            did = any(i.became or i.left for batch in what for i in batch.items)
        else:
            what = sorted(
                {f for e in events for f in e.get({"notes": "transcribed", "coursework": "copied"}.get(kind, ""), [])}
            )
            did = bool(what)
        if end.get("end") == "stopped" and not did:
            continue
        makers: dict[str, Callable[..., str]] = {
            "inbox": files_report,
            "notes": notes_report,
            "coursework": coursework_report,
        }
        make = makers.get(kind)
        if make and (did or end.get("end") == "done"):
            out.append((at, functools.partial(make, lib, chat, at, what)))
        else:
            about = (
                chat.events[0]["about"][0]["path"]
                if kind == "notes"
                else {"inbox": inbox.INBOX, "coursework": "Terms", "degree": "Degree.yaml"}[kind]
            )
            out.append(
                (
                    at,
                    functools.partial(
                        report,
                        lib,
                        chat,
                        at,
                        JOBS[kind] or chat.title,
                        "Failed" if end.get("error") else "",
                        path=about,
                    ),
                )
            )
    return [make for _, make in sorted(out, key=lambda r: r[0], reverse=True)]


def reports_page(lib) -> str:
    rows = "".join(make() for make in reported(lib)[:LISTED])
    body = (
        f'<div class="listed reports">{rows}</div>'
        if rows
        else '<p class="empty">No reports yet. Your agent posts a report here after sorting files, transcribing notes or finishing another job.</p>'
    )
    return page(
        lib,
        "Reports",
        f'{trail([("Inbox", INBOX)])}<header class="head"><h1>Reports</h1></header>{body}',
        "reports",
        script=part("reports.js"),
    )
