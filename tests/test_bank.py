"""Tests of MCQ banks: what `compendium bank` accepts, and how the MCQ Practice page reads
a bank it was built with.

Usage: uv run python -m unittest tests.test_bank

The page's scripts run in V8 with stand-ins for the browser. The ids, the options' order and
the saved progress here are as browsers have them stored: a change to one loses progress.
"""

import json
import re
import tempfile
import unittest
from pathlib import Path

from compendium import bank
from compendium.engine import v8
from compendium.library import passages, teaching

BANK = """version: 2
title: " Pointers "
sections:
  - title: Basics
    questions:
      - id: named
        question: What does `&x` give?
        answer: " its address "
        wrong: [its value, {text: its type, why: "`typeof` does"}, 4, 2.50, true]
      - question: Which are lvalues?
        options: ["`x`", "`5`", Both]
        answer: "`x`"
        shuffle: false
  - questions:
      - title: A loop
        context: "`for (;;) ;`"
        questions:
          - question: Does it end?
            answer: false
            wrong: [true]
            why: It has no condition.
            source: Lecture 3
          - question: Does it end?
            answer: false
            wrong: [true]
"""

BROWSER = """
globalThis.stored = {};
globalThis.localStorage = {getItem: (k) => stored[k] ?? null, setItem: (k, v) => { stored[k] = v; }};
globalThis.window = globalThis;
globalThis.addEventListener = () => {};
globalThis.MutationObserver = class { observe() {} };
globalThis.matchMedia = () => ({matches: false, addEventListener() {}});
globalThis.setTimeout = globalThis.clearTimeout = () => 0;
globalThis.document = {getElementById: () => ({textContent: "{}"}), fonts: {ready: {then() {}}}};
"""
# What the tests ask of the page, in place of starting it.
ASK = """
  globalThis.open_ = (data) => openBank(JSON.parse(data), "page").reset;
  globalThis.questions = () => JSON.stringify(App.bank.deck.questions.map((q) => ({
    id: q.id, options: q.keys.map((k) => q.options[k]), answer: q.answer, notes: q.notes, fixed: !q.shuffleOptions,
    set: [q.setTitle, q.setSetup, q.setIndex, q.setSize], section: q.section, texts: [q.stem, q.explanation, q.source]})));
  globalThis.progress = () => { saveNow(); return JSON.stringify(App.db); };
  globalThis.store = (text) => (stored[PREFIX + "page"] = text);
  globalThis.restore = (text) => JSON.stringify(applyProgressBackup(parseProgressBackup(text)));
})();"""


def record(right: bool | None, answer: str) -> dict:
    """A question's record after one answer, or with only a star."""
    seen = 1797966657368 if right is not None else 0
    interval = {True: 2, False: 1, None: 0}[right]
    return {
        "attempts": int(right is not None),
        "correct": int(right is True),
        "wrong": int(right is False),
        "streak": int(right is True),
        "lastSeen": seen,
        "lastAnswerCorrect": right,
        "starred": right is None,
        "recent": [] if right is None else [right],
        "guessed": False,
        "due": seen + interval * 86_400_000,
        "interval": interval,
        "retryAttempts": 0,
        "retryCorrect": 0,
        "answerSignature": f'["","{answer}"]',
    }


def entry(question: str, order: str, selected: str | None, sig: str, mixed: bool = True) -> dict:
    return {
        "qid": question,
        "order": list(order),
        "selected": selected,
        "answered": selected is not None,
        "guess": False,
        "flag": False,
        "retry": False,
        "skipped": False,
        "at": 1797966657368,
        "mixed": mixed,
        "sig": sig,
    }


RECORDS = {
    "named": record(True, "its address"),
    "77vuen": record(False, "`x`"),
    "mu8xzm": record(False, "false"),
    "mu8xzm-1": record(None, "false"),
}
SESSION = {
    "version": 3,
    "type": "practice",
    "index": 0,
    "startedAt": 1797966657368,
    "deadline": 0,
    "finished": False,
    "retries": True,
    "deferred": [],
    "originalCount": 4,
    "shuffleMode": "both",
    "label": "All",
    "elapsed": 0,
    "entries": [
        entry("named", "BEDFAC", "E", "ye2lq5"),
        entry("77vuen", "ABC", "B", "14sbsvg", mixed=False),
        entry("mu8xzm", "BA", "A", "kmajrz"),
        entry("mu8xzm-1", "AB", None, "kmajrz"),
    ],
}


def written(text: str, folder: Path) -> Path:
    path = folder / "2026-11-09 Test MCQs.yaml"
    path.write_text(text, encoding="utf-8")
    return path


class Bank(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def built(self, text: str) -> str:
        page, problems = bank.page(written(text, self.folder))
        self.assertEqual(problems, [])
        assert page is not None
        return page

    def problems(self, questions: str) -> list[str]:
        return bank.page(written("version: 2\nsections:\n  - questions:\n" + questions, self.folder))[1]


class Rules(Bank):
    def test_texts_that_differ_only_in_the_space_around_them_are_the_same(self):
        self.assertIn("also appears under wrong", self.problems('      - {question: Q, answer: "x ", wrong: [x]}\n')[0])
        self.assertIn(
            "options are not all different",
            self.problems('      - {question: Q, options: [x, y, " y"], answer: x}\n')[0],
        )
        self.assertIn(
            "id 'a' already used",
            self.problems(
                "      - {id: a, question: Q, answer: x, wrong: [y]}\n"
                '      - {id: "a ", question: R, answer: x, wrong: [y]}\n'
            )[0],
        )
        self.assertEqual(self.problems('      - {question: Q, options: ["x ", y], answer: x}\n'), [])


class Titles(Bank):
    def test_the_card_the_search_and_the_page_read_a_title_the_same(self):
        for title in ("On", "no", "2030-01-02", "1:30", "Heat"):
            with self.subTest(title=title):
                text = (
                    f"version: 2\ntitle: {title}\nsubtitle: {title}\nsections:\n"
                    f"  - {{title: {title}, questions: [{{question: Q, answer: x, wrong: [y]}}]}}\n"
                )
                path = written(text, self.folder)
                self.assertEqual(teaching.bank(path, path.stat().st_mtime_ns), (title, title, 1))
                found = passages.read(path.name, "practice", text)
                self.assertEqual((found.title, found.sections[-1].title), (title, title))
                self.assertIn(f"<title>{title}</title>", self.built(text))

    def test_a_title_that_is_no_text_reads_the_same_too(self):
        """The bank does not fit its schema, but it still has a card and is still found."""
        text = "version: 2\ntitle: true\nsections: [{title: 010, questions: [{question: Q}]}]\n"
        path = written(text, self.folder)
        self.assertEqual(teaching.bank(path, path.stat().st_mtime_ns), ("true", "", 1))
        found = passages.read(path.name, "practice", text)
        self.assertEqual((found.title, found.sections[-1].title), ("true", "10"))


class Page(Bank):
    def setUp(self):
        super().setUp()
        page = self.built(BANK)
        self.data = re.search(r'id="bank-data">(.*?)</script>', page)[1]
        core = re.search(r'<script id="code-core">(.*?)</script>', page, re.DOTALL)[1]
        started = "boot();\n})();"
        self.assertIn(started, core)
        context = v8()
        self.js = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        self.js.eval(BROWSER + core.replace(started, ASK))
        self.assertEqual(self.js.call("open_", self.data), 0)

    def test_questions_keep_their_ids_and_the_order_of_their_options(self):
        questions = json.loads(self.js.call("questions"))
        self.assertEqual(
            [(q["id"], q["options"], q["answer"], q["notes"], q["fixed"]) for q in questions],
            [
                (
                    "named",
                    ["2.5", "true", "its type", "4", "its address", "its value"],
                    "E",
                    {"C": "`typeof` does"},
                    False,
                ),
                ("77vuen", ["`x`", "`5`", "Both"], "A", {}, True),
                ("mu8xzm", ["true", "false"], "B", {}, False),
                ("mu8xzm-1", ["true", "false"], "B", {}, False),
            ],
        )
        self.assertEqual(
            [(q["section"], q["set"]) for q in questions],
            [
                ("Basics", ["", "", 0, 1]),
                ("Basics", ["", "", 0, 1]),
                ("Section 2", ["A loop", "`for (;;) ;`", 0, 2]),
                ("Section 2", ["A loop", "`for (;;) ;`", 1, 2]),
            ],
        )
        self.assertEqual(questions[2]["texts"], ["Does it end?", "It has no condition.", "Lecture 3"])

    def test_saved_progress_and_a_session_under_way_still_load(self):
        self.js.call("store", json.dumps({"version": 3, "records": RECORDS, "session": SESSION}))
        self.assertEqual(self.js.call("open_", self.data), 0)
        now = json.loads(self.js.call("progress"))
        self.assertEqual((now["title"], now["records"], now["session"]), ("Pointers", RECORDS, SESSION))

    def test_a_backup_still_restores(self):
        manifest = {name: r["answerSignature"] for name, r in RECORDS.items()}
        backup = {
            "format": "mcq-practice-progress",
            "version": 3,
            "manifest": manifest,
            "progress": RECORDS,
            "session": SESSION,
        }
        self.assertEqual(json.loads(self.js.call("restore", json.dumps(backup))), {"restored": 4, "changed": 0})
        now = json.loads(self.js.call("progress"))
        self.assertEqual((now["records"], now["session"]), (RECORDS, SESSION))


if __name__ == "__main__":
    unittest.main()
