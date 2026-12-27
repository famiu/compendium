"""Tests of How you study: the list in AGENTS.md, its page, and what an agent makes of what the student says."""

import json
import re
from html import unescape
from unittest import mock

from compendium import agents, edits, habits
from compendium.library import study_page
from tests.test_forms import Forms

LINES = ["Explain with worked examples.", "Use a diagram where it helps."]
BEFORE = "# Mine\n\nUse the skill.\n\n"
SECTION = "## How I study\n\n- Explain with worked examples.\n- Use a diagram where it helps.\n"
AFTER = "\n## Sources\n\n- The course page.\n"


class Section(Forms):
    """What changed() does to the text of the file."""

    def same(self, text, lines, want):
        for a, b in ((text, want), (text.replace("\n", "\r\n"), want.replace("\n", "\r\n"))):
            self.assertEqual(habits.changed(a, lines), b)

    def items(self, text):
        return [i.text for i in habits.section(text).items]

    def test_only_the_changed_lines_are_written(self):
        text = BEFORE + SECTION + AFTER
        self.same(text, LINES, text)
        self.same(
            text,
            ["Explain with worked examples.", "No diagrams."],
            text.replace("Use a diagram where it helps.", "No diagrams."),
        )
        self.same(text, LINES[1:], text.replace("- Explain with worked examples.\n", ""))
        self.same(
            text,
            ["First.", *LINES, "Last."],
            text.replace("- Explain", "- First.\n- Explain").replace("helps.\n", "helps.\n- Last.\n"),
        )
        self.same(text, [LINES[1], LINES[0]], BEFORE + f"## How I study\n\n- {LINES[1]}\n- {LINES[0]}\n" + AFTER)

    def test_the_section_is_made(self):
        self.assertEqual(habits.changed("", LINES), SECTION)
        self.same("Use the skill.\n", LINES, "Use the skill.\n\n" + SECTION)
        self.same("a\nb", LINES, "a\nb\n\n" + SECTION)
        self.same(BEFORE, LINES, BEFORE + SECTION)
        self.same(BEFORE + "## How I study\n## Sources\n", LINES, BEFORE + SECTION + "\n## Sources\n")
        self.same(BEFORE, [], BEFORE)
        self.same("## How I study\n", [], "## How I study\n")

    def test_an_empty_list_leaves_what_else_is_there(self):
        self.same(BEFORE + SECTION + AFTER, [], BEFORE + AFTER[1:])
        self.same(BEFORE + SECTION, [], BEFORE)
        said = "## How I study\n\nIn the evening.\n\n- One.\n\nAnd at weekends.\n"
        self.same(said, [], said.replace("- One.\n", ""))
        self.same(said.replace("- One.\n", ""), ["Two."], said.replace("- One.\n", "") + "\n- Two.\n")

    def test_lists_as_people_write_them(self):
        text = (
            "## how i study ##\n* A line that\n  goes on.\n* Second.\n\n  More of the second.\n\nText.\n\n### Exams\n1. Third.\n   + Beneath it.\n\n"
            "```\n## Sources\n- code\n```\n<!--\n- gone\n-->\n- - -\n# Next\n- other\n"
        )
        self.assertEqual(self.items(text), ["A line that goes on.", "Second.", "Third.", "Beneath it."])
        self.same(
            text,
            ["A line that goes on.", "Second.", "New.", "Third.", "Beneath it."],
            text.replace("of the second.\n", "of the second.\n* New.\n"),
        )
        self.same(
            text,
            ["A line that goes on.", "Second.", "Third.", "Beneath it.", "Fourth."],
            text.replace("Beneath it.\n", "Beneath it.\n2. Fourth.\n"),
        )
        self.same(
            text, ["Changed.", "Second.", "Third.", "Beneath it."], text.replace("A line that\n  goes on.", "Changed.")
        )
        self.same(
            text,
            ["Second."],
            text.replace("* A line that\n  goes on.\n", "").replace("1. Third.\n   + Beneath it.\n", ""),
        )

    def test_where_it_ends_and_begins(self):
        self.assertEqual(self.items("```\n## How I study\n- a\n```\n## How I study\n- b\nOther\n===\n- c\n"), ["b"])
        self.assertEqual(self.items("\ufeff## How I study\n- b"), ["b"])
        self.assertIsNone(habits.section("# How I study\n- a\n### How I study\n- a\n## How I study well\n- a\n"))
        self.same("## How I study\n- a", ["a", "b"], "## How I study\n- a\n- b")

    def test_what_would_not_read_back_is_refused(self):
        for text, lines in ((BEFORE + "```\n", LINES), (BEFORE, ["---"])):
            with self.assertRaises(edits.Unchanged):
                habits.changed(text, lines)


class Page(Forms):
    def setUp(self):
        super().setUp()
        self.file = self.data / "AGENTS.md"
        self.file.write_bytes((BEFORE + SECTION + AFTER).encode())

    def shown(self, setup=False):
        page = study_page.form(self.lib, True) if setup else self.get("/settings/study")[1]
        return json.loads(unescape(re.search(r'data-study="(.*?)"', page)[1])), page

    def test_the_page_and_its_row(self):
        self.agents["claude"] = ""
        data, page = self.shown()
        self.assertEqual((data["lines"], data["list"], data["agent"]), (LINES, True, True))
        self.assertIn('<p class="lead">Your agents follow this list.</p>', page)
        self.assertTrue(self.shown(setup=True)[0]["list"])
        self.assertIn("<b>How you study</b><small>2 lines</small>", self.get("/settings")[1])
        self.file.write_text("## How I study\n- <b>One & only\n", encoding="utf-8")
        self.assertEqual(self.shown()[0]["lines"], ["<b>One & only"])
        self.assertIn("<small>1 line</small>", self.get("/settings")[1])
        self.file.unlink()
        self.assertFalse(self.shown()[0]["list"])
        self.assertIn('<p class="lead">Say what helps you learn', self.shown()[1])
        self.assertIn("<b>How you study</b><small>Not set up</small>", self.get("/settings")[1])

    def test_without_an_agent_it_is_a_list_to_fill_in(self):
        self.file.unlink()
        data = self.shown()[0]
        self.assertEqual((data["lines"], data["list"], data["agent"]), ([], True, False))
        self.assertEqual(
            self.post("/settings/study", {"version": data["version"], "lines": ["By  hand.\n", " "]}),
            (200, {"go": "/settings"}),
        )
        self.assertEqual(self.file.read_bytes(), b"## How I study\n\n- By hand.\n")

    def test_a_long_list_stays(self):
        self.file.write_text("## How I study\n" + "".join(f"- Line {n}\n" for n in range(30)), encoding="utf-8")
        before, data = self.file.read_bytes(), self.shown()[0]
        self.assertEqual(len(data["lines"]), 30)
        self.assertEqual(self.post("/settings/study", {"version": data["version"], "lines": data["lines"]})[0], 200)
        self.assertEqual(self.file.read_bytes(), before)

    def test_a_section_that_changed_is_not_overwritten(self):
        version = self.shown()[0]["version"]
        changed = (BEFORE + SECTION + "- Mine.\n" + AFTER).encode()
        self.file.write_bytes(changed)
        status, said = self.post("/settings/study", {"version": version, "lines": ["x"]})
        self.assertEqual((status, self.file.read_bytes()), (409, changed))
        self.assertIn("Reload the page", said["error"])
        self.file.write_bytes(("New above.\n\n" + BEFORE + SECTION).encode())  # the rest of the file may change
        self.assertEqual(self.post("/settings/study", {"version": version, "lines": LINES[:1]})[0], 200)
        self.assertEqual(
            self.text("AGENTS.md"), "New above.\n\n" + BEFORE + SECTION.replace("- Use a diagram where it helps.\n", "")
        )

    def test_what_cannot_be_read_is_left_alone(self):
        raw = "## How I study\n- a\n".encode("utf-16")
        self.file.write_bytes(raw)
        self.assertIn("could not be read as UTF-8 text", self.get("/settings/study")[1])
        self.assertIn("could not be read as UTF-8 text", self.get("/settings")[1])
        self.assertEqual(self.post("/settings/study", {"version": "", "lines": ["x"]})[0], 422)
        self.assertEqual(self.file.read_bytes(), raw)
        for lines in (None, "x", [1]):
            self.assertEqual(self.post("/settings/study", {"version": "", "lines": lines})[0], 422)


class Making(Forms):
    def make(self, *replies, **sent):
        asked, replies = [], list(replies)

        def reply(turn):
            asked.append(turn)
            found = replies.pop(0)
            if isinstance(found, Exception):
                raise found
            return found(turn) if callable(found) else found

        with mock.patch.object(agents, "reply", reply):
            status, said = self.post(
                "/_library/read/study",
                {"key": "a" * 32, "text": "Formula first", "photos": [], "agent": "claude", "lines": LINES} | sent,
            )
        return status, said, asked

    def test_what_the_agent_gets_and_gives(self):
        status, said, asked = self.make({"lines": [LINES[0], "Give the formula first."]})
        self.assertEqual((status, said), (200, {"lines": [LINES[0], "Give the formula first."]}))
        self.assertEqual(asked[0].text, f"The list\n- {LINES[0]}\n- {LINES[1]}\n\nWhat the student said\nFormula first")
        self.assertIn("and transcribing class notes.", asked[0].instructions)
        self.assertIsNotNone(asked[0].schema)
        self.assertFalse((self.data / "AGENTS.md").exists())
        self.assertIn("The list\nIt is empty.", self.make({"lines": []}, lines=[])[2][0].text)
        self.assertEqual(self.make({"lines": []})[1], {"lines": []})

    def test_a_wrong_reply_is_sent_back(self):
        for bad in ("# Heading", "a\nb", "Use <b>bold</b>.", "- A line.", " ", 3):
            self.assertEqual(self.make({"lines": [bad]}, {"lines": ["Good."]})[1], {"lines": ["Good."]}, bad)
        nine = {"lines": [f"Line {n}." for n in range(9)]}
        self.assertEqual(self.make(nine, nine, nine)[1], {"none": True})
        self.assertEqual(self.make(nine, lines=[*nine["lines"], "Another."])[1], nine)  # there were more
        self.assertEqual(
            self.make({"lines": ["Press <kbd>x</kbd>."]}, lines=["Press <kbd>x</kbd>."])[1],
            {"lines": ["Press <kbd>x</kbd>."]},
        )

    def test_failing_and_stopping(self):
        self.assertIn(
            "stopped before it had made your list",
            self.make(agents.Failed("Claude Code ended unexpectedly."))[1]["error"],
        )

        def stopped(turn):
            self.post("/_library/read/study", {"stop": "a" * 32})
            self.assertTrue(turn.stopped)

        self.assertEqual(self.make(stopped)[1], {"none": True})

    def test_what_is_not_understood(self):
        for sent in ({"text": " "}, {"lines": None}, {"lines": [1]}, {"agent": "x"}, {"photos": ["../x"]}):
            self.assertEqual(self.make(**sent)[0], 400, sent)
