"""Check MCQ Practice banks and build their practice pages.

Usage: compendium bank check BANK.yaml [BANK.yaml ...]
       compendium bank build BANK.yaml OUT.html

check prints one line per problem of each bank and exits non-zero if any has problems. It
checks a bank against the skill's references/mcq-bank.schema.json and four rules it cannot
express: with `options`, `answer` repeats one option exactly; the options of a question all
differ; `answer` does not also appear under `wrong`; every `id` is unique in the bank. It also
rejects:

- a question outside a set whose text refers to another question or to shared material ("the
  same code", "the array above", "question 3"), because the app shuffles questions and shows
  each one on its own;
- a question that points to where its material came from ("according to the slides", "the
  taught pseudocode", "the class's bubble sort") instead of stating what the answer depends on;
- `*italic*` and `_italic_` emphasis in question text, which the app shows as written.

Banks are read as YAML 1.2 with the core schema, so `yes`, `no` and dates stay text, `017` is
seventeen, duplicate keys are an error, `<<` is an ordinary key, and tags outside the core
schema are errors.

build makes the same checks and writes a bank with no problems to OUT.html: the MCQ Practice
page (assets/mcq-practice/) holding that bank, which opens in a browser with no other file and
no network. The page holds every text of the bank as HTML, rendered as `compendium document`
renders a document, and the fonts that text needs beyond the page's own. A bank with problems
gets one line per problem and no page, as does an OUT.html that exists and is not such a page;
the exit status is then non-zero.

The page keeps progress in the browser under a key derived from its own path.
Rebuilding the page in place after the bank changes keeps the progress of every
question whose `id` is unchanged; a question whose answer changed starts fresh.
A page at another path starts with no progress.
"""

import base64
import html
import json
import re
import sys
from functools import cache
from pathlib import Path
from typing import ClassVar

import jsonschema
import yaml

from compendium import ASSETS, REFERENCES, loaders
from compendium.document import BuildError, render_fragment
from compendium.engine import engine
from compendium.fonts import fonts_css

# ---------------------------------------------------------------- checks

SCHEMA = REFERENCES / "mcq-bank.schema.json"

# Wording that points outside the question: shared material belongs in a set's `context`.
OUTSIDE_REF = re.compile(
    r"\b(?:same|above|previous|preceding|earlier|following|last)\s+"
    r"(?:code|program|snippet|array|matrix|data|table|list|expression|stack|queue|struct(?:ure)?|"
    r"function|loop|example|question|declaration|string|tree|graph|circuit|figure|diagram)\b"
    r"|\b(?:code|program|snippet|array|table|expression|figure|diagram)\s+above\b"
    r"|\bquestion\s+\d+\b",
    re.IGNORECASE,
)

# Wording that points to the course's material instead of stating it: what the answer depends on
# belongs in the question or `context`, and where it came from belongs in `source`.
SOURCE_REF = re.compile(
    r"\baccording to (?:the |my |our )?(?:slides?|notes?|lectures?|class|teacher|handouts?|textbook|course)\b"
    r"|\b(?:taught|shown|covered|discussed|done|used|given|seen) in (?:class|(?:the )?lectures?)\b"
    r"|\b(?:the|as) taught\b"
    r"|\bthe class(?:'s| code for)\b"
    r"|\bthe class (?:[\w-]+ ){0,2}(?:sort|search|convention|pseudocode|procedure|algorithm|method)\b"
    r"|\b(?:the )?(?:slides?|notes|lectures?|teacher|handouts?)(?:'s|')? "
    r"(?:say|says|said|define|defines|use|uses|allow|allows|show|shows|list|lists|"
    r"code|example|convention|pseudocode|version|method|procedure)\b"
    r"|\bin the (?:slides?|notes|handouts?)\b"
    r"|\bis listed\b",
    re.IGNORECASE,
)

# Spans the app treats specially, removed before looking for emphasis it does not render.
FENCED_CODE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]+`")
MATH_OR_ESCAPE = re.compile(
    r"\\\$|\\\(.+?\\\)|\$\$.+?\$\$|(?<![A-Za-z0-9\\$])\$(?![\s$])(?:\\.|[^$\\\n])+?(?<![\s\\])\$(?![A-Za-z0-9$])"
)
BOLD = re.compile(r"(?<![A-Za-z0-9*])\*\*(?![\s*])(.+?)(?<![\s*])\*\*(?![A-Za-z0-9*])")

# Emphasis the app does not render: a delimiter with no space just inside either end and no word
# character outside, so `a * b`, `2*3*4` and `snake_case` do not match.
UNRENDERED_EMPHASIS = re.compile(
    r"(?<![A-Za-z0-9*\\])\*(?![\s*])(?:[^*\n]*?[^\s*])?\*(?![A-Za-z0-9*])"
    r"|(?<![A-Za-z0-9_\\])_{1,2}(?![\s_])(?:[^_\n]*?[^\s_])?_{1,2}(?![A-Za-z0-9_])"
)


class CoreLoader(loaders.Unique, yaml.SafeLoader):
    """PyYAML loader for YAML 1.2 with the core schema."""

    yaml_implicit_resolvers: ClassVar[dict] = {}
    yaml_constructors: ClassVar[dict] = {
        tag: yaml.SafeLoader.yaml_constructors[tag]
        for tag in [
            "tag:yaml.org,2002:null",
            "tag:yaml.org,2002:bool",
            "tag:yaml.org,2002:float",
            "tag:yaml.org,2002:str",
            "tag:yaml.org,2002:seq",
            "tag:yaml.org,2002:map",
            None,
        ]
    }

    def construct_core_int(self, node):
        value = self.construct_scalar(node)
        if value.startswith("0o"):
            return int(value[2:], 8)
        if value.startswith("0x"):
            return int(value[2:], 16)
        return int(value)


CoreLoader.add_constructor("tag:yaml.org,2002:int", CoreLoader.construct_core_int)
for tag, pattern, first in [
    ("bool", r"true|True|TRUE|false|False|FALSE", "tTfF"),
    ("int", r"[-+]?[0-9]+|0o[0-7]+|0x[0-9a-fA-F]+", "-+0123456789"),
    (
        "float",
        r"[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:[eE][-+]?[0-9]+)?"
        r"|[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN)",
        "-+0123456789.",
    ),
    ("null", r"~|null|Null|NULL|", ["~", "n", "N", ""]),
]:
    CoreLoader.add_implicit_resolver(f"tag:yaml.org,2002:{tag}", re.compile(f"^(?:{pattern})$"), list(first))


def mapping(source: str | bytes) -> dict:
    """What a bank holds, whether or not it fits the schema; {} when it does not read."""
    try:
        bank = yaml.load(source, Loader=CoreLoader)
    except (yaml.YAMLError, RecursionError):
        return {}
    return bank if isinstance(bank, dict) else {}


def title(part: dict, key: str = "title") -> str:
    """The title of a bank or of a part of it, or another line about it; "" without one."""
    return "" if part.get(key) is None else js_str(part[key])


def js_str(v) -> str:
    """The value as the text the app reads it as."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def option_text(option) -> str:
    return js_str(option["text"] if isinstance(option, dict) else option)


def questions(bank):
    """Each question of a bank that fits the schema: where it is, itself and whether it is in a set."""
    for s, section in enumerate(bank["sections"], 1):
        for e, entry in enumerate(section["questions"], 1):
            if "questions" in entry:
                for q, question in enumerate(entry["questions"], 1):
                    yield f"sections[{s}].questions[{e}].questions[{q}]", question, True
            else:
                yield f"sections[{s}].questions[{e}]", entry, False


def unrendered_emphasis(value):
    """The first emphasis in `value` that the app shows literally, or None."""
    t = FENCED_CODE.sub(" ", js_str(value))
    t = INLINE_CODE.sub(" ", t)
    t = MATH_OR_ESCAPE.sub(" ", t)
    t = BOLD.sub(lambda m: f" {m.group(1)} ", t)
    return UNRENDERED_EMPHASIS.search(t)


def emphasis_problems(where, fields) -> list[str]:
    problems = []
    for field, value in fields:
        if value is not None and (m := unrendered_emphasis(value)):
            problems.append(
                f"{where}: {field} uses {m.group(0)!r}, which the app shows literally; "
                "use **bold** for emphasis or plain text"
            )
    return problems


def check_bank(bank) -> list[str]:
    """The problems of a bank as CoreLoader reads it."""
    validator = jsonschema.Draft7Validator(json.loads(SCHEMA.read_text(encoding="utf-8")))
    problems = [
        f"{'/'.join(map(str, err.absolute_path)) or '(top)'}: {err.message}"
        for err in sorted(validator.iter_errors(bank), key=lambda e: list(map(str, e.absolute_path)))
    ]
    if problems:
        return problems
    ids: dict[str, str] = {}
    for s, section in enumerate(bank["sections"], 1):
        for e, entry in enumerate(section["questions"], 1):
            problems += emphasis_problems(f"sections[{s}].questions[{e}]", [("context", entry.get("context"))])
    for where, q, in_set in questions(bank):
        if not in_set and (m := OUTSIDE_REF.search(js_str(q["question"]))):
            problems.append(
                f"{where}: question refers to material outside itself ({m.group(0)!r}); "
                "put questions that share code or data in a set with `context`"
            )
        if m := SOURCE_REF.search(js_str(q["question"])):
            problems.append(
                f"{where}: question points to the course material ({m.group(0)!r}); "
                "state the code, convention or claim it depends on, and put the origin in `source`"
            )
        fields = [("question", q["question"]), ("answer", q["answer"]), ("why", q.get("why"))]
        for key in ("options", "wrong"):
            for o in q.get(key) or []:
                fields.append((f"{key} item", option_text(o)))
                if isinstance(o, dict):
                    fields.append((f"{key} item why", o.get("why")))
        problems += emphasis_problems(where, fields)
        answer = js_str(q["answer"])
        if "options" in q:
            opts = [option_text(o) for o in q["options"]]
            if answer not in opts:
                problems.append(f"{where}: answer {answer!r} does not repeat one of the options exactly")
        else:
            wrong = [option_text(o) for o in q["wrong"]]
            if answer in wrong:
                problems.append(f"{where}: answer {answer!r} also appears under wrong")
            opts = [answer, *wrong]
        if len(set(opts)) != len(opts):
            problems.append(f"{where}: options are not all different")
        if "id" in q:
            key = js_str(q["id"])
            if key in ids:
                problems.append(f"{where}: id {key!r} already used at {ids[key]}")
            ids[key] = where
    return problems


def read(path: Path) -> tuple[dict | None, list[str]]:
    """The bank at path and no problems, or None and its problems."""
    try:
        bank = yaml.load(path.read_bytes(), Loader=CoreLoader)
    except yaml.YAMLError as e:
        return None, [f"YAML error: {loaders.problem(e)}"]
    problems = check_bank(bank)
    return (None if problems else bank), problems


# ---------------------------------------------------------------- page

# The page shell: it names, in order, the styles and scripts that make up the app.
SHELL = ASSETS / "mcq-practice" / "page.html"


def json_for_script_tag(value) -> str:
    """`value` as JSON that cannot end or confuse the <script> element holding it."""
    text = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    for char in "<>&\u2028\u2029":
        text = text.replace(char, f"\\u{ord(char):04x}")
    return text


# Every page built from the template holds this; a file without it is never overwritten.
PAGE_MARK = '<script type="application/json" id="bank-data"'
PLACEHOLDER = re.compile(r"\{\{(title|nav|bank-data|bank-html|bank-fonts)\}\}")
# The fonts the page template carries whole; a bank's page adds the rest of what its text needs.
PAGE_FONTS = ("ibm-plex-sans-latin-wght-normal", "ibm-plex-sans-latin-wght-italic", "jetbrains-mono-latin-wght-normal")
# Keys whose values the page shows as plain text or never shows.
PLAIN = {"version", "title", "subtitle", "id", "source", "shuffle"}


@cache
def read_template() -> str:
    """The MCQ Practice page with the bank's placeholders left to fill: the shell
    with each {{file <path below assets/>}} replaced by that file. A stylesheet's
    fonts are inlined. The app's scripts share one scope, so a name declared at
    the top of two of them, or a script that does not compile, stops the build."""
    names: dict[str, str] = {}

    def include(m: re.Match) -> str:
        path = ASSETS / m[1]
        text = path.read_text(encoding="utf-8").rstrip()
        if path.suffix == ".css":
            text = re.sub(
                r'url\("([^"]+\.woff2)"\)',
                lambda u: (
                    "url(data:font/woff2;base64," + base64.b64encode((path.parent / u[1]).read_bytes()).decode() + ")"
                ),
                text,
            )
        elif path.parent != ASSETS / "shared":
            for name in re.findall(r"^(?:async )?(?:function\*?|const|let|class) +([\w$]+)", text, re.MULTILINE):
                if name in names:
                    sys.exit(f"{path}: {name} is also declared in {names[name]}")
                names[name] = m[1]
        if re.search(r"</(style|script)", text, re.IGNORECASE):
            sys.exit(f"{path}: holds a closing tag that would end its element early")
        return text

    template = re.sub(r"\{\{file ([^}]+)\}\}", include, SHELL.read_text(encoding="utf-8"))
    if sorted(PLACEHOLDER.findall(template)) != ["bank-data", "bank-fonts", "bank-html", "nav", "title"]:
        sys.exit(
            f"{SHELL}: expected {{{{title}}}}, {{{{nav}}}}, {{{{bank-data}}}}, {{{{bank-html}}}} "
            "and {{{{bank-fonts}}}} once each"
        )
    core = re.search(r'<script id="code-core">(.*?)</script>', template, re.DOTALL)[1]
    error = engine().eval(f"try {{ new Function({json.dumps(core)}); null }} catch (e) {{ String(e) }}")
    if error:
        sys.exit(f"{SHELL}: the app's scripts do not compile: {error}")
    return template


def texts(value, key=None):
    """Every text of a bank the page renders, as the page reads it."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k not in PLAIN:
                yield from texts(v, k)
    elif isinstance(value, list):
        for v in value:
            yield from texts(v, key)
    elif value is not None:
        yield js_str(value)


def render(bank) -> tuple[dict[str, str], list[str]]:
    """Each text of the bank as HTML, by the text, and the problems found in them."""
    rendered, problems = {}, []
    for text in texts(bank):
        if not text or text in rendered:
            continue
        try:
            rendered[text] = render_fragment(text)
        except BuildError as e:
            shown = text if len(text) <= 60 else text[:57] + "..."
            problems += [f"in {shown!r}: {p.split(': ', 1)[-1]}" for p in e.problems]
    return rendered, problems


def page(path: Path, nav: str = "") -> tuple[str | None, list[str]]:
    """The MCQ Practice page of the bank at path, with nav (HTML) above the app,
    and no problems; or None and the bank's problems."""
    bank, problems = read(path)
    if problems:
        return None, problems
    try:
        data = json_for_script_tag(bank)
    except ValueError as e:
        return None, [f"{e}; write the number as text"]
    rendered, problems = render(bank)
    if problems:
        return None, problems
    title = str(bank.get("title") or "").strip() or "Untitled question bank"
    values = {
        "title": html.escape(title),
        "nav": nav,
        "bank-data": data,
        "bank-html": json_for_script_tag(rendered),
        "bank-fonts": fonts_css("\n".join(rendered.values()), PAGE_FONTS),
    }
    return PLACEHOLDER.sub(lambda m: values[m.group(1)], read_template()), []


def build(path: Path, out: Path) -> list[str]:
    """Write the page of the bank at path to out; return the problems that stopped it."""
    if out.exists() and PAGE_MARK not in out.read_text(encoding="utf-8", errors="replace"):
        return [f"{out} exists and is not an MCQ Practice page; choose another output path"]
    text, problems = page(path)
    if problems:
        return problems
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_name(f".{out.name}.partial")
    partial.write_text(text, encoding="utf-8")
    partial.replace(out)
    return []


def check_main(argv: list[str]) -> None:
    if not argv or argv[0].startswith("-"):
        sys.exit(__doc__)
    failed = False
    for arg in argv:
        problems = read(Path(arg))[1]
        print("\n".join(f"{arg}: {p}" for p in problems or ["ok"]))
        failed = failed or bool(problems)
    sys.exit(1 if failed else 0)


def build_main(argv: list[str]) -> None:
    if len(argv) != 2 or argv[0].startswith("-"):
        sys.exit(__doc__)
    path, out = Path(argv[0]), Path(argv[1])
    if path.suffix != ".yaml":
        sys.exit(f"{path}: not a .yaml file")
    problems = build(path, out)
    for p in problems:
        print(f"{path}: {p}")
    if problems:
        sys.exit(1)
    print(f"{path}: ok, wrote {out}")
