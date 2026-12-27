"""The passages of the searchable sources: what search looks through and what related
material points at.

A source is read once for each version of its file and kept in memory while the server
runs. It is parsed as document.py parses it, so its sections have the heading IDs of its
page, but nothing is rendered: no diagram is drawn, no maths is set and no activity runs.
A passage is a block of text the page shows: a paragraph, a table row, a formula, a code
block, a caption, a heading. What a closed disclosure holds is marked with the
disclosure's label, so that a search can say where a match is without showing it.
A bank gives its titles, shared contexts and questions, never its options, answers or
reasons.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from functools import cached_property, lru_cache
from html.parser import HTMLParser
from pathlib import Path
from weakref import WeakKeyDictionary

import yaml

from compendium import blocks, citations, document, materials, resolve
from compendium.library.addresses import PRACTICE, inside


def sources(lib):
    """(term, course folder, kind, path) of each searchable source, the latest term first."""
    for term in reversed(lib.addresses.terms):
        for folder in term.keys:
            course = term.folder / folder
            if not course.is_dir():
                continue
            for f in reversed(resolve.note_files(course, resolve.TRANSCRIBED)):
                if inside(lib.data, f):
                    yield term, folder, "transcript", f
            texts = course / "Materials" / "Transcribed"
            if texts.is_dir():
                for f in sorted(texts / p for p in materials.files_under(texts) if p.endswith(".md")):
                    if f.is_file() and inside(lib.data, f):
                        yield term, folder, "material", f
            practice = course / "Practice"
            if practice.is_dir():
                for f in sorted(practice.iterdir(), reverse=True):
                    if f.is_file() and PRACTICE.fullmatch(f.name) and inside(lib.data, f):
                        yield term, folder, "practice", f


# ---------------------------------------------------------------- text

SPLIT = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "­": "", "​": "", "⁠": "", "﻿": ""}
MINUS = "−‐‑‒–—﹣－"
QUOTES = {"’": "'", "‘": "'", "“": '"', "”": '"'}


def clean(text: str) -> str:
    """Text as it is shown: composed characters, ligatures as letters, runs of whitespace
    as one space."""
    if not text.isascii():
        text = "".join(SPLIT.get(c, c) for c in unicodedata.normalize("NFC", text))
    return re.sub(r"\s+", " ", text)


@lru_cache(maxsize=None)
def fold_char(c: str) -> str:
    if c in MINUS:
        return "-"
    if c in QUOTES:
        return QUOTES[c]
    kind = unicodedata.decomposition(c)
    if kind.startswith(("<super>", "<sub>")):
        return c  # 10² is not 102
    for form in (unicodedata.normalize("NFKC", c), unicodedata.normalize("NFD", c)[0]):
        if len(form) == 1:
            c = form
    if len(c.casefold()) == 1:
        return c.casefold()
    return c.lower() if len(c.lower()) == 1 else c


def fold(text: str) -> str:
    """Text to compare: without case, accents or kinds of dash and quote. Each character
    stays one, so that a place in it is the same place in the text."""
    return text.lower() if text.isascii() else "".join(map(fold_char, text))


class Pieces:
    """Text put together from pieces, with the ranges of those that the page does not
    show as one run of plain text with the rest: formulas and the edges of cells."""

    def __init__(self):
        self.text = ""
        self.breaks: list[tuple[int, int]] = []

    def add(self, text: str, apart: bool = False) -> None:
        text = clean(text)
        if not self.text or self.text.endswith(" "):
            text = text.lstrip()
        if apart and text:
            self.breaks.append((len(self.text), len(self.text) + len(text)))
        self.text += text

    def inline(self, token) -> None:
        for t in token.children or ():
            if t.type in ("text", "code_inline"):
                self.add(t.content)
            elif t.type in ("softbreak", "hardbreak"):
                self.add(" ")
            elif t.type.startswith("math_inline"):
                self.add(t.content, apart=True)
            elif t.type == "image":
                self.add(t.content, apart=True)


class Shown(HTMLParser):
    """The text a piece of HTML shows: without scripts, styles, templates and what it hides."""

    VOID = {"area", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skipping, self.depth = "", 0

    def handle_starttag(self, tag, attrs):
        if self.skipping:
            self.depth += tag == self.skipping
        elif tag in ("script", "style", "template", "details") or ("hidden" in dict(attrs) and tag not in self.VOID):
            self.skipping, self.depth = tag, 1
        else:
            self.out.append(" ")

    def handle_startendtag(self, tag, attrs):
        self.out.append(" ")

    def handle_endtag(self, tag):
        if self.skipping == tag:
            self.depth -= 1
            if not self.depth:
                self.skipping = ""
        self.out.append(" ")

    def handle_data(self, data):
        if not self.skipping:
            self.out.append(data)


def shown(source: str) -> str:
    parser = Shown()
    parser.feed(source)
    parser.close()
    return clean("".join(parser.out)).strip()


# ---------------------------------------------------------------- sources


@dataclass
class Reference:
    """A line of a references fence: where a section's claim comes from."""

    source: int  # its place in the front matter's sources, from 1
    line: int
    page: int | None = None
    heading: str = ""
    relation: str = ""
    aliases: list[str] = field(default_factory=list)


@dataclass
class Section:
    """The part of a source under one heading, up to the next; the first is what comes
    before any heading."""

    anchor: str = ""  # the heading's ID on the page
    title: str = ""
    path: tuple[str, ...] = ()  # the titles of the headings it is under, then its own
    level: int = 0
    problem: str = ""  # a problem's number
    references: list[Reference] = field(default_factory=list)

    @property
    def aliases(self) -> list[str]:
        return [a for r in self.references for a in r.aliases]


@dataclass
class Passage:
    role: str  # title, heading, text, row, math, code, caption, activity, check
    text: str
    section: int  # its place in the source's sections
    inside: str = ""  # the label of the disclosure that holds it
    breaks: list[tuple[int, int]] = field(default_factory=list)  # see Pieces

    block: str = ""

    @cached_property
    def folded(self) -> str:
        return fold(self.text)


@dataclass
class Source:
    rel: str
    kind: str  # transcript, material, practice or bank
    title: str
    meta: dict
    sections: list[Section]
    passages: list[Passage]

    @property
    def cited(self) -> list[str]:
        """The sources its front matter lists."""
        return document.source_names(self.meta)


def walk(tokens: list, sections: list[Section], passages: list[Passage], cited: list[str]) -> None:
    """Add the sections and passages of a document's tokens. cited are its sources, for its references."""
    document.name_headings(tokens)
    row: Pieces | None = None
    row_block = ""
    hidden = ""
    at = len(sections) - 1

    def add(role: str, pieces: Pieces | str) -> None:
        text, breaks = (pieces, []) if isinstance(pieces, str) else (pieces.text.rstrip(), pieces.breaks)
        if text.strip():
            block = row_block if role == "row" else t.meta.get("passage", "")
            passages.append(Passage(role, text, at, hidden, breaks, block))

    def title(text: str) -> None:
        pieces = Pieces()
        for t in document.inline_md().parseInline(text):
            pieces.inline(t)
        add("caption", pieces)

    for i, t in enumerate(tokens):
        if t.type == "heading_open":
            level, num, problem = t.meta["level"], t.meta["num"], t.meta["problem"]
            pieces = Pieces()
            pieces.inline(tokens[i + 1])
            name = pieces.text.strip()
            if num:
                name = f"Problem {num}: {name}" if problem else f"{num}. {name}"
            above = next((s for s in reversed(sections) if s.level < level), None)
            sections.append(
                Section(t.meta["id"], name, (above.path if above else ()) + (name,), level, str(problem or ""))
            )
            at = len(sections) - 1
            add("heading", name)
        elif t.type == "inline":
            if tokens[i - 1].type == "heading_open":
                continue
            if row is not None:
                row.inline(t)
                continue
            pieces = Pieces()
            pieces.inline(t)
            after = re.match(r"Caption:\s*", pieces.text)
            if after:
                pieces.text = pieces.text[after.end() :]
                pieces.breaks = [(a - after.end(), b - after.end()) for a, b in pieces.breaks]
            add("caption" if after else "text", pieces)
        elif t.type == "tr_open":
            row = Pieces()
            row_block = t.meta.get("passage", "")
        elif t.type in ("td_close", "th_close") and row is not None:
            row.add(" | ", apart=True)
        elif t.type == "tr_close" and row is not None:
            row.text = row.text.rstrip(" |")
            add("row", row)
            row = None
        elif t.type == "math_block":
            pieces = Pieces()
            pieces.add(t.content, apart=True)
            add("math", pieces)
        elif t.type == "code_block":
            add("code", clean(t.content).strip())
        elif t.type == "fence":
            name = (t.info.split() or [""])[0]
            if name == "references":
                # Lines with problems are left out: document.py reports them.
                sections[at].references += [
                    Reference(
                        d["source"],
                        t.map[0] + 2 + d["line"],
                        d["page"],
                        d["heading"] or "",
                        d["relation"] or "",
                        d["aliases"],
                    )
                    for d in citations.read_references(t.content, cited)[0]
                ]
            elif document.is_diagram(t) or name in ("activity", "numeric"):
                title(document.fence_title(t))
                if name == "activity":
                    add("activity", shown(t.content))
                elif name == "numeric":
                    for text in check_texts(t.content):
                        add("check", text)
            else:
                add("code", clean(document.CODE_MARK.sub("", t.content)).strip())
        elif (block := blocks.name(t)) in blocks.FOLDS:
            hidden = (blocks.FOLDS[block] or clean(t.info)) if t.nesting == 1 else ""
        elif block == "problem":
            if t.nesting == -1:  # what follows is the section's again
                at = next((n for n in range(at, 0, -1) if sections[n].level < 3), 0)
        elif block == "why":
            hidden = "Answer" if t.nesting == 1 else ""
        elif block and t.nesting == 1:
            title(t.info)


def check_texts(text: str) -> list[str]:
    """What a numeric fence shows before it is answered: its fields' labels."""
    try:
        d = yaml.safe_load(text)
    except (yaml.YAMLError, RecursionError):
        return []
    if not isinstance(d, dict):
        return []
    fields = d.get("fields") if isinstance(d.get("fields"), list) else []
    return [clean(f[0]).strip() for f in fields if isinstance(f, list) and f and isinstance(f[0], str)]


def read_bank(text: str, sections: list[Section], passages: list[Passage]) -> dict:
    """Add a bank's sections and prompts; returns its mapping, or {} when it does not read."""
    try:
        bank = yaml.load(text, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    except (yaml.YAMLError, RecursionError):
        return {}
    if not isinstance(bank, dict):
        return {}
    md = document.make_md(False, True)

    def prompts(questions) -> None:
        for q in questions if isinstance(questions, list) else ():
            if not isinstance(q, dict):
                continue
            for key in ("title", "context", "question"):
                if isinstance(q.get(key), str):
                    # Headings in a bank's text are not on its page as sections: they are read as text.
                    at, found = [Section()], []
                    walk(md.parse(q[key]), at, found, [])
                    passages.extend(
                        Passage(
                            "text" if p.role == "heading" else p.role, p.text, len(sections) - 1, p.inside, p.breaks
                        )
                        for p in found
                    )
            prompts(q.get("questions"))

    for s in bank.get("sections") if isinstance(bank.get("sections"), list) else ():
        if isinstance(s, dict):
            name = clean(str(s.get("title") or "")).strip()
            sections.append(Section(title=name, path=(name,) if name else (), level=2))
            if name:
                passages.append(Passage("heading", name, len(sections) - 1))
            prompts(s.get("questions"))
    return bank


def read(rel: str, kind: str, text: str) -> Source:
    sections, passages = [Section()], []
    if rel.endswith(".yaml"):
        kind, meta = "bank", {}
        title = read_bank(text, sections, passages).get("title")
    else:
        meta, body, _ = document.front_matter(text, [])
        tokens = document.make_md(kind == "transcript").parse(body)
        document.name_passages(tokens, body)
        walk(tokens, sections, passages, document.source_names(meta))
        title = meta.get("title")
    title = re.sub(r"\$([^$]*)\$", r"\1", title) if isinstance(title, str) and title.strip() else Path(rel).stem
    return Source(rel, kind, clean(title).strip(), meta, sections, passages)


_kept: WeakKeyDictionary = WeakKeyDictionary()  # by Library, each source as last read, with the stamp of its file


def load(lib, rel: str, kind: str) -> Source | None:
    """A source as its file is now, or None when it is gone."""
    kept = _kept.setdefault(lib, {})
    path = lib.data / rel
    try:
        st = path.stat()
        stamp = (st.st_mtime_ns, st.st_size, st.st_ino)
        if rel in kept and kept[rel][0] == stamp:
            return kept[rel][1]
        source = read(rel, kind, path.read_text(encoding="utf-8-sig", errors="replace"))
    except OSError:
        kept.pop(rel, None)
        return None
    kept[rel] = stamp, source
    return source


def load_all(lib) -> list[tuple]:
    """(term, course folder, Source) of each searchable source; forgets those that are gone."""
    out = []
    for term, folder, kind, path in sources(lib):
        source = load(lib, path.relative_to(lib.data).as_posix(), kind)
        if source:
            out.append((term, folder, source))
    kept, live = _kept.setdefault(lib, {}), {s.rel for _, _, s in out}
    for rel in [r for r in list(kept) if r not in live]:
        kept.pop(rel, None)
    return out
