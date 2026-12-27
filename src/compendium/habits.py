"""The list of how the student studies, which every agent follows. It is kept in the compendium folder's AGENTS.md,
under HEADING. Only its lines are written: every other byte of the file stays, and so does each line that is not changed."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from compendium import edits

FILE, HEADING = "AGENTS.md", "## How I study"
HEAD = re.compile(r" {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*")
ITEM = re.compile(r"([ \t]*(?:[-*+]|\d{1,9}[.)])[ \t]+)(\S.*)")
RULE = re.compile(r"[ \t]*([-*_])(?:[ \t]*\1){2,}[ \t]*")
UNDER = re.compile(r" {0,3}(?:=+|-+)[ \t]*")  # beneath a line, makes a heading of it
FENCE = re.compile(r"[ \t]*(`{3,}|~{3,})")


@dataclass
class Item:
    mark: str  # what stands before its text
    text: str  # in one line
    start: int
    end: int  # after its last line, line end included
    tail: int  # after what else belongs to it, such as a paragraph beneath it


@dataclass
class Section:
    """Where the section is in the text of the file, and its lines."""

    start: int
    end: int  # after its last line that is not empty
    items: list[Item]
    bare: bool  # whether nothing but the heading and the lines is in it


def one_line(text: str) -> str:
    return " ".join(text.split())


def section(text: str) -> Section | None:
    """The first section of HEADING, up to the next heading of its level or above. What is in a block of code or
    a comment is neither a heading nor a line of the list."""
    found = None
    inside = ""  # what ends the block of code or comment it is in
    above = None  # before a line of text: where the section ended, and whether it was bare
    goes_on = held = False  # whether an indented line goes on with the last item, or at least belongs to it
    at = 0
    for raw in re.findall(r"[^\n]*\n|[^\n]+", text):
        start, at = at, at + len(raw)
        line = raw.rstrip("\r\n")
        if line.startswith("\ufeff"):
            start, line = start + 1, line[1:]
        in_block, level, m = bool(inside), 0, None
        if inside:
            if (
                inside in line
                if inside == "-->"
                else re.fullmatch(rf"[ \t]*{re.escape(inside)}{re.escape(inside[0])}*[ \t]*", line)
            ):
                inside = ""
        elif fence := FENCE.match(line):
            inside = fence[1]
        elif line.lstrip().startswith("<!--"):
            inside = "" if "-->" in line else "-->"
        elif not line.strip():
            above, goes_on = None, False
            continue
        elif head := HEAD.fullmatch(line):
            level = len(head[1])
            if not found and level == 2 and (head[2] or "").casefold() == HEADING[3:].casefold():
                found = Section(start, at, [], True)
                continue
        elif above and UNDER.fullmatch(line):  # the line above is the heading
            found.end, found.bare = above
            break
        elif not RULE.fullmatch(line):
            m = ITEM.fullmatch(line)
        if not found:
            continue
        if 0 < level <= 2:
            break
        was, found.end = (found.end, found.bare), at
        is_text = not (in_block or inside or level or RULE.fullmatch(line))
        above = None
        if m:
            found.items.append(Item(m[1], one_line(m[2]), start, at, at))
            goes_on = held = True
        elif is_text and goes_on and line[0] in " \t":
            item = found.items[-1]
            item.text, item.end, item.tail = f"{item.text} {one_line(line)}", at, at
        else:
            held = held and (in_block or line[:1] in (" ", "\t"))
            if held:
                found.items[-1].tail = at
            goes_on, found.bare = False, False
            above = was if is_text else None
    return found


def changed(text: str, lines: list[str]) -> str:
    """The text of the file with lines as the list. Raises edits.Unchanged when it cannot be written so."""
    lines = [line for line in map(one_line, lines) if line]
    now = section(text)
    items = now.items if now else []
    if [i.text for i in items] == lines:
        return text
    eol = "\r\n" if "\r\n" in text else "\n"
    if items and (lines or not now.bare):
        new = rewritten(text, items, lines, eol)
    elif not lines:
        after = re.match(r"(?:[ \t]*\r?\n)*", text[now.end :]).end()  # the empty lines up to the next heading
        new = text[: now.start] + text[now.end + after :]
    else:
        listed = eol.join(f"- {line}" for line in lines)
        put = now.end if now else len(text)
        head, rest = text[:put], text[put:]
        if head and not head.endswith("\n"):
            head += eol
        if head.removeprefix("\ufeff") and not re.search(r"\n[ \t]*\r?\n\Z", head):
            head += eol
        if rest and not re.match(r"[ \t]*\r?\n", rest):
            rest = eol + rest
        new = head + ("" if now else HEADING + eol * 2) + listed + eol + rest
    made = section(new)
    if [i.text for i in made.items] != lines if made else lines:
        raise edits.Unchanged(f"Compendium could not edit {FILE} as it is written. Ask your agent to make this change.")
    return new


def rewritten(text: str, items: list[Item], lines: list[str], eol: str) -> str:
    """text with lines in place of its items, of which there is one or more. Those with the same text stay as they are."""

    def ending(item: Item) -> str:
        return re.search(r"(?:\r?\n)?\Z", text[item.start : item.end])[0]

    changes = []  # from, to and what stands there
    for what, a, b, c, d in SequenceMatcher(None, [i.text for i in items], lines, autojunk=False).get_opcodes():
        if what == "equal":
            continue
        both = min(b - a, d - c)
        for item, line in zip(items[a : a + both], lines[c : c + both], strict=True):
            changes.append((item.start, item.end, item.mark + line + ending(item)))
        changes += [(item.start, item.end, "") for item in items[a + both : b]]
        if not (more := lines[c + both : d]):
            continue
        near = items[a + both - 1] if a + both else None
        # As the last line before it that is not beneath another, or as the first.
        like = next(
            (
                i
                for i in reversed(items[: a + both])
                if len(i.mark) - len(i.mark.lstrip()) <= len(items[0].mark) - len(items[0].mark.lstrip())
            ),
            items[0],
        )
        number = re.search(r"\d+", like.mark)
        marks = [
            like.mark if not number else like.mark.replace(number[0], str(int(number[0]) + n + (near is not None)), 1)
            for n in range(len(more))
        ]
        added = [mark + line for mark, line in zip(marks, more, strict=True)]
        if not near:
            changes.append((items[0].start, items[0].start, "".join(line + eol for line in added)))
        elif text[: near.tail].endswith("\n"):
            changes.append((near.tail, near.tail, "".join(line + eol for line in added)))
        else:  # the file ends without a line end
            changes.append((near.tail, near.tail, "".join(eol + line for line in added)))
    out, at = [], 0
    for start, end, new in sorted(changes, key=lambda c: c[:2]):
        out += [text[at:start], new]
        at = end
    return "".join(out) + text[at:]


def version(text: str) -> str:
    """Of the section alone, so that the rest of the file may change while the page is open."""
    now = section(text)
    return hashlib.sha256(text[now.start : now.end].rstrip().encode("utf-8")).hexdigest()[:16] if now else ""
