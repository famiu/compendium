"""Tests of showing, comparing and filing the files a student hands over.

Usage: uv run python -m unittest tests.test_source

Filing keeps every page and never overwrites; matching finds the pages that are already
filed; showing works for PDFs, photos and Office files.
"""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import docx
import pptx
from PIL import Image, ImageDraw
from pptx.util import Inches

from compendium import cli, office, pdf, source


def sheet(lines: int, seed: int = 0, size: tuple[int, int] = (1654, 2339)) -> Image.Image:
    """A page of handwriting: lines of strokes on slightly grey paper."""
    im = Image.new("RGB", size, (244, 243, 238))
    draw = ImageDraw.Draw(im)
    for line in range(lines):
        y = 200 + line * 90
        for word in range(9):
            x = 150 + word * 150
            draw.line(
                [(x, y), (x + 30, y - 20 - (seed + word * 7 + line) % 25), (x + 60, y), (x + 90, y - 15)],
                fill=(25, 30, 90),
                width=5,
            )
    return im


def scan(*pages: Image.Image) -> bytes:
    """A PDF of page images at 300 pixels per inch, as a scanner app writes it."""
    doc = pdf.pdfium.PdfDocument.new()
    for im in pages:
        width, height = im.width * 72 / 300 * 1.2, im.height * 72 / 300 * 1.2
        page = doc.new_page(width, height)
        obj = pdf.pdfium.PdfImage.new(doc)
        obj.load_jpeg(pdf.jpeg(im, 95), inline=True)
        obj.set_matrix(pdf.pdfium.PdfMatrix().scale(width, height))
        page.insert_obj(obj)
        page.gen_content()
    return pdf.saved(doc)


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def run_command(self, *args) -> str:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            cli.main(["source", *map(str, args)])
        return out.getvalue()

    def refused(self, *args) -> str:
        with self.assertRaises(SystemExit) as e:
            self.run_command(*args)
        return str(e.exception)

    def write(self, name: str, data: bytes) -> Path:
        (self.dir / name).write_bytes(data)
        return self.dir / name


class Photos(Case):
    def setUp(self):
        super().setUp()
        self.photo = self.dir / "a.png"
        im = Image.new("RGB", (200, 100), "white")
        im.paste("red", (0, 0, 100, 100))  # the left half
        im.save(self.photo)

    def page(self, *options: str) -> Image.Image:
        (photo,) = source.photos([*options, str(self.photo)])
        return source.picture(photo)

    def test_turning_is_clockwise(self):
        im = self.page("--turn", "90")
        self.assertEqual(im.size, (100, 200))
        self.assertLess(im.getpixel((50, 30))[1], 50)  # the left side is now the top
        self.assertGreater(im.getpixel((50, 170))[1], 200)

    def test_cropping_is_in_percent_of_the_turned_photo(self):
        self.assertEqual(self.page("--crop", "10,0,95,80").size, (170, 80))
        im = self.page("--turn", "90", "--crop", "0,60,100,100")
        self.assertEqual(im.size, (100, 80))
        self.assertGreater(im.getpixel((50, 40))[1], 200)

    def test_a_photo_turned_by_its_camera_is_turned_from_upright(self):
        exif = Image.Exif()
        exif[0x0112] = 6  # shown turned clockwise by 90 degrees
        self.photo = self.dir / "b.jpg"
        Image.open(self.dir / "a.png").save(self.photo, exif=exif)
        self.assertEqual(self.page().size, (100, 200))
        self.assertEqual(self.page("--turn", "90").size, (200, 100))

    def test_options_apply_to_the_next_photo_alone(self):
        self.assertEqual([p.turn for p in source.photos(["a.jpg", "--turn", "90", "b.jpg", "c.jpg"])], [0, 90, 0])

    def test_wrong_options_write_nothing(self):
        out = self.dir / "out.pdf"
        for options in (["--turn", "45"], ["--crop", "0,0,100"], ["--crop", "50,0,40,100"], ["--crop", "a,b,c,d"]):
            with self.subTest(options=options):
                self.refused("file", out, *options, self.photo)
        self.refused("file", out, self.photo, "--turn", "90")
        self.assertFalse(out.exists())

    def test_photos_become_pages_in_order(self):
        for number in (1, 2):
            sheet(20, number, (3024, 4032)).save(self.dir / f"{number}.jpg")
        self.write("2.jpg", (self.dir / "2.jpg").read_bytes())
        out = self.dir / "new" / "out.pdf"
        self.run_command("file", out, self.dir / "2.jpg", self.photo, self.dir / "1.jpg")
        self.assertEqual(pdf.count(out), 3)
        found = self.run_command("match", self.dir / "1.jpg", self.dir / "2.jpg", out.parent)
        self.assertIn("page 1: same as out.pdf page 3", found)
        self.assertIn("page 1: same as out.pdf page 1", found)

    def test_a_heic_photo(self):
        from pillow_heif import from_pillow

        from_pillow(sheet(5, size=(800, 1000))).save(self.dir / "h.heic")
        self.run_command("show", self.dir / "out", self.dir / "h.heic")
        self.assertEqual(Image.open(self.dir / "out/h.jpg").size, (800, 1000))


class Filing(Case):
    def test_a_scan_is_shrunk_and_keeps_its_pages(self):
        raw = self.write("raw.pdf", scan(sheet(20), sheet(12, 3)))
        out = self.dir / "2030-03-05.pdf"
        self.run_command("file", out, raw)
        self.assertLess(out.stat().st_size, raw.stat().st_size * 0.7)
        self.assertEqual(pdf.count(out), 2)
        found = self.run_command("match", raw, out)
        self.assertIn("page 1: same as 2030-03-05.pdf page 1", found)
        self.assertIn("page 2: same as 2030-03-05.pdf page 2", found)
        self.assertTrue(raw.exists())

    def test_pages_of_a_scan(self):
        raw = self.write("raw.pdf", scan(sheet(20), sheet(12, 3), sheet(16, 9)))
        self.run_command("file", self.dir / "part.pdf", raw, "--pages", "2-3")
        found = self.run_command("match", raw, self.dir / "part.pdf")
        self.assertIn("page 1: new", found)
        self.assertIn("page 2: same as part.pdf page 1", found)
        self.assertIn("page 3: same as part.pdf page 2", found)
        self.assertIn("no page 4", self.refused("file", self.dir / "other.pdf", raw, "--pages", "3-4"))
        self.assertFalse((self.dir / "other.pdf").exists())

    def test_nothing_is_overwritten(self):
        first, second = self.write("a.pdf", scan(sheet(20))), self.write("b.pdf", scan(sheet(19)))
        out = self.dir / "out.pdf"
        self.run_command("file", out, first)
        filed = out.read_bytes()
        self.assertIn("already holds the same", self.run_command("file", out, first))
        self.assertIn("other content", self.refused("file", out, second))
        self.assertEqual(out.read_bytes(), filed)

    def test_other_files_are_copied_as_they_are(self):
        notes = self.write("notes.md", "# Limits\r\n\r\nε–δ\r\n".encode())
        self.run_command("file", self.dir / "Originals/2030-03-05.md", notes)
        self.assertEqual((self.dir / "Originals/2030-03-05.md").read_bytes(), notes.read_bytes())
        self.assertIn("must end in .md", self.refused("file", self.dir / "x.pdf", notes))

    def test_a_file_that_is_not_a_pdf(self):
        bad = self.write("bad.pdf", b"not a PDF")
        self.assertIn("damaged or not a PDF", self.refused("file", self.dir / "out.pdf", bad))
        self.assertFalse((self.dir / "out.pdf").exists())


class Adding(Case):
    def test_pages_are_added_and_none_is_lost(self):
        filed = self.write("filed.pdf", scan(sheet(8), sheet(5, 3)))
        later = self.write("later.pdf", scan(sheet(8), sheet(9, 3), sheet(6, 11), sheet(2)))
        said = self.run_command("add", filed, later)
        for line in (
            "page 1: already on page 1",
            "page 2: in place of page 2",
            "page 3: added as page 3",
            "page 4: already on page 1",
            "3 pages",
        ):
            self.assertIn(line, said)
        found = self.run_command("match", later, filed)
        self.assertEqual([found.count(x) for x in ("same as", "part of")], [3, 1])
        after = filed.read_bytes()
        self.assertNotIn("added", self.run_command("add", filed, later))
        self.assertEqual(filed.read_bytes(), after)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["filed.pdf", "later.pdf"])

    def test_a_page_without_part_of_the_writing_is_added_beside_it(self):
        filed = self.write("filed.pdf", scan(sheet(8)))
        im = sheet(12)
        ImageDraw.Draw(im).rectangle((140, 160, 260, 210), fill=(244, 243, 238))  # the first word is gone
        self.assertIn("added as page 2", self.run_command("add", filed, self.write("later.pdf", scan(im))))

    def test_a_decimal_point_is_a_change(self):
        im = sheet(6)
        filed = self.write("filed.pdf", scan(im))
        corrected = im.copy()
        ImageDraw.Draw(corrected).ellipse((445, 200, 451, 206), fill=(25, 30, 90))  # 1.7 points across
        self.run_command("add", filed, self.write("later.pdf", scan(corrected)))
        longer = sheet(9)
        self.assertIn("page 1: added as page 2", self.run_command("add", filed, self.write("again.pdf", scan(longer))))

    def test_comments_are_part_of_a_page(self):
        def commented(name: str, *said: str) -> Path:
            doc = pdf.pdfium.PdfDocument(scan(sheet(3)))
            for n, text in enumerate(said):
                note = pdf.raw.FPDFPage_CreateAnnot(doc[0], pdf.raw.FPDF_ANNOT_TEXT)
                pdf.raw.FPDFAnnot_SetRect(note, pdf.raw.FS_RECTF(20, 60 + n * 30, 40, 40 + n * 30))
                data = pdf.ctypes.create_string_buffer((text + "\0").encode("utf-16-le"))
                pdf.raw.FPDFAnnot_SetStringValue(
                    note, b"Contents", pdf.ctypes.cast(data, pdf.ctypes.POINTER(pdf.raw.FPDF_WCHAR))
                )
                pdf.raw.FPDFPage_CloseAnnot(note)
            return self.write(name, pdf.saved(doc))

        filed, first = self.dir / "filed.pdf", commented("first.pdf", "n is even – café")
        self.run_command("file", filed, first)
        self.run_command("show", self.dir / "out", filed)
        self.assertIn(
            "[comment on the page: n is even – café]", (self.dir / "out/filed.txt").read_text(encoding="utf-8")
        )
        self.assertIn("same as", self.run_command("match", first, filed))
        self.assertIn("page 1: new", self.run_command("match", commented("b.pdf", "n is odd"), filed))
        self.assertIn("page 1: added as page 2", self.run_command("add", filed, self.dir / "b.pdf"))

    def test_a_picture_over_the_writing_holds_none_of_it(self):
        filed = self.write("filed.pdf", scan(sheet(1)))
        im = Image.new("RGB", (1654, 2339), (244, 243, 238))
        im.paste((25, 30, 90), (100, 100, 1554, 900))
        dark = Image.new("RGB", (1654, 2339), (20, 20, 20))
        said = self.run_command("add", filed, self.write("later.pdf", scan(im, dark)))
        self.assertIn("page 1: added as page 2", said)
        self.assertIn("page 2: added as page 3", said)

    def test_photos_and_pages(self):
        filed = self.write("filed.pdf", scan(sheet(8)))
        photo = self.dir / "more.jpg"
        sheet(4, 9).save(photo, quality=92)
        self.assertIn("added as page 2", self.run_command("add", filed, photo))
        self.assertIn(
            "page 3: added as page 3",
            self.run_command("add", filed, self.write("b.pdf", scan(sheet(1), sheet(1), sheet(7, 20))), "--pages", "3"),
        )
        self.assertIn("added to a PDF only", self.refused("add", photo, filed))


class Matching(Case):
    def test_a_page_with_more_written_on_it(self):
        self.write("old.pdf", scan(sheet(8)))
        found = self.run_command("match", self.write("new.pdf", scan(sheet(14), sheet(8, 5))), self.dir / "old.pdf")
        self.assertIn("page 1: adds to old.pdf page 1", found)
        self.assertIn("page 2: new", found)
        found = self.run_command("match", self.dir / "old.pdf", self.dir / "new.pdf")
        self.assertIn("page 1: part of new.pdf page 1", found)

    def test_grid_paper(self):
        def page(*words: tuple[int, int]) -> Image.Image:
            im = Image.new("RGB", (1654, 2339), "white")
            draw = ImageDraw.Draw(im)
            for at in range(0, 2400, 45):
                draw.line([(at, 0), (at, 2339)], fill=(170, 180, 200), width=3)
                draw.line([(0, at), (1654, at)], fill=(170, 180, 200), width=3)
            for x, y in words:
                draw.line([(x, y), (x + 30, y - 25), (x + 60, y), (x + 90, y - 20)], fill=(20, 20, 60), width=6)
            return im

        self.write("old.pdf", scan(page((200, 300))))
        self.write("new.pdf", scan(page((200, 300), (400, 300)), page((900, 700))))
        found = self.run_command("match", self.dir / "new.pdf", self.dir / "old.pdf")
        self.assertIn("page 1: adds to old.pdf page 1", found)
        self.assertIn("page 2: new", found)

    def test_one_added_word_is_not_the_same_page(self):
        im = sheet(8)
        self.write("old.pdf", scan(im))
        more = im.copy()
        ImageDraw.Draw(more).line([(900, 1800), (930, 1780), (950, 1800)], fill=(25, 30, 90), width=5)
        found = self.run_command("match", self.write("new.pdf", scan(more)), self.dir / "old.pdf")
        self.assertIn("page 1: adds to old.pdf page 1", found)


class Showing(Case):
    def test_when_a_photo_was_taken(self):
        exif = Image.Exif()
        exif.get_ifd(0x8769)[0x9003] = "2030:03:05 10:20:30"
        sheet(2).save(self.dir / "a.jpg", exif=exif)
        sheet(2).save(self.dir / "b.jpg")
        sheet(2).save(self.dir / "c.heic", exif=exif)
        said = self.run_command(
            "show", self.dir / "out", self.dir / "a.jpg", self.dir / "b.jpg", self.dir / "c.heic"
        ).splitlines()
        self.assertEqual([line.endswith("(taken 2030-03-05 10:20)") for line in said[:-1]], [True, False, True])
        self.assertIn("not read yet", said[-1])

    def test_a_pdf(self):
        raw = self.write("raw.pdf", scan(*[sheet(3, n) for n in range(3)]))
        said = self.run_command("show", self.dir / "out", raw, "--pages", "1,3", "--dpi", "50")
        self.assertEqual(sorted(p.name for p in (self.dir / "out").iterdir()), ["raw-p1.jpg", "raw-p3.jpg"])
        self.assertIn("no text in the file", said)

    def deck(self) -> Path:
        deck = pptx.Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[1])
        slide.shapes.title.text = "Heat engines"
        slide.placeholders[1].text = "Efficiency is work out over heat in"
        slide.shapes.add_picture(self.photo(), Inches(1), Inches(4))
        slide.shapes.add_shape(1, Inches(5), Inches(5), Inches(1), Inches(1))
        slide.notes_slide.notes_text_frame.text = "Ask about friction"
        deck.save(str(self.dir / "deck.pptx"))
        return self.dir / "deck.pptx"

    def photo(self) -> str:
        Image.new("RGB", (60, 40), "red").save(self.dir / "red.png")
        return str(self.dir / "red.png")

    def test_a_presentation_without_libreoffice(self):
        with mock.patch.object(office, "libreoffice", return_value=None):
            said = self.run_command("show", self.dir / "out", self.deck())
        text = (self.dir / "out/deck.txt").read_text(encoding="utf-8")
        for part in (
            "## Slide 1: Heat engines",
            "- Efficiency is work out over heat in",
            "*Picture: ",
            "Not shown: 1 drawn shapes",
            "Speaker notes: Ask about friction",
        ):
            self.assertIn(part, text)
        self.assertEqual(len(list((self.dir / "out").glob("*.png"))), 1)
        self.assertIn("without LibreOffice", said)

    def test_a_word_file_without_libreoffice(self):
        doc = docx.Document()
        doc.add_heading("Limits", 1)
        doc.add_paragraph("A limit is a value approached.")
        table = doc.add_table(1, 2)
        table.cell(0, 0).text, table.cell(0, 1).text = "x", "f(x)"
        doc.add_picture(self.photo())
        doc.save(str(self.dir / "notes.docx"))
        with mock.patch.object(office, "libreoffice", return_value=None):
            self.run_command("show", self.dir / "out", self.dir / "notes.docx")
        text = (self.dir / "out/notes.txt").read_text(encoding="utf-8")
        for part in ("## Limits", "A limit is a value approached.", "| x | f(x) |", "*Picture: "):
            self.assertIn(part, text)

    @unittest.skipUnless(office.libreoffice(), "needs LibreOffice")
    def test_a_presentation_with_libreoffice(self):
        self.run_command("show", self.dir / "out", self.deck())
        self.assertTrue((self.dir / "out/deck-p1.jpg").exists())
        self.assertIn("Heat engines", (self.dir / "out/deck.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
