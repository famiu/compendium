"""A course's page: what is next in it, the Ask box, and its guides and practice, materials
and notes, and what Course.md says of it, a tab each."""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from compendium import dates, document, pdf, resolve
from compendium.dates import short
from compendium.library import run, teaching, views
from compendium.library.addresses import REPORTS, TermAddress
from compendium.library.ask import remarks
from compendium.library.courses import (
    DASH,
    Course,
    Item,
    Material,
    files_of,
    front_matter,
    in_order,
    is_new,
    is_pdf,
    material_mtime,
    read_term,
    stamp,
)
from compendium.library.schedule import TENTATIVE, Entry, entries, meets
from compendium.library.teaching import plural
from compendium.library.views import dot, esc, page, part, unread

CHOICES = views.choices(
    views.choice("Ask", "About what you selected", "ask", "data-do=ask"),
    views.choice("Delete", "From your compendium", "delete", "data-do=delete"),
)
FIND_FROM = 9  # a tab with this many rows has a field to find one


# ---------------------------------------------------------------- rows

# Headings that name a problem, not a topic: counted, not listed.
PROBLEM_HEADING = re.compile(r"(sample |worked )?(problem|example|exercise|question|homework)\b", re.IGNORECASE)


def note_title(i: Item) -> str:
    """A class's date or a topic, linked to its notes."""
    title, sub = (
        (dates.long(i.date, weekday=False), f"{i.date:%A}{DASH + i.label if i.label else ''}")
        if i.date
        else (i.label, "")
    )
    return (
        f'<a class="day-date" href="{esc(i.href)}"><b>{esc(title)}</b>'
        + (f"<span>{esc(sub)}</span>" if sub else "")
        + "</a>"
    )


def note_row(lib, i: Item) -> str:
    """A class's or topic's notes on its course page: its date or topic, what it covers, which
    is the transcript's top-level headings, each a link to its place in it, and the notes as
    handed in, which are all there is of a class that was only admin."""
    covered, handed_in = "", ""
    if i.rel.endswith(".md"):
        try:
            listed = lib.renderer.listed(i.rel)
        except document.BuildError:
            listed = None
        topics, problems = [], 0
        for h in listed["outline"] if listed else ():
            if h["level"] != 2:
                continue
            title = re.sub(r"\s*<em>\(.*?\)</em>", "", h["title"]).strip()  # a transcriber's remark on the heading
            if PROBLEM_HEADING.match(re.sub(r"<[^>]+>", "", title)):
                problems += 1
            else:
                topics.append(f'<a href="{esc(i.href)}#{esc(h["id"])}">{title}</a>')
        more = plural(problems, "problem") if problems else ""
        if listed is None:
            more = "Has problems to fix"
        marks = listed["marks"] if listed else 0
        if marks:
            more = DASH.join(
                x
                for x in (more, f'<a class="uncertain" href="{esc(i.href)}">{plural(marks, "place")} to check</a>')
                if x
            )
        covered = ('<span class="topics">' + "".join(topics) + "</span>" if topics else "") + (
            f'<span class="more">{more}</span>' if more else ""
        )
        path = lib.data / i.rel
        files = [f for f in resolve.note_files(path.parents[2], resolve.ORIGINALS) if f.stem == path.stem]
        if files:
            rel = resolve.main_file(files).relative_to(lib.data).as_posix()
            handed_in = f'<a href="{esc(lib.addresses.of(rel))}">Original</a>'
    else:
        covered = '<span class="more">Only course admin</span>'
    return (
        f'<li><div class="note-main">{note_title(i)}'
        + (f'<div class="covered">{covered}</div>' if covered else "")
        + "</div>"
        + (f'<p class="copies">{handed_in}</p>' if handed_in else "")
        + "</li>"
    )


def begun(events: list[dict], i: Item) -> bool:
    """Whether the agent has named the notes, by their file or date, in what it said or did."""
    words = [re.escape(Path(i.rel).stem)]
    if i.date:
        words += [rf"(?<!\d){i.date.day} {i.date:%b}", rf"{i.date:%b}[a-z]* {i.date.day}(?!\d)"]
    return bool(
        re.search(
            "|".join(words),
            "\n".join([said for _, said in remarks(events)] + [e["title"] for e in events if "step" in e]),
        )
    )


def to_transcribe(lib, course: Course, waiting: list[Item]) -> str:
    """The box of the notes with no transcript, which has the agent transcribe them, and while it
    does shows how far it is."""
    path = course.folder.relative_to(lib.data).as_posix()
    now = lib.ask.transcribing(path)
    if not now and not waiting:
        return ""
    if now:
        rows = "".join(
            f"<li>{note_title(i)}"
            + ('<span class="writing">Being transcribed</span>' if begun(now.events, i) else "")
            + "</li>"
            for i in waiting
        )
        originals, since = {f.stem for f in resolve.note_files(course.folder, resolve.ORIGINALS)}, now.began
        done = sum(
            Path(i.rel).stem in originals and (lib.data / i.rel).stat().st_mtime >= since for i in course.transcripts
        )
        return (
            f'<div class="waits at-work">{run.head(lib, now, "Transcribing", f"{done} of {done + len(waiting)} done")}'
            + (f"<ul>{rows}</ul>" if rows else "")
            + "</div>"
        )
    n = len(waiting)
    n = (f"{n} class" + "es" * (n > 1)) if all(i.date for i in waiting) else plural(n, "note")
    queued = next(
        (c for c in lib.ask.jobs("queued") if c.job == "notes" and path in (a["path"] for a in c.events[0]["about"])),
        None,
    )
    if queued:
        end = f'{run.progress(lib, queued)}<button type="button" class="btn btn-small" data-stop="{queued.path.stem}">Cancel</button>'
    else:
        end = (
            '<button type="button" class="ask-using opens-down" title="Choose what transcribes your notes" aria-expanded="false" hidden></button>'
            f'<button type="button" class="btn btn-primary btn-small" data-transcribe="{esc(path)}" data-title="{esc(course.name)}">Transcribe</button>'
        )
    last = lib.ask.transcribing(path, last=True)
    failed = (
        f'<p class="failed">Transcription failed. <a class="link" href="{REPORTS}#{last.path.stem}">See what happened</a></p>'
        if last and not queued and last.summary()["error"]
        else ""
    )
    rows = "".join(f"<li>{note_title(i)}</li>" for i in waiting)
    return (
        f'<div class="waits"><details class="fold"><summary>{n} not transcribed</summary><ul>{rows}</ul></details>'
        f'<div class="waits-do needs-js">{end}</div>{failed}</div>'
    )


def material_row(lib, course: Course, item: Material, depth: int) -> str:
    """An item of the materials as a row: a small image of its PDF's first page, or its
    format without a PDF; its name, under the folders below its group's (depth folders
    deep) when it is in one; the title its text version gives it, when that differs; its
    page count; and links to its text version and its PDF, and a button to ask about it.
    The name and the image open its PDF, else its first copy."""
    base = course.folder.relative_to(lib.data).as_posix() + "/Materials/"

    def original(c):
        return lib.addresses.of(base + "Originals/" + c)

    text_rel = base + "Transcribed/" + item.text
    shown = item.main if is_pdf(item.main) else None
    has_text = bool(item.text)
    text = lib.addresses.of(text_rel) if has_text else ""
    main = esc(original(item.main) if item.copies else text)
    sub_dirs = item.dirs[depth:]
    title, sub = (" / ".join(sub_dirs), [item.stem]) if sub_dirs else (item.stem, [])
    own = front_matter(lib.data / text_rel).get("title") if has_text else None
    if isinstance(own, str) and own.strip() and own.strip().casefold() not in (title.casefold(), item.stem.casefold()):
        sub.append(own.strip())
    if shown:
        pages = pdf.page_count(course.folder / "Materials" / "Originals" / shown)
        if pages:
            sub.append(plural(pages, "page"))
        thumb = f'<img src="{esc(original(shown))}?thumb" alt="" loading="lazy" decoding="async">'
    elif not item.copies:
        thumb = '<span class="format">Text</span>'
    else:
        thumb = f'<span class="format">{esc(Path(item.main).suffix[1:] or "file")}</span>'
    new = '<span class="new">New</span>' if is_new(course, item) else ""
    source = text_rel if has_text else base + item.source  # the file an agent reads
    links = (f'<a href="{esc(text)}">Text</a>' if text and item.copies else "") + (
        f'<a href="{esc(original(shown))}">PDF</a>' if shown else ""
    )
    return (
        f'<li class="mat" data-path="{esc(item.source)}" data-version="{stamp(files_of(course, item))}" data-file="{esc(source)}" data-title="{esc(item.stem)}" data-files="{esc(json.dumps([f.relative_to(course.folder / "Materials").as_posix() for f in files_of(course, item)]))}"><a class="thumb" href="{main}" tabindex="-1" aria-hidden="true">{thumb}</a>'
        f'<div class="mat-body"><p class="mat-name"><a class="t" href="{main}">{esc(title)}</a>{new}</p>'
        + (f'<p class="sub">{esc(DASH.join(sub))}</p>' if sub else "")
        + f'<p class="copies">{links}</p></div></li>'
    )


def materials(lib, course: Course) -> str:
    """A course's materials: the items at the top level first, then a
    group for each folder there, the one whose newest item arrived last first and open,
    the others closed, each with the items in it, then those in its folders, in natural order."""
    items = course.materials
    top = [i for i in items if not i.dirs]
    groups: dict[str, list[Material]] = {}
    for i in items:
        if i.dirs:
            groups.setdefault(i.dirs[0], []).append(i)
    order = sorted(groups, key=lambda g: max(material_mtime(course, i) for i in groups[g]), reverse=True)

    def rows(its, depth):
        return '<ul class="mats">' + "".join(material_row(lib, course, i, depth) for i in its) + "</ul>"

    parts = [rows(top, 0)] if top else []
    for n, g in enumerate(order):
        new = sum(is_new(course, i) for i in groups[g])
        parts.append(
            f'<details class="mat-group fold"{" open" if n == 0 else ""}><summary>{esc(g)}'
            f'<span class="count">{len(groups[g])}</span>' + f"{dot(new)}</summary>{rows(groups[g], 1)}</details>"
        )
    return "".join(parts)


# Each MCQ bank's progress from the MCQ Practice page's own store: the page keeps it under
# mcq-studio:v3:page-<FNV-1a hash of its decoded path> (assets/mcq-practice/scripts/boot.js,
# pageProgressKey), each question's record with its attempts.
MCQ_PROGRESS = """(() => {
  const hash = (text) => {
    let h = 2166136261;
    for (let i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 16777619); }
    return (h >>> 0).toString(36);
  };
  for (const row of document.querySelectorAll('[data-questions] > a')) {
    const total = Number(row.parentElement.dataset.questions);
    let db = null;
    try {
      db = JSON.parse(localStorage.getItem('mcq-studio:v3:page-' + hash(decodeURIComponent(new URL(row.href).pathname))));
    } catch (e) {}
    const done = db && db.records ? Object.values(db.records).filter((r) => r && r.attempts > 0).length : 0;
    if (!total || !done) continue;
    row.querySelector('.context').append(` · ${Math.min(done, total)} of ${total} practiced`);
  }
})();"""


def practice_row(lib, i: Item) -> str:
    """A file of the Practice folder: its kind, date and how much practice it holds, its title and
    what it is about. A bank's says how many questions it has, for MCQ_PROGRESS."""
    path = lib.data / i.rel
    about = teaching.describe(lib, i.rel, i.label, i.kind)
    count = "Has problems to fix" if about.broken else about.count
    questions = f' data-questions="{teaching.bank(path, path.stat().st_mtime_ns)[2]}"' if i.kind == "MCQ" else ""
    context = DASH.join(
        x for x in (esc("Quiz" if i.kind == "MCQ" else i.kind), short(i.date) if i.date else "", count) if x
    )
    return (
        f'<li class="made" data-path="{esc(i.rel.rsplit("/", 1)[1])}" data-version="{stamp([path])}" data-file="{esc(i.rel)}" data-title="{esc(i.label)}"{questions}>'
        f'<a href="{esc(i.href)}"><span class="context">{context}</span><b>{about.title}</b>'
        + (f"<small>{about.summary}</small>" if about.summary else "")
        + "</a></li>"
    )


# ---------------------------------------------------------------- the page

GENERIC = re.compile(r"\D+")  # an event named by what it is, such as Midterm, not Quiz 3


def called(e: Entry) -> str:
    """An event as a request names it: the midterm, the Final Term, Quiz 3."""
    return (
        "the " + (e.title.lower() if e.title == e.title.capitalize() else e.title)
        if GENERIC.fullmatch(e.title) and len(e.title.split()) < 3
        else e.title
    )


def starts(course: Course, ahead: Entry | None) -> list[str]:
    """What the Ask box suggests: at most three requests that fit the course now."""
    out = []
    if ahead and ahead.kind == "Deadline":
        out.append(f"Help me plan {called(ahead)}")
    elif ahead and ahead.kind != "changed":
        out.append(f"Prepare me for {called(ahead)}")
    if course.transcripts:
        last = course.transcripts[0]
        out.append(f"Teach me the class of {short(last.date)}" if last.date else f"Teach me {last.label}")
    elif course.materials:
        out.append(f"Teach me {course.materials[0].stem}")
    return out + (["Make practice questions"] if out else [])


def next_dates(found: list[Entry], chosen: str, today: dt.date) -> tuple[Entry | None, str]:
    """The next of a course's dates, or the chosen one, and the line that shows it, with the
    others folded beside it."""
    if not found:
        return None, ""
    at = next((e for e in found if chosen and e.event == chosen), found[0])
    days = (at.date - today).days
    about = [
        short(at.date) + (f" {dates.time(at.time)}" if at.time else ""),
        "today" if days <= 0 else "tomorrow" if days == 1 else f"in {days} days",
        *at.about[0 if at.kind == "changed" else 1 :],
    ]
    title = "Class" if at.kind == "changed" else at.title
    rows = "".join(
        f'<li><a href="{esc(e.href)}">{esc("Class" if e.kind == "changed" else e.title)}</a> <span>{short(e.date)}'
        + (f" {dates.time(e.time)}" if e.time else "")
        + "</span></li>"
        for e in found
    )
    return at, (
        f'<div class="next"><p><b>{esc(title)}</b> <span>{DASH.join(about)}</span>{TENTATIVE if at.tentative else ""}</p>'
        + (f'<details class="more"><summary>All dates</summary><ul>{rows}</ul></details>' if len(found) > 1 else "")
        + (f'<p class="details">{esc(at.details)}</p>' if at.details else "")
        + "</div>"
    )


def about(path: Path) -> str:
    """The course's Course.md as HTML, without raw HTML in it."""
    from markdown_it import MarkdownIt

    text = path.read_text(encoding="utf-8-sig", errors="replace")
    text = document.FRONT.sub("", text)
    text = re.sub(r"\A\s*# [^\n]*\n", "", text)  # its title is the course's name, the page's heading
    return MarkdownIt("commonmark", {"html": False}).enable("table").render(text)


def tab(key: str, title: str, body: str, count: int = 0, new: int = 0) -> tuple[str, str]:
    """A tab and its section. One with many rows has a field to find one of them."""
    return views.tab(key, title, find(title, count) + body, count, new)


def find(title: str, count: int) -> str:
    return (
        f'<input type="search" class="input find needs-js" placeholder="Find" aria-label="Find in {title.lower()}">'
        if count >= FIND_FROM
        else ""
    )


def course_page(lib, at: TermAddress, folder: str, chosen: str = "") -> str | None:
    """The page of the course in a folder. chosen names the event to show as its next
    (schedule.event_key)."""
    term = read_term(lib, at)
    course = next((c for c in term.courses if c.folder.name == folder), None)
    if not course:
        return None
    now, rec = lib.addresses.now, course.record
    home = "/" if lib.addresses.visible == [at] else at.href
    kicker = [f'<a href="{esc(home)}">{esc(term.name)}</a>'] + [
        f"<span>{esc(x)}</span>" for x in (course.code, f"Section {rec.section}" if rec and rec.section else "") if x
    ]
    siblings = [
        c for c in term.courses if c is not course and rec and c.record and rec.group and c.record.group == rec.group
    ]
    meta = [esc(x) for x in (course.teacher, meets(term, course, now.date())) if x] + [
        f'Studied with <a class="text-link" href="{esc(c.href)}">{esc(c.name)}</a>' for c in siblings
    ]
    if rec and rec.grade:
        meta.append(f'Grade <span class="grade">{esc(rec.grade)}</span>')
    ahead, line = None, ""
    if rec and term.record:
        found = [
            e
            for e in entries([term], now)
            if course.code in e.codes and not e.over and e.kind not in ("class", "Closure", "Note")
        ]
        ahead, line = next_dates(found, chosen, now.date())
    head = (
        f'<header class="head"><p class="kicker">{"".join(kicker)}</p><h1>{esc(course.name)}</h1>'
        + (f'<p class="meta">{"".join(f"<span>{m}</span>" for m in meta)}</p>' if meta else "")
        + line
        + "</header>"
    )
    tabs = []
    if course.practice:
        tabs.append(
            tab(
                "practice",
                "Study",
                f'<ul class="pickable" data-what="practice">{"".join(practice_row(lib, i) for i in course.practice)}</ul>',
                len(course.practice),
            )
        )
    if course.materials:
        tabs.append(
            tab(
                "materials",
                "Materials",
                f'<div class="pickable" data-what="materials">{materials(lib, course)}</div>',
                len(course.materials),
                sum(is_new(course, i) for i in course.materials),
            )
        )
    if count := len(course.transcripts + course.waiting):
        admin = term.record.admin_only(rec) if rec and term.record else ()
        waiting = [i for i in course.waiting if i.date not in admin]
        rows = [note_row(lib, i) for i in in_order(course.transcripts + [i for i in course.waiting if i.date in admin])]
        tabs.append(
            views.tab(
                "notes",
                "Notes",
                to_transcribe(lib, course, waiting)
                + find("Notes", len(rows))
                + f'<ol class="notes">{"".join(rows)}</ol>',
                count,
            )
        )
    if (course.folder / "Course.md").is_file():
        tabs.append(tab("about", "About", f'<div class="prose">{about(course.folder / "Course.md")}</div>'))
    suggested = starts(course, ahead)
    asks = "".join(
        f'<button type="button" class="start" data-ask-new data-fill="{esc(t)}">{esc(t)}</button>' for t in suggested
    )
    box = f'<p class="starts needs-js">{asks}</p>' if asks else ""
    body = (
        head
        + unread(term)
        + box
        + (
            views.tabbed(tabs) + CHOICES + part("pick.html")
            if tabs
            else '<p class="empty">No materials, guides or notes yet.</p>'
        )
    )
    return page(
        lib,
        course.name,
        body,
        "home",
        script=part("tabs.js") + "\n" + part("run.js") + "\n" + part("course.js") + "\n" + MCQ_PROGRESS,
        subject={"path": course.folder.relative_to(lib.data).as_posix(), "title": course.name, "starts": suggested},
    )
