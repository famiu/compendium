"""Look at and file the files a student hands over: notes, slides and handouts.

Usage: compendium source show  OUT_DIR FILE ... [--pages 1-3,5] [--dpi 150]
       compendium source match FILE ... FOLDER
       compendium source file  DEST FILE [--pages 1-3,5]
       compendium source file  DEST.pdf [--turn DEGREES] [--crop LEFT,TOP,RIGHT,BOTTOM] PHOTO ...
       compendium source add   FILED.pdf FILE ... [--pages 1-3,5]

show   writes each page of a PDF, photo (JPEG, PNG, HEIC, WebP) or Office file to OUT_DIR
       as an upright JPEG image, and the text a file holds, with the comments on a
       PDF's pages, to a .txt file, page by page. It
       says when a photo was taken, where the camera wrote it into the file.
       An Office file's pages are drawn by LibreOffice, where it is installed. The text of
       a .pptx or .docx is written with its tables, its speaker notes and its pictures, each
       a file of its own, and says what it leaves out.

match  says for each page of the FILEs whether the PDFs in FOLDER (or the one PDF it
       names) already hold it: "same as" a filed page, "part of" one (which holds more),
       "adds to" one (it holds all that is written on the filed page and more), or "new".

file   puts a file at DEST and leaves the original where it is. A PDF is copied with its
       large images shrunk, or only its --pages, and every page is compared with the
       original before DEST is written. Photos become one PDF, a page each, in the order
       given. Any other file is copied as it is. DEST is never overwritten: when it
       already holds the same, file says so, and otherwise it stops.

add    adds to a filed PDF the pages of the FILEs (PDFs, and photos as for file) that it
       lacks: one that adds to a filed page takes that page's place, and a new one goes
       at the end. It says what became of each page, and the filed PDF is replaced only
       after every page of the result is checked.

--turn and --crop stand before a photo and apply to that photo alone:
  --turn   turns it clockwise by 90, 180 or 270 degrees from how it shows upright
  --crop   keeps the part between these edges, in percent of the turned photo's
           width (LEFT, RIGHT) and height (TOP, BOTTOM): 10,0,95,80 cuts 10% off
           the left, 5% off the right and 20% off the bottom
"""

import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import ExifTags, Image, ImageOps, UnidentifiedImageError

from compendium import office, pdf
from compendium.materials import PHOTOS

SHOWN = 2200  # pixels: the longer side of a photo that show writes


@dataclass
class Photo:
    path: Path
    turn: int = 0  # degrees clockwise
    crop: tuple[float, ...] = (0, 0, 100, 100)  # left, top, right, bottom, in percent


def photos(args: list[str]) -> list[Photo]:
    out, options = [], {}
    rest = iter(args)
    for arg in rest:
        if arg == "--turn":
            value = next(rest, "")
            if value not in ("90", "180", "270"):
                sys.exit(f"--turn {value}: not 90, 180 or 270")
            options["turn"] = int(value)
        elif arg == "--crop":
            value = next(rest, "")
            try:
                left, top, right, bottom = crop = tuple(float(x) for x in value.split(","))
                valid = 0 <= left < right <= 100 and 0 <= top < bottom <= 100
            except ValueError:
                valid = False
            if not valid:
                sys.exit(f"--crop {value}: not LEFT,TOP,RIGHT,BOTTOM in percent")
            options["crop"] = crop
        else:
            out.append(Photo(Path(arg), **options))
            options = {}
    if options:
        sys.exit("--turn and --crop stand before the photo they apply to")
    return out


def picture(photo: Photo) -> Image.Image:
    """The photo upright, on white where it is transparent, turned and cropped as asked."""
    from pillow_heif import register_heif_opener

    register_heif_opener()
    try:
        with Image.open(photo.path) as im:
            im = ImageOps.exif_transpose(im)
            if im.has_transparency_data:
                im = im.convert("RGBA")
                flat = Image.new("RGB", im.size, "white")
                flat.paste(im, mask=im.getchannel("A"))
                im = flat
            im = im.convert("RGB")
    except (UnidentifiedImageError, OSError) as e:
        sys.exit(f"{photo.path}: cannot be read as a photo ({e})")
    if photo.turn:
        im = im.rotate(-photo.turn, expand=True)
    if photo.crop != (0, 0, 100, 100):
        left, top, right, bottom = photo.crop
        w, h = im.size
        im = im.crop((round(w * left / 100), round(h * top / 100), round(w * right / 100), round(h * bottom / 100)))
    return im


def taken(path: Path) -> str:
    """When a photo was taken, as its camera wrote it, or ""."""
    with Image.open(path) as im:
        exif = im.getexif()
        when = exif.get_ifd(ExifTags.IFD.Exif).get(ExifTags.Base.DateTimeOriginal) or exif.get(
            ExifTags.Base.DateTimeOriginal
        )
    m = re.match(r"(\d{4}):(\d\d):(\d\d) (\d\d:\d\d)", str(when or ""))
    return f" (taken {m[1]}-{m[2]}-{m[3]} {m[4]})" if m else ""


def is_photo(path: Path) -> bool:
    return path.suffix.lower() in PHOTOS


def page_numbers(value: str) -> list[int]:
    """1-3,5 as [1, 2, 3, 5]."""
    out = []
    try:
        for part in value.split(","):
            first, _, last = part.partition("-")
            pages = range(int(first), int(last or first) + 1)
            if not pages or pages[0] < 1:
                raise ValueError
            out += pages
    except ValueError:
        sys.exit(f"--pages {value}: not page numbers and ranges, such as 1-3,5")
    return out


def option(args: list[str], name: str) -> str | None:
    """The value of an option, which is removed from args with it."""
    if name not in args:
        return None
    at = args.index(name)
    if at + 1 == len(args):
        sys.exit(f"{name} needs a value")
    value = args[at + 1]
    del args[at : at + 2]
    return value


def existing(paths: list[str]) -> list[Path]:
    out = [Path(p) for p in paths]
    for path in out:
        if not path.is_file():
            sys.exit(f"{path}: no such file")
    return out


# show


def show(argv: list[str]) -> None:
    pages, dpi = option(argv, "--pages"), option(argv, "--dpi")
    if len(argv) < 2 or argv[0].startswith("-"):
        sys.exit(__doc__)
    if dpi is not None and not (dpi.isdigit() and 20 <= int(dpi) <= 600):
        sys.exit(f"--dpi {dpi}: not a number from 20 to 600")
    out, files = Path(argv[0]), existing(argv[1:])
    if out.exists() and not out.is_dir():
        sys.exit(f"{out}: a file, not a folder to write to")
    out.mkdir(parents=True, exist_ok=True)
    for path in files:
        suffix = path.suffix.lower()
        # Files that differ only in their extension are told apart by it.
        name = path.stem if sum(f.stem == path.stem for f in files) == 1 else f"{path.stem}{suffix.replace('.', '-')}"
        if is_photo(path):
            im = picture(Photo(path))
            im.thumbnail((SHOWN, SHOWN), Image.Resampling.LANCZOS)
            im.save(out / f"{name}.jpg", "JPEG", quality=88)
            print(f"{path}: {out / f'{name}.jpg'}{taken(path)}")
            continue
        source, texts = path, None
        if suffix in office.SUFFIXES:
            source = office.to_pdf(path)
            if suffix in office.READABLE:
                try:
                    texts = office.outline(path, out)
                except Exception as e:  # python-pptx and python-docx raise many kinds for a damaged file
                    sys.exit(f"{path}: cannot be read ({e})")
                (out / f"{name}.txt").write_text(texts, encoding="utf-8", newline="\n")
            if source is None:
                if texts is None:
                    sys.exit(f"{path}: needs LibreOffice, or a PDF of it")
                print(
                    f"{path}: {out / f'{name}.txt'}\n  read without LibreOffice: its pages are not drawn, "
                    "and the text says what it leaves out"
                )
                continue
        elif suffix != ".pdf":
            sys.exit(f"{path}: not a PDF, photo or Office file")
        try:
            draw(path, source, out, name, page_numbers(pages) if pages else None, int(dpi or 150), texts is not None)
        except pdf.Unreadable as e:
            sys.exit(str(e) if str(path) in str(e) else f"{path}: {e}")
    print(
        "These files are only written, not read yet: open each text file, and each image with the tool that shows you images."
    )


def draw(
    path: Path, source: Path | bytes, out: Path, name: str, pages: list[int] | None, dpi: int, has_text: bool
) -> None:
    """Write the images of a PDF's pages and, unless the file has_text already, their text; and say which there are."""
    with pdf.opened(source) as doc:
        texts, images = [], []
        for page in pages or range(1, len(doc) + 1):
            images.append(out / f"{name}-p{page:0{len(str(len(doc)))}d}.jpg")
            pdf.image(doc, page, dpi).save(images[-1], "JPEG", quality=88)
            said = "".join(f"\n[comment on the page: {c}]" for c in pdf.comments(doc, page))
            texts.append((page, (pdf.text(doc, page) + said).strip()))
        print(f"{path}: {len(doc)} pages")
        for image in images:
            print(f"  {image}")
        if has_text:
            print(f"  text: {out / f'{name}.txt'}")
        elif any(text for _, text in texts):
            (out / f"{name}.txt").write_text(
                "\n\n".join(f"[page {n}]\n{t}" for n, t in texts) + "\n", encoding="utf-8", newline="\n"
            )
            print(f"  text: {out / f'{name}.txt'}")
        else:
            print("  no text in the file: read the images")


# match


def looks(path: Path) -> list[pdf.Look]:
    """Every page of a PDF, or a photo, as pages are compared."""
    if is_photo(path):
        return [pdf.Look.of(picture(Photo(path)))]
    with pdf.opened(path) as doc:
        return [pdf.look(doc, p) for p in range(1, len(doc) + 1)]


def matched(page: pdf.Look, filed: list[tuple[str, pdf.Look]]) -> str:
    """What the filed pages, each with its name, hold of a page."""
    for name, other in filed:
        if pdf.same(page, other):
            return f"same as {name}"
    for name, other in filed:
        if pdf.adds_to(other, page):
            return f"part of {name}"
    for name, other in filed:
        if pdf.adds_to(page, other):
            return f"adds to {name}"
    return "new"


def match(argv: list[str]) -> None:
    if len(argv) < 2 or argv[0].startswith("-"):
        sys.exit(__doc__)
    files, folder = existing(argv[:-1]), Path(argv[-1])
    against = [folder] if folder.is_file() else sorted(folder.rglob("*.pdf"))
    filed = []
    for path in against:
        try:
            filed += [
                (f"{path.name if folder.is_file() else path.relative_to(folder).as_posix()} page {n}", page)
                for n, page in enumerate(looks(path), 1)
            ]
        except pdf.Unreadable as e:
            print(f"not compared: {e}")
    for path in files:
        if path.suffix.lower() != ".pdf" and not is_photo(path):
            sys.exit(f"{path}: not a PDF or photo")
        try:
            pages = looks(path)
        except pdf.Unreadable as e:
            sys.exit(str(e))
        print(path)
        for n, page in enumerate(pages, 1):
            print(f"  page {n}: {matched(page, filed)}")


# file


def size(count: int) -> str:
    return f"{count / 1e6:.1f} MB" if count >= 1e6 else f"{count / 1e3:.0f} kB"


def place(dest: Path, data: bytes) -> None:
    """Write data to dest, which must not exist, or leave nothing there."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        with dest.open("xb") as f:
            try:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            except OSError:
                f.close()
                dest.unlink()
                raise
    except FileExistsError:
        sys.exit(f"{dest}: already exists, nothing written")
    except OSError as e:
        sys.exit(f"{dest}: not written ({e})")


def holds_same(dest: Path, data: bytes) -> bool:
    """Whether dest already holds data: the same bytes, or for PDFs the same pages."""
    if dest.read_bytes() == data:
        return True
    if dest.suffix.lower() != ".pdf":
        return False
    try:
        with pdf.opened(dest) as a, pdf.opened(data) as b:
            return len(a) == len(b) and all(
                pdf.same(*(pdf.look(doc, p) for doc in (a, b))) for p in range(1, len(a) + 1)
            )
    except pdf.Unreadable:
        return False


def file(argv: list[str]) -> None:
    pages = option(argv, "--pages")
    if len(argv) < 2 or argv[0].startswith("-"):
        sys.exit(__doc__)
    dest, given = Path(argv[0]), photos(argv[1:])
    paths = existing([str(p.path) for p in given])
    if all(map(is_photo, paths)):
        if pages:
            sys.exit("--pages is for a PDF")
        if dest.suffix.lower() != ".pdf":
            sys.exit(f"{dest}: photos are filed as a .pdf")
        data = pdf.from_photos([picture(p) for p in given])
    else:
        path = paths[0]
        if len(paths) > 1 or given[0] != Photo(path):
            sys.exit("one file at a time, unless all are photos; --turn and --crop are for photos")
        if dest.suffix.lower() != path.suffix.lower():
            sys.exit(f"{dest}: must end in {path.suffix.lower()}, as {path.name} does")
        if path.suffix.lower() == ".pdf":
            try:
                data = pdf.copied(path, page_numbers(pages) if pages else None)
            except pdf.Unreadable as e:
                sys.exit(f"{e}\nnothing written")
        elif pages:
            sys.exit("--pages is for a PDF")
        else:
            data = path.read_bytes()
    if dest.exists():
        if holds_same(dest, data):
            print(f"{dest}: already holds the same, nothing written")
            return
        sys.exit(f"{dest}: already exists with other content, nothing written")
    place(dest, data)
    count = f"{pdf.count(data)} pages, " if dest.suffix.lower() == ".pdf" else ""
    print(f"{dest}: {count}{size(sum(p.stat().st_size for p in paths))} -> {size(len(data))}")


# add


def add(argv: list[str]) -> None:
    pages = option(argv, "--pages")
    if len(argv) < 2 or argv[0].startswith("-"):
        sys.exit(__doc__)
    filed, given = existing(argv[:1])[0], photos(argv[1:])
    paths = existing([str(p.path) for p in given])
    if filed.suffix.lower() != ".pdf":
        sys.exit(f"{filed}: pages are added to a PDF only")
    if pages and [p.suffix.lower() for p in paths] != [".pdf"]:
        sys.exit("--pages is for a single PDF")
    pieces = []
    try:
        for photo in given:
            if is_photo(photo.path):
                pieces.append(pdf.from_photos([picture(photo)]))
            elif photo.path.suffix.lower() == ".pdf" and photo == Photo(photo.path):
                pieces.append(pdf.copied(photo.path, page_numbers(pages) if pages else None))
            else:
                sys.exit(f"{photo.path}: not a PDF or photo; --turn and --crop are for photos")
        data, said = pdf.joined(filed, pieces)
    except pdf.Unreadable as e:
        sys.exit(f"{e}\nnothing written")
    if any(not s.startswith("already") for s in said):
        made = filed.with_name(f".{filed.name}.new")
        made.unlink(missing_ok=True)
        place(made, data)
        try:
            made.replace(filed)
        except OSError as e:  # as on Windows, while another program has the file open
            made.unlink(missing_ok=True)
            sys.exit(f"{filed}: not changed ({e})")
    each = page_numbers(pages) if pages else None
    done = 0
    for path, piece in zip(paths, pieces, strict=True):
        print(path)
        for n in range(pdf.count(piece)):
            print(f"  page {each[n] if each else n + 1}: {said[done]}")
            done += 1
    print(f"{filed}: {pdf.count(data)} pages")
