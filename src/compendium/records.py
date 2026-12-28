"""Check, report on and publish the term records (Term.yaml).

Usage: compendium term COMMAND [DIR] [options]

Commands taking a term folder:
  new            print a skeleton Term.yaml for the folder (writes nothing)
  check          validate Term.yaml against the schema and across entries,
                 its grades against Degree.yaml's, and the compendium folder's
                 Degree.yaml and .compendium/config.yaml
  gaps           the classes that are over and have no notes filed, and notes dated
                 on a day with no class
  backlog        filed notes with no transcript, except those marked Admin only
  scaffold       create each course's Class Notes/Originals and Class Notes/Transcribed/.gitkeep
  classes, schedule, events
                 classes, weekly schedules and events in a date range, with
                 options of their own (`compendium term classes --help`)

Commands taking the compendium folder (default: the one holding the working directory):
  active         the terms under way today: those that have started and whose
                 classes or dated assessments are not over. When there is none, the
                 next to start (upcoming), or else the latest past one (archive)
  ics            print the calendar of the latest two terms with classes
                 (a Term.yaml with first_class), and of any other under way, or
                 write it to the file --out names. A term without last_class has its
                 dated events in it and not its classes, and is named
  publish        upload the calendar to the secret gist calendar.gist names in
                 .compendium/config.yaml if it changed; with --init, create
                 the gist, set calendar.gist to it and print the address

The formats are described in the skill's references/term.schema.json,
degree.schema.json and config.schema.json; resolve.py works out classes,
schedules and events from Term.yaml. These commands never write
Term.yaml, and only publish --init writes the config. gaps, backlog, scaffold, ics and publish validate first
and stop on errors; gaps says when the term has no classes (no first_class). It
covers dates up to --until (default: today in the time zone of Degree.yaml).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from compendium import REFERENCES, config, folders, ical, loaders, resolve
from compendium.grades import Scale
from compendium.resolve import DAYS, NO_NOTES, Course, Term

SCAFFOLD = " (run scaffold)"


def parse_date(s: str) -> dt.date:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        raise argparse.ArgumentTypeError(f"bad date {s!r}, expected YYYY-MM-DD")
    return dt.date.fromisoformat(s)


# ---- check ----------------------------------------------------------------


def where(path) -> str:
    out = ""
    for p in path:
        out += f"[{p}]" if isinstance(p, int) else f".{p}" if out else str(p)
    return out or "top level"


def schema_errors(raw, schema: str | dict) -> list[str]:
    """How raw breaks a schema, or the one in the skill's references/ of that name."""
    import jsonschema
    from jsonschema.exceptions import best_match

    validator = jsonschema.Draft202012Validator(
        json.loads((REFERENCES / schema).read_text(encoding="utf-8")) if isinstance(schema, str) else schema
    )
    out = []
    for e in sorted(validator.iter_errors(raw), key=lambda e: list(map(str, e.absolute_path))):
        if e.context:
            e = best_match(e.context)
        message = "not allowed for this kind" if e.validator == "not" and e.validator_value == {} else e.message
        out.append(f"{where(e.absolute_path)}: {message}")
    return out


def read_checked(path: Path, schema: str) -> tuple[dict | None, list[str]]:
    """Read a YAML record and validate it against its schema."""
    if not path.is_file():
        return None, [f"{path}: missing"]
    try:
        raw = resolve.read(path)
    except yaml.YAMLError as e:
        return None, [f"{path}: {loaders.problem(e)}"]
    errors = [f"{path}: {e}" for e in schema_errors(raw, schema)]
    return (None if errors else raw), errors


def read_degree(data_dir: Path) -> tuple[dict | None, list[str]]:
    """Read and validate the compendium folder's Degree.yaml, its time zone included."""
    raw, errors = read_checked(data_dir / "Degree.yaml", "degree.schema.json")
    if raw and not errors:
        try:
            ZoneInfo(raw["timezone"])
        except Exception:
            raw, errors = None, [f"{data_dir / 'Degree.yaml'}: timezone: unknown time zone {raw['timezone']!r}"]
    return raw, errors


def entry_errors(term_dir: Path, raw: dict) -> list[str]:
    """What is wrong across the courses' classes and the changes, events and exceptions of a term's
    record that is valid by itself. Each error names its entry first."""
    term, whole, errors = resolve.load(term_dir, raw), resolve.load(term_dir, raw, whole=True), []
    err = errors.append
    for p in term.courses.values():
        for s in p.slots + [
            s
            for _, kind, value in p.changes
            if kind in ("Slot", "Slots")
            for s in (value if kind == "Slots" else [value])
        ]:
            if s.start >= s.end:
                err(f"{p.code}: slot '{s}' must end after it starts")
            if s.since and s.since.weekday() != s.day:
                err(f"{p.code}: slot '{s}': {s.since} is not a {DAYS[s.day]}")
        for when, kind, value in p.changes:
            if kind == "Slot" and sum(s.day == value.day for s in p.slots_on(when - dt.timedelta(days=1))) > 1:
                err(
                    f"{p.code}: Slot change on {when}: it has several classes on {DAYS[value.day]}, so give all its slots (Slots)"
                )

    end = term.last_class or dt.date.max

    def in_term(d: dt.date) -> bool:
        return term.first_class is not None and term.first_class <= d <= end

    def regular(p: Course, d: dt.date) -> list[str]:
        """When the weekly classes of a date start."""
        return (
            [s.start for s in p.slots_on(d) if s.on(d)]
            if p.active(d) and in_term(d) and not term.closed(p.code, d)
            else []
        )

    def dropped(code: str, d: dt.date) -> bool:
        """Whether d is after a course was dropped, so that what is recorded of it then is left out."""
        p = term.courses[code]
        return bool(p.dropped and d > p.dropped)

    # Changes.
    prev = None
    seen: set[tuple[str, str]] = set()
    for i, c in enumerate(raw.get("changes", [])):
        label, d = f"changes[{i}]", resolve.date(c["date"])
        if c["course"] not in term.courses:
            err(f"{label}: {c['course']} is not a course taken this term")
            continue
        if prev and d < prev:
            err(f"{label}: changes must be in date order")
        prev = d
        if not in_term(d):
            err(f"{label}: date is outside the term")
        if c["kind"] in ("Added", "Dropped"):
            if (c["course"], c["kind"]) in seen:
                err(f"{label}: {c['course']} is already {c['kind'].lower()}")
            seen.add((c["course"], c["kind"]))
    for p in term.courses.values():
        if p.added and p.dropped and p.dropped < p.added:
            err(f"{p.code}: dropped before it was added")

    # Events.
    prev = None
    for i, e in enumerate(whole.events):
        label = f"events[{i}]"
        if prev and e.start < prev:
            err(f"{label}: events must be in date order")
        prev = e.start
        if e.end < e.start or (e.end == e.start and "to" in raw["events"][i]):
            err(f"{label}: 'to' must be after 'date'")
        for code in e.scope or []:
            if code not in term.courses:
                err(f"{label}: {code} is not a course taken this term")
            elif e.in_class and not dropped(code, e.start):
                classes = term.classes(e.start, e.start, [code])
                if not classes:
                    err(f"{label}: in_class, but {code} has no class on {e.start}")
                elif len(classes) > 1 and sum(c.during(e.time) for c in classes) != 1:
                    err(
                        f"{label}: in_class, but {code} has several classes on {e.start}: give the time, within one of them"
                    )
        start, until = resolve.hours(e.time)
        if start and until and start >= until:
            err(f"{label}: time must end after it starts")

    # Exceptions.
    prev = None
    seen_x: set[tuple[dt.date, str, str, str | None]] = set()
    for i, x in enumerate(whole.exceptions):
        label = f"exceptions[{i}]"
        if prev and x.date < prev:
            err(f"{label}: exceptions must be in date order")
        prev = x.date
        p = term.courses.get(x.course)
        if not p:
            err(f"{label}: {x.course} is not a course taken this term")
            continue
        if dropped(x.course, x.date):
            continue
        group = (
            "class" if x.kind in ("Cancelled", "Moved") else "notes" if x.kind in (*NO_NOTES, "Admin only") else x.kind
        )
        key = (x.date, x.course, group, x.time if x.kind == "Extra" else x.at)
        if key in seen_x:
            err(f"{label}: {x.course} already has a conflicting exception on {x.date}")
        seen_x.add(key)
        start, until = resolve.hours(x.time)
        if start and until and start >= until:
            err(f"{label}: time must end after it starts")
        if x.kind != "Extra":
            classes = (
                regular(p, x.date)
                if x.kind in ("Cancelled", "Moved", "Changed")
                else [c.start for c in term.classes(x.date, x.date, [x.course]) if c.is_at(x.at)]
            )
            what = "scheduled class" if x.kind in ("Cancelled", "Moved", "Changed") else "class"
            if not classes or (x.at and x.at not in classes and what == "scheduled class"):
                err(f"{label}: {x.course} has no {what} on {x.date}" + (f" at {x.at}" if x.at else ""))
            elif len(classes) > 1 and not x.at:
                err(
                    f"{label}: {x.course} has several classes on {x.date}: say which with at, the time it starts "
                    f"({', '.join(t or 'no time' for t in classes)})"
                )
        if x.kind == "Moved":
            if x.to == x.date:
                err(f"{label}: 'to' must differ from 'date'")
            elif x.to and (not in_term(x.to) or term.closed(x.course, x.to)):
                err(f"{label}: {x.to} is outside the term or closed for {x.course}")
        if x.kind == "Extra":
            others = [
                c for c in term.classes(x.date, x.date, [x.course]) if not (c.extra and x.time and c.start == start)
            ]
            if others and not x.time:
                err(
                    f"{label}: {x.course} already has a class on {x.date}: use Changed for a different time, or give "
                    "the time of a second class"
                )
            elif start and until and any(c.start and c.end and c.start < until and start < c.end for c in others):
                err(f"{label}: {x.course} already has a class at that time on {x.date}")
            elif not in_term(x.date) or term.closed(x.course, x.date):
                err(f"{label}: {x.date} is outside the term or closed for {x.course}")
    return errors


def check(term_dir: Path) -> tuple[Term | None, list[str]]:
    """Validate. Returns the term (None if it cannot be loaded) and the errors."""
    path = term_dir / "Term.yaml"
    deg, degree_errors = read_degree(term_dir.parent.parent)
    _, config_errors = config.read(term_dir.parent.parent)
    raw, errors = read_checked(path, "term.schema.json")
    errors = degree_errors + config_errors + errors
    if raw is None or deg is None or errors:
        return None, errors
    try:
        term = resolve.load(term_dir)
    except ValueError as e:
        return None, [f"{path}: {e}"]

    def err(msg: str) -> None:
        errors.append(f"{path}: {msg}")

    templates = folders.folder_templates(term_dir.parent.parent)
    expected = folders.file_name(folders.render(templates["term"], folders.TERM_FIELDS, raw))
    if term_dir.name != expected:
        err(
            f"its folder is '{term_dir.name}', but name and number make it '{expected}' (folders.term in the config):"
            " rename the folder (with git mv in a git repository), or correct name or number"
        )
    if term.first_class and term.last_class and term.last_class <= term.first_class:
        err("last_class must be after first_class")

    # Courses and folders.
    scale = Scale.of(deg)
    codes: list[str] = []
    used: dict[str, str] = {}
    for i, c in enumerate(raw["courses"]):
        codes.append(c["code"])
        folder = folders.course_folder(templates["course"], c)
        if folder in used:
            err(f"courses[{i}]: its folder '{folder}' is also {used[folder]}'s (folders.course in the config)")
        used[folder] = c["code"]
        if not (term_dir / folder / "Class Notes" / "Transcribed" / ".gitkeep").is_file():
            err(f"courses[{i}]: '{folder}' lacks Class Notes/Transcribed/.gitkeep{SCAFFOLD}")
        if "grade" in c and not scale.has(c["grade"]):
            err(f"courses[{i}].grade: {c['grade']!r} is not {scale.described()} in Degree.yaml")
    for c in sorted({c for c in codes if codes.count(c) > 1}):
        err(f"course code {c} is used more than once")
    unlisted = sorted(p.name for p in term_dir.iterdir() if p.is_dir() and p.name not in used)
    if unlisted:
        for folder in used:
            if not (term_dir / folder).is_dir():
                err(
                    f"no folder '{folder}', and no course lists {', '.join(repr(u) for u in unlisted)}:"
                    " if one is this course's folder under another name, rename it as folders.course"
                    " gives (with git mv in a git repository)"
                )
    errors += [f"{path}: {e}" for e in entry_errors(term_dir, raw)]
    return term, errors


def load(term_dir: Path, ignore_scaffold: bool = False) -> Term:
    term, errors = check(term_dir)
    if ignore_scaffold:
        errors = [e for e in errors if not e.endswith(SCAFFOLD)]
    if errors or term is None:
        print("\n".join(errors), file=sys.stderr)
        sys.exit(1)
    return term


# ---- reports ----------------------------------------------------------------


def cmd_active(data_dir: Path) -> None:
    terms, unread = resolve.load_all(data_dir)
    selection = resolve.select(terms, resolve.today_in(data_dir))
    for s in selection.terms:
        dates = f"{s.first_class} to {s.last_class or '?'}" if s.first_class else resolve.NO_CLASSES
        print(f"{selection.state} | {s.name} | {dates} | {s.dir}")
    if not selection.terms:
        print("none")
    if unread:
        sys.exit("\n".join(f"{path}: {e}" for path, e in unread.items()))


def cmd_gaps(term_dir: Path, until: dt.date) -> None:
    term = load(term_dir)
    now = resolve.local_now(term_dir)
    if term.first_class is None:
        print(resolve.NO_CLASSES)
        return
    missing = sorted({(c.date, c.course.code) for c in term.without_notes(now, until)})
    unscheduled = []
    for p in term.courses.values():
        classes = term.classes(term.first_class, until, [p.code])
        days = {c.date for c in classes if c.notes_expected or c.missed}
        unscheduled += [(d, p, f) for d, fs in term.filed(p).items() if d not in days and d <= until for f in fs]
    print(f"Classes with no notes filed (up to {until}):")
    for d, code in missing:
        print(f"  {d} {DAYS[d.weekday()]} | {code} | {term.courses[code].folder}")
    if not missing:
        print("  none")
    print("Notes dated on a day with no expected class:")
    for d, p, f in sorted(unscheduled, key=lambda t: (t[0], t[1].code)):
        print(f"  {d} {DAYS[d.weekday()]} | {p.code} | {f}")
    if not unscheduled:
        print("  none")


def backlog(term: Term) -> list[Path]:
    """The filed notes with no transcript, except those marked Admin only."""
    out = []
    for p in term.courses.values():
        done = {f.stem for f in term.files(p, resolve.TRANSCRIBED)}
        out += [
            f
            for f in term.files(p, resolve.ORIGINALS)
            if f.stem not in done and resolve.note_date(f.name) not in term.admin_only(p)
        ]
    return out


def cmd_backlog(term_dir: Path) -> None:
    found = backlog(load(term_dir))
    print("\n".join(map(str, found))) if found else print("none", file=sys.stderr)


# ---- folders ----------------------------------------------------------------


def cmd_new(term_dir: Path) -> None:
    pattern = folders.template_pattern(folders.folder_templates(term_dir.parent.parent)["term"], folders.TERM_FIELDS)
    m = pattern.fullmatch(term_dir.name)
    title = (m and m["name"]) or "<name>"
    number = int(m["number"]) if m and m["number"] else "<n>"
    out = [
        "# Format: compendium skill, references/term.schema.json",
        f"name: {title}",
        f"number: {number}",
        "first_class: YYYY-MM-DD",
        "last_class: YYYY-MM-DD",
        "",
        "courses:",
        "  # One entry per course; its folder is named by folders.course in the config. Courses",
        "  # studied together, such as a theory course and its lab, share a group: add group: <name>",
        "  # to each. Add section: <section> to a course that has one.",
    ]
    dirs = [p.name for p in sorted(term_dir.iterdir()) if p.is_dir()] or [None]
    for name in dirs:
        out += ([f"  # folder now: {name}"] if name else []) + [
            "  - code: ",
            "    name: ",
            "    teacher: ",
            "    slots:",
            "      - Day HH:MM-HH:MM @ room",
            "",
        ]
    out += ["changes: []", "", "events: []", "", "exceptions: []"]
    print("\n".join(out))


def cmd_scaffold(term_dir: Path) -> None:
    term = load(term_dir, ignore_scaffold=True)
    for p in term.courses.values():
        notes = term_dir / p.folder / "Class Notes"
        (notes / "Originals").mkdir(parents=True, exist_ok=True)
        (notes / "Transcribed").mkdir(exist_ok=True)
        keep = notes / "Transcribed" / ".gitkeep"
        if not keep.exists():
            keep.touch()
            print(keep)


def main(argv: list[str]) -> None:
    if argv and argv[0] in ("classes", "schedule", "events"):
        return resolve.main(argv)
    ap = argparse.ArgumentParser(prog="compendium term", usage=__doc__)
    ap.add_argument("command", choices=["new", "check", "gaps", "backlog", "scaffold", "active", "ics", "publish"])
    ap.add_argument("dir", nargs="?")
    ap.add_argument("--until", type=parse_date)
    ap.add_argument("--init", action="store_true", help="publish only")
    ap.add_argument("--out", type=Path, help="ics only")
    a = ap.parse_args(argv)
    if a.dir is None and a.command not in ("active", "ics", "publish"):
        ap.error(f"{a.command} takes a term folder")
    d = config.folder(a.dir)
    if not d.is_dir():
        sys.exit(f"not a directory: {d}")
    if a.command == "new":
        cmd_new(d)
    elif a.command == "check":
        _, errors = check(d)
        print("\n".join(errors) if errors else "ok", file=sys.stderr if errors else sys.stdout)
        sys.exit(1 if errors else 0)
    elif a.command == "gaps":
        cmd_gaps(d, a.until or resolve.local_now(d).date())
    elif a.command == "backlog":
        cmd_backlog(d)
    elif a.command == "scaffold":
        cmd_scaffold(d)
    elif a.command == "active":
        cmd_active(d)
    elif a.command == "ics":
        text = ical.calendar(d)
        if a.out:
            a.out.expanduser().write_bytes(text.encode())
        else:
            sys.stdout.write(text)
    else:
        ical.cmd_publish(d, a.init)
