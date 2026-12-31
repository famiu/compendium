"""How the student studies: instructions that every agent follows. They are kept in the compendium folder's AGENTS.md,
under HEADING, each below the heading of its group. Only those lines and the headings of the groups are written: every
other byte of the file stays, and so does each line that is not changed."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from compendium import edits

FILE, HEADING = "AGENTS.md", "## How I study"
GROUPS = {
    "notes": "### Notes",
    "explanations": "### Explanations",
    "exams": "### Practice and exams",
    "rules": "### Always and never",
}
OTHER = "other"  # the group of the lines under none of these headings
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
class Part:
    """A heading in the section and what is under it, or what comes before the first."""

    group: str
    start: int
    end: int  # after its last line that is not empty
    items: list[Item]
    bare: bool  # whether nothing but the heading and the lines is in it


@dataclass
class Section:
    """Where the section is in the text of the file, and its parts."""

    start: int
    parts: list[Part]

    @property
    def end(self) -> int:
        return self.parts[-1].end

    def items(self, group: str) -> list[Item]:
        return [i for p in self.parts if p.group == group for i in p.items]

    def lines(self) -> dict[str, list[str]]:
        return {group: [i.text for i in self.items(group)] for group in (*GROUPS, OTHER)}


def one_line(text: str) -> str:
    return " ".join(text.split())


def section(text: str) -> Section | None:
    """The first section of HEADING, up to the next heading of its level or above. What is in a block of code or
    a comment is neither a heading nor a line of the list."""
    found = part = None
    inside = ""  # what ends the block of code or comment it is in
    above = None  # before a line of text: where its part ended, and whether that was bare
    goes_on = held = False  # whether an indented line goes on with the last item, or at least belongs to it
    at = 0
    for raw in re.findall(r"[^\n]*\n|[^\n]+", text):
        start, at = at, at + len(raw)
        line = raw.rstrip("\r\n")
        if line.startswith("\ufeff"):
            start, line = start + 1, line[1:]
        in_block, level, m, head = bool(inside), 0, None, None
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
                part = Part(OTHER, start, at, [], True)
                found = Section(start, [part])
                continue
        elif part and above and UNDER.fullmatch(line):  # the line above is the heading
            part.end, part.bare = above
            break
        elif not RULE.fullmatch(line):
            m = ITEM.fullmatch(line)
        if not found or not part:
            continue
        if 0 < level <= 2:
            break
        if head and level == 3:
            name = (head[2] or "").casefold()
            part = Part(next((g for g, h in GROUPS.items() if h[4:].casefold() == name), OTHER), start, at, [], True)
            found.parts.append(part)
            above, goes_on, held = None, False, False
            continue
        was, part.end = (part.end, part.bare), at
        is_text = not (in_block or inside or level or RULE.fullmatch(line))
        above = None
        if m:
            part.items.append(Item(m[1], one_line(m[2]), start, at, at))
            goes_on = held = True
        elif is_text and goes_on and line[0] in " \t":
            item = part.items[-1]
            item.text, item.end, item.tail = f"{item.text} {one_line(line)}", at, at
        else:
            held = held and (in_block or line[:1] in (" ", "\t"))
            if held:
                part.items[-1].tail = at
            goes_on, part.bare = False, False
            above = was if is_text else None
    return found


def grouped(text: str) -> dict[str, list[str]]:
    """The lines of each group, whether it has any or not."""
    now = section(text)
    return now.lines() if now else {group: [] for group in (*GROUPS, OTHER)}


def changed(text: str, groups: dict[str, list[str]]) -> str:
    """The text of the file with groups as the lines of each. Raises edits.Unchanged when it cannot be written so."""
    groups = {group: [line for line in map(one_line, lines) if line] for group, lines in groups.items()}
    new, eol = text, "\r\n" if "\r\n" in text else "\n"
    for group, lines in groups.items():
        if grouped(new)[group] != lines:
            new = regrouped(new, group, lines, eol)
    # The section goes with its last line, once every group is done, so that it stays where it is while it has any.
    now = section(new)
    if now and new != text and len(now.parts) == 1 and now.parts[0].bare and not now.parts[0].items:
        new = without(new, now.start, now.end)
    if grouped(new) != grouped(text) | groups:
        raise edits.Unchanged(f"Compendium could not edit {FILE} as it is written. Ask your agent to make this change.")
    return new


def regrouped(text: str, group: str, lines: list[str], eol: str) -> str:
    """text with lines as those of a group, which are others now. A heading that this leaves with nothing under it goes."""
    now = section(text)
    if now and (items := now.items(group)):
        new = rewritten(text, items, lines, eol)
        after = section(new)
        if lines or group == OTHER or not after:
            return new
        for was, part in reversed(list(zip(now.parts, after.parts, strict=True))):
            if was.group == group and was.items and part.bare:
                new = without(new, part.start, part.end)
        return new
    listed = eol.join(f"- {line}" for line in lines)
    if not now:
        return inserted(
            text, len(text), HEADING + eol * 2 + (GROUPS[group] + eol * 2 if group in GROUPS else "") + listed, eol
        )
    if under := next((p for p in now.parts if p.group == group), None):
        return inserted(text, under.end, listed, eol)
    order = list(GROUPS)
    later = order[order.index(group) + 1 :]
    at = next((p.start for p in now.parts if p.group in later), now.end)
    return inserted(text, at, GROUPS[group] + eol * 2 + listed, eol)


def without(text: str, start: int, end: int) -> str:
    """text without what is from start to end, nor the empty lines after it."""
    return text[:start] + re.sub(r"\A(?:[ \t]*\r?\n)*", "", text[end:])


def inserted(text: str, at: int, new: str, eol: str) -> str:
    """text with new at a place between two lines, and an empty line on either side of it."""
    head, rest = text[:at], text[at:]
    if head and not head.endswith("\n"):
        head += eol
    if head.removeprefix("\ufeff") and not re.search(r"\n[ \t]*\r?\n\Z", head):
        head += eol
    if rest and not re.match(r"[ \t]*\r?\n", rest):
        rest = eol + rest
    return head + new + eol + rest


def rewritten(text: str, items: list[Item], lines: list[str], eol: str) -> str:
    """text with lines in place of its items, of which there is one or more. Those with the same text stay as they are."""

    def ending(item: Item) -> str:
        return re.findall(r"(?:\r?\n)?\Z", text[item.start : item.end])[0]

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
