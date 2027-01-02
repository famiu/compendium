"""The questions of a document: what a problem, a part of one, a set of them and the choices of one are made of.

read() gives the problems of a document's tokens (blocks.py) and what is wrong with them. arrange() readies the tokens
for a page: it numbers the sets, letters the parts, adds up a problem's marks and puts each question's choices in an order
that says nothing of the right one. in_answer() leaves of them what an answer in Ask may hold. The page's script
(assets/questions.js) checks a choice.
"""

import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

from compendium import blocks

ID = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
NUMBER = re.compile(r"\d+(\.\d+)?")
PRIORITY = {"first": "Do first", "if-time": "If time", "skip": "Safe to skip"}


@dataclass
class Question:
    """A problem or a part of one: where its block opens and closes in the tokens, and what is straight in it."""

    start: int
    line: int
    kind: str
    end: int = 0
    attrs: dict = field(default_factory=dict)
    parts: list = field(default_factory=list)
    answers: list = field(default_factory=list)  # (name, line) of each <choices> and numeric check
    solution: int = 0  # the line on which its last solution closes


def fence_name(tok) -> str:
    return (tok.info.split() or [""])[0] if tok.type == "fence" else ""


def read(tokens: list) -> tuple[list[Question], list[str]]:
    """The problems, each with its parts, and what is wrong with them, as 'line: message'."""
    out: list[Question] = []
    opened: list[Question] = []
    wrong, ids, sets, exams = [], {}, [], []

    def at(line: int, message: str) -> None:
        wrong.append(f"{line}: {message}")

    for i, t in enumerate(tokens):
        kind, line = blocks.name(t), t.map[0] + 1 if t.map else 0
        q = opened[-1] if opened else None
        if kind in ("exam", "problem", "part") and t.nesting == 1:
            attrs = t.meta["attrs"]
            for message in attribute_problems(kind, attrs):
                at(line, message)
            if kind != "part" and (key := attrs.get("id")):
                first, tag = ids.setdefault(key, (line, kind))
                if first != line:
                    at(line, f"the {tag} on line {first} has the id {key!r} already")
        if kind == "exam" and t.nesting == 1:
            exams.append((line, len(out), attrs.get("id")))
            if not re.fullmatch(r"0*[1-9][0-9]*", attrs.get("time", "")):
                at(line, 'give the exam a time in whole minutes above zero, as in time="60"')
        elif kind == "exam" and exams:
            start, before, _ = exams.pop()
            if len(out) == before:
                at(start, "put at least one <problem> in the exam")
        elif kind in ("problem", "part") and t.nesting == 1:
            this = Question(i, line, kind, attrs=attrs)
            if kind == "problem":
                out.append(this)
                if exams:
                    t.meta["exam"] = exams[-1][2]
                if sets:
                    sets[-1]["problems"] += 1
            elif q and q.kind == "problem":
                if any(p.attrs.get("id") == attrs.get("id") and attrs.get("id") for p in q.parts):
                    at(line, f"another part of this problem has the id {attrs['id']!r}")
                q.parts.append(this)
            opened.append(this)
        elif kind in ("problem", "part") and q:
            q.end = i
            if q.parts and q.answers:
                at(q.answers[0][1], "a problem with parts is answered in them: put this in a <part>")
            if q.parts and "marks" in q.attrs and any("marks" in p.attrs for p in q.parts):
                at(q.line, "the marks go on the parts, which add up to the problem's")
            if len(q.parts) == 1:
                at(q.parts[0].line, "a problem has two parts or more, or none")
            if exams and kind == "problem":
                for message_line, message in exam_marks(q):
                    at(message_line, message)
            names = [n for n, _ in q.answers]
            if names.count("choices") > 1 or len(set(names)) > 1:
                at(q.answers[1][1], f"a {q.kind} is answered in one way; give each question a <part> of its own")
            opened.pop()
        elif kind == "set" and t.nesting == 1:
            sets.append({"line": line, "level": t.level + 1, "problems": 0})
        elif kind == "set" and sets:
            s = sets.pop()
            if s["problems"] < 2:
                at(s["line"], "a <set> holds what its problems share, then two problems or more")
        elif q and ((kind == "choices" and t.nesting == 1) or fence_name(t) == "numeric"):
            q.answers.append((kind or "numeric", line))
        elif q and kind == "solution" and t.nesting == 1:
            q.solution = t.map[1]
        if (
            sets
            and sets[-1]["problems"]
            and t.map
            and t.nesting >= 0
            and t.level == sets[-1]["level"]
            and kind != "problem"
        ):
            at(line, "what the problems of a <set> share goes before the first of them")
    for q in [x for p in out for x in (p, *p.parts)]:
        last = next((t for t in tokens[q.start : q.end] if t.map and t.nesting >= 0 and t.map[0] >= q.solution), None)
        if q.solution and last:
            at(
                last.map[0] + 1,
                f"nothing follows a {q.kind}'s last solution, which closes on line {q.solution}; "
                f"put this in the solution or after the {q.kind}",
            )
    return out, wrong


def attribute_problems(kind: str, attrs: dict) -> list[str]:
    out = []
    if not ID.fullmatch(attrs.get("id", "")):
        article = "an" if kind == "exam" else "a"
        out.append(f'{article} {kind} has an id of letters, digits and hyphens, as in <{kind} id="binary-search">')
    for key, value in attrs.items():
        if key == "untaught":
            if value != "true":
                out.append("it is untaught=\"true\", or without 'untaught'")
        elif not value.strip() and key != "id":
            out.append(f"attribute '{key}' needs a value")
        elif key == "priority" and value not in PRIORITY:
            out.append(f"priority must be one of {', '.join(PRIORITY)}")
        elif key == "marks" and not NUMBER.fullmatch(value):
            out.append('marks must be a number, as in marks="10"')
    return out


def exam_marks(q: Question) -> list[tuple[int, str]]:
    """Every answer in an exam has marks. A single allocation for several parts gives each an equal share."""
    wrong = []
    for item in [q] if "marks" in q.attrs else q.parts or [q]:
        marks = item.attrs.get("marks", "")
        if not marks:
            wrong.append((item.line, f'give each {item.kind} in an exam marks, as in marks="2"'))
        elif NUMBER.fullmatch(marks):
            halves = Decimal(marks) * 2
            if not marks.isascii() or not halves or halves != int(halves):
                wrong.append((item.line, "give the answer a positive number of whole or half marks"))
            elif item.parts and int(halves) % len(item.parts):
                wrong.append(
                    (item.line, "these marks cannot be shared equally in half marks; put marks on each <part> instead")
                )
    return wrong


def in_answer(tokens: list, env: dict) -> list:
    """The tokens of an agent's answer, before their text is parsed. Its choices work when one of them is right and
    are a plain list otherwise. Of the other tags of a question only what they hold is left, as text.
    env["unfinished"] is the line, from 0, of the choices of a question that is not closed."""
    out, held, part, i = [], [], 0, 0  # held: for each open tag that is left out, whether it is closed
    while i < len(tokens):
        t, kind = tokens[i], blocks.name(tokens[i])
        i += 1
        if kind in ("exam", "set", "problem", "part"):
            if t.nesting == -1:
                held.pop()
                continue
            held.append(t.meta["closed"])
            part = part + 1 if kind == "part" else 0 if kind == "problem" else part
            if kind == "problem" and not t.info:
                i += 3  # its heading
            elif kind == "part" and tokens[i].type == "paragraph_open":
                tokens[i + 1].content = f"{letters(part)}. {tokens[i + 1].content}"
            continue
        t.level -= len(held)
        if kind != "choices" or t.nesting != 1:
            out.append(t)
            continue
        end = next(
            n
            for n in range(i, len(tokens))
            if tokens[n].type == "container_choices_close" and tokens[n].level == t.level + len(held)
        )
        inside = tokens[i:end]
        for x in (*inside, tokens[end]):
            x.level -= len(held)
        i = end + 1
        right = [x.meta.get("right") for x in inside if x.type == "list_item_open" and x.level == t.level + 2]
        if not (t.meta["closed"] and all(held)):
            env.setdefault("unfinished", t.map[0])
        if len(right) > 1 and None not in right and right.count(True) == 1:
            out += [t, *inside, tokens[end]]
            continue
        why = False
        for x in inside:
            why = why or blocks.name(x) == "why"
            if not why:
                x.level -= 1
                out.append(x)
            elif x.type == "container_why_close":
                why = False
    return out


def letters(n: int) -> str:
    """The nth letter of a list, from 1: a, b, … z, aa."""
    return (letters((n - 1) // 26) if n > 26 else "") + chr(97 + (n - 1) % 26)


def total(parts: list[Question]) -> str:
    marks = [Decimal(p.attrs["marks"]) for p in parts if NUMBER.fullmatch(p.attrs.get("marks", ""))]
    return f"{sum(marks, Decimal(0)).normalize():f}" if marks and len(marks) == len(parts) else ""


def arrange(tokens: list, text: str) -> list:
    """The tokens for a page of the document written in text."""
    found, _ = read(tokens)
    for q in found:
        for n, p in enumerate(q.parts, 1):
            if "exam" in tokens[q.start].meta and NUMBER.fullmatch(q.attrs.get("marks", "")):
                p.attrs["marks"] = f"{(Decimal(q.attrs['marks']) / len(q.parts)).normalize():f}"
            tokens[p.start].meta["letter"] = letters(n)
        if marks := total(q.parts):
            q.attrs.setdefault("marks", marks)
    number, inside = 0, None
    for t in tokens:
        kind = blocks.name(t)
        if kind == "set" and t.nesting == 1:
            inside = t
            t.meta["first"] = number + 1
        elif kind == "set" and inside:
            inside.meta["last"], inside = number, None
        elif kind == "problem" and t.nesting == 1:
            number += 1
    lines, out, i, asked = text.split("\n"), [], 0, ""
    while i < len(tokens):
        t = tokens[i]
        kind = blocks.name(t)
        if kind in ("problem", "part") and t.nesting == 1:
            asked = f"{asked if kind == 'part' else ''}{t.meta['attrs'].get('id', '')}/"
        out.append(t)
        i += 1
        if kind != "choices" or t.nesting != 1:
            continue
        end = next(
            n
            for n in range(i, len(tokens))
            if tokens[n].type == "container_choices_close" and tokens[n].level == t.level
        )
        items, before, after = [], [], []
        for x in tokens[i:end]:
            if x.type == "list_item_open" and x.level == t.level + 2:
                items.append([])
            (
                items[-1]
                if (items and x.type != "bullet_list_close") or (items and x.level > t.level + 1)
                else after
                if items
                else before
            ).append(x)
        seen = Counter()  # choices with the same text are told apart by the order they are written in
        for x in items:
            why = next((y.map[0] for y in x if blocks.name(y) == "why" and y.nesting == 1), x[0].map[1])
            said = "\n".join(lines[x[0].map[0] : why]).partition("]")[2].strip()
            x[0].meta["key"] = hashlib.sha256(f"{said}\n{seen[said]}".encode()).hexdigest()[:16]
            seen[said] += 1
        if t.meta["attrs"].get("shuffle") != "false":
            items.sort(
                key=lambda x: hashlib.sha256(
                    (asked + "\n".join(lines[x[0].map[0] : x[0].map[1]]).partition("]")[2].strip()).encode()
                ).digest()
            )
        for n, x in enumerate(items):
            x[0].meta["choice"] = n
        t.meta |= {
            "right": next((n for n, x in enumerate(items) if x[0].meta.get("right")), 0),
            "columns": columns(items),
        }
        out += [*before, *(y for x in items for y in x), *after]
        i = end
    return out


def columns(items: list[list]) -> int:
    """How many choices go beside one another where there is room: short ones in two or four columns, as on paper."""
    if any(
        blocks.name(x) or x.type in ("fence", "table_open", "math_block", "code_block") for item in items for x in item
    ):
        return 1
    longest = max(
        sum(len(re.sub(r"\\[a-zA-Z]+|[{}$^_\\]", "", x.content)) for x in item if x.type == "inline") for item in items
    )
    return 1 if longest > 26 or len(items) < 4 else 4 if longest <= 9 and len(items) == 4 else 2
