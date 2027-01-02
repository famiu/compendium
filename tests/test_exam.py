"""Timed exams in a practice document."""

import json
import re
import unittest

from compendium import document
from compendium.engine import v8

HEAD = "---\ntitle: T\n---\n\n## Paper\n\n"
QUESTION = '<problem id="why" marks="2">\nWhy?\n<solution>Because.</solution>\n</problem>\n'
PARTS = '<part id="a">\nOne?\n</part>\n<part id="b">\nTwo?\n</part>\n'


def exam(body=QUESTION, attrs='id="midterm" time="60"'):
    return f"<exam {attrs}>\n{body}</exam>\n"


class ExamFormat(unittest.TestCase):
    def test_only_the_exams_problems_start_hidden_and_their_numbers_continue(self):
        pair = "<set>\nShared.\n" + QUESTION + QUESTION.replace('id="why"', 'id="how"') + "</set>\n"
        ordinary = QUESTION.replace('id="why" marks="2"', 'id="outside"')
        page = document.render_text(
            HEAD
            + ordinary
            + exam("Read first.\n" + pair)
            + exam(QUESTION.replace('id="why"', 'id="what"'), 'id="final" time="30" title="A &amp; B"')
        )
        self.assertEqual(page["exams"], 2)
        self.assertIn(
            '<section class="exam" data-id="midterm" data-time="60" data-state="wait" aria-labelledby="paper">',
            page["BODY"],
        )
        self.assertIn('<div class="exam-panel"></div>\n<div class="exam-body">', page["BODY"])
        self.assertIn('<p class="set-title" id="exam_final">A &amp; B</p>', page["BODY"])
        self.assertIn("Problems 2–3", page["BODY"])
        self.assertEqual(re.findall('data-number="(.*?)"', page["BODY"]), ["1", "2", "3", "4"])
        self.assertEqual(re.findall('data-exam="(.*?)" hidden', page["TOC"]), ["midterm", "midterm", "final"])
        self.assertIn('<li data-p=""><a class="row" href="#p1"', page["TOC"])

    def test_marks_on_parts_and_marks_shared_equally(self):
        problem = '<problem id="parts">\n' + PARTS + "</problem>\n"
        weighted = problem.replace('id="a"', 'id="a" marks="2"').replace('id="b"', 'id="b" marks="1"')
        shared = problem.replace('id="parts"', 'id="parts" marks="3"')
        for text, marks in ((weighted, ["3", "2", "1"]), (shared, ["3", "1.5", "1.5"])):
            body = document.render_text(HEAD + exam(text))["BODY"]
            self.assertEqual(re.findall('data-marks="(.*?)"', body), marks)

    def test_an_exam_is_only_for_practice_and_belongs_to_one_section(self):
        for role in ("transcript", "material"):
            with self.assertRaisesRegex(document.BuildError, "an exam goes in practice material"):
                document.render_text(HEAD + exam(), role)
        with self.assertRaisesRegex(document.BuildError, "an exam belongs to a ## section"):
            document.render_text(HEAD.split("##")[0] + exam())

    def test_exam_errors_name_the_line(self):
        for text, line, message in (
            (exam(attrs='time="30"'), 7, "an exam has an id"),
            (exam(attrs='id="e"'), 7, "whole minutes"),
            (exam(attrs='id="e" time="0"'), 7, "whole minutes"),
            (exam(attrs='id="e" time="1.5"'), 7, "whole minutes"),
            (exam("Instructions.\n"), 7, "at least one <problem>"),
            (exam() + exam(), 13, "the exam on line 7 has the id"),
            (exam(attrs='id="why" time="5"'), 8, "the exam on line 7 has the id"),
            (exam("## Elsewhere\n" + QUESTION), 8, "no headings inside the <exam>"),
            (exam(exam()), 8, "an <exam> cannot go inside"),
            ("<set>\n" + exam() + "</set>\n", 8, "an <exam> cannot go inside"),
            ('<problem id="outer">\n' + exam() + "</problem>\n", 8, "an <exam> cannot go inside"),
            (exam(QUESTION.replace(' marks="2"', "")), 8, "give each problem"),
            (exam('<problem id="multi">\n' + PARTS + "</problem>\n"), 9, "give each part"),
            (exam('<problem id="multi" marks="1.5">\n' + PARTS + "</problem>\n"), 8, "put marks on each <part>"),
            (exam(QUESTION.replace('marks="2"', 'marks="0"')), 8, "positive number"),
            (
                exam("<set>\n" + QUESTION + "More.\n" + QUESTION.replace('id="why"', 'id="b"') + "</set>\n"),
                13,
                "goes before",
            ),
        ):
            with self.subTest(text=text), self.assertRaises(document.BuildError) as caught:
                document.render_text(HEAD + text)
            self.assertTrue(
                any(p.startswith(f"{line}: ") and message in p for p in caught.exception.problems),
                caught.exception.problems,
            )


# A page with one written problem worth 2 marks, whose dialogs are all confirmed.
PAGE = """
globalThis.window = globalThis;
globalThis.addEventListener = (name, run) => { if (name === 'DOMContentLoaded') globalThis.ready = run; };
globalThis.setTimeout = globalThis.clearTimeout = () => 0;
globalThis.now = 0;
Date.now = () => now;
globalThis.crypto = {randomUUID: () => 'attempt-' + ++made};
globalThis.made = 0;
globalThis.Event = class {};
globalThis.navigator = {};
globalThis.readerSite = null;
globalThis.location = {pathname: '/page'};
globalThis.stored = {};
globalThis.localStorage = {getItem: k => stored[k] ?? null, setItem: (k, v) => { stored[k] = v; }, removeItem: k => { delete stored[k]; }};
globalThis.asked = [];
globalThis.askNear = async a => { asked.push(a.title); return true; };
globalThis.libraryAsk = {chooser: () => ({show() {}, choice: async () => ({agent: 'claude'})})};
globalThis.sent = [];
let kept = {text: '', photos: []};
const box = {exam: {read: () => ({...kept}), restore: v => { kept = {...v}; }, mode(m) { globalThis.mode = m; }, discard() {}, mark: marks => sent.push([kept.text, marks])}};
const list = found => (query => found[query] ?? []);
const problem = {dataset: {id: 'why', marks: '2'}, querySelector: () => box, querySelectorAll: list({}), contains: () => true};
const heard = {};
const body = {addEventListener: (name, run) => { heard[name] ??= run; }, querySelectorAll: list({'section.problem': [problem]})};
const section = {dataset: {id: 'midterm', time: '10'}, querySelector: () => body, scrollIntoView() {}};
globalThis.document = {addEventListener() {}, dispatchEvent() {}, createElement: () => ({setAttribute() {}}), querySelectorAll: list({'section.exam': [section]})};
globalThis.examView = (_, does) => { globalThis.press = does; return {draw(d) { globalThis.shown = d; }, tick() {}}; };
globalThis.type = text => { kept.text = text; heard['written-change']({target: box}); };
globalThis.see = () => JSON.stringify({stage: section.dataset.state, sent, asked, answered: shown.answered, text: kept.text, kept: Object.keys(stored).length});
"""


class TakingAnExam(unittest.TestCase):
    def setUp(self):
        context = v8()
        self.js = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        self.js.eval(PAGE + (document.ASSETS / "exam.js").read_text(encoding="utf-8") + "\nready();")

    def do(self, code):
        self.js.eval(code)
        return json.loads(self.js.eval("see()"))

    def test_quitting_has_nothing_marked_and_keeps_the_answers_for_practice(self):
        self.do("press.start()")
        self.assertEqual(self.do("type('Because.')")["stage"], "on")
        ended = self.do("press.quit()")
        self.assertEqual((ended["stage"], ended["sent"], ended["asked"]), ("wait", [], ["Quit this exam?"]))
        practice = self.do("press.practice()")
        self.assertEqual((practice["stage"], practice["text"], practice["sent"]), ("practice", "Because.", []))
        again = self.do("press.start()")
        self.assertEqual(
            (again["stage"], again["text"], again["asked"][-1], again["kept"]), ("on", "", "Start the exam?", 1)
        )

    def test_running_out_of_time_submits_nothing_and_takes_no_more_words(self):
        self.do("press.start()")
        self.do("type('Because.')")
        late = self.do("now = 600000; type('Because of more.')")
        self.assertEqual((late["stage"], late["text"], late["sent"]), ("up", "Because.", []))
        done = self.do("press.submit()")
        self.assertEqual((done["stage"], done["sent"]), ("done", [["Because.", 2]]))

    def test_finishing_early_stops_the_clock_and_leaves_only_photos(self):
        self.do("press.start()")
        self.do("type('Because.')")
        early = self.do("now = 240000; press.finish()")
        self.assertEqual((early["stage"], early["asked"], early["sent"]), ("up", ["Finish writing?"], []))
        self.assertEqual(self.js.eval("mode"), "up")  # the answer box takes photos, not words
        done = self.do("now = 900000; press.submit()")  # without asking again
        self.assertEqual((done["stage"], done["sent"], done["asked"]), ("done", [["Because.", 2]], ["Finish writing?"]))
        self.assertEqual(self.js.eval("shown.elapsed"), 240)

    def test_finishing_in_another_tab_ends_writing_here(self):
        self.do("press.start()")
        self.do("type('Because.')")
        here = self.do("""for (const k of Object.keys(stored)) { const v = JSON.parse(stored[k]); if (v.ends) stored[k] = JSON.stringify({...v, took: 60}); }
                          type('Because of more.')""")
        self.assertEqual((here["stage"], here["text"]), ("up", "Because."))

    def test_an_empty_answer_is_not_sent(self):
        self.do("press.start()")
        done = self.do("press.submit()")
        self.assertEqual((done["stage"], done["sent"]), ("done", []))


# In place of the written problem, one with choices, {value, text} in the page's order.
CHOICES = """
const classes = () => ({toggle() {}});
const choices = given.choices.map(c => {
  const input = {value: c.value, checked: false, focus() {}};
  return {text: c.text, input, classList: classes(), querySelector: query => query === 'input' ? input : {textContent: c.text}};
});
const button = {}, said = {}, foot = {querySelector: query => query === 'button' ? button : said};
const item = {dataset: {id: 'why', marks: '2'}, contains: () => true, children: []};
const form = {
  dataset: {right: given.right}, classList: classes(), addEventListener: (name, run) => { form[name] = run; },
  querySelector: () => foot, querySelectorAll: list({'.mcq-choice': choices}), reset: () => choices.forEach(c => { c.input.checked = false; }),
  closest: query => query === '.exam' ? section : query === 'section.problem' ? item : null, dispatchEvent: () => heard['choice-change']({target: form}),
};
item.querySelector = () => null;
item.querySelectorAll = list({'form.mcq, form.numeric': [form]});
body.querySelectorAll = list({'section.problem': [item]});
Object.assign(document, {getElementById: () => null, querySelectorAll: list({'section.exam': [section], 'form.mcq': [form]})});
globalThis.pick = text => { form.reset(); choices.find(c => c.text === text).input.checked = true; form.change(); };
globalThis.see = () => JSON.stringify({stage: section.dataset.state, picked: choices.find(c => c.input.checked)?.text ?? null, mark: shown.marks.get(item) ?? null, said: said.textContent});
"""
PICKS = """<problem id="why" marks="2">
Which?
<choices>
- [ ] Alpha
- [x] Beta
- [ ] Gamma
- [ ] Delta
</choices>
<solution>Because.</solution>
</problem>
"""


class EditingAnExam(unittest.TestCase):
    """What the browser saved of an attempt, opened again after the document changed."""

    def setUp(self):
        self.stored = "{}"

    def open(self, text, *does):
        body = document.render_text(HEAD + exam(text))["BODY"]
        given = {
            "right": re.search(r'data-right="(\d+)"', body)[1],
            "choices": [
                {"value": value, "text": words.strip()}
                for value, words in re.findall(
                    r'<input type="radio"[^>]* value="([^"]*)".*?class="mcq-text">(?:<p>)?([^<]*)', body, re.S
                )
            ],
        }
        scripts = [(document.ASSETS / name).read_text(encoding="utf-8") for name in ("questions.js", "exam.js")]
        with v8() as js:
            js.eval(f"globalThis.given = {json.dumps(given)};" + PAGE + CHOICES + f"stored = {self.stored};")
            js.eval("\n".join(scripts) + "\nready();")
            for code in does:
                js.eval(code)
            self.stored = js.eval("JSON.stringify(stored)")
            return json.loads(js.eval("see()")), [c["text"] for c in given["choices"]]

    def explained(self):
        """The problem with a <why> in one choice, which puts the picked one in another place."""
        place = self.open(PICKS)[1].index("Beta")
        for n in range(20):
            text = PICKS.replace("Beta\n", f"Beta\n  <why>Reason {n}.</why>\n")
            if self.open(text)[1].index("Beta") != place:
                return text
        self.fail("no <why> moved the choice")

    def test_an_answer_stays_on_the_choice_picked_when_the_order_changes(self):
        edited = self.explained()
        self.open(PICKS, "press.start()", "pick('Beta')")
        now, _ = self.open(edited)
        self.assertEqual((now["stage"], now["picked"]), ("on", "Beta"))
        now, _ = self.open(edited, "press.submit()")
        self.assertEqual((now["stage"], now["picked"], now["mark"]), ("done", "Beta", 2))
        now, _ = self.open(PICKS)
        self.assertEqual((now["stage"], now["picked"], now["mark"]), ("done", "Beta", 2))

    def test_a_submitted_attempt_keeps_its_marks(self):
        self.open(PICKS, "press.start()", "pick('Beta')", "press.submit()")
        other = PICKS.replace("[x] Beta", "[ ] Beta").replace("[ ] Gamma", "[x] Gamma")
        for text in (other, PICKS.replace("Beta", "Betta")):
            self.assertEqual(self.open(text)[0]["mark"], 2)

    def test_an_answer_that_is_not_among_the_choices_is_said_and_not_marked(self):
        reworded = PICKS.replace("Beta", "Betta")
        self.open(PICKS, "press.start()", "pick('Beta')")
        now, _ = self.open(reworded)
        self.assertIsNone(now["picked"])
        self.assertIn("doesn’t match any of its choices", now["said"])
        now, _ = self.open(reworded, "press.submit()")
        self.assertEqual((now["stage"], now["mark"]), ("done", None))
        self.assertIn("doesn’t match any of its choices", now["said"])

    def test_choices_with_the_same_text_are_told_apart(self):
        values = re.findall(
            r'type="radio"[^>]* value="([^"]*)"',
            document.render_text(HEAD + exam(PICKS.replace("Alpha", "Beta")))["BODY"],
        )
        self.assertEqual(len(set(values)), 4)
