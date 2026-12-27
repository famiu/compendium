"""Presentations and text documents (PowerPoint, Word, OpenDocument): made into a PDF by
LibreOffice where it is installed, or else read from the file itself.

What the file itself gives is its text, tables, notes and pictures, with a line for each
thing that only a drawn page would show.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SUFFIXES = (".pptx", ".docx", ".ppt", ".doc", ".odp", ".odt", ".rtf")
READABLE = (".pptx", ".docx")  # what outline() reads
TIMEOUT = 180  # seconds


def libreoffice() -> str | None:
    """LibreOffice's command, or None."""
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    places = (
        ["/Applications/LibreOffice.app/Contents/MacOS/soffice"]
        if sys.platform == "darwin"
        else [
            str(Path(os.environ[name]) / "LibreOffice" / "program" / "soffice.com")
            for name in ("ProgramFiles", "ProgramFiles(x86)")
            if name in os.environ
        ]
    )
    return next((p for p in places if Path(p).is_file()), None)


def to_pdf(path: Path) -> bytes | None:
    """The file as a PDF, or None without LibreOffice or when it cannot convert it."""
    program = libreoffice()
    if program is None:
        return None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        # A profile of its own: a LibreOffice the user has open would otherwise take the job and drop it.
        try:
            subprocess.run(
                [
                    program,
                    "--headless",
                    f"-env:UserInstallation={(Path(tmp) / 'profile').as_uri()}",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    tmp,
                    str(path.absolute()),
                ],
                capture_output=True,
                timeout=TIMEOUT,
            )
        except (subprocess.TimeoutExpired, OSError):
            return None
        out = Path(tmp) / (path.stem + ".pdf")
        return out.read_bytes() if out.is_file() else None


def outline(path: Path, pictures: Path) -> str:
    """The text, tables, notes and pictures of a .pptx or .docx, as Markdown; the pictures
    are written to the folder pictures."""
    return (slides if path.suffix.lower() == ".pptx" else paragraphs)(path, pictures)


def table(rows: list[list[str]]) -> str:
    cells = [[" ".join(c.split()).replace("|", "\\|") for c in row] for row in rows]
    if not cells:
        return ""
    lines = ["| " + " | ".join(row) + " |" for row in cells]
    return "\n".join([lines[0], "|" + "---|" * len(cells[0]), *lines[1:]])


def written(pictures: Path, name: str, blob: bytes) -> str:
    (pictures / name).write_bytes(blob)
    return f"*Picture: {pictures / name}*"


def slides(path: Path, pictures: Path) -> str:
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE as KIND

    out = []
    for number, slide in enumerate(Presentation(str(path)).slides, 1):
        title = slide.shapes.title
        heading = " ".join(title.text_frame.text.split()) if title is not None else ""
        parts, drawn = [f"## Slide {number}" + (f": {heading}" if heading else "")], 0
        if slide._element.get("show") == "0":
            parts.append("*Hidden slide*")
        waiting = sorted(slide.shapes, key=lambda s: (s.top or 0, s.left or 0))
        while waiting:
            shape = waiting.pop(0)
            if title is not None and shape.shape_id == title.shape_id:
                continue
            if shape.shape_type == KIND.GROUP:
                waiting[:0] = list(shape.shapes)
                drawn += 1
            elif hasattr(shape, "image"):
                try:
                    picture = shape.image
                    parts.append(
                        written(pictures, f"{path.stem}-s{number}-{shape.shape_id}.{picture.ext}", picture.blob)
                    )
                except (ValueError, KeyError):  # a picture linked to, not held in the file
                    parts.append("*Not shown: a picture that is not in the file*")
            elif getattr(shape, "has_table", False) and shape.has_table:
                parts.append(table([[c.text for c in row.cells] for row in shape.table.rows]))
            elif getattr(shape, "has_chart", False) and shape.has_chart:
                parts.append(chart(shape.chart))
            elif shape.has_text_frame and shape.text_frame.text.strip():
                parts.append(
                    "\n".join(
                        "  " * p.level + "- " + p.text.replace("\v", " ").strip()
                        for p in shape.text_frame.paragraphs
                        if p.text.strip()
                    )
                )
            elif not shape.is_placeholder:
                drawn += 1
            if "/math" in (xml := shape._element.xml) and "oMath" in xml and shape.shape_type != KIND.GROUP:
                parts.append("*Not shown: how the equations here are set out*")
        if drawn:
            parts.append(f"*Not shown: {drawn} drawn shapes, such as lines, arrows and diagrams*")
        if slide.has_notes_slide and (notes := slide.notes_slide.notes_text_frame) and notes.text.strip():
            parts.append("Speaker notes: " + notes.text.strip())
        out.append("\n\n".join(parts))
    return "\n\n".join(out) + "\n"


def chart(c) -> str:
    try:
        plot = c.plots[0]
        rows = [["", *map(str, plot.categories)]] + [[s.name or "", *map(str, s.values)] for s in plot.series]
        return "*Chart, as its data; how it is drawn is not shown*\n\n" + table(rows)
    except Exception:  # charts of kinds python-pptx does not read
        return "*Not shown: a chart*"


def paragraphs(path: Path, pictures: Path) -> str:
    from docx import Document
    from docx.table import Table

    doc = Document(str(path))
    parts, held = [], 0
    for block in doc.iter_inner_content():
        if isinstance(block, Table):
            parts.append(table([[c.text for c in row.cells] for row in block.rows]))
            continue
        style, text = (block.style.name or "") if block.style else "", block.text.strip()
        if text:
            level = style.removeprefix("Heading ")
            parts.append(
                "#" * min(int(level) + 1, 6) + " " + text
                if level.isdigit()
                else "- " + text
                if style.startswith("List")
                else text
            )
        xml = block._element
        if xml.xpath(".//*[local-name()='oMath']"):
            maths = "".join(t.text or "" for t in xml.xpath(".//*[local-name()='oMath']//*[local-name()='t']"))
            parts.append(f"*Equation, its layout not shown: {maths}*")
        for rel in xml.xpath(".//*[local-name()='blip']/@*[local-name()='embed']"):
            part = doc.part.related_parts.get(rel)
            if part is not None:
                held += 1
                parts.append(written(pictures, f"{path.stem}-{held}{Path(part.partname).suffix}", part.blob))
        if xml.xpath(".//*[local-name()='wsp' or local-name()='wpg' or local-name()='chart' or local-name()='pict']"):
            parts.append("*Not shown: a drawing or chart*")
    return "\n\n".join(p for p in parts if p) + "\n"
