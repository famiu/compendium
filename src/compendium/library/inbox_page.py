"""The Inbox page: the jobs under way (run.py), the files still to process, and the latest report (reports.py)."""

from __future__ import annotations

from pathlib import Path

from compendium import inbox, pdf, resolve
from compendium.dates import short
from compendium.library import run
from compendium.library.addresses import FIND, REPORTS
from compendium.library.courses import read_term, stamp
from compendium.library.reports import filed, reported, transcript
from compendium.library.teaching import plural
from compendium.library.views import ask_button, choice, choices, esc, icon, page, part, tab, tabbed


def described(files: list[Path], folder: bool) -> str:
    """What a row of the Inbox is, beside its name."""
    if folder:
        return plural(len(files), "file")
    pages = pdf.page_count(files[0]) if files[0].suffix.lower() == ".pdf" else 0
    return plural(pages, "page") if pages else files[0].suffix[1:].upper()


def chosen(about: list[dict]) -> set[str] | None:
    """The files and folders directly in the Inbox that a request to process it is for, or None for all."""
    folder, paths = f"{inbox.INBOX}/", [a["path"] for a in about]
    return {p.removeprefix(folder) for p in paths} if paths and all(p.startswith(folder) for p in paths) else None


def under_way(lib, batches: list[inbox.Batch]) -> inbox.Batch | None:
    """The batch being processed now: the latest report once the agent has begun it, and until then
    the files it was asked to process."""
    chat = lib.ask.processing()
    if not chat:
        return None
    if batches and batches[0].path.stat().st_mtime >= chat.began:
        return batches[0]
    folder, only = lib.data / inbox.INBOX, chosen(chat.events[0]["about"])
    return inbox.Batch(
        folder,
        resolve.now_in(lib.data),
        [
            inbox.Item(f.relative_to(folder).as_posix())
            for name, files in inbox.rows(lib.data).items()
            if only is None or name in only
            for f in files
        ],
    )


def waiting(lib, batches: list[inbox.Batch], now: inbox.Batch | None) -> dict[str, tuple[str, int]]:
    """Each file or folder in the Inbox that is not being processed now, by its name: its row, with why
    the last batch it was in left it there, and how many files it is."""
    busy = {i.file for i in now.items if not i.became and not i.left} if now else set()
    left = {i.file: i.left for b in reversed(batches) for i in b.items if i.became or i.left}
    out = {}
    for name, files in inbox.rows(lib.data).items():
        files = [f for f in files if f.relative_to(lib.data / inbox.INBOX).as_posix() not in busy]
        if not files:
            continue
        folder = (lib.data / inbox.INBOX / name).is_dir()
        title = f"<b>{esc(name)}</b> <small>{esc(described(files, folder))}</small>"
        if folder:
            inside = "".join(f"<li>{esc(f.relative_to(lib.data / inbox.INBOX / name).as_posix())}</li>" for f in files)
            title = f'<details class="fold"><summary>{title}</summary><ul>{inside}</ul></details>'
        reasons = dict.fromkeys(
            why for f in files if (why := left.get(f.relative_to(lib.data / inbox.INBOX).as_posix()))
        )
        why = "".join(f'<p class="why">{esc(r)}</p>' for r in reasons)
        out[name] = (
            f'<li data-path="{esc(name)}" data-version="{stamp(files)}"><div>{title}{why}</div>{ask_button(f"{inbox.INBOX}/{name}", name, " ".join(reasons)) if reasons else ""}'
            f'<button type="button" class="icon-btn needs-js" data-remove title="Delete" '
            f'aria-label="Delete {esc(name)}">{icon("delete")}</button></li>',
            len(files),
        )
    return out


def progress(lib, batch: inbox.Batch) -> tuple[str, int]:
    """A row for each file of the batch being processed, or for the files of a folder that are as far,
    and how many of its files are not done."""

    def writing(i: inbox.Item) -> bool:
        return any((typed := transcript(lib, r)) and not typed.is_file() for r in i.became)

    rows: dict[tuple, list[str]] = {}
    for i in batch.items:
        top, _, inside = i.file.partition("/")
        rows.setdefault((top if inside else i.file, tuple(i.became), i.left, writing(i)), []).append(i.file)
    out = []
    for (name, results, why, busy), files in rows.items():
        title = name if files == [name] else files[0] if len(files) == 1 else f"{name} ({plural(len(files), 'file')})"
        if busy:
            end = '<p class="writing">Being transcribed</p>'
        else:
            end = (
                "".join(f"<p>{esc(place)}: {file}</p>" for place, file, _ in (filed(lib, r) for r in results))
                or f'<p class="stayed">{esc(why or "Waiting")}</p>'
            )
        out.append(f"<li><span>{esc(title)}</span><div>{end}</div></li>")
    return "".join(out), sum(not i.became or writing(i) for i in batch.items)


def card(title: str, controls: str, body: str) -> str:
    return f'<section class="card adds"><div class="card-head"><h2>{title}</h2>{controls}</div>{body}</section>'


DELETE = choices(choice("Delete", "Take out of the Inbox", "delete", "data-remove"))
IGNORE = choice("Ignore", "No notes are coming", "ignore", 'data-class="No notes"')
TO_ADD = choices(
    choice("Missed", "You were not there", "absent", 'data-class="Missed"'),
    choice("Nothing to note", "Nothing new was covered", "blank", 'data-class="No new material"'),
    IGNORE,
)
MISSED = choices(choice("Not missed", "You were there", "attended", 'data-class="Missed" data-off'), IGNORE)


def without_notes(lib) -> list[tuple[str, str]]:
    """The tabs of the classes so far that have no notes, and of those of them the student missed,
    each with its classes, the latest first, and what to record of one."""
    now, rows = lib.addresses.now, {False: [], True: []}
    for term in lib.addresses.visible:
        record = read_term(lib, term).record
        if not record:
            continue
        for c in record.without_notes(now, now.date()):
            at = c.start if len(record.classes(c.date, c.date, [c.course.code])) > 1 else ""
            which = "".join(
                f' data-{k}="{esc(v or "")}"'
                for k, v in (
                    ("term", term.slug),
                    ("course", c.course.code),
                    ("date", c.date.isoformat()),
                    ("at", at),
                    ("name", f"{c.course.name}, {short(c.date)}"),
                )
            )
            rows[c.missed].append(
                (
                    c.date,
                    c.start or "",
                    f"<li{which}><span>{short(c.date)}</span><b>{esc(c.course.name)}</b>"
                    f'<button type="button" class="icon-btn needs-js" data-choose title="Change" aria-label="Change {esc(c.course.name)}, {short(c.date)}" '
                    f'aria-haspopup="menu" aria-expanded="false">{icon("more")}</button></li>',
                )
            )

    def classes(missed: bool, menu: str, none: str) -> tuple[str, int]:
        if not rows[missed]:
            return f'<p class="empty">{none}</p>', 0
        latest = "".join(r[2] for r in sorted(rows[missed], key=lambda r: r[:2], reverse=True))
        return f'<ul class="classes pickable">{latest}</ul>{menu}', len(rows[missed])

    return [
        tab("notes-to-add", "Notes to add", *classes(False, TO_ADD, "No notes to add.")),
        tab("missed-classes", "Missed classes", *classes(True, MISSED, "No missed classes.")),
    ]


def counted(rows: dict[str, tuple[str, int]]) -> str:
    return plural(sum(n for _, n in rows.values()), "file")


def listed(rows: dict[str, tuple[str, int]], kind: str = "") -> str:
    return f'<ul class="files{kind}">{"".join(row for row, _ in rows.values())}</ul>' if rows else ""


def files(lib) -> str:
    """The Files tab: each job under way or to come, with its files when it is of the Inbox, then the files no job is for."""
    batches, jobs, cards = inbox.batches(lib.data), lib.ask.jobs("running", "waiting") + lib.ask.jobs("queued"), []
    now = under_way(lib, batches)
    rows = waiting(lib, batches, now)
    for chat in jobs:
        if chat.job != "inbox":
            cards.append(run.card(lib, chat))
        elif chat.queued or not now:
            only = chosen(chat.events[0]["about"])
            own = {name: rows.pop(name) for name in list(rows) if only is None or name in only}
            cards.append(run.card(lib, chat, counted(own), listed(own)))
        else:
            each, left = progress(lib, now)
            cards.append(
                run.card(
                    lib, chat, f"{len(now.items) - left} of {len(now.items)} done", f'<ul class="files">{each}</ul>'
                )
            )
    add = (
        '<div class="btns needs-js"><button type="button" class="btn btn-small" data-add="files">Add files</button>'
        '<button type="button" class="btn btn-small" data-add="folder">Add folder</button></div>'
    )
    if rows:
        cards.append(
            card(
                f"{counted(rows)} waiting",
                add,
                f'{listed(rows, " pickable")}{DELETE}<div class="process needs-js"><button type="button" class="link" data-show>Show in folder</button>'
                '<button type="button" class="ask-using" title="Choose what sorts your files" aria-expanded="false" hidden></button>'
                '<span class="btns"><button type="button" class="btn btn-small" data-process="sort">Sort only</button>'
                '<button type="button" class="btn btn-primary btn-small" data-process="transcribe">Sort and transcribe</button></span></div>',
            )
        )
    else:
        cards.append(
            card("Nothing else waiting", add, "")
            if any(c.job == "inbox" for c in jobs)
            else card(
                "Nothing waiting",
                add,
                "<p>Add notes, slides or anything else from your courses.</p>"
                f'<p>Coursework mixed in with other files? <a class="link" href="{FIND}">Let your agent pick it out</a></p>',
            )
        )
    latest = next(iter(reported(lib)), None)
    return (
        "".join(cards)
        + f'<section class="reports"><div class="card-head"><h2>{"Latest report" if latest else "Reports"}</h2><a href="{REPORTS}">All reports</a></div>'
        f"{latest() if latest else ''}</section>"
    )


def inbox_page(lib) -> str:
    tabs = tabbed([tab("files", "Files", files(lib)), *without_notes(lib)])
    return page(
        lib,
        "Inbox",
        f'<header class="head"><h1>Inbox</h1></header>{tabs}{part("pick.html")}{part("inbox.html")}',
        "inbox",
        script="\n".join(part(f) for f in ("tabs.js", "run.js", "reports.js", "inbox.js")),
    )


# ---------------------------------------------------------------- what the page does


def free_name(folder: Path, name: str) -> Path:
    """Where a file added to a folder goes: under its name, numbered when that is taken."""
    path, n = folder / name, 2
    while path.exists():
        path, n = folder / f"{Path(name).stem} ({n}){Path(name).suffix}", n + 1
    return path


def folder_for(data: Path, name: str) -> Path | None:
    """The folder an added file goes in, by its path in the folder it was added with, or None when
    that is not a path of plain names in the Inbox."""
    parts = name.split("/")
    if (
        not name
        or "\\" in name
        or any(p in ("", ".", "..") or p.startswith(".") or "\0" in p or Path(p).anchor or Path(p).drive for p in parts)
    ):
        return None
    folder = data / inbox.INBOX / Path(*parts[:-1])
    if not folder.resolve().is_relative_to((data / inbox.INBOX).resolve()):  # through a link in the Inbox
        return None
    folder.mkdir(parents=True, exist_ok=True)
    return folder
