"""Tests of the skill as agents load it, of finding the compendium folder, and of the
`compendium` command the skill names.

Usage: uv run python -m unittest tests.test_skill

SKILL.md's front matter names the skill compendium and its description fits the
1024 characters agents allow. The compendium folder is the nearest folder at or above a
path that holds .compendium/. Every `compendium` command the skill's files name
exists.
"""

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path

import yaml

from compendium import SKILL, cli, config

NAMED = re.compile(r"`compendium ([a-z][a-z-]*)(?: ([a-z][a-z-]*))?")


class Files(unittest.TestCase):
    def test_a_file_that_cannot_be_read_is_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "none.md"
            with self.assertRaises(SystemExit) as e:
                cli.main(["document", str(missing)])
            self.assertEqual(e.exception.code, f"{missing}: No such file or directory")

    def test_a_file_that_is_not_utf_8_text_is_named(self):
        def said(*args) -> str:
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as e:
                cli.main([str(a) for a in args])
            return f"{out.getvalue()}{e.exception.code}"

        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp).resolve()
            doc, bank, record = data / "a.md", data / "b.yaml", data / ".compendium" / "config.yaml"
            record.parent.mkdir()
            doc.write_bytes("---\ntitle: T\n---\ncafé\n".encode("latin-1"))
            for f in bank, record:
                f.write_bytes("# café\n".encode("latin-1"))
            self.assertEqual(said("document", doc), f"{doc}:4: not UTF-8 text; save the file as UTF-8")
            self.assertIn(f"{bank}: YAML error: ", said("bank", "check", bank))
            self.assertIn(str(record), said("new", data))


class FrontMatter(unittest.TestCase):
    def test_name_and_description(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        head = yaml.safe_load(text.split("\n---\n", 1)[0].removeprefix("---\n"))
        self.assertEqual(head["name"], "compendium")
        self.assertLessEqual(len(head["description"]), 1024)


class Find(unittest.TestCase):
    def test_nearest_folder_holding_compendium(self):
        with tempfile.TemporaryDirectory() as tmp:
            outer, inner = Path(tmp) / "outer", Path(tmp) / "outer" / "a" / "inner"
            (outer / ".compendium").mkdir(parents=True)
            (inner / ".compendium").mkdir(parents=True)
            (inner / "b").mkdir()
            self.assertEqual(config.find(outer / "a"), outer.resolve())
            self.assertEqual(config.find(inner / "b"), inner.resolve())
            self.assertEqual(config.find(inner), inner.resolve())
            self.assertIsNone(config.find(Path(tmp)))


class References(unittest.TestCase):
    def test_every_file_the_skill_names_is_in_it(self):
        for f in SKILL.rglob("*.md"):
            for name in re.findall(
                r"`(?:<skill>/)?((?:references/)?[a-z-]+\.(?:md|schema\.json))`", f.read_text(encoding="utf-8")
            ):
                with self.subTest(file=f.name, name=name):
                    self.assertTrue(any((place / name).is_file() for place in (SKILL, SKILL / "references")))


class Commands(unittest.TestCase):
    def test_skill_names_only_commands_that_exist(self):
        term = {
            "new",
            "check",
            "scaffold",
            "classes",
            "schedule",
            "events",
            "gaps",
            "filed-through",
            "backlog",
            "active",
            "ics",
            "publish",
        }
        for f in SKILL.rglob("*.md"):
            for m in NAMED.finditer(f.read_text(encoding="utf-8")):
                command, sub = m[1], m[2]
                with self.subTest(file=f.name, command=m[0]):
                    self.assertIn(command, cli.COMMANDS)
                    target = cli.COMMANDS[command]
                    if isinstance(target, dict):
                        self.assertIn(sub, target)
                    elif command == "term" and sub:
                        self.assertIn(sub, term)
