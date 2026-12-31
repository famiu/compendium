"""What a course holds, to choose what to read.

Usage: compendium context COURSE_DIR...

For each course folder, prints its Course.md, then every note, text version and practice
file in it, each with the topics its headings name. Paths are from the compendium folder.
"""

import hashlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from compendium import blocks, config, resolve

TOPICS = 700  # characters of a file's topics that are listed
WHOLE = 30_000  # characters: of a longer page, an agent is given the outline and the section asked about


@dataclass
class Part:
    """What is under a heading of a Markdown text, down to the next of its level, or in a problem."""

    line: int
    level: int
    title: str  # as written, and before a problem's, its number
    end: int = 0  # its last line
    problem: str | None = None  # a problem's id
    shared: tuple[int, int] | None = None  # the lines of what a problem's set shares, before its first problem


def parts(text: str, depth: int) -> list[Part]:
    """The parts of a Markdown text down to a level. A problem's is 3."""
    out, fence, opened, problems, inside, shared = [], "", False, 0, 0, None
    lines = text.splitlines()
    for n, line in enumerate(lines, 1):
        if m := re.match(r" {0,3}(`{3,}|~{3,})", line):
            if not fence:
                fence = m[1]
            elif m[1].startswith(fence) and not line.strip(" `~"):
                fence = ""
        elif not fence and (m := re.match(r"(#{1,6}) +(.+)", line)) and len(m[1]) <= depth:
            out.append(Part(n, len(m[1]), m[2].strip()))
        elif not fence and depth > 2 and (tag := blocks.opening(line) or ("",))[0] == "problem":
            opened, problems = True, problems + 1
            if inside:
                shared, inside = (inside, n - 1), 0
            about = ", ".join(f"{k} {v}" for k, v in tag[1].items() if k not in ("id", "title"))
            out.append(
                Part(
                    n,
                    3,
                    f"Problem {problems}: {tag[1].get('title') or '#' + tag[1].get('id', '')}"
                    + (f" ({about})" if about else ""),
                    problem=tag[1].get("id", ""),
                    shared=shared,
                )
            )
        elif not fence and depth > 2 and tag[0] == "set":
            inside = n
        elif not fence and depth > 2 and line.rstrip() == "</set>":
            shared, inside = None, 0
        elif not fence and opened and line.rstrip() == "</problem>":
            out[-1].end, opened = n, False
    for i, p in enumerate(out):
        p.end = p.end or next((q.line - 1 for q in out[i + 1 :] if q.level <= p.level), len(lines))
    return out


def topics(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    names = (
        [p.title for p in parts(text, 2)]
        if path.suffix == ".md"
        else re.findall(r"^[ -]*(?:title|topic): *(.+)", text, re.M)
    )
    listed = "; ".join(dict.fromkeys(names))
    return listed if len(listed) <= TOPICS else listed[:TOPICS].rsplit(";", 1)[0] + "; …"


def course(data: Path, folder: Path) -> str:
    facts = folder / "Course.md"
    files = [f for f in sorted(folder.rglob("*")) if f.suffix in (".md", ".yaml") and f.is_file() and f != facts]
    return "\n".join(
        [
            f"# {folder.relative_to(data).as_posix()}",
            "",
            "## Course.md",
            "",
            facts.read_text(encoding="utf-8").strip() if facts.is_file() else "There is none.",
            "",
            "## Files and their topics",
            "",
            *(f"{f.relative_to(data).as_posix()}: {topics(f)}" for f in files),
        ]
    )


def page(data: Path, name: str, heading: str = "", problem: str = "") -> dict[str, str]:
    """A page as an agent is given it: whole, with a list of its problems, or when it is long, its outline and the
    problem of that id or what is under the heading with that id on the page. Each part comes under a name of its own."""
    path = data / name
    if path.suffix not in (".md", ".yaml") or not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")
    found = parts(text, 3) if path.suffix == ".md" else []
    if len(text) <= WHOLE:
        problems = "\n".join(f"{p.line}: {p.title}" for p in found if p.problem is not None)
        return {
            name: f'<file path="{name}">\n{text}\n</file>'
            + (
                f'\n<problems path="{name}" note="by the line each starts on">\n{problems}\n</problems>'
                if problems
                else ""
            )
        }
    if path.suffix != ".md":
        return {}
    sections, line = {}, 0
    if heading and not problem:
        from compendium import document

        line = next((h["line"] for h in document.headings_of(path, text) if h["id"] == heading), 0)
    for p in found:
        if p.problem == problem if problem else p.line == line:
            asked = f"{name}#{problem or heading}"
            sections = {
                key: f'<section path="{name}" lines="{first}-{last}">\n'
                + "\n".join(text.splitlines()[first - 1 : last])[:WHOLE]
                + "\n</section>"
                for key, (first, last) in ([(f"{name}#lines {p.shared}", p.shared)] if p.shared else [])
                + [(asked, (p.line, p.end))]
            }
            break
    outline = "\n".join(f"{p.line}: {'#' * p.level} {p.title}" for p in found)
    return {
        name: f'<outline path="{name}" note="a long page: read what you need of it by these lines">\n{outline}\n</outline>'
    } | sections


def given(
    data: Path, about: list[dict], new: bool, own: bool, checking: bool, had: dict[str, str]
) -> tuple[str, dict[str, str]]:
    """What an agent is given with a question, so that it need not look for it first: the pages the
    question is about; for a new session, the terms' courses and, unless the agent reads it
    on its own, AGENTS.md; and for an answer to check, what the course says of marking. had is what its
    session was given already, as the digest of each part of a page by its name. Those that are the same still
    are left out, and the digests of the others come back too."""
    names = [(item["path"], item.get("heading", ""), item.get("problem", {}).get("id", "")) for item in about]
    if new and not own:
        names.insert(0, ("AGENTS.md", "", ""))
    if checking and about:
        first = Path(about[0]["path"])
        names += [(facts.as_posix(), "", "") for p in first.parents if (data / (facts := p / "Course.md")).is_file()][
            :1
        ]
    pages = {key: part for n in dict.fromkeys(names) for key, part in page(data, *n).items()}
    digests = {key: hashlib.sha256(part.encode(errors="replace")).hexdigest()[:16] for key, part in pages.items()}
    digests = {key: digest for key, digest in digests.items() if had.get(key) != digest}
    parts = [pages[key] for key in digests]
    if new:
        terms, _ = resolve.load_all(data)
        folders = [
            (t.dir / c.folder).relative_to(data).as_posix()
            for t in resolve.select(terms, resolve.today_in(data)).terms
            for c in t.courses.values()
        ]
        if folders:
            parts.append("<courses>\n" + "\n".join(folders) + "\n</courses>")
    return "These come with the question, read already:\n" + "\n".join(parts) + "\n\n" if parts else "", digests


def main(argv: list[str]) -> None:
    if not argv or argv[0].startswith("-"):
        sys.exit(__doc__)
    out = []
    for name in argv:
        folder = Path(name).expanduser().resolve()
        data = config.find(folder) if folder.is_dir() else None
        if data is None:
            sys.exit(f"{name} is not a folder in a compendium folder")
        out.append(course(data.resolve(), folder))
    print("\n\n".join(out))
