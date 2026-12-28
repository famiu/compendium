"""List the originals and text versions of the materials of a term's courses, each with its state.

Usage: compendium materials TERM_DIR [--course CODE ...] [--stale]

Originals in one folder whose names differ only
in the last extension are copies of one item, except text files (.txt, .md,
.csv) and captions (.vtt, .srt, .sbv), which are items of their own and
need no text version. An item's text version is made from its PDF, else
its Office file, else its photo, at the item's path in Transcribed/ with
.md for the extension. That original is converted, stale (its text version
lacks the original's _sha256, or has another), unconverted (with its
SHA-256) or unreadable; the others are copies of it. An item with none of
these, such as a recording, cannot be converted. Each text version in
Transcribed/ is orphaned (its item has nothing it could be made from) or
has bad front matter; the original of an item whose text version has bad
front matter is not listed. A course with text versions but no Originals/
is skipped. With --stale, only the stale ones.
"""

from __future__ import annotations

import argparse
import hashlib
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import yaml

from compendium import loaders, office, resolve
from compendium.resolve import Course, Term

PHOTOS = (".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp")
CONVERTED = (".pdf", *office.SUFFIXES, *PHOTOS)  # what a text version of a material is made from, the best first
TEXTS = (".txt", ".md", ".csv", ".vtt", ".srt", ".sbv")  # materials that are text already


@dataclass
class Material:
    """An original or a text version under a course's Materials/ folder. The path is relative
    to Originals/ for an original and to Transcribed/ for a text version."""

    path: str
    state: str  # converted, unconverted, stale, unreadable, copy, text, other, orphaned or bad front matter
    problem: str | None = None  # what is wrong, for bad front matter
    sha256: str | None = None  # the original's digest now, for unconverted and stale
    of: str | None = None  # for copy: the file name of the original its item's text version is made from


@dataclass
class CourseMaterials:
    course: Course
    skipped: bool = False  # text versions but no Originals/: a clone, so nothing is compared
    items: list[Material] = field(default_factory=list)
    strays: list[str] = field(default_factory=list)  # entries in Materials/ other than Originals/ and Transcribed/


def natural_key(path: str) -> list:
    """A sort key that puts 'Lecture 2' before 'Lecture 10' and ignores case."""
    return [int(t) if n % 2 else t.casefold() for n, t in enumerate(re.split(r"(\d+)", path))]


def files_under(root: Path) -> list[str]:
    """The files under root as posix paths relative to it. Dot-files and folders are left out,
    and a symlink counts as a file."""
    out = []
    for p in root.iterdir():
        if p.name.startswith("."):
            continue
        if p.is_dir() and not p.is_symlink():
            out += [f"{p.name}/{x}" for x in files_under(p)]
        else:
            out.append(p.name)
    return out


def item_of(path: str) -> str:
    """The item an original belongs to, as the original's path without its last extension: originals
    in one folder whose names differ only in the last extension are copies of one item. A text
    is an item of its own, named with its extension: captions are not the slides they go with."""
    p = PurePosixPath(path)
    return path if p.suffix.lower() in TEXTS else str(p.with_name(p.stem))


def converted_from(copies: Iterable[str]) -> str | None:
    """Of an item's copies, the one its text version is made from, or None."""
    found = [c for c in copies if PurePosixPath(c).suffix.lower() in CONVERTED]
    return min(found, key=lambda c: (CONVERTED.index(PurePosixPath(c).suffix.lower()), natural_key(c)), default=None)


def digest(path: Path) -> str | None:
    """The SHA-256 hex digest of a file, or None when it cannot be read."""
    h = hashlib.sha256()
    try:
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


def text_version(path: Path) -> tuple[dict | None, str | None]:
    """A text version's front matter as a dict, or None with what is wrong with it."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None, "not readable as UTF-8 text"
    m = re.match(r"---\r?\n(.*?\r?\n)?---(?:\r?\n|\Z)", text, re.S)
    if not m:
        return None, "no front matter between --- lines"
    try:
        meta = resolve.loads("\n" + (m[1] or ""))  # after an empty line in place of the ---
    except yaml.YAMLError as e:
        return None, f"front matter is not valid YAML: {loaders.problem(e)}"
    if not isinstance(meta, dict):
        return None, "front matter is empty or not a mapping"
    return meta, None


def course_materials(term: Term, course: Course) -> CourseMaterials:
    """What a course's Materials/ folder holds: each original with its state, each text version
    that is orphaned or has bad front matter, and anything stray in Materials/."""
    out = CourseMaterials(course)
    mat = term.dir / course.folder / "Materials"
    if not mat.is_dir():
        return out
    out.strays = sorted(
        p.name for p in mat.iterdir() if not p.name.startswith(".") and p.name not in ("Originals", "Transcribed")
    )
    originals, transcribed = mat / "Originals", mat / "Transcribed"
    texts = files_under(transcribed) if transcribed.is_dir() else []
    if not originals.is_dir():
        out.skipped = bool(texts)
        return out

    copies: dict[str, list[str]] = {}
    for o in files_under(originals):
        copies.setdefault(item_of(o), []).append(o)
    mains = {item: converted_from(group) for item, group in copies.items()}
    metas: dict[str, dict] = {}  # item: its text version's front matter, when it is good
    for t in texts:
        if not t.endswith(".md"):
            out.items.append(Material(t, "bad front matter", "the file name does not end in .md"))
            continue
        item = t[:-3]
        if not mains.get(item):
            out.items.append(Material(t, "orphaned"))
            continue
        meta, problem = text_version(transcribed / t)
        want = f"{course.folder}/Materials/Originals/{mains[item]}"
        if meta is not None and "source" not in meta:
            problem = "no source"
        elif meta is not None and meta["source"] != want:
            problem = f"source is {meta['source']!r}, expected {want!r}"
        if meta is None or problem:
            out.items.append(Material(t, "bad front matter", problem))
        else:
            metas[item] = meta

    for item, group in copies.items():
        main = mains[item]
        for o in group:
            if o != main:
                out.items.append(
                    Material(o, "copy", of=PurePosixPath(main).name)
                    if main
                    else Material(o, "text" if PurePosixPath(o).suffix.lower() in TEXTS else "other")
                )
                continue
            sha = digest(originals / o)
            if sha is None:
                out.items.append(Material(o, "unreadable"))
            elif item not in metas:
                if (transcribed / f"{item}.md").is_file():
                    continue  # its text version has bad front matter, listed above
                out.items.append(Material(o, "unconverted", sha256=sha))
            elif metas[item].get("_sha256") == sha:
                out.items.append(Material(o, "converted"))
            else:
                out.items.append(Material(o, "stale", sha256=sha))
    out.items.sort(key=lambda m: natural_key(m.path))
    return out


def material_line(code: str, m: Material) -> str:
    if m.state == "bad front matter":
        return f"{code} | {m.path} | bad front matter: {m.problem}"
    if m.state == "copy":
        return f"{code} | {m.path} | copy of {m.of}"
    if m.state in ("text", "other"):
        return f"{code} | {m.path} | " + (
            "text already: read it as it is" if m.state == "text" else "cannot be converted"
        )
    return f"{code} | {m.path} | {m.state}" + (f" | sha256 {m.sha256}" if m.sha256 else "")


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(prog="compendium materials", usage=__doc__)
    ap.add_argument("term_dir")
    ap.add_argument("--course", nargs="+")
    ap.add_argument("--stale", action="store_true")
    a = ap.parse_args(argv)
    term = resolve.load(Path(a.term_dir).expanduser().resolve())
    for p in resolve.named(term, a.course):
        cm = course_materials(term, p)
        if cm.skipped and not a.stale:
            print(f"{p.code} | originals not present here; skipped")
        for m in cm.items:
            if not a.stale or m.state == "stale":
                print(material_line(p.code, m))
