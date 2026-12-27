"""Tests of the changes made to YAML files as text (edits.py)."""

import copy
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from compendium import config, edits, resolve

TERM = """# My record
name: Fall 2026   # as on the portal
number: 3

courses:
  # the big one
  - code: BIO101
    name: Cell Biology
    slots:
      - Mon 09:00-10:30 @ S2.14   # moved once
      - Wed 09:00-10:30 @ S2.14

  - {code: ECO1, name: "Economics: an introduction", slots: [Tue 11:00-12:30 @ Hall B]}
  # end of courses

changes: []  # none yet
events:
- {date: 2026-10-01, scope: All, kind: Closure, title: "Strike, all day"}
"""


def edit(text, make, load=resolve.loads):
    want = copy.deepcopy(load(text) or {})
    make(want)
    out = edits.edited(text, want, load, "Term.yaml")
    assert load(out) == want
    return out


class Edited(unittest.TestCase):
    def lines(self, make, text=TERM):
        """The lines that a change takes out and puts in."""
        out = edit(text, make)
        old, new = text.splitlines(), out.splitlines()
        return [x for x in old if x not in new], [x for x in new if x not in old]

    def test_a_value_keeps_its_comment(self):
        self.assertEqual(
            self.lines(lambda t: t.update(name="Autumn 2026")),
            (["name: Fall 2026   # as on the portal"], ["name: Autumn 2026   # as on the portal"]),
        )

    def test_a_value_that_needs_quotes_gets_them(self):
        for name in ("A: B", "true", " x", "x #y", "- x", "#x", "{x}", "it's", 'a "b"', "x:"):
            self.assertEqual(
                resolve.loads(edit(TERM, lambda t, n=name: t["courses"][1].update(name=n)))["courses"][1]["name"], name
            )
        self.assertIn('name: "a, b"', edit(TERM, lambda t: t["courses"][1].update(name="a, b")))

    def test_a_course_gets_a_class_and_loses_one(self):
        self.assertEqual(
            self.lines(lambda t: t["courses"][0]["slots"].append("Fri 10:00-11:00 @ N1")),
            ([], ["      - Fri 10:00-11:00 @ N1"]),
        )
        self.assertEqual(
            self.lines(lambda t: t["courses"][0]["slots"].pop()), (["      - Wed 09:00-10:30 @ S2.14"], [])
        )
        self.assertEqual(self.lines(lambda t: t["courses"][0].pop("slots"))[1], [])

    def test_courses_are_added_in_the_way_of_those_there(self):
        course = {"code": "NEW1", "name": "New", "slots": ["Mon 09:00-10:30 @ A"]}
        self.assertEqual(
            self.lines(lambda t: t["courses"].append(course)),
            ([], ["  - {code: NEW1, name: New, slots: [Mon 09:00-10:30 @ A]}"]),
        )
        out = edit("name: X\n", lambda t: t.update(courses=[course]))
        self.assertEqual(
            out, "name: X\n\ncourses:\n  - code: NEW1\n    name: New\n    slots:\n      - Mon 09:00-10:30 @ A\n"
        )

    def test_an_empty_list_fills_and_empties(self):
        change = {"date": "2026-10-05", "course": "BIO101", "kind": "Slots", "slots": ["Tue 09:00-10:30 @ S2.14"]}
        out = edit(TERM, lambda t: t["changes"].append(change))
        self.assertIn(
            "changes:  # none yet\n  - {date: 2026-10-05, course: BIO101, kind: Slots, slots: [Tue 09:00-10:30 @ S2.14]}\nevents:\n",
            out,
        )
        self.assertIn("changes: []", edit(out, lambda t: t["changes"].clear()))

    def test_a_deleted_course_takes_only_its_lines(self):
        old, new = self.lines(lambda t: t["courses"].pop(0))
        self.assertEqual(new, [])
        self.assertEqual(len(old), 5)

    def test_windows_line_ends_stay(self):
        out = edit(TERM.replace("\n", "\r\n"), lambda t: t.update(number="4"))
        self.assertEqual(out, TERM.replace("number: 3", "number: 4").replace("\n", "\r\n"))

    def test_what_cannot_be_edited_is_refused(self):
        with self.assertRaises(edits.Unchanged):
            edit("a: &x {code: 1}\nb: *x\n", lambda t: t["b"].update(code="2"))

    def test_many_changes_at_once(self):
        """Any change either comes out as asked or is refused, and nearly none is refused."""
        dice, refused = random.Random(3), 0
        for _ in range(400):

            def change(t):
                c = dice.choice(t["courses"]) if t["courses"] else {}
                dice.choice(
                    [
                        lambda: t.update(name=dice.choice(["Z", "a: b", "x, y"])),
                        lambda: t.pop("events", 0),
                        lambda: t.update(last_class="2026-12-01"),
                        lambda: c.update(name=dice.choice(["Q", "r, s", "t: u"])),
                        lambda: c.pop("slots", 0),
                        lambda: c.update(slots=["Sun 08:00-09:00 @ 1, 2", "Mon 08:00-09:00 @ 1"]),
                        lambda: c.update(code="C" + str(dice.randint(0, 99))),
                        lambda: t["courses"].remove(c) if c else 0,
                        lambda: t["courses"].insert(
                            dice.randint(0, len(t["courses"])),
                            {"code": "N" + str(dice.randint(0, 99)), "name": "n"},
                        ),
                        lambda: t["changes"].append({"date": "2026-10-05", "course": "X", "kind": "Dropped"}),
                        lambda: c.update(section="B"),
                    ]
                )()

            def make(t):
                for _ in range(dice.randint(1, 4)):
                    change(t)

            try:
                edit(TERM, make)
            except edits.Unchanged:
                refused += 1
        self.assertLess(refused, 8)


class Config(unittest.TestCase):
    def test_settings_change_and_the_rest_stays(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            config.init(data)
            before = (data / config.CONFIG).read_text(encoding="utf-8")
            config.change(data, site={"port": 9000}, calendar={"reminders": {"time": "08:00", "Exam": ["2d", "1d"]}})
            text = (data / config.CONFIG).read_text(encoding="utf-8")
            self.assertEqual(
                text, before + 'site:\n  port: 9000\ncalendar:\n  reminders:\n    time: "08:00"\n    Exam: [2d, 1d]\n'
            )
            config.change(data, site={"port": None})
            self.assertNotIn("site", yaml.safe_load((data / config.CONFIG).read_text(encoding="utf-8")))
            with self.assertRaises(ValueError):
                config.change(data, site={"port": "x"})

    def test_a_file_that_changed_meanwhile_is_left(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.yaml"
            path.write_bytes(b"a: 2\n")
            with self.assertRaises(edits.Changed):
                edits.save((path, b"a: 1\n", b"a: 3\n"))
            self.assertEqual(path.read_bytes(), b"a: 2\n")

    def test_a_failed_save_leaves_an_edit_made_since(self):
        """Of the files written before the one that fails, only those nobody has changed since are put back."""
        with tempfile.TemporaryDirectory() as folder:
            files = [Path(folder).resolve() / f"{name}.yaml" for name in ("kept", "edited", "deleted", "new", "last")]
            _, edited, deleted, new, last = files
            for path in files:
                if path != new:
                    path.write_bytes(b"a: 1\n")
            real = Path.replace

            def failing(part, target):
                if target == last:
                    edited.write_bytes(b"a: 2\n")
                    deleted.unlink()
                    raise OSError("The disk is full")
                return real(part, target)

            with mock.patch.object(Path, "replace", failing), self.assertRaisesRegex(OSError, "The disk is full"):
                edits.save(*((path, b"" if path == new else b"a: 1\n", b"a: 3\n") for path in files))
            self.assertEqual(
                {f.name: f.read_bytes() for f in Path(folder).iterdir()},
                {"kept.yaml": b"a: 1\n", "edited.yaml": b"a: 2\n", "last.yaml": b"a: 1\n"},
            )

    def test_the_config_is_not_taken_back_to_what_it_was(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            config.init(data)
            real = config.problems_in

            def meanwhile(raw):
                (data / config.CONFIG).write_text("site: {port: 9999}\n", encoding="utf-8")
                return real(raw)

            with mock.patch.object(config, "problems_in", meanwhile), self.assertRaises(edits.Changed):
                config.change(data, site={"name": "Mine"})
            self.assertEqual((data / config.CONFIG).read_text(encoding="utf-8"), "site: {port: 9999}\n")


class Layout(unittest.TestCase):
    def test_several_kinds_of_line_ends(self):
        text = "a: 1\r\nb: 2\nc: 3\r\n"
        self.assertEqual(edits.edited(text, {"a": 1, "b": 2, "c": 3}, yaml.safe_load, "x"), text)
        self.assertEqual(edits.edited(text, {"a": 1, "b": 2, "c": 4}, yaml.safe_load, "x"), "a: 1\r\nb: 2\nc: 4\r\n")

    def test_a_comment_among_what_is_replaced_is_not_lost(self):
        text = "k: [one,  # the first\n  two,\n  three]\n"
        with self.assertRaises(edits.Unchanged):
            edits.edited(text, {"k": ["one", "three"]}, yaml.safe_load, "x")
        self.assertEqual(
            edits.edited("k: [one, two, three]\n", {"k": ["one", "three"]}, yaml.safe_load, "x"), "k: [one, three]\n"
        )


if __name__ == "__main__":
    unittest.main()
