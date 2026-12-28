"""Tests of the Degree page and the planner.

Usage: uv run python -m unittest tests.test_degree_pages

The pages show what compendium.degree works out, and their rules (pages/degree-rules.js),
run here in V8 on the facts the pages carry, work out what picked grades and a plan of
terms would come to: a retake replaces the earlier grade, a course's conditions count
only earlier terms, and each compendium folder keeps a plan of its own.
"""

import datetime as dt
import json
import re
from unittest.mock import patch

from py_mini_racer import MiniRacer

from compendium import degree, resolve
from compendium.library import degree_pages, server
from tests.test_degree import CURRICULUM, DEGREE, Data

RULES = degree_pages.fill("degree-rules.js", {})
# localStorage as the rules use it, over an object of texts.
STORE = "(kept) => ({getItem: (k) => kept[k] ?? null, setItem: (k, v) => { kept[k] = v; }})"


class Pages(Data):
    def page(self, path: str = "/degree", status: int = 200) -> str:
        lib = server.Library(
            self.data, self.data.parent / f"{self.data.name}-cache", "http://compendium.localhost:8642"
        )
        got, _, body = lib.route(path, "")
        self.assertEqual(got, status)
        return body.decode()

    def facts(self, path: str, key: str) -> dict:
        return json.loads(
            re.search(rf'<script type="application/json" id="{key}">(.*?)</script>', self.page(path), re.DOTALL)[1]
        )

    def js(self, code: str, **names):
        """What code, a JavaScript expression, gives with the names set."""
        given = "".join(f"const {k} = {json.dumps(v)};\n" for k, v in names.items())
        return json.loads(str(MiniRacer().eval(f"{RULES}\n(() => {{\n{given}return JSON.stringify({code});\n}})()")))


class Progress(Pages):
    def test_a_course_in_two_pools_is_named_and_one_in_two_majors_on_offer_is_not(self):
        self.assertNotIn("more than one of these", self.page())
        self.write("Curriculum.yaml", CURRICULUM.replace("courses: [A410]}", "courses: [A410, O100]}"))
        for path in ("/degree", "/degree/plan"):
            self.assertIn("O100 is listed under more than one of these", self.page(path))
        self.write(
            "Curriculum.yaml",
            CURRICULUM.replace("minors:", "  - {name: Geology, credits: 3, courses: [A410]}\nminors:"),
        )
        self.assertNotIn("more than one of these", self.page())

    def test_a_course_the_curriculum_lacks_is_shown_and_counts_nothing(self):
        before = self.page()
        self.assertNotIn("in your curriculum", before)
        self.write("Curriculum.yaml", CURRICULUM)
        term = next(self.data.glob("Terms/*/Term.yaml"))
        term.write_text(
            term.read_text().replace(
                "courses:\n", "courses:\n  - {code: ART101, name: Drawing, slots: [Mon 08:00-09:00]}\n", 1
            )
        )
        page = self.page()
        self.assertIn("ART101 isn’t in your curriculum, so its credits aren’t counted.", page)
        self.assertIn("Update degree/grades", page)
        self.assertEqual(re.findall(r'class="dg-total">.*?</p>', page), re.findall(r'class="dg-total">.*?</p>', before))
        self.page("/degree/plan")
        self.assertIn("ART101 is not in Curriculum.yaml", degree.read(self.data)[1][0])


class Updating(Pages):
    def words(self) -> str:
        return " ".join(re.sub(r"<[^>]+>", " ", re.search(r"<main.*?</main>", self.page(), re.S)[0]).split())

    def job(self, *events: dict):
        file = self.data / ".compendium/conversations" / f"{'a' * 32}.jsonl"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(
            "".join(
                json.dumps(e) + "\n"
                for e in (
                    {
                        "ask": "",
                        "agent": "claude",
                        "aside": "degree",
                        "title": "Degree and grades",
                        "about": [],
                        "queued": True,
                        "at": 1.0,
                    },
                    *events,
                )
            )
        )

    def test_the_degree_is_updated_and_the_page_says_while_it_is(self):
        self.assertRegex(self.page(), r"data-update [^>]*>Update degree/grades<.*data-updating hidden>Updating…<")
        self.job()
        self.assertRegex(self.page(), r"data-update [^>]*hidden>Update degree/grades<.*data-updating>Updating…<")
        self.job({"started": True, "at": 2.0}, {"end": "done", "at": 3.0})
        self.assertIn("data-updating hidden>", self.page())

    def test_without_a_curriculum_the_page_sets_the_degree_up(self):
        (self.data / "Curriculum.yaml").unlink()
        self.assertIn(
            "Degree Add your transcript or curriculum as a file, photo or link. Your agent will set up your Degree page.",
            self.words(),
        )
        self.assertRegex(self.page(), r'href="/degree" aria-current="page"')
        self.assertIn('data-give="degree" data-title="Degree and grades"', self.page())
        self.job()
        self.assertRegex(self.words(), "Degree Setting up…$")


class Grades(Pages):
    def project(self, **picked) -> dict:
        return self.js(
            "degreeRules.project(data, {2: picked}, 2)", data=self.facts("/degree", "grades-data"), picked=picked
        )

    @patch.object(resolve, "today_in", return_value=dt.date(2030, 12, 1))
    def test_registration_and_overlapping_grade_projections(self, today):
        self.term("03. Spring 2031", "Spring 2031", 3, ["M301"])
        for name, start, end in [
            ("02. Fall 2030", "2030-09-01", "2030-12-20"),
            ("03. Spring 2031", "2030-12-15", "2031-05-01"),
        ]:
            file = self.data / "Terms" / name / "Term.yaml"
            file.write_text(file.read_text() + f"first_class: {start}\nlast_class: {end}\n")
        self.assertFalse(degree.progress(self.read()).missing)
        self.assertNotIn("M301", self.read().pending())
        self.assertEqual(re.findall(r'class="input what-if" data-code="([^"]+)', self.page()), ["M201"])
        today.return_value = dt.date(2030, 12, 16)
        self.assertEqual(self.page().count('class="input what-if"'), 2)
        data = self.facts("/degree", "grades-data")
        self.assertEqual(
            self.js("degreeRules.project(data, {2: {M201: 'A'}, 3: {M301: 'B'}}, 3)", data=data),
            {"gpa": "3.00", "cgpa": "3.50"},
        )

    def test_a_picked_grade_counts_by_credits_in_both_averages(self):
        # Fall: P101 B and M201 A. All: M101 A, P101 B, M201 A.
        self.assertEqual(self.project(M201="A"), {"gpa": "3.50", "cgpa": "3.67"})
        self.assertEqual(self.project(), {"gpa": "3.00", "cgpa": "3.50"})

    def test_a_picked_grade_of_a_retake_replaces_the_earlier_one(self):
        self.term("02. Fall 2030", "Fall 2030", 2, ["M101", "P101: B"])
        self.assertEqual(self.project(M101="F"), {"gpa": "1.50", "cgpa": "1.50"})

    def test_projections_count_retakes_as_the_record_does(self):
        for rule in ("latest", "best", "all"):
            for grade in ("B", "F", "W"):
                self.write("Degree.yaml", DEGREE + f"retakes: {rule}\n")
                self.term("02. Fall 2030", "Fall 2030", 2, ["M101", "P101: B"])
                projected = self.project(M101=grade)
                self.term("02. Fall 2030", "Fall 2030", 2, [f"M101: {grade}", "P101: B"])
                cgpa = degree.progress(self.read()).cgpa
                self.assertEqual(projected["cgpa"], str(cgpa[0]), (rule, grade))

    def test_what_is_projected_is_what_the_record_gives_once_it_holds_the_grade(self):
        projected = self.project(M201="B")
        self.term("02. Fall 2030", "Fall 2030", 2, ["P101: B", "M201: B"])
        term = re.search(r"<b data-gpa>([^<]+)</b>.*?<b data-cgpa>([^<]+)</b>", self.page())
        self.assertEqual((projected["gpa"], projected["cgpa"]), (term[1], term[2]))

    def test_a_number_picked_on_a_numeric_scale(self):
        self.write("Degree.yaml", DEGREE.split("grades:")[0] + 'numeric_grades: {best: "20", worst: "0", pass: "10"}\n')
        self.term("01. Spring 2030", "Spring 2030", 1, ["M101: '14'", "P101: '8'"])
        self.term("02. Fall 2030", "Fall 2030", 2, ["P101: '12'", "M201"])
        page = self.page()
        self.assertRegex(page, r'<input[^>]*class="input what-if" data-code="M201"')
        self.assertIn("Overall average", page)
        self.assertNotIn("CGPA", re.sub(r"<script.*?</script>", "", page, flags=re.DOTALL))
        self.assertEqual(self.project(M201="16.5"), {"gpa": "14.25", "cgpa": "14.17"})


class Words(Pages):
    def test_the_pages_use_the_universitys_word_for_a_term(self):
        self.write("Degree.yaml", DEGREE + "term: quarter\n")
        self.term("02. Fall 2030", "Fall 2030", 2, ["P101: B"])
        self.assertIn("at least 1 more quarter<", self.page())
        plan = self.page("/degree/plan")
        self.assertIn("Add quarter", plan)
        self.assertEqual(
            self.js(
                "degreeRules.planner({...F, next: {number: 5, names: []}}).name(0)",
                F=self.facts("/degree/plan", "plan-facts"),
            ),
            "Quarter 5",
        )


class Names(Pages):
    def test_the_planner_goes_on_from_the_latest_term(self):
        self.write("Degree.yaml", DEGREE + "terms: ['Spring {yyyy}', 'Fall {yyyy}']\n")
        self.assertEqual(
            self.facts("/degree/plan", "plan-facts")["next"]["names"][:3], ["Spring 2031", "Fall 2031", "Spring 2032"]
        )


class Plan(Pages):
    def plan(self, code: str, terms: list):
        return self.js(
            f"((P) => ({code}))(degreeRules.planner(F))", F=self.facts("/degree/plan", "plan-facts"), terms=terms
        )

    def test_only_earlier_terms_meet_a_condition(self):
        self.term("02. Fall 2030", "Fall 2030", 2, ["P101: B"])
        self.assertEqual(self.plan("P.issues(terms, 'M301', 0)", [["M201", "M301"]]), [["no", "needs M201 first"]])
        self.assertEqual(self.plan("P.issues(terms, 'M301', 1)", [["M201"], ["M301"]]), [])

    def test_credits_of_earlier_terms_count_toward_a_threshold(self):
        self.write("Curriculum.yaml", CURRICULUM.replace('credits: "9"', 'credits: "13"'))
        self.assertEqual(
            self.plan("P.issues(terms, 'X400', 0)", [["X400"]]),
            [["no", "needs 13 credits first; the plan has 10 by then"]],
        )
        self.assertEqual(self.plan("P.issues(terms, 'X400', 1)", [["P201"], ["X400"]]), [])

    def test_the_courses_to_add_agree_with_the_degree_page(self):
        self.assertEqual(
            self.plan("P.choices(terms, 0)", [[]]), {"ok": ["M301", "P201", "X400"], "ask": ["O100"], "no": ["A410"]}
        )
        self.assertEqual(self.plan("P.choices(terms, 0).ok", [["P201"]]), ["M301", "X400"])

    def test_the_degree_after_the_plan_counts_blocked_courses_too(self):
        after = self.plan("P.after(terms)", [["A410", "O100"], []])
        self.assertEqual((after["planned"], after["credits"], after["need"], after["blocked"]), (5, 15, 20, 1))
        self.assertEqual((after["cores"], after["coreLeft"]), (3, []))
        self.assertEqual(
            [(p["name"], p["done"]) for p in after["pools"]], [("Science", 3), ("Astrophysics", 3), ("Maths", 0)]
        )

    def test_a_saved_plan_loses_what_no_longer_belongs_and_says_so(self):
        clean = self.plan("P.clean(terms)", [["M101", "M201", "Z900", "P201"], ["P201", 5], "x"])
        self.assertEqual(clean["terms"], [["P201"], []])
        self.assertEqual(clean["dropped"], ["M101, passed", "M201, in progress", "Z900, no longer in the curriculum"])
        self.assertEqual(self.plan("[P.clean(null).terms, P.clean([]).terms]", []), [[[]], [[]]])


class Saved(Pages):
    """Where the browser keeps a plan, with and without the compendium folder's id."""

    def kept(self, code: str, kept: dict):
        return self.js(
            f"(() => {{ const at = (id, courses = {{M301: 1}}) => degreeRules.plans(({STORE})(kept), id, courses);"
            f" const got = {code}; return [got, Object.fromEntries(Object.entries(kept).map(([k, v]) => [k, JSON.parse(v)]))]; }})()",
            kept=kept,
        )

    def test_each_data_folder_has_its_own_plan(self):
        got, kept = self.kept(
            "(at('a').save([['M301']]), at('b').save([[]]), [at('a').load(), at('b').load(), at('c').load()])", {}
        )
        self.assertEqual(got, [[["M301"]], [[]], None])
        self.assertEqual(sorted(kept), ["compendium.plan.a", "compendium.plan.b"])

    def test_a_browser_that_keeps_nothing_is_told_apart(self):
        self.assertEqual(
            self.js("[degreeRules.plans(null, 'a', {}).load(), degreeRules.plans(null, 'a', {}).save([[]])]"),
            [None, False],
        )


del Data, Pages  # their tests run in the classes above
