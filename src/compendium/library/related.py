"""Related material: the sources a document draws on, and the documents that draw on it.

A practice document's front matter lists its sources. A date names that class of the same
course, its transcript and the notes it was made from; a file name names that original, whatever its folder, its
other copies and its text version. Both must be exact: a citation may add only a place, as
in "Lecture 4.pdf, slides 2-6". A name that several files have gives all of them, with
their paths, and one that names nothing gives nothing (problems() says which).
A references fence under a heading says where in a source that section's claim comes from;
a source without one is linked as a whole. The same links are followed back from a source
to the documents that cite it. Everything is read from the files as they are now.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from compendium import document, pdf, resolve
from compendium.library import courses, passages
from compendium.library.addresses import PRACTICE, TermAddress, inside
from compendium.library.passages import Reference, Section, Source, fold

PREVIEW_CHARS = 1200
PLACE = re.compile(r"(.+?),\s*((pp?\.?|pages?|slides?)\s*(\d{1,6})(?:\s*(?:[-–—,]|and)\s*\d{1,6})*)", re.IGNORECASE)
NUMBERED = re.compile(r"(slide|page)\s+(\d+)\b", re.IGNORECASE)  # how a text version's section names its page


@dataclass
class Target:
    """A class's notes or a course material that a source names."""

    title: str
    text: str = ""  # the path in the compendium folder of its transcript or text version
    pdf: str = ""  # of its PDF: the notes as handed in, or a material's copy
    originals: list[str] = field(default_factory=list)  # of each file of the notes or copy of the material
    notes: bool = False  # a class's notes, not a material

    @property
    def rels(self) -> list[str]:
        return [r for r in (self.text, self.pdf, *self.originals) if r]

    @property
    def main(self) -> str:
        return self.rels[0]


class Course:
    """What the sources of one course's documents can name."""

    def __init__(self, lib, term: TermAddress, folder: str):
        self.lib, self.term, self.folder = lib, term, folder
        self.dir = term.folder / folder
        self.base = self.dir.relative_to(lib.data).as_posix() + "/"
        self.classes: dict[str, Target] = {}  # by the name their files share, such as 2030-02-18 or 2030-02-18_Sam
        for kind in (resolve.TRANSCRIBED, resolve.ORIGINALS):
            for f in resolve.note_files(self.dir, kind):
                if not self.usable(f):
                    continue
                about = resolve.note_topic(f.name) or f.stem[:10]
                target = self.classes.setdefault(
                    f.stem, Target(f"Class notes {about} {courses.writer(f)}".strip(), notes=True)
                )
                if kind == resolve.TRANSCRIBED:
                    target.text = self.rel(f)
                else:
                    target.originals.append(self.rel(f))
                    if courses.is_pdf(f.name) and self.lib.addresses.checked(self.rel(f)):
                        target.pdf = self.rel(f)
        self.materials: list[Target] = []
        self.unpaired = []
        for item in courses.material_items(lib.data, self.dir):
            copies = [self.base + "Materials/Originals/" + c for c in item.copies]
            pdf = next((c for c in copies if courses.is_pdf(c) and lib.addresses.checked(c)), "")
            text = self.base + "Materials/Transcribed/" + item.text if item.text else ""
            group = self.materials if copies else self.unpaired
            group.append(Target(item.stem, text, pdf, copies))

    def usable(self, path: Path) -> bool:
        return path.is_file() and inside(self.lib.data, path)

    def rel(self, path: Path) -> str:
        return path.relative_to(self.lib.data).as_posix()

    def read(self, rel: str) -> Source | None:
        return passages.load(self.lib, rel, document.role_at(Path(rel)))

    def named(self, name: str) -> list[Target]:
        """The targets a source names exactly: one, several of the same name, or none."""
        if name.startswith(("Class Notes/", "Materials/")):
            # Compare only to catalogued paths. A citation never grants access to another file.
            rel = self.base + name
            return [t for t in (*self.classes.values(), *self.materials, *self.unpaired) if rel in t.rels]
        if found := [
            t
            for stem, t in self.classes.items()
            if stem == name
            or resolve.note_date(stem)
            and "_" not in name
            and stem[:10] == name
            or any(r.rsplit("/", 1)[1] == name for r in t.originals)
        ]:
            return found
        top = self.base + "Materials/Originals/"
        found = [
            t
            for t in self.materials
            if any(name in (c.rsplit("/", 1)[1], c[len(top) :], c[len(self.base) :]) for c in t.originals)
        ]
        if found:
            return found
        # A text version keeps its original's path in its front matter when the original is not here.
        return [
            t
            for t in self.unpaired
            if isinstance(s := (self.read(t.text) or Source("", "", "", {}, [], [])).meta.get("source"), str)
            and (s.rsplit("/", 1)[-1] == name or s == name)
        ]

    def resolve(self, source: str) -> tuple[list[Target], str, int | None]:
        """The targets of an entry of a document's sources, and the place it adds: as
        written, and its first page."""
        found = self.named(source)
        m = None if found else PLACE.fullmatch(source)
        return (self.named(m[1]), m[2], int(m[4])) if m else (found, "", None)

    def documents(self) -> Iterator[Source]:
        folder = self.dir / "Practice"
        for f in sorted(folder.iterdir(), reverse=True) if folder.is_dir() else ():
            if (
                f.suffix == ".md"
                and PRACTICE.fullmatch(f.name)
                and self.usable(f)
                and self.lib.addresses.checked(self.rel(f))
            ):
                source = self.read(self.rel(f))
                if source:
                    yield source

    def url(self, rel: str) -> str:
        return self.lib.addresses.checked(rel) or ""

    def target_url(self, target: Target) -> str:
        return next((u for r in target.rels if (u := self.url(r))), "")

    def pages(self, target: Target) -> int:
        """How many pages its PDF has, or 0 when that cannot be told."""
        return pdf.page_count(self.lib.data / target.pdf) if target.pdf else 0

    def image(self, target: Target, page: int | None) -> dict:
        """{"page", "image"} of a page its PDF has."""
        if not page:
            return {}
        count = self.pages(target)
        return {"page": page, "unit": "Page", "pages": count} | (
            {"image": f"{self.url(target.pdf)}?page={page}"} if page <= count else {}
        )

    def section(self, target: Target, page: int | None, heading: str) -> tuple[Source | None, int | None]:
        """The text a target has, and the place in its sections of the one with this
        heading, else of the one for this page; None when no one section has it."""
        source = self.read(target.text) if target.text else None
        if not source:
            return None, None
        on_page = [
            n
            for n, s in enumerate(source.sections)
            if not target.notes and page and (m := NUMBERED.match(s.title)) and int(m[2]) == page
        ]
        if heading:
            same = [n for n, s in enumerate(source.sections) if plain(heading) in titles(s)]
            # Slides often share a heading: the page then says which.
            same = [n for n in same if n in on_page] or same if len(same) > 1 else same
            return source, same[0] if len(same) == 1 else None
        return source, on_page[0] if len(on_page) == 1 else None


def plain(title: str) -> str:
    return " ".join(re.sub(r"[$*_`]", "", fold(passages.clean(title))).split())


def titles(section: Section) -> set[str]:
    """The ways to write a section's heading: whole, and without its number or page."""
    whole = plain(section.title)
    return (
        {
            whole,
            re.sub(r"^(?:(?:problem|slide|page) \d+: |(?:\d+|[a-z])\. )", "", whole),
            re.sub(r"^problem (\d+): ", r"\1. ", whole),
        }
        if whole
        else set()
    )


def preview(source: Source, section: int) -> str:
    """The start of a section as plain text, without what its disclosures hold."""
    text = "\n".join(
        p.text
        for p in source.passages
        if p.section == section and not p.inside and p.role not in ("heading", "title", "activity", "check")
    )
    return text if len(text) <= PREVIEW_CHARS else text[:PREVIEW_CHARS].rsplit(" ", 1)[0] + "…"


def course_of(lib, rel: str) -> Course | None:
    parts = rel.split("/")
    if ".." in parts:
        return None
    term = lib.addresses.by_folder.get(parts[1]) if parts[0] == "Terms" and len(parts) > 3 else None
    return Course(lib, term, parts[2]) if term and parts[2] in term.keys else None


def whole(course: Course, target: Target, place: str, page: int | None) -> list[dict]:
    """The links to a target as a whole: its text, then its original."""
    links, where = [], f", {place}" if place else ""
    if target.text:
        links.append(
            {
                "label": ("Transcribed notes" if target.notes else "Text version") + where,
                "url": course.url(target.text),
                "section": "",
            }
        )
    if target.pdf:
        links.append(
            {
                "label": ("Original notes" if target.notes else "Original PDF") + where,
                "url": course.url(target.pdf),
                "section": "",
            }
            | course.image(target, page or 1)
        )
    elif target.originals:
        links.append(
            {"label": Path(target.originals[0]).name + where, "url": course.url(target.originals[0]), "section": ""}
        )
    return [x for x in links if x["url"]]


def precise(course: Course, target: Target, ref: Reference, anchor: str) -> dict | None:
    """The link of a reference from the section anchor to its place in its source."""
    source, n = course.section(target, ref.page, ref.heading)
    url = course.target_url(target)
    if not url:
        return None
    link = {"label": ref.heading or (f"Page {ref.page}" if ref.page else target.title), "section": anchor}
    if source and n is not None:
        found = source.sections[n]
        url = f"{course.url(target.text)}#{found.anchor}"
        link |= {"label": found.title, "text": preview(source, n)}
    elif ref.page and target.pdf and ref.page <= course.pages(target):
        url = course.url(target.pdf) + f"#page={ref.page}"
    return link | {"url": url} | course.image(target, ref.page) | ({"relation": ref.relation} if ref.relation else {})


def forward(course: Course, source: Source) -> list[dict]:
    """The groups for the sources a practice document lists, in its order."""
    out: dict[str, dict] = {}
    for number, name in enumerate(source.cited, 1):
        targets, place, page = course.resolve(name)
        refs = [(s.anchor, r) for s in source.sections for r in s.references if r.source == number]
        if not targets:
            if refs:
                out[name] = {
                    "title": name,
                    "links": [{"label": "Source unavailable", "section": anchor} for anchor, _ in refs],
                }
            continue
        if len(targets) > 1:  # which one is meant is the reader's to say
            links = [
                {"label": t.main.removeprefix(course.base), "url": u, "section": ""}
                for t in targets
                if (u := course.target_url(t))
            ]
            out.setdefault(
                "?" + name,
                {
                    "title": f"{name}: {len(links)} files have this name",
                    "url": course.term.course_href(course.folder),
                    "links": links,
                },
            )
            continue
        target = targets[0]
        links = [x for anchor, r in refs if (x := precise(course, target, r, anchor))] or whole(
            course, target, place, page
        )
        group = out.setdefault(target.main, {"title": target.title, "url": course.target_url(target), "links": []})
        group["links"] += [x for x in links if x not in group["links"]]
    return [g for g in out.values() if g["links"]]


def backward(course: Course, rel: str) -> list[dict]:
    """The groups for the practice documents whose sources name the file at rel."""
    out = []
    for doc in course.documents():
        links, cites = [], False
        for number, name in enumerate(doc.cited, 1):
            targets = course.resolve(name)[0]
            if len(targets) != 1 or rel not in targets[0].rels:
                continue
            cites = True
            for n, s in enumerate(doc.sections):
                for r in s.references:
                    if r.source == number:
                        here, at = course.section(targets[0], r.page, r.heading)
                        link = {
                            "label": s.title or doc.title,
                            "url": course.url(doc.rel) + (f"#{s.anchor}" if s.anchor else ""),
                            "section": here.sections[at].anchor if here and at is not None else "",
                            "text": preview(doc, n),
                        }
                        links.append(link | ({"relation": r.relation} if r.relation else {}))
        if cites and doc.rel != rel:
            links = [x for n, x in enumerate(links) if x not in links[:n]]
            out.append(
                {
                    "title": doc.title,
                    "url": course.url(doc.rel),
                    "links": links
                    or [
                        {
                            "label": doc.meta.get("kind") if isinstance(doc.meta.get("kind"), str) else "Practice",
                            "url": course.url(doc.rel),
                            "section": "",
                        }
                    ],
                }
            )
    return out


def groups(lib, rel) -> list[dict]:
    """What is related to the document at rel (its path in the compendium folder), by source:
    [{"title", "url", "links": [{"label", "url", "section", ...}]}]. section is the ID of
    the heading in this document that the link belongs to, or "" for the whole document.
    A link may also have page, its source's page; image, the address of that page as a
    JPEG; text, the start of the section it leads to as plain text; and relation."""
    rel = Path(rel).as_posix()
    course = course_of(lib, rel)
    if not course or not course.usable(lib.data / rel):
        return []
    if "/Practice/" in rel:
        source = course.read(rel) if rel.endswith(".md") else None
        return forward(course, source) if source else []
    out = []
    own = next((t for t in (*course.classes.values(), *course.materials) if rel == t.text), None)
    if own:
        links = [x for x in whole(course, own, "", None) if x["url"] != course.url(rel)]
        if links:
            out.append({"title": own.title, "url": links[0]["url"], "links": links})
    if own and own.notes:  # the materials its front matter says cover the same
        named = (course.read(rel) or Source(rel, "", "", {}, [], [])).meta.get("materials")
        for name in named if isinstance(named, list) else ():
            targets, place, page = course.resolve(str(name))
            if len(targets) == 1 and (links := whole(course, targets[0], place, page)):
                out.append({"title": targets[0].title, "url": course.target_url(targets[0]), "links": links})
    return out + backward(course, rel)


def aliases(lib, found: list[tuple]) -> dict[tuple[str, int], list[str]]:
    """The other names that references give, for each section they are under and each
    section they lead to, by its source's path and its place there. found is
    passages.load_all()."""
    out: dict[tuple[str, int], list[str]] = {}
    for term, folder, source in found:
        if source.kind != "practice" or not any(s.aliases for s in source.sections):
            continue
        course = Course(lib, term, folder)
        for n, s in enumerate(source.sections):
            for r in s.references:
                if not r.aliases:
                    continue
                out.setdefault((source.rel, n), []).extend(r.aliases)
                targets = course.resolve(source.cited[r.source - 1])[0] if r.source <= len(source.cited) else []
                if len(targets) == 1:
                    to, at = course.section(targets[0], r.page, r.heading)
                    if to and at is not None:
                        out.setdefault((to.rel, at), []).extend(r.aliases)
    return out
