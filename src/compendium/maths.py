"""Formulas in LaTeX as MathML: KaTeX's, changed where browsers draw it differently, and
split so that a formula wider than the page wraps."""

import html
import itertools
import re
import unicodedata

from compendium.engine import engine

UNARY = re.compile(r"(<mo\b[^>]*>([^<)\]}⟩⌋⌉!′″|‖⋯…⋮⋱]+)</mo>)<mo>([+−±∓])</mo>")
VARIANT = re.compile(
    r'<mi mathvariant="(script|double-struck|fraktur|bold|bold-italic|bold-script|sans-serif)">([A-Za-z0-9]+)</mi>'
)
VARIANT_NAMES = {
    "script": "SCRIPT",
    "double-struck": "DOUBLE-STRUCK",
    "fraktur": "FRAKTUR",
    "bold": "BOLD",
    "bold-italic": "BOLD ITALIC",
    "bold-script": "BOLD SCRIPT",
    "sans-serif": "SANS-SERIF",
}
LETTERLIKE = {"SCRIPT": "SCRIPT", "DOUBLE-STRUCK": "DOUBLE-STRUCK", "FRAKTUR": "BLACK-LETTER"}


def styled(variant: str, text: str) -> str:
    """The text in Unicode's mathematical alphanumeric characters, which every
    browser draws, unlike the mathvariant attribute."""
    name, out = VARIANT_NAMES[variant], []
    for c in text:
        kind = (
            "DIGIT " + unicodedata.name(c).split()[-1]
            if c.isdigit()
            else ("CAPITAL " if c.isupper() else "SMALL ") + c.upper()
        )
        for candidate in (f"MATHEMATICAL {name} {kind}", f"{LETTERLIKE.get(name, name)} {kind}"):
            try:
                out.append(unicodedata.lookup(candidate))
                break
            except KeyError:
                continue
        else:
            return ""
    return "".join(out)


WORDS = re.compile(
    r"(?<=</mo>)<mtext>([^<]*[^<\s][^<]*)</mtext>|<mtext>([^<]*[^<\s][^<]*)</mtext>(?=<mo\b)"
)  # beside an operator
TEX: dict[tuple[str, bool], dict] = {}  # KaTeX's output, by formula and display
TEX_KEEP = 50_000  # formulas remembered at most


def prerender_tex(formulas) -> None:
    """Render formulas, each (source, display), with KaTeX in one call, for render_tex."""
    todo = [f for f in dict.fromkeys(formulas) if f not in TEX]
    if not todo:
        return
    if len(TEX) + len(todo) > TEX_KEEP:
        TEX.clear()
    TEX.update(zip(todo, engine().call("texs", [list(f) for f in todo]), strict=True))


MATH_DISPLAY = {
    "math_inline": False,
    "math_inline_double": True,
    "math_block": True,
}  # each math token: whether display


def render_tex(src: str, display: bool) -> str:
    r = TEX.get((src, display))
    if r is None:
        prerender_tex([(src, display)])
        r = TEX[src, display]
    if "error" in r:
        raise ValueError(r["error"])
    # The TeX source KaTeX keeps beside the MathML is never shown; leave it out.
    out = re.sub(
        r"<semantics>(.*)<annotation encoding=\"application/x-tex\">.*?</annotation></semantics>",
        r"\1",
        r["html"],
        flags=re.DOTALL,
    )
    out = VARIANT.sub(
        lambda m: (
            (
                f'<mi mathvariant="normal">{styled(m[1], m[2])}</mi>'
                if len(m[2]) == 1
                else f"<mi>{styled(m[1], m[2])}</mi>"
            )
            if styled(m[1], m[2])
            else m[0]
        ),
        out,
    )
    # Browsers take <mtext> for a space, so the operator of "rate = speed" would have its room around the formula.
    out = WORDS.sub(r'<mi mathvariant="normal">\1\2</mi>', out)
    # A sign right after another operator, as in x = -1, is unary: browsers would space it as binary.
    out = UNARY.sub(r'\1<mo form="prefix">\3</mo>', out)
    return boxes(space_functions(out) if APPLY in out else out)


MENCLOSE = re.compile(r'<menclose notation="box">|<menclose\b[^>]*>|</menclose>')


def boxes(m: str) -> str:
    """MathML with each box (\boxed, \fbox) an mrow of class "boxed", which content.css
    draws a border round: Chromium does not draw menclose."""
    out, stack, at = [], [], 0
    for t in MENCLOSE.finditer(m):
        out.append(m[at : t.start()])
        if t[0].startswith("</"):
            out.append("</mrow>" if stack.pop() else t[0])
        else:
            box = t[0] == '<menclose notation="box">'
            stack.append(box)
            out.append('<mrow class="boxed">' if box else t[0])
        at = t.end()
    return "".join(out) + m[at:]


MATH_TAG = re.compile(r"<(/?)([a-zA-Z]+)[^>]*?(/?)>")
MATH_ROOT = re.compile(r'^<span class="katex">(<math[^>]*>)<mrow>(.*)</mrow></math></span>$', re.DOTALL)
MATH_OP = re.compile(r"^<mo\b[^>]*>([^<]*)</mo>$")
MATH_SCRIPTED = re.compile(r"^<(?:msup|msub|msubsup)><mo\b[^>]*>([^<]*)</mo>")
RELATIONS = set("=≠≈≃≅≡<>≤≥≪≫∝∼→←↔⇒⇐⇔⟶⟵⟹⟸⟺↦∈∉⊂⊆⊃⊇")
BINARY = set("+−±∓×·")
OPENING, CLOSING, BARS = set("([{⟨⌊⌈"), set(")]}⟩⌋⌉"), {"|", "‖"}


def math_children(s: str) -> list[str]:
    """The top-level elements of a MathML fragment."""
    out, depth, start = [], 0, 0
    for m in MATH_TAG.finditer(s):
        if m[3]:
            if depth == 0:
                out.append(m[0])
        elif m[1]:
            depth -= 1
            if depth == 0:
                out.append(s[start : m.end()])
        else:
            if depth == 0:
                start = m.start()
            depth += 1
    return out


APPLY = "<mo>\u2061</mo>"  # what KaTeX puts after a function name, and browsers draw as nothing
THIN = '<mspace width="0.1667em"></mspace>'
FUNCTION = re.compile(
    rf"<(?:msup|msub|msubsup|munder|mover|munderover)><mrow><mi\b[^>]*>[^<]+</mi>{APPLY}</mrow>"
)  # with a script or limits
ROWS = {
    "math",
    "mrow",
    "mstyle",
    "mtd",
    "msqrt",
    "mpadded",
    "mphantom",
    "menclose",
}  # elements that set their children in a row
SPACE = re.compile(r"<mspace\b|<mtext>\s*</mtext>")
BRACKETED = re.compile(r"<mrow><mo\b[^>]*>[(\[{⟨⌊⌈]</mo>")


def space_functions(m: str) -> str:
    """MathML with the thin space TeX sets between a function name and what stands beside
    it, as in 2 ln x. An operator or bracket beside the name keeps its own spacing."""
    tag = MATH_TAG.match(m)
    if APPLY not in m or not tag or not (kids := math_children(m[tag.end() : m.rindex("</")])):
        return m
    kids = [space_functions(k) for k in kids]
    if tag[2] not in ROWS:  # each child has a place of its own, as in a fraction or a superscript
        return tag[0] + "".join(k for k in kids if k != APPLY) + m[m.rindex("</") :]
    out = kids[:1]
    for i, (a, b) in enumerate(itertools.pairwise(kids), 1):
        after = a == APPLY or FUNCTION.match(a)
        before = b != APPLY and (kids[i + 1 : i + 2] == [APPLY] or FUNCTION.match(b))
        op = MATH_OP.match(a)
        if (
            not SPACE.match(a)
            and not SPACE.match(b)
            and (
                (after and not b.startswith("<mo") and not BRACKETED.match(b))
                or (before and (not op or op[1] in CLOSING or op[1] == "!"))
            )
        ):
            out.append(THIN)
        out.append(b)
    return tag[0] + "".join(out) + m[m.rindex("</") :]


def break_ops(kids: list[str]) -> dict[int, str]:
    """The top-level relations ("rel") and binary operators ("bin") outside brackets,
    by position: the places TeX breaks a formula."""
    ops = [html.unescape(o[1]) if (o := MATH_OP.match(k)) else None for k in kids]
    found, open_ = {}, []
    for i, op in enumerate(ops):
        if op is None:
            # A closing bracket that carries a script, as in (a + b)^2, closes too.
            closer = html.unescape(o[1]) if (o := MATH_SCRIPTED.match(kids[i])) else None
            if open_ and (closer in CLOSING or closer == open_[-1] in BARS):
                open_.pop()
            continue
        if open_ and (op in CLOSING or op == open_[-1] in BARS):
            open_.pop()
        elif op in OPENING or op in BARS:
            open_.append(op)
        elif open_ or i == len(ops) - 1 or ops[i + 1] in RELATIONS:
            continue
        elif op in RELATIONS:
            found[i] = "rel"
        # A sign at the start or right after another operator is unary.
        elif op in BINARY and i > 0 and ops[i - 1] is None:
            found[i] = "bin"
    return found


def wrap_points(m: str) -> str:
    """Inline maths split after each top-level relation and binary operator outside
    brackets, the places TeX breaks a formula in running text, into <math> elements
    joined by <wbr>. MathML never wraps, and each piece stays on the text baseline."""
    root = MATH_ROOT.match(m)
    if not root:
        return m
    kids = math_children(root[2])
    pieces, start = [], 0
    for i in break_ops(kids):
        pieces.append("".join(kids[start : i + 1]))
        start = i + 1
    if not pieces:
        return m
    pieces.append("".join(kids[start:]))
    return '<span class="katex">' + "<wbr>".join(f"{root[1]}<mrow>{p}</mrow></math>" for p in pieces) + "</span>"


QUAD = re.compile(r'^<mspace width="([12])em"\s*/?>(?:</mspace>)?$')
CONNECTIVE = re.compile(r"^<(mo|mtext)\b[^>]*>[^<]*</\1>$")


def stack_equations(m: str) -> str:
    """Give each equation its own row when uneven rows of independent equations
    would leave gaps as wide as the longest result in each column."""
    table = re.fullmatch(
        r'(<span class="katex"><math [^>]*>)(<mtable [^>]*?)'
        r'columnalign="right left(?: right left)+" columnspacing="[^"]+">'
        r"(.*)</mtable></math></span>",
        m,
        re.DOTALL,
    )
    if not table:
        return m
    rows = [math_children(row.removeprefix("<mtr>").removesuffix("</mtr>")) for row in math_children(table[3])]
    if len({len(row) for row in rows}) < 2 or any(len(row) % 2 for row in rows):
        return m
    lines = []
    for row in rows:
        for lhs, rhs in zip(row[::2], row[1::2], strict=True):
            if not re.sub(r"<[^>]+>", "", lhs).strip() or not re.sub(r"<[^>]+>", "", rhs).lstrip().startswith("="):
                return m
            lines.append(f"<mtr>{lhs}{rhs}</mtr>")
    return (
        table[1]
        + table[2]
        + 'columnalign="right left" columnspacing="0em">'
        + "".join(lines)
        + "</mtable></math></span>"
    )


def flow_points(m: str) -> str:
    """Display maths split into <math> elements so that a formula wider than the page
    wraps instead of scrolling. Formulas set apart by \\quad or \\qquad that do not
    fit on one line take a line each. A formula still too wide breaks where TeX
    would: before a top-level relation, then before a top-level binary operator. A
    left-hand side stays on the line of its first relation. A formula that fits
    stays on one line."""
    root = MATH_ROOT.match(m)
    if not root:
        return stack_equations(m)
    open_tag = root[1].replace(' display="block"', ' displaystyle="true"')

    def cut(kids, at):
        edges = [0, *at, len(kids)]
        return [kids[a:b] for a, b in itertools.pairwise(edges) if a < b]

    def piece(kids, first):
        if not first and MATH_OP.match(kids[0]):  # an operator that opens a line keeps its spacing
            kids = [kids[0].replace("<mo", '<mo form="infix"', 1), *kids[1:]]
        return f"""<span class="mf-piece">{open_tag}<mrow>{"".join(kids)}</mrow></math></span>"""

    def group(kids):
        out = []
        rels = [i for i, k in break_ops(kids).items() if k == "rel" and i > 0]
        lead = rels.pop(0) if rels else -1  # a left-hand side stays with its first relation
        for c, chunk in enumerate(cut(kids, rels)):
            parts = cut(chunk, [i for i, k in break_ops(chunk).items() if k == "bin" and (c > 0 or i > lead)])
            parts = [piece(p, c == 0 and j == 0) for j, p in enumerate(parts)]
            if c == 0:  # the opening chunk lies in the group's own lines, which sets its width by them
                out += parts
            else:
                out.append(parts[0] if len(parts) == 1 else '<span class="mf-chunk">' + "<wbr>".join(parts) + "</span>")
        return out

    kids = math_children(root[2])
    gaps = [i for i, k in enumerate(kids) if QUAD.match(k)]
    formulas = []
    for part in cut(kids, gaps):
        gap, body = [k for k in part if QUAD.match(k)], [k for k in part if not QUAD.match(k)]
        if formulas and body and len(formulas[-1]) == 1 and CONNECTIVE.match(formulas[-1][0]):
            formulas[-1] += gap[:1] + body  # a connective such as an arrow or "or" opens the formula after it
        elif body:
            formulas.append(body)
    groups = [group(f) for f in formulas]
    if len(groups) == 1 and len(groups[0]) == 1:
        return m
    wide = any(q[1] == "2" for k in kids if (q := QUAD.match(k)))
    cls = "katex math-flow" + (" mf-qq" if wide else " mf-q" if gaps else "")
    return (
        f'<span class="{cls}">'
        + " ".join('<span class="mf-group">' + "<wbr>".join(g) + "</span>" for g in groups)
        + "</span>"
    )
