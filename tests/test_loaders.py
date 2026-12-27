"""Tests of how the YAML files that students and agents write are read (loaders.py)."""

import tempfile
import unittest
from pathlib import Path

import yaml

from compendium import bank, config, document, folders, loaders, materials, records, resolve
from compendium.library import ask

DEGREE = (
    'university: U\nuniversity_short: U\nprogram: P\ntimezone: Europe/London\ngrades: [{grade: A, points: "4.00"}]\n'
)


class Repeated(unittest.TestCase):
    """A key given twice is an error that names the file, the line and the key."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.term = self.data / "Terms" / "01. Fall 2030"
        self.term.mkdir(parents=True)
        (self.data / ".compendium").mkdir()

    def write(self, path: Path, text: str) -> Path:
        path.write_text(text, encoding="utf-8")
        return path

    def test_in_the_records(self):
        self.write(self.data / "Degree.yaml", DEGREE)
        text = "name: Fall 2030\nnumber: 1\ncourses:\n  - code: M201\n    name: Calculus\n    grade: B\n    grade: A\n"
        path = self.write(self.term / "Term.yaml", text)
        said = "the key 'grade' is given twice, first on line 6"
        self.assertEqual(records.check(self.term)[1], [f"{path}: line 7: {said}"])
        with self.assertRaises(yaml.YAMLError) as raised:
            resolve.read(path)
        for part in (said, str(path), "line 7"):
            self.assertIn(part, str(raised.exception))
        self.assertIn(said, resolve.load_all(self.data)[1][path])
        path = self.write(self.data / "Degree.yaml", DEGREE + "program: Q\n")
        self.assertEqual(
            records.read_degree(self.data)[1], [f"{path}: line 6: the key 'program' is given twice, first on line 3"]
        )

    def test_in_the_config(self):
        path = self.write(self.data / config.CONFIG, "site: {port: 9000}\nsite: {name: Mine}\n")
        self.assertEqual(
            config.read(self.data), ({}, [f"{path}: line 2: the key 'site' is given twice, first on line 1"])
        )
        with self.assertRaisesRegex(yaml.YAMLError, "given twice"):
            folders.folder_templates(self.data)
        with self.assertRaisesRegex(ValueError, "given twice"):
            config.change(self.data, site={"port": 1234})

    def test_in_front_matter(self):
        text = "---\ntitle: One\nkind: Guide\ntitle: Two\n---\n\nText\n"
        self.assertEqual(
            document.front_matter(text, [])[2],
            ["4: front matter is not valid YAML: the key 'title' is given twice, first on line 2"],
        )
        path = self.write(self.data / "Slides.md", text)
        self.assertEqual(
            materials.text_version(path),
            (None, "front matter is not valid YAML: line 4: the key 'title' is given twice, first on line 2"),
        )

    def test_in_a_bank(self):
        path = self.write(self.data / "Rates.yaml", "version: 2\nsections: []\nversion: 2\n")
        self.assertEqual(
            bank.read(path), (None, ["YAML error: line 3: the key 'version' is given twice, first on line 1"])
        )

    def test_in_the_conversations_an_answer_offers(self):
        self.assertEqual(ask.chats(self.data, "- {title: One, title: Two, prompt: Go}"), "")

    def test_however_it_is_written(self):
        for text in ("a: 1\n'a': 2", "{a: 1, a: 2}", "- b: [{a: 1, a: 2}]", "? a\n: 1\n? a\n: 2", "&k a: 1\n*k : 2"):
            for load in (resolve.loads, loaders.typed):
                with self.subTest(text=text), self.assertRaisesRegex(yaml.YAMLError, "the key 'a' is given twice"):
                    load(text)


class Valid(unittest.TestCase):
    def test_a_merge_may_give_a_key_that_is_there(self):
        for text in (
            "base: &b {port: 1, name: x}\nsite: {<<: *b, port: 2}\n",
            "base: &b {port: 1}\nmore: &m {name: x}\nsite: {port: 2, <<: [*b, *m]}\n",
            "base: &b {port: 1}\nmore: &m {name: x}\nsite: {<<: *b, <<: *m, port: 2}\n",
            "deep: {er: {base: &b {port: 1}, more: &m {<<: *b, name: x}}}\nsite: {<<: *m, port: 2}\n",
            # Here the mapping merged from has itself taken in a key it repeats before it is read.
            "deep: {er: {base: &b {port: 1}, more: &m {<<: *b, port: 3, name: x}}}\nsite: {<<: *m, port: 2}\n",
        ):
            with self.subTest(text=text):
                self.assertEqual(loaders.typed(text)["site"], {"port": 2, "name": "x"})
                self.assertEqual(loaders.typed(text), yaml.safe_load(text))

    def test_other_yaml_reads_as_before(self):
        for text in (
            "",
            "[]",
            "a: {x: 1}\nb: {x: 2}\nc: [{x: 1}, {x: 1}]\n",
            "a: &a {x: 1}\nb: *a\nc: *a\n",
            "'1': a\n1: b\ntrue: c\n'true': d\n",
            "a: 2030-01-01\n",
            "'': a\n~: b\n=: c\n",
        ):
            with self.subTest(text=text):
                self.assertEqual(loaders.typed(text), yaml.safe_load(text))


if __name__ == "__main__":
    unittest.main()
