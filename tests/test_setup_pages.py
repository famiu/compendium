import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from compendium import config, habits, resolve
from compendium.library import agents_page, server, setup_pages, studies

STUDIES = {
    "university": "University of Example",
    "short": "UE",
    "program": "Biology",
    "term": "quarter",
    "zone": "Europe/London",
    "dates": "Wed 10 Feb, 14:00",
    "name": "",
}
TERM = {
    "name": "Fall 2030",
    "number": "1",
    "first": "2030-09-02",
    "last": "",
    "version": "",
    "courses": [
        {
            "code": "BIO101",
            "name": "Biology",
            "was": "",
            "times": [{"days": [0], "start": "09:00", "end": "10:00", "room": ""}],
        }
    ],
}


class Setup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name).resolve() / "University"
        self.data.mkdir()
        config.init(self.data)
        self.agent = True
        self.enterContext(
            mock.patch.object(
                agents_page.agents,
                "status",
                lambda agent: {
                    "id": agent,
                    "name": agent,
                    "installed": True,
                    "usable": self.agent,
                    "reason": "" if self.agent else "No.",
                },
            )
        )
        self.enterContext(mock.patch.object(agents_page, "last", (0, [])))
        self.enterContext(mock.patch.object(agents_page, "NOW", 0))
        self.lib = server.Library(self.data, self.data.parent / "cache", "http://localhost:8642")
        STUDIES["dates"] = config.site(self.data)["dates"]

    def get(self, path):
        code, headers, body = self.lib.route(path, "")
        return headers["Location"] if code == 302 else body.decode()

    def post(self, step="", status=200, **sent):
        if step == "studies":
            sent["version"] = studies.version(self.lib)
        code, _, body = self.lib.post(
            "/setup" + ("/" + step if step else ""),
            {"Origin": self.lib.address, "Content-Type": "application/json"},
            json.dumps(sent).encode(),
        )
        self.assertEqual(code, status, body)
        return json.loads(body).get("go")

    def test_the_steps(self):
        self.assertEqual(self.get("/"), "/setup/welcome")
        self.assertIn('href="/setup/studies">Get started', self.get("/setup/welcome"))  # an agent is ready
        self.assertIn("Step 1 of 6", self.get("/setup/studies"))
        self.assertEqual(self.get("/setup/term"), "/")  # not reached
        self.assertIn(
            "missing",
            json.loads(
                self.lib.post(
                    "/setup/studies",
                    {"Origin": self.lib.address, "Content-Type": "application/json"},
                    json.dumps(STUDIES | {"program": "", "version": studies.version(self.lib)}).encode(),
                )[2]
            )["error"],
        )
        self.assertEqual(self.post("studies", **STUDIES), "/setup/term")
        self.assertEqual(self.get("/"), "/setup/term")
        self.assertEqual(self.get("/setup/welcome"), "/")  # once only
        self.assertIn("Your quarter", self.get("/setup/term"))
        self.assertEqual(self.post("term", **TERM), "/setup/study")
        term = next(self.data.glob("Terms/*/Term.yaml"))
        self.assertEqual(resolve.load(term.parent).name, "Fall 2030")
        self.assertTrue((self.data / "Inbox").is_dir())
        page = self.get("/setup/term")  # back again, and what was filled in is there
        self.assertIn('value="Fall 2030"', page)
        self.assertIn("BIO101", page)
        self.assertEqual(self.post("studies", **STUDIES), "/setup/term")
        self.assertEqual(self.get("/"), "/setup/study")  # as far as it was
        for step, to in (
            ("study", "/setup/degree"),
            ("degree", "/setup/coursework"),
            ("coursework", "/setup/calendar"),
            ("calendar", "/"),
        ):
            self.assertEqual(self.post(next=step), to)
        self.assertFalse((self.data / setup_pages.STATE).exists())
        self.assertIn("<main", self.get("/"))
        self.assertEqual(self.get("/setup"), "/")
        self.assertEqual(self.post(next="study"), "/")
        self.post(status=200, plain=True)
        self.assertFalse((self.data / setup_pages.STATE).exists())

    def test_without_an_agent(self):
        self.agent = False
        self.assertIn('href="/setup/agent">Get started', self.get("/setup/welcome"))
        self.assertIn("First, let’s set up your agent.", self.get("/setup/welcome"))
        self.assertIn("Continue without an agent", self.get("/setup/agent"))
        self.assertEqual(self.post(plain=True), "/setup/studies")
        self.assertEqual(self.get("/"), "/setup/studies")
        self.assertIn("Step 1 of 3", self.get("/setup/studies"))
        self.post("studies", **STUDIES)
        self.assertEqual(self.post("term", **TERM), "/setup/calendar")
        with mock.patch.object(setup_pages.calendar_page.ical, "gh_state", lambda: "missing"):
            self.assertIn("Step 3 of 3", self.get("/setup/calendar"))
        self.post(next="study", status=422)
        self.assertEqual(self.post(next="calendar"), "/")

    def test_a_ready_agent_goes_on(self):
        self.agent = False
        self.get("/")
        self.assertEqual(self.post(next="agent"), "/setup/studies")
        self.assertIn("Step 1 of 6", self.get("/setup/studies"))

    def test_the_results_come_last_when_a_job_was_begun(self):
        self.post("studies", **STUDIES)
        self.post("term", **TERM)
        chat = self.lib.ask.new()
        self.lib.ask.chats[chat.path.stem] = chat
        chat.events = [{"ask": "", "agent": "claude", "aside": "degree", "about": [], "queued": True, "at": 1.0}]
        self.assertIn("data-study", self.get("/setup/study"))
        groups = {key: [] for key in (*habits.GROUPS, "other")} | {"explanations": ["Explain with worked examples."]}
        self.assertEqual(self.post("study", groups=groups, version=""), "/setup/degree")
        self.assertIn("Explain with worked examples.", (self.data / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertIn("data-next>Continue", self.get("/setup/degree"))  # its job was begun
        self.post(next="degree")
        self.assertIn("data-next>Skip", self.get("/setup/coursework"))
        self.post(next="coursework")
        self.assertEqual(self.post(next="calendar"), "/setup/end")
        self.assertIn("Degree and grades", self.get("/setup/end"))
        self.assertEqual(self.get("/"), "/setup/end")
        self.assertEqual(self.post(done=True), "/")

    def test_a_folder_that_was_set_up_already_has_no_setup(self):
        (self.data / "Degree.yaml").write_text(
            "university: U\nuniversity_short: U\nprogram: P\ntimezone: Europe/London\n", encoding="utf-8"
        )
        self.assertIn("<main", self.get("/"))
        self.assertEqual(self.get("/setup/studies"), "/")


if __name__ == "__main__":
    unittest.main()
