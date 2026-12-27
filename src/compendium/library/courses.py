"""What the compendium folder holds, as the Library shows it: the courses of each term, and
each course's class notes, practice material and materials."""

from __future__ import annotations

import datetime as dt
import hashlib
import time
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from compendium import document, materials, resolve
from compendium.dates import short
from compendium.library.addresses import PRACTICE, TermAddress, inside

DASH = " · "
NEW_DAYS = 7  # how long a material counts as new after its newest copy arrived


@dataclass
class Item:
    """A transcript or a practice source."""

    rel: str  # path in the compendium folder, '/'-separated
    date: dt.date | None  # None for notes of a topic
    label: str
    kind: str  # the document's kind, "MCQ" for a bank, "" for a transcript
    href: str


def front_matter(path: Path) -> dict:
    """A document's front matter, or {} when it has none that reads."""
    return document.front_matter(path.read_text(encoding="utf-8-sig", errors="replace"), [])[0]


@cache
def _kind(path: Path, mtime: int) -> str:
    kind = front_matter(path).get("kind")
    return str(kind) if kind else ""


def practice(lib, course: Path) -> list[Item]:
    out = []
    folder = course / "Practice"
    if folder.is_dir():
        for f in folder.iterdir():
            if f.is_file() and (m := PRACTICE.fullmatch(f.name)) and inside(lib.data, f):
                try:
                    d = dt.date.fromisoformat(m[1])
                except ValueError:
                    continue
                kind = "MCQ" if m[3] == "yaml" else _kind(f, f.stat().st_mtime_ns)
                rel = f.relative_to(lib.data).as_posix()
                out.append(Item(rel, d, m[2], kind, lib.addresses.of(rel)))
    return sorted(out, key=lambda i: (i.date, i.label), reverse=True)


def writer(f: Path) -> str:
    """Whose notes a file holds: "" for the user's own and "External" for someone else's,
    with their name when the class or topic has the notes of several others."""
    name = resolve.note_writer(f.name)
    if not name:
        return ""
    about = f.stem.partition("_")[0]
    others = {
        o.stem
        for kind in (resolve.ORIGINALS, resolve.TRANSCRIBED)
        for o in resolve.note_files(f.parent.parent.parent, kind)
        if o.stem.startswith(about + "_")
    }
    return f"External ({name})" if len(others) > 1 and name != "External" else "External"


def note_items(lib, files: list[Path]) -> list[Item]:
    """Files of class notes as items, in order (in_order)."""
    out = []
    for f in files:
        if inside(lib.data, f):
            rel = f.relative_to(lib.data).as_posix()
            out.append(
                Item(
                    rel,
                    resolve.note_date(f.name),
                    DASH.join(x for x in (resolve.note_topic(f.name), writer(f)) if x),
                    "",
                    lib.addresses.of(rel),
                )
            )
    return in_order(out)


def in_order(notes: list[Item]) -> list[Item]:
    """Class notes: those of a date, the latest first, then those of a topic."""
    return sorted((i for i in notes if i.date), key=lambda i: (i.date, i.label), reverse=True) + sorted(
        (i for i in notes if not i.date), key=lambda i: materials.natural_key(i.label)
    )


def transcripts(lib, course: Path) -> list[Item]:
    return note_items(lib, resolve.note_files(course, resolve.TRANSCRIBED))


def untranscribed(lib, course: Path, done: list[Item]) -> list[Item]:
    """The notes as handed in without a transcript, one file for each class or topic."""
    filed, waiting = {Path(i.rel).stem for i in done}, {}
    for f in resolve.note_files(course, resolve.ORIGINALS):
        if f.stem not in filed:
            waiting.setdefault(f.stem, []).append(f)
    return note_items(lib, [resolve.main_file(files) for files in waiting.values()])


def material_paths(data: Path, folder: Path) -> list[str]:
    """The files in a material folder that the Library may show, as materials.files_under gives them."""
    if not folder.is_dir() or folder.is_symlink():
        return []
    return [f for f in materials.files_under(folder) if (folder / f).is_file() and inside(data, folder / f)]


@dataclass
class Material:
    """Copies sharing a folder and stem, with their text version when available."""

    dirs: tuple[str, ...]  # its folder in Originals/
    stem: str
    copies: list[str]  # paths in Originals/, in natural order
    text: str = ""  # path in Transcribed/

    @property
    def source(self) -> str:
        return "Originals/" + self.main if self.copies else "Transcribed/" + self.text

    @property
    def main(self) -> str:
        return materials.converted_from(self.copies) or (self.copies[0] if self.copies else self.text)


def material_items(data: Path, course: Path) -> list[Material]:
    """Each item once, including those available as text alone."""
    found: dict[tuple, Material] = {}
    for folder in ("Originals", "Transcribed"):
        for path in material_paths(data, course / "Materials" / folder):
            if folder == "Transcribed" and not path.endswith(".md"):
                continue
            *dirs, name = path.split("/")
            stem = materials.item_of(name) if folder == "Originals" else Path(name).stem
            item = found.setdefault((tuple(dirs), stem), Material(tuple(dirs), stem, []))
            if folder == "Originals":
                item.copies.append(path)
            else:
                item.text = path
    for item in found.values():
        item.copies.sort(key=lambda c: (materials.natural_key(c.rsplit("/", 1)[-1]), c))
    return sorted(
        found.values(),
        key=lambda i: (
            [(materials.natural_key(c), c) for c in i.dirs],
            materials.natural_key(i.stem),
            i.stem,
            i.copies,
        ),
    )


def is_pdf(path: str) -> bool:
    return Path(path).suffix.lower() == ".pdf"


@dataclass
class Course:
    folder: Path
    href: str
    name: str
    code: str
    record: resolve.Course | None
    practice: list[Item]
    transcripts: list[Item]
    materials: list[Material]
    waiting: list[Item]  # its notes with no transcript

    @property
    def teacher(self) -> str:
        return (self.record.teacher or "") if self.record else ""


@dataclass
class Term:
    address: TermAddress
    record: resolve.Term | None
    error: str | None  # why Term.yaml could not be read
    courses: list[Course]  # the record's, a group's together, then other folders with material

    @property
    def name(self) -> str:
        return self.record.name if self.record else self.address.name

    @property
    def dir(self) -> Path:
        return self.address.folder

    def course(self, code: str) -> Course | None:
        return next((c for c in self.courses if c.record and c.record.code == code), None)


def material_mtime(c: Course, item: Material) -> float:
    """When the newest copy of an item arrived: the latest modification time of its copies."""
    if not item.copies:
        return (c.folder / "Materials" / item.source).stat().st_mtime
    originals_dir = c.folder / "Materials" / "Originals"
    return max((originals_dir / p).stat().st_mtime for p in item.copies)


def is_new(c: Course, item: Material) -> bool:
    return time.time() - material_mtime(c, item) < NEW_DAYS * 86400


def files_of(c: Course, item: Material) -> list[Path]:
    """An item's copies and its text version."""
    folder = c.folder / "Materials"
    return [folder / "Originals" / p for p in item.copies] + ([folder / "Transcribed" / item.text] if item.text else [])


def stamp(files: list[Path]) -> str:
    """Names the state of some files: another one once any of them has changed, or been replaced
    by a file with the same date and size."""
    state = [(f.as_posix(), s.st_ino, s.st_ctime_ns, s.st_mtime_ns, s.st_size) for f in files for s in [f.stat()]]
    return hashlib.sha256(repr(state).encode()).hexdigest()[:32]


def record_order(record: resolve.Term) -> list[str]:
    """The folders of the record's courses in its order, a group's courses after its first."""
    order: list[str] = []
    for c in record.courses.values():
        if c.folder not in order:
            order.append(c.folder)
            order += [
                o.folder for o in record.courses.values() if c.group and o.group == c.group and o.folder not in order
            ]
    return order


def course(lib, term: TermAddress, folder: Path, record: resolve.Course | None = None) -> Course | None:
    """The course in a folder, or None when the record does not name it and it holds nothing."""
    p, t, m = (
        (practice(lib, folder), transcripts(lib, folder), material_items(lib.data, folder))
        if folder.is_dir()
        else ([], [], [])
    )
    waiting = untranscribed(lib, folder, t)
    if not (record or p or t or m or waiting or (folder / "Course.md").is_file()):
        return None
    return Course(
        folder,
        term.course_href(folder.name),
        record.name if record else folder.name,
        record.code if record else "",
        record,
        p,
        t,
        m,
        waiting,
    )


def read_term(lib, term: TermAddress) -> Term:
    """A term: every course of its record, whether or not it has material yet, then
    each other folder that has some or a Course.md."""
    folder = term.folder
    record, error = None, None
    if (folder / "Term.yaml").is_file():
        try:
            record = resolve.load(folder)
        except Exception as e:  # noqa: BLE001  (any fault in the record is shown, not raised)
            error = f"{type(e).__name__}: {e}"
    by_folder: dict[str, resolve.Course] = {}
    for c in record.courses.values() if record else ():
        by_folder.setdefault(c.folder, c)
    order = record_order(record) if record else []
    dirs = sorted((d for d in folder.iterdir() if d.is_dir() and not d.name.startswith(".")), key=lambda d: d.name)
    order += [d.name for d in dirs if d.name not in order]
    courses = [c for name in order if (c := course(lib, term, folder / name, by_folder.get(name)))]
    return Term(term, record, error, courses)


def title(rel: str) -> str:
    """What the Library calls a file of a course, by its path in the compendium folder."""
    path = Path(rel)
    if "/Class Notes/" in rel:
        d = resolve.note_date(path.name)
        return f"Notes of {short(d)}" if d else f"Notes on {resolve.note_topic(path.name)}"
    if "/Practice/" in rel and (m := PRACTICE.fullmatch(path.name)):
        return m[2]
    return path.stem


def course_name(lib, term: TermAddress, folder: str) -> str:
    """The name the record gives the course in a folder, else the folder's name."""
    if (term.folder / "Term.yaml").is_file():
        try:
            rec = resolve.load(term.folder)
        except Exception:  # noqa: BLE001  (the term's pages report it)
            return folder
        return next((c.name for c in rec.courses.values() if c.folder == folder), folder)
    return folder


@dataclass
class File:
    """A guide, notes or a material as a list of files shows it. A material's rel is its text
    version, when it has one, and its href the original."""

    rel: str
    title: str
    term: Term
    course: Course
    kind: str  # practice, transcript or material
    date: dt.date
    href: str


def files(lib, terms: list[TermAddress]) -> list[File]:
    """The files of some terms, each course's guides and practice, notes and materials in turn."""
    out = []
    for at in terms:
        term = read_term(lib, at)
        for c in term.courses:
            base = c.folder.relative_to(lib.data).as_posix() + "/Materials/"
            for kind, items in (("practice", c.practice), ("transcript", c.transcripts + c.waiting)):
                out += [
                    File(
                        i.rel,
                        title(i.rel),
                        term,
                        c,
                        kind,
                        i.date or dt.date.fromtimestamp((lib.data / i.rel).stat().st_mtime),
                        i.href,
                    )
                    for i in items
                ]
            out += [
                File(
                    base + ("Transcribed/" + m.text if m.text else m.source),
                    m.stem,
                    term,
                    c,
                    "material",
                    dt.date.fromtimestamp(material_mtime(c, m)),
                    lib.addresses.of(base + m.source),
                )
                for m in c.materials
            ]
    return out
