"""Tests of the materials listing and its doctor check.

Usage: uv run python -m unittest tests.test_materials

A course's Materials/ folder pairs each item of the originals in Originals/ (the
copies whose names differ only in the last extension) that has a PDF copy with its
text version in Transcribed/, made from the PDF and at the item's path with .md for
the extension. materials.py lists each PDF original as converted,
unconverted, stale or unreadable, each other original as a copy of its item's PDF or
as needing a PDF, and each text version as orphaned or with bad front matter; doctor.py fails on orphans, bad
front matter and anything stray in Materials/, and not on work still to do. The
listing never writes anything.
"""

import contextlib
import hashlib
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from compendium import doctor, resolve
from compendium.library import server

TERM = "Terms/03. Fall 2030-31"
CHM = "Chemistry 2 [W]"
BIO = "Cell Biology [M]"
HIS = "Modern History [H]"

DEGREE = """university: Test University
university_short: TU
program: Test Programme
timezone: Europe/Lisbon
"""

CONFIG = """folders:
  course: "{name}< [{section}]>"
"""

TERM_YAML = """name: Fall 2030-31
number: 3
first_class: 2030-09-29
last_class: 2030-12-28
courses:
  - code: CHM1101
    name: Chemistry 2
    group: Chemistry 2
    section: W
    teacher: Test Teacher
    slots:
      - Sun 11:20-12:50 @ A110
  - code: BIO1204
    name: Cell Biology
    section: M
    teacher: Test Teacher
    slots:
      - Sun 09:40-11:10 @ B204
  - code: HIS2103
    name: Modern History
    section: H
    teacher: Test Teacher
    slots:
      - Tue 09:40-11:10 @ B204
changes: []
events: []
exceptions: []
status: {}
"""


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def text_version(source: str, digest: str | None) -> str:
    """A text version's front matter with a body, as the transcription writes it."""
    lines = ["---", f'source: "{source}"'] + ([f"_sha256: {digest}"] if digest else []) + ["---", "", "Text.", ""]
    return "\n".join(lines)


class Data(unittest.TestCase):
    """A compendium folder with one term and three courses, and no materials yet."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.data = self.tmp / "Data"
        self.term = self.data / TERM
        self.write("Degree.yaml", DEGREE)
        self.write(".compendium/config.yaml", CONFIG)
        self.write(f"{TERM}/Term.yaml", TERM_YAML)
        for folder in (CHM, BIO, HIS):
            self.write(f"{TERM}/{folder}/Class Notes/Transcribed/.gitkeep", "")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, rel: str, content: bytes | str) -> Path:
        path = self.data / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path

    def original(self, course: str, rel: str, content: bytes) -> str:
        self.write(f"{TERM}/{course}/Materials/Originals/{rel}", content)
        return sha(content)

    def text(self, course: str, source_rel: str, digest: str | None, rel: str | None = None) -> None:
        """The text version of the original at source_rel (under Originals/), made from it, at
        rel (under Transcribed/) or its item's path."""
        source = f"{course}/Materials/Originals/{source_rel}"
        rel = rel or str(Path(source_rel).with_suffix(".md"))
        self.write(f"{TERM}/{course}/Materials/Transcribed/{rel}", text_version(source, digest))

    def listing(self, *args: str) -> list[str]:
        """The lines `compendium materials` prints for the term, run as a program."""
        out = subprocess.run(
            [sys.executable, "-m", "compendium", "materials", str(self.term), *args],
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.splitlines()

    def snapshot(self) -> dict[str, tuple[int, int]]:
        return {str(p): (p.stat().st_mtime_ns, p.stat().st_size) for p in self.data.rglob("*") if p.is_file()}


class Listing(Data):
    def test_each_state_is_listed_with_its_path(self):
        converted = self.original(CHM, "Unit 1/Lecture 1.pdf", b"one")
        self.text(CHM, "Unit 1/Lecture 1.pdf", converted)
        unconverted = self.original(CHM, "Lecture 2.pdf", b"two")
        self.original(CHM, "Unit 1/Lecture 3.pdf", b"three")
        self.text(CHM, "Unit 1/Lecture 3.pdf", "0" * 64)
        self.original(CHM, "Lecture 4.pdf", b"four")
        self.text(CHM, "Lecture 4.pdf", None)
        self.original(CHM, "Lecture 5.pdf", b"five")
        self.text(CHM, "Wrong.pdf", sha(b"five"), "Lecture 5.md")
        self.text(CHM, "Old/Gone.pdf", "0" * 64)
        self.original(CHM, "Lecture 6.pptx", b"six")
        self.original(CHM, "Lecture 7.pdf", b"seven")
        self.original(CHM, "Lecture 7.pptx", b"seven")
        self.assertEqual(
            self.listing("--course", "CHM1101"),
            [
                f"CHM1101 | Lecture 2.pdf | unconverted | sha256 {unconverted}",
                "CHM1101 | Lecture 4.pdf | stale | sha256 " + sha(b"four"),
                "CHM1101 | Lecture 5.md | bad front matter: source is "
                "'Chemistry 2 [W]/Materials/Originals/Wrong.pdf', expected "
                "'Chemistry 2 [W]/Materials/Originals/Lecture 5.pdf'",
                f"CHM1101 | Lecture 6.pptx | unconverted | sha256 {sha(b'six')}",
                f"CHM1101 | Lecture 7.pdf | unconverted | sha256 {sha(b'seven')}",
                "CHM1101 | Lecture 7.pptx | copy of Lecture 7.pdf",
                "CHM1101 | Old/Gone.md | orphaned",
                "CHM1101 | Unit 1/Lecture 1.pdf | converted",
                f"CHM1101 | Unit 1/Lecture 3.pdf | stale | sha256 {sha(b'three')}",
            ],
        )

    def test_names_with_digits_and_superscripts_are_listed_in_natural_order(self):
        names = ["Lecture 2.pdf", "Lecture 10.pdf", "Lecture 10².pdf"]
        for name in reversed(names):
            self.original(BIO, name, b"x")
        listed = [line for line in self.listing() if "Lecture" in line]
        self.assertEqual([next(n for n in reversed(names) if n in line) for line in listed], names)
        lib = server.Library(self.data, self.tmp / "cache", "http://compendium.localhost:8642")
        term = next(s for s in lib.addresses.terms)
        status, _, page = lib.route(term.course_href(BIO), "")
        self.assertEqual(status, 200)
        at = [page.decode().index(f">{Path(n).stem}<") for n in names]
        self.assertEqual(at, sorted(at))

    def test_a_text_version_with_no_source_or_front_matter_is_bad_and_its_item_is_left_out(self):
        self.original(CHM, "a.pdf", b"a")
        self.write(f"{TERM}/{CHM}/Materials/Transcribed/a.md", "")
        self.original(CHM, "b.pdf", b"b")
        self.write(f"{TERM}/{CHM}/Materials/Transcribed/b.md", "Just text, no front matter.\n")
        self.original(CHM, "c.pdf", b"c")
        self.write(f"{TERM}/{CHM}/Materials/Transcribed/c.md", "---\nsource: [unclosed\n---\n")
        self.original(CHM, "d.pdf", b"d")
        self.write(f"{TERM}/{CHM}/Materials/Transcribed/d.md", "---\n_sha256: abc\n---\n")
        self.assertEqual(
            self.listing("--course", "CHM1101"),
            [
                "CHM1101 | a.md | bad front matter: no front matter between --- lines",
                "CHM1101 | b.md | bad front matter: no front matter between --- lines",
                "CHM1101 | c.md | bad front matter: front matter is not valid YAML: line 3: expected ',' or ']', "
                "but got '<stream end>' (while parsing a flow sequence that starts on line 2)",
                "CHM1101 | d.md | bad front matter: no source",
            ],
        )

    def test_a_symlink_counts_as_a_file_and_a_broken_one_is_unreadable(self):
        target = self.write("Other/real.pdf", b"linked")
        originals = self.data / TERM / CHM / "Materials" / "Originals"
        originals.mkdir(parents=True)
        (originals / "link.pdf").symlink_to(target)
        (originals / "broken.pdf").symlink_to(self.tmp / "nowhere.pdf")
        self.assertEqual(
            self.listing("--course", "CHM1101"),
            [
                "CHM1101 | broken.pdf | unreadable",
                f"CHM1101 | link.pdf | unconverted | sha256 {sha(b'linked')}",
            ],
        )

    def test_a_skipped_course_gives_one_line_and_its_text_versions_are_not_orphans(self):
        self.write(f"{TERM}/{BIO}/Materials/Transcribed/Unit 1/Lecture 1.md", text_version("x", None))
        self.assertEqual(self.listing("--course", "BIO1204"), ["BIO1204 | originals not present here; skipped"])

    def test_the_listing_writes_nothing(self):
        self.original(CHM, "Lecture 1.pdf", b"one")
        self.text(CHM, "Lecture 1.pdf", None)
        self.text(CHM, "Gone.pdf", None)
        before = self.snapshot()
        self.listing()
        self.assertEqual(self.snapshot(), before)


class Copies(Data):
    """Originals whose names differ only in the last extension are copies of one item. Its text
    version is made from the PDF, else from the Office file or photo."""

    def test_an_item_without_a_pdf_is_converted_from_its_office_file(self):
        self.original(CHM, "Mid/Lecture 1.pptx", b"pptx")
        self.original(CHM, "Mid/Lecture 1.docx", b"docx")
        self.text(CHM, "Mid/Lecture 1.pptx", sha(b"pptx"))
        self.assertEqual(
            self.listing("--course", "CHM1101"),
            [
                "CHM1101 | Mid/Lecture 1.docx | copy of Lecture 1.pptx",
                "CHM1101 | Mid/Lecture 1.pptx | converted",
            ],
        )

    def test_captions_and_recordings_are_items_of_their_own(self):
        self.original(CHM, "Lecture 4.pdf", b"slides")
        self.original(CHM, "Lecture 4.vtt", b"captions")
        self.original(CHM, "Lecture 5.mp4", b"video")
        self.assertEqual(
            self.listing("--course", "CHM1101"),
            [
                f"CHM1101 | Lecture 4.pdf | unconverted | sha256 {sha(b'slides')}",
                "CHM1101 | Lecture 4.vtt | text already: read it as it is",
                "CHM1101 | Lecture 5.mp4 | cannot be converted",
            ],
        )

    def test_only_what_changed(self):
        self.original(CHM, "Lecture 1.pdf", b"new")
        self.text(CHM, "Lecture 1.pdf", sha(b"old"))
        self.original(CHM, "Lecture 2.pdf", b"two")
        self.assertEqual(
            self.listing("--course", "CHM1101", "--stale"), [f"CHM1101 | Lecture 1.pdf | stale | sha256 {sha(b'new')}"]
        )

    def test_a_text_version_made_from_another_copy_is_bad_front_matter(self):
        self.original(CHM, "Mid/Lecture 1.pdf", b"pdf")
        pptx = self.original(CHM, "Mid/Lecture 1.pptx", b"pptx")
        self.text(CHM, "Mid/Lecture 1.pptx", pptx)
        self.assertEqual(
            self.listing("--course", "CHM1101"),
            [
                "CHM1101 | Mid/Lecture 1.md | bad front matter: source is "
                "'Chemistry 2 [W]/Materials/Originals/Mid/Lecture 1.pptx', expected "
                "'Chemistry 2 [W]/Materials/Originals/Mid/Lecture 1.pdf'",
                "CHM1101 | Mid/Lecture 1.pptx | copy of Lecture 1.pdf",
            ],
        )

    def test_the_same_stem_in_different_folders_is_not_grouped(self):
        pdf = self.original(CHM, "Mid/Lecture 1.pdf", b"pdf")
        final = self.original(CHM, "Final/Lecture 1.pdf", b"final")
        self.text(CHM, "Mid/Lecture 1.pdf", pdf)
        self.assertEqual(
            self.listing("--course", "CHM1101"),
            [
                f"CHM1101 | Final/Lecture 1.pdf | unconverted | sha256 {final}",
                "CHM1101 | Mid/Lecture 1.pdf | converted",
            ],
        )


class Doctor(Data):
    def check(self) -> tuple[bool, str]:
        """Run doctor's materials check on the term, returning whether it failed and what it printed."""
        doctor.failed = False
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            doctor.check_materials([resolve.load(self.term)])
        return doctor.failed, out.getvalue()

    def test_work_still_to_do_is_not_a_fault(self):
        self.original(CHM, "Lecture 1.pdf", b"one")
        self.original(CHM, "Lecture 2.pdf", b"two")
        self.text(CHM, "Lecture 2.pdf", "0" * 64)
        self.write(f"{TERM}/{BIO}/Materials/Transcribed/Lecture 1.md", text_version("x", None))
        failed, out = self.check()
        self.assertFalse(failed)
        self.assertEqual(out.count("\n"), 1)
        self.assertIn("ok", out)
        self.assertIn("course materials: text versions match their originals", out)

    def test_an_orphan_fails_with_the_fix_hint(self):
        self.original(CHM, "Lecture 1.pdf", b"one")
        self.write(f"{TERM}/{CHM}/Materials/Transcribed/Gone.md", text_version("x", None))
        failed, out = self.check()
        self.assertTrue(failed)
        self.assertIn("FAIL", out)
        self.assertIn("Materials/Transcribed/Gone.md: orphaned", out)
        self.assertIn("fix: fix each item as materials.md says", out)

    def test_a_stray_entry_in_materials_fails(self):
        self.write(f"{TERM}/{CHM}/Materials/notes.txt", "stray")
        failed, out = self.check()
        self.assertTrue(failed)
        self.assertIn("Materials/notes.txt: not Originals/ or Transcribed/", out)
