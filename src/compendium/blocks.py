"""The tags of a document, such as <problem> and <hint>, which hold Markdown with a special meaning.

add() teaches a Markdown parser to read them. A tag stands on a line of its own and is closed by its
name, as in </hint>, or a short one has its text beside it, as in <why>It is the first.</why>. This is
Markdown with a few tags and not XML: what they hold is Markdown, and a < in it needs no escape. The
parser finds a closing tag as it reads what the tag holds, so a tag inside code is code, and the blocks a
document is checked for are the blocks its page is made of. What is wrong with them goes into
env["problems"], as 'line: message'.

A block's tokens are container_<name>_open and _close; the first has the block's lines as its map, its
title as its info, its attributes as meta["attrs"] and whether it is closed as meta["closed"]. A problem's are followed by those of its heading, a
level 3 one with the problem's title. Each item of <choices> is a list item with meta["right"].
"""

import difflib
import re

CALLOUTS = ("note", "tip", "key", "warning", "formula", "added")
FOLDS = {
    "hint": "Hint",
    "solution": "Solution",
    "reveal": "",
}  # closed until opened, each with its label; a reveal has a title instead
# The attributes each tag takes.
TAGS = dict.fromkeys(CALLOUTS, ("title",)) | {
    "figure": ("title",),
    "hint": (),
    "solution": (),
    "reveal": ("title",),
    "set": ("title",),
    "exam": ("id", "title", "time"),
    "problem": ("id", "title", "marks", "time", "priority", "source", "type", "untaught"),
    "part": ("id", "marks"),
    "choices": ("shuffle",),
    "why": (),
    "ask": (),
}
SHORT = (*CALLOUTS, *FOLDS, "why", "ask")  # those that may stand on one line, with inline Markdown
MAX_CHOICES = 26

TAG = re.compile(r"<(/?)([A-Za-z][\w-]*)(?=[\s/>]|$)")
ATTR = re.compile(r"""\s+([A-Za-z][\w-]*)=("[^"]*"|'[^']*')""")
ENTITY = re.compile(r"&(quot|apos|amp|lt|gt);")
CHOICE = re.compile(r"\[([ xX])\](?:[ \t]+|$)")


def name(token) -> str:
    """The name of the block that a token opens or closes, or ""."""
    return m[1] if (m := re.fullmatch(r"container_(\w+)_(?:open|close)", token.type)) else ""


def similar(tag: str) -> str:
    """The tag that a misspelled one is likely to mean, or ""."""
    return tag.lower() if tag.lower() in TAGS else next(iter(difflib.get_close_matches(tag.lower(), TAGS, 1, 0.75)), "")


def value(text: str) -> str:
    return ENTITY.sub(lambda m: {"quot": '"', "apos": "'", "amp": "&", "lt": "<", "gt": ">"}[m[1]], text)


def opening(line: str) -> tuple[str, dict, str, list[str]] | None:
    """A line that opens a block, as the tag's name, its attributes, what is beside it and what is wrong with
    it; None for any other line."""
    m = TAG.match(line)
    if not m or m[1] or m[2] not in TAGS:
        return None
    kind, attrs, problems, pos = m[2], {}, [], m.end()
    while a := ATTR.match(line, pos):
        key, pos = a[1], a.end()
        if key in attrs:
            problems.append(f"'{key}' is given twice")
        elif key not in TAGS[kind]:
            takes = TAGS[kind]
            problems.append(f"unknown attribute '{key}'; <{kind}> takes {', '.join(takes) if takes else 'none'}")
        attrs[key] = value(a[2][1:-1])
    if not (end := re.compile(r"\s*>").match(line, pos)):
        problems.append(
            f"cannot read <{kind}>; write it on one line as <{kind}"
            + (f' {TAGS[kind][0]}="…"' if TAGS[kind] else "")
            + ">, each value in quotes"
        )
        return kind, attrs, "", problems
    return kind, attrs, line[end.end() :].strip(), problems


def choices(state, first: int, line: int, problem) -> None:
    """Read the list in <choices>, whose tokens start at first: whether each item is the right one goes in its
    meta, and its [x] or [ ] out of its text."""
    tokens, level = state.tokens, state.tokens[first].level if first < len(state.tokens) else 0
    items, i = [], first
    if (
        any(
            (t.level == level and t.nesting == 1 and t.type != "bullet_list_open")
            or (t.level == level and not t.nesting)
            for t in tokens[first:]
        )
        or sum(t.level == level and t.type == "bullet_list_open" for t in tokens[first:]) != 1
    ):
        problem(
            "<choices> holds one list and nothing else: '- [x]' before the right choice and '- [ ]' before each other",
            line,
        )
        return
    while i < len(tokens):
        t = tokens[i]
        if t.type == "list_item_open" and t.level == level + 1:
            text = tokens[i + 2] if tokens[i + 1].type == "paragraph_open" else None
            if not (text and (m := CHOICE.match(text.content))):
                problem("a choice starts with '[x]' when it is the right one and '[ ]' when it is not", t.map[0])
            else:
                t.meta["right"] = m[1] != " "
                items.append(t.meta["right"])
                text.content = text.content[m.end() :].lstrip()
                if not text.content:
                    del tokens[i + 1 : i + 4]
            held = []
            for x in tokens[i + 1 :]:
                if x.level <= t.level:
                    break
                if x.level == t.level + 1 and x.nesting >= 0:
                    held.append(name(x))
            if "why" in held[:-1]:
                problem("a choice ends with its <why>", t.map[0])
            if not [h for h in held if h != "why"]:
                problem("a choice needs text of its own", t.map[0])
        i += 1
    if not 2 <= len(items) <= MAX_CHOICES:
        problem(f"<choices> has 2 to {MAX_CHOICES} choices", line)
    elif items.count(True) != 1:
        problem("one choice is the right one, with '[x]'" + ("" if any(items) else "; none is"), line)


def add(md, names=tuple(TAGS)) -> None:
    """Have the parser md read the tags of these names."""

    def misplaced(kind: str, opened: list, state) -> str:
        """Why a block cannot go where it is, or ""."""
        inside = [b["name"] for b in opened]
        parent = inside[-1] if inside else ""
        direct = state.level == (opened[-1]["level"] if opened else 0)
        parents = {"exam": ("",), "set": ("", "exam"), "problem": ("", "exam", "set")}
        if (kind in parents and parent not in parents[kind]) or (kind in (*parents, "part", "choices") and not direct):
            article = "an" if kind == "exam" else "a"
            return f"{article} <{kind}> cannot go inside " + (
                f"the <{parent}> opened on line {opened[-1]['line'] + 1}" if direct and parent else "a list or quote"
            )
        if kind == "part" and parent != "problem":
            return "a <part> goes in a <problem>"
        if kind == "choices" and parent not in ("problem", "part"):
            return "<choices> goes in a <problem> or a <part>"
        if kind == "why" and (parent != "choices" or direct):
            return "a <why> goes in <choices>, indented under the choice it explains"
        if "choices" in inside and (kind != "why" and kind != "figure"):
            return f"a <{kind}> cannot go inside <choices>"
        if inside and "ask" in (kind, parent):
            return f"{'an' if kind[0] in 'aeiou' else 'a'} <{kind}> cannot go inside the <{parent}> opened on line {opened[-1]['line'] + 1}"
        alike = [CALLOUTS, tuple(FOLDS)] + ([("figure", *CALLOUTS)] if kind == "figure" else [])
        if holder := next((b for b in opened for group in alike if kind in group and b["name"] in group), None):
            return f"a <{kind}> cannot go inside the <{holder['name']}> opened on line {holder['line'] + 1}"
        if "figure" in inside:
            return f"a <{kind}> cannot go inside a <figure>, which holds diagrams and their captions"
        return ""

    def block(state, start: int, end: int, silent: bool) -> bool:
        if state.is_code_block(start):
            return False
        text = state.src[state.bMarks[start] + state.tShift[start] : state.eMarks[start]].rstrip()
        m = TAG.match(text)
        if not m or m[2] not in TAGS:
            return False
        if silent:  # it ends a paragraph
            return True
        kind = m[2]
        opened = state.env.setdefault("blocks", [])  # those open here, the innermost last
        problems = state.env.setdefault("problems", [])

        def problem(message: str, line: int = start) -> None:
            problems.append(f"{line + 1}: {message}")

        if m[1]:
            if text != f"</{kind}>":
                problem(f"</{kind}> stands alone on its line")
            closes = next((i for i in range(len(opened) - 1, -1, -1) if opened[i]["name"] == kind), None)
            if closes is None:
                problem(f"</{kind}> closes nothing: no <{kind}> is open here")
                state.line = start + 1
                return True
            inner = opened[-1]
            if opened[closes] is not inner:
                problem(
                    f"</{kind}> comes before </{inner['name']}>, for the <{inner['name']}> opened on line {inner['line'] + 1}"
                )
            elif state.level != inner["level"]:
                problem(
                    f"</{kind}> is inside a list or quote, and the <{kind}> it closes was opened outside it, on line {inner['line'] + 1}"
                )
            for b in opened[closes:]:
                b["end"] = start
            state.line = end  # the block's own call of tokenize ends here
            return True

        if not (tag := opening(text)):
            return False
        _, attrs, beside, wrong = tag
        for message in wrong:
            problem(message)
        if kind not in names:
            problem(f"<{kind}> cannot go here")
        elif why := misplaced(kind, opened, state):
            problem(why)
        closing = f"</{kind}>"
        short = beside.endswith(closing)
        if short and kind not in SHORT:
            problem(f"<{kind}> and {closing} stand on lines of their own")
        elif beside and not short:
            problem(
                f"what <{kind}> holds goes on the lines after it"
                + (f", or all of it on one line that ends with {closing}" if kind in SHORT else "")
            )

        token = state.push(f"container_{kind}_open", "div", 1)
        token.block, token.markup, token.info = True, "<", attrs.get("title", "").strip()
        token.meta = {"attrs": attrs, "closed": False}
        if kind == "problem":
            for type_, nesting in ("heading_open", 1), ("inline", 0), ("heading_close", -1):
                t = state.push(type_, "" if type_ == "inline" else "h3", nesting)
                t.map = [start, start + 1]
                if type_ == "inline":
                    t.content, t.children = token.info, []
        first = len(state.tokens)
        if beside:
            for type_, nesting in ("paragraph_open", 1), ("inline", 0), ("paragraph_close", -1):
                t = state.push(type_, "" if type_ == "inline" else "p", nesting)
                t.map = [start, start + 1]
                if type_ == "inline":
                    t.content, t.children = beside.removesuffix(closing).strip(), []
                    if not t.content:
                        problem(f"<{kind}> is empty")
        this = {"name": kind, "line": start, "level": state.level, "end": start if short else None}
        if not short:
            opened.append(this)
            parent, state.parentType = state.parentType, "container"
            state.line = start + 1  # where it stays when nothing follows
            state.md.block.tokenize(state, start + 1, end)
            state.parentType = parent
            opened.pop()
        if this["end"] is None:
            problem(f"<{kind}> is never closed with {closing}")
        after = state.line if this["end"] is None else this["end"] + 1
        token.map = [start, after]
        token.meta["closed"] = this["end"] is not None
        if kind == "choices":
            choices(state, first, start, problem)
        state.push(f"container_{kind}_close", "div", -1).block = True
        # A line that closes this block and one around it ends that one here too.
        state.line = end if opened and opened[-1]["end"] is not None else after
        return True

    md.block.ruler.before("fence", "blocks", block, {"alt": ["paragraph", "reference", "blockquote", "list"]})
