"""Changing a transcript from its page in the Library: reading the block of
source a review mark stands in, saving an edit of it, resolving marks, which
removes them from the source, and telling where marks are, to ask about
them.

A mark is found the way document.py records it: its text (src), the lines
[start, end) of the block it stands in (at), and how many marks with the same
text come before it there (nth). The block edited with it (block) holds at,
and for a mark standing alone after display maths or a diagram, that block too.
"""

import hashlib
import re

from compendium.document import code_lines, make_md


class Conflict(Exception):
    """The source is not what the page was made from."""


def version(raw: bytes) -> str:
    """The version of a source: changes whenever its bytes do."""
    return hashlib.sha256(raw).hexdigest()[:16]


def encoded(text: str, before: bytes) -> bytes:
    """An edited text as bytes, with the line endings and mark at the start that the source had before."""
    mark = b"\xef\xbb\xbf" if before.startswith(b"\xef\xbb\xbf") else b""
    return mark + text.replace("\n", "\r\n" if b"\r\n" in before else "\n").encode("utf-8")


def line_span(text: str, lines) -> tuple[int, int]:
    """The offsets of lines [start, end) of text, newline of the last included."""
    start, end = lines
    starts = [0] + [m.end() for m in re.finditer("\n", text)]
    if not 0 <= start < end <= len(starts):
        raise Conflict(f"lines {start + 1}-{end} are not in the source")
    return starts[start], starts[end] if end < len(starts) else len(text)


def pattern(src: str) -> str:
    """A pattern matching src with any run of whitespace in place of each of its
    own: inside a list or callout the parser sees a line without its indent."""
    return r"\s+".join(map(re.escape, src.split()))


def locate(text: str, src: str, at, nth: int) -> tuple[int, int]:
    """The offsets of the mark in text; raises Conflict when it is not there."""
    lo, hi = line_span(text, at)
    hits = [(lo + m.start(), lo + m.end()) for m in re.finditer(pattern(src), text[lo:hi])]
    if not 0 <= nth < len(hits):
        raise Conflict("the place to check is no longer where the page shows it")
    return hits[nth]


def where(text: str, mark: dict) -> dict:
    """The mark as the source has it, and the line it starts on, counted from 1."""
    s, e = locate(text, mark["src"], mark["at"], mark["nth"])
    return {"text": text[s:e], "line": text.count("\n", 0, s) + 1}


def read(text: str, mark: dict) -> dict:
    """The block to edit with a mark, where the mark is in it, and its line."""
    if not (mark["block"][0] <= mark["at"][0] and mark["at"][1] <= mark["block"][1]):
        raise Conflict("the mark is outside its block")
    lo, hi = line_span(text, mark["block"])
    s, e = locate(text, mark["src"], mark["at"], mark["nth"])
    return {"text": text[lo:hi], "mark": [s - lo, e - lo], "line": text.count("\n", 0, s) + 1}


COMMENT = re.compile(r"[ \t]*(//|#|--|%|/\*|<!--)[ \t]*$")  # a comment opened just before a mark in code
CLOSER = {"/*": "*/", "<!--": "-->"}
OPENERS = "([{\"'`"
CLOSERS = ".,;:!?)]}\"'`"


def remove(text: str, start: int, end: int) -> str:
    """text without the mark at [start, end), and without what only it needed:
    the space before it, a comment in a code block holding nothing else, or a
    line or paragraph that held only the mark."""
    ls = text.rfind("\n", 0, start) + 1
    le = text.find("\n", end)
    le = len(text) if le < 0 else le
    before, after = text[ls:start], text[end:le]
    in_code = text.count("\n", 0, start) in code_lines(make_md(True).parse(text))
    comment = COMMENT.search(before) if in_code else None
    if comment and re.fullmatch(r"[ \t]*" + re.escape(CLOSER.get(comment[1], "")) + r"[ \t]*", after):
        line = before[: comment.start()]
    elif not before.strip():
        line = before + after.lstrip(" \t")  # the indent stays
    else:
        left, right = before.rstrip(" \t"), after.lstrip(" \t")
        gap_before, gap_after = left != before, right != after
        if gap_before and gap_after:
            space = bool(right)
        elif gap_before or gap_after:
            space = bool(right) and left[-1] not in OPENERS and right[0] not in CLOSERS
        else:
            space = False
        line = left + (" " if space else "") + right
    if line.strip():
        return text[:ls] + line + text[le:]
    # The line held only the mark: it goes, and so does a blank line it leaves doubled.
    lines = text.split("\n")
    i = text.count("\n", 0, ls)
    del lines[i]
    if 0 < i < len(lines) and not lines[i - 1].strip() and not lines[i].strip():
        del lines[i]
    return "\n".join(lines)


def resolve(text: str, marks: list[dict]) -> str:
    """text with each of marks removed."""
    spans = {locate(text, m["src"], m["at"], m["nth"]) for m in marks}
    for start, end in sorted(spans, reverse=True):  # from the last, which leaves the others where they are
        text = remove(text, start, end)
    return text


def save(text: str, mark: dict, new_block: str, resolve: bool) -> tuple[str, bool]:
    """text with the mark's block replaced by new_block and, if resolve, the mark
    removed from it. Also whether the mark was removed: not when the edit
    changed the mark itself, which the edit then decides."""
    old = read(text, mark)
    lo, hi = line_span(text, mark["block"])
    old_block = old["text"]
    if old_block.endswith("\n") and not new_block.endswith("\n"):
        new_block += "\n"
    out = text[:lo] + new_block + text[hi:]
    if not resolve:
        return out, False
    s, e = old["mark"]
    m = old_block[s:e]
    if new_block[:e] == old_block[:e]:  # nothing before it or in it changed
        pos = s
    elif len(new_block) - len(old_block) + s >= 0 and new_block[len(new_block) - len(old_block) + s :] == old_block[s:]:
        pos = len(new_block) - len(old_block) + s  # it and everything after it are unchanged
    else:
        # Changed on both sides: the same mark if the block has as many marks with its text as before.
        before = [x.start() for x in re.finditer(re.escape(m), old_block)]
        now = [x.start() for x in re.finditer(re.escape(m), new_block)]
        pos = now[before.index(s)] if len(now) == len(before) and s in before else None
    if pos is None:
        return out, False
    return remove(out, lo + pos, lo + pos + len(m)), True
