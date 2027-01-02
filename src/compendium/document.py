"""Check a Markdown document and build its HTML page.

Usage: compendium document DOC.md [OUT.html] [--require KEY,...] [--marks] [--check DIR]

Without OUT.html the document is checked and rendered, and no page is written.

The document is written to the skill's references/document-format.md: YAML front matter
with a title, then the body. It is checked against that format first, and any problem
stops the build with its line number.

--require KEY,... also requires those front matter keys.

--marks: the document is a transcript of handwritten notes, as one in a course's
Class Notes/Transcribed folder always is. Review marks
([? p3], [? p3: note], [illegible p3], [fixed p3: note], [completed p3: note])
are checked and shown.

A label in a `plot` or `schemdraw` diagram too close to a line, marker,
outline or another label is a warning, printed to stderr; the page is still
built. A `plot` label with gid="overlap-ok" is exempt.

--check DIR writes a PNG of every diagram to DIR, numbered in document order
(diagramNN_<kind>.png), for comparing against the scans, and lists the
svg blocks and the labels marked overlap-ok. It needs the Cairo library.
"""

# Everything is rendered here, so the page is static HTML that reads without scripts and makes
# no network requests: Markdown, maths as MathML (maths.py), code coloured by Shiki
# (engine.py), diagrams as SVG (diagrams.py), with the fonts subset to the characters the page
# uses and embedded (fonts.py). An activity is its own page (assets/activity-frame.html, with
# assets/activity-lab.js when it uses lab) in a sandboxed frame, the one part that needs
# scripts: a `numeric` check (numeric.py) reads as a form to fill in on paper, and `references`
# (citations.py) as plain citations. The page is assets/document-template.html.
#
# render_text() turns a document into its rendered content, and assemble() makes the page of
# that content, either standalone or linking the font files served at a URL prefix, with
# optional navigation HTML above the document. The command line writes the standalone page.
import argparse
import datetime
import hashlib
import html
import json
import re
import sys
import textwrap
import xml.etree.ElementTree as ET
from functools import cache
from pathlib import Path
from typing import Any

from compendium import ASSETS, blocks, citations, diagrams, numeric, questions
from compendium.blocks import CALLOUTS, FOLDS
from compendium.diagrams import ALLOWED, DIAGRAMS, OVERLAP_OK, DiagramError, active_markup
from compendium.engine import engine, highlight, v8
from compendium.fonts import fonts_css, linked_fonts_css, text_fonts_css
from compendium.maths import MATH_DISPLAY, flow_points, prerender_tex, render_tex, wrap_points
from compendium.questions import PRIORITY, fence_name

TEMPLATE = ASSETS / "document-template.html"
SHARED = ASSETS / "shared"  # styles and script that pages have in common

ADDED_TITLE = re.compile(
    r"(Copied from|Adapted from|Checked by the agent against) \S.*"
    r"|Worked by the agent( from \S.*)?"
)
ACTIVITY_FRAME = ASSETS / "activity-frame.html"
# A document's role is what it is: "transcript", of class notes, the one with review marks;
# "material", the text of a course material; or "practice", material written to study with,
# the one that takes problems, activities, checks and references.
PRACTICE_BLOCKS = {
    "exam": "an exam",
    "problem": "a problem",
    "set": "a set of problems",
    "activity": "an activity",
    "numeric": "a numeric check",
    "references": "a references block",
    "ask": "an <ask>",
}
MAX_SHORTCUTS = 3
# After a link that stands alone: it goes to a page of the site or of the document, or leaves for another.
GO_ICON, LEAVE_ICON = (
    f'<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="{d}"/></svg>'
    for d in ("M2.5 8h11M9 3.5 13.5 8 9 12.5", "M4 12 12 4M5.5 4H12v6.5")
)
ASK_ICON = (
    '<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" '
    'stroke-linejoin="round"><path d="M4.5 2.75h7A2.25 2.25 0 0 1 13.75 5v4a2.25 2.25 0 0 1-2.25 2.25H8L5 13.75v-2.5h-.5A2.25 2.25 0 0 1 2.25 9V5A2.25 2.25 0 0 1 4.5 2.75z"/></svg>'
)
MARK_KINDS = {"?": "Unsure", "illegible": "Illegible", "fixed": "Fixed", "completed": "Completed"}
MARK_CSS = {"?": "unsure", "illegible": "illegible", "fixed": "fixed", "completed": "completed"}
SYMBOLS = {"★": "star", "⚠": "warn", "✓": "ok"}

FRONT = re.compile(r"\A---\n(.*?)^---[ \t]*\n", re.MULTILINE | re.DOTALL)
CODE_SPAN = re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)")
MATH = re.compile(r"\$\$.*?\$\$|(?<![\\$])\$(?!\$).+?(?<![\\$])\$", re.DOTALL)
MARK_START = re.compile(r"\[(\?|illegible|fixed|completed)(?=[\s\]:])")
MARK_FULL = re.compile(r"(\?|illegible|fixed|completed) p(\d+)(?:: (\S.*))?", re.DOTALL)
REQUEST_START = re.compile(r"\[@(?:add(?=\])|(?:add|note): (?=[^\s\]]))")  # a request in the user's notes (lecture.md)
# Opens a figure, or a table too wide for its column, in a larger view (content.js).
LARGER = (
    '<button type="button" class="icon-btn larger" aria-label="Larger view" title="Larger view">'
    '<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" '
    'stroke-linejoin="round"><path d="M6 2.5H2.5V6M10 2.5h3.5V6M6 13.5H2.5V10M10 13.5h3.5V10"/></svg></button>'
)
CODE_MARK = re.compile(r"\[(\?|illegible|fixed|completed) p(\d+)(?::((?:[^\]\[]|\[[^\]]*\])*))?\]")
SECTION_NUM = re.compile(r"(\d+|[A-Z])\.[ \t]+")
SHAPES = {"rect", "circle", "ellipse", "polygon", "polyline", "path"}
COLOUR_KW = re.compile(r"\b(?:color|c|facecolor|edgecolor|fc|ec|colors)\s*=\s*['\"]([^'\"]+)['\"]")
HEX = re.compile(r"['\"](#[0-9a-fA-F]{3,8})['\"]")


class BuildError(Exception):
    """Problems that stop a build, each as 'line: message'."""

    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def by_line(problems) -> list[str]:
    return sorted(dict.fromkeys(problems), key=lambda p: int(p.split(":")[0]))


def decoded(raw: bytes) -> str:
    """The text of a source, each line ended by a newline alone; raises BuildError when it is not UTF-8."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise BuildError([f"{raw.count(b'\n', 0, e.start) + 1}: not UTF-8 text; save the file as UTF-8"]) from None
    return text.replace("\r\n", "\n").replace("\r", "\n")


# ---------------------------------------------------------------- front matter


def front_matter(md: str, require: list[str]) -> tuple[dict, str, list[str]]:
    """The front matter, the document with it blanked out (keeping line
    numbers), and problems with it."""
    import yaml

    from compendium import loaders

    m = FRONT.match(md)
    if not m:
        return {}, md, ["1: file must start with YAML front matter between '---' lines"]
    body = re.sub(r"[^\n]", " ", m.group(0)) + md[m.end() :]
    try:
        meta = yaml.load("\n" + m.group(1), Loader=loaders.Plain)  # after an empty line in place of the ---
    except yaml.YAMLError as e:
        line, wrong = loaders.placed(e)
        return {}, body, [f"{line or 1}: front matter is not valid YAML: {wrong}"]
    if not isinstance(meta, dict):
        return {}, body, ["1: front matter must be a mapping of keys to values"]
    problems = [f"1: front matter needs '{key}'" for key in ["title", *require] if not meta.get(key)]

    def plain(v):
        if isinstance(v, list):
            return [plain(x) for x in v]
        if isinstance(v, dict):
            problems.append("1: front matter values must be text or lists of text")
            return str(v)
        return v

    if isinstance(meta.get("shortcuts"), list) and any(
        not isinstance(s, str) or not s.strip() or not plain_text(s) for s in meta["shortcuts"]
    ):
        problems.append("1: each shortcut must be a heading in plain text")
    meta = {str(k): plain(v) for k, v in meta.items() if v != ""}
    if isinstance(meta.get("title"), list):
        problems.append("1: front matter 'title' must be text, not a list")
    if "date" in meta and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(meta["date"])):
        problems.append("1: front matter 'date' must be YYYY-MM-DD")
    if not re.fullmatch(r"[a-z]{2,3}(-[A-Za-z0-9]+)*", str(meta.get("lang", "en"))):
        problems.append("1: front matter 'lang' must be a language's code, such as es")
    summary, shortcuts = meta.get("summary", ""), meta.get("shortcuts", [])
    if "summary" in meta and (not isinstance(summary, str) or not summary.strip() or not plain_text(summary)):
        problems.append("1: front matter 'summary' must be a sentence of plain text, without HTML or addresses")
    if "shortcuts" in meta and not (isinstance(shortcuts, list) and 1 <= len(shortcuts) <= MAX_SHORTCUTS):
        problems.append(f"1: front matter 'shortcuts' must be a list of 1 to {MAX_SHORTCUTS} headings of the document")
    return meta, body, problems


def plain_text(s: str) -> bool:
    return not re.search(r"</?[a-zA-Z!]", s) and not citations.URL.search(s)


def source_names(meta: dict) -> list[str]:
    """The sources the front matter names, in order."""
    sources = meta.get("sources") or []
    return sources if isinstance(sources, list) else [sources]


def find_shortcuts(meta: dict, headings: list[dict]) -> tuple[list[dict], list[str]]:
    """The headings (name_headings) the front matter's shortcuts name, and the problems
    of those that name none or several."""
    out, problems = [], []
    shortcuts = meta.get("shortcuts") or []
    for title in shortcuts if isinstance(shortcuts, list) else []:
        found = [h for h in headings if h["text"] == title.strip()]
        if len(found) == 1 and found[0] not in out:
            out.append(found[0])
        else:
            problems.append(
                f"1: shortcut {title!r} "
                + (
                    "is given twice"
                    if len(found) == 1
                    else "is the title of several headings; a shortcut names one"
                    if found
                    else "is not the title of a heading; write one exactly, without its number"
                )
            )
    return out, problems


# ---------------------------------------------------------------- Markdown


def closing_bracket(src: str, start: int) -> int | None:
    """Index of the ']' that closes the '[' at start, skipping $...$ maths."""
    depth, i = 0, start
    while i < len(src):
        c = src[i]
        if c == "\\":
            i += 2
            continue
        if c == "$" and i > start:
            j = src.find("$", i + 1)
            if j == -1 or "\n\n" in src[i:j]:
                return None
            i = j + 1
            continue
        if c == "\n" and src[i + 1 : i + 2] == "\n":
            return None
        if c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return None


# The tags an agent's answer may hold; any other shows as it is written.
ANSWER_TAG = re.compile(r"(?:</?(?:br|sub|sup|b|i|em|strong|u|kbd|mark|small|details|summary)\s*/?>\s*|[^<>])*", re.I)


def show_tags(state) -> None:
    """Turn the HTML of an answer into text, so that it cannot act as a part of the page."""
    for t in (part for block in state.tokens for part in (block, *(block.children or []))):
        if t.type not in ("html_block", "html_inline") or ANSWER_TAG.fullmatch(t.content):
            continue
        if t.type == "html_inline":
            t.type = "text"
        else:
            t.content = f"<p>{esc(t.content)}</p>\n"


def in_answer(state) -> None:
    state.tokens = questions.in_answer(state.tokens, state.env)


def make_md(marks: bool, fragment: bool = False, answer: bool = False):
    from markdown_it import MarkdownIt
    from mdit_py_plugins.dollarmath import dollarmath_plugin

    # A fragment is plain text: a tag in it is shown as written, and a line break is kept.
    md = MarkdownIt("commonmark", {"html": not fragment, "breaks": fragment}).enable("table")
    md.use(
        dollarmath_plugin,
        allow_labels=False,
        allow_space=False,
        allow_digits=True,
        allow_blank_lines=False,
        double_inline=True,
    )
    blocks.add(md, (*CALLOUTS, "figure") if fragment else tuple(blocks.TAGS))
    if answer:
        md.core.ruler.push("show_tags", show_tags)
        md.core.ruler.after("block", "in_answer", in_answer)
        allowed = md.validateLink
        md.validateLink = lambda url: allowed(url) or url.lower().startswith("file:")  # ask.links opens its folder
    if marks:

        def rmark(state, silent):
            src, pos = state.src, state.pos
            if src[pos] != "[" or not MARK_START.match(src, pos):
                return False
            end = closing_bracket(src, pos)
            if end is None:
                return False
            m = MARK_FULL.fullmatch(src[pos + 1 : end])
            if not m:
                return False
            if not silent:
                tok = state.push("rmark", "", 0)
                tok.meta = {
                    "kind": m.group(1),
                    "page": int(m.group(2)),
                    "note": (m.group(3) or "").strip(),
                    "src": src[pos : end + 1],
                }
            state.pos = end + 1
            return True

        md.inline.ruler.before("link", "rmark", rmark)
    return md


def name_passages(tokens: list, text: str) -> None:
    """Give the search index and the page the same block names, stable across edits
    above a passage. Repeated blocks are numbered in their order in the source."""
    lines = text.split("\n")
    seen = {}
    for i, token in enumerate(tokens):
        if (
            not token.map
            or token.hidden
            or token.type not in ("paragraph_open", "tr_open", "math_block", "code_block", "list_item_open", "fence")
        ):
            continue
        start, end = token.map
        digest = hashlib.sha256("\n".join(lines[start:end]).encode()).hexdigest()[:16]
        seen[digest] = seen.get(digest, 0) + 1
        name = f"{digest}-{seen[digest]}"
        token.meta["passage"] = name
        if token.type == "paragraph_open":
            tokens[i + 1].meta["passage"] = name
        elif token.type == "list_item_open" and tokens[i + 1].type == "paragraph_open" and tokens[i + 1].hidden:
            tokens[i + 2].meta["passage"] = name


def is_diagram(tok) -> bool:
    return fence_name(tok) in DIAGRAMS


def is_activity(tok) -> bool:
    return fence_name(tok) == "activity"


def takes_caption(tok) -> bool:
    """Whether a 'Caption:' paragraph straight after the token is its caption: after a
    diagram, an activity or a figure group."""
    return is_diagram(tok) or is_activity(tok) or tok.type == "container_figure_close"


def fence_title(tok) -> str:
    """The title written after a fence's name, as in ```schemdraw Series circuit."""
    return tok.info.strip()[len((tok.info.split() or [""])[0]) :].strip()


def diagram_blocks(text: str) -> list[tuple[str, str, int]]:
    """The diagram blocks of a document's source, in order: each one's kind, code and line."""
    md_text = front_matter(text, [])[1]
    return [
        (lang, t.content, t.map[0] + 1) for t in make_md(False).parse(md_text) if (lang := fence_name(t)) in DIAGRAMS
    ]


# ---------------------------------------------------------------- lint

SCRIPT = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.DOTALL | re.IGNORECASE)


def script_problems(body: str) -> list[tuple[int, str]]:
    """The scripts of an activity that do not compile, each with its line in the activity,
    counted from 0. The scripts are compiled and never run."""
    from py_mini_racer import JSEvalException

    out = []
    for m in SCRIPT.finditer(body):
        kind = re.search(r"""\btype\s*=\s*["']?([^"'\s>]*)""", m[1], re.IGNORECASE)
        if kind and kind[1].lower() not in ("", "text/javascript", "application/javascript"):
            continue
        error = engine().eval(f"try {{ new Function({json.dumps(m[2])}); null }} catch (e) {{ String(e) }}")
        if not error:
            continue
        line = body.count("\n", 0, m.start(2))
        try:  # for the line: a script that does not parse never starts, and this one would stop at its first statement
            with v8() as ctx:
                ctx.eval("throw 0;(function(){" + m[2] + "\n})")
        except JSEvalException as e:
            if at := re.match(r"<anonymous>:(\d+): \w*Error", str(e)):
                line += min(int(at[1]) - 1, m[2].rstrip().count("\n"))
        out.append((line, f"the activity's script does not compile: {error}"))
    return out


def solution_follows(tokens: list, i: int) -> bool:
    """Whether the token after the one at i opens a solution that is not empty."""
    after = [t.type for t in tokens[i + 1 : i + 3]]
    return after[:1] == ["container_solution_open"] and after[1:] != ["container_solution_close"]


def heads_problem(tokens: list, i: int) -> bool:
    """Whether the heading that the token at i opens is a problem's."""
    return i > 0 and tokens[i - 1].type == "container_problem_open"


def heads_part(tokens: list, i: int) -> bool:
    """Whether the heading that the token at i opens starts a part of the page: a section's, a subsection's or a problem's."""
    return tokens[i].type == "heading_open" and (tokens[i].level == 0 or heads_problem(tokens, i))


def svg_problems(code: str) -> list[str]:
    """What is wrong with the drawing in an `svg` block."""
    try:
        root = ET.fromstring(code.strip())
    except ET.ParseError as e:
        return [f"the drawing is not valid XML: {e}"]
    problems = []
    desc = next((c for c in root if c.tag.split("}")[-1] == "desc"), None)
    if desc is None or not "".join(desc.itertext()).strip():
        problems.append("a drawing needs a <desc> saying what it shows")

    def walk(el, fill):
        tag = el.tag.split("}")[-1]
        rules = [kv.split(":", 1) for kv in (el.get("style") or "").split(";") if ":" in kv]
        style = {k.strip(): v.strip() for k, v in rules}
        own = style.get("fill", el.get("fill"))
        for prop in ("fill", "stroke", "color", "stop-color"):
            v = style.get(prop, el.get(prop))
            if v is not None and v.replace(" ", "").lower() not in ALLOWED:
                problems.append(f"<{tag}> {prop}={v!r} is not black, white or a palette colour")
        fill = own if own is not None else fill
        if tag in SHAPES and fill is None:
            problems.append(f"<{tag}> has no fill; set fill explicitly ('none' for an outline)")
        for child in el:
            walk(child, fill)

    walk(root, None)
    return problems


def not_a_tag(text: str) -> str:
    """What to say of HTML that stands on its own in a document."""
    m = blocks.TAG.match(text.lstrip())
    if m and (meant := blocks.similar(m[2])):
        return f"unknown tag <{m[2]}>; did you mean <{meant}>?"
    return (
        (f"<{m[2]}> is not a tag of a document" if m else "HTML cannot stand on its own in a document")
        + ": a drawing is an ```svg block, HTML to read is a code block, and the tags are "
        + ", ".join(blocks.TAGS)
    )


def code_lines(tokens: list) -> set[int]:
    """The lines, counted from 0, that a document's code blocks take, their fences included."""
    return {n for t in tokens if t.type in ("fence", "code_block") for n in range(*t.map)}


def lint(md_text: str, role: str, sources: list[str], tokens: list, env: dict) -> list[str]:
    """Problems with the body's format, as 'line: message' strings. The front
    matter is already blanked out; sources are those it names. tokens and env are what
    make_md parsed md_text into."""
    problems, marks = [], role == "transcript"

    def at_line(line: int, msg: str) -> None:
        problems.append(f"{line}: {msg}")

    def at(pos: int, msg: str) -> None:
        at_line(md_text.count("\n", 0, pos) + 1, msg)

    for t in tokens:
        if fence_name(t) in ("plot", "schemdraw"):
            for c in [*COLOUR_KW.finditer(t.content), *HEX.finditer(t.content)]:
                if c.group(1).replace(" ", "").lower() not in ALLOWED:
                    at_line(
                        t.map[0] + 2 + t.content.count("\n", 0, c.start()),
                        f"colour {c.group(1)!r} is not black, white or a palette colour",
                    )

    def blank(m: re.Match) -> str:
        return re.sub(r"[^\n]", " ", m[0])

    # The text with its code blanked out, so that maths and markup inside it are ignored.
    in_code, lines = code_lines(tokens), md_text.split("\n")
    prose = "\n".join(" " * len(line) if n in in_code else line for n, line in enumerate(lines))
    for m in re.finditer(r"^# ", prose, re.MULTILINE):
        at(m.start(), "no '# ' heading in the body; the title comes from the front matter")
    for m in re.finditer(r"(?<!\\)\\[()\[\]]", CODE_SPAN.sub(blank, prose)):
        at(m.start(), f"use $...$ or $$ blocks, not {m.group(0)}")

    # Review marks: one form everywhere, code and diagrams included.
    if marks:
        for m in MARK_START.finditer(md_text):
            end = closing_bracket(md_text, m.start())
            full = MARK_FULL.fullmatch(md_text[m.start() + 1 : end]) if end is not None else None
            if not full:
                shown = md_text[m.start() : end + 1] if end is not None else md_text[m.start() : m.start() + 20]
                at(
                    m.start(),
                    f"review mark {shown!r} must be [? p3], [illegible p3] or [? p3: note], with the scan page",
                )
            elif full.group(1) in ("fixed", "completed") and not full.group(3):
                at(
                    m.start(),
                    f"a [{full.group(1)}] mark says what the scan has, as in "
                    f"[{full.group(1)} p{full.group(2)}: the scan writes ...]",
                )
        in_marks = [range(m.start(), m.end()) for m in CODE_MARK.finditer(md_text)]  # one may quote a request
        for m in REQUEST_START.finditer(md_text):
            end = closing_bracket(md_text, m.start())
            if end is not None and not any(m.start() in r for r in in_marks):
                at(
                    m.start(),
                    f"request {md_text[m.start() : end + 1]!r} left in the transcript; carry it out, or replace it "
                    "with [? p3: request not filled: <the request>; <why>]",
                )
        for m in MATH.finditer(prose):
            for k in MARK_START.finditer(m.group(0)):
                at(m.start() + k.start(), "review mark inside maths; put it on its own line after the block")
        for m in CODE_SPAN.finditer(prose):
            if MARK_START.search(m.group(2)):
                at(m.start(), "review mark inside `code`; put it after the code span")

    # Structure, from the parsed tokens: the tags, problems, captions and activities.
    problems += env.get("problems", [])
    if role == "practice":
        problems += questions.read(tokens)[1]
    seen_h2, group, told = False, None, False
    holders = []  # the blocks open here
    for i, t in enumerate(tokens):
        line = (t.map[0] + 1) if t.map else 0
        block, title = blocks.name(t), t.info.strip()
        if block and t.nesting == 1:
            holders.append(t)
            if block == "reveal" and not title:
                at_line(line, "a <reveal> has a title, which says what it holds")
            if block == "ask" and (
                [k.type for k in tokens[i + 1 : i + 5]]
                != ["paragraph_open", "inline", "paragraph_close", "container_ask_close"]
                or any(k.type in ("link_open", "image") for k in tokens[i + 2].children or [])
            ):
                at_line(line, "an <ask> holds one request, in one paragraph without links or images")
            if block == "choices" and t.meta["attrs"].get("shuffle", "false") not in ("true", "false"):
                at_line(line, 'shuffle is "false" to keep the choices in the order written, or left out')
            if block == "added" and not ADDED_TITLE.fullmatch(title):
                at_line(
                    line,
                    "an 'added' callout's title says how its content was made and from what: "
                    "'Copied from <source>', 'Adapted from <source>', 'Worked by the agent', "
                    "'Worked by the agent from <sources>' or 'Checked by the agent against <source>'",
                )
        elif block:
            holders.pop()
        if t.type == "container_figure_open":
            group = {"line": line, "level": t.level + 1, "diagrams": 0}
        elif t.type == "container_figure_close" and group:
            if group["diagrams"] < 2:
                at_line(group["line"], "a figure group holds two or more diagrams")
            group = None
        elif (
            group
            and t.level == group["level"]
            and t.nesting >= 0
            and not is_diagram(t)
            and not (t.type == "paragraph_open" and tokens[i + 1].content.startswith("Caption:"))
        ):
            at_line(line, "a figure group holds only diagrams, each with its caption")
            group = dict(group, level=-1, diagrams=2)  # said once
        if group and is_diagram(t):
            group["diagrams"] += 1
        if t.type == "html_block" and not (told and t.content.startswith("</")):  # what closes one is reported with it
            told = True
            at_line(line, not_a_tag(t.content))
        for k in [t, *(t.children or [])]:
            if k.type == "html_inline" and k.content.lower().startswith("<svg"):
                at_line(line, "a drawing goes in an ```svg block")
            elif k.type == "html_inline" and (m := blocks.TAG.match(k.content)) and m[2] in blocks.TAGS:
                at_line(line, f"<{m[1]}{m[2]}> stands at the start of a line, and not within a paragraph")
            if k.type in ("html_block", "html_inline") and (active := active_markup(k.content)):
                at_line(
                    line,
                    f"{active} cannot go in the document itself"
                    + ("; an interactive figure is an 'activity' block" if role == "practice" else ""),
                )
        name = fence_name(t) or (block if t.nesting == 1 else "")
        if name in PRACTICE_BLOCKS and role != "practice":
            at_line(
                line,
                f"{PRACTICE_BLOCKS[name]} goes in practice material, not in a "
                + ("transcript" if role == "transcript" else "material's text version"),
            )
            continue
        if name == "svg":
            for p in svg_problems(t.content):
                at_line(line, p)
        if block in ("exam", "problem") and t.nesting == 1:
            if not seen_h2:
                at_line(line, f"{PRACTICE_BLOCKS[block]} belongs to a ## section")
            attrs = t.meta["attrs"]
            for key in ("title",) if block == "exam" else ("source", "type"):
                for mm in MATH.finditer(attrs.get(key, "")):
                    try:
                        render_tex(mm.group(0).strip("$").strip(), False)
                    except ValueError as e:
                        at_line(line, f"maths in '{key}' does not render: {e}")
        if name == "numeric":
            if not fence_title(t):
                at_line(line, "a numeric check has a title after 'numeric'")
            problems += [f"{line + 1 + n}: {p}" for n, p in numeric.read_check(t.content)[1]]
            if not solution_follows(tokens, i):
                at_line(line, "a numeric check is followed at once by a solution with the working in it")
        if name == "references":
            if fence_title(t):
                at_line(line, "a references block has no title")
            if i < 3 or not heads_part(tokens, i - 3):
                at_line(
                    line,
                    "a references block goes straight after the heading of the section, or the opening line of the problem, it is about",
                )
            problems += [f"{line + 1 + n}: {p}" for n, p in citations.read_references(t.content, sources or [])[1]]
        if is_activity(t):
            if not fence_title(t) or not t.content.strip():
                at_line(line, "an activity has a title after 'activity' and its HTML in the block")
            problems += [f"{line + 1 + n}: {p}" for n, p in script_problems(t.content)]
        if t.type == "heading_open":
            seen_h2 = seen_h2 or (t.tag == "h2" and t.level == 0)
            holder = next((h for h in holders if blocks.name(h) in ("exam", "set", "problem", *CALLOUTS)), None)
            if holder and not heads_problem(tokens, i):
                at_line(
                    line,
                    f"no headings inside the <{blocks.name(holder)}> opened on line {holder.map[0] + 1}; "
                    + ("each question in it is a <part>" if blocks.name(holder) == "problem" else "use a bold label"),
                )
        if t.type == "paragraph_open":
            inline = tokens[i + 1]
            after = i > 0 and takes_caption(tokens[i - 1])
            if inline.content.startswith("Caption:") and not after:
                at_line(
                    line,
                    "a 'Caption:' paragraph goes straight after the diagram, activity or figure group it describes",
                )
            kids = [k for k in inline.children or [] if not (k.type == "text" and not k.content.strip())]
            if (
                after
                and kids
                and kids[0].type == "em_open"
                and kids[-1].type == "em_close"
                and not any(k.type == "em_open" for k in kids[1:])
            ):
                at_line(line, "write a diagram's caption as a paragraph starting 'Caption:'")
    return by_line(problems)


# ---------------------------------------------------------------- render


def slug(text: str) -> str:
    text = re.sub(r"\\[a-zA-Z]+", " ", text)
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "section"


def attr_text(value: str) -> str:
    """An attribute value as HTML: plain text with its $...$ maths rendered."""
    out, pos = [], 0
    for m in MATH.finditer(value):
        out += [esc(value[pos : m.start()]), wrap_points(render_tex(m.group(0).strip("$").strip(), False))]
        pos = m.end()
    return "".join(out) + esc(value[pos:])


TYPE_ID = re.compile(r"([A-Z]+\d+)\s+(.*)$")  # a problem type's leading ID, as in "K2 Rate laws"


def marks_text(marks: str) -> str:
    return f"{esc(marks)} mark{'' if marks == '1' else 's'}"


def pmeta(attrs: dict) -> str:
    bits = []
    if "marks" in attrs:
        bits.append(f'<span class="pm-marks">{marks_text(attrs["marks"])}</span>')
    if "time" in attrs:
        bits.append(f'<span class="pm-time">{esc(attrs["time"])}</span>')
    if "priority" in attrs:
        p = attrs["priority"]
        bits.append(f'<span class="pm-{p}"><i class="pg" data-p="{p}"></i>{PRIORITY[p]}</span>')
    if "type" in attrs:
        m = TYPE_ID.match(attrs["type"])
        bits.append(
            '<span class="pm-type">'
            + (f"<b>{esc(m[1])}</b>{attr_text(m[2])}" if m else attr_text(attrs["type"]))
            + "</span>"
        )
    if "source" in attrs:
        bits.append(f'<span class="pm-src">{attr_text(attrs["source"])}</span>')
    if attrs.get("untaught"):
        bits.append('<span class="pm-untaught">Untaught</span>')
    return f'<div class="pmeta">{"".join(bits)}</div>\n' if bits else ""


def render_fragment(text: str) -> str:
    """A piece of text outside a document, such as a question of an MCQ bank, as
    HTML: the document format's Markdown without italic or raw HTML, a line
    break in the text kept.
    Raises BuildError, its problems numbered by the line of the text."""
    body = render_body(text, False, None, fragment=True)[0]
    return body.removeprefix('<div class="lead">\n').removesuffix("</div>\n")


def name_headings(tokens: list) -> list[dict]:
    """Give every heading of the tokens its "meta": its level, the number or letter before
    its title, its title as written without that ("text"), its line and its id, the anchor it has
    on the page. A problem's heading also has the problem's number ("problem", 0 for any
    other) and attributes ("attrs"); without a title, it is "Problem N". The number leaves the tokens."""
    from markdown_it.token import Token

    used_ids, out, problems = set(), [], 0

    def unique(i: str) -> str:
        base, n = i, 2
        while i in used_ids:
            i, n = f"{base}-{n}", n + 1
        used_ids.add(i)
        return i

    for i, t in enumerate(tokens):
        if t.type != "heading_open":
            continue
        inline, level, num, problem, attrs = tokens[i + 1], int(t.tag[1]), None, 0, {}
        if heads_problem(tokens, i):
            problems += 1
            problem, attrs = problems, {k: v for k, v in tokens[i - 1].meta["attrs"].items() if k != "title"}
            if inline.content:
                num = str(problem)
            else:
                inline.content = f"Problem {problem}"
                inline.children = [Token("text", "", 0, content=inline.content)]
        elif (
            level in (2, 3)
            and inline.children
            and inline.children[0].type == "text"
            and (m := SECTION_NUM.match(inline.children[0].content))
        ):
            num = m[1]
            inline.children[0].content = SECTION_NUM.sub("", inline.children[0].content, count=1)
            inline.content = SECTION_NUM.sub("", inline.content, count=1)
        t.meta = {
            "num": num,
            "problem": problem,
            "attrs": attrs,
            "level": level,
            "id": unique(f"p{problem}" if problem else slug(inline.content)),
            "text": inline.content.strip(),
            "line": t.map[0] + 1,
        }
        out.append(t.meta)
    return out


def answer_place(tokens: list, start: int) -> int:
    """Where the written answer of the problem or part that the token at start opens goes: before what holds its first
    hint or solution, else at its end; 0 for one that is answered in its choices, its parts or a numeric check."""
    before, closes = 0, tokens[start].type.replace("_open", "_close")
    for i in range(start + 1, len(tokens)):
        t = tokens[i]
        if fence_name(t) == "numeric" or t.type in ("container_part_open", "container_choices_open"):
            return 0
        if t.level == tokens[start].level + 1 and t.nesting >= 0 and not before:
            direct = i
        if t.type in ("container_hint_open", "container_solution_open"):
            before = before or direct
        if t.type == closes:
            return before or i
    return 0


def section_references(tokens: list, sources: list[str]) -> list[dict]:
    """The references of a document's sections, in order, each a reference of
    read_references with its "line" and the "anchor" (id) and "section" (title as
    written) of the heading it is under. The records of each block are also its token's
    "meta"."""
    out = []
    for i, t in enumerate(tokens):
        if fence_name(t) != "references" or i < 3 or not heads_part(tokens, i - 3):
            continue
        head = tokens[i - 3].meta
        t.meta["references"] = [
            r | {"anchor": head["id"], "section": head["text"], "line": t.map[0] + 2 + r["line"]}
            for r in citations.read_references(t.content, sources)[0]
        ]
        out += t.meta["references"]
    return out


def new_token(content: str, kind: str = "html_block"):
    from markdown_it.token import Token

    token = Token(kind, "", 0)
    token.content = content
    return token


def arrange_blocks(tokens: list, links_apart: bool) -> None:
    """Join captions to what they describe, and mark the paragraphs that hold only a review mark, those that hold
    only a link (with links_apart) and the table cells whose text wraps."""
    # A 'Caption:' paragraph joins the diagram, activity or figure group before it.
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if (
            takes_caption(t)
            and i + 3 < len(tokens)
            and tokens[i + 1].type == "paragraph_open"
            and tokens[i + 2].content.startswith("Caption:")
        ):
            cap = tokens[i + 2]
            if cap.children and cap.children[0].type == "text":
                cap.children[0].content = cap.children[0].content[len("Caption:") :].lstrip()
            t.meta = dict(t.meta or {}, caption=cap)
            del tokens[i + 1 : i + 4]
        i += 1

    for i, t in enumerate(tokens):
        if t.type == "paragraph_open":  # a paragraph holding only a review mark
            kids = [
                k
                for k in tokens[i + 1].children or []
                if not (k.type in ("text", "softbreak") and not k.content.strip())
            ]
            if len(kids) == 1 and kids[0].type == "rmark":
                t.attrSet("class", "rm-solo")
                kids[0].meta["solo"] = True  # the note stands in for a reference to it
                # It refers to the block before it, which is edited with it.
                for j in range(i - 1, -1, -1):
                    if tokens[j].level < t.level:
                        break
                    if tokens[j].level == t.level and tokens[j].map and tokens[j].nesting >= 0:
                        kids[0].meta["block_from"] = tokens[j].map[0]
                        break
            links = [k for k in kids if k.type == "link_open"]
            if (
                links_apart
                and not t.hidden
                and len(links) == 1
                and kids[0] is links[0]
                and kids[-1].type == "link_close"
                and not any(k.type == "image" for k in kids)
            ):
                links[0].attrSet("class", "go-to")
                icon = LEAVE_ICON if re.match(r"(?:https?:)?//", links[0].attrGet("href")) else GO_ICON
                all_ = tokens[i + 1].children
                all_.insert(all_.index(kids[-1]), new_token("&nbsp;" + icon, "html_inline"))
        # A cell with a phrase or more of text wraps; a formula counts as a few characters.
        if t.type in ("td_open", "th_open") and len(re.sub(r"\$[^$]+\$", "x" * 8, tokens[i + 1].content)) > 28:
            t.attrSet("class", "long")


def in_sections(tokens: list, answers: bool) -> list:
    """The tokens with a lead before the first ##, then a section per ## and per ###, and with answers, the
    places for the reader's answers to problems."""
    if answers:
        for i in range(len(tokens) - 1, -1, -1):
            if tokens[i].type in ("container_problem_open", "container_part_open") and (at := answer_place(tokens, i)):
                tokens.insert(at, new_token('<div class="answer-place" hidden></div>\n'))
    out, open_sec, open_unit, in_lead = [], False, False, False
    for t in tokens:
        if t.level == 0 and t.type == "heading_open" and t.tag in ("h2", "h3"):
            if open_unit:
                out.append(new_token("</section>\n"))
                open_unit = False
            if t.tag == "h2":
                if open_sec:
                    out.append(new_token("</section>\n"))
                if in_lead:
                    out.append(new_token("</div>\n"))
                in_lead, open_sec = False, True
                out.append(new_token(f'<section class="sec" aria-labelledby="{t.meta["id"]}">\n'))
            else:
                if not open_sec and not in_lead:
                    in_lead = True
                    out.append(new_token('<div class="lead">\n'))
                open_unit = True
                out.append(new_token(f'<section class="sub" aria-labelledby="{t.meta["id"]}">\n'))
        elif (
            t.type in ("container_problem_open", "container_set_open", "container_exam_open")
            and t.level == 0
            and open_unit
        ):
            out.append(new_token("</section>\n"))
            open_unit = False
        if t.level == 0 and t.nesting >= 0 and not open_sec and not in_lead:
            in_lead = True
            out.append(new_token('<div class="lead">\n'))
        out.append(t)
    if open_unit:
        out.append(new_token("</section>\n"))
    if open_sec:
        out.append(new_token("</section>\n"))
    if in_lead:
        out.append(new_token("</div>\n"))
    return out


def render_body(
    md_text: str,
    marks: bool,
    check: Path | None,
    fragment: bool = False,
    answer: bool = False,
    figures=None,
    sources: list[str] | None = None,
    parsed: tuple[list, dict] | None = None,
    plain: bool = False,
) -> tuple[str, dict]:
    """The document body as HTML, and what the page around it needs: the
    outline, the problems, the review marks, the number of folded blocks, the
    references, the number of checks and the number of diagrams left to draw.
    sources are the front matter's, which the references number. figures(kind, code) gives a diagram as
    diagrams.draw() does, without "overlaps", or None to leave it to draw later, shown as a
    placeholder (a figure with data-figure, figure_key); without figures, each
    diagram is drawn here with its overlaps. answer is for text an agent wrote in the Library,
    whose HTML shows as text (show_tags) and which holds no question but one with choices (questions.in_answer).
    parsed is the tokens and env that make_md parsed md_text into, which this changes; without it, md_text is parsed
    here. plain leaves code uncoloured and activities empty, for what reads the document and does not show it."""
    md = make_md(marks, fragment, answer)
    if parsed:
        tokens, read = parsed
    else:
        read = {}
        tokens = md.parse(md_text, read)
    failures = [] if answer else read.get("problems", [])
    if not fragment:
        name_passages(tokens, md_text)
        if not failures:
            tokens = questions.arrange(tokens, md_text)
    # How far the edit around a review mark may widen: to the first line of a block above
    # or past the last of one below, short of blank lines it ends with, within the mark's
    # section (## or ###).
    src_lines = md_text.split("\n")

    def end(t) -> int:
        e = t.map[1]
        while e > t.map[0] + 1 and not src_lines[e - 1].strip():
            e -= 1
        return e

    starts = sorted({t.map[0] for t in tokens if t.map and t.nesting >= 0})
    ends = sorted({end(t) for t in tokens if t.map and t.nesting >= 0})
    heads = [t.map[0] for t in tokens if t.type == "heading_open" and t.level == 0 and t.tag in ("h2", "h3")]
    info: dict[str, Any] = {
        "outline": [],
        "marks": [],
        "problems": [],
        "reveal": 0,
        "svgs": [],
        "overlaps": [],
        "overlap_ok": [],
        "pending": 0,
        "headings": name_headings(tokens),
        "references": [],
        "checks": 0,
        "questions": 0,
        "exams": 0,
    }
    counter = {"diagram": 0}
    if not fragment:
        info["references"] = section_references(tokens, sources or [])

    arrange_blocks(tokens, links_apart=not (answer or fragment))
    tokens = in_sections(tokens, answers=not answer)

    # Rendering. The formulas are rendered first, together.
    def formulas(toks):
        for t in toks:
            if t.type in MATH_DISPLAY:
                yield t.content.strip(), MATH_DISPLAY[t.type]
            if t.children:
                yield from formulas(t.children)

    prerender_tex(formulas(tokens))
    env = {}
    # chip > 0 inside a table, heading, callout or caption: marks stay inline. map: the
    # lines [start, end) of the block being rendered.
    state: dict[str, Any] = {"chip": 0, "line": 0, "map": (0, 0)}

    def add_mark(mid: str, kind: str, page: int, note: str, src: str, block_from: int | None = None) -> None:
        """Record a review mark with where it is in the source: src, its text; at, the
        lines of its block; block, the lines to edit with it; nth, how many marks with
        the same text come before it in its block; above and below, the lines the edit
        can be widened to, nearest first."""
        at = list(state["map"])
        block = [at[0] if block_from is None else block_from, at[1]]
        key = " ".join(src.split())
        nth = sum(1 for m in info["marks"] if m["at"] == at and " ".join(m["src"].split()) == key)
        lo = max((h for h in heads if h <= block[0]), default=0)
        hi = min((h for h in heads if h > block[0]), default=md_text.count("\n") + 1)
        info["marks"].append(
            {
                "id": mid,
                "kind": kind,
                "page": page,
                "note": note,
                "src": src,
                "at": at,
                "block": block,
                "nth": nth,
                "above": [s for s in reversed(starts) if lo <= s < block[0]],
                "below": [e for e in ends if block[1] < e <= hi],
            }
        )

    def math(tok, display):
        try:
            m = render_tex(tok.content.strip(), display)
        except ValueError as e:
            failures.append(f"{(tok.map[0] + 1) if tok.map else state['line']}: maths does not render: {e}")
            return esc(tok.content)
        # Keep one source per formula even when it wraps into several MathML runs.
        tex = esc(tok.content.strip())
        if display:
            return f'<div class="math-display scroll-x" data-tex="{tex}">{flow_points(m)}</div>\n'
        return wrap_points(m).replace('<span class="katex"', f'<span class="katex" data-tex="{tex}"', 1)

    def text(self, toks, idx, options, env):
        s = esc(toks[idx].content)
        return re.sub("[★⚠✓]", lambda m: f'<span class="sym sym-{SYMBOLS[m.group(0)]}">{m.group(0)}</span>', s)

    def code_inline(self, toks, idx, options, env):
        # A short code span stays on one line; a longer one may wrap at its spaces.
        c = toks[idx].content
        return f"<code{' class="nw"' if len(c) <= 20 else ''}>{esc(c)}</code>"

    def rmark(self, toks, idx, options, env):
        meta = toks[idx].meta
        n = len(info["marks"]) + 1
        note = md.renderInline(meta["note"], env) if meta["note"] else ""
        side = bool(note) and state["chip"] == 0
        add_mark(
            f"rm-{n}",
            meta["kind"],
            meta["page"],
            html.unescape(re.sub(r"<annotation\b.*?</annotation>|<[^>]+>", "", note)),
            meta["src"],
            meta.get("block_from"),
        )
        css = MARK_CSS[meta["kind"]]
        ref = f'<sup class="rm-ref" data-kind="{css}">{n}</sup>' if side and not meta.get("solo") else ""
        return (
            f'{ref}<span class="rmark{" side" if side else ""}" id="rm-{n}" data-kind="{css}">'
            f'<span class="rmark-kind"><span class="rmark-num">{n}</span>{MARK_KINDS[meta["kind"]]}</span>'
            f'<span class="rmark-page">p{meta["page"]}{":" if note else ""}</span>'
            + (f' <span class="rmark-text">{note}</span>' if note else "")
            + "</span>"
        )

    def code_html(code: str, lang: str = "") -> str:
        """Code in colour. A review mark in it stands in as one private-use character meanwhile, so that it stays whole."""
        held = []

        def hold(m):
            n = len(info["marks"]) + 1
            add_mark(f"rm-{n}", m[1], int(m[2]), (m[3] or "").strip(), m[0])
            held.append(f'<span class="rm-code" id="rm-{n}" data-kind="{MARK_CSS[m[1]]}">{esc(m[0])}</span>')
            return chr(0xE000 + len(held) - 1)

        code = CODE_MARK.sub(hold, code) if marks else code
        out = esc(code) if plain else highlight(code, lang)
        for n, mark in enumerate(held):
            out = out.replace(chr(0xE000 + n), mark)
        return out

    def diagram(self, tok, kind: str, code: str, options):
        counter["diagram"] += 1
        fid = f"figure-{counter['diagram']}"
        line = tok.map[0] + 1
        png = check / f"diagram{counter['diagram']:02d}_{kind}.png" if check else None
        pending = ""
        try:
            fig = figures(kind, code) if figures else diagrams.draw(kind, code, png)
            if fig is None:
                info["pending"] += 1
                pending = f' data-figure="{diagrams.figure_key(kind, code)}"'
                svg, width = '<div class="diagram-wait" role="status">Drawing the diagram…</div>', 0
            else:
                fix = f', or add gid="{OVERLAP_OK}" to it if the overlap is intended' if kind == "plot" else ""
                info["overlaps"] += [f"{line}: warning: {f}; move it{fix}" for f in fig.get("overlaps", ())]
                info["overlap_ok"] += [f"  line {line}: {m}" for m in fig.get("overlap_ok", ())]
                svg, width = fig["svg"], fig["width"]
            if png and kind == "svg":
                info["svgs"].append(f"  line {line}: {png.name}")
        except DiagramError as e:
            failures.append(f"{line}: {kind} block failed: {e}")
            return ""
        except Exception as e:
            failures.append(f"{line}: {kind} block failed: {type(e).__name__}: {e}")
            return ""
        if marks:  # marks in labels are listed with the others, pointing at the figure
            for m in CODE_MARK.finditer(code):
                add_mark(fid, m.group(1), int(m.group(2)), (m.group(3) or "").strip() or "in the diagram", m.group(0))
        # Fit the column, but no narrower than 40% of natural size, where labels can still be made out; beyond that it scrolls.
        style = f' style="--min-w: {round(width * 0.4)}px"' if width else ""
        title, cap = figure_title(self, tok, options), caption(self, tok, options)
        panel = " panel" if title or cap else ""  # a titled or captioned diagram sits on a panel
        return (
            f'<figure class="diagram{panel}" id="{fid}" data-kind="{kind}"{pending}>{title}'
            f'<div class="diagram-box scroll-x"{style}>{svg}</div>{cap}{LARGER}</figure>\n'
        )

    def figure_title(self, tok, options) -> str:
        title = fence_title(tok) if tok.type == "fence" else tok.info
        if not title:
            return ""
        state["chip"] += 1
        outer, state["map"] = state["map"], (tok.map[0], tok.map[0] + 1)  # the title is on the opening line
        out = f'<p class="figure-title">{md.renderInline(title, env)}</p>'
        state["chip"] -= 1
        state["map"] = outer
        return out

    def caption(self, tok, options) -> str:
        if not (tok.meta and tok.meta.get("caption")):
            return ""
        state["chip"] += 1
        outer, state["map"] = state["map"], tuple(tok.meta["caption"].map)
        cap = tok.meta["caption"]
        target = f' data-passage="{cap.meta["passage"]}"' if "passage" in cap.meta else ""
        out = f"<figcaption{target}>{self.renderInline(cap.children, options, env)}</figcaption>"
        state["chip"] -= 1
        state["map"] = outer
        return out

    def activity(self, tok, options) -> str:
        line = tok.map[0] + 1
        if fragment:
            failures.append(f"{line}: an activity goes in a document, not here")
            return ""
        title = fence_title(tok)
        page = "" if plain else activity_page(tok.content, line + 1)
        return (
            f'<figure class="activity panel">{figure_title(self, tok, options)}'
            f'<iframe class="activity-frame" title="{esc(re.sub(r"[$*_`]", "", title))}" sandbox="allow-scripts" '
            f'loading="lazy"{lab_height(tok.content)} srcdoc="{esc(page)}"></iframe>'
            f"{caption(self, tok, options)}</figure>\n"
        )

    def check_form(tok) -> str:
        if fragment:
            failures.append(f"{tok.map[0] + 1}: a numeric check goes in a document, not here")
            return ""
        check_ = numeric.read_check(tok.content)[0]
        if check_ is None:
            return ""
        if answer:  # what it asks for, as text
            return "<ul>" + "".join(f"<li>{esc(label)}</li>" for label, _, _ in check_.fields) + "</ul>\n"
        info["checks"] += 1
        return numeric.check_html(check_, fence_title(tok), info["checks"])

    def figure_open(self, toks, idx, options, env):
        return (
            f'<figure class="figure-group panel">{figure_title(self, toks[idx], options)}<div class="figure-panels">\n'
        )

    def figure_close(self, toks, idx, options, env):
        return f"</div>{caption(self, toks[idx], options)}{LARGER}</figure>\n"

    def fence(self, toks, idx, options, env):
        tok = toks[idx]
        lang = (tok.info.split() or [""])[0]
        if lang in DIAGRAMS:
            return diagram(self, tok, lang, tok.content, options)
        if lang == "activity":
            return activity(self, tok, options)
        if lang == "numeric":
            return check_form(tok)
        if lang == "references":
            if fragment:
                failures.append(f"{tok.map[0] + 1}: a references block goes in a document, not here")
            return citations.citations_html(tok.meta.get("references", []))
        data = f' data-lang="{esc(lang)}"' if lang else ""
        return f'<pre class="code"{data}><code>{code_html(tok.content, lang)}</code></pre>\n'

    def code_block(self, toks, idx, options, env):
        return f'<pre class="code"><code>{code_html(toks[idx].content)}</code></pre>\n'

    def heading_open(self, toks, idx, options, env):
        tok = toks[idx]
        meta = tok.meta
        state["chip"] += 1
        num = f'<span class="h-num">{esc(meta["num"])}</span> ' if meta.get("num") else ""
        if heads_part(toks, idx) and meta["level"] in (2, 3):
            # The title for the contents; a review mark in it is listed from the heading itself.
            title = self.renderInline([k for k in toks[idx + 1].children if k.type != "rmark"], options, env).strip()
            info["outline"].append({**meta, "title": title})
            if meta["problem"]:
                info["problems"].append(meta)
                if exam := toks[idx - 1].meta.get("exam"):
                    info["outline"][-1]["exam"] = exam
                if not num:  # the page shows only the number, beside the question
                    # In the contents, use the opening words when the question starts with plain text.
                    if toks[idx + 3].type == "paragraph_open":
                        prompt = toks[idx + 4]
                        if all(k.type in ("text", "softbreak") for k in prompt.children):
                            info["outline"][-1]["prompt"] = esc(textwrap.shorten(prompt.content, 60, placeholder="…"))
                    toks[idx + 1].children = [
                        new_token('<span class="p-word">Problem </span>', "html_inline"),
                        new_token(str(meta["problem"]), "text"),
                    ]
        return f'<{tok.tag} id="{meta["id"]}">{num}'

    def heading_close(self, toks, idx, options, env):
        state["chip"] -= 1
        meta = toks[idx - 2].meta
        return f"</{toks[idx].tag}>\n" + (pmeta(meta["attrs"]) if meta["problem"] else "")

    def exam_open(self, toks, idx, options, env):
        tok = toks[idx]
        attrs = tok.meta["attrs"]
        info["exams"] += 1
        if tok.info:
            title_id = f"exam_{attrs['id']}"
            title = f'<p class="set-title" id="{esc(title_id)}">{attr_text(tok.info)}</p>\n'
        else:
            title_id = next(h["id"] for h in reversed(info["outline"]) if h["level"] == 2)
            title = ""
        return (
            f'<section class="exam" data-id="{esc(attrs["id"])}" data-time="{esc(attrs["time"])}" data-state="wait" aria-labelledby="{esc(title_id)}">\n'
            + title
            + '<div class="exam-panel"></div>\n<div class="exam-body">\n'
        )

    def problem_open(self, toks, idx, options, env):
        meta = toks[idx + 1].meta
        data = "".join(f' data-{k}="{esc(v)}"' for k, v in meta["attrs"].items())
        plain = "" if toks[idx].info else " is-untitled"
        return (
            f'<section class="problem{plain}" aria-labelledby="{meta["id"]}" data-number="{meta["problem"]}"{data}>\n'
        )

    def part_open(self, toks, idx, options, env):
        letter, attrs = toks[idx].meta.get("letter", ""), toks[idx].meta["attrs"]
        info["questions"] += 1
        marks = f' data-marks="{esc(attrs["marks"])}"' if "marks" in attrs else ""
        return (
            f'<section class="part" data-id="{esc(attrs.get("id", ""))}" data-letter="{letter}"{marks} aria-label="Part {letter}"><span class="part-letter">{letter}.</span>'
            + (f'<span class="part-marks">{marks_text(attrs["marks"])}</span>' if "marks" in attrs else "")
            + "\n"
        )

    def set_open(self, toks, idx, options, env):
        tok = toks[idx]
        info["questions"] += 1
        return (
            f'<section class="problem-set"><p class="set-range">Problems {tok.meta.get("first")}–{tok.meta.get("last")}</p>\n'
            + (f'<p class="set-title">{md.renderInline(tok.info, env)}</p>\n' if tok.info else "")
        )

    def choices_open(self, toks, idx, options, env):
        info["questions"] += 1
        meta = toks[idx].meta
        state["choices"] = info["questions"]
        return f'<form class="mcq" data-right="{meta.get("right", 0)}" autocomplete="off"><ol class="mcq-choices" data-columns="{meta.get("columns", 1)}">\n'

    def choices_close(self, toks, idx, options, env):
        return (
            '</ol><div class="mcq-foot" hidden><button type="submit" class="btn btn-small" disabled>Check</button>'
            '<span class="mcq-said" role="status"></span></div></form>\n'
        )

    def item_open(self, toks, idx, options, env):
        n = toks[idx].meta.get("choice")
        if n is None:
            return self.renderToken(toks, idx, options, env)
        return (
            f'<li class="mcq-choice"><label><input type="radio" name="mcq_{state["choices"]}" value="{toks[idx].meta["key"]}" disabled>'
            f'<span class="mcq-letter">{chr(65 + n)}.</span><span class="mcq-text">'
        )

    def item_close(self, toks, idx, options, env):
        start = next(
            i for i in range(idx - 1, -1, -1) if toks[i].type == "list_item_open" and toks[i].level == toks[idx].level
        )
        if "choice" not in toks[start].meta:
            return self.renderToken(toks, idx, options, env)
        return ("</div>" if toks[idx - 1].type == "container_why_close" else "</span></label>") + "</li>\n"

    def list_edge(self, toks, idx, options, env):
        near = toks[idx - 1] if toks[idx].nesting == 1 else toks[idx + 1] if idx + 1 < len(toks) else None
        return (
            ""
            if near is not None and blocks.name(near) == "choices" and near.nesting == toks[idx].nesting
            else self.renderToken(toks, idx, options, env)
        )

    def fold_open(self, toks, idx, options, env):
        kind = blocks.name(toks[idx])
        info["reveal"] += kind != "reveal"
        return (
            f'<details class="reveal fold" data-kind="{kind}"><summary>{FOLDS[kind] or md.renderInline(toks[idx].info, env)}'
            '</summary><div class="details-body">\n'
        )

    def chip_wrap(open_html, close_html):
        def o(self, toks, idx, options, env):
            state["chip"] += 1
            return open_html(toks[idx]) if callable(open_html) else open_html

        def c(self, toks, idx, options, env):
            state["chip"] -= 1
            return close_html

        return o, c

    def callout_open(kind):
        def f(tok):
            outer, state["map"] = state["map"], (tok.map[0], tok.map[0] + 1)  # the title is on the opening line
            t = f'<p class="callout-title">{md.renderInline(tok.info, env)}</p>\n' if tok.info else ""
            state["map"] = outer
            return f'<aside class="callout" data-kind="{kind}">{t}'

        return f

    rules = {
        "text": text,
        "code_inline": code_inline,
        "rmark": rmark,
        "fence": fence,
        "code_block": code_block,
        "math_inline": lambda self, t, i, o, e: math(t[i], False),
        "math_inline_double": lambda self, t, i, o, e: math(t[i], True).replace("<div", "<span", 1)[:-7] + "</span>",
        "math_block": lambda self, t, i, o, e: math(t[i], True),
        "heading_open": heading_open,
        "heading_close": heading_close,
    }
    rules["table_open"], rules["table_close"] = chip_wrap(
        f'<div class="table-wrap scroll-x">{LARGER}<table>\n', "</table></div>\n"
    )
    for kind in CALLOUTS:
        rules[f"container_{kind}_open"], rules[f"container_{kind}_close"] = chip_wrap(callout_open(kind), "</aside>\n")
    rules["container_figure_open"], rules["container_figure_close"] = figure_open, figure_close
    rules["container_exam_open"], rules["container_exam_close"] = (
        exam_open,
        lambda self, t, i, o, e: "</div>\n</section>\n",
    )
    rules["container_problem_open"], rules["container_problem_close"] = (
        problem_open,
        lambda self, t, i, o, e: "</section>\n",
    )
    rules["container_part_open"], rules["container_set_open"] = part_open, set_open
    rules["container_part_close"] = rules["container_set_close"] = lambda self, t, i, o, e: "</section>\n"
    rules["container_choices_open"], rules["container_choices_close"] = choices_open, choices_close
    rules["bullet_list_open"] = rules["bullet_list_close"] = list_edge
    rules["list_item_open"], rules["list_item_close"] = item_open, item_close
    rules["container_why_open"] = lambda self, t, i, o, e: '</span></label><div class="mcq-why" hidden>\n'
    rules["container_why_close"] = lambda self, t, i, o, e: ""

    def ask_open(self, toks, idx, options, env):
        first = not (idx and toks[idx - 1].type == "container_ask_close")
        toks[idx + 1].hidden = toks[idx + 3].hidden = True  # a button holds text and no paragraph
        return (
            ('<div class="asks">' if first else "")
            + f'<button type="button" class="ask-for" data-ask-new data-fill="{esc(toks[idx + 2].content)}">{ASK_ICON}<span>'
        )

    def ask_close(self, toks, idx, options, env):
        last = not (idx + 1 < len(toks) and toks[idx + 1].type == "container_ask_open")
        return "</span></button>" + ("</div>\n" if last else "")

    rules["container_ask_open"], rules["container_ask_close"] = ask_open, ask_close
    for kind in FOLDS:
        rules[f"container_{kind}_open"], rules[f"container_{kind}_close"] = (
            fold_open,
            lambda self, t, i, o, e: "</div></details>\n",
        )
    if fragment:  # no italic: an asterisk or underscore that would start one is shown as written
        rules["em_open"] = rules["em_close"] = lambda self, t, i, o, e: esc(t[i].markup)
    for name, fn in rules.items():
        md.add_render_rule(name, fn)

    r = md.renderer
    parts = []
    for idx, tok in enumerate(tokens):
        if tok.map:
            state["line"], state["map"] = tok.map[0] + 1, tuple(tok.map)
        if tok.type == "math_block":  # a run of display formulas is set as one block
            before, after = (0 <= j < len(tokens) and tokens[j].type == "math_block" for j in (idx - 1, idx + 1))
            parts.append(
                ('<div class="math-run">\n' if after and not before else "")
                + r.rules[tok.type](tokens, idx, md.options, env)
                + ("</div>\n" if before and not after else "")
            )
        elif tok.type == "inline":
            parts.append(r.renderInline(tok.children, md.options, env))
        elif tok.type in r.rules:
            parts.append(r.rules[tok.type](tokens, idx, md.options, env))
        else:
            parts.append(r.renderToken(tokens, idx, md.options, env))
        if tok.type != "inline" and (name := tok.meta.get("passage")):
            parts[-1] = re.sub(r"(<[a-z]+[^>]*)(?=>)", rf'\1 data-passage="{name}"', parts[-1], count=1)
    if failures:
        raise BuildError(by_line(failures))
    return "".join(parts), info


# ---------------------------------------------------------------- page

LAB = re.compile(r"\blab\b")


def uses_lab(body: str) -> bool:
    """Whether an activity's scripts name lab, the drawing helper."""
    return any(LAB.search(m[2]) for m in SCRIPT.finditer(body))


def lab_height(body: str) -> str:
    """A style attribute with about the height an activity drawn with lab will have, so
    that the text after it hardly moves when it loads; "" for any other activity."""
    if not uses_lab(body) or "lab.draw" not in body:
        return ""
    controls = len(re.findall(r"\blab\.(?:slider|choice)\(", body))
    readings = len(re.findall(r"\.read\(", body))
    actions = 50 if controls or "lab.button" in body else 0
    # The rows under the drawing where the frame is wide, then on a phone, where they stack.
    wide = 60 + actions + 62 * ((controls + 1) // 2) + 64 * ((readings + 3) // 4)
    narrow = 90 + actions + 62 * controls + 64 * ((readings + 1) // 2)
    return (
        f' style="height: calc(min(100vw - 5rem, 600px) * .6 + max({wide}px, min({narrow}px, (700px - 100vw) * 99)))"'
    )


def activity_page(body: str, line: int = 1) -> str:
    """The page an activity runs in (activity-frame.html): its HTML with the page's
    palette and its text font, subset to the characters its HTML and script hold, and
    the lab helper when its scripts use it. line is the document's line its HTML starts on,
    which an error in it is reported by."""
    lab = ""
    if uses_lab(body):
        css, js = ((ASSETS / f"activity-lab.{kind}").read_text(encoding="utf-8") for kind in ("css", "js"))
        lab = f"<style>\n{css}</style>\n<script>\n{js}</script>\n"
    parts = {
        "FONTS_CSS": text_fonts_css({ord(c) for c in body + lab if ord(c) >= 0x20} | set(range(0x20, 0x7F))),
        "TOKENS_CSS": (SHARED / "tokens.css").read_text(encoding="utf-8").rstrip(),
        "LAB": lab,
        "SOURCE_LINE": str(line),
    }
    page = ACTIVITY_FRAME.read_text(encoding="utf-8")
    for name, value in parts.items():
        page = page.replace("{{" + name + "}}", value)
    page = page.replace("{{BODY_LINE}}", str(page.count("\n", 0, page.index("{{BODY}}")) + 1))
    return page.replace("{{BODY}}", body)


DATE = re.compile(r"\b\d{4}-\d\d-\d\d\b")  # kept on one line in a title


@cache
def inline_md():
    md = make_md(False)
    md.add_render_rule("math_inline", lambda self, t, i, o, e: render_tex(t[i].content.strip(), False))
    return md


def header_html(meta: dict, marks: bool, info: dict) -> str:
    title = meta["title"]
    kind = meta.get("kind") or ("Class notes" if marks else "")
    course = meta.get("course", "")
    kicker = [k for k in (kind, course if course not in title else "") if k]
    rows, lists = [], []
    for k, v in meta.items():
        if k in ("title", "kind", "course", "summary", "shortcuts", "lang") or k.startswith("_"):
            continue
        label = k.replace("_", " ").capitalize()
        if isinstance(v, list):
            if len(v) > 3:  # a long list folds away under its label
                items = "".join(f"<li>{inline_md().renderInline(str(x))}</li>" for x in v)
                lists.append(
                    f'<details class="doc-list more"><summary>{esc(label)} · {len(v)}</summary><ul>{items}</ul></details>'
                )
                continue
            v = ", ".join(str(x) for x in v)
        if k == "date":
            d = datetime.date.fromisoformat(v)
            rows.append(
                f'<div data-key="date"><dt></dt><dd><time datetime="{v}">{d:%A}, {d.day} {d:%B %Y}</time></dd></div>'
            )
        elif k == "source":
            rows.append(
                f'<div data-key="source"><dt>{esc(label)}</dt><dd title="{esc(v)}">{esc(Path(v).name)}</dd></div>'
            )
        else:
            rows.append(
                f'<div data-key="{esc(k)}"><dt>{esc(label)}</dt><dd>{inline_md().renderInline(str(v))}</dd></div>'
            )
    if info["problems"]:
        n = len(info["problems"])
        total = sum(float(p["attrs"].get("marks", 0)) for p in info["problems"])
        rows.append(
            f'<div data-key="problems"><dt></dt><dd>{n} problem{"s" if n != 1 else ""}'
            + (f" · {total:g} marks" if total else "")
            + "</dd></div>"
        )
    head = (
        '<header class="doc-head">'
        + (f'<p class="doc-kicker">{"".join(f"<span>{esc(k)}</span>" for k in kicker)}</p>' if kicker else "")
        + f'<h1 class="doc-title">{DATE.sub(r"<span>\g<0></span>", inline_md().renderInline(title))}</h1>'
        + (f'<dl class="doc-meta">{"".join(rows)}</dl>' if rows else "")
        + "".join(lists)
        + "</header>"
    )
    return head


def panel_icon(right: bool, hide: bool) -> str:
    """The icon that hides or shows the panel at the left or right of the page: the page with its panel, and in the
    rest of it an arrow the way the panel's edge moves."""
    line, arrow = ("M10 3v10", 5.9) if right else ("M6 3v10", 10.1)
    d = 1 if right == hide else -1
    return (
        '<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">'
        f'<rect x="1.75" y="2.75" width="12.5" height="10.5" rx="2"/><path d="{line}M{arrow - d * 0.9:.1f} 6.2l{d * 1.8} 1.8 {d * -1.8} 1.8"/></svg>'
    )


CLOSE_ICON = (
    '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" '
    'stroke-width="1.5" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg>'
)
UNFOLD_ICON = (
    '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true" fill="none" stroke="currentColor" '
    'stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path class="i-open" d="M4 5 7 2l3 3M4 9l3 3 3-3"/>'
    '<path class="i-close" d="M4 2l3 3 3-3M4 12l3-3 3 3"/></svg>'
)


def toc_html(info: dict) -> str:
    """The contents: a header with their buttons, then the tools for problems and for
    hints and solutions, the sections (with each one's problems, in a document of
    problems), and the review marks."""
    out = [
        '<div class="toc-head"><p class="toc-name">Contents</p><div class="toc-actions">'
        f'<button type="button" class="icon-btn toc-hide" aria-label="Hide contents" title="Hide contents  [">{panel_icon(False, True)}</button>'
        f'<button type="button" class="icon-btn toc-close" aria-label="Close contents">{CLOSE_ICON}</button>'
        '</div></div><div class="toc-body">'
    ]
    outline, problems = info["outline"], info["problems"]
    tools = []
    if problems:
        counts = {p: sum(1 for x in problems if x["attrs"].get("priority") == p) for p in PRIORITY}
        if any(counts.values()):
            tools.append(
                '<div class="seg" role="group" aria-label="Show problems">'
                f'<button type="button" data-f="all" aria-pressed="true"><span class="n">{len(problems)}</span>'
                '<span class="l">All</span></button>'
                + "".join(
                    f'<button type="button" data-f="{p}" aria-pressed="false"{" disabled" if not counts[p] else ""}>'
                    f'<span class="n"><i class="pg" data-p="{p}"></i>{counts[p]}</span>'
                    f'<span class="l">{"Skip" if p == "skip" else PRIORITY[p]}</span></button>'
                    for p in PRIORITY
                )
                + "</div>"
            )
        tools.append(
            f'<label class="goto"><input class="input" type="text" inputmode="numeric" placeholder="Go to problem 1–{len(problems)}" '
            'aria-label="Go to problem number"><kbd>/</kbd></label>'
        )
    if info["reveal"]:
        tools.append(
            f'<button type="button" class="textbtn toggle-all">{UNFOLD_ICON}<span>Open all hints and solutions</span></button>'
        )
    if tools:
        out.append(f'<div class="toc-tools">{"".join(tools)}</div>')

    if problems:
        groups, g = [], None
        for o in outline:
            if o["level"] == 2:
                g = {"h": o, "items": []}
                groups.append(g)
            elif g:
                g["items"].append(o)
        out.append('<div class="groups">')
        for gr in groups:
            h = gr["h"]
            letter = f'<span class="tg-num">{esc(h["num"])}</span>' if h["num"] else ""
            if not gr["items"]:
                out.append(
                    f'<a class="row plain" href="#{h["id"]}" data-id="{h["id"]}"><span class="rt">{letter}{h["title"]}</span></a>'
                )
                continue
            n = sum(1 for o in gr["items"] if o["problem"])
            out.append(
                f'<details class="tg" data-h="{h["id"]}" data-id="{h["id"]}"><summary><span class="tg-chev" aria-hidden="true"></span>'
                f'<a class="tg-row" href="#{h["id"]}"><span class="tg-name">{letter}{h["title"]}</span>'
                + (f'<span class="tg-count">{n}</span>' if n else "")
                + "</a></summary><ol>"
            )
            for o in gr["items"]:
                if not o["problem"]:
                    out.append(
                        f'<li><a class="row plain" href="#{o["id"]}" data-id="{o["id"]}"><span class="rt">{o["title"]}</span></a></li>'
                    )
                    continue
                a, rx = o["attrs"], ""
                if "priority" in a:
                    rx += f'<i class="pg" data-p="{a["priority"]}" title="{PRIORITY[a["priority"]]}"></i>'
                if "marks" in a:
                    rx += f"<span>{esc(a['marks'])}</span>"
                if "type" in a and (m := TYPE_ID.match(a["type"])):
                    rx += f"<span>{esc(m[1])}</span>"
                title = o["title"] if o["num"] else o.get("prompt", "Problem")
                exam = f' data-exam="{esc(o["exam"])}" hidden' if "exam" in o else ""
                out.append(
                    f'<li data-p="{esc(a.get("priority", ""))}"{exam}><a class="row{" untaught" if a.get("untaught") else ""}" '
                    f'href="#{o["id"]}" data-id="{o["id"]}"><span class="rn">{o["problem"]}</span>'
                    f'<span class="rt">{title}</span><span class="rx">{rx}</span></a></li>'
                )
            out.append("</ol></details>")
        out.append("</div>")
    elif outline:
        # The sections, or without any the headings under them; a numbered heading's
        # number has a column of its own.
        rows = [o for o in outline if o["level"] == 2] or outline
        numbered = any(o["num"] for o in rows)
        subs = {}  # of each section, by its id, shown while it is the current one
        for o in outline:
            if o["level"] == 2:
                under = subs[o["id"]] = []
            elif subs:
                under.append(f'<li><a class="row" href="#{o["id"]}" data-id="{o["id"]}">{o["title"]}</a></li>')
        out.append(
            f'<ol class="outline{" numbered" if numbered else ""}">'
            + "".join(
                f'<li><a class="row" href="#{o["id"]}" data-id="{o["id"]}">'
                + (f'<span class="rn">{esc(o["num"] or "")}</span>' if numbered else "")
                + f'<span class="rt">{o["title"]}</span></a>'
                + (f'<ol class="subs">{"".join(subs[o["id"]])}</ol>' if subs.get(o["id"]) else "")
                + "</li>"
                for o in rows
            )
            + "</ol>"
        )
    if info["marks"]:
        by = {}
        for m in info["marks"]:
            by[m["kind"]] = by.get(m["kind"], 0) + 1
        out.append(
            '<p class="toc-label">Places to check</p><div class="marks-sum">'
            + "".join(f'<span data-kind="{MARK_CSS[k]}">{n} {MARK_KINDS[k]}</span>' for k, n in by.items())
            + '</div><ol class="mlist">'
        )
        for m in info["marks"]:
            where = json.dumps({k: m[k] for k in ("src", "at", "block", "nth", "above", "below")}, ensure_ascii=False)
            out.append(
                f'<li><a class="row" href="#{m["id"]}" data-kind="{MARK_CSS[m["kind"]]}" data-mark="{esc(where)}">'
                '<span class="dot"></span>'
                f'<span class="rn">p{m["page"]}</span><span class="rt">{esc(m["note"] or MARK_KINDS[m["kind"]])}</span></a></li>'
            )
        out.append("</ol>")
    out.append("</div>")
    return "\n".join(x for x in out if x)


# ---------------------------------------------------------------- build


def role_at(path: Path) -> str:
    """The role of a document by where it is in its course's folder, or "" elsewhere."""
    for parent in path.parents:
        if parent.name == "Transcribed" and parent.parent.name in ("Class Notes", "Materials"):
            return "transcript" if parent.parent.name == "Class Notes" else "material"
    return "practice" if path.parent.name == "Practice" else ""


def shortcut_links(headings: list[dict]) -> list[dict]:
    return [{"id": h["id"], "title": inline_md().renderInline(h["text"])} for h in headings]


def render_text(
    text: str, role: str = "practice", require=(), check: Path | None = None, figures=None, plain: bool = False
) -> dict:
    """The rendered content of a document: the parts of its page that come from
    the document, by template placeholder, plus "notes" to print, "warnings",
    "marks", how many review marks it has, "outline", its level 2 and 3
    headings (id, level, title as HTML, problem, the number of the problem it heads or 0), "headings", all of them (name_headings),
    "references" (section_references), "summary", its front matter's or "",
    "shortcuts", the headings its front matter picks out (id, title as HTML), "checks",
    how many numeric checks it has, "questions", how many parts, sets and choices, "exams", how many exams,
    and "pending", how many of its diagrams figures left
    to draw later (see render_body). Raises BuildError on problems. plain is for what lists the
    document: its code is uncoloured and its activities are empty, and all else, its problems
    included, is the same."""
    marks = role == "transcript"
    meta, md_text, problems = front_matter(text, list(require))
    if not problems:
        env = {}
        tokens = make_md(marks).parse(md_text, env)
        problems += lint(md_text, role, source_names(meta), tokens, env)
        shortcuts, found = find_shortcuts(
            meta, name_headings(make_md(marks).parse(md_text)) if "shortcuts" in meta else []
        )
        problems += found
    if problems:
        raise BuildError(by_line(problems))
    if check:
        check.mkdir(parents=True, exist_ok=True)
    body, info = render_body(
        md_text, marks, check, figures=figures, sources=source_names(meta), parsed=(tokens, env), plain=plain
    )
    try:
        header = header_html(meta, marks, info)
    except ValueError as e:
        raise BuildError([f"1: maths in the front matter does not render: {e}"]) from None
    notes = [f"check images: {check}"] if check else []
    if info["svgs"]:
        notes += ["svg blocks; confirm no other block can show each:", *info["svgs"]]
    if check and info["overlap_ok"]:
        notes += [f'labels marked gid="{OVERLAP_OK}"; confirm each overlap is intended:', *info["overlap_ok"]]
    return {
        "TITLE": esc(re.sub(r"\$([^$]*)\$", r"\1", meta["title"])),
        "BODY_CLASS": "doc-problems" if info["problems"] else "doc-notes",
        "LANG": meta.get("lang", "en"),
        "TOC": toc_html(info),
        "HEADER": header,
        "BODY": body,
        "notes": notes,
        "warnings": info["overlaps"],
        "marks": len(info["marks"]),
        "pending": info["pending"],
        "checks": info["checks"],
        "questions": info["questions"],
        "exams": info["exams"],
        "headings": info["headings"],
        "references": info["references"],
        "summary": meta.get("summary", "").strip(),
        "shortcuts": shortcut_links(shortcuts),
        "outline": [
            {"id": h["id"], "level": h["level"], "title": h["title"], "problem": h["problem"]} for h in info["outline"]
        ],
    }


def assemble(content: dict, fonts: str | None = None, nav: str = "", above: str = "") -> str:
    """The page of a document's rendered content (see render_text). With fonts None, the
    fonts are subset to the page's characters and embedded: the page stands alone.
    Otherwise fonts is the URL prefix the font files are served at, and the page
    links them whole. nav is HTML put in the top bar, and above is put above the title."""
    parts = {k: v for k, v in content.items() if k.isupper()}
    parts |= {
        "ICON": (SHARED / "icon.html").read_text(encoding="utf-8").rstrip(),
        "NAV": nav,
        "ABOVE": above,
        "FONTS_CSS": "" if fonts is None else linked_fonts_css(fonts),
        "TOKENS_CSS": (SHARED / "tokens.css").read_text(encoding="utf-8").rstrip(),
        "CONTENTS_SHOW": panel_icon(False, False),
        "RELATED_SHOW": panel_icon(True, False),
        "RELATED_HIDE": panel_icon(True, True),
        "CONTROLS_CSS": (SHARED / "controls.css").read_text(encoding="utf-8").rstrip(),
        "CONTENT_CSS": (SHARED / "content.css").read_text(encoding="utf-8").rstrip(),
        "ARTICLE_CSS": (SHARED / "article.css").read_text(encoding="utf-8").rstrip(),
        "SELECTION": (ASSETS / "selection.html").read_text(encoding="utf-8"),
        "CONTENT_JS": (SHARED / "content.js").read_text(encoding="utf-8"),
    }
    parts["BODY_CLASS"] += (" in-site" if nav else "") + (
        "" if '<div class="toc-body"></div>' in parts["TOC"] else " has-contents"
    )
    # Styles and scripts only some documents need.
    for needed, css, js in (
        (content.get("references"), "citations.css", None),
        (content.get("checks"), "numeric.css", "numeric.js"),
        (content.get("questions"), "questions.css", "questions.js"),
    ):
        if needed:
            parts["CONTENT_CSS"] += "\n" + (ASSETS / css).read_text(encoding="utf-8").rstrip()
            parts["CONTENT_JS"] += (ASSETS / js).read_text(encoding="utf-8") if js else ""
    if content.get("exams"):
        parts["CONTENT_CSS"] += "\n" + (ASSETS / "exam.css").read_text(encoding="utf-8").rstrip()
        for script in (SHARED / "near.js", ASSETS / "exam-view.js", ASSETS / "exam.js"):
            parts["CONTENT_JS"] += script.read_text(encoding="utf-8")
    template = TEMPLATE.read_text(encoding="utf-8")

    def fill() -> str:
        return re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: parts[m.group(1)], template)

    if fonts is None:
        parts["FONTS_CSS"] = fonts_css(fill())
    return fill()


def build(src: Path, out: Path | None, role: str, require=(), check: Path | None = None) -> tuple[list[str], list[str]]:
    """Build src into the standalone page out, or only check it without out, and return
    notes to print and warnings; raise BuildError on problems."""
    content = render_text(decoded(src.read_bytes()), role, require, check)
    problems, warnings = citations.check_sources(src, content["references"], written_headings)
    if problems:
        raise BuildError(by_line(problems))
    if out is not None:
        page = assemble(content)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page, encoding="utf-8")
    return content["notes"], content["warnings"] + warnings


def headings_of(path: Path, text: str) -> list[dict]:
    """The headings (name_headings) of the document at path, which holds the text."""
    return name_headings(make_md(role_at(path) == "transcript").parse(front_matter(text, [])[1]))


def written_headings(path: Path) -> set[str]:
    """The headings of the document at path as they can be written: with their number and without."""
    headings = headings_of(path, decoded(path.read_bytes()))
    return {h["text"] for h in headings} | {f"{h['num']}. {h['text']}" for h in headings if h["num"]}


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(prog="compendium document", usage=__doc__)
    ap.add_argument("doc")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--require", metavar="KEY,...", default="")
    ap.add_argument("--marks", action="store_true")
    ap.add_argument("--check", metavar="DIR")
    a = ap.parse_args(argv)
    src, out = Path(a.doc), Path(a.out) if a.out else None
    require = [k.strip() for k in a.require.split(",") if k.strip()]
    # Outside a course's folders, a document that must name its source is a material's text.
    role = "transcript" if a.marks else role_at(src) or ("material" if "source" in require else "practice")
    try:
        notes, warnings = build(src, out, role, require, Path(a.check) if a.check else None)
    except BuildError as e:
        sys.exit("\n".join(f"{src}:{p}" for p in e.problems))
    for w in warnings:
        print(f"{src}:{w}", file=sys.stderr)
    print(*notes, sep="\n") if notes else None
    print(out if out else f"{src}: ok")
