"""Tests of How you study: the instructions in AGENTS.md, their page, and what an agent makes of what the student says."""

import json
import re
import unittest
from html import unescape
from pathlib import Path
from unittest import mock

from compendium import agents, edits, habits
from compendium.library import study_page
from tests.test_forms import Forms

LINES = ["Explain with worked examples.", "Use a diagram where it helps."]
BEFORE = "# Mine\n\nUse the skill.\n\n"
SECTION = "## How I study\n\n- Explain with worked examples.\n- Use a diagram where it helps.\n"
AFTER = "\n## Sources\n\n- The course page.\n"


def other(lines):
    """The lines of every group, with all of them in the one without a heading."""
    return {key: [] for key in habits.GROUPS} | {"other": lines}


def lines(data):
    """The lines of every group, as the page has them."""
    return {g["key"]: g["lines"] for g in data["groups"]}


class Section(Forms):
    """What changed() does to the text of the file."""

    def same(self, text, lines, want):
        for a, b in ((text, want), (text.replace("\n", "\r\n"), want.replace("\n", "\r\n"))):
            self.assertEqual(habits.changed(a, other(lines)), b)

    def items(self, text):
        return [line for lines in habits.grouped(text).values() for line in lines]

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
        self.assertEqual(habits.changed("", other(LINES)), SECTION)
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
                habits.changed(text, other(lines))


class Groups(unittest.TestCase):
    def changed(self, text, **lines):
        new = habits.changed(text, habits.grouped(text) | lines)
        self.assertEqual(habits.grouped(new), habits.grouped(text) | lines)
        return new

    def test_a_heading_is_added_with_its_first_line_and_goes_with_its_last(self):
        text = BEFORE + SECTION + AFTER
        exams = self.changed(text, exams=["Use past papers."])
        self.assertEqual(exams, BEFORE + SECTION + "\n### Practice and exams\n\n- Use past papers.\n" + AFTER)
        both = self.changed(exams, notes=["Handwritten."])
        self.assertEqual(both, exams.replace("### Practice", "### Notes\n\n- Handwritten.\n\n### Practice"))
        self.assertEqual(self.changed(both, notes=[]), exams)
        self.assertEqual(self.changed(exams, exams=[]), text)
        self.assertEqual(
            self.changed("Mine.\n", rules=["Hints first."]),
            "Mine.\n\n## How I study\n\n### Always and never\n\n- Hints first.\n",
        )
        self.assertEqual(
            self.changed("Mine.\r\n", notes=["A."]), "Mine.\r\n\r\n## How I study\r\n\r\n### Notes\r\n\r\n- A.\r\n"
        )

    def test_the_section_goes_with_its_last_line(self):
        text = BEFORE + "## How I study\n\n### Notes\n\n- A.\n" + AFTER
        self.assertEqual(self.changed(text, notes=[]), BEFORE + AFTER[1:])

        self.assertEqual(
            self.changed(text, notes=[], rules=["B."]),
            text.replace("### Notes\n\n- A.", "### Always and never\n\n- B."),
        )

    def test_a_heading_there_twice_goes_twice(self):
        twice = "## How I study\n\n### Notes\n- A.\n\n### Mine\n- M.\n\n### Notes\n- B.\n"
        self.assertEqual(self.changed(twice, notes=[]), "## How I study\n\n### Mine\n- M.\n\n")
        self.assertEqual(self.changed(twice, notes=[], other=[]), "## How I study\n\n### Mine\n\n")

    def test_what_the_student_wrote_stays(self):
        text = (
            "## How I study\nIn the evening.\n* Mine\n\n### notes ##\nOn paper.\n\n1. One\n   goes on.\n2. Two\n\n"
            "### Sources\n- The book.\n\n#### Notes\n- Not a group.\n\n## Next\n"
        )
        self.assertEqual(
            habits.grouped(text),
            {
                "notes": ["One goes on.", "Two"],
                "explanations": [],
                "exams": [],
                "rules": [],
                "other": ["Mine", "The book.", "Not a group."],
            },
        )
        self.assertEqual(self.changed(text, notes=["One goes on.", "New"]), text.replace("2. Two", "2. New"))
        self.assertEqual(self.changed(text, notes=[]), text.replace("1. One\n   goes on.\n2. Two\n", ""))
        self.assertEqual(self.changed(text, other=["Mine", "Not a group."]), text.replace("- The book.\n", ""))
        self.assertEqual(
            self.changed(text, rules=["R."]), text.replace("\n## Next", "\n### Always and never\n\n- R.\n\n## Next")
        )

    def test_a_heading_without_lines_is_used(self):
        text = "## How I study\n### Notes\n### Explanations\n- E\n"
        self.assertEqual(self.changed(text, notes=["N"]), "## How I study\n### Notes\n\n- N\n\n### Explanations\n- E\n")
        self.assertEqual(self.changed(text), text)

    def test_the_headings_are_those_of_the_skill(self):
        skill = (Path(habits.__file__).parent / "skill/SKILL.md").read_text(encoding="utf-8")
        for heading in (habits.HEADING, *habits.GROUPS.values()):
            self.assertIn(f"`{heading}`", skill)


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
        self.assertEqual((lines(data), data["list"], data["agent"]), (other(LINES), True, True))
        self.assertIn('<p class="lead">Your agents follow these instructions', page)
        self.assertTrue(self.shown(setup=True)[0]["list"])
        self.assertIn("<b>How you study</b><small>2 instructions</small>", self.get("/settings")[1])
        self.file.write_text("## How I study\n- <b>One & only\n", encoding="utf-8")
        self.assertEqual(lines(self.shown()[0]), other(["<b>One & only"]))
        self.assertIn("<small>1 instruction</small>", self.get("/settings")[1])
        self.file.unlink()
        self.assertFalse(self.shown()[0]["list"])
        self.assertIn('<p class="lead">Help your agents understand', self.shown()[1])
        self.assertIn("<b>How you study</b><small>Not set up</small>", self.get("/settings")[1])

    def test_without_an_agent_it_is_a_list_to_fill_in(self):
        self.file.unlink()
        data, page = self.shown()
        self.assertEqual((lines(data), data["list"], data["agent"]), (other([]), True, False))
        self.assertIn('<p class="lead">Add instructions', page)
        self.assertEqual(data["leads"]["list"], study_page.EMPTY)
        self.assertEqual(
            self.post(
                "/settings/study", {"version": data["version"], "groups": other([]) | {"rules": ["By  hand.\n", " "]}}
            ),
            (200, {"go": "/settings"}),
        )
        self.assertEqual(self.file.read_bytes(), b"## How I study\n\n### Always and never\n\n- By hand.\n")

    def test_a_long_list_stays(self):
        self.file.write_text("## How I study\n" + "".join(f"- Line {n}\n" for n in range(30)), encoding="utf-8")
        before, data = self.file.read_bytes(), self.shown()[0]
        self.assertEqual(len(lines(data)["other"]), 30)
        self.assertEqual(self.post("/settings/study", {"version": data["version"], "groups": lines(data)})[0], 200)
        self.assertEqual(self.file.read_bytes(), before)

    def test_a_section_that_changed_is_not_overwritten(self):
        version = self.shown()[0]["version"]
        changed = (BEFORE + SECTION + "- Mine.\n" + AFTER).encode()
        self.file.write_bytes(changed)
        status, said = self.post("/settings/study", {"version": version, "groups": other(["x"])})
        self.assertEqual((status, self.file.read_bytes()), (409, changed))
        self.assertIn("Reload the page", said["error"])
        self.file.write_bytes(("New above.\n\n" + BEFORE + SECTION).encode())  # the rest of the file may change
        self.assertEqual(self.post("/settings/study", {"version": version, "groups": other(LINES[:1])})[0], 200)
        self.assertEqual(
            self.text("AGENTS.md"), "New above.\n\n" + BEFORE + SECTION.replace("- Use a diagram where it helps.\n", "")
        )

    def test_what_cannot_be_read_is_left_alone(self):
        raw = "## How I study\n- a\n".encode("utf-16")
        self.file.write_bytes(raw)
        self.assertIn("could not be read as UTF-8 text", self.get("/settings/study")[1])
        self.assertIn("could not be read as UTF-8 text", self.get("/settings")[1])
        self.assertEqual(self.post("/settings/study", {"version": "", "groups": other(["x"])})[0], 422)
        self.assertEqual(self.file.read_bytes(), raw)
        self.file.unlink()
        for sent in (None, "x", {"other": ["x"]}, other([1]), other(None), other([]) | {"more": []}):
            self.assertEqual(self.post("/settings/study", {"version": "", "groups": sent})[0], 422, sent)
        self.assertFalse(self.file.exists())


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
                {
                    "key": "a" * 32,
                    "text": "",
                    "photos": [],
                    "agent": "claude",
                    "groups": other(LINES),
                    "said": {"explanations": "Formula first"},
                }
                | sent,
            )
        return status, said, asked

    def found(self, covered=(), conflicts=(), **lines):
        return {"lines": lines, "covered": list(covered), "conflicts": list(conflicts)}

    def test_what_the_agent_gets_and_gives(self):
        right = self.found(explanations=["Give the formula first."], conflicts=[LINES[0]])
        status, said, asked = self.make(right)
        self.assertEqual((status, said), (200, right))
        self.assertEqual(
            asked[0].text,
            "## explanations: How do you like things explained?\nLines\nThere are none.\n\n"
            "What the student said\nFormula first\n\n"
            f"## other: lines under none of the questions\nLines\n- {LINES[0]}\n- {LINES[1]}",
        )
        self.assertEqual(asked[0].schema["properties"]["lines"]["required"], ["explanations"])
        self.assertFalse((self.data / "AGENTS.md").exists())

    def test_all_the_answers_go_in_one_request(self):
        right = self.found(notes=["My notes are typed."], rules=[], covered=["rules"])
        _, said, asked = self.make(right, said={"rules": "Hints", "exams": " ", "notes": "Typed"}, groups=other([]))
        self.assertEqual((said, len(asked)), (right, 1))
        self.assertLess(asked[0].text.index("said\nTyped"), asked[0].text.index("said\nHints"))
        self.assertNotIn("exams", asked[0].text)

    def test_a_wrong_reply_is_sent_back(self):
        good = self.found(explanations=["Good."])
        for bad in ("# Heading", "a\nb", "Use <b>bold</b>.", "- A line.", " ", 3):
            self.assertEqual(self.make(self.found(explanations=[bad]), good)[1], good, bad)
        for bad in (
            self.found(explanations=["Good."], conflicts=["Not there."]),
            self.found(explanations=["Good."], covered=["notes"]),
            self.found(explanations=["Good."], notes=[]),
            self.found(),
        ):
            self.assertEqual(self.make(bad, good)[1], good, bad)
        four = self.found(explanations=[f"Line {n}." for n in range(4)])
        self.assertEqual(self.make(four, four, four)[1], {"none": True})
        had = other([]) | {"explanations": [*four["lines"]["explanations"], "Press <kbd>x</kbd>."]}
        self.assertEqual(self.make(four, groups=had)[1], four)  # there were more
        kept = self.found(explanations=["Press <kbd>x</kbd>."])
        self.assertEqual(self.make(kept, groups=had)[1], kept)

    def test_failing_and_stopping(self):
        self.assertIn(
            "stopped before it had written your instructions",
            self.make(agents.Failed("Claude Code ended unexpectedly."))[1]["error"],
        )

        def stopped(turn):
            self.post("/_library/read/study", {"stop": "a" * 32})
            self.assertTrue(turn.stopped)

        self.assertEqual(self.make(stopped)[1], {"none": True})

    def test_what_is_not_understood(self):
        for sent in (
            {"said": {}},
            {"said": {"notes": " "}},
            {"said": {"other": "x"}},
            {"said": {"notes": 1}},
            {"said": None},
            {"groups": None},
            {"groups": other([1])},
            {"agent": "x"},
        ):
            self.assertEqual(self.make(**sent)[0], 400, sent)
