"""The diagrams of documents: `plot` and `schemdraw` code drawn by matplotlib, `dot` by
Graphviz, and the drawings written in `svg` blocks, as SVG in the theme's colours, with a check for labels too close to something."""

import base64
import hashlib
import io
import logging
import os
import re
import shutil
from contextlib import suppress
from functools import cache
from html.parser import HTMLParser
from pathlib import Path

from compendium import ASSETS, cache_folder
from compendium.artist import Failed, artists
from compendium.engine import engine
from compendium.fonts import characters

# Diagram colours besides black and white; the template maps each to a light
# and a dark theme variant. Keep in sync with document-format.md.
PALETTE = {"#2563eb": "blue", "#dc2626": "red", "#16a34a": "green", "#ea580c": "orange", "#9333ea": "purple"}
# The grey of a plot's axes, ticks and grid, which no author writes; the template maps
# it to the theme's.
MUTED = "#808080"
INK = {"black", "#000", "#000000", "rgb(0,0,0)", "currentcolor"}
PAPER = {"white", "#fff", "#ffffff", "rgb(255,255,255)"}
ALLOWED = INK | PAPER | set(PALETTE) | {"none", "transparent", "inherit"}

OVERLAP_OK = "overlap-ok"
# The styles diagrams draw text with: IBM Plex Sans, as on the page, at a weight, each
# with the DejaVu Sans style that supplies the symbols Plex lacks, such as ∠. The
# fonts made from them have a family name of their own, so that matplotlib never takes
# a copy of Plex installed on the machine instead.
DIAGRAM_FAMILY, DIAGRAM_PS_NAME = "Compendium Diagram Sans", "CompendiumDiagramSans"
DIAGRAM_FONTS = (
    ("normal", 400, "Regular", "DejaVuSans"),
    ("normal", 600, "SemiBold", "DejaVuSans-Bold"),
    ("normal", 700, "Bold", "DejaVuSans-Bold"),
    ("italic", 400, "Italic", "DejaVuSans-Oblique"),
    ("italic", 700, "Bold Italic", "DejaVuSans-BoldOblique"),
)


def plotting():
    """Matplotlib, drawing without a window and keeping its list of fonts in the cache folder."""
    os.environ.setdefault("MPLCONFIGDIR", str(cache_folder() / "matplotlib"))
    import matplotlib

    matplotlib.use("Agg")
    return matplotlib


@cache
def diagram_fonts() -> list[str]:
    """Make matplotlib draw text in IBM Plex Sans and maths in STIX, as the page does.
    Matplotlib reads only static TrueType fonts, so each style is made once from the
    page's font files and matplotlib's DejaVu Sans, and kept in the cache folder under
    a name that changes with them. Each font is whole: matplotlib sets the text of a
    label that mixes text and maths in one font, without falling back to another. Returns
    the fonts' files."""
    matplotlib = plotting()
    from matplotlib import font_manager

    blocks = ("latin", "latin-ext", "greek")
    sources = {
        style: [ASSETS / "fonts" / f"ibm-plex-sans-{b}-wght-{style}.woff2" for b in blocks]
        for style in ("normal", "italic")
    }
    extra = {name: Path(matplotlib.get_data_path()) / "fonts" / "ttf" / f"{name}.ttf" for *_, name in DIAGRAM_FONTS}
    key = hashlib.sha256(
        b"".join(
            f.read_bytes() for f in [*(f for files in sources.values() for f in files), *sorted(set(extra.values()))]
        )
    ).hexdigest()[:16]
    folder = cache_folder() / "diagram-fonts" / key
    files = []
    for style, weight, subfamily, name in DIAGRAM_FONTS:
        path = folder / f"diagram-sans-{subfamily.lower().replace(' ', '-')}.ttf"
        if not path.is_file():
            make_static_font(sources[style], weight, extra[name], subfamily, path)
            for old in folder.parent.iterdir():  # fonts made from other files
                if old != folder:
                    shutil.rmtree(old, ignore_errors=True)
        font_manager.fontManager.addfont(str(path))
        files.append(str(path))
    return files


def make_static_font(sources: list[Path], weight: int, extra: Path, subfamily: str, out: Path) -> None:
    """The variable font files (one per Unicode block) at one weight, with the glyphs
    they lack from extra, as one TrueType font of DIAGRAM_FAMILY."""
    from fontTools import subset
    from fontTools.merge import Merger
    from fontTools.ttLib import TTFont
    from fontTools.ttLib.scaleUpem import scale_upem
    from fontTools.varLib.instancer import instantiateVariableFont

    log = logging.getLogger("fontTools")  # it reports the tables it drops, which diagrams do not use
    level = log.level
    log.setLevel(logging.ERROR)

    def piece(font) -> io.BytesIO:
        buf = io.BytesIO()
        font.save(buf)
        buf.seek(0)
        return buf

    try:
        pieces, have = [], set()
        for src in sources:
            with TTFont(src) as font:
                instantiateVariableFont(font, {"wght": weight}, inplace=True, static=True, updateFontNames=True)
                font.flavor = None
                have |= characters(font)
                upem = font["head"].unitsPerEm  # ty: ignore[missing-attribute]  # set as the file is read
                pieces.append(piece(font))
        with TTFont(extra) as font:
            sub = subset.Subsetter(
                subset.Options(hinting=False, layout_features=[], name_IDs=["*"], notdef_outline=True)
            )
            sub.populate(unicodes=characters(font) - have)
            sub.subset(font)
            scale_upem(font, upem)
            pieces.append(piece(font))
        font = Merger().merge(pieces)
        names = font["name"]
        for nid in (1, 2, 3, 4, 6, 16, 17):
            names.removeNames(nameID=nid)
        ps = f"{DIAGRAM_PS_NAME}-{subfamily.replace(' ', '')}"
        for nid, value in ((1, DIAGRAM_FAMILY), (2, subfamily), (3, ps), (4, f"{DIAGRAM_FAMILY} {subfamily}"), (6, ps)):
            names.setName(value, nid, 3, 1, 0x409)
        # Whole or not at all, should another process be making it too.
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_name(f"{out.name}.{os.getpid()}.part")
        part.write_bytes(piece(font).getvalue())
        try:
            part.replace(out)
        except PermissionError:  # Windows: another process has made it and reads it
            with suppress(OSError):
                part.unlink()
    finally:
        log.setLevel(level)


# The look shared by plot and schemdraw diagrams: the page's fonts, and text drawn as
# outlines, so that it looks the same wherever the page is opened.
DIAGRAM_RC = {
    "font.family": "sans-serif",
    "font.sans-serif": [DIAGRAM_FAMILY],
    "mathtext.fontset": "stix",
    "svg.fonttype": "path",
}
# A plot's frame is quiet: axes, ticks and grid in grey, no box round the plot or its legend.
PLOT_RC = DIAGRAM_RC | {
    "font.size": 10.5,
    "axes.titlesize": 12,
    "axes.titleweight": 600,
    "axes.labelsize": 10.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": MUTED,
    "axes.linewidth": 0.8,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "xtick.labelcolor": "black",
    "ytick.labelcolor": "black",
    "grid.color": MUTED,
    "grid.alpha": 0.35,
    "grid.linewidth": 0.7,
    "legend.frameon": False,
    "lines.linewidth": 1.8,
}


def overlaps(fig, *, clearance: float = 0) -> tuple[list[str], list[str]]:
    """The labels (text() and annotate() in a plot, labels in a schemdraw
    drawing) too close to a line, marker, outline or another label, each as a
    description, and the labels marked OVERLAP_OK. A label with a filled
    background box may cross lines."""
    import numpy as np
    from matplotlib.colors import to_rgba
    from matplotlib.path import Path as MplPath
    from matplotlib.text import Text
    from matplotlib.transforms import Bbox

    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    pt = fig.dpi / 72
    shrink = 2 * pt  # glyphs sit inside their box

    def seen(a):
        return a.get_visible() and (a.get_alpha() is None or a.get_alpha() > 0)

    def stroked(colour, width):
        return width > 0 and to_rgba(colour)[3] >= 0.5

    texts = [t for ax in fig.axes for t in ax.texts if seen(t) and t.get_text().strip()]
    marked = [repr(t.get_text()) for t in texts if t.get_gid() == OVERLAP_OK]
    texts = [t for t in texts if t.get_gid() != OVERLAP_OK]
    boxes = [Text.get_window_extent(t, r).padded(-shrink) for t in texts]  # without an annotation's arrow

    def clip(a):
        return a.get_clip_box() if a.get_clip_on() and a.get_clip_box() is not None else None

    def dots(pts, h):
        return [Bbox.from_extents(x - h, y - h, x + h, y + h) for x, y in pts]

    shapes = []  # (display path or None, marker boxes, clip box, what, stroke width in points)
    for ax in fig.axes:
        for ln in ax.lines:
            if not seen(ln):
                continue
            v = ln.get_transform().transform(ln.get_path().vertices)
            gap = np.isnan(v).any(axis=1)  # NaN breaks a line into pieces
            if ln.get_linestyle() not in ("None", "", " ") and stroked(ln.get_color(), ln.get_linewidth()):
                pieces = (p[~np.isnan(p).any(axis=1)] for p in np.split(v, np.flatnonzero(gap)))
                shapes += [(MplPath(p), [], clip(ln), "a line", ln.get_linewidth()) for p in pieces if len(p) > 1]
            if ln.get_marker() not in (None, "None", "", " "):
                marks = dots(v[~gap], ln.get_markersize() * pt / 2)
                shapes.append((None, marks, clip(ln), "a marker", ln.get_markeredgewidth()))
        for p in [*ax.patches, *ax.spines.values()]:
            if seen(p) and stroked(p.get_edgecolor(), p.get_linewidth()):
                shapes.append(
                    (p.get_transform().transform_path(p.get_path()), [], clip(p), "an outline", p.get_linewidth())
                )
        for c in ax.collections:
            if not seen(c):
                continue
            width = max(c.get_linewidth(), default=0)
            sizes = c.get_sizes() if hasattr(c, "get_sizes") else []
            if len(c.get_offsets()) and len(sizes):  # scatter markers
                pts = c.get_offset_transform().transform(c.get_offsets())
                shapes.append((None, dots(pts, max(sizes) ** 0.5 * pt / 2), clip(c), "a marker", width))
            elif len(c.get_edgecolor()) and stroked(c.get_edgecolor()[0], width):
                shapes += [
                    (c.get_transform().transform_path(q), [], clip(c), "an outline", width) for q in c.get_paths()
                ]

    found = []
    for i, (t, box) in enumerate(zip(texts, boxes, strict=True)):
        box = box.padded(clearance * pt)
        hits = [f"label {texts[j].get_text()!r}" for j in range(i + 1, len(texts)) if box.overlaps(boxes[j])]
        patch = t.get_bbox_patch()
        if not (patch and patch.get_fill() and to_rgba(patch.get_facecolor())[3] > 0):
            for path, marks, cb, what, width in shapes:
                area = box.padded(width * pt / 2) if clearance else box
                if cb:
                    area = Bbox.intersection(area, cb)
                if area and (
                    any(area.overlaps(m) for m in marks)
                    or (path is not None and path.intersects_bbox(area, filled=False))
                ):
                    hits.append(what)
        if hits:
            found.append(f"label {t.get_text()!r} is too close to " + ", ".join(dict.fromkeys(hits)))
    return found, marked


def end_labels(drawing) -> list[str]:
    """The labels at the end of an upright component, each as a description. Schemdraw
    turns a component's label positions with it, so there "left" and "right" are its ends,
    on the wire. A wire's own label belongs at its end, and one without text draws nothing."""
    import schemdraw.elements as elm

    def has_text(label) -> bool:
        parts = label.label if isinstance(label.label, (list, tuple)) else [label.label]
        return any(str(part).strip() for part in parts)

    return [
        f"label {label.label!r} is at the end of an upright component; beside it, loc='top' is the left side and "
        "loc='bottom' the right"
        for e in drawing.elements
        if isinstance(e, elm.Element2Term) and not isinstance(e, elm.Line) and 45 < e.transform.theta % 180 < 135
        for label in getattr(e, "_userlabels", ())
        if label.loc in ("left", "lft", "right", "rgt") and has_text(label)
    ]


def run_schemdraw(code: str, png: bool, lint: bool) -> tuple[str, bytes | None, list[str], list[str]]:
    matplotlib = plotting()
    import matplotlib.pyplot as plt
    import schemdraw
    import schemdraw.elements as elm
    import schemdraw.logic as logic

    diagram_fonts()
    schemdraw.use("matplotlib")
    schemdraw.config(font="sans-serif", mathfont="stix")
    for key in ("namecolor", "nodecolor", "edgecolor"):
        logic.TimingDiagram.defaults[key] = "black"
    logic.TimingDiagram.defaults["tickcolor"] = MUTED
    try:
        with matplotlib.rc_context(DIAGRAM_RC):
            ns = {"schemdraw": schemdraw, "elm": elm, "logic": logic}
            exec(code, ns)
            drawings = [v for v in ns.values() if isinstance(v, schemdraw.Drawing)]
            if len(drawings) != 1:
                raise ValueError("a schemdraw block must create exactly one schemdraw.Drawing")
            d = drawings[0]
            image = io.BytesIO()
            if png:
                d.save(image, dpi=110)  # ty: ignore[invalid-argument-type]  # matplotlib takes a file too
            svg = d.get_imagedata("svg").decode()
            # Schemdraw places component labels automatically, often tight against wires.
            found, marked = overlaps(d.fig.fig) if lint else ([], [])  # ty: ignore[missing-union-attribute]  # get_imagedata drew it
            if lint:
                found += end_labels(d)
    finally:
        plt.close("all")
    return svg, image.getvalue() or None, found, marked


def run_plot(code: str, png: bool, lint: bool) -> tuple[str, bytes | None, list[str], list[str]]:
    matplotlib = plotting()
    import matplotlib.pyplot as plt
    import numpy as np

    diagram_fonts()
    plt.close("all")
    try:
        with matplotlib.rc_context(PLOT_RC | {"axes.prop_cycle": plt.cycler(color=["#000000", *PALETTE])}):
            exec(code, {"plt": plt, "np": np})
            fig = plt.gcf()
            image = io.BytesIO()
            if png:
                fig.savefig(image, dpi=110, bbox_inches="tight")
            buf = io.StringIO()
            fig.savefig(buf, format="svg", bbox_inches="tight", transparent=True)
            found = overlaps(fig, clearance=1.25) if lint else ([], [])
    finally:
        plt.close("all")
    return buf.getvalue(), image.getvalue() or None, *found


def svg_image(svg: str, width: int | None = None) -> bytes:
    """An SVG drawn on white as a PNG image, in the diagrams' font, at its own size or width pixels."""
    import resvg_py

    return resvg_py.svg_to_bytes(
        svg_string=svg,
        width=width,
        dpi=96,
        background="#ffffff",
        font_files=diagram_fonts(),
        font_family=DIAGRAM_FAMILY,
        serif_family=DIAGRAM_FAMILY,
        sans_serif_family=DIAGRAM_FAMILY,
    )


def run_dot(code: str, png: bool) -> tuple[str, bytes | None, list[str], list[str]]:
    r = engine().call("graph", code)
    if "error" in r:
        if lost := re.findall(r"\blost (\S+) (\S+) edge", r["error"]):
            raise ValueError(
                f"Graphviz cannot draw {', '.join(f'{a} -> {b}' for a, b in lost)}: an edge between "
                "neighbours of one rank, where one has shape=record. Make their labels HTML tables, "
                "with shape=plain"
            )
        raise ValueError(r["error"])
    return r["svg"], svg_image(r["svg"]) if png else None, [], []


RUN = {"plot": run_plot, "schemdraw": run_schemdraw}  # those whose code is Python, which artists run
DRAWN = (*RUN, "dot")  # those that take time to draw
DIAGRAMS = (*DRAWN, "svg")
# The one drawing of an `svg` block.
SVG = re.compile(r"\s*<svg\b(?!.*</svg>.*</svg>|.*<(?:style|foreignObject)\b).*</svg>\s*", re.I | re.S)


class DiagramError(Exception):
    """A diagram that failed to draw, with what went wrong."""


class ActiveMarkup(HTMLParser):
    """Finds HTML that runs code or loads a page: what it finds is in found."""

    TAGS = frozenset({"script", "iframe", "frame", "object", "embed", "applet", "base", "meta", "link", "portal"})

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.found = []

    def handle_starttag(self, tag, attrs):
        if tag in self.TAGS:
            self.found.append(f"<{tag}>")
        for key, value in attrs:
            address = re.sub(r"[\x00-\x20]+", "", value or "").lower()
            if (
                key.startswith("on")
                or key == "srcdoc"
                or address.startswith(("javascript:", "vbscript:", "data:text/html"))
            ):
                self.found.append(f"{key}=")


def active_markup(markup: str) -> str | None:
    """The first thing in a piece of HTML or SVG that runs code or loads a page, or a tag
    that is never closed, which could hide one; None when there is neither."""
    parser = ActiveMarkup()
    parser.feed(markup)
    if not parser.found and parser.rawdata.startswith("<"):
        return "an unfinished tag"
    return parser.found[0] if parser.found else None


def draw(kind: str, code: str, png: Path | None = None, lint: bool = True) -> dict:
    """The diagram of a block of kind (one of DIAGRAMS): "svg", ready to embed,
    "width", its natural width in CSS pixels, and with lint, "overlaps", the labels to
    move (see overlaps and end_labels), and "overlap_ok". Raises DiagramError."""
    try:
        if kind == "dot":
            raw, image, found, marked = run_dot(code, bool(png))
        elif kind == "svg":
            if not SVG.fullmatch(code):
                raise ValueError(
                    "an svg block holds one <svg> drawing and nothing else, without <style> or <foreignObject>"
                )
            if active := active_markup(code):
                raise ValueError(f"{active} cannot go in a diagram")
            raw, image, found, marked = code, svg_image(code, 700) if png else None, [], []
        else:
            drawn = artists.draw(kind, code, bool(png), lint)
            raw, found, marked = drawn["svg"], drawn["overlaps"], drawn["overlap_ok"]
            image = drawn["png"] and base64.b64decode(drawn["png"])
        if png and image:
            png.write_bytes(image)
        svg, width = prepare_svg(raw, kind)
        if active := active_markup(svg):
            raise ValueError(f"{active} cannot go in a diagram")
    except Failed as e:
        raise DiagramError(str(e)) from e
    except Exception as e:  # whatever an artist sends back
        raise DiagramError(f"{type(e).__name__}: {e}") from e
    return {"svg": svg, "width": width, "overlaps": found, "overlap_ok": marked}


def figure_key(kind: str, code: str) -> str:
    """Names a diagram by what draws it: blocks of the same kind and code draw the same."""
    return hashlib.sha256(f"{kind}\0{code}".encode()).hexdigest()[:32]


TAG = re.compile(r"<([a-zA-Z][\w:-]*)(\s[^<>]*?)?(/?)>", re.DOTALL)
ATTR = re.compile(r'\s([\w:-]+)="([^"]*)"')


def map_colour(v: str) -> str | None:
    n = v.replace(" ", "").lower()
    if n in INK:
        return "var(--d-ink)"
    if n in PAPER:
        return "var(--d-paper)"
    if n in PALETTE:
        return f"var(--d-{PALETTE[n]})"
    if n == MUTED:
        return "var(--d-muted)"
    return None


def prepare_svg(svg: str, kind: str) -> tuple[str, float]:
    """The SVG for embedding, with black, white and palette colours mapped to the
    theme, and its natural width in CSS pixels."""
    svg = svg[svg.index("<svg") :]
    svg = re.sub(r"<style[^>]*>.*?</style>", "", svg, flags=re.DOTALL)
    svg = re.sub(r"<!--.*?-->", "", svg, flags=re.DOTALL)
    # matplotlib's figure background would hide the page behind the drawing.
    svg = re.sub(r'<g id="patch_1">\s*<path [^>]*/>\s*</g>', "", svg, count=1)
    if kind != "svg":
        svg = re.sub(r"<title>.*?</title>", "", svg, flags=re.DOTALL)
    background = [kind == "dot"]
    width = [0.0]

    def fix(m):
        name, attrs, close = m.group(1), m.group(2) or "", m.group(3)
        style, keep = {}, []
        for k, v in ATTR.findall(attrs):
            if k == "style":
                for decl in v.split(";"):
                    if ":" in decl:
                        a, b = decl.split(":", 1)
                        style[a.strip()] = b.strip()
            elif k in ("fill", "stroke", "stop-color", "color") and map_colour(v):
                style[k] = map_colour(v)
            else:
                keep.append((k, v))
        for k in ("fill", "stroke", "stop-color", "color"):
            if k in style and map_colour(style[k]):
                style[k] = map_colour(style[k])
        if background[0] and name == "polygon" and style.get("fill") == "var(--d-paper)":
            style["fill"] = "none"  # Graphviz's page background
            background[0] = False
        if name == "svg":
            attrs_d = dict(keep)
            num = re.match(r"([\d.]+)(pt|px)?$", attrs_d.get("width", ""))
            if num:
                width[0] = float(num.group(1)) * (4 / 3 if num.group(2) == "pt" else 1)
            elif "viewBox" in attrs_d:
                width[0] = float(attrs_d["viewBox"].split()[2])
                keep.append(("width", attrs_d["viewBox"].split()[2]))
            style.setdefault("fill", "var(--d-ink)")
            keep = [(k, v) for k, v in keep if k != "class"] + [("class", f"diagram-{kind}")]
        a = "".join(f' {k}="{v}"' for k, v in keep)
        if style:
            a += ' style="' + "; ".join(f"{k}: {v}" for k, v in style.items()) + '"'
        return f"<{name}{a}{close}>"

    svg = TAG.sub(fix, svg)
    return re.sub(r"\n\s*\n", "\n", svg).strip(), width[0]
