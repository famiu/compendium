"""The fonts of pages: subset to the characters a page draws and embedded in it, or linked whole."""

import base64
import html
import io
import logging
import re
from functools import cache

from compendium import ASSETS

FONTS = [  # family, style, weights, files (one per Unicode block, in fallback order), which text it draws
    (
        "IBM Plex Sans",
        "normal",
        "100 700",
        ["ibm-plex-sans-latin-wght-normal", "ibm-plex-sans-latin-ext-wght-normal", "ibm-plex-sans-greek-wght-normal"],
        "text",
    ),
    (
        "IBM Plex Sans",
        "italic",
        "100 700",
        ["ibm-plex-sans-latin-wght-italic", "ibm-plex-sans-latin-ext-wght-italic", "ibm-plex-sans-greek-wght-italic"],
        "text",
    ),
    (
        "JetBrains Mono",
        "normal",
        "100 800",
        [
            "jetbrains-mono-latin-wght-normal",
            "jetbrains-mono-latin-ext-wght-normal",
            "jetbrains-mono-greek-wght-normal",
            "jetbrains-mono-symbols-wght-normal",
        ],
        "code",
    ),
    ("STIX Two Math", "normal", "400", ["stix-two-math"], "math"),
]


def characters(font) -> set[int]:
    """The characters a font (fontTools' TTFont) has."""
    return set(font.getBestCmap() or ())


@cache
def font_cmap(name: str) -> frozenset:
    from fontTools.ttLib import TTFont

    return frozenset(characters(TTFont(ASSETS / "fonts" / f"{name}.woff2")))


def subset_font(name: str, codepoints: set[int]) -> bytes:
    from fontTools import subset
    from fontTools.ttLib import TTFont

    logging.getLogger("fontTools").setLevel(logging.ERROR)
    font = TTFont(ASSETS / "fonts" / f"{name}.woff2", recalcTimestamp=False)
    opts = subset.Options(flavor="woff2", layout_features=["*"], name_IDs=["*"], notdef_outline=True)
    s = subset.Subsetter(opts)
    s.populate(unicodes=codepoints)
    s.subset(font)
    buf = io.BytesIO()
    font.save(buf)
    return buf.getvalue()


def ranges(cps) -> str:
    runs: list[list[int]] = []  # the first and last of each run of characters
    for c in sorted(cps):
        if runs and c == runs[-1][1] + 1:
            runs[-1][1] = c
        else:
            runs.append([c, c])
    return ",".join(f"U+{a:X}" if a == b else f"U+{a:X}-{b:X}" for a, b in runs)


def fonts_css(page: str, loaded: tuple[str, ...] = ()) -> str:
    """@font-face rules embedding each font, subset to the characters the page draws
    with it. The page already carries the font files named in loaded, whole."""

    def chars(s: str) -> set[int]:
        s = re.sub(r"<annotation\b.*?</annotation>", " ", s, flags=re.DOTALL)
        return {ord(c) for c in html.unescape(re.sub(r"<[^>]+>", " ", s))}

    ascii_ = set(range(0x20, 0x7F))
    # A diagram's text is outlines, but for a Graphviz diagram's labels, which the page draws.
    labels = " ".join(
        re.findall(r"<text\b.*?</text>", " ".join(re.findall(r"<svg\b.*?</svg>", page, re.DOTALL)), re.DOTALL)
    )
    plain = re.sub(r"<(math|svg|style|script)\b.*?</\1>", " ", page, flags=re.DOTALL) + " " + labels
    plain += " ".join(
        re.findall(r'<form class="numeric[^>]* data-check="([^"]*)"', page)
    )  # clues, shown on a wrong answer
    sets = {
        "text": chars(plain) | ascii_ | {ord(c) for c in "★⚠✓·–—…×"},
        "code": chars(" ".join(re.findall(r"<code\b.*?</code>|<kbd\b.*?</kbd>", page, re.DOTALL))) | ascii_,
        "math": chars(" ".join(re.findall(r"<math\b.*?</math>", page, re.DOTALL))),
    }
    # A browser draws a one-letter identifier with the letter's mathematical italic character.
    if "<mi>" in page:
        sets["math"] |= {0x210E, *range(0x1D434, 0x1D468), 0x1D6A4, 0x1D6A5, *range(0x1D6E2, 0x1D71C)}
    # Symbols the text fonts lack, such as ∴, come from the maths font.
    covered = set().union(*(font_cmap(n) for f in FONTS if f[4] == "text" for n in f[3]))
    sets["math"] |= sets["text"] - covered
    return font_faces(sets, loaded)


def text_fonts_css(cps: set[int]) -> str:
    """@font-face rules embedding the text font, subset to the characters cps."""
    return font_faces({"text": cps, "code": set(), "math": set()})


def font_faces(sets: dict[str, set[int]], loaded: tuple[str, ...] = ()) -> str:
    """@font-face rules embedding each font subset to the characters of its use
    ("text", "code" or "math") in sets, but for the files named in loaded."""
    css = []
    for family, style, weight, files, use in FONTS:
        want = set(sets[use])
        for name in files:
            cps = want & font_cmap(name)
            want -= cps
            if not cps or name in loaded:
                continue
            data = base64.b64encode(subset_font(name, cps)).decode()
            css.append(
                f'@font-face{{font-family:"{family}";font-style:{style};font-weight:{weight};font-display:block;'
                f'src:url(data:font/woff2;base64,{data}) format("woff2");unicode-range:{ranges(cps)}}}'
            )
    return "\n".join(css)


@cache
def linked_fonts_css(prefix: str) -> str:
    """@font-face rules linking each font file, whole, at prefix + its file name.
    Each file draws only the characters the files before it in FONTS lack, as when
    the fonts are embedded."""
    css = []
    for family, style, weight, files, _ in FONTS:
        seen = set()
        for name in files:
            cps = font_cmap(name) - seen
            seen |= cps
            if cps:
                css.append(
                    f'@font-face{{font-family:"{family}";font-style:{style};font-weight:{weight};font-display:block;'
                    f'src:url("{prefix}{name}.woff2") format("woff2");unicode-range:{ranges(cps)}}}'
                )
    return "\n".join(css)
