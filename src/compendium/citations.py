"""The `references` block of a document: where in its sources a section comes from.

read_references() reads the block's lines (document-format.md, "Section sources") and gives
their problems, citations_html() is the plain citation the page shows and prints, and
check_sources() compares the references with the sources in the document's course folder.
"""

import html
import json
import re
from pathlib import Path
from typing import TypeGuard

from compendium import resolve

MAX_BYTES = 16 * 1024
RELATIONS = ("example", "definition", "contrast", "extension")
KEYS = ("source", "page", "heading", "relation", "aliases")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
URL = re.compile(r"[a-z][a-z0-9+.-]*://|\b(?:javascript|data|file|mailto):", re.IGNORECASE)


def unsafe(name: str) -> bool:
    """Whether a source's name is an address or a path out of the course folder."""
    return bool(URL.search(name)) or name.startswith(("/", "~", "\\")) or ".." in re.split(r"[/\\]", name)


def read_references(source: str, sources: list[str]) -> tuple[list[dict], list[tuple[int, str]]]:
    """The references of a block, and its problems, each with its line in the block,
    counted from 0. A reference has every key of KEYS, None (aliases: an empty list)
    where the line leaves it out, "source_name", the source as the front matter names
    it, and "line", its line in the block."""
    if len(source.encode("utf-8")) > MAX_BYTES:
        return [], [(0, f"a references block is at most {MAX_BYTES // 1024} KiB")]
    records, problems = [], []

    def pairs(items):
        keys = [k for k, _ in items]
        if len(set(keys)) < len(keys):
            raise ValueError("a key is given twice")
        return dict(items)

    for n, line in enumerate(source.splitlines()):
        if not line.strip():
            continue
        try:
            value = json.loads(line, object_pairs_hook=pairs)
        except (ValueError, RecursionError) as e:
            problems.append((n, f"a reference is one JSON object on a line of its own: {e}"))
            continue
        if not isinstance(value, dict):
            problems.append((n, "a reference is one JSON object on a line of its own"))
            continue
        found = reference_problems(value, sources)
        problems += [(n, p) for p in found]
        if not found:
            records.append(
                {k: value.get(k) for k in KEYS}
                | {
                    "aliases": [a.strip() for a in value.get("aliases", [])],
                    "source_name": sources[value["source"] - 1],
                    "line": n,
                }
            )
    if not records and not problems:
        problems.append((0, "a references block holds one reference or more"))
    return records, problems


def reference_problems(value: dict, sources: list[str]) -> list[str]:
    def positive(v) -> TypeGuard[int]:
        return isinstance(v, int) and not isinstance(v, bool) and v > 0

    def plain(v) -> bool:
        return isinstance(v, str) and bool(v.strip()) and not re.search(r"[\x00-\x1f]", v) and not URL.search(v)

    out = [f"unknown key {k!r} in a reference; use {', '.join(KEYS)}" for k in value if k not in KEYS]
    source = value.get("source")
    if not positive(source) or source > len(sources):
        out.append(
            f"'source' must be the number of one of the front matter's sources, 1 to {len(sources)}"
            if sources
            else "a reference needs 'sources' in the front matter"
        )
    elif unsafe(sources[source - 1]):
        out.append(
            f"source {source}, {sources[source - 1]!r}, must be a class date or a file of the course, not an address or an outside path"
        )
    if "page" in value and not positive(value["page"]):
        out.append("'page' must be a whole number from 1")
    if "heading" in value and not plain(value["heading"]):
        out.append("'heading' must be the source's heading as plain text")
    if "relation" in value and value["relation"] not in RELATIONS:
        out.append(f"'relation' must be one of {', '.join(RELATIONS)}")
    if "aliases" in value and not (
        isinstance(value["aliases"], list) and value["aliases"] and all(map(plain, value["aliases"]))
    ):
        out.append("'aliases' must be a list of other names as plain text")
    return out


def citations_html(records: list[dict]) -> str:
    """The sources of a section as text, each named once above what is cited from it."""
    esc, groups = html.escape, {}
    for r in records:
        groups.setdefault(r["source"], []).append(r)
    out = ['<aside class="citations" aria-label="Sources of this section">\n']
    for source, rows in groups.items():
        out.append(f'<div class="cite" data-source="{source}"><p class="cite-source">{esc(rows[0]["source_name"])}</p>')
        items = []
        for r in rows:
            page = f'<span class="cite-page">p. {r["page"]}</span>' if r["page"] else ""
            heading = f'<span class="cite-heading">{esc(r["heading"])}</span>' if r["heading"] else ""
            relation = f'<span class="cite-relation">{r["relation"]}</span>' if r["relation"] else ""
            if parts := [p for p in (page, heading, relation) if p]:
                items.append(f"<li>{' '.join(parts)}</li>")
        out.append((f"<ul>{''.join(items)}</ul>" if items else "") + "</div>\n")
    return "".join(out) + "</aside>\n"


# ---------------------------------------------------------------- the sources themselves


def find_source(course: Path, name: str) -> list[tuple[Path | None, Path | None]]:
    """What a source named in the front matter may be, each as its PDF or other original
    and its text (a transcript or text version), None where there is none. A date is
    that class, and the name of a transcript without its extension that topic; anything else is a file's whole name, or its path in the course folder."""

    def files(folder: Path, pattern: str):
        return sorted(f for f in folder.rglob(pattern) if f.is_file())

    def named(f: Path) -> bool:
        return name in (f.name, f.relative_to(course).as_posix())

    texts, originals = course / "Materials" / "Transcribed", course / "Materials" / "Originals"
    found: dict[tuple[str, str], tuple[Path | None, Path | None]] = {}
    notes: dict[str, dict[str, list[Path]]] = {}
    for kind in (resolve.ORIGINALS, resolve.TRANSCRIBED):
        for f in resolve.note_files(course, kind):
            notes.setdefault(f.stem, {}).setdefault(kind, []).append(f)
    for stem, kinds in notes.items():
        if (
            stem == name
            or (DATE.fullmatch(name) and stem.startswith(name + "_"))
            or any(named(f) for fs in kinds.values() for f in fs)
        ):
            handed_in = [f for f in kinds.get(resolve.ORIGINALS, []) if named(f)] or kinds.get(resolve.ORIGINALS)
            found["class", stem] = (
                resolve.main_file(handed_in) if handed_in else None,
                kinds.get(resolve.TRANSCRIBED, [None])[0],
            )
    for f in files(originals, "*"):
        if named(f):
            text = texts / f.relative_to(originals).with_suffix("")
            text = text.with_name(text.name + ".md")
            found["material", f.relative_to(originals).as_posix()] = f, text if text.is_file() else None
    for f in files(texts, "*.md"):
        if named(f):
            rel = f.relative_to(texts)
            originals_of = [
                o
                for o in files((originals / rel).parent, "*")
                if o.stem == f.stem and o.parent == (originals / rel).parent
            ]
            found["text", rel.as_posix()] = originals_of[0] if len(originals_of) == 1 else None, f
    if not found and (course / name).is_file():
        found["file", name] = None, course / name
    return list(found.values())


def check_sources(src: Path, records: list[dict], headings) -> tuple[list[str], list[str]]:
    """Problems and warnings, each as 'line: message', from comparing the references of
    the document at src with its course's files. Outside a course folder there is
    nothing to compare with. headings(path) gives the headings of a text as written."""
    from compendium import pdf

    course = src.resolve().parent.parent
    if not (course / "Class Notes").is_dir() and not (course / "Materials").is_dir():
        return [], []
    problems, warnings = [], []
    for r in records:
        name, line = r["source_name"], r["line"]
        found = find_source(course, name)
        if len(found) != 1:
            warnings.append(
                f"{line}: warning: source {r['source']}, {name!r}, "
                + ("is not a class or file of this course" if not found else "names more than one file of this course")
                + "; its page and heading were not checked"
            )
            continue
        original, text = found[0]
        if r["page"]:
            pages = pdf.page_count(original) if original and original.suffix.lower() == ".pdf" else 0
            if not pages:
                warnings.append(
                    f"{line}: warning: the pages of {name!r} could not be counted, so page {r['page']} was not checked"
                )
            elif r["page"] > pages:
                problems.append(f"{line}: {name!r} has {pages} pages, not {r['page']}")
        if r["heading"]:
            if text is None:
                warnings.append(f"{line}: warning: {name!r} has no text version, so the heading was not checked")
            elif r["heading"].strip() not in headings(text):
                problems.append(f"{line}: {name!r} has no heading {r['heading']!r}")
    return problems, warnings
