"""Tests of the form of a term: what it writes in Term.yaml, and what it does to the folders."""

import datetime as dt
import json
import re
import unicodedata
from html import unescape
from pathlib import Path
from typing import ClassVar
from unittest import mock

from compendium import agents, inbox, materials, records, resolve, term_edit
from compendium.library import addresses, photos, readings
from tests.test_forms import Forms

TERM = """# Format: compendium skill
name: Spring 2030  # as the university writes it
number: 2
first_class: 2030-01-07
last_class: 2030-04-19

courses:
  # the hard one
  - code: CHEM204
    name: Physical Chemistry
    teacher: Dr. A  # ask by email
    slots:
      - Mon 09:00-10:30 @ S2.14
      - Wed 09:00-10:30 @ S2.14
  - {code: BIOL210, name: Cell Biology, slots: [Tue 11:00-12:30 @ N101, Fri 14:00-16:00 every 2 weeks from 2030-01-18 @ Lab 4]}
  - {code: ECON101, name: Economics, slots: [Mon 15:00-16:30 @ Hall B]}
events:
  - {date: 2030-02-04, scope: [CHEM204], kind: Assessment, title: Quiz 1, in_class: true}
  - {date: 2030-03-12, scope: [CHEM204, BIOL210], kind: Exam, title: Midterm, time: 10:00-12:00}
exceptions:
  - {date: 2030-01-14, course: CHEM204, kind: Missed}
"""
DAY = dt.date(2030, 2, 6)  # a Wednesday


class Terms(Forms):
    def setUp(self):
        super().setUp()
        self.term = self.data / "Terms/02. Spring 2030"
        self.term.mkdir(parents=True)
        (self.term / "Term.yaml").write_text(TERM, encoding="utf-8")
        for name in ("Physical Chemistry", "Cell Biology", "Economics"):
            (self.term / name / "Class Notes/Transcribed").mkdir(parents=True)
            (self.term / name / "Class Notes/Transcribed/.gitkeep").touch()
        self.write(
            "Physical Chemistry/Class Notes/Transcribed/2030-01-07.md",
            '---\ntitle: Rates\nsource: "Physical Chemistry/Class Notes/Originals/2030-01-07.pdf"\n---\n\nsource: Physical Chemistry/x\n',
        )
        self.write(
            "Cell Biology/Materials/Transcribed/Slides/One.md",
            "---\nsource: Cell Biology/Materials/Originals/Slides/One.pdf\n---\n",
        )
        self.today(DAY)
        self.assertEqual(records.check(self.term)[1], [])

    def write(self, name, text):
        path = self.term / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def today(self, day):
        patch = mock.patch.object(resolve, "now_in", lambda data: dt.datetime.combine(day, dt.time(8, 30)))
        patch.start()
        self.addCleanup(patch.stop)
        now = mock.patch.object(addresses.Addresses, "now", dt.datetime.combine(day, dt.time(8, 30)))
        now.start()
        self.addCleanup(now.stop)

    def form(self, path="/edit/spring-2030"):
        """What the page sends when nothing is touched."""
        page = self.get(path)[1]
        data = json.loads(unescape(re.search(r'data-term="([^"]*)"', page)[1]))

        def value(name):
            return (
                re.search(rf'name="{name}" value="([^"]*)"', page)
                or re.search(rf'name="{name}".*?<option value="(\d*)" selected', page)
            )[1]

        return {n: value(n) for n in ("name", "number", "first", "last")} | {
            "version": data["version"],
            "today": data["today"],
            "courses": [
                {
                    "was": c["code"],
                    "code": c["code"],
                    "name": c["name"],
                    "since": "",
                    "dropped": c["dropped"],
                    "unplanned": [],
                    "times": [t | {"was": n, "gone": False, "since": ""} for n, t in enumerate(c["times"])],
                }
                for c in data["courses"]
            ],
        }

    def save(self, sent, status=200, path="/edit/spring-2030"):
        found, reply = self.post(path, sent)
        self.assertEqual(found, status, reply)
        for folder in (self.data / "Terms").iterdir():
            self.assertEqual(records.check(folder)[1], [])
        return reply

    def record(self):
        return resolve.read(next((self.data / "Terms").glob("02.*")) / "Term.yaml")

    def test_the_same_again_changes_nothing(self):
        self.assertEqual(self.save(self.form()), {"go": "/"})
        self.assertEqual((self.term / "Term.yaml").read_text(encoding="utf-8"), TERM)

    def new(self, name, code="NEW"):
        return {"was": "", "code": code, "name": name, "since": "", "dropped": "", "unplanned": [], "times": []}

    def test_a_page_left_open_until_a_planned_change_has_come(self):
        text = TERM.replace(
            "events:\n",
            "changes:\n  - {date: 2030-02-07, course: ECON101, kind: Slots, slots: [Thu 15:00-16:30 @ New]}\nevents:\n",
            1,
        )
        (self.term / "Term.yaml").write_text(text, encoding="utf-8")
        sent = self.form()
        sent["courses"][1]["name"] = "Cell Biology 2"
        self.today(dt.date(2030, 2, 8))
        self.save(sent)
        self.assertEqual(
            self.record()["changes"],
            [{"date": "2030-02-07", "course": "ECON101", "kind": "Slots", "slots": ["Thu 15:00-16:30 @ New"]}],
        )

    def test_a_course_no_folder_can_be_made_for(self):
        (self.term / "Statistics").write_text("mine", encoding="utf-8")
        (self.term / "Économie").mkdir()
        for name, why in (
            ("প্রাণরসায়ন " * 10, "too long"),
            ("CON", "cannot name"),
            ("aux.b", "cannot name"),
            ("Statistics", "already a file"),
        ):
            sent = self.form()
            sent["courses"].append(self.new(name.strip()))
            self.assertIn(why, self.save(sent, 422)["error"])
        sent = self.form()
        sent["courses"] += [self.new("Économie", "A"), self.new(unicodedata.normalize("NFD", "Économie"), "B")]
        self.assertIn("Économie", unicodedata.normalize("NFC", self.save(sent, 422)["error"]))
        sent = self.form()
        sent["courses"].append(self.new("History"))
        with (
            mock.patch.object(Path, "touch", side_effect=OSError(28, "No space left on device")),
            mock.patch("traceback.print_exc"),
        ):
            self.assertIn("No space left", self.save(sent, 500)["error"])
        self.assertEqual(
            (self.text("Terms/02. Spring 2030/Term.yaml"), (self.term / "History").exists()), (TERM, False)
        )

    def renamed(self):
        sent = self.form()
        sent |= {"name": "Winter 2030"}
        sent["courses"][0]["name"], sent["courses"][2]["name"] = "Phys Chem", "Money"
        return sent

    def files(self):
        return {p.relative_to(self.data).as_posix() for p in self.data.rglob("*") if p.is_file()}

    def test_a_renaming_that_is_cut_off_is_undone_or_finished(self):
        class Killed(BaseException):
            pass

        before, real = self.files(), Path.rename
        for left in range(4):  # renamings before it is cut off
            count = [left]

            def rename(a, b, count=count):
                if not count[0]:
                    raise Killed
                count[0] -= 1
                return real(a, b)

            with (
                self.subTest(left=left),
                mock.patch.object(Path, "rename", rename),
                mock.patch.object(term_edit, "undo", side_effect=Killed),
                mock.patch.object(term_edit, "follow", side_effect=Killed),
                self.assertRaises(Killed),
            ):
                self.save(self.renamed())
            self.assertTrue(term_edit.recover(self.data))
            self.assertFalse(term_edit.recover(self.data))
            if left < 3:
                self.assertEqual((self.files(), self.text("Terms/02. Spring 2030/Term.yaml")), (before, TERM))
        now = self.data / "Terms/02. Winter 2030"
        self.assertEqual((records.check(now)[1], self.term.exists()), ([], False))
        self.assertIn(
            'source: "Phys Chem/', (now / "Phys Chem/Class Notes/Transcribed/2030-01-07.md").read_text(encoding="utf-8")
        )

    def test_undoing_goes_on_after_a_folder_that_is_in_use(self):
        real, count = Path.rename, []

        def rename(a, b):
            count.append(b.name)
            if len(count) in (3, 4):
                raise PermissionError(13, "in use")
            return real(a, b)

        with mock.patch.object(Path, "rename", rename):
            self.assertIn("could not be renamed", self.save_any(self.renamed()))
        self.assertTrue((self.term / "Physical Chemistry").is_dir())
        self.assertIn("Reload the page", self.save(self.form(), 422)["error"])  # the rest is undone first
        self.assertTrue((self.term / "Economics").is_dir())
        self.save(self.form())

    def save_any(self, sent):
        return self.post("/edit/spring-2030", sent)[1].get("error", "")

    def test_one_note_that_cannot_be_read_does_not_stop_the_others(self):
        (self.term / "Physical Chemistry/Class Notes/Transcribed/2029-01-01.md").symlink_to("nowhere.md")
        self.save(self.renamed())
        self.assertIn(
            'source: "Phys Chem/', self.text("Terms/02. Winter 2030/Phys Chem/Class Notes/Transcribed/2030-01-07.md")
        )

    def test_a_list_of_sources_follows_a_rename(self):
        old = "Physical Chemistry/Class Notes/Originals/2030-01-09"
        for day, listed in (
            ("09", f'["{old}.pdf", {old} (External).pdf]'),
            ("10", f"[\n  {old}.pdf,\n  '{old} (External).pdf'\n]"),
            ("11", f"\n- {old}.pdf\n\n# and\n- {old} (External).pdf"),
            ("12", f"[\n{old}.pdf,\n{old} (External).pdf\n]"),
        ):
            self.write(
                f"Physical Chemistry/Class Notes/Transcribed/2030-01-{day}.md",
                f"---\nsource: {listed}\ntitle: T\n---\n",
            )
        self.save(self.renamed())
        new = old.replace("Physical Chemistry", "Phys Chem")
        for day in ("09", "10", "11", "12"):
            path = self.data / f"Terms/02. Winter 2030/Phys Chem/Class Notes/Transcribed/2030-01-{day}.md"
            self.assertEqual(
                materials.text_version(path)[0], {"source": [f"{new}.pdf", f"{new} (External).pdf"], "title": "T"}
            )

    def test_classes_stay_in_the_order_they_are_written(self):
        wed, mon = "      - Wed 09:00-10:30 @ S2.14  # bring the lab coat\n", "      - Mon 09:00-10:30 @ S2.14\n"
        (self.term / "Term.yaml").write_text(
            TERM.replace(mon + wed.replace("  # bring the lab coat", ""), wed + mon), encoding="utf-8"
        )
        sent = self.form()
        sent["courses"][0]["times"].append(
            {"days": [4], "start": "12:00", "end": "13:00", "room": "", "was": None, "gone": False, "since": ""}
        )
        self.save(sent)
        self.assertIn(wed + mon + "      - Fri 12:00-13:00\n", self.text("Terms/02. Spring 2030/Term.yaml"))

    def test_materials_that_are_a_link_are_kept(self):
        elsewhere = self.data / "Slides"
        elsewhere.mkdir()
        (elsewhere / "One.pdf").touch()
        (self.term / "Economics/Materials").symlink_to(elsewhere)
        self.assertFalse(
            next(c for c in term_edit.view(resolve.load(self.term), self.record(), DAY) if c["code"] == "ECON101")[
                "unused"
            ]
        )

    def test_a_class_moves_from_a_day_or_from_the_start(self):
        sent = self.form()
        self.assertEqual(
            sent["courses"][0]["times"],
            [{"days": [0, 2], "start": "09:00", "end": "10:30", "room": "S2.14", "was": 0, "gone": False, "since": ""}],
        )
        sent["courses"][0]["times"][0] |= {"days": [1, 2], "since": "2030-02-12"}
        self.save(sent)
        text = (self.term / "Term.yaml").read_text(encoding="utf-8")
        for line in TERM.splitlines():
            self.assertIn(line, text)
        change = {
            "date": "2030-02-12",
            "course": "CHEM204",
            "kind": "Slots",
            "slots": ["Tue 09:00-10:30 @ S2.14", "Wed 09:00-10:30 @ S2.14"],
        }
        self.assertEqual(self.record()["changes"], [change])
        # Until then the form shows the classes of today, and the change as one to come, which can be taken out.
        page = self.get("/edit/spring-2030")[1]
        self.assertIn("Tue, Wed 09:00–10:30, S2.14", page)
        sent = self.form()
        self.assertEqual(sent["courses"][0]["times"][0]["days"], [0, 2])
        sent["courses"][0]["unplanned"] = ["2030-02-12"]
        self.save(sent)
        self.assertEqual(self.record().get("changes"), [])

    def test_from_the_start_takes_the_place_of_earlier_changes(self):
        sent = self.form()
        sent["courses"][2]["times"][0] |= {"days": [3], "since": "2030-01-20"}
        self.save(sent)
        sent = self.form()
        self.assertEqual(sent["courses"][2]["times"][0]["days"], [3])
        sent["courses"][2]["times"][0] |= {"room": "Hall C"}
        self.save(sent)
        self.assertEqual(
            (self.record()["courses"][2]["slots"], self.record()["changes"]), (["Thu 15:00-16:30 @ Hall C"], [])
        )

    def test_other_classes_of_the_course_keep_their_past(self):
        now = [resolve.slot("Wed 09:00-10:00 @ A"), resolve.slot("Fri 09:00-10:00 @ A")]
        then = [resolve.slot("Mon 09:00-10:00 @ A"), now[1]]
        start, day = term_edit.START, dt.date(2030, 1, 21)
        new = [resolve.slot("Fri 09:00-10:00 @ B")]
        self.assertEqual(
            term_edit.reshaped([(start, then), (day, now)], DAY, [([now[1]], new, start)], "X"),
            [(start, [then[0], *new]), (day, [now[0], *new])],
        )

    def test_a_slot_every_few_weeks_stays(self):
        sent = self.form()
        self.assertIn("Every 2 weeks from Fri 18 Jan, 14:00–16:00, Lab 4", self.get("/edit/spring-2030")[1])
        sent["courses"][1]["times"][0] |= {"gone": True, "since": "2030-02-10"}
        self.save(sent)
        self.assertEqual(
            self.record()["changes"][0]["slots"], ["Fri 14:00-16:00 every 2 weeks from 2030-01-18 @ Lab 4"]
        )

    def test_a_course_without_classes_from_a_day(self):
        sent = self.form()
        sent["courses"][2]["times"][0] |= {"gone": True, "since": "2030-02-10"}
        self.save(sent)
        self.assertEqual(
            self.record()["changes"], [{"date": "2030-02-10", "course": "ECON101", "kind": "Slots", "slots": []}]
        )

    def test_what_is_recorded_of_a_class_keeps_it_where_it_is(self):
        sent = self.form()
        sent["courses"][0]["times"][0]["days"] = [1, 2]
        self.assertIn("“Quiz 1” on Mon 4 Feb 2030, which would no longer fit", self.save(sent, 422)["error"])
        self.assertEqual((self.term / "Term.yaml").read_text(encoding="utf-8"), TERM)

    def test_a_coming_quiz_stays_on_its_day(self):
        self.today(dt.date(2030, 1, 16))
        sent = self.form()
        sent["courses"][0]["times"][0] |= {"days": [1, 2], "since": "2030-01-16"}
        self.save(sent)
        self.assertEqual(
            self.record()["events"][0],
            {"date": "2030-02-04", "scope": ["CHEM204"], "kind": "Assessment", "title": "Quiz 1"},
        )

    def test_dropping_keeps_everything_and_hides_what_is_after(self):
        sent = self.form()
        sent["courses"][0]["dropped"] = "2030-02-01"
        self.save(sent)
        self.assertEqual(self.record()["changes"], [{"date": "2030-02-01", "course": "CHEM204", "kind": "Dropped"}])
        self.assertEqual(len(self.record()["events"]), 2)
        term = resolve.load(self.term)
        self.assertEqual([(e.title, e.scope) for e in term.events], [("Midterm", ["BIOL210"])])
        self.assertIn("Dropped 1 Feb", self.get("/")[1])
        sent = self.form()
        self.assertEqual(sent["courses"][0]["dropped"], "2030-02-01")
        sent["courses"][0]["dropped"] = ""
        self.save(sent)
        self.assertEqual([e.title for e in resolve.load(self.term).events], ["Quiz 1", "Midterm"])

    def test_courses_come_and_go(self):
        sent = self.form()
        self.assertEqual(
            [c["unused"] for c in term_edit.view(resolve.load(self.term), self.record(), DAY)], [False, False, True]
        )
        del sent["courses"][2]
        sent["courses"] += [
            {
                "code": " STAT 115 ",
                "name": "Statistics",
                "since": "2030-02-06",
                "dropped": "",
                "times": [{"was": None, "days": [2], "start": "13:00", "end": "14:30", "room": ""}],
            },
            {"code": "", "name": "Organic Chemistry", "since": "", "dropped": "", "times": []},
            {
                "code": "",
                "name": "",
                "since": "",
                "dropped": "",
                "times": [{"was": None, "days": [], "start": "", "end": "", "room": ""}],
            },
        ]
        self.save(sent)
        self.assertFalse((self.term / "Economics").exists())
        self.assertTrue((self.term / "Statistics/Class Notes/Transcribed/.gitkeep").is_file())
        self.assertEqual(
            self.record()["courses"][2:],
            [
                {"code": "STAT115", "name": "Statistics", "slots": ["Wed 13:00-14:30"]},
                {"code": "ORGACHEM", "name": "Organic Chemistry"},
            ],
        )
        self.assertEqual(self.record()["changes"], [{"date": "2030-02-06", "course": "STAT115", "kind": "Added"}])
        sent = self.form()
        del sent["courses"][0]
        self.assertIn("cannot be deleted", self.save(sent, 422)["error"])

    def test_renaming_moves_the_folders_and_what_names_them(self):
        report = inbox.Batch(
            self.data / inbox.REPORTS / "2030-01-07 120000.yaml",
            dt.datetime(2030, 1, 7),
            [
                inbox.Item(
                    "a.pdf", "x", ["Terms/02. Spring 2030/Physical Chemistry/Class Notes/Originals/2030-01-07.pdf"]
                )
            ],
        )
        report.save()
        sent = self.form()
        sent["name"] = "Hilary 2030"
        sent["courses"][0] |= {"code": "CHEM999", "name": "Physical Chemistry: 1"}
        sent["courses"][1]["name"], sent["courses"][2]["name"] = "Economics", "Economics 2"
        with mock.patch.object(self.lib.ask, "busy", lambda: True):
            self.assertIn("nothing can be renamed now", self.save(sent, 422)["error"])
        self.assertTrue(self.term.is_dir())
        self.save(sent)
        term = self.data / "Terms/02. Hilary 2030"
        self.assertEqual(
            sorted(f.name for f in term.iterdir()), ["Economics", "Economics 2", "Physical Chemistry - 1", "Term.yaml"]
        )
        self.assertEqual(self.record()["events"][1]["scope"], ["CHEM999", "BIOL210"])
        self.assertEqual(self.record()["exceptions"][0]["course"], "CHEM999")
        self.assertEqual(
            (term / "Physical Chemistry - 1/Class Notes/Transcribed/2030-01-07.md").read_text(encoding="utf-8"),
            '---\ntitle: Rates\nsource: "Physical Chemistry - 1/Class Notes/Originals/2030-01-07.pdf"\n---\n\nsource: Physical Chemistry/x\n',
        )
        self.assertIn(
            'source: "Economics/Materials/Originals/Slides/One.pdf"',
            (term / "Economics/Materials/Transcribed/Slides/One.md").read_text(encoding="utf-8"),
        )
        self.assertEqual(
            inbox.batches(self.data)[0].items[0].became,
            ["Terms/02. Hilary 2030/Physical Chemistry - 1/Class Notes/Originals/2030-01-07.pdf"],
        )

    def test_a_failed_rename_leaves_everything_as_it_was(self):
        sent, rename = self.form(), Path.rename
        sent["name"], sent["courses"][0]["name"] = "Hilary 2030", "Thermodynamics"

        def fails(path, to):
            if Path(to).name == "02. Hilary 2030":
                raise PermissionError
            return rename(path, to)

        with mock.patch.object(Path, "rename", fails):
            self.assertIn("could not be renamed", self.save(sent, 422)["error"])
        self.assertTrue((self.term / "Physical Chemistry").is_dir())
        self.assertEqual((self.term / "Term.yaml").read_text(encoding="utf-8"), TERM)

    def test_what_does_not_fit_is_refused(self):
        def said(change):
            sent = self.form()
            change(sent, sent["courses"])
            return self.save(sent, 422)["error"]

        for change, part in (
            (lambda s, c: s.update(last="2030-01-01"), "must be after the first"),
            (lambda s, c: s.update(first=""), "first day of classes is missing"),
            (lambda s, c: s.update(name=" "), "name is missing"),
            (lambda s, c: c[0].update(name=""), "name of CHEM204 is missing"),
            (lambda s, c: c[0].update(code="BIOL210"), "Two courses have the code BIOL210"),
            (lambda s, c: c[0].update(name="cell biology"), "Cell Biology"),
            (lambda s, c: c[0]["times"][0].update(end="08:00"), "must end after it starts"),
            (lambda s, c: c[0]["times"][0].update(start="soon"), "start and end of each class"),
            (lambda s, c: c[0]["times"][0].update(days=[]), "Choose the days"),
            (lambda s, c: c[0].update(dropped="2031-01-01"), "not between"),
            (lambda s, c: s.update(version="old"), "Reload"),
            (lambda s, c: s.update(number="x"), "couldn’t read the request"),
            (lambda s, c: s.update(first="2030-02-05"), "would no longer fit"),
        ):
            self.assertIn(part, said(change))
        for change, at in (
            (lambda s, c: s.update(first=""), "first"),
            (lambda s, c: s.update(last="2030-01-01"), "last"),
            (lambda s, c: c[0].update(code="BIOL210"), "code:BIOL210"),
            (lambda s, c: c[0].update(name="cell biology"), "name:Cell Biology"),
        ):
            sent = self.form()
            change(sent, sent["courses"])
            self.assertEqual(self.save(sent, 422)["at"], at)
        self.assertEqual((self.term / "Term.yaml").read_text(encoding="utf-8"), TERM)

    def test_a_new_term(self):
        sent = self.form("/new")
        self.assertEqual((sent["number"], sent["courses"]), ("3", []))
        sent |= {
            "name": "Fall 2030",
            "first": "2030-09-02",
            "courses": [
                {
                    "code": "BIO 1",
                    "name": "Biology",
                    "since": "",
                    "dropped": "",
                    "times": [{"was": None, "days": [4, 0], "start": "09:00", "end": "10:00", "room": "Main: 2"}],
                }
            ],
        }
        self.assertEqual(self.save(sent, path="/new"), {"go": "/fall-2030/"})
        self.assertEqual(
            resolve.read(self.data / "Terms/03. Fall 2030/Term.yaml"),
            {
                "name": "Fall 2030",
                "number": "3",
                "first_class": "2030-09-02",
                "courses": [
                    {
                        "code": "BIO1",
                        "name": "Biology",
                        "slots": ["Mon 09:00-10:00 @ Main: 2", "Fri 09:00-10:00 @ Main: 2"],
                    }
                ],
            },
        )
        self.assertIn("already", self.save(sent, 422, "/new")["error"])
        sent |= {"name": "Winter 2031", "number": "4", "courses": []}
        self.save(sent, path="/new")
        page = self.get("/edit/winter-2031")[1]
        self.assertIn(">4th<", page)
        self.assertNotIn(">3rd<", page)

    def test_the_first_term_and_the_universitys_word(self):
        import shutil

        shutil.rmtree(self.data / "Terms")
        (self.data / "Degree.yaml").write_text(self.text("Degree.yaml") + "term: quarter\n", encoding="utf-8")
        page = self.get("/new")[1]
        for part in ("New quarter", "Quarter of your degree", '<option value="">Choose</option>', "Create quarter"):
            self.assertIn(part, page)
        self.assertEqual(
            self.post("/new", {"name": "Q1", "number": "", "first": "2030-01-07", "last": "", "courses": []}),
            (422, {"error": "Choose which quarter of your degree this is.", "at": "number"}),
        )

    def test_an_address_without_a_term(self):
        self.assertEqual(self.get("/edit/nowhere")[0], 404)
        self.assertEqual(self.post("/edit/nowhere", self.form())[0], 404)

    def test_a_term_without_dates(self):
        self.write(
            "../01. Fall 2029/Term.yaml",
            "name: Fall 2029\nnumber: 1\ncourses:\n  - {code: A1, name: Algebra, grade: A}\n",
        )
        self.write("../01. Fall 2029/Algebra/Class Notes/Transcribed/.gitkeep", "")
        (self.data / "Degree.yaml").write_text(
            self.text("Degree.yaml") + "grades:\n  - {grade: A, points: '4.0'}\n", encoding="utf-8"
        )
        sent = self.form("/edit/fall-2029")
        sent["courses"][0]["name"] = "Linear Algebra"
        self.save(sent, path="/edit/fall-2029")
        self.assertTrue((self.data / "Terms/01. Fall 2029/Linear Algebra").is_dir())


class Timetable(Forms):
    GOOD: ClassVar[dict] = {
        "courses": [
            {
                "code": "BIO 1",
                "name": "Biology",
                "times": [{"days": ["Fri", "Mon"], "start": "09:00", "end": "10:00", "room": ""}],
            }
        ]
    }

    def read(self, replies, **sent):
        asked = []

        def reply(turn):
            asked.append(turn)
            found = replies.pop(0)
            if isinstance(found, Exception):
                raise found
            return found(turn) if callable(found) else found

        with mock.patch.object(agents, "reply", reply):
            status, said = self.post(
                "/_library/read/timetable", {"key": "a" * 32, "text": "Mon 9", "photos": [], "agent": "claude"} | sent
            )
        return status, said, asked

    def test_what_it_says(self):
        status, said, asked = self.read([self.GOOD])
        self.assertEqual((status, said["courses"][0]["times"][0]["days"]), (200, [0, 4]))
        self.assertIn("Mon 9", asked[0].text)

    def test_a_wrong_reply_is_sent_back_twice_at_most(self):
        bad = json.loads(json.dumps(self.GOOD).replace("10:00", "8 am"))
        _status, said, asked = self.read([None, bad, self.GOOD])
        self.assertEqual((said["courses"][0]["code"], len(asked)), ("BIO1", 3))
        self.assertIn("'09:00' to '8 am' is not a start and a later end", asked[2].text)
        self.assertEqual(self.read([bad, bad, bad])[1], {"none": True})
        self.assertEqual(self.read([{"courses": []}])[1], {"none": True})

    def test_an_agent_that_stops(self):
        self.assertIn(
            "stopped before it had read your timetable",
            self.read([agents.Failed("Claude Code ended unexpectedly. Try asking again.")])[1]["error"],
        )
        self.assertIn(
            "stopped before it had read your timetable",
            self.read([agents.Failed("OpenCode kept trying what was not allowed. Try asking in another way.")])[1][
                "error"
            ],
        )
        self.assertEqual(
            self.read([agents.Failed("Sign in to Claude Code: run `x`.")])[1]["error"],
            "Sign in to Claude Code: run `x`.",
        )

    def test_stopping(self):
        def reply(turn):
            self.post("/_library/read/timetable", {"stop": "a" * 32})
            self.assertTrue(turn.stopped)
            return None

        self.assertEqual(self.read([reply])[1], {"none": True})
        self.assertEqual(self.lib.readings.turns, {})

    def test_only_its_own_photos(self):
        self.assertEqual(self.read([], photos=["../../Degree.yaml"])[0], 400)
        self.assertEqual(self.read([], text=" ")[0], 400)
        name = "0" * 32 + ".jpg"
        (photos.folder(self.data) / name).write_bytes(b"x")
        self.assertEqual(
            self.read([self.GOOD], text="", photos=[name])[2][0].pictures, (self.data / photos.FOLDER / name,)
        )

    def test_a_reply_takes_no_tools(self):
        args = agents.claude_reply_args("x", readings.TIMETABLE, "", "")
        self.assertEqual(args[args.index("--tools") + 1], "")
        self.assertNotIn("--allowedTools", args)
        # The last rule that fits counts, and what is asked for is refused (test_ask.Replies).
        self.assertEqual(
            [
                (p["action"], p["resource"], p["effect"])
                for p in json.loads(agents.opencode_env(False)["OPENCODE_CONFIG_CONTENT"])["permissions"]
            ][-2:],
            [("*", "*", "deny"), ("read", "*", "ask")],
        )
