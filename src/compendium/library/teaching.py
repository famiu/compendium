"""What the Library says about a teaching document or an MCQ bank before it is opened: its
title, a sentence or two from it, links to a few of its headings, and whether it is for
reading, for practice or both.

All of it comes from the source. The summary and the shortcuts are those the document's
front matter gives; otherwise the summary is its first paragraph of explanation, never one
from a problem, hint or solution, and the shortcuts are its first headings and where its
practice starts.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from functools import cache
from html.parser import HTMLParser
from pathlib import Path

import yaml

from compendium.document import BuildError

MAX_SHORTCUTS = 3  # links picked for a document that does not name its own
LEAD_CHARS = 80  # a summary takes whole sentences of the first paragraph until it is this long
READING = re.compile(
    r"\b(chapter|guide|lesson|tutorial|revision|review|cheat ?sheet|formula sheet|summary)\b", re.IGNORECASE
)
TEST = re.compile(r"\b(mock|exam|quiz)\b", re.IGNORECASE)  # kinds sat as a whole, never read


@dataclass
class Teaching:
    """A practice source as the lists describe it. Its titles and summary are HTML."""

    title: str
    summary: str = ""
    shortcuts: list[tuple[str, str]] = field(default_factory=list)  # (heading id, title)
    sections: list[tuple[str, str]] = field(default_factory=list)  # its ## headings, as shortcuts
    reading: bool = False  # it explains, so a course's Read lists it
    practice: bool = True  # it has something to work through
    start: str = ""  # the id of the heading its practice starts at, when that is not its start
    count: str = ""  # how much practice it holds, as "8 problems"
    broken: bool = False  # its page shows its problems instead


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


class _Done(Exception):
    pass


class _Lead(HTMLParser):
    """Finds the first paragraph of explanation in a document's body: one directly in the
    lead, a section or a subsection, so not in a list, callout or disclosure, and before
    the first problem. Keeps its text and formulas."""

    VOID = {"br", "img", "hr", "input", "wbr", "col", "source"}

    def __init__(self):
        super().__init__()
        self.stack: list[str] = []
        self.parts: list[str] | None = None  # the paragraph so far: text and whole formulas
        self.math: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        cls = (dict(attrs).get("class") or "").split()
        if self.parts is None:
            if "problem" in cls:
                raise _Done
            if tag == "p" and all(t in ("section", "div.lead") for t in self.stack):
                self.parts = []
        elif tag == "math":
            self.math = [self.get_starttag_text()]
        elif self.math is not None:
            self.math.append(self.get_starttag_text())
        if tag not in self.VOID:
            self.stack.append("div.lead" if tag == "div" and "lead" in cls else tag)

    def handle_startendtag(self, tag, attrs):
        if self.math is not None:
            self.math.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if self.math is not None:
            self.math.append(f"</{tag}>")
            if tag == "math":
                self.parts.append("".join(self.math))
                self.math = None
        while self.stack:
            if self.stack.pop().split(".")[0] == tag:
                break
        if tag == "p" and self.parts is not None:
            if any(not p.startswith("<math") and p.strip() for p in self.parts):
                raise _Done
            self.parts = None

    def handle_data(self, data):
        if self.math is not None:
            self.math.append(html.escape(data))
        elif self.parts is not None:
            self.parts.append(data)


def lead(body: str) -> str:
    """The first sentences of a document's explanation as HTML, or "" without any."""
    parser = _Lead()
    try:
        parser.feed(body)
        parser.close()
    except _Done:
        pass
    out, length = [], 0
    for part in parser.parts or []:
        if part.startswith("<math"):
            out.append(part)
            length += 4
            continue
        for sentence in re.split(r"(?<=[.!?])(?=\s)", part):
            out.append(html.escape(sentence))
            length += len(sentence)
            if length >= LEAD_CHARS and re.search(r"[.!?]$", sentence):
                return "".join(out).strip()
    return "".join(out).strip().removesuffix(":")


def document(content: dict, kind: str) -> Teaching:
    """A document, from its rendered content (document.render_text)."""
    outline = content["outline"]
    sections: list[tuple[dict, int]] = []  # each ## heading and how many problems it holds
    loose = []  # problems before any ## heading
    for h in outline:
        if h["level"] == 2:
            sections.append((h, 0))
        elif h["problem"]:
            if sections:
                sections[-1] = sections[-1][0], sections[-1][1] + 1
            else:
                loose.append(h)
    problems = len(loose) + sum(n for _, n in sections)
    first = next((i for i, (_, n) in enumerate(sections) if n), len(sections))
    explains = [h for h, n in sections if not n]
    starts_with = [] if loose else [h for h, _ in sections[:first]]
    if READING.search(kind):
        reading = True
    else:
        reading = bool(problems and starts_with) and not TEST.search(kind)
    start = sections[first][0]["id"] if problems and starts_with else ""
    chosen = explains[:MAX_SHORTCUTS]
    if start:
        chosen = explains[: MAX_SHORTCUTS - 1] + [sections[first][0]]
    elif not explains:
        chosen = [h for h, _ in sections[:MAX_SHORTCUTS]]
    return Teaching(
        content["TITLE"],
        html.escape(content.get("summary") or "") or lead(content["BODY"]),
        [(h["id"], h["title"]) for h in content.get("shortcuts") or chosen],
        [(h["id"], h["title"]) for h, _ in sections],
        reading,
        bool(problems) or not reading,
        start,
        plural(problems, "problem") if problems else "",
    )


@cache
def bank(path: Path, mtime: int) -> tuple[str, str, int]:
    """An MCQ bank's title and subtitle, and how many questions it has, a set's each
    counted; "", "" and 0 when it does not read."""
    try:
        data = yaml.safe_load(path.read_bytes())
    except (OSError, yaml.YAMLError):
        return "", "", 0
    if not isinstance(data, dict):
        return "", "", 0
    sections = data.get("sections")
    if not isinstance(sections, list):
        return "", "", 0
    entries = [
        e
        for s in sections
        if isinstance(s, dict) and isinstance(s.get("questions"), list)
        for e in s["questions"]
        if isinstance(e, dict)
    ]
    count = sum(len(e["questions"]) if isinstance(e.get("questions"), list) else 1 for e in entries)
    return str(data.get("title") or ""), str(data.get("subtitle") or ""), count


def describe(lib, rel: str, label: str, kind: str) -> Teaching:
    """The practice source at rel, named label where it gives no title of its own."""
    path = lib.data / rel
    name = html.escape(label)
    if path.with_suffix(".yaml" if path.suffix == ".md" else ".md").is_file():  # both at one address
        return Teaching(name, broken=True)
    if path.suffix == ".yaml":
        title, subtitle, questions = bank(path, path.stat().st_mtime_ns)
        if not questions:
            return Teaching(name, broken=True)
        return Teaching(html.escape(title) or name, html.escape(subtitle), count=plural(questions, "question"))
    try:
        return document(lib.renderer.content(rel, wait=False), kind)
    except BuildError:
        return Teaching(name, broken=True)
