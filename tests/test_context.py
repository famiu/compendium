"""What agents are told a course holds, and given with a question."""

import tempfile
import unittest
from pathlib import Path

from compendium import context, document

LONG = (
    "# Guide\n\n"
    + "words " * 6000
    + "\n\n## 1. Queue\n\n```\n## not a heading\n```\n\n### Recap\n\nfirst\n\n## 2. Heap\n\n### Recap\n\nsecond\n\n## 3. Graph\n\nthird\n"
)


class Context(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name).resolve()
        self.course = self.data / "Terms/01. Spring/Biology"
        self.course.mkdir(parents=True)
        for name, text in {
            "AGENTS.md": "Be kind.",
            "Terms/01. Spring/Biology/Course.md": "Units matter.",
            "Terms/01. Spring/Biology/Guide.md": LONG,
            "Terms/01. Spring/Biology/Short.md": "## Cells\n\nAll of it.",
        }.items():
            (self.data / name).write_text(text, encoding="utf-8")

    def given(self, name, heading="", new=True, own=False, checking=False, had=None):
        about = [{"path": f"Terms/01. Spring/Biology/{name}", "selection": "", "heading": heading}]
        text, digests = context.given(self.data, about, new, own, checking, had or {})
        if had is not None:
            had |= digests
        return text

    def test_a_course_lists_its_files_with_their_topics(self):
        out = context.course(self.data, self.course)
        self.assertIn("Units matter.", out)
        self.assertIn("Terms/01. Spring/Biology/Guide.md: Guide; 1. Queue; 2. Heap; 3. Graph\n", out)

    def test_a_long_page_comes_as_its_outline_and_the_section_asked_about(self):
        out = self.given("Guide.md", "recap-2")
        self.assertIn("## 2. Heap", out)
        self.assertIn("second", out)
        self.assertNotIn("first", out)
        self.assertNotIn("third", out)
        whole = self.given("Guide.md", "heap")
        self.assertIn("second", whole)
        self.assertNotIn("third", whole)
        self.assertNotIn("<section", self.given("Guide.md", "gone"))
        self.assertNotIn(
            "<section",
            context.given(
                self.data, [{"path": "Terms/01. Spring/Biology/Guide.md", "selection": "Heap"}], True, False, False, {}
            )[0],
        )

    def test_the_section_asked_about_is_found_however_its_heading_is_written(self):
        heads = [
            "## A. Arrays",
            "## B. The $x^2$ law",
            "### Arrays",
            "## 2024 paper",
            "## 2025 paper",
            "## 1. Recap",
            "## 2. Recap",
            "### Using `map` **well**",
        ]
        text = (
            "---\ntitle: T\n---\n\n"
            + "\n\n".join(f"{h}\n\nbody {n}." for n, h in enumerate(heads))
            + "\n\n## End\n\n"
            + "words " * 6000
        )
        (self.course / "Long.md").write_text(text, encoding="utf-8")
        found = document.render_text(text)["outline"]
        self.assertEqual(len(found), len(heads) + 1)
        for n, (head, on_page) in enumerate(zip(heads, found, strict=False)):
            with self.subTest(head=head):
                section = self.given("Long.md", on_page["id"]).split("<section")[1]
                self.assertIn(f"\n{head}\n\nbody {n}.", section)

    def test_problems_come_with_their_number_title_and_id(self):
        text = '## A\n\n<problem id="sum" title="Sum" marks="2">\nAdd.\n\n```\n<problem id="code">\n```\n</problem>\n\nShared.\n\n<problem source="Sheet #3" id="why">\nSay why.\n</problem>\n'
        path = self.course / "Set.md"
        path.write_text(text, encoding="utf-8")
        self.assertIn(
            "\n3: Problem 1: Sum (marks 2)\n13: Problem 2: #why (source Sheet #3)\n</problems>", self.given("Set.md")
        )
        path.write_text(text + "\n" + "words " * 6000, encoding="utf-8")
        out = context.given(
            self.data,
            [
                {
                    "path": "Terms/01. Spring/Biology/Set.md",
                    "selection": "A › Problem 2",
                    "problem": {"number": 2, "id": "why"},
                }
            ],
            True,
            False,
            False,
            {},
        )[0]
        self.assertIn("13: ### Problem 2: #why (source Sheet #3)\n</outline>", out)
        self.assertTrue(
            out.split('lines="13-15">\n')[1].startswith(
                '<problem source="Sheet #3" id="why">\nSay why.\n</problem>\n</section>'
            ),
            out,
        )

    def test_what_comes_depends_on_the_question(self):
        self.assertIn("All of it.", self.given("Short.md"))
        self.assertIn("Be kind.", self.given("Short.md"))
        self.assertNotIn("Be kind.", self.given("Short.md", own=True))
        self.assertNotIn("Be kind.", self.given("Short.md", new=False))
        self.assertNotIn("Units matter.", self.given("Short.md"))
        self.assertIn("Units matter.", self.given("Short.md", checking=True))
        self.assertEqual(context.given(self.data, [], False, False, False, {}), ("", {}))

    def test_a_file_that_the_question_is_about_comes_once(self):
        self.assertEqual(self.given("Course.md", checking=True).count("Units matter."), 1)
        about = [{"path": "AGENTS.md", "selection": ""}]
        self.assertEqual(context.given(self.data, about, True, False, False, {})[0].count("Be kind."), 1)

    def test_a_page_comes_again_only_once_it_has_changed(self):
        had, short = {}, self.course / "Short.md"
        self.assertIn("All of it.", self.given("Short.md", had=had))
        self.assertEqual(self.given("Short.md", "cells", new=False, had=had), "")
        for text in ("Other.", "All of it."):  # what it was at first, too
            short.write_text(text, encoding="utf-8")
            self.assertIn(text, self.given("Short.md", new=False, had=had))
            self.assertEqual(self.given("Short.md", new=False, had=had), "")
        self.assertIn("All of it.", self.given("Short.md", had={}))

    def test_a_long_page_comes_with_each_section_once(self):
        had = {}
        self.assertIn("<outline", self.given("Guide.md", "recap-2", had=had))
        other = self.given("Guide.md", "graph", new=False, had=had)
        self.assertIn("third", other)
        self.assertNotIn("<outline", other)
        self.assertEqual(self.given("Guide.md", "recap-2", new=False, had=had), "")
        (self.course / "Guide.md").write_text(LONG + "\n## 4. Tree\n", encoding="utf-8")
        changed = self.given("Guide.md", "recap-2", new=False, had=had)
        self.assertIn("4. Tree", changed)
        self.assertNotIn("<section", changed)


if __name__ == "__main__":
    unittest.main()
