"""Tests of the pages that hold a form: Settings and what they write."""

import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from compendium import agents, config, dates, resolve
from compendium.library import agents_page, server, studies

DEGREE = """# ours
university: University of Example  # full name
university_short: UE
program: BSc in Biochemistry
timezone: Europe/London
"""
STUDIES = {
    "university": "University of Example",
    "short": "UE",
    "program": "BSc in Biochemistry",
    "term": "semester",
    "zone": "Europe/London",
    "dates": "day-month 24-hour",
    "name": "",
}


class Forms(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name) / "University"
        self.data.mkdir()
        config.init(self.data)
        (self.data / "Degree.yaml").write_text(DEGREE, encoding="utf-8")
        self.lib = server.Library(self.data, Path(tmp.name) / "cache", "http://localhost:8642")
        self.addCleanup(dates.use, self.data)
        self.agents = {}  # by agent, the reason it cannot be used; one without is not installed
        for patch in (mock.patch.object(agents, "status", self.agent), mock.patch.object(agents_page, "last", (0, []))):
            patch.start()
            self.addCleanup(patch.stop)

    def agent(self, key):
        """Stands in for agents.status()."""
        reason = self.agents.get(key, f"Install {agents.AGENTS[key][0]} to use it here.")
        return {
            "id": key,
            "name": agents.AGENTS[key][0],
            "installed": key in self.agents,
            "usable": not reason,
            "reason": reason,
        }

    def get(self, path):
        dates.use(self.data)
        status, _, body = self.lib.route(path, "")
        return status, body.decode()

    def post(self, path, values):
        dates.use(self.data)
        if path.endswith("/studies"):
            values = {"version": studies.version(self.lib)} | values  # as its page has it
        status, _, body = self.lib.post(
            path, {"Origin": self.lib.address, "Content-Type": "application/json"}, json.dumps(values).encode()
        )
        return status, json.loads(body)

    def text(self, name):
        return (self.data / name).read_text(encoding="utf-8")


class Studies(Forms):
    def test_the_same_again_changes_nothing(self):
        before = self.text("Degree.yaml"), self.text(config.CONFIG)
        self.assertEqual(self.post("/settings/studies", STUDIES), (200, {"go": "/settings"}))
        self.assertEqual((self.text("Degree.yaml"), self.text(config.CONFIG)), before)

    def test_changes_are_written_and_shown(self):
        sent = STUDIES | {
            "term": "",
            "own": "Block",
            "program": "BSc: Physics",
            "dates": "month-day 12-hour",
            "name": "My notes",
        }
        self.assertEqual(self.post("/settings/studies", sent)[0], 200)
        self.assertEqual(
            self.text("Degree.yaml"), DEGREE.replace("BSc in Biochemistry", '"BSc: Physics"') + "term: block\n"
        )
        self.assertEqual(config.read(self.data)[0], {"site": {"dates": "month-day 12-hour", "name": "My notes"}})
        page = self.get("/settings/studies")[1]
        for part in (
            "<title>Your studies · My notes</title>",
            'value="Block"'.lower(),
            'value="BSc: Physics"',
            'value="month-day 12-hour" selected',
            "dataset.dates = 'month-day 12-hour'",
        ):
            self.assertIn(part, page)

    def test_the_folder_names_a_compendium_without_a_name(self):
        self.assertIn("<title>Settings · University</title>", self.get("/settings")[1])
        self.assertIn('placeholder="University"', self.get("/settings/studies")[1])

    def test_what_is_missing_or_unknown_is_refused(self):
        self.assertEqual(
            self.post("/settings/studies", STUDIES | {"program": " "}),
            (422, {"error": "The program is missing.", "at": "program"}),
        )
        self.assertEqual(self.post("/settings/studies", STUDIES | {"zone": "Nowhere/Here"})[0], 422)
        self.assertEqual(self.post("/settings/other", {})[0], 404)
        self.assertEqual(self.text("Degree.yaml"), DEGREE)

    def test_a_broken_file_is_left_alone(self):
        (self.data / "Degree.yaml").write_text("university: [\n", encoding="utf-8")
        status, reply = self.post("/settings/studies", STUDIES)
        self.assertEqual(status, 422)
        self.assertIn("Degree.yaml has a problem to fix first: line", reply["error"])
        for text in ("- university\n", "university\n"):  # YAML, but not of a degree
            with self.subTest(text=text):
                (self.data / "Degree.yaml").write_text(text, encoding="utf-8")
                status, reply = self.post("/settings/studies", STUDIES)
                self.assertEqual(status, 422)
                self.assertIn("Degree.yaml has a problem to fix first: it must hold names", reply["error"])
                self.assertEqual(self.text("Degree.yaml"), text)

    def test_a_new_compendium_gets_its_degree(self):
        (self.data / "Degree.yaml").unlink()
        self.assertEqual(self.post("/settings/studies", STUDIES | {"term": "quarter"})[0], 200)
        self.assertEqual(resolve.read(self.data / "Degree.yaml")["term"], "quarter")

    def test_a_page_from_before_another_change_is_refused(self):
        version = re.search(r'name="version" value="(\w+)"', self.get("/settings/studies")[1])[1]
        (self.data / "Degree.yaml").write_text(DEGREE.replace("Biochemistry", "Physics"), encoding="utf-8")
        status, reply = self.post("/settings/studies", STUDIES | {"version": version})
        self.assertEqual(
            (status, "Reload the page" in reply["error"], "Physics" in self.text("Degree.yaml")), (422, True, True)
        )

    def test_both_files_change_or_neither(self):
        before, real = self.text(config.CONFIG), os.replace

        def replace(a, b):
            if Path(b).name == "Degree.yaml":
                raise OSError(28, "No space left on device")
            real(a, b)

        with mock.patch.object(os, "replace", replace), mock.patch("traceback.print_exc"):
            status, reply = self.post("/settings/studies", STUDIES | {"name": "Mine", "program": "MSc"})
        self.assertEqual((status, reply), (500, {"error": "This could not be saved: No space left on device."}))
        self.assertEqual((self.text(config.CONFIG), self.text("Degree.yaml")), (before, DEGREE))
        self.assertEqual(list(self.data.rglob("*.part")), [])


class Dates(unittest.TestCase):
    def test_each_look(self):
        day, seen = dates.dt.date(2027, 2, 10), []
        with tempfile.TemporaryDirectory() as folder:
            for look in dates.FORMATS:
                config.change(Path(folder), site={"dates": look})
                dates.use(Path(folder))
                seen.append(
                    (
                        dates.short(day),
                        dates.long(day, year=True),
                        dates.time("00:05"),
                        dates.times("11:00", "12:30"),
                        dates.times("09:00", "10:00"),
                    )
                )
            config.change(Path(folder), site={"dates": None})
            dates.use(Path(folder))
        self.assertEqual(
            seen,
            [
                ("Wed 10 Feb", "Wednesday 10 February 2027", "00:05", "11:00–12:30", "09:00–10:00"),
                ("Wed 10 Feb", "Wednesday 10 February 2027", "12:05 AM", "11:00 AM–12:30 PM", "9:00–10:00 AM"),
                ("Wed, Feb 10", "Wednesday, February 10, 2027", "00:05", "11:00–12:30", "09:00–10:00"),
                ("Wed, Feb 10", "Wednesday, February 10, 2027", "12:05 AM", "11:00 AM–12:30 PM", "9:00–10:00 AM"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
