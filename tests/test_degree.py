"""Tests of the degree: Curriculum.yaml, grades, and what can be taken next.

Usage: uv run python -m unittest tests.test_degree

compendium degree check validates Curriculum.yaml and its links to Degree.yaml and
each Term.yaml; degree status sorts the courses not passed or in progress into
those that can be taken, those that depend on what cannot be checked and those
blocked, and reports progress, the terms left, the GPA of each term and
the CGPA. Which attempts at a course count is the university's rule, and a course
without a grade is in progress unless an earlier attempt passed it.
"""

import shutil
import tempfile
import unittest
from pathlib import Path

from compendium import degree, records

DEGREE = """university: Test University
university_short: TU
program: Test Programme
timezone: Europe/London
grades:
  - {grade: A, points: "4.00"}
  - {grade: B, points: "3.00"}
  - {grade: F, points: "0.00", pass: false}
  - {grade: W, pass: false}
  - {grade: S}
"""

CURRICULUM = """credits: 20
courses:
  - {code: M101, name: Calculus 1, credits: 3, core: true}
  - {code: P101, name: Mechanics, credits: 3, core: true}
  - code: M201
    name: Calculus 2
    credits: 3
    core: true
    requires:
      - courses: [M101]
  - code: M301
    name: Analysis
    credits: 3
    requires:
      - courses: [M201]
  - code: P201
    name: Waves
    credits: 3
    requires:
      - courses: [P101, M101]
  - code: X400
    name: Project
    credits: 3
    requires:
      - credits: "9"
  - code: A410
    name: Stars
    credits: 3
    requires:
      - major: [Astrophysics]
  - code: O100
    name: Optics
    credits: 2
    requires:
      - other: Department approval
  - {code: E100, name: Seminar, credits: 1}
electives:
  - {name: Science, credits: 3, courses: [E100, O100]}
majors:
  - {name: Astrophysics, credits: 3, courses: [A410]}
minors:
  - {name: Maths, credits: 6, courses: [M301]}
"""


GEOLOGY = CURRICULUM.replace("minors:", "  - {name: Geology, credits: 3, courses: []}\nminors:")


def record(name: str, number: int, courses: str) -> str:
    return f"name: {name}\nnumber: {number}\ncourses:\n{courses}"


class Data(unittest.TestCase):
    """A compendium folder whose first two terms hold only courses and grades."""

    def setUp(self):
        self.data = Path(tempfile.mkdtemp())
        self.write("Degree.yaml", DEGREE)
        self.write("Curriculum.yaml", CURRICULUM)
        self.term("01. Spring 2030", "Spring 2030", 1, ["M101: A", "P101: F", "E100: S"])
        self.term("02. Fall 2030", "Fall 2030", 2, ["P101: B", "M201"])

    def tearDown(self):
        shutil.rmtree(self.data)

    def write(self, rel: str, text: str) -> None:
        path = self.data / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def term(self, folder: str, name: str, number: int, courses: list[str]) -> None:
        """A term without classes; each course is 'CODE' or 'CODE: GRADE'."""
        lines = []
        for c in courses:
            code, _, grade = c.partition(": ")
            lines.append(f"  - {{code: {code}, name: {code}{', grade: ' + grade if grade else ''}}}")
        self.write(f"Terms/{folder}/Term.yaml", record(name, number, "\n".join(lines) + "\n"))
        for c in courses:
            code = c.split(":")[0]
            self.write(f"Terms/{folder}/{code}/Class Notes/Transcribed/.gitkeep", "")

    def read(self) -> degree.Data:
        d, errors = degree.read(self.data)
        self.assertEqual(errors, [])
        assert d is not None
        return d

    def errors(self) -> list[str]:
        return degree.read(self.data)[1]

    def options(self) -> dict[str, degree.Option]:
        return {o.code: o for o in degree.options(self.read())}


class Names(unittest.TestCase):
    def test_the_terms_after_one_are_named_as_the_university_names_them(self):
        for formats, latest, after in (
            (
                ["Fall {yyyy}-{yy+1}", "Spring {yyyy}-{yy+1}", "Summer {yyyy}-{yy+1}"],
                "Spring 2030-31",
                ["Summer 2030-31", "Fall 2031-32"],
            ),
            (
                ["Fall {yyyy}", "Winter {yyyy+1}", "Spring {yyyy+1}"],
                "Fall 2030",
                ["Winter 2031", "Spring 2031", "Fall 2031"],
            ),
            (["Winter {yyyy}/{yy+1}", "Summer {yyyy+1}"], "Winter 2099/00", ["Summer 2100", "Winter 2100/01"]),
            (["{yyyy}-{yy+1} Semester 1", "{yyyy}-{yy+1} Semester 2"], "2030-31 Semester 2", ["2031-32 Semester 1"]),
            (["{yyyy}/1", "{yyyy}/2"], "2030/1", ["2030/2", "2031/1"]),
            (["WS{yy}/{yy+1}", "SS{yy+1}"], "SS31", ["WS31/32", "SS32"]),
            (["{yyyy}-{yyyy+1}"], "2030-2031", ["2031-2032"]),
        ):
            self.assertEqual(degree.names_after(formats, latest, len(after)), after)
        self.assertIsNone(degree.names_after(["Fall {yyyy}"], "Autumn 2030", 1))


class Check(Data):
    def test_terms_hold_a_year_each_and_only_the_placeholders(self):
        for bad in (
            "[]",
            "[Fall]",
            "['Fall {year}']",
            "['Fall {yyyy+2}']",
            "['Fall {yyyy']",
            "['Fall {yyyy}', 'Fall {yyyy}']",
        ):
            self.write("Degree.yaml", DEGREE + f"terms: {bad}\n")
            self.assertTrue(any("terms" in e for e in self.errors()), bad)

    def test_the_latest_term_is_named_as_terms_name_them(self):
        self.write("Degree.yaml", DEGREE + "terms: ['Spring {yyyy}', 'Autumn {yyyy}']\n")
        self.assertTrue(any("'Fall 2030'" in e for e in self.errors()))
        self.write("Degree.yaml", DEGREE + "terms: ['Fall {yyyy}', 'Winter {yyyy+1}']\n")
        self.assertEqual(self.errors(), [])

    def test_a_course_that_requires_itself_through_others_fails(self):
        self.write(
            "Curriculum.yaml",
            CURRICULUM.replace(
                "{code: M101, name: Calculus 1, credits: 3, core: true}",
                "{code: M101, name: Calculus 1, credits: 3, requires: [{courses: [M301]}]}",
            ),
        )
        self.assertTrue(any("requires itself" in e for e in self.errors()))

    def test_a_grade_must_be_on_the_scale(self):
        self.term("02. Fall 2030", "Fall 2030", 2, ["P101: Q"])
        self.assertTrue(any("grade 'Q'" in e for e in self.errors()))
        self.assertTrue(
            any("'Q' is not one of grades" in e for e in records.check(self.data / "Terms/02. Fall 2030")[1])
        )


class Results(Data):
    def test_a_failed_retake_undoes_an_earlier_pass(self):
        self.term("02. Fall 2030", "Fall 2030", 2, ["M101: F", "P101: B"])
        self.assertNotIn("M101", self.read().passed())

    def test_a_retake_of_a_passed_course_counts_as_passed_until_it_has_a_grade(self):
        self.term("02. Fall 2030", "Fall 2030", 2, ["P101: B", "M101", "M201"])
        d = self.read()
        self.assertIn("M101", d.passed())
        self.assertEqual(d.pending(), {"M201"})
        self.assertIn("  credits: 7 of 20 passed (3 in progress)", degree.status(d))

    def test_a_dropped_course_is_not_an_attempt(self):
        self.write(
            "Terms/02. Fall 2030/Term.yaml",
            record(
                "Fall 2030",
                2,
                """\
  - {code: P101, name: P101, teacher: T, slots: [Mon 09:00-10:00 @ 1]}
  - {code: M201, name: M201, teacher: T, slots: [Tue 09:00-10:00 @ 1]}
""",
            ).replace("number: 2\n", "number: 2\nfirst_class: 2030-09-01\n")
            + """\
changes:
  - {date: 2030-09-10, course: P101, kind: Dropped}
""",
        )
        d = self.read()
        self.assertNotIn("P101", d.passed() | d.pending())

    def test_gpa_of_each_term_and_cgpa_of_the_latest_grades(self):
        d = self.read()
        lines = degree.status(d)
        # Spring: A (4 x 3) and F (0 x 3); S has no points.
        self.assertIn("  GPA Spring 2030: 2.00 (6 credits)", lines)
        # Fall's B replaces Spring's F: A (4 x 3) and B (3 x 3).
        self.assertIn("  CGPA: 3.50 (6 credits)", lines)
        self.assertIn("  GPA Fall 2030: 3.00 (3 credits)", lines)

    def retakes(self, rule: str) -> tuple[bool, str]:
        """Whether M101, passed with A and failed when taken again, is passed, and the CGPA's line."""
        self.write("Degree.yaml", DEGREE + f"retakes: {rule}\n")
        self.term("02. Fall 2030", "Fall 2030", 2, ["M101: F", "P101: B"])
        d = self.read()
        return "M101" in d.passed(), next(x.strip() for x in degree.status(d) if x.startswith("  CGPA"))

    def test_which_grades_of_a_retaken_course_count(self):
        # M101: A, then F. P101: F, then B. Each is 3 credits.
        self.assertEqual(self.retakes("latest"), (False, "CGPA: 1.50 (6 credits)"))
        self.assertEqual(self.retakes("best"), (True, "CGPA: 3.50 (6 credits)"))
        self.assertEqual(self.retakes("all"), (True, "CGPA: 1.75 (12 credits)"))

    def test_the_best_grade_where_lower_is_better(self):
        self.numeric("1.0", "5.0", "4.0")
        self.write("Degree.yaml", (self.data / "Degree.yaml").read_text(encoding="utf-8") + "retakes: best\n")
        self.term("01. Spring 2030", "Spring 2030", 1, ["M101: '1.3'"])
        self.term("02. Fall 2030", "Fall 2030", 2, ["M101: '2.0'"])
        self.assertIn("  Overall average: 1.30 (3 credits)", degree.status(self.read()))

    def numeric(self, best: str, worst: str, need: str, named: str = "") -> None:
        self.write(
            "Degree.yaml",
            DEGREE.split("grades:")[0]
            + named
            + f'numeric_grades: {{best: "{best}", worst: "{worst}", pass: "{need}"}}\n',
        )

    def test_percentages(self):
        self.numeric("100", "0", "40", "grades:\n  - {grade: Pass}\n")
        self.term("01. Spring 2030", "Spring 2030", 1, ["M101: '71.5'", "P101: '39'", "E100: Pass"])
        self.term("02. Fall 2030", "Fall 2030", 2, ["P101: '40'", "M201"])
        d = self.read()
        self.assertEqual(d.passed(), {"M101", "P101", "E100"})
        lines = degree.status(d)
        self.assertIn("  Average Spring 2030: 55.25 (6 credits)", lines)
        self.assertIn("  Overall average: 55.75 (6 credits)", lines)
        self.term("02. Fall 2030", "Fall 2030", 2, ["P101: '101'"])
        self.assertTrue(
            any("grade '101' is not one of grades or a number of numeric_grades" in e for e in self.errors())
        )

    def test_a_scale_where_lower_is_better(self):
        self.numeric("1.0", "5.0", "4.0")
        self.term("01. Spring 2030", "Spring 2030", 1, ["M101: '1.3'", "P101: '5.0'", "E100: '4.0'"])
        self.term("02. Fall 2030", "Fall 2030", 2, ["M201"])
        self.assertEqual(self.read().passed(), {"M101", "E100"})

    def test_a_course_of_an_earlier_term_without_a_grade_is_missing(self):
        self.term("01. Spring 2030", "Spring 2030", 1, ["M101", "P101: F", "E100: S"])
        lines = degree.status(self.read())
        self.assertIn("  missing grades: Spring 2030 M101", lines)


class Options(Data):
    def test_credits_count_passed_courses_then_those_in_progress(self):
        # Passed: M101, P101 and E100, 7 credits; M201 in progress makes 10 of 9.
        o = self.options()["X400"]
        self.assertEqual((o.state, o.notes), ("take", ["if you pass the courses in progress"]))
        self.term("02. Fall 2030", "Fall 2030", 2, ["P101: B"])
        o = self.options()["X400"]
        self.assertEqual((o.state, o.notes), ("blocked", ["7 of 9 credits passed"]))

    def test_a_major_course_is_blocked_until_its_major_is_declared(self):
        o = self.options()["A410"]
        self.assertEqual((o.state, o.notes), ("blocked", ["Astrophysics major only (no major declared)"]))
        self.write("Degree.yaml", DEGREE + "student:\n  majors: [Astrophysics]\n")
        self.assertEqual(self.options()["A410"].state, "take")
        self.write("Curriculum.yaml", GEOLOGY)
        self.write("Degree.yaml", DEGREE + "student:\n  majors: [Geology]\n")
        self.assertEqual(self.options()["A410"].state, "blocked")

    def test_another_condition_is_unknown_with_its_text(self):
        o = self.options()["O100"]
        self.assertEqual((o.state, o.notes), ("unknown", ["Department approval"]))

    def test_a_course_missing_a_requirement_is_blocked_with_what_it_needs(self):
        self.term("02. Fall 2030", "Fall 2030", 2, ["P101: B"])
        o = self.options()["M301"]
        self.assertEqual((o.state, o.notes), ("blocked", ["needs M201"]))


class Progress(Data):
    def test_credits_core_and_pools(self):
        lines = degree.status(self.read())
        self.assertIn("  credits: 7 of 20 passed (3 in progress)", lines)
        self.assertIn("  core courses left: 1, 1 of them in progress", lines)
        self.assertIn("  elective pool Science: 1 of 3 credits passed", lines)
        self.assertIn("  major Astrophysics: 0 of 3 credits passed", lines)
        self.assertIn("  minor Maths: 0 of 6 credits passed", lines)

    def test_the_longest_chain_left_to_a_core_course_counts_the_terms_left(self):
        self.assertNotIn("semesters left", " ".join(degree.status(self.read())))
        self.term("02. Fall 2030", "Fall 2030", 2, ["P101: B"])
        self.write(
            "Curriculum.yaml", CURRICULUM.replace("    name: Analysis\n", "    name: Analysis\n    core: true\n")
        )
        self.assertIn("  semesters left: at least 2, for M201 -> M301", degree.status(self.read()))


if __name__ == "__main__":
    unittest.main()
