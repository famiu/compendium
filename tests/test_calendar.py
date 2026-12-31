"""Tests of the Calendar and Agents pages of Settings. GitHub and the agents are stand-ins."""

import threading
from unittest import mock

from compendium import agents, config, ical, resolve
from compendium.library import agents_page, calendar_page, views
from tests.test_forms import Forms
from tests.test_records import GitHub

TERM = """# ours
name: Spring 2027
number: 1
first_class: 2027-01-11  # a Monday
courses:
  - {code: CHEM204, name: Physical Chemistry, slots: ["Mon 09:00-10:30 @ S2.14"]}
events:
  - {date: 2027-02-12, scope: [CHEM204], kind: Deadline, title: Problem sheet 3}
"""


class Calendar(Forms):
    def setUp(self):
        super().setUp()
        self.term = self.data / "Terms" / "01. Spring 2027"
        (self.term / "Physical Chemistry").mkdir(parents=True)
        (self.term / "Term.yaml").write_text(TERM, encoding="utf-8")
        notes = self.term / "Physical Chemistry" / "Class Notes" / "Transcribed"
        notes.mkdir(parents=True)
        (notes / ".gitkeep").touch()
        self.github, self.state = GitHub(), "ready"
        calendar_page.address.cache_clear()
        for patch in (
            mock.patch.object(ical, "gh", self.github),
            mock.patch.object(ical, "gh_state", lambda: self.state),
            mock.patch.object(resolve, "now_in", lambda data: resolve.dt.datetime(2027, 2, 10, 8, 12)),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def page(self):
        return self.get("/settings/calendar")[1]

    def ask(self, **sent):
        return self.post("/settings/calendar", sent)

    def turn_on(self):
        self.assertEqual(self.ask(do="on"), (200, {}))
        return next(iter(self.github.gists))

    def test_what_is_still_to_do_before_it_is_on(self):
        for state, shown, hidden in (
            (
                "missing",
                ("1. Install it:", "2. Open a terminal and sign in:", "GitHub CLI not found", "data-on disabled"),
                ("Not signed in yet",),
            ),
            (
                "old",
                ("1. Update it:", "GitHub CLI out of date", "data-on disabled"),
                ("Install it", "Not signed in yet"),
            ),
            (
                "signed out",
                ("<p>Open a terminal and sign in:", "Not signed in yet", "data-on disabled"),
                ("Install it", "not found"),
            ),
            ("ready", ("data-on>Turn on",), ("Install it", "gh auth login", "Not signed in yet")),
        ):
            self.state = state
            page = self.page().partition("</header>")[2].partition("</main>")[0]
            for text in shown:
                self.assertIn(text, page)
            for text in hidden:
                self.assertNotIn(text, page)
            self.assertIn(f'data-state="{state}"', page)
            status, now = self.ask(do="check")  # what the open page is then changed to
            self.assertEqual((status, now["state"]), (200, state))
            self.assertIn(now["panel"], page)
        self.assertIn("<b>Calendar</b><small>Off</small>", self.get("/settings")[1])

    def test_on_and_off(self):
        gist = self.turn_on()
        self.assertEqual(self.ask(do="on"), (200, {}))  # pressed twice
        self.assertEqual(list(self.github.gists), [gist])
        self.assertIn(f"https://gist.githubusercontent.com/you/{gist}/raw/university.ics", self.page())
        self.assertIn("<b>Calendar</b><small>On</small>", self.get("/settings")[1])
        self.assertEqual(self.ask(do="off"), (200, {}))
        self.assertEqual(self.github.gists, {})
        self.assertIn("data-on>Turn on", self.page())

    def test_github_is_asked_while_others_can_write(self):
        def asked(*args):
            free.append(self.lib.writing.acquire(blocking=False))
            if free[-1]:
                self.lib.writing.release()
            return self.github(*args)

        free = []
        with mock.patch.object(ical, "gh", asked):
            self.turn_on()
            self.ask(do="remind", kind="Exam", value="1d")
            self.ask(do="off")
        self.assertTrue(len(free) == 3 and all(free))

    def test_a_reminder_is_saved_and_published(self):
        gist = self.turn_on()
        config.change(self.data, calendar={"reminders": {"Admin": ["5d"]}})
        self.assertEqual(self.ask(do="remind", kind="Deadline", value="7d 1d")[0], 200)
        self.assertEqual(
            config.read(self.data)[0]["calendar"]["reminders"], {"Admin": ["5d"], "Deadline": ["7d", "1d"]}
        )
        self.assertIn("20270205T090000Z", self.github.gists[gist])
        self.assertEqual(self.ask(do="remind", kind="time", value="08:00")[0], 200)
        self.assertIn("20270205T080000Z", self.github.gists[gist])
        before = self.text(config.CONFIG)
        self.assertEqual(self.ask(do="remind", kind="Assessment", value="1d")[0], 200)  # as it is by itself
        self.assertEqual(self.text(config.CONFIG), before)
        for kind, value in (("Admin", "1d"), ("Exam", "soon"), ("time", "25:00"), ("Exam", None)):
            self.assertEqual(self.ask(do="remind", kind=kind, value=value)[0], 422)

    def test_a_reminder_written_by_hand_is_shown_and_kept(self):
        self.turn_on()
        config.change(
            self.data, calendar={"reminders": {"Exam": ["1d", "14d", "3d"], "Deadline": ["1d", "3d"], "time": "07:45"}}
        )
        page = self.page()
        for shown in (
            '<option value="14d 3d 1d" selected>2 weeks, 3 days and 1 day before</option>',
            '<option value="3d 1d" selected>3 days and 1 day before</option>',
            '<option value="07:45" selected>07:45</option>',
        ):
            self.assertIn(shown, page)
        self.assertEqual(
            [calendar_page.words(d) for d in ((), (0,), (1, 0), (7,))],
            ["None", "On the day", "1 day before and on the day", "1 week before"],
        )

    def test_a_failure_is_told_and_what_was_chosen_is_kept(self):
        self.github.down = "gh gist failed: error connecting to api.github.com"
        self.assertEqual(self.ask(do="on"), (422, {"error": "GitHub could not be reached. Try again later."}))
        self.github.down = ""
        self.turn_on()
        self.github.down = "GitHub did not answer in time"
        status, reply = self.ask(do="remind", kind="Exam", value="1d")
        self.assertEqual(
            (status, reply["fault"]),
            (
                200,
                "Saved, but the calendar on your phone is not up to date. GitHub could not be reached. Try again later.",
            ),
        )
        self.assertEqual(config.read(self.data)[0]["calendar"]["reminders"], {"Exam": ["1d"]})
        self.assertEqual(self.ask(do="off")[0], 422)
        self.assertIn("Not up to date</small>", self.get("/settings")[1])
        self.assertIn("GitHub could not be reached.", self.page())

    def test_the_last_day_brings_the_classes(self):
        gist = self.turn_on()
        self.assertNotIn("SUMMARY:Physical Chemistry\r\n", self.github.gists[gist])
        self.assertIn('data-last="01. Spring 2027" data-min="2027-01-12" data-near="2027-02-12"', self.page())
        self.assertEqual(self.ask(do="last", term="01. Spring 2027", day="2027-04-23"), (200, {"note": ""}))
        self.assertEqual(
            self.text("Terms/01. Spring 2027/Term.yaml"),
            TERM.replace("a Monday\n", "a Monday\nlast_class: 2027-04-23\n"),
        )
        self.assertIn("SUMMARY:Physical Chemistry\r\n", self.github.gists[gist])
        self.assertNotIn("Add it</button>", self.page())
        self.assertEqual(self.ask(do="last", term="01. Spring 2027", day="2027-04-30")[0], 422)  # it has one

    def test_a_last_day_that_does_not_fit_is_refused(self):
        self.turn_on()
        path = self.term / "Term.yaml"
        self.assertEqual(self.ask(do="last", term="01. Spring 2027", day="2027-01-11")[0], 422)
        self.assertEqual(self.ask(do="last", term="../..", day="2027-04-23")[0], 422)
        self.assertEqual(self.ask(do="last", term="01. Spring 2027", day="soon")[0], 422)
        moved = TERM + "exceptions:\n  - {date: 2027-04-19, course: CHEM204, kind: Cancelled}\n"
        path.write_text(moved, encoding="utf-8")
        status, reply = self.ask(do="last", term="01. Spring 2027", day="2027-04-12")
        self.assertEqual(
            (status, reply["error"][:98]),
            (
                422,
                "Compendium has recorded a cancelled class of Physical Chemistry on Mon 19 Apr 2027, which would no l"[
                    :98
                ],
            ),
        )
        self.assertNotIn(str(self.data), reply["error"])
        self.assertEqual(path.read_text(encoding="utf-8"), moved)

    def test_a_changed_term_is_published(self):
        gist = self.turn_on()
        name = "Chemistry of Everything"
        with mock.patch.object(calendar_page.threading, "Thread", lambda target, daemon: mock.Mock(start=target)):
            path = self.term / "Term.yaml"
            path.write_text(TERM.replace("Physical Chemistry", name), encoding="utf-8")
            (self.term / "Physical Chemistry").rename(self.term / name)
            before = dict(self.github.gists)
            calendar_page.republish(self.lib)
            self.assertNotEqual(self.github.gists, before)
            self.github.down = "GitHub did not answer in time"
            path.write_text(
                TERM.replace("Physical Chemistry", name).replace("a Monday\n", "a Monday\nlast_class: 2027-04-23\n"),
                encoding="utf-8",
            )
            calendar_page.republish(self.lib)
            self.assertEqual(self.lib.calendar_fault, "GitHub could not be reached. Try again later.")
            self.github.down = ""
            self.assertIn("not up to date", self.page())
            self.assertEqual(self.lib.calendar_fault, "")
            self.assertIn(f"SUMMARY:{name}", self.github.gists[gist])

    def test_a_change_by_anyone_is_published(self):
        gist = self.turn_on()
        path, now = self.term / "Term.yaml", [1000.0]
        with (
            mock.patch.object(calendar_page.threading, "Thread", lambda target, daemon: mock.Mock(start=target)),
            mock.patch.object(calendar_page, "monotonic", lambda: now[0]),
        ):

            def follow(times=3):
                return [calendar_page.follow(self.lib) for _ in range(times)]

            self.assertEqual(follow(), [True, True, False])  # as the server starts
            calls = len(self.github.calls)
            self.assertEqual(follow(), [False] * 3)
            self.assertEqual(len(self.github.calls), calls)

            path.write_text(TERM.replace("Problem sheet 3", "Essay"), encoding="utf-8")
            self.assertTrue(calendar_page.follow(self.lib))
            path.write_text(TERM.replace("Problem sheet 3", "Final essay"), encoding="utf-8")
            self.assertTrue(calendar_page.follow(self.lib))
            self.assertIn("Problem sheet 3", self.github.gists[gist])  # it is still being changed
            self.assertEqual(follow(2), [True, False])
            self.assertIn("Final essay", self.github.gists[gist])

            path.write_text("courses: [", encoding="utf-8")
            follow()
            self.assertIn("Final essay", self.github.gists[gist])
            self.assertEqual(calendar_page.summary(self.lib), "Not up to date")

            self.github.down = "GitHub did not answer in time"
            path.write_text(TERM.replace("Problem sheet 3", "Report"), encoding="utf-8")
            follow()
            self.github.down = ""
            self.assertEqual(follow(), [False] * 3)
            now[0] += calendar_page.AGAIN + 1
            follow()
            self.assertIn("Report", self.github.gists[gist])
            self.assertEqual(self.lib.calendar_fault, "")
            self.assertEqual(calendar_page.summary(self.lib), "On")

    def test_nothing_is_published_while_it_is_off(self):
        for _ in range(3):
            calendar_page.follow(self.lib)
        self.assertFalse(calendar_page.follow(self.lib))
        self.assertEqual(self.github.calls, [])

    def test_two_presses_make_one_calendar(self):
        threads = [threading.Thread(target=self.ask, kwargs={"do": "on"}) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(self.github.gists), 1)


class Agents(Forms):
    def rows(self, setup=False):
        agents_page.last = 0, []
        return {r["id"]: r for r in agents_page.drawn(setup)}

    def test_each_state(self):
        self.agents = {
            "claude": "",
            "codex": agents.sign_in("codex"),
            "opencode": "Update OpenCode: run `opencode upgrade`.",
        }
        rows = self.rows()
        self.assertEqual(
            {k: r["state"] for k, r in rows.items()},
            {"claude": "ready", "codex": "out", "opencode": "other", "antigravity": "absent"},
        )
        self.assertTrue(rows["claude"]["said"].endswith("</svg>Ready"))
        self.assertEqual(
            [rows[k]["said"] for k in ("codex", "opencode", "antigravity")],
            ["Not signed in", "Update OpenCode: run <code>opencode upgrade</code>", "Not installed"],
        )
        self.assertNotIn("terminal", rows["claude"]["steps"])
        self.assertIn("<p>Open a terminal and sign in:</p>", rows["codex"]["steps"])
        self.assertNotIn("install", rows["codex"]["steps"])
        self.assertIn(f"<p>1. Open {agents_page.TERMINAL} and install it:</p>", rows["antigravity"]["steps"])
        page = self.get("/settings/agents")[1]
        self.assertIn('data-agent="codex" data-state="out" open>', page)
        self.assertEqual(page.count(" open><summary>"), 1)

    def test_the_words_of_setup(self):
        line = "Once you’ve signed in, setup continues automatically."
        self.agents = {"codex": agents.sign_in("codex"), "claude": ""}
        self.assertFalse(any(line in r["steps"] for r in self.rows().values()))
        rows = self.rows(True)
        self.assertEqual([k for k, r in rows.items() if line in r["steps"]], ["codex", "opencode", "antigravity"])
        self.assertEqual(rows["opencode"]["said"], "")
        self.agents = {}
        agents_page.last = 0, []
        self.assertIn('data-agent="claude" data-state="absent" open>', agents_page.form(self.lib, setup=True))

    def test_the_commands_are_of_the_system(self):
        with mock.patch.object(agents_page, "SYSTEM", "windows"):
            rows = self.rows()
            self.assertIn("irm https://claude.ai/install.ps1 | iex", rows["claude"]["steps"])
            self.assertIn(
                '<p>Install OpenCode and sign in, following <a class="act" href="https://opencode.ai/docs/" target="_blank" rel="noopener">its own guide</a>.</p>',
                rows["opencode"]["steps"],
            )
        self.assertEqual(agents_page.AGENTS.keys(), agents.AGENTS.keys())
        self.assertLessEqual({a[0] for a in agents_page.AGENTS.values()}, views.makers().keys())

    def test_the_row_under_settings(self):
        for ready, said in (
            ((), "None is ready yet"),
            (("claude",), "Claude Code is ready"),
            (("claude", "codex"), "Claude Code and Codex are ready"),
            (("claude", "codex", "opencode"), "Claude Code, Codex and OpenCode are ready"),
        ):
            self.agents, agents_page.last = dict.fromkeys(ready, ""), (0, [])
            self.assertIn(f"<b>Agents</b><small>{said}</small>", self.get("/settings")[1])

    def test_the_page_asks_again(self):
        self.assertEqual(self.post("/settings/agents", {"do": "check"})[1]["agents"][0]["state"], "absent")
        self.agents = {"claude": ""}
        agents_page.last = agents_page.last[0] - 3, agents_page.last[1]
        self.assertEqual(self.post("/settings/agents", {"do": "check"})[1]["agents"][0]["state"], "ready")
        self.assertEqual(self.post("/settings/agents", {})[0], 422)
