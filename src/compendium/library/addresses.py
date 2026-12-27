"""The Library's addresses, made from what the record names rather than from folders.

    /                                      the term of now
    /inbox                                 what is still to process
    /inbox/find                            what has the agent find coursework in a folder
    /reports                               what became of what was processed
    /help                                  how to do things, and what to do when something is wrong
    /settings, /settings/<part>            what can be set
    /setup, /setup/<step>                  what a new compendium folder still needs, step by step
    /new                                   a new term, as a form
    /edit/<term>                           a term, as a form
    /degree                                the degree, from Degree.yaml and Curriculum.yaml
    /<term>/                               a term
    /<term>/<course>/                      a course
    /<term>/<course>/notes/<name>          a transcript, Class Notes/Transcribed/<name>.md
    /<term>/<course>/notes/<name>.<ext>    the notes as handed in, Class Notes/Originals/<name>.<ext>
    /<term>/<course>/practice/<name>       practice material, Practice/<name>.md or .yaml
    /<term>/<course>/materials/<path>      the text version Materials/Transcribed/<path>.md,
                                           else the original Materials/Originals/<path>

<term> is the term's name as the record gives it (else as its folder's name
does), in lower case with each run of other characters than letters and digits a
hyphen: Fall 2030-31 is fall-2030-31; a term whose slug another term or one of
the Library's other pages (RESERVED) has takes its number after it. <course> is the
course's code, or for a folder the record does not name, the folder's name; a folder
that several courses share takes the code of the first. So an address stays the same
when a folder is renamed, as when a section changes. A text version's address is its
original's without the extension, so an original without an extension has no address
while its item has a text version.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import yaml

from compendium import config, folders, resolve

PRACTICE = re.compile(r"(\d{4}-\d{2}-\d{2}) (.+)\.(md|yaml)")
DEGREE = "/degree"
INBOX = "/inbox"
FIND = INBOX + "/find"
REPORTS = "/reports"
SETTINGS = "/settings"
SETUP = "/setup"
NEW = "/new"
EDIT = "/edit"
HELP = "/help"
RESERVED = {
    "degree",
    "edit",
    "help",
    "inbox",
    "new",
    "reports",
    "search",
    "settings",
    "setup",
}  # first parts of the Library's other pages, which no term takes


def inside(data: Path, path: Path) -> bool:
    """Whether a file is in the compendium folder once symlinks are followed: the Library shows no other."""
    return path.resolve().is_relative_to(data.resolve())


def folder_key(data: Path) -> str:
    """Tells one compendium folder from another without naming it, to a program that asks a site which it serves."""
    return hashlib.sha256(str(data).encode()).hexdigest()


def slug(name: str) -> str:
    return re.sub(r"[\W_]+", "-", name.casefold()).strip("-")


@dataclass
class TermAddress:
    number: int
    folder: Path
    name: str
    slug: str
    courses: dict[str, str] = field(default_factory=dict)  # course key -> folder name
    keys: dict[str, str] = field(default_factory=dict)  # folder name -> course key

    @property
    def href(self) -> str:
        return f"/{quote(self.slug)}/"

    def course_href(self, folder: str) -> str:
        return self.href + quote(self.keys[folder], safe="") + "/"


@dataclass
class Place:
    """What an address names."""

    kind: str  # term, course, transcript, notes, practice, bank, material, original, or clash
    term: TermAddress
    course: str | None = None  # the course's folder name
    rel: str | None = None  # the file's path in the compendium folder, '/'-separated


class Addresses:
    """The addresses of one compendium folder as it is now."""

    def __init__(self, data: Path, today: dt.date | None = None):
        self.data = data
        self.today = today
        self.clock_warning = False
        self._records: dict[Path, dict] = {}
        self.unreadable: set[Path] = set()
        self.terms: list[TermAddress] = []
        self.by_folder: dict[str, TermAddress] = {}
        self.by_slug: dict[str, TermAddress] = {}
        self.config_problems: list[str] = []  # when they leave the terms unknown
        try:
            templates = folders.folder_templates(data)
        except (yaml.YAMLError, AttributeError, TypeError, ValueError):
            self.config_problems = config.read(data)[1]
            if not self.config_problems:
                raise
            return
        name_of = folders.template_pattern(templates["term"], folders.TERM_FIELDS)
        used: set[str] = set()
        for number, folder in folders.term_dirs(data):
            raw: dict = {}
            if (folder / "Term.yaml").is_file():
                try:
                    raw = resolve.read(folder / "Term.yaml") or {}
                except Exception:  # noqa: BLE001  (a record that does not read is reported by its pages)
                    raw = {}
            if not isinstance(raw, dict):
                raw = {}
            if raw:
                self._records[folder] = raw
            elif (folder / "Term.yaml").is_file():
                self.unreadable.add(folder)
            m = name_of.fullmatch(folder.name)
            name = str(raw.get("name") or (m and m["name"]) or folder.name)
            s = slug(name) or str(number)
            while s in used or s in RESERVED:
                s = f"{s}-{number}"
            used.add(s)
            term = TermAddress(number, folder, name, s)
            courses = raw.get("courses") if isinstance(raw.get("courses"), list) else []
            for c in courses:
                if isinstance(c, dict) and "code" in c:
                    try:
                        f = folders.course_folder(templates["course"], c)
                    except (KeyError, ValueError, TypeError):
                        continue
                    term.courses.setdefault(str(c["code"]), f)
                    term.keys.setdefault(f, str(c["code"]))
            for d in sorted(folder.iterdir()):
                if d.is_dir() and not d.name.startswith(".") and d.name not in term.keys and d.name not in term.courses:
                    term.courses[d.name] = d.name
                    term.keys[d.name] = d.name
            self.terms.append(term)
        self.by_folder = {s.folder.name: s for s in self.terms}
        self.by_slug = {s.slug: s for s in self.terms}

    @cached_property
    def now(self) -> dt.datetime:
        """One local clock per request. A broken degree record leaves reading available."""
        path = self.data / "Degree.yaml"
        if path.is_file():
            try:
                return dt.datetime.now(ZoneInfo(resolve.read(path)["timezone"]))
            except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError):
                self.clock_warning = True
        return dt.datetime.now()

    @cached_property
    def visible(self) -> list[TermAddress]:
        """The terms of now, the default one first. Resolve dates
        only for pages needing a selection. Unreadable terms keep their URLs."""
        records = []
        for folder, raw in self._records.items():
            try:
                records.append(resolve.load(folder, raw))
            except Exception:  # noqa: BLE001  (the term page reports record errors)
                self.unreadable.add(folder)
        selected = resolve.select(records, self.today or self.now.date())
        return [self.by_folder[s.dir.name] for s in selected.terms] or self.terms[-1:]

    def of(self, rel: str) -> str | None:
        """The address of a path in the compendium folder ('/'-separated, "" for the folder
        itself), or None when the Library shows nothing at one. A file's address is
        made from its name: of() does not look at what is there."""
        if rel in ("", "."):
            return "/"
        if rel in ("Degree.yaml", "Curriculum.yaml"):
            return DEGREE
        parts = rel.strip("/").split("/")
        term = self.by_folder.get(parts[1]) if parts[0] == "Terms" and len(parts) > 1 else None
        if not term:
            return None
        if parts[2:] in ([], ["Term.yaml"]):
            return term.href
        if parts[2] not in term.keys:
            return None
        base, rest = term.course_href(parts[2]), parts[3:]
        if not rest:
            return base
        if rest == ["Course.md"]:
            return base + "#about"
        if len(rest) == 3 and "/".join(rest[:2]) == resolve.TRANSCRIBED and rest[2].endswith(".md"):
            return base + "notes/" + quote(rest[2][:-3])
        if len(rest) == 3 and "/".join(rest[:2]) == resolve.ORIGINALS:
            return base + "notes/" + quote(rest[2])
        if len(rest) == 2 and rest[0] == "Practice" and PRACTICE.fullmatch(rest[1]):
            return base + "practice/" + quote(rest[1].rsplit(".", 1)[0])
        if len(rest) > 2 and rest[:2] == ["Materials", "Transcribed"] and rest[-1].endswith(".md"):
            return base + "materials/" + quote("/".join(rest[2:])[:-3])
        if len(rest) > 2 and rest[:2] == ["Materials", "Originals"]:
            return base + "materials/" + quote("/".join(rest[2:]))
        return None

    def place(self, path: str) -> Place | None:
        """What an address (decoded, without its query) names, or None. A course of the
        record has a place even before its folder exists; a file's place is named
        whether or not the file is there."""
        parts = path.strip("/").split("/")
        if any(p in ("", "..") or p.startswith(".") for p in parts):
            return None
        term = self.by_slug.get(parts[0])
        if not term:
            return None
        if len(parts) == 1:
            return Place("term", term)
        folder = term.courses.get(parts[1])
        if folder is None:
            return None
        if len(parts) == 2:
            return Place("course", term, folder)
        if len(parts) < 4:
            return None
        section, rest = parts[2], parts[3:]
        base = f"Terms/{term.folder.name}/{folder}/"
        on_disk = self.data / base
        if section == "notes" and len(rest) == 1:
            transcript, handed_in = f"{resolve.TRANSCRIBED}/{rest[0]}.md", f"{resolve.ORIGINALS}/{rest[0]}"
            if not (on_disk / transcript).is_file() and (on_disk / handed_in).is_file():
                return Place("notes", term, folder, base + handed_in)
            return Place("transcript", term, folder, base + transcript)
        if section == "practice" and len(rest) == 1 and PRACTICE.fullmatch(rest[0] + ".md"):
            md, bank = (on_disk / "Practice" / (rest[0] + ext) for ext in (".md", ".yaml"))
            if md.is_file() and bank.is_file():
                return Place("clash", term, folder, base + "Practice/" + rest[0])
            if bank.is_file():
                return Place("bank", term, folder, base + "Practice/" + bank.name)
            return Place("practice", term, folder, base + "Practice/" + md.name)
        if section == "materials":
            sub = "/".join(rest)
            if (on_disk / "Materials" / "Transcribed" / (sub + ".md")).is_file():
                return Place("material", term, folder, base + "Materials/Transcribed/" + sub + ".md")
            return Place("original", term, folder, base + "Materials/Originals/" + sub)
        return None

    def checked(self, rel: str) -> str | None:
        """The address of a file in the compendium folder that leads back to it, or None."""
        address = self.of(rel)
        if address is None or address.endswith("/") or "#" in address or address == DEGREE:
            return address
        from urllib.parse import unquote

        place = self.place(unquote(address))
        return address if place and place.rel == rel.strip("/") else None
