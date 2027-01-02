"""Tests of which terms are shown on a date, and of what the calendar holds.

Usage: uv run python -m unittest tests.test_records

A term is active from its first class to its last class or dated assessment. The
calendar keeps every active term whatever is recorded for later ones, and nothing
is published while a record it is made from has an error. No test reaches a gist. A
missed class keeps the status of whatever notes of it are filed, and whose they are.
A class is without notes only once it is over.
"""

import contextlib
import io
import os
import re
import shutil
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from compendium import folders, ical, inbox, materials, records, resolve

DEGREE = """university: Test University
university_short: TU
program: Test Programme
timezone: Europe/London
grades:
  - {grade: A, points: "4.00"}
"""

FALL = (
    "Fall 2030",
    """first_class: 2030-09-02
last_class: 2030-12-06
courses:
  - code: M201
    name: Calculus 2
    slots: ["Mon 09:00-10:30 @ 101", "Wed 09:00-10:30 @ 101"]
events:
  - {date: 2030-10-14, to: 2030-10-18, scope: All, kind: Exam period, title: Midterm exams}
  - {date: 2030-10-15, scope: [M201], kind: Exam, title: Midterm, time: 10:00-12:00}
  - {date: 2030-12-02, scope: [M201], kind: Assessment, title: Quiz 1, in_class: true, tentative: true}
  - {date: 2030-12-12, scope: [M201], kind: Exam, title: Final, time: 10:00-12:00, remind: [2d]}
""",
)
WINTER = (
    "Winter 2030",
    """first_class: 2030-12-02
last_class: 2030-12-20
courses:
  - {code: H110, name: History, slots: ["Mon 08:00-08:50 @ 5", "Tue 14:00-15:30 @ 5"]}
events:
  - {date: 2030-12-02, scope: [H110], kind: Deadline, title: Essay, time: "09:30"}
""",
)
SPRING = (
    "Spring 2031",
    """first_class: 2031-01-13
last_class: 2031-04-25
courses:
  - {code: P210, name: Physics, slots: ["Tue 09:00-10:30 @ 7"]}
""",
)
SUMMER = (
    "Summer 2031",
    """first_class: 2031-05-12
last_class: 2031-07-25
courses:
  - {code: C210, name: Chemistry, slots: ["Tue 09:00-10:30 @ 7"]}
""",
)
GRADED = ("Spring 2030", "courses:\n  - {code: M101, name: Calculus 1, grade: A}\n")
PLANNED = ("Spring 2031", "courses:\n  - {code: P210, name: Physics}\n")


def without(record: tuple[str, str], key: str) -> tuple[str, str]:
    return record[0], re.sub(rf"^{key}: .*\n", "", record[1], flags=re.M)


def with_(record: tuple[str, str], text: str) -> tuple[str, str]:
    return record[0], record[1] + text


class Records(unittest.TestCase):
    def test_changing_a_record_read_does_not_change_the_next_reading(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Term.yaml"
            path.write_text(FALL[1], encoding="utf-8")
            resolve.read(path)["courses"][0]["slots"].clear()
            self.assertEqual(len(resolve.read(path)["courses"][0]["slots"]), 2)


class Terms(unittest.TestCase):
    def setUp(self):
        self.data = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.data)
        (self.data / "Degree.yaml").write_text(DEGREE, encoding="utf-8")

    def record(self, *records: tuple[str, str]) -> None:
        """Replace the compendium folder's terms with these, numbered in order."""
        shutil.rmtree(self.data / "Terms", ignore_errors=True)
        for n, (name, text) in enumerate(records, 1):
            folder = self.data / "Terms" / f"{n:02}. {name}"
            for course in re.findall(r"name: ([^,}\n]+)", text):
                notes = folder / course / "Class Notes" / "Transcribed"
                notes.mkdir(parents=True)
                (notes / ".gitkeep").touch()
            (folder / "Term.yaml").write_text(f"name: {name}\nnumber: {n}\n{text}", encoding="utf-8")

    def on(self, day: str, time: str = "12:00"):
        return mock.patch.object(resolve, "now_in", lambda data: resolve.dt.datetime.fromisoformat(f"{day}T{time}"))

    def folder(self, name: str) -> Path:
        return next(d for _, d in folders.term_dirs(self.data) if d.name.endswith(name))


class Folders(Terms):
    def test_a_name_with_a_slash_has_a_folder_with_a_hyphen(self):
        self.record(("Winter 2030-31", WINTER[1]))
        path = self.folder("Winter 2030-31") / "Term.yaml"
        path.write_text(
            path.read_text(encoding="utf-8").replace("name: Winter 2030-31", "name: Winter 2030/31"), encoding="utf-8"
        )
        term, errors = records.check(path.parent)
        self.assertEqual(errors, [])
        self.assertEqual(term.name, "Winter 2030/31")


class Scaffold(Terms):
    def test_a_course_without_folders_for_notes_is_no_error(self):
        self.record(FALL)
        fall = self.folder("Fall 2030")
        for gone in (
            fall / "Calculus 2/Class Notes/Transcribed/.gitkeep",
            fall / "Calculus 2/Class Notes/Transcribed",
            fall / "Calculus 2",
        ):
            shutil.rmtree(gone) if gone.is_dir() else gone.unlink()
            self.assertEqual(records.check(fall)[1], [])
            with self.on("2030-10-01"):
                self.assertIn("SUMMARY:Calculus 2", ical.calendar(self.data))
        with contextlib.redirect_stdout(io.StringIO()):
            records.main(["scaffold", str(fall)])
        self.assertTrue((fall / "Calculus 2/Class Notes/Transcribed/.gitkeep").is_file())

    def test_the_texts_in_a_folder_renamed_by_hand_follow_it(self):
        self.record(FALL)
        fall = self.folder("Fall 2030")
        course = fall / "Calculus 2"
        notes, slides = course / "Class Notes/Transcribed/2030-10-01.md", course / "Materials/Transcribed/Week 1/A.md"
        slides.parent.mkdir(parents=True)
        original = course / "Materials/Originals/Week 1/A.pdf"
        original.parent.mkdir(parents=True)
        original.write_bytes(b"A")
        old = "Calculus 2/Class Notes/Originals/2030-10-01"
        notes.write_text(f"---\ntitle: T\nsource:\n  - {old}.pdf  # mine\n  - '{old} (External).pdf'\n---\nText.\n")
        slides.write_text("---\nsource: Calculus 2/Materials/Originals/Week 1/A.pdf\n---\nText.\n")
        record = fall / "Term.yaml"
        record.write_text(record.read_text(encoding="utf-8").replace("Calculus 2", "Analysis"), encoding="utf-8")
        course.rename(fall / "Analysis")
        self.assertEqual(records.check(fall)[1], [])
        for _ in range(2):  # a second run changes nothing
            with contextlib.redirect_stdout(io.StringIO()):
                records.main(["scaffold", str(fall)])
            new = old.replace("Calculus 2", "Analysis")
            self.assertEqual(
                (fall / "Analysis/Class Notes/Transcribed/2030-10-01.md").read_text(encoding="utf-8"),
                f'---\ntitle: T\nsource:\n  - "{new}.pdf"  # mine\n  - "{new} (External).pdf"\n---\nText.\n',
            )
        term = resolve.load(fall)
        found = materials.course_materials(term, next(iter(term.courses.values())))
        self.assertEqual([m.state for m in found.items], ["stale"])  # it has no _sha256, and its source is right

    def test_a_course_renamed_to_the_old_name_of_another_keeps_its_own_sources(self):
        two = FALL[1].replace("courses:\n", "courses:\n  - {code: M200, name: Calculus 1}\n")
        self.record(("Fall 2030", two))
        fall = self.folder("Fall 2030")
        for name in ("Calculus 1", "Calculus 2"):
            for path in ("Originals/A.pdf", "Transcribed/A.md"):
                file = fall / name / "Materials" / path
                file.parent.mkdir(parents=True)
                file.write_text(f"---\nsource: {name}/Materials/Originals/A.pdf\n---\n", encoding="utf-8")
        (fall / "Calculus 2").rename(fall / "Calculus 3")
        (fall / "Calculus 1").rename(fall / "Calculus 2")
        record = fall / "Term.yaml"
        text = (
            record.read_text(encoding="utf-8").replace("Calculus 2", "Calculus 3").replace("Calculus 1", "Calculus 2")
        )
        record.write_text(text, encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            records.main(["scaffold", str(fall)])
        term = resolve.load(fall)
        for course in term.courses.values():
            self.assertEqual([m.state for m in materials.course_materials(term, course).items], ["stale"])


class Selecting(Terms):
    def assertSelects(self, day: str, state: str, *names: str) -> None:
        loaded, unread = resolve.load_all(self.data)
        self.assertEqual(unread, {})
        selection = resolve.select(loaded, resolve.date(day))
        self.assertEqual((selection.state, [s.name for s in selection.terms]), (state, list(names)), day)

    def test_dated_entries_need_first_class(self):
        self.record(with_(GRADED, "events:\n  - {date: 2030-02-01, scope: All, kind: Note, title: X}\n"))
        self.assertTrue(any("first_class" in e for e in records.check(self.folder("Spring 2030"))[1]))

    def test_the_next_term_is_shown_in_a_gap_and_before_the_first(self):
        self.record(GRADED, FALL, SPRING, SUMMER)
        self.assertSelects("2030-08-01", "upcoming", "Fall 2030")
        self.assertSelects("2030-12-13", "upcoming", "Spring 2031")

    def test_the_latest_past_term_is_shown_when_none_is_ahead(self):
        self.record(GRADED, FALL)
        self.assertSelects("2031-06-01", "archive", "Fall 2030")
        self.record(FALL, GRADED)
        self.assertSelects("2031-06-01", "archive", "Spring 2030")

    def test_an_undated_term_without_grades_replaces_no_dated_one(self):
        self.record(GRADED, FALL, PLANNED)
        self.assertSelects("2030-11-01", "active", "Fall 2030")
        self.assertSelects("2030-12-25", "archive", "Fall 2030")

    def test_overlapping_terms_are_all_active_the_latest_started_first(self):
        self.record(FALL, WINTER, SPRING)
        self.assertSelects("2030-12-01", "active", "Fall 2030")
        self.assertSelects("2030-12-02", "active", "Winter 2030", "Fall 2030")
        self.assertSelects("2030-12-12", "active", "Winter 2030", "Fall 2030")
        self.assertSelects("2030-12-13", "active", "Winter 2030")

    def test_a_term_without_last_class_runs_until_the_next_starts(self):
        self.record(without(FALL, "last_class"), SPRING)
        self.assertSelects("2031-01-12", "active", "Fall 2030")
        self.assertSelects("2031-01-13", "active", "Spring 2031")
        self.record(without(FALL, "last_class"))
        self.assertSelects("2031-01-13", "active", "Fall 2030")


class Calendar(Terms):
    def calendar(self, day: str) -> tuple[str, str]:
        """The calendar made on a day, and what was said on stderr."""
        err = io.StringIO()
        with self.on(day), contextlib.redirect_stderr(err):
            return ical.calendar(self.data), err.getvalue()

    def test_the_calendar_leaves_out_a_term_without_classes(self):
        self.record(GRADED, FALL, PLANNED)
        ics, _ = self.calendar("2030-10-01")
        self.assertIn("Calculus 2", ics)
        self.assertNotIn("Calculus 1", ics)
        self.assertNotIn("Physics", ics)

    def test_a_term_without_last_class_has_its_events_and_not_its_weekly_classes(self):
        self.record(without(FALL, "last_class"))
        ics, said = self.calendar("2030-11-01")
        self.assertNotIn("SUMMARY:Calculus 2\r\n", ics)
        self.assertEqual(ics.count("BEGIN:VEVENT"), 3)
        for event in ("Midterm: Calculus 2", "Quiz 1: Calculus 2 (tentative)", "Final: Calculus 2"):
            self.assertIn(f"SUMMARY:{event}\r\n", ics)
        self.assertIn("DTSTART:20301202T090000Z", ics)  # the quiz, at that day's class
        self.assertIn(f"{Path('Fall 2030/Term.yaml')}: last_class is not set", said)
        self.record(FALL)
        self.assertIn("SUMMARY:Calculus 2\r\n", self.calendar("2030-11-01")[0])

    def test_a_term_without_last_class_stops_no_other(self):
        self.record(FALL, WINTER)
        before, _ = self.calendar("2030-12-10")
        self.record(FALL, WINTER, without(SPRING, "last_class"))
        self.assertTrue(ical.same(self.calendar("2030-12-10")[0], before))

    def test_future_terms_do_not_push_out_an_active_one(self):
        self.record(FALL, SPRING, SUMMER)
        ics, _ = self.calendar("2030-11-01")
        for name in ("Calculus 2", "Physics", "Chemistry"):
            self.assertIn(f"SUMMARY:{name}\r\n", ics)
        self.assertNotIn("SUMMARY:Calculus 2\r\n", self.calendar("2031-02-01")[0])

    def test_without_anything_to_publish_the_calendar_is_empty(self):
        for records_ in ((), (GRADED,), (without(SPRING, "last_class"),)):
            self.record(*records_)
            ics, _ = self.calendar("2030-11-01")
            self.assertTrue(ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n"))
            self.assertNotIn("VEVENT", ics)

    def test_details_and_identifiers_do_not_depend_on_the_day_or_on_other_terms(self):
        def uids(ics: str) -> dict[str, str]:
            events = re.findall(r"BEGIN:VEVENT\r\nUID:(\S+)\r\n(.*?)END:VEVENT", ics, re.S)
            return {uid: re.sub(r"DTSTAMP:\S+\r\n", "", body) for uid, body in events}

        self.record(FALL)
        alone, _ = self.calendar("2030-11-01")
        self.assertTrue(ical.same(self.calendar("2030-11-20")[0], alone))
        self.assertIn("SUMMARY:Quiz 1: Calculus 2 (tentative)", alone)
        self.assertIn("STATUS:TENTATIVE", alone)
        self.assertIn("TRIGGER;VALUE=DATE-TIME:20301210T090000Z", alone)  # remind: [2d], at 09:00
        self.record(FALL, SPRING, SUMMER)
        both = uids(self.calendar("2030-11-01")[0])
        self.assertLessEqual(uids(alone).items(), both.items())

    def ids(self, body: str) -> list[tuple[str, str, str]]:
        """What identifies each entry of the calendar of a term, with its title and its local start."""
        self.record(("Fall 2030", body))
        ics = self.calendar("2030-10-01")[0].replace("\r\n ", "")
        found = re.findall(r"UID:(\S+)\r\n.*?DTSTART\S*:(\S+)\r\n.*?SUMMARY:(.*?)\r\n", ics, re.S)
        self.assertEqual(len({uid for uid, *_ in found}), ics.count("BEGIN:VEVENT"))
        return [(uid, title, start) for uid, start, title in found]

    def test_an_event_keeps_its_identity_when_it_changes(self):
        head = (
            "first_class: 2030-09-02\ncourses:\n"
            '  - {code: M201, name: Calculus, slots: ["Mon 09:00-10:30 @ 101"]}\n  - {code: P210, name: Physics}\n'
            "events:\n"
        )
        essay = "  - {date: 2030-11-%s, scope: [M201], kind: Deadline, title: Essay%s}\n"
        exam = "  - {date: 2030-12-%s, scope: [M201], kind: Exam, title: Final%s}\n"
        before = self.ids(head + essay % ("01", "") + essay % ("15", "") + exam % ("12", ", room: A, tentative: true"))
        after = self.ids(
            head
            + essay % ("04", ', time: "17:00", details: Hand it in online')
            + essay % ("18", ", remind: [5d]")
            + exam % ("16", ", time: 10:00-12:00, room: B")
        )
        self.assertEqual([uid for uid, *_ in before], [uid for uid, *_ in after])
        # Another course, kind or title is another event.
        other = self.ids(
            head
            + "  - {date: 2030-11-01, scope: [P210], kind: Deadline, title: Essay}\n"
            + "  - {date: 2030-11-01, scope: All, kind: Deadline, title: Essay}\n"
            + "  - {date: 2030-11-01, scope: [M201], kind: Admin, title: Essay}\n"
            + "  - {date: 2030-11-01, scope: [M201], kind: Deadline, title: Report}\n"
        )
        self.assertFalse({uid for uid, *_ in other} & {uid for uid, *_ in before})
        # A quiz in class is still that quiz when it is held apart, and each day of a range is its own entry.
        quiz = "  - {date: 2030-11-04, scope: [M201], kind: Assessment, title: Quiz%s}\n"
        self.assertEqual(
            self.ids(head + quiz % ", in_class: true")[0][0], self.ids(head + quiz % ", time: 08:00-08:30")[0][0]
        )
        days = "  - {date: 2030-11-%s, to: 2030-11-%s, scope: All, kind: Exam, title: Labs, time: 09:00-10:00}\n"
        self.assertEqual(
            [uid for uid, *_ in self.ids(head + days % ("05", "07"))],
            [uid for uid, *_ in self.ids(head + days % ("12", "15"))][:3],
        )

    def test_a_class_keeps_its_identity_when_it_changes(self):
        head = (
            "first_class: 2030-09-02\nlast_class: 2030-09-13\ncourses:\n  - code: M201\n    name: %s\n    slots: %s\n%s"
        )
        slots = '["Mon 09:00-10:30 @ 101", "Mon 14:00-15:00 @ 101"]'
        before = self.ids(head % ("Calculus", slots, ""))
        self.assertEqual(len(before), 4)
        later = '["Mon 10:00-11:00 @ 102", "Mon 15:00-16:00 @ 102"]'
        self.assertEqual([x[0] for x in self.ids(head % ("Analysis", later, ""))], [x[0] for x in before])
        exceptions = (
            "exceptions:\n"
            '  - {date: 2030-09-02, course: M201, kind: Cancelled, at: "09:00"}\n'
            "  - {date: 2030-09-03, course: M201, kind: Extra, time: 09:00-10:00}\n"
            '  - {date: 2030-09-09, course: M201, kind: Moved, at: "09:00", to: 2030-09-10}\n'
            '  - {date: 2030-09-09, course: M201, kind: Changed, at: "14:00", room: Online}\n'
        )
        after = {start: uid for uid, _, start in self.ids(head % ("Calculus", slots, exceptions))}
        self.assertEqual(
            [after[start] for start in ("20300902T130000Z", "20300910T080000Z", "20300909T130000Z")],
            [before[1][0], before[2][0], before[3][0]],
        )
        self.assertNotIn(after["20300903T080000Z"], [x[0] for x in before])

    def test_an_app_that_has_an_entry_takes_the_latest(self):
        """Of two entries with one UID, the one with the later DTSTAMP counts (RFC 5546, section 2.1.5)."""
        self.record(FALL)
        ics, _ = self.calendar("2030-11-01")
        (stamp,) = set(re.findall(r"DTSTAMP:(\S+)", ics))
        made = resolve.dt.datetime.strptime(stamp, "%Y%m%dT%H%M%S%z")
        self.assertLess(abs(resolve.dt.datetime.now(resolve.dt.UTC) - made), resolve.dt.timedelta(minutes=5))
        # When it was made is not a change to publish.
        self.assertEqual(self.publish("2030-11-01", ics.replace(stamp, "20301101T090000Z")), [])

    def test_an_event_has_its_details_in_the_calendar_and_when_listed(self):
        said = "Covers sheets 7, 8 and 9. Bring a calculator."
        name, body = FALL
        detailed = name, body.replace("title: Quiz 1,", f'title: Quiz 1, details: "{said}",')
        self.assertNotEqual(detailed, FALL)
        self.record(detailed)
        ics = self.calendar("2030-11-01")[0].replace("\r\n ", "")
        self.assertIn("DESCRIPTION:" + said.replace(",", "\\,"), ics)
        quiz = next(e for e in resolve.load(self.folder(name)).events if e.title == "Quiz 1")
        self.assertTrue(resolve.describe(quiz).endswith(f" | {said}"))

    def publish(self, day: str, live: str) -> list[tuple]:
        """What publish asks gh to change when the gist holds live."""
        calls = []

        def gh(*args):
            calls.append(args)
            return live

        (self.data / ".compendium").mkdir(exist_ok=True)
        (self.data / ".compendium/config.yaml").write_text("calendar: {gist: abc123}\n", encoding="utf-8")
        with (
            self.on(day),
            mock.patch.object(ical, "gh", gh),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            try:
                ical.cmd_publish(self.data, False)
            except SystemExit:
                calls.append(("stopped",))
        return [c for c in calls if c[0] != "api"]

    def test_publish_uploads_only_a_changed_calendar_whose_records_are_valid(self):
        self.record(FALL)
        live, _ = self.calendar("2030-11-01")
        self.assertEqual(self.publish("2030-11-01", live), [])
        self.assertEqual([c[:2] for c in self.publish("2030-11-01", "old")], [("gist", "edit")])
        self.record(FALL, without(SPRING, "last_class"))
        self.assertEqual(self.publish("2030-11-01", live), [])
        for broken in (
            with_(SPRING, "events:\n  - {date: 2031-02-01, scope: [X1], kind: Exam, title: Final}\n"),
            with_(SPRING, "events: ["),
        ):
            self.record(FALL, broken)
            self.assertEqual(self.publish("2030-11-01", "old"), [("stopped",)])


class GitHub:
    """Stands in for ical.gh: the gists of an account, whose calls fail while down is set."""

    def __init__(self):
        self.gists: dict[str, str] = {}
        self.calls: list[tuple[str, ...]] = []
        self.down = ""

    def __call__(self, *args: str) -> str:
        self.calls.append(args)
        gist = (
            args[1].removeprefix("gists/")
            if args[0] == "api" and args[1] != "--method"
            else args[-1].removeprefix("gists/")
        )
        if self.down:
            raise ical.GitHubError(self.down)
        if args[:2] == ("gist", "create"):
            new = f"abc{len(self.calls):03}"
            self.gists[new] = Path(args[-1]).read_bytes().decode()
            return f"https://gist.github.com/you/{new}\n"
        if args[:2] == ("gist", "edit"):
            self.gists[args[2]] = Path(args[-1]).read_bytes().decode()
            return ""
        if args[0] != "api":
            raise AssertionError(args)
        if gist not in self.gists:
            raise ical.GitHubError("gh api failed: gh: Not Found (HTTP 404)")
        if args[1:3] == ("--method", "DELETE"):
            del self.gists[gist]
            return ""
        return "you\n" if args[-1] == ".owner.login" else gist if args[-1] == ".id" else self.gists[gist]


class Publishing(Terms):
    def setUp(self):
        super().setUp()
        self.record(FALL)
        self.config = self.data / ".compendium/config.yaml"
        self.config.parent.mkdir()
        self.config.write_text("site: {port: 9000}  # ours\n", encoding="utf-8")
        self.github = GitHub()
        for patch in (mock.patch.object(ical, "gh", self.github), self.on("2030-11-01")):
            patch.start()
            self.addCleanup(patch.stop)

    def command(self, init: bool) -> str:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            ical.cmd_publish(self.data, init)
        return out.getvalue()

    def test_on_published_and_off(self):
        gist = ical.turn_on(self.data)
        self.assertEqual(
            self.config.read_text(encoding="utf-8"), f"site: {{port: 9000}}  # ours\n\ncalendar:\n  gist: {gist}\n"
        )
        self.assertIn("SUMMARY:Calculus 2\r\n", self.github.gists[gist])
        self.assertEqual(ical.raw_url(gist), f"https://gist.githubusercontent.com/you/{gist}/raw/university.ics")
        self.assertFalse(ical.publish(self.data))
        self.record(without(FALL, "last_class"))
        self.assertTrue(ical.publish(self.data))
        self.assertNotIn("SUMMARY:Calculus 2\r\n", self.github.gists[gist])
        ical.turn_off(self.data)
        self.assertEqual((self.github.gists, ical.calendar_gist(self.data)), ({}, None))
        self.assertIn("# ours", self.config.read_text(encoding="utf-8"))

    def test_the_command_sets_it_up_once(self):
        self.assertIn("Subscribe to: https://gist.githubusercontent.com/you/abc", self.command(True))
        self.assertEqual(self.command(False), "calendar unchanged\n")
        with self.assertRaisesRegex(SystemExit, "already set up: https"):
            self.command(True)

    def test_no_gist_stays_when_the_config_cannot_be_written(self):
        with (
            mock.patch.object(ical.config, "change", side_effect=ValueError("no")),
            self.assertRaisesRegex(ical.CalendarError, "^no$"),
        ):
            ical.turn_on(self.data)
        self.assertEqual(self.github.gists, {})

    def test_off_while_github_fails_changes_nothing(self):
        gist = ical.turn_on(self.data)
        self.github.down = "GitHub did not answer in time"
        with self.assertRaises(ical.GitHubError):
            ical.turn_off(self.data)
        self.assertEqual(ical.calendar_gist(self.data), gist)

    def test_off_when_the_gist_is_gone_or_anothers(self):
        gist = ical.turn_on(self.data)
        with (
            mock.patch.object(ical, "gh", side_effect=[ical.GitHubError("HTTP 404"), gist]),
            self.assertRaisesRegex(ical.GitHubError, "another GitHub account"),
        ):
            ical.turn_off(self.data)
        self.github.gists.clear()
        ical.turn_off(self.data)
        self.assertIsNone(ical.calendar_gist(self.data))

    def test_a_record_with_an_error_is_not_published(self):
        self.record(with_(SPRING, "events: ["))
        with self.assertRaisesRegex(ical.CalendarError, "Term.yaml"):
            ical.turn_on(self.data)
        self.assertEqual(self.github.calls, [])


class GitHubCommand(unittest.TestCase):
    def test_its_failures_are_told_apart(self):
        run = mock.patch.object(ical.subprocess, "run")
        for fault, said in (
            (FileNotFoundError(), "not installed"),
            (ical.subprocess.TimeoutExpired("gh", 1), "in time"),
        ):
            with run as ran, self.assertRaisesRegex(ical.GitHubError, said):
                ran.side_effect = fault
                ical.gh("auth", "token")

    def test_one_too_old_says_so_where_it_says_everything(self):
        said = ical.subprocess.CompletedProcess(
            [], 1, stdout='unknown command "token" for "gh auth"\n', stderr=""
        )  # as gh 2.4.0 does
        with (
            mock.patch.object(ical.programs, "find", return_value="/bin/gh"),
            mock.patch.object(ical.subprocess, "run", return_value=said),
        ):
            self.assertEqual(ical.gh_state(), "old")

    def test_whether_it_can_be_used(self):
        for found, fails, state in (
            (None, "", "missing"),
            ("/bin/gh", "no", "signed out"),
            ("/bin/gh", "", "ready"),
            ("/bin/gh", "GitHub's command, gh, did not run: Exec format error", "missing"),
            ("/bin/gh", 'gh auth token failed: unknown command "token" for "gh auth"', "old"),
        ):
            with (
                mock.patch.object(ical.programs, "find", return_value=found),
                mock.patch.object(ical, "gh", side_effect=ical.GitHubError(fails) if fails else None),
            ):
                self.assertEqual(ical.gh_state(), state)


class SeveralClasses(Terms):
    """Several classes of a course on one day, and classes every few weeks."""

    BUSY = (
        "Fall 2030",
        """first_class: 2030-09-02
last_class: 2030-12-06
courses:
  - code: B101
    name: Biology
    slots: ["Mon 09:00-10:00 @ 1", "Mon 14:00-16:00 @ Lab", "Thu 11:00-12:00 every 2 weeks from 2030-09-12 @ 3"]
""",
    )

    def errors(self, text: str = "") -> list[str]:
        self.record(with_(self.BUSY, text))
        return [e.split("Term.yaml: ")[-1] for e in records.check(self.folder("Fall 2030"))[1]]

    def classes(self, start: str, end: str) -> list[tuple]:
        return [
            (str(c.date), c.start)
            for c in resolve.load(self.folder("Fall 2030")).classes(resolve.date(start), resolve.date(end))
        ]

    def test_classes(self):
        self.assertEqual(self.errors(), [])
        self.assertEqual(
            self.classes("2030-09-02", "2030-09-13"),
            [
                ("2030-09-02", "09:00"),
                ("2030-09-02", "14:00"),
                ("2030-09-09", "09:00"),
                ("2030-09-09", "14:00"),
                ("2030-09-12", "11:00"),
            ],
        )
        self.assertEqual(
            [d for d, _ in self.classes("2030-09-14", "2030-10-20") if d.endswith(("19", "26", "10"))],
            ["2030-09-26", "2030-10-10"],
        )
        self.record((self.BUSY[0], self.BUSY[1].replace("from 2030-09-12", "from 2030-09-13")))
        self.assertIn("2030-09-13 is not a Thu", " ".join(records.check(self.folder("Fall 2030"))[1]))

    def test_an_exception_says_which_class_it_means(self):
        cancelled = "exceptions:\n  - {date: 2030-09-09, course: B101, kind: Cancelled%s}\n"
        self.assertIn("say which with at, the time it starts (09:00, 14:00)", self.errors(cancelled % "")[0])
        self.assertIn("no scheduled class on 2030-09-09 at 10:00", self.errors(cancelled % ', at: "10:00"')[0])
        self.assertEqual(self.errors(cancelled % ', at: "14:00"'), [])
        self.assertEqual(self.classes("2030-09-09", "2030-09-09"), [("2030-09-09", "09:00")])

    def test_a_second_class_on_a_day_needs_its_time(self):
        extra = "exceptions:\n  - {date: 2030-09-02, course: B101, kind: Extra%s}\n"
        self.assertIn("give the time of a second class", self.errors(extra % "")[0])
        self.assertIn("already has a class at that time", self.errors(extra % ", time: 15:00-17:00")[0])
        self.assertEqual(self.errors(extra % ", time: 17:00-18:00"), [])
        self.assertEqual(len(self.classes("2030-09-02", "2030-09-02")), 3)

    def test_an_assessment_in_class_is_in_one_of_them(self):
        quiz = "events:\n  - {date: 2030-09-09, scope: [B101], kind: Assessment, title: Quiz 1, in_class: true%s}\n"
        self.assertIn("give the time, within one of them", self.errors(quiz % "")[0])
        self.assertEqual(self.errors(quiz % ', time: "14:30"'), [])
        found = resolve.load(self.folder("Fall 2030")).classes(resolve.date("2030-09-09"), resolve.date("2030-09-09"))
        self.assertEqual([[e.title for e in c.assessments] for c in found], [[], ["Quiz 1"]])
        with self.on("2030-10-01"):
            self.assertEqual(ical.calendar(self.data).count("SUMMARY:Quiz 1"), 1)

    def test_a_slot_change_on_a_day_with_several(self):
        self.assertIn(
            "give all its slots",
            self.errors("changes:\n  - {date: 2030-10-07, course: B101, kind: Slot, slot: 'Mon 10:00-11:00 @ 1'}\n")[0],
        )

    def test_a_change_to_an_unknown_course_is_named(self):
        self.assertIn(
            "changes[0]: B999 is not a course taken this term",
            self.errors("changes:\n  - {date: 2030-10-07, course: B999, kind: Dropped}\n")[0],
        )


class New(Terms):
    """What compendium new lists."""

    def put(self, rel: str) -> Path:
        path = self.data / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
        return path

    def listed(self) -> list[str]:
        out = io.StringIO()
        with self.on("2030-10-01"), contextlib.redirect_stdout(out):
            inbox.main([str(self.data)])
        return out.getvalue().splitlines()

    def test_what_is_waiting(self):
        self.record(FALL)
        (self.data / ".compendium").mkdir()
        self.assertEqual(self.listed(), ["nothing new"])
        for name in (
            "Biology 10.jpg",
            "Biology 9.jpg",
            "Slides/Week 1.pptx",
            "~$Week 1.pptx",
            ".DS_Store",
            "desktop.ini",
            "x.crdownload",
        ):
            self.put(f"Inbox/{name}")
        course = "Terms/01. Fall 2030/" + next(iter(resolve.load(self.folder("Fall 2030")).courses.values())).folder
        self.put(f"{course}/Materials/Originals/Week 2.pdf")
        self.assertEqual(
            self.listed(),
            [
                "In the Inbox (3):",
                "  Biology 9.jpg",
                "  Biology 10.jpg",
                "  Slides/Week 1.pptx",
                "Materials without a text version (1):",
                f"  {course}/Materials/Originals/Week 2.pdf",
            ],
        )
        with mock.patch.object(inbox, "arrived", return_value=0):
            self.assertEqual(len(self.listed()), 4)  # an original left unconverted is not new for ever

    def begin(self):
        """In a compendium folder: a command's output, and the path of filed notes."""
        self.record(FALL)
        (self.data / ".compendium").mkdir()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.data)

        def run(command, *args: str) -> str:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                command(list(args))
            return out.getvalue().strip()

        return run, self.put("Terms/01. Fall 2030/Biology/Class Notes/Originals/2030-09-04.pdf").relative_to(
            self.data
        ).as_posix()

    def test_a_batch_can_be_of_some_of_the_files(self):
        run, _ = self.begin()
        for name in ("Scan.pdf", "Week 1/a.jpg", "Week 1/b.jpg", "Week 10.pdf"):
            self.put(f"Inbox/{name}")
        with self.assertRaisesRegex(SystemExit, "Other.pdf not in Inbox/"):
            run(inbox.start, "Inbox/Scan.pdf", "Inbox/Other.pdf")
        self.assertEqual(inbox.batches(self.data), [])
        self.assertEqual(
            run(inbox.start, "Inbox/Week 1", "Week 1/a.jpg").splitlines(), ["Inbox/Week 1/a.jpg", "Inbox/Week 1/b.jpg"]
        )
        self.assertEqual(run(inbox.start, str(self.data / "Inbox/Scan.pdf")), "Inbox/Scan.pdf")

    def test_a_batch_says_what_became_of_each_file(self):
        run, notes = self.begin()
        self.assertEqual(run(inbox.start), "nothing in the Inbox")
        for name in ("Scan.pdf", "Week 1/1.jpg", "Week 1/2.jpg", "What.pdf", "Other.pdf"):
            self.put(f"Inbox/{name}")
        run(inbox.start)
        self.put("Inbox/Late.pdf")
        for refused in (("Scan.pdf", "Nowhere.pdf"), ("Scan.pdf", "Inbox/What.pdf"), ("Late.pdf", notes)):
            with self.assertRaises(SystemExit):
                inbox.done(list(refused))
        self.assertTrue((self.data / "Inbox/Scan.pdf").is_file())
        self.assertEqual(run(inbox.done, "Scan.pdf", notes), "1 file done, 4 to go")
        self.assertEqual(run(inbox.done, "Inbox/Week 1", notes), "2 files done, 2 to go")
        self.assertEqual(run(inbox.left, "What.pdf", "Which course is it for?"), "1 to go")
        self.assertEqual(sorted(p.name for p in (self.data / "Inbox").iterdir()), ["Late.pdf", "Other.pdf", "What.pdf"])
        items = inbox.batches(self.data)[0].items
        self.assertEqual(
            [(i.file, i.became, i.left) for i in items],
            [
                ("Other.pdf", [], ""),
                ("Scan.pdf", [notes], ""),
                ("Week 1/1.jpg", [notes], ""),
                ("Week 1/2.jpg", [notes], ""),
                ("What.pdf", [], "Which course is it for?"),
            ],
        )

    def test_a_file_that_took_the_name_of_a_finished_one_stays(self):
        run, notes = self.begin()
        self.put("Inbox/Scan.pdf")
        run(inbox.start)
        (self.data / "Inbox/Scan.pdf").unlink()  # moved to its course
        self.put("Inbox/Scan.pdf").write_text("another", encoding="utf-8")
        self.assertIn("so it stays", run(inbox.done, "Inbox/Scan.pdf", notes))
        run(inbox.done, "Inbox/Scan.pdf", notes)
        self.assertEqual((self.data / "Inbox/Scan.pdf").read_text(encoding="utf-8"), "another")

    def test_the_names_of_a_batch_are_paths_from_the_data_folder(self):
        run, notes = self.begin()
        for name in ("a.jpg", "Inbox/a.jpg"):
            self.put(f"Inbox/{name}")
        self.assertEqual(run(inbox.start).splitlines(), ["Inbox/a.jpg", "Inbox/Inbox/a.jpg"])
        run(inbox.done, "Inbox/Inbox/a.jpg", notes)
        self.assertEqual([f.name for f in (self.data / "Inbox").iterdir()], ["a.jpg"])

    def test_the_last_batch_started_is_the_latest(self):
        run, notes = self.begin()
        for name in ("One.pdf", "Two.pdf", "Three.pdf"):
            self.put(f"Inbox/{name}")
            run(inbox.start)
            run(inbox.done, f"Inbox/{name}", notes)
        self.assertEqual(
            [[i.file for i in b.items] for b in inbox.batches(self.data)], [["Three.pdf"], ["Two.pdf"], ["One.pdf"]]
        )

    def test_commands_at_the_same_time_are_all_recorded(self):
        run, notes = self.begin()
        names = [f"{n}.pdf" for n in range(12)]
        for name in names:
            self.put(f"Inbox/{name}")
        run(inbox.start)
        with contextlib.redirect_stdout(io.StringIO()), ThreadPoolExecutor(12) as threads:
            list(threads.map(lambda name: inbox.done([f"Inbox/{name}", notes]), names))
        self.assertTrue(all(i.became for i in inbox.batches(self.data)[0].items))


class Notes(Terms):
    """What is filed of each class, those the user did not attend among them."""

    def classes(self, exceptions: str, *files: str, record=FALL) -> list[str]:
        """The status and notes of the classes of 2 to 9 September, with these note files."""
        self.record(with_(record, f"exceptions:\n{exceptions}"))
        self.term = self.folder("Fall 2030")
        for name in files:
            folder = self.term / "Calculus 2/Class Notes" / ("Transcribed" if name.endswith(".md") else "Originals")
            folder.mkdir(exist_ok=True)
            (folder / name).touch()
        out = self.run_command(resolve.main, "classes", "--from", "2030-09-02", "--to", "2030-09-09")
        return [" | ".join(line.split(" | ")[3:]) for line in out.splitlines()]

    def run_command(self, main, command: str, *args: str, at: tuple[str, str] = ("2030-09-10", "12:00")) -> str:
        out = io.StringIO()
        with self.on(*at), contextlib.redirect_stdout(out):
            main([command, str(self.term), *args])
        return out.getvalue()

    MISSED = "  - {date: 2030-09-04, course: M201, kind: Missed}\n"

    def test_without_notes(self):
        self.assertEqual(self.classes(self.MISSED, "2030-09-02.md"), ["transcript", "missed", "no notes filed"])
        self.assertEqual(self.classes("  []\n", "2030-09-04.md"), ["no notes filed", "transcript", "no notes filed"])

    def test_notes_of_any_format_and_of_a_topic(self):
        self.assertEqual(
            self.classes("  []\n", "2030-09-02.docx", "2030-09-04.txt", "Limits.pdf")[:2], ["not transcribed"] * 2
        )
        self.assertEqual(
            [Path(f).name for f in self.run_command(records.main, "backlog").splitlines()],
            ["2030-09-02.docx", "2030-09-04.txt", "Limits.pdf"],
        )

    def test_with_someone_elses_notes(self):
        self.assertEqual(self.classes(self.MISSED, "2030-09-04_Sam.pdf")[1], "not transcribed | missed | notes by Sam")
        self.assertEqual(
            self.classes(self.MISSED, "2030-09-04_Sam.pdf", "2030-09-04_Sam.md")[1],
            "transcript | missed | notes by Sam",
        )

    def test_notes_of_several_writers(self):
        self.assertEqual(
            self.classes("  []\n", "2030-09-04.md", "2030-09-04_Sam.md", "2030-09-04_External.md")[1],
            "transcript | notes by the user and someone else and Sam",
        )

    def test_with_what_the_class_held(self):
        nothing_new = self.MISSED + "  - {date: 2030-09-04, course: M201, kind: No new material}\n"
        self.assertEqual(self.classes(nothing_new)[1], "no new material | missed")
        self.assertEqual(records.check(self.term)[1], [])
        none_coming = self.MISSED + "  - {date: 2030-09-04, course: M201, kind: No notes}\n"
        self.assertEqual(self.classes(none_coming)[1], "no notes | missed")
        self.assertEqual(records.check(self.term)[1], [])

    def test_a_class_is_without_notes_only_once_it_is_over(self):
        self.classes("  []\n", "2030-09-02.pdf")
        for time, status in (("10:29", "upcoming"), ("10:30", "no notes filed")):
            with self.subTest(time=time):
                self.assertIn(
                    status, self.run_command(resolve.main, "classes", "--from", "2030-09-04", at=("2030-09-04", time))
                )

    def test_two_records_of_what_a_class_held_conflict(self):
        entry = "  - {date: 2030-09-04, course: M201, kind: %s}\n"
        self.classes(entry % "No new material" + entry % "No notes")
        self.assertIn("conflicting exception", " ".join(records.check(self.term)[1]))

    def test_notes_of_a_day_without_a_class(self):
        self.classes(self.MISSED, "2030-09-03.pdf", "2030-09-04_Sam.pdf", "Limits.pdf")
        self.assertEqual(
            self.run_command(records.main, "check"),
            "ok\nwarning: M201 has no class on Tue 2030-09-03, but has notes of that date: 2030-09-03.pdf\n",
        )
        self.assertIn("2030-09-04_Sam.pdf", self.run_command(records.main, "backlog"))


if __name__ == "__main__":
    unittest.main()
