"""Photos of the student's work, added to an answer: kept in the compendium folder for the agent to see."""

import re
import uuid
from pathlib import Path

from PIL import Image

from compendium import pdf, source
from compendium.library.addresses import inside

FOLDER = Path(".compendium", "photos")
NAME = re.compile(r"[0-9a-f]{32}\.jpg")
LONGEST = 2200  # pixels of the longer side: handwriting stays sharp
PAGES = 20  # of a PDF


class Refused(Exception):
    """Why a file cannot be added, for the student."""


def folder(data: Path) -> Path:
    if not inside(data, data / FOLDER):
        raise Refused("Photos must stay in your compendium.")
    (data / FOLDER).mkdir(parents=True, exist_ok=True)
    (data / FOLDER / ".gitignore").write_text("*\n", encoding="utf-8")  # private, in a compendium folder kept with git
    return data / FOLDER


def file(data: Path, name: str) -> Path | None:
    """The photo of this name, or None when there is none."""
    path = data / FOLDER / name
    return path if NAME.fullmatch(name) and inside(data, path) and path.is_file() else None


def pictures(path: Path) -> list[Image.Image]:
    """What a file shows: a photo, or each page of a PDF."""
    with path.open("rb") as f:
        is_pdf = b"%PDF-" in f.read(1024)
    try:
        if not is_pdf:
            return [source.picture(source.Photo(path))]
        with pdf.opened(path) as doc:
            if len(doc) > PAGES:
                raise Refused(f"This PDF has {len(doc)} pages. It can have up to {PAGES}.")
            return [pdf.image(doc, n, 200, LONGEST) for n in range(1, len(doc) + 1)]
    except (SystemExit, pdf.Unreadable, Image.DecompressionBombError):  # what source.picture and pdf raise
        raise Refused("This file is not a photo or a PDF.") from None


def add(data: Path, path: Path) -> list[str]:
    """Keep what the file at path shows. Returns the names, in order."""
    names = []
    for im in pictures(path):
        im.thumbnail((LONGEST, LONGEST))
        names.append(f"{uuid.uuid4().hex}.jpg")
        (folder(data) / names[-1]).write_bytes(pdf.jpeg(im, 85).getvalue())
    return names
