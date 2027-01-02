"""Changes a term as a whole: its name, dates and courses and when they meet, in Term.yaml and in the
names of its folders.

view() is a term as a form shows it, with its weekly classes as they are now, and changed() the record
that a filled-in form makes of it. write() puts that on disk: it renames the folders whose names change,
writes Term.yaml and makes the folders new courses need. All of them raise Refused, with why, before
anything is changed.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import itertools
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from compendium import edits, folders, inbox, records, resolve
from compendium.dates import short, times
from compendium.resolve import DAYS, Slot

START = dt.date.min  # stands for the start of the term, in what follows
HEAD = "# Format: compendium skill, references/term.schema.json\n"
TIME = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.I)  # what Windows calls its devices
RENAMING = Path(".compendium/renaming.json")  # what write() is doing to the folders, while it does
RECORDED = {
    "Cancelled": "a cancelled class",
    "Moved": "a moved class",
    "Changed": "a changed class",
    "Missed": "a missed class",
}


class Refused(Exception):
    """Why nothing was changed, for the student. at is the field of the form it is about: its name, or for one of a
    course "name:" and the course's name, or "code:" and its code."""

    def __init__(self, message: str, at: str = ""):
        super().__init__(message)
        self.at = at


# ---------------------------------------------------------------- the form's side


@dataclass
class Time:
    """Classes at one time and place, on one or more weekdays."""

    days: list[int]
    start: str
    end: str
    room: str = ""
    was: int | None = None  # which of the course's times this was before
    gone: bool = False
    since: dt.date = START  # when what changed takes effect

    def slots(self) -> list[Slot]:
        return [] if self.gone else [Slot(d, self.start, self.end, self.room or None) for d in sorted(set(self.days))]


@dataclass
class Taken:
    """A course as the form gives it."""

    code: str
    name: str
    was: str = ""  # its code before, "" for a new one
    times: list[Time] = field(default_factory=list)
    since: dt.date = START  # of a new one
    dropped: dt.date | None = None
    unplanned: list[dt.date] = field(default_factory=list)  # the days of coming changes that are taken out


@dataclass
class Filled:
    name: str
    number: int
    first: dt.date | None
    last: dt.date | None
    courses: list[Taken]


def grouped(slots: list[Slot]) -> list[Time]:
    """The classes of every week, those at one time and place together."""
    out: dict[tuple, Time] = {}
    for s in slots:
        if s.every == 1:
            out.setdefault((s.start, s.end, s.room), Time([], s.start, s.end, s.room or "")).days.append(s.day)
    return [Time(t.days, t.start, t.end, t.room, n) for n, t in enumerate(out.values())]


def spoken(slots: list[Slot]) -> str:
    """Weekly classes in words."""
    every = [
        ", ".join(DAYS[d] for d in t.days) + f" {times(t.start, t.end)}" + (f", {t.room}" if t.room else "")
        for t in grouped(slots)
    ]
    return "; ".join(every + [rhythm(s) for s in slots if s.every > 1]) or "no classes"


def rhythm(s: Slot) -> str:
    since = f" from {short(s.since)}" if s.since else ""
    return f"Every {s.every} weeks{since}, {times(s.start, s.end)}" + (f", {s.room}" if s.room else "")


def standing(term: resolve.Term, today: dt.date) -> dt.date:
    """The day whose weekly classes the form shows: today, or the term's day nearest to it."""
    if term.first_class is None:
        return dt.date.max
    return max(term.first_class, min(today, term.last_class or today))


def unused(term: resolve.Term, raw: dict, code: str) -> bool:
    """Whether nothing is filed for a course or recorded of it but its classes."""
    course = term.courses[code]
    names = [c for e in raw.get("events", []) if e["scope"] != "All" for c in e["scope"]] + [
        x["course"] for x in raw.get("exceptions", [])
    ]
    folder = term.dir / course.folder
    return (
        not course.grade
        and code not in names
        and not any(f.is_symlink() or (f.is_file() and f.name != ".gitkeep") for f in folder.glob("**/*"))
    )


def view(term: resolve.Term, raw: dict, today: dt.date) -> list[dict]:
    """A term's courses for the form."""
    at, out = standing(term, today), []
    for code, c in term.courses.items():
        pieces, now = timeline(c), c.slots_on(at)
        out.append(
            {
                "code": code,
                "name": c.name,
                "times": [{"days": t.days, "start": t.start, "end": t.end, "room": t.room} for t in grouped(now)],
                "kept": [rhythm(s) for s in now if s.every > 1],
                "planned": [{"date": str(d), "text": spoken(slots)} for d, slots in pieces if d > at],
                "added": str(c.added or ""),
                "dropped": str(c.dropped or ""),
                "unused": unused(term, raw, code),
            }
        )
    return out


# ---------------------------------------------------------------- when a course meets

Pieces = list[tuple[dt.date, list[Slot]]]  # each from its day until the next one's


def timeline(c: resolve.Course) -> Pieces:
    days = [START, *sorted({when for when, kind, _ in c.changes if kind in ("Slots", "Slot")})]
    return [(d, c.slots_on(d)) for d in days]


def slots_at(pieces: Pieces, d: dt.date) -> list[Slot]:
    return next(slots for start, slots in reversed(pieces) if start <= d)


def reshaped(pieces: Pieces, at: dt.date, changes: list[tuple[list[Slot], list[Slot], dt.date]], name: str) -> Pieces:
    """The pieces with each change made: classes, as they were on the day at, what they become and from when.
    Where those classes were still others, the course's classes as on that day take their place."""
    out, now = [], slots_at(pieces, at)
    for d in sorted({d for d, _ in pieces} | {since for *_, since in changes}):
        slots, apply = slots_at(pieces, d), [(old, new) for old, new, since in changes if since <= d]
        if d <= at and any(s not in slots for old, _ in apply for s in old):
            slots = now
        for old, new in apply:
            if all(s in slots for s in old):
                slots = [s for s in slots if s not in old] + [s for s in new if s not in slots or s in old]
        out.append((d, sorted(slots, key=lambda s: (s.day, s.start))))
    for old, _, since in changes:
        if since > at and old and not all(s in slots_at(pieces, since) for s in old):
            raise Refused(
                f"{name} already has other classes from {short(max(d for d, _ in pieces if d <= since))}. Remove that change first."
            )
    return out


# ---------------------------------------------------------------- the record


def code_for(name: str, taken: set[str]) -> str:
    """A short code for a course the university gives none, from its name."""
    code = "".join(re.sub(r"\W", "", w)[:4] for w in name.split()[:3]).upper() or "COURSE"
    return next(c for c in [code, *(f"{code}{n}" for n in range(2, 1000))] if c not in taken)


def dated(raw: dict, first, last) -> dict:
    """The record with other first and last days of classes, None for one that is not known."""
    return {k: v for k, v in raw.items() if k not in ("first_class", "last_class")} | {
        k: str(v) for k, v in (("first_class", first), ("last_class", last)) if v
    }


def changed(raw: dict, term: resolve.Term | None, filled: Filled, today: dt.date) -> tuple[dict, dict[str, str]]:
    """The record of a term, {} and None for a new one, as the form makes it, and the code each course
    that stays had with the one it has now."""
    first, last = filled.first, filled.last
    if last and not first:
        raise Refused("The first day of classes is missing.", "first")
    if first and last and last <= first:
        raise Refused("The last day of classes must be after the first.", "last")
    out = dated(raw, first, last) | {"name": filled.name, "number": str(filled.number)}
    entries, changes = {c["code"]: c for c in raw.get("courses", [])}, list(raw.get("changes", []))
    kept, codes, renamed, fresh = [], set(), {}, []

    def of_course(code: str, kinds: tuple[str, ...]) -> list[dict]:
        return [c for c in changes if c["course"] == code and c["kind"] in kinds]

    def within(d: dt.date) -> dt.date:
        if first and not first <= d <= (last or d):
            raise Refused(f"{short(d, True)} is not between the first and the last day of classes.")
        return START if d == first else d

    for c in filled.courses:
        code = "".join(c.code.split()) or c.was
        if not c.name:
            if not code and not any(t.days or t.start or t.end or t.room for t in c.times):
                continue  # a course that was never filled in
            raise Refused(f"The name of {code} is missing." if code else "The name of a course is missing.")
        code = code or code_for(c.name, codes | {"".join(o.code.split()) for o in filled.courses})
        if code in codes:
            raise Refused(f"Two courses have the code {code}.", f"code:{code}")
        codes.add(code)
        for t in c.times:
            if not t.gone:
                checked(t, c.name)
        if c.was:
            entry = entries.get(c.was)
            if entry is None or term is None:
                raise edits.Changed("The courses changed just now, so nothing was saved. Reload the page.")
            course, at = term.courses[c.was], standing(term, today)
            entry, renamed[c.was] = entry | {"code": code, "name": c.name}, code
            pieces = [p for p in timeline(course) if p[0] not in c.unplanned]
            old = grouped(slots_at(pieces, at))
            if any(t.was is not None and t.was >= len(old) for t in c.times):
                raise edits.Changed("The courses changed just now, so nothing was saved. Reload the page.")
            moves = [
                (
                    old[t.was].slots() if t.was is not None else [],
                    t.slots(),
                    within(t.since) if t.since != START else START,
                )
                for t in c.times
                if t.was is None or t.slots() != old[t.was].slots()
            ]
            if moves or c.unplanned:
                new = reshaped(pieces, at, moves, c.name)
                set_slots(entry, new[0][1])
                had = of_course(c.was, ("Slots", "Slot"))
                changes = [x for x in changes if x not in had]
                for (_, before), (d, slots) in itertools.pairwise(new):
                    if slots != before:
                        placed(
                            changes, {"date": str(d), "course": c.was, "kind": "Slots", "slots": list(map(str, slots))}
                        )
            was = next(iter(of_course(c.was, ("Dropped",))), None)
            if str(c.dropped or "") != (was["date"] if was else ""):
                changes = [x for x in changes if x is not was]
                if c.dropped:
                    within(c.dropped)
                    if course.added and c.dropped < course.added:
                        raise Refused(f"The last day in {c.name} is before the first, {short(course.added)}.")
                    placed(changes, {"date": str(c.dropped), "course": c.was, "kind": "Dropped"})
        else:
            entry = {"code": code, "name": c.name}
            if c.since != START and within(c.since) != START:
                fresh.append({"date": str(c.since), "course": code, "kind": "Added"})
            set_slots(
                entry, sorted({str(s): s for t in c.times for s in t.slots()}.values(), key=lambda s: (s.day, s.start))
            )
        kept.append(entry)
    for code in entries.keys() - renamed.keys():
        if term and not unused(term, raw, code):
            raise Refused(
                f"{term.courses[code].name} has notes, files or dates of its own, so it cannot be deleted. Drop it instead."
            )
        changes = [c for c in changes if c["course"] != code]
    order = list(entries)
    out["courses"] = sorted(
        kept, key=lambda e: next((order.index(w) for w, now in renamed.items() if now == e["code"]), len(order))
    )

    def now(code: str) -> str:
        return renamed.get(code, code)

    if any(now(code) != code for code in renamed):
        changes = [c | {"course": now(c["course"])} for c in changes]
        for part, change in (
            ("events", lambda e: e if e["scope"] == "All" else e | {"scope": list(map(now, e["scope"]))}),
            ("exceptions", lambda x: x | {"course": now(x["course"])}),
        ):
            if part in out:
                out[part] = list(map(change, out[part]))
    for change in fresh:
        placed(changes, change)
    if changes or "changes" in raw:
        out["changes"] = changes
    if not first:
        for part in ("changes", "events", "exceptions"):
            if out.get(part):
                raise Refused("The first day of classes is missing.", "first")
            out.pop(part, None)
    if term and out.get("events"):
        out["events"] = apart(term.dir, out, today)
    return out, renamed


def apart(folder: Path, record: dict, today: dt.date) -> list[dict]:
    """The events of a record, of which a coming one in class stays on its day by itself when its courses have no class then any more."""
    term = resolve.load(folder, record)

    def alone(e: dict) -> bool:
        d = resolve.date(e["date"])
        return bool(e.get("in_class")) and d >= today and not term.classes(d, d, e["scope"])

    return [{k: v for k, v in e.items() if k != "in_class"} if alone(e) else e for e in record["events"]]


def checked(t: Time, name: str) -> None:
    if not TIME.fullmatch(t.start) or not TIME.fullmatch(t.end):
        raise Refused(f"Give the start and end of each class of {name}, such as {times('09:00', '10:30')}.")
    if t.start >= t.end:
        raise Refused(f"A class of {name} must end after it starts: {times(t.start, t.end)}.")
    if not t.days:
        raise Refused(f"Choose the days of the class of {name} at {times(t.start, t.end)}.")


def set_slots(entry: dict, slots: list[Slot]) -> None:
    """Give a course's entry its weekly classes. Those it had stay in their place, and a new one takes that of one that goes."""
    had = list(map(resolve.slot, entry.get("slots", [])))
    new = [s for s in slots if s not in had]
    order = [s if s in slots else new.pop(0) if new else None for s in had] + new
    entry.pop("slots", None)
    if slots:
        entry["slots"] = [str(s) for s in order if s]


def placed(changes: list[dict], change: dict) -> None:
    """Add a change after those of its day and before."""
    at = next((n for n, c in enumerate(changes) if c["date"] > change["date"]), len(changes))
    changes.insert(at, change)


# ---------------------------------------------------------------- on disk


def version(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()[:16]


def same(name: str) -> str:
    """The name as a file system that does not tell capitals or the two ways to write an accent apart sees it."""
    return unicodedata.normalize("NFC", name).casefold()


def nameable(name: str) -> bool:
    """Whether every system takes this as a folder's name."""
    return bool(name) and not RESERVED.fullmatch(name) and len(name.encode()) <= 240


def undo(done: list[tuple[Path, Path]], made: list[Path]) -> bool:
    """Take renamings, in the order they were made, and new folders back; whether all could be."""
    whole = True
    for a, b in reversed(done):
        try:
            if b.exists() and not a.exists():
                b.rename(a)
        except OSError:
            whole = False
    for folder in made:
        clear(folder)
    return whole


def recover(data: Path) -> bool:
    """Finish a renaming that was cut off once Term.yaml was written, and else undo it. Whether there was one."""
    path = data / RENAMING
    if not path.is_file():
        return False
    told = json.loads(path.read_bytes())
    folder, target, moves = data / told["folder"], data / told["target"], [(a, b) for a, b in told["moves"]]
    record = target / "Term.yaml"
    if record.is_file() and version(record.read_bytes()) == told["version"]:
        follow(data, folder, target, moves)
    elif not undo(
        [(folder / a, folder / b) for a, b in moves] + [(folder, target)] * (folder != target),
        [folder / n for n in told["made"]],
    ):
        raise OSError("a folder is in use")
    path.unlink()
    return True


def misfit(raw: dict, error: str) -> str:
    """What across the record no longer fits, for the student."""
    m = re.match(r"(changes|events|exceptions)\[(\d+)\]", error)
    if not m:
        return f"This does not fit what Term.yaml holds: {error}."
    entry = raw[m[1]][int(m[2])]
    day, names = short(resolve.date(entry["date"]), True), {c["code"]: c["name"] for c in raw["courses"]}
    course = names.get(entry.get("course", ""), "")
    what = (
        f"“{entry['title']}”"
        if m[1] == "events"
        else "a change to the schedule"
        if m[1] == "changes"
        else RECORDED.get(entry["kind"], f"“{entry['kind']}”")
    )
    return f"{'Compendium has ' if m[1] == 'events' else 'Compendium has recorded '}{what}{f' of {course}' if course else ''} on {day}, which would no longer fit. Choose other days, or ask your agent to correct it."


def set_last_day(data: Path, term: resolve.Term, day: dt.date) -> None:
    """Record the last day of a term's classes. Raises Refused."""
    if term.first_class and day <= term.first_class:
        raise Refused("The last day of classes must be after the first.")
    raw = (term.dir / "Term.yaml").read_bytes()
    record = resolve.loads(raw.decode("utf-8"))
    write(
        data,
        term.dir,
        raw,
        dated(record, record.get("first_class"), day),
        {c["code"]: c["code"] for c in record["courses"]},
        True,
    )


def write(data: Path, folder: Path | None, raw: bytes, want: dict, codes: dict[str, str], busy: bool) -> Path:
    """Put a term's record on disk in place of raw, which its folder's Term.yaml held (None and b"" for a new
    term), and give its folder. codes is what changed() gave with the record, and busy whether an agent is at
    work, so that no folder may be renamed."""
    templates = folders.folder_templates(data)
    if errors := records.schema_errors(want, "term.schema.json"):
        raise Refused(f"This does not fit in Term.yaml: {errors[0]}.")
    for number, other in folders.term_dirs(data):
        if other == folder or not (other / "Term.yaml").is_file():
            continue
        try:
            name = resolve.read(other / "Term.yaml")["name"]
        except Exception:  # its own page says what is wrong
            name = other.name
        if str(number) == want["number"]:
            raise Refused(f"{name} already has this number.", "number")
        if same(name) == same(want["name"]):
            raise Refused(f"There is already a {name}.", "name")
    target = data / "Terms" / folders.file_name(folders.render(templates["term"], folders.TERM_FIELDS, want))
    if folders.template_pattern(templates["term"], folders.TERM_FIELDS).fullmatch(target.name) is None or not nameable(
        target.name
    ):
        raise Refused(f"“{want['name']}” cannot name a folder.", "name")
    old = resolve.loads(raw.decode("utf-8")) if raw else {"courses": []}
    now = {c["code"]: folders.course_folder(templates["course"], c) for c in want["courses"]}
    had = {c["code"]: folders.course_folder(templates["course"], c) for c in old["courses"]}
    names: dict[str, str] = {}
    for c in want["courses"]:
        name = now[c["code"]]
        if not nameable(name):
            raise Refused(
                f"“{c['name']}” is too long for the name of a folder."
                if len(name) > 40
                else f"“{c['name']}” cannot name a folder.",
                f"name:{c['name']}",
            )
        if other := names.get(same(name)):
            raise Refused(
                f"Two courses are called {name}."
                if other == c["name"]
                else f"{c['name']} and {other} would have the same folder, {name}.",
                f"name:{c['name']}",
            )
        names[same(name)] = c["name"]
    before = set(records.entry_errors(folder, old)) if folder and raw else set()
    if new := [e for e in records.entry_errors(target, want) if e not in before]:
        raise Refused(misfit(want, new[0]))
    text = edits.edited(raw.decode("utf-8") or HEAD, want, resolve.loads, "Term.yaml").encode("utf-8")

    moves = []
    if folder:
        moves = in_turn(
            folder, [(had[a], now[b]) for a, b in codes.items() if had[a] != now[b] and (folder / had[a]).is_dir()]
        )
        if (moves or target != folder) and busy:
            raise Refused(
                "An agent is at work in your compendium, so nothing can be renamed now. Try again once it is done."
            )
    if (
        target != folder
        and target.exists()
        and (not folder or not target.samefile(folder))
        and (folder or (target / "Term.yaml").exists())
    ):
        raise Refused(f"Terms already has a folder called {target.name}.")
    if folder and (folder / "Term.yaml").read_bytes() != raw:
        raise edits.Changed("Term.yaml changed just now, so nothing was saved. Try again.")
    there = folder or target
    renames = [(there / a, there / b) for a, b in moves] + ([(there, target)] if target != there else [])
    fresh, here = not there.exists(), {same(f.name): f for f in there.iterdir()} if there.is_dir() else {}
    for name in now.values():
        if same(name) in here and not here[same(name)].is_dir():
            raise Refused(f"There is already a file called {name} in {there.name}.")
    made, note = [n for n in now.values() if same(n) not in here.keys() | {same(b) for _, b in moves}], data / RENAMING
    done: list[tuple[Path, Path]] = []
    try:
        if renames:
            edits.save(
                (
                    note,
                    note.read_bytes() if note.is_file() else b"",
                    json.dumps(
                        {
                            "folder": there.relative_to(data).as_posix(),
                            "target": target.relative_to(data).as_posix(),
                            "moves": moves,
                            "made": made,
                            "version": version(text),
                        }
                    ).encode(),
                )
            )
        for a, b in renames:
            try:
                a.rename(b)
            except OSError:
                raise Refused(
                    "A folder could not be renamed. Close the programs that have files of it open, then try again."
                ) from None
            done.append((a, b))
        for name in now.values():
            notes = target / name / "Class Notes"
            (notes / "Originals").mkdir(parents=True, exist_ok=True)
            (notes / "Transcribed").mkdir(exist_ok=True)
            (notes / "Transcribed" / ".gitkeep").touch()
        edits.save((target / "Term.yaml", raw, text))
    except (OSError, Refused, edits.Changed):
        if undo(done, [there / n for n in made]):
            note.unlink(missing_ok=True)
        if fresh:
            clear(target)
        raise
    for code in had.keys() - codes.keys():
        if same(had[code]) not in names:
            clear(target / had[code])
    if renames:
        follow(data, there, target, moves)
        note.unlink(missing_ok=True)
    return target


def in_turn(folder: Path, moves: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """The moves in an order in which each new name is free."""
    here, left, out = {same(f.name) for f in folder.iterdir()}, list(moves), []
    while left:
        move = next((m for m in left if same(m[1]) not in here - {same(m[0])}), None)
        if move is None:
            raise Refused(f"There is already a folder called {left[0][1]} in {folder.name}.")
        left.remove(move)
        out.append(move)
        here = here - {same(move[0])} | {same(move[1])}
    return out


def clear(folder: Path) -> None:
    """Remove a course's folder that holds nothing but what write() made in it."""
    (folder / "Class Notes" / "Transcribed" / ".gitkeep").unlink(missing_ok=True)
    for path in (*sorted(folder.glob("**/"), reverse=True), folder):
        with contextlib.suppress(OSError):  # it holds something, or is gone already
            path.rmdir()


def sources(text: str) -> list[tuple[str, int, int]]:
    """Each source in a text's front matter, one or a list of them, with where it starts and ends in the text."""
    front = re.match(r"\ufeff?---\r?\n(.*?\n)---", text, re.S)
    if not front:
        return []
    try:
        top = yaml.compose(front[1], Loader=yaml.SafeLoader)
    except yaml.YAMLError:
        return []
    out = []
    for key, value in top.value if isinstance(top, yaml.MappingNode) else []:
        if key.value != "source":
            continue
        for node in value.value if isinstance(value, yaml.SequenceNode) else [value]:
            if isinstance(node, yaml.ScalarNode):
                start, end = (front.start(1) + mark.index for mark in (node.start_mark, node.end_mark))
                out.append((node.value, start, start + len(text[start:end].rstrip())))
    return out


def read_text(path: Path) -> tuple[bytes, str]:
    raw = path.read_bytes()
    return raw, raw.decode("utf-8", errors="surrogateescape")


def resource(path: Path, old: str, new: str) -> None:
    """Give the sources in a text's front matter the new name of its course's folder."""
    raw, text = read_text(path)
    named = [s for s in sources(text) if s[0].startswith(f"{old}/")]
    for source, start, end in reversed(named):
        text = text[:start] + json.dumps(new + source.removeprefix(old), ensure_ascii=False) + text[end:]
    if named:
        edits.save((path, raw, text.encode("utf-8", errors="surrogateescape")))


def texts(folder: Path) -> list[Path]:
    """The transcripts and text versions in a course's folder."""
    return [
        *(folder / "Class Notes" / "Transcribed").glob("*.md"),
        *(folder / "Materials" / "Transcribed").glob("**/*.md"),
    ]


def catch_up(term: resolve.Term) -> None:
    """Follow the courses' folders that were renamed outside the site. The sources of the texts in them give the
    old names: one that the term has no folder of, or one that another course has now, when the source is in the
    text's own course."""
    here, moves = {f.name for f in term.dir.iterdir()}, set()
    for course in term.courses.values():
        folder = term.dir / course.folder
        for path in texts(folder):
            try:
                named = [source.partition("/") for source, _, _ in sources(read_text(path)[1])]
            except OSError:  # a broken link
                continue
            moves |= {
                (old, course.folder)
                for old, _, rest in named
                if old != course.folder
                and rest.startswith(("Class Notes/", "Materials/"))
                and (old not in here or (folder / rest).is_file())
            }
    if moves:
        follow(term.dir.parent.parent, term.dir, term.dir, sorted(moves))


def follow(data: Path, folder: Path, target: Path, moves: list[tuple[str, str]]) -> None:
    """Give the new names to what names a renamed folder: the source of each transcript and text version,
    and the reports of the Inbox."""
    for old, new in moves:
        for path in texts(target / new):
            try:
                resource(path, old, new)
            except (OSError, edits.Changed) as e:  # the others still follow
                print(f"{path}: its source keeps the old name: {e}", file=sys.stderr)
    places = [
        (f"{folder.relative_to(data).as_posix()}/{old}/", f"{target.relative_to(data).as_posix()}/{new}/")
        for old, new in moves
    ] + [(f"{folder.relative_to(data).as_posix()}/", f"{target.relative_to(data).as_posix()}/")]
    with inbox.alone(data):
        for batch in inbox.batches(data):
            changed = False
            for item in batch.items:
                became = [
                    next((new + b.removeprefix(old) for old, new in places if b.startswith(old)), b)
                    for b in item.became
                ]
                changed, item.became = changed or became != item.became, became
            if changed:
                batch.save()
