"""PDFs, read and made through PDFium: page counts, page images, text, photos made into
pages, and copies of pages with their images shrunk.

PDFium must not run in two threads at once, so every function here holds LOCK while it
uses it. A PDF that cannot be read raises Unreadable.
"""

from __future__ import annotations

import contextlib
import ctypes
import io
import re
import threading
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw
from PIL import Image, ImageChops, ImageFilter, ImageStat

LOCK = threading.RLock()

# An image of more than this many pixels per inch on its page is shrunk to SHRUNK_PPI.
MOST_PPI, SHRUNK_PPI, SHRUNK_QUALITY = 225, 150, 75
LONG_SIDE = 842  # points: a photo's page is as tall as an A4 sheet

# How two pages are compared: as grey images this wide, where a difference of at least
# DIFFERENT levels (of 255), after a blur that hides compression, is a difference. A decimal
# point is one; what shrinking a page's images changes stays below it. Most different pages
# differ at the small width already.
COMPARE_WIDTH, SMALL_WIDTH, DIFFERENT = 1000, 420, 28


class Unreadable(Exception):
    """A PDF that PDFium cannot open, or a page it cannot use."""


@contextlib.contextmanager
def opened(source: Path | bytes):
    """The PDF at a path or in bytes, open, with LOCK held."""
    with LOCK:
        try:
            doc = pdfium.PdfDocument(source)
        except (pdfium.PdfiumError, OSError) as e:
            why = "it needs a password" if "assword" in str(e) else "it is damaged or not a PDF"
            raise Unreadable(f"{source if isinstance(source, Path) else 'the PDF'}: {why}") from None
        try:
            with contextlib.suppress(pdfium.PdfiumError):
                doc.init_forms()  # so that what a form holds is drawn
            yield doc
        finally:
            doc.close()


def count(source: Path | bytes) -> int:
    with opened(source) as doc:
        return len(doc)


def page_count(path: Path) -> int:
    """How many pages the PDF at path has, or 0 when that cannot be told; counted once for
    each version of the file."""
    return _page_count(path, path.stat().st_mtime_ns)


@cache
def _page_count(path: Path, mtime: int) -> int:
    try:
        return count(path)
    except Unreadable:
        return 0


def image(doc: pdfium.PdfDocument, page: int, dpi: float, longest: int = 5000) -> Image.Image:
    """Page page (from 1) of an open PDF at dpi, its longer side at most longest pixels."""
    if not 1 <= page <= len(doc):
        raise Unreadable(f"no page {page}: it has {len(doc)}")
    try:
        p = doc[page - 1]
        scale = min(dpi / 72, longest / max(*p.get_size(), 1))
        return p.render(scale=scale).to_pil().convert("RGB")
    except pdfium.PdfiumError as e:
        raise Unreadable(f"page {page}: {e}") from None


def render(source: Path | bytes, page: int, dpi: float, longest: int = 5000) -> Image.Image:
    with opened(source) as doc:
        return image(doc, page, dpi, longest)


def text(doc: pdfium.PdfDocument, page: int) -> str:
    """The text of page page (from 1) of an open PDF."""
    found = doc[page - 1].get_textpage().get_text_bounded()
    # PDFium gives a hyphen at the end of a line as U+FFFE.
    return re.sub(r"[ \t]+\n", "\n", found.replace("\r\n", "\n").replace("\ufffe", "-\n")).strip()


def comments(doc: pdfium.PdfDocument, page: int) -> list[str]:
    """What the comments on page page (from 1) of an open PDF say, as in a sticky note, which
    no image of the page shows."""
    out = []
    p = doc[page - 1]
    for n in range(raw.FPDFPage_GetAnnotCount(p)):
        annot = raw.FPDFPage_GetAnnot(p, n)
        if not annot:
            continue
        # A form field or link has none of its own, and a popup repeats its comment's.
        if raw.FPDFAnnot_GetSubtype(annot) not in (raw.FPDF_ANNOT_WIDGET, raw.FPDF_ANNOT_LINK, raw.FPDF_ANNOT_POPUP):
            size = raw.FPDFAnnot_GetStringValue(annot, b"Contents", None, 0)
            buffer = ctypes.create_string_buffer(size)
            raw.FPDFAnnot_GetStringValue(annot, b"Contents", ctypes.cast(buffer, ctypes.POINTER(raw.FPDF_WCHAR)), size)
            if said := buffer.raw[:size].decode("utf-16-le", "replace").rstrip("\0").strip():
                out.append(said.replace("\r\n", "\n").replace("\r", "\n"))
        raw.FPDFPage_CloseAnnot(annot)
    return out


def pictures(page: pdfium.PdfPage) -> list[tuple[pdfium.PdfImage, float]]:
    """The images on an open page that stand upright, each with its pixels per inch."""
    out = []
    for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=1):
        left, bottom, right, top = obj.get_bounds()
        width, height = obj.get_px_size()
        if right - left > 1 and top - bottom > 1:
            out.append((obj, max(width / (right - left), height / (top - bottom)) * 72))
    return out


def scan_ppi(source: Path, page: int) -> float | None:
    """The pixels per inch of the largest image on a page, or None without one."""
    with opened(source) as doc:
        if not 1 <= page <= len(doc):
            raise Unreadable(f"no page {page}: it has {len(doc)}")
        found = [(o.get_px_size()[0] * o.get_px_size()[1], ppi) for o, ppi in pictures(doc[page - 1])]
        return max(found)[1] if found else None


# Photos.


def jpeg(im: Image.Image, quality: int) -> io.BytesIO:
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True)
    buf.seek(0)
    return buf


def from_photos(photos: list[Image.Image]) -> bytes:
    """A PDF with one page for each upright image, in order."""
    with LOCK:
        doc = pdfium.PdfDocument.new()
        for im in photos:
            scale = LONG_SIDE / max(im.size)
            most = round(LONG_SIDE / 72 * MOST_PPI)
            if max(im.size) > most:
                im = im.resize([max(1, round(s * most / max(im.size))) for s in im.size], Image.Resampling.LANCZOS)
                scale = LONG_SIDE / max(im.size)
            width, height = im.width * scale, im.height * scale
            page = doc.new_page(width, height)
            obj = pdfium.PdfImage.new(doc)
            obj.load_jpeg(jpeg(im, 88), inline=True)
            obj.set_matrix(pdfium.PdfMatrix().scale(width, height))
            page.insert_obj(obj)
            page.gen_content()
        return saved(doc)


def saved(doc: pdfium.PdfDocument) -> bytes:
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# Copies.


def copied(source: Path, pages: list[int] | None = None) -> bytes:
    """The pages (from 1; None is all of them) of the PDF at source as a PDF of their own,
    its images shrunk where that makes it smaller. Every page is drawn and compared with
    the one it came from before it is returned."""
    data = source.read_bytes()
    whole = data
    with opened(data) as doc:
        if pages is not None and pages != list(range(1, len(doc) + 1)):
            wrong = [p for p in pages if not 1 <= p <= len(doc)]
            if wrong:
                raise Unreadable(f"{source}: no page {wrong[0]}: it has {len(doc)}")
            part = pdfium.PdfDocument.new()
            part.import_pages(doc, [p - 1 for p in pages])
            whole = saved(part)
            part.close()
        else:
            pages = list(range(1, len(doc) + 1))
        with opened(whole) as part:
            wanted = [look(doc, p) for p in pages]
            if [p for p, page in enumerate(wanted, 1) if not same(page, look(part, p))]:
                raise Unreadable(f"{source}: these pages do not come out the same when they are copied out of it")
    small = shrunk(whole)
    if len(small) < len(whole) * 0.95:
        with opened(small) as part:
            if len(part) == len(wanted) and all(same(page, look(part, p)) for p, page in enumerate(wanted, 1)):
                return small
    return whole


def shrunk(data: bytes) -> bytes:
    """The PDF with every image of more than MOST_PPI made smaller, except those drawn
    through a mask, in one colour or turned."""
    with opened(data) as doc:
        for page in doc:
            changed = False
            for obj, ppi in pictures(page):
                m = obj.get_matrix()
                if ppi <= MOST_PPI or abs(m.b) > 0.01 or abs(m.c) > 0.01 or obj.get_metadata().bits_per_pixel < 8:
                    continue
                try:
                    im = obj.get_bitmap(render=False).to_pil()
                    if obj.get_bitmap(render=True).to_pil().convert("RGBA").getextrema()[3][0] < 255:
                        continue
                except (pdfium.PdfiumError, ValueError, KeyError):
                    continue
                size = [max(1, round(s * SHRUNK_PPI / ppi)) for s in im.size]
                im = im.convert("L" if im.mode == "L" else "RGB").resize(size, Image.Resampling.LANCZOS)
                obj.load_jpeg(jpeg(im, SHRUNK_QUALITY), pages=[page], inline=True)
                changed = True
            if changed:
                page.gen_content()
        return saved(doc)


# Comparing pages.


@dataclass
class Look:
    """A page as same() and adds_to() compare it."""

    large: Image.Image
    small: Image.Image
    comments: Counter = field(default_factory=Counter)

    @classmethod
    def of(cls, im: Image.Image, comments: Iterable[str] = ()) -> Look:
        grey = im.convert("L")
        return cls(
            *(
                grey.resize((width, max(1, round(im.height * width / im.width))), Image.Resampling.BOX).filter(
                    ImageFilter.BoxBlur(1)
                )
                for width in (COMPARE_WIDTH, SMALL_WIDTH)
            ),
            Counter(comments),
        )


def look(doc: pdfium.PdfDocument, page: int) -> Look:
    """Page page (from 1) of an open PDF."""
    if not 1 <= page <= len(doc):
        raise Unreadable(f"no page {page}: it has {len(doc)}")
    return Look.of(image(doc, page, 72 * COMPARE_WIDTH / max(doc[page - 1].get_width(), 1)), comments(doc, page))


def alike(a: Look, b: Look) -> bool:
    """Whether two pages have the same shape, to within a pixel or two."""
    return abs(a.small.height - b.small.height) <= 2


def difference(a: Image.Image, b: Image.Image) -> Image.Image:
    return ImageChops.difference(a, b.resize(a.size) if a.size != b.size else b)


def brightest(im: Image.Image) -> int:
    """The value of the brightest pixel of a grey image."""
    return ImageStat.Stat(im).extrema[0][1]


def same(a: Look, b: Look) -> bool:
    """Whether two pages show the same and have the same comments."""
    return (
        alike(a, b)
        and a.comments == b.comments
        and all(brightest(difference(x, y)) < DIFFERENT for x, y in ((a.small, b.small), (a.large, b.large)))
    )


def adds_to(new: Look, old: Look) -> bool:
    """Whether new holds all the writing and comments that old does, and more."""
    if not alike(new, old) or old.comments - new.comments or same(new, old):
        return False
    shade = ImageStat.Stat(old.small).median[0]
    if abs(shade - ImageStat.Stat(new.small).median[0]) >= DIFFERENT:
        return False
    # Writing is lost where the new page is nearer to bare paper than the old one, and
    # hidden where the paper around it is covered, as by a picture.
    for a, b in ((new.small, old.small), (new.large, old.large)):
        paper = Image.new("L", b.size, round(shade))
        ink, now = difference(b, paper), difference(paper, a)
        if brightest(ImageChops.subtract(ink, now)) >= DIFFERENT:
            return False
    paper = Image.new("L", old.small.size, round(shade))
    written, changed = (
        difference(paper, im).point(lambda v: 255 if v >= DIFFERENT else 0) for im in (old.small, new.small)
    )
    if not written.getbbox():
        return False
    around = ImageChops.subtract(written.filter(ImageFilter.MaxFilter(7)), written)
    covered = ImageChops.multiply(around, changed.resize(around.size) if changed.size != around.size else changed)
    return covered.histogram()[255] <= around.histogram()[255] / 2


def joined(filed: Path, pieces: list[bytes]) -> tuple[bytes, list[str]]:
    """The PDF at filed with the pages of the pieces it lacks: a page that adds to one it
    has takes that page's place, and a new one goes at the end. With it, what became of
    each page of the pieces. Every page is compared with the ones it was made from."""
    with LOCK:
        with opened(filed.read_bytes()) as doc:
            held = [look(doc, p) for p in range(1, len(doc) + 1)]
            said, wanted = [], list(held)
            for data in pieces:
                with opened(data) as piece:
                    for n in range(1, len(piece) + 1):
                        page = look(piece, n)
                        at = next((i for i, p in enumerate(wanted) if same(page, p) or adds_to(p, page)), None)
                        if at is not None:
                            said.append(f"already on page {at + 1}")
                            continue
                        at = next((i for i, p in enumerate(wanted) if adds_to(page, p)), None)
                        if at is None:
                            doc.import_pages(piece, [n - 1])
                            wanted.append(page)
                            said.append(f"added as page {len(wanted)}")
                        else:
                            doc.import_pages(piece, [n - 1], index=at)
                            doc.del_page(at + 1)
                            wanted[at] = page
                            said.append(f"in place of page {at + 1}, which it adds to")
            whole = saved(doc)
        with opened(whole) as doc:
            made = [look(doc, p) for p in range(1, len(doc) + 1)]
        if (
            len(made) != len(wanted)
            or not all(map(same, made, wanted))
            or not all(same(m, h) or adds_to(m, h) for m, h in zip(made, held, strict=False))
        ):
            raise Unreadable(f"{filed}: its pages do not come out the same when others are added")
        return whole, said
