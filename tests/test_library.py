"""Tests of the Library.

Usage: uv run python -m unittest tests.test_library
"""

import datetime as dt
import html
import io
import json
import os
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from PIL import Image

from compendium import bank, diagrams, document, engine, exceptions, resolve
from compendium.library import courses, rendering, review, server, teaching
from compendium.library.schedule import entries

DOCUMENT = r"""---
title: "Test: rendering $x^2$"
course: TST1001
date: 2026-11-09
kind: Problem set
sources: [2026-11-02]
---
The roots of $ax^2 + bx + c = 0$ are

$$x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a}$$

## A. Code

<problem id="sum" title="Sum" marks="5" priority="first">

```c
int sum(int *a, int n) { int s = 0; for (int i = 0; i < n; i++) s += a[i]; return s; }
```

<solution>
Add each element: $\sum_{i=0}^{n-1} a_i$, in $O(n)$ time.
</solution>

</problem>
"""

BANK = """version: 2
title: "Test bank"
sections:
  - title: "Maths"
    questions:
      - id: q1
        question: "What is $2^3$?"
        answer: "8"
        wrong: ["6", "9", "16"]
        why: "$2 \\\\cdot 2 \\\\cdot 2 = 8$."
"""

TRANSCRIPT = """---
title: "TST1001 Test: 2026-11-09"
course: TST1001
date: 2026-11-09
source: "Test [A]/Class Notes/Originals/2026-11-09.pdf"
---
## Rates [? p1]

The rate is $k$ [? p1: could be K] per second.

$$v = k x^2$$

[? p2: the exponent]

| Step | Value |
|---|---|
| 1 | 4 [fixed p2: the scan writes 5] |

```c
int x = 1;  // [? p3]
int y = 2;  // [? p3]
```
"""

FONTS = re.compile(r"<style>@font-face.*?</style>|base64,[A-Za-z0-9+/=]+", re.DOTALL)
BANK_FONTS = re.compile(r'<style id="bank-fonts">.*?</style>', re.DOTALL)


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        data = Path(cls.tmp.name) / "data"
        cls.doc = "Terms/01. Test 2026-27/Test [A]/Practice/2026-11-09 Test problem set.md"
        cls.bank = "Terms/01. Test 2026-27/Test [A]/Practice/2026-11-09 Test MCQs.yaml"
        for rel, text in ((cls.doc, DOCUMENT), (cls.bank, BANK)):
            (data / rel).parent.mkdir(parents=True, exist_ok=True)
            (data / rel).write_text(text, encoding="utf-8")
        cls.data = data
        cls.renderer = rendering.Renderer(data, Path(cls.tmp.name) / "cache")
        cls.around = '<div class="lib-nav"></div>', '<div class="trail"></div>'

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_document_viewed_and_exported_carry_the_same_content(self):
        viewed = self.renderer.page(self.renderer.content(self.doc), self.around)
        exported = self.renderer.page(self.renderer.content(self.doc), None)
        self.assertIn('class="lib-nav', viewed)
        self.assertIn('src:url("/_library/fonts/', viewed)
        self.assertNotIn('class="lib-nav', exported)
        self.assertIn("base64,", exported)
        self.assertIn("<math", viewed)
        for part in self.around:
            self.assertEqual(viewed.count(part), 1)
            viewed = viewed.replace(part, "")
        self.assertEqual(
            FONTS.sub("", viewed.replace(" in-site has-contents", " has-contents", 1)), FONTS.sub("", exported)
        )

    def test_exported_document_is_the_built_page(self):
        out = Path(self.tmp.name) / "built.html"
        document.build(self.data / self.doc, out, "practice", rendering.REQUIRE["practice"])
        exported = self.renderer.page(self.renderer.content(self.doc), None)
        self.assertEqual(FONTS.sub("", exported), FONTS.sub("", out.read_text(encoding="utf-8")))

    def test_bank_viewed_and_exported_carry_the_same_content(self):
        viewed, problems = self.renderer.bank(self.bank, self.around[0])
        self.assertEqual(problems, [])
        exported, _ = self.renderer.bank(self.bank, "")
        assert viewed is not None and exported is not None
        out = Path(self.tmp.name) / "built-bank.html"
        self.assertEqual(bank.build(self.data / self.bank, out), [])
        self.assertIn('class="lib-nav', viewed)

        # Only the page in the Library may ask it for something.
        def strip(s):
            return BANK_FONTS.sub("", s.replace(self.around[0], "")).replace("connect-src 'self'", "connect-src 'none'")

        self.assertIn("connect-src 'none'", exported)
        self.assertEqual(strip(viewed), strip(exported))
        self.assertEqual(strip(exported), strip(out.read_text(encoding="utf-8")))

    def test_a_source_that_is_not_utf_8_text_has_a_problem_to_fix(self):
        lib = server.Library(self.data, Path(self.tmp.name) / "cache", "http://compendium.localhost:8642")
        path = self.data / "Terms/01. Test 2026-27/Test [A]/Practice/2026-11-10 Latin.md"
        path.write_bytes("---\ntitle: T\n---\ncafé\n".encode("latin-1"))
        self.addCleanup(path.unlink)
        status, _, page = lib.route("/test-2026-27/Test [A]/practice/2026-11-10 Latin", "")
        self.assertEqual((status, b"not UTF-8 text" in page), (422, True))
        self.assertIn(b"Has problems to fix", lib.route("/test-2026-27/Test [A]/", "")[2])


DIAGRAMS = """---
title: "TST1001 Test: 2026-11-10"
course: TST1001
date: 2026-11-10
source: "Test [A]/Class Notes/Originals/2026-11-10.pdf"
---
## Graphs

A graph:

```dot
digraph { a -> b }
```

## Trees

Another:

```dot
digraph { root -> left; root -> right }
```
"""


class Figures(unittest.TestCase):
    """Diagrams: a viewed page leaves those not drawn yet to its script, each is drawn
    once for its code, and listing pages draw none."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.rel = "Terms/01. Test 2026-27/Test [A]/Class Notes/Transcribed/2026-11-10.md"
        self.src = self.data / self.rel
        self.src.parent.mkdir(parents=True)
        self.src.write_text(DIAGRAMS, encoding="utf-8")
        self.lib = server.Library(self.data, Path(self.tmp.name) / "cache", "http://compendium.localhost:8642")
        self.draws = []
        real = diagrams.draw
        patcher = mock.patch.object(
            diagrams, "draw", side_effect=lambda *a, **k: self.draws.append(a[:2]) or real(*a, **k)
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def get(self, query: str = "") -> tuple[int, dict[str, str], bytes]:
        return self.lib.route(at(self.lib, self.rel), query)

    def keys(self, page: str) -> list[str]:
        return re.findall(r'data-figure="([0-9a-f]+)"', page)

    def test_a_viewed_page_leaves_its_diagrams_to_its_script_until_they_are_drawn(self):
        status, _, body = self.get()
        page = body.decode()
        self.assertEqual(status, 200)
        self.assertEqual(self.draws, [])
        keys = self.keys(page)
        self.assertEqual(len(keys), 2)
        self.assertIn("Drawing the diagram", page)
        self.assertIn("figure.diagram[data-figure]", page)  # the script that asks for them
        for key in keys:
            status, _, body = self.get("figure=" + key)
            self.assertEqual(status, 200)
            self.assertTrue(json.loads(body)["svg"].startswith("<svg"))
        page = self.get()[2].decode()
        self.assertEqual(self.keys(page), [])
        self.assertNotIn("figure.diagram[data-figure]", page)
        self.assertEqual(page.count('class="diagram-dot"'), 2)
        self.assertEqual(len(self.draws), 2)

    def test_an_export_has_every_diagram_drawn(self):
        status, _, body = self.get("download")
        self.assertEqual(status, 200)
        self.assertEqual(self.keys(body.decode()), [])
        self.assertEqual(body.decode().count('class="diagram-dot"'), 2)

    def test_a_diagram_that_fails_shows_its_error_then_the_page_its_problems(self):
        self.src.write_text(DIAGRAMS.replace("digraph { a -> b }", "digraph { a -> }"), encoding="utf-8")
        key = self.keys(self.get()[2].decode())[0]
        status, _, body = self.get("figure=" + key)
        self.assertEqual(status, 422)
        self.assertTrue(json.loads(body)["error"].startswith("Line 11: the dot block failed"))
        status, _, body = self.get()
        self.assertEqual(status, 422)
        self.assertIn('<span class="ln">line 11</span><span class="msg">dot block failed', body.decode())


FRONT = """---
title: "{title}"
course: TST1001
date: 2026-11-09
kind: Study guide
sources: [2026-11-02]
{more}---
"""

# Documents of every kind of content that a list reads or passes over, by name.
GUIDES = {
    "Formulas": FRONT.format(title="Limits of $\\\\frac{1}{x}$ & <more>", more="")
    + """
$$\\int_0^1 x\\,dx$$

When $x < 1$, the **limit** exists. It is `f(x)` & no more: see *below* for all of the cases it has.

## 1. The rule $\\frac{a}{b}$ for `len(x) < 2`

Text.

## A. *Second* ★ & third

### 2. Under it $x_1$

## The rule $\\frac{a}{b}$ for `len(x) < 2`
""",
    "Code first": FRONT.format(title="Code", more="")
    + """
```python
print("<p>no</p>")
```

- a list

> a quote

<note title="Note $x$">
In a callout.
</note>

$x$

[Alone](https://example.com)

## Only
""",
    "Problems": FRONT.format(title="Practice", more="")
    + """
## Read

<added title="Worked by the agent">
Added.
</added>

## Work

<set title="Shared $s$">

What they share.

<problem id="a" title="Find $y^2$" marks="2">
What is it?
</problem>

<problem id="b">
Say how `x` *works*.

<solution>
Like this.
</solution>
</problem>

</set>

<problem id="c" title="Choose">

<choices>
- [x] $1$
- [ ] $2$
</choices>

</problem>
""",
    "Set first": FRONT.format(title="Set", more="").replace("Study guide", "Mock exam")
    + """
## All

<set>

Shared.

<problem id="a">
One.
</problem>

<problem id="b">
Two.
</problem>

</set>
""",
    "Picks": FRONT.format(title="Picks", more='summary: "Short & <1 page."\nshortcuts: ["Cost $n$", Last]\n')
    + "\nText.\n\n## 1. First\n\n## 2. Cost $n$\n\n## Last\n",
    "Drawings": FRONT.format(title="Drawings", more="")
    + """
```svg
<svg viewBox="0 0 10 10"><desc>A box</desc><rect width="9" height="9" fill="none"/></svg>
```

Caption: A box.

```dot
digraph { a -> b }
```

```activity Try it
<p>First?</p><script>const a = 1;</script>
```

After the drawings.
""",
    "Empty": FRONT.format(title="Empty", more=""),
    "No kind": FRONT.format(title="T", more="").replace("kind: Study guide\n", "") + "\nText.\n",
    "No front matter": "## Text\n",
    "Bad YAML": "---\ntitle: [\n---\nText.\n",
    "Bad shortcut": FRONT.format(title="T", more="shortcuts: [None]\n") + "\n## One\n",
    "Bad formula": FRONT.format(title="T", more="") + "\n## Fine\n\nThen $\\frac{1$ here.\n",
    "Bad formula in a callout's title": FRONT.format(title="T", more="")
    + '\n<note title="$\\nope$">\nText.\n</note>\n',
    "Bad tag": FRONT.format(title="T", more="") + "\n<problm>\nText.\n</problm>\n",
    "Bad script": FRONT.format(title="T", more="") + "\n```activity Try\n<script>let = = 1</script>\n```\n",
    "Bad drawing": FRONT.format(title="T", more="") + "\n```svg\n<svg><rect/></svg>\n```\n",
}
NOTES = {
    "2026-11-09": TRANSCRIPT + "\n## Example 1\n\n## 2. Heaps $h$ *(crossed out)* [? p2: or $k$]\n",
    "2026-11-10": DIAGRAMS.replace("a -> b", "a -> b // [? p4]"),
    "2026-11-11": TRANSCRIPT + "\nA mark without its page [?].\n",
    "2026-11-12": TRANSCRIPT + "\n<problem id='a'>\nNo.\n</problem>\n",
}


class Lists(unittest.TestCase):
    """What the lists say of a document, which they read without rendering it, is what its page shows."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data, self.cache = Path(tmp.name) / "data", Path(tmp.name) / "cache"
        base = "Terms/01. Test 2026-27/Test [A]/"
        self.guides = {f"{base}Practice/2026-11-09 {name}.md": text for name, text in GUIDES.items()}
        self.notes = {f"{base}Class Notes/Transcribed/{name}.md": text for name, text in NOTES.items()}
        for rel, text in (self.guides | self.notes).items():
            (self.data / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.data / rel).write_text(text, encoding="utf-8")
        self.lib = server.Library(self.data, self.cache, "http://compendium.localhost:8642")

    def course(self) -> str:
        status, _, body = self.lib.route("/test-2026-27/Test [A]/", "")
        self.assertEqual(status, 200)
        return body.decode()

    def rendered(self, rel: str) -> dict | list[str]:
        """What the lists say of a document, taken from its rendered content, or its problems."""
        try:
            content = self.lib.renderer.content(rel, wait=False)
        except document.BuildError as e:
            return e.problems
        return {k: content[k] for k in ("outline", "marks", "shortcuts", "pending", "version")} | {
            "title": content["TITLE"],
            "summary": html.escape(content["summary"]) or teaching.lead(content["BODY"]),
        }

    def listed(self, rel: str) -> Any:
        """What a list says of a document, or its problems."""
        try:
            return self.lib.renderer.listed(rel)
        except document.BuildError as e:
            return e.problems

    def test_a_list_says_what_the_rendered_document_does(self):
        for rel in self.guides | self.notes:
            with self.subTest(rel):
                self.assertEqual(self.listed(rel), self.rendered(rel))
                self.assertEqual(
                    isinstance(self.listed(rel), list), "Bad " in rel or "No " in rel or rel[-5:-3] in ("11", "12")
                )
        said = self.listed(next(rel for rel in self.guides if "Formulas" in rel))
        self.assertTrue(said["summary"].startswith("When <math"), said["summary"])
        self.assertEqual([h["id"] for h in said["outline"]][-1], "the-rule-a-b-for-len-x-2-2")

    def test_a_course_page_renders_no_document(self):
        with (
            mock.patch.object(self.lib.renderer, "content", side_effect=AssertionError),
            mock.patch.object(document, "highlight", side_effect=AssertionError),
            mock.patch.object(document, "activity_page", side_effect=AssertionError),
            mock.patch.object(diagrams, "run_dot", side_effect=AssertionError),
        ):
            page = self.course()
            self.assertEqual(self.course(), page)  # from the cache
        self.assertEqual(page.count("Has problems to fix"), 11)

    def test_a_diagram_that_failed_is_a_problem_in_the_list(self):
        rel = next(rel for rel in self.guides if "Drawings" in rel)
        (self.data / rel).write_text(GUIDES["Drawings"].replace("a -> b", "a ->"), encoding="utf-8")
        self.assertEqual(self.listed(rel)["pending"], 1)
        with self.assertRaises(diagrams.DiagramError):
            self.lib.renderer.figure("dot", "digraph { a -> }\n")
        self.assertIn("dot block failed", self.listed(rel)[0])
        self.assertEqual(self.listed(rel), self.rendered(rel))

    def test_a_document_replaced_by_an_older_file_is_read_again(self):
        rel = next(rel for rel in self.guides if "Picks" in rel)
        self.assertEqual(self.lib.renderer.content(rel)["TITLE"], self.lib.renderer.listed(rel)["title"])
        path = self.data / rel
        path.write_text(GUIDES["Picks"].replace('"Picks"', '"Other"'), encoding="utf-8")
        os.utime(path, (0, 0))
        self.assertEqual(self.lib.renderer.content(rel)["TITLE"], "Other")
        self.assertEqual(self.lib.renderer.listed(rel)["title"], "Other")

    def test_the_cache_is_cleaned_in_the_background(self):
        self.course()
        rel = next(rel for rel in self.guides if "Picks" in rel)
        entry = self.cache / (rel + ".list.json")
        self.assertTrue(entry.is_file())
        (self.data / rel).unlink()
        self.course()
        kept = set(self.cache.rglob("*.list.json"))
        self.assertIn(entry, kept)
        cleaned, prune = threading.Event(), self.lib.renderer.prune
        with mock.patch.object(self.lib.renderer, "prune", side_effect=lambda: (prune(), cleaned.set())):
            rendering.Warmer(self.lib.renderer)
            self.assertTrue(cleaned.wait(30))
        self.assertEqual(set(self.cache.rglob("*.list.json")), kept - {entry})


class Marks(unittest.TestCase):
    def test_removing_a_mark_leaves_the_text_as_if_it_was_never_there(self):
        cases = [
            ("The rate is $k$ [? p1] per second.\n", "The rate is $k$ per second.\n"),
            ("is $k$ [? p1: K].\n", "is $k$.\n"),
            ("| 1 | 4 [? p2] |\n", "| 1 | 4 |\n"),
            ("- [? p2] Starts\n", "- Starts\n"),
            ("  [? p2] indented\n", "  indented\n"),
            ("```c\nint x = 1;  // [? p3]\nint y;\n```\n", "```c\nint x = 1;\nint y;\n```\n"),
            ("```py\nx = 1  # keep [? p3]\n```\n", "```py\nx = 1  # keep\n```\n"),
            ("```c\na /* [? p3] */ b\n```\n", "```c\na /* */ b\n```\n"),
            ("Written in C# [? p2] here.\n", "Written in C# here.\n"),
            ('label="R1 [? p2]"\n', 'label="R1"\n'),
            ("$$x$$\n\n[? p2: exp]\n\nNext\n", "$$x$$\n\nNext\n"),
            ("```c\n    // [? p3]\n    y;\n```\n", "```c\n    y;\n```\n"),
        ]
        for before, after in cases:
            src = re.search(r"\[\?[^\]]*\]", before)
            self.assertEqual(review.remove(before, src.start(), src.end()), after, before)

    def test_resolving_after_an_edit_finds_the_mark_where_it_moved(self):
        text = "x\nThe sum [? p1] is 5.\ny\n"
        mark = {"src": "[? p1]", "at": [1, 2], "block": [1, 2], "nth": 0}
        out, removed = review.save(text, mark, "The total sum [? p1] is 6.", True)
        self.assertEqual(out, "x\nThe total sum is 6.\ny\n")
        self.assertTrue(removed)
        out, removed = review.save(text, mark, "The sum [? p1: or 6] is 5.", True)
        self.assertEqual(out, "x\nThe sum [? p1: or 6] is 5.\ny\n")
        self.assertFalse(removed)


def two_page_pdf(path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    with PdfPages(path) as pdf:
        for n in (1, 2):
            fig = plt.figure(figsize=(6, 8))
            fig.text(0.5, 0.5, f"Page {n}")
            pdf.savefig(fig)
            plt.close(fig)


def address(href: str) -> str:
    """An address as the server's route takes it: decoded."""
    from urllib.parse import unquote

    return unquote(href)


def at(lib: server.Library, rel: str) -> str:
    """The address of a path in the compendium folder, as the server's route takes it."""
    return address(server.Addresses(lib.data).of(rel) or "")


class Review(unittest.TestCase):
    """The review dialog's requests, against a Library on a scratch compendium folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.rel = "Terms/01. Test 2026-27/Test [A]/Class Notes/Transcribed/2026-11-09.md"
        self.src = self.data / self.rel
        self.src.parent.mkdir(parents=True)
        self.src.write_text(TRANSCRIPT, encoding="utf-8")
        self.scan = self.data / "Terms/01. Test 2026-27/Test [A]/Class Notes/Originals/2026-11-09.pdf"
        self.scan.parent.mkdir(parents=True)
        two_page_pdf(self.scan)
        self.lib = server.Library(self.data, Path(self.tmp.name) / "cache", "http://compendium.localhost:8642")

    def tearDown(self):
        self.tmp.cleanup()

    def page(self) -> str:
        status, _, body = self.lib.route(at(self.lib, self.rel), "")
        self.assertEqual(status, 200)
        return body.decode()

    def marks(self, page: str) -> list[dict]:
        return [json.loads(html.unescape(m)) for m in re.findall(r'data-mark="([^"]*)"', page)]

    def version(self, page: str) -> str:
        return re.search(r'data-version="([0-9a-f]+)"', page)[1]

    def post(self, value: dict, origin="http://compendium.localhost:8642") -> tuple[int, dict]:
        headers = {"Origin": origin, "Content-Type": "application/json"}
        status, _, body = self.lib.post(at(self.lib, self.rel), headers, json.dumps(value).encode())
        return status, json.loads(body)

    def test_the_dialog_shows_the_scan_a_page_at_a_time(self):
        page = self.page()
        self.assertIn('data-pages="2"', page)
        scan = address(re.search(r'data-scan="([^"]+)"', page)[1])
        status, headers, _ = self.lib.route(scan, "raw")
        self.assertEqual((status, headers["Content-Type"]), (200, "application/pdf"))
        viewed = self.lib.route(scan, "")[2].decode()
        self.assertIn("#notes", viewed)  # the way back to the course's notes
        self.assertIn("<span>Text</span>", viewed)
        status, headers, image = self.lib.route(scan, "page=2")
        self.assertEqual((status, headers["Content-Type"]), (200, "image/jpeg"))
        self.assertTrue(image.startswith(b"\xff\xd8"))
        self.assertEqual(self.lib.route(scan, "page=2")[2], image)  # from the cache
        for bad in ("page=3", "page=0", "page=x"):
            self.assertEqual(self.lib.route(scan, bad)[0], 404, bad)

    def test_a_source_written_by_a_windows_editor_keeps_its_line_endings(self):
        self.src.write_bytes(b"\xef\xbb\xbf" + TRANSCRIPT.replace("\n", "\r\n").encode())
        page = self.page()
        status, _ = self.post({"action": "resolve", "version": self.version(page), "marks": [self.marks(page)[0]]})
        self.assertEqual(status, 200)
        after = TRANSCRIPT.replace(" [? p1]", "", 1).replace("\n", "\r\n")
        self.assertEqual(self.src.read_bytes(), b"\xef\xbb\xbf" + after.encode())

    def test_resolving_several_marks_removes_each_from_the_source(self):
        page = self.page()
        marks = self.marks(page)
        status, reply = self.post(
            {"action": "resolve", "version": self.version(page), "marks": [marks[0], marks[4], marks[5], marks[2]]}
        )
        self.assertEqual((status, reply), (200, {"removed": True}))
        self.assertEqual(
            [m["src"] for m in self.marks(self.page())], ["[? p1: could be K]", "[fixed p2: the scan writes 5]"]
        )
        page, before = self.page(), self.src.read_text(encoding="utf-8")
        gone = self.marks(page)[0] | {"nth": 1}
        status, _ = self.post(
            {"action": "resolve", "version": self.version(page), "marks": [self.marks(page)[1], gone]}
        )
        self.assertEqual(status, 409)
        self.assertEqual(self.src.read_text(encoding="utf-8"), before)

    def offer(self, page: str) -> dict | None:
        value = html.unescape(re.search(r'data-undo="([^"]*)"', page)[1])
        return json.loads(value) if value else None

    def test_resolving_is_undone_while_the_transcript_is_as_it_left_it(self):
        page = self.page()
        marks = self.marks(page)
        self.assertIsNone(self.offer(page))
        self.assertEqual(self.post({"action": "resolve", "version": self.version(page), "marks": marks[:3]})[0], 200)
        page = self.page()
        self.assertEqual(
            (self.offer(page) or {}) | {"seconds": 0},
            {"marks": 3, "edited": False, "at": -1, "seconds": 0, "of": server.UNDO_SECONDS},
        )
        self.assertGreater(self.offer(page)["seconds"], server.UNDO_SECONDS - 5)
        undo = {"action": "undo", "version": self.version(page)}
        self.assertEqual(self.post(undo), (200, {}))
        self.assertEqual(self.src.read_text(encoding="utf-8"), TRANSCRIPT)
        self.assertEqual(len(self.marks(self.page())), 6)
        self.assertIsNone(self.offer(self.page()))
        self.assertEqual(self.post(undo | {"version": self.version(self.page())})[0], 409)  # once only

    def test_a_change_since_the_time_passing_or_a_restart_keeps_the_resolve(self):
        page = self.page()
        self.post({"action": "resolve", "version": self.version(page), "marks": self.marks(page)[:1]})
        page = self.page()
        save = self.marks(page)[0] | {
            "action": "save",
            "version": self.version(page),
            "text": "The rate is $k$.",
            "resolve": False,
            "reopen": 0,
        }
        self.assertEqual(self.post(save), (200, {"removed": False}))
        after = self.src.read_text(encoding="utf-8")
        self.assertIsNone(self.offer(self.page()))
        status, reply = self.post({"action": "undo", "version": self.version(self.page())})
        self.assertEqual(status, 409)
        self.assertIn("changed", reply["error"])
        self.assertEqual(self.src.read_text(encoding="utf-8"), after)

        page = self.page()
        self.post({"action": "resolve", "version": self.version(page), "marks": self.marks(page)[:1]})
        self.src.write_text(self.src.read_text(encoding="utf-8") + "\nMore.\n", encoding="utf-8")
        after = self.src.read_text(encoding="utf-8")
        self.assertEqual(self.post({"action": "undo", "version": self.version(self.page())})[0], 409)
        self.assertEqual(self.src.read_text(encoding="utf-8"), after)

        with mock.patch.object(server, "UNDO_SECONDS", 0):
            page = self.page()
            self.post({"action": "resolve", "version": self.version(page), "marks": self.marks(page)[:1]})
        self.assertIsNone(self.offer(self.page()))
        after = self.src.read_text(encoding="utf-8")
        status, reply = self.post({"action": "undo", "version": self.version(self.page())})
        self.assertEqual((status, reply["error"]), (409, "The time to undo this has passed."))
        self.assertEqual(self.src.read_text(encoding="utf-8"), after)

        page = self.page()
        self.post({"action": "resolve", "version": self.version(page), "marks": self.marks(page)[:1]})
        self.lib = server.Library(self.data, Path(self.tmp.name) / "cache", "http://compendium.localhost:8642")
        self.assertIsNone(self.offer(self.page()))
        after = self.src.read_text(encoding="utf-8")
        self.assertEqual(self.post({"action": "undo", "version": self.version(self.page())})[0], 409)
        self.assertEqual(self.src.read_text(encoding="utf-8"), after)

    def test_an_old_page_or_another_site_changes_nothing(self):
        page = self.page()
        save = self.marks(page)[0] | {
            "action": "save",
            "version": self.version(page),
            "text": "## Rates",
            "resolve": False,
            "reopen": 0,
        }
        self.assertEqual(self.post(save, origin="http://example.com")[0], 403)
        self.src.write_text(TRANSCRIPT + "\nMore.\n", encoding="utf-8")
        self.assertEqual(self.post(save)[0], 409)
        self.assertEqual(self.src.read_text(encoding="utf-8"), TRANSCRIPT + "\nMore.\n")

    def test_a_mark_is_read_with_its_block_and_referred_to_by_its_line(self):
        page = self.page()
        marks, version = self.marks(page), self.version(page)
        status, block = self.post(marks[0] | {"action": "read", "version": version})
        self.assertEqual((status, block["text"], block["line"]), (200, "## Rates [? p1]\n", 7))
        self.assertEqual(block["text"][slice(*block["mark"])], "[? p1]")
        self.assertEqual(
            self.post({"action": "refer", "version": version, "marks": marks[:2]}),
            (200, {"marks": [{"text": "[? p1]", "line": 7}, {"text": "[? p1: could be K]", "line": 9}]}),
        )
        self.assertEqual(self.post(marks[0] | {"action": "read", "version": "0"})[0], 409)
        self.assertEqual(self.src.read_text(encoding="utf-8"), TRANSCRIPT)

    def test_a_request_that_is_not_understood_changes_nothing(self):
        page = self.page()
        mark, version = self.marks(page)[0], self.version(page)
        for bad in (
            {},
            {"action": "erase", "version": version},
            {"action": "read", "version": version},
            {"action": "resolve", "version": version, "marks": [mark | {"at": [1]}]},
            mark | {"action": "save", "version": version, "text": "x", "resolve": True},
            mark | {"action": "read", "version": version, "nth": "one"},
        ):
            with self.subTest(bad=bad):
                self.assertEqual(self.post(bad)[0], 400)
        self.assertEqual(self.src.read_text(encoding="utf-8"), TRANSCRIPT)

    def test_an_edit_that_breaks_the_transcript_is_not_saved(self):
        page = self.page()
        save = self.marks(page)[2] | {
            "action": "save",
            "version": self.version(page),
            "text": "$$v = \\frac{k$$",
            "resolve": True,
            "reopen": 0,
        }
        status, reply = self.post(save)
        self.assertEqual(status, 422)
        self.assertTrue(reply["problems"])
        self.assertEqual(self.src.read_text(encoding="utf-8"), TRANSCRIPT)


TERM = """name: Test 2026-27
number: 1
first_class: 2026-11-01
courses:
  - code: TST1001
    name: Test
    group: Test
    teacher: A
    slots: [Mon 09:00-10:30 @ 101, Wed 09:00-10:30 @ 101]
  - code: TST1002
    name: Test Lab
    group: Test
    teacher: B
    slots: [Tue 14:00-16:00 @ L1]
changes: []
events: []
exceptions:
  - {date: 2026-11-17, course: TST1002, kind: No notes}
"""


class Dates(unittest.TestCase):
    """What the pages say of a quiz in a class and of a class that changed."""

    def test_a_quiz_in_class_has_its_own_time_and_room_and_a_changed_class_its_own_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            term = Path(tmp) / "data/Terms/01. Test 2026-27"
            term.mkdir(parents=True)
            (term / "Term.yaml").write_text(
                TERM.replace(
                    "events: []",
                    """events:
  - {date: 2026-11-09, scope: [TST1001], kind: Assessment, title: Quiz 1, in_class: true, time: "09:20-09:40", room: "205"}""",
                )
                + "  - {date: 2026-11-11, course: TST1001, kind: Changed, room: '102'}\n",
                encoding="utf-8",
            )
            lib = server.Library(term.parents[1], Path(tmp) / "cache", "http://compendium.localhost:8642")
            found = entries([courses.read_term(lib, lib.addresses.terms[0])], dt.datetime(2026, 11, 8, 12))
            quiz = next(e for e in found if e.title == "Quiz 1")
            self.assertEqual((quiz.time, quiz.about[1]), ("09:20", "in class, 205"))
            changed = next(e for e in found if e.kind == "changed")
            self.assertTrue(changed.event and changed.href.endswith(f"?event={changed.event}"))


def class_transcript(course: str, date: str, body: str = "## Topic\n\nText [? p1].\n") -> str:
    return f'---\ntitle: "{course} Test: {date}"\ncourse: {course}\ndate: {date}\nsource: "x.pdf"\n---\n{body}'


class ClassNotes(unittest.TestCase):
    """The Inbox page's classes without notes, and a course page's notes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.term = self.data / "Terms/01. Test 2026-27"
        self.term.mkdir(parents=True)
        (self.term / "Term.yaml").write_text(TERM, encoding="utf-8")
        self.lib = server.Library(self.data, Path(self.tmp.name) / "cache", "http://compendium.localhost:8642")

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, course: str, name: str, text: str | None = None) -> None:
        """A transcript (a .md name) or notes as handed in (any other) of the course folder."""
        folder = self.term / course / "Class Notes" / ("Transcribed" if name.endswith(".md") else "Originals")
        folder.mkdir(parents=True, exist_ok=True)
        code = "TST1002" if course.endswith("Lab") else "TST1001"
        (folder / name).write_text(text or class_transcript(code, name[:10]), encoding="utf-8")

    def rows(self, today="2026-11-18", time="08:00") -> list[tuple[str, str]]:
        """Each class without notes on the Inbox page: its date and its course, those missed last."""
        with mock.patch.object(server.Addresses, "now", dt.datetime.fromisoformat(f"{today}T{time}")):
            page = self.lib.route("/inbox", "")[2].decode()

        def text(h):
            return html.unescape(re.sub(r"<[^>]+>", " ", h)).strip()

        return [
            (text(d), text(c) + (" Missed" if key == "missed-classes" else ""))
            for key, rows in re.findall(r'<section id="(notes-to-add|missed-classes)">(.*?)</section>', page)
            for d, c in re.findall(r"<li [^>]*><span>(.*?)</span><b>(.*?)</b>", rows)
        ]

    def mark(self, kind: str, on: bool, *dates: str) -> int:
        """Record classes of the course Test, by their dates."""
        body = {
            "action": "class",
            "kind": kind,
            "on": on,
            "classes": [{"term": "test-2026-27", "course": "TST1001", "date": d} for d in dates or ("2026-11-16",)],
        }
        with mock.patch.object(server.Addresses, "now", dt.datetime.fromisoformat("2026-11-18T08:00")):
            return self.lib.post(
                "/inbox", {"Origin": self.lib.address, "Content-Type": "application/json"}, json.dumps(body).encode()
            )[0]

    def notes(self) -> list[tuple[str, str]]:
        """Each row of the course page's notes: its day or topic with whose they are, and what there is to do."""
        page = self.lib.route("/test-2026-27/TST1001/", "")[2].decode()
        section = (
            "".join(re.findall(r'<div class="waits">.*?<ul>(.*?)</ul>', page)).replace("</li>", "Not transcribed</li>")
            + re.search(r'<ol class="notes">(.*?)</ol>', page)[1]
        )

        def text(h):
            return html.unescape(re.sub(r"<[^>]+>", " ", h)).strip()

        return [
            (
                " ".join(text(re.search(r'class="day-date"[^>]*>(.*?)</a>', li)[1]).split()),
                " ".join(re.findall("Not transcribed|Only course admin|1 place to check", li)),
            )
            for li in re.findall(r"<li>(.*?)</li>", section)
        ]

    def test_classes_without_notes_are_listed_the_latest_first(self):
        for d in ("2026-11-04", "2026-11-09"):
            self.add("Test", d + ".md")
        self.add("Test Lab", "2026-11-03.md")
        self.add("Test", "2026-11-11.pdf", "scan")
        # A scan without a transcript is no gap; the lab of 17 Nov has no notes, and 18 Nov is today.
        self.assertEqual(self.rows(), [("Mon 16 Nov", "Test"), ("Tue 10 Nov", "Test Lab"), ("Mon 2 Nov", "Test")])
        self.assertEqual(
            self.notes(),
            [
                ("11 November Wednesday", "Not transcribed"),
                ("9 November Monday", "1 place to check"),
                ("4 November Wednesday", "1 place to check"),
            ],
        )

    def test_a_missed_class_stays_until_its_notes_are_done_or_none_are_coming(self):
        record = self.term / "Term.yaml"
        missed = "exceptions:\n  - {date: 2026-11-16, course: TST1001, kind: Missed}\n"
        record.write_text(TERM.replace("exceptions:\n", missed), encoding="utf-8")
        for d in ("2026-11-03", "2026-11-10"):
            self.add("Test Lab", d + ".md")
        for d in ("2026-11-02", "2026-11-04", "2026-11-09", "2026-11-11"):
            self.add("Test", d + ".md", class_transcript("TST1001", d, "## Topic\n\nText.\n"))
        self.assertEqual(self.rows(), [("Mon 16 Nov", "Test Missed")])
        self.assertEqual(self.rows(today="2026-11-16", time="10:29"), [])
        self.add("Test", "2026-11-16_Sam.pdf", "scan")
        self.assertEqual(self.rows(), [])
        (self.term / "Test/Class Notes/Originals/2026-11-16_Sam.pdf").unlink()
        none_coming = missed + "  - {date: 2026-11-16, course: TST1001, kind: No notes}\n"
        record.write_text(TERM.replace("exceptions:\n", none_coming), encoding="utf-8")
        self.assertEqual(self.rows(), [])

    def test_a_class_is_marked_missed_or_ignored_and_back(self):
        record = self.term / "Term.yaml"
        before, rows = record.read_text(encoding="utf-8"), self.rows()
        self.assertEqual(self.mark("Missed", True), 200)
        self.assertEqual(self.rows(), [*rows[1:], ("Mon 16 Nov", "Test Missed")])
        self.assertEqual(self.mark("No notes", True), 200)
        self.assertEqual(self.rows(), rows[1:])
        self.assertEqual([self.mark("No notes", False), self.mark("Missed", False)], [200, 200])
        self.assertEqual(self.mark("No new material", True), 200)
        self.assertEqual(self.rows(), rows[1:])
        self.assertEqual(self.mark("No new material", False), 200)
        self.assertEqual((record.read_text(encoding="utf-8"), self.rows()), (before, rows))
        self.assertEqual(self.mark("Missed", True, "2026-11-17"), 409)  # no class of it that day
        self.assertEqual(self.mark("Cancelled", True), 400)

    def test_several_classes_are_marked_together_or_not_at_all(self):
        record = self.term / "Term.yaml"
        before, rows = record.read_text(encoding="utf-8"), self.rows()
        self.assertEqual(self.mark("Missed", True, "2026-11-16", "2026-11-17"), 409)  # no class on the second
        self.assertEqual(record.read_text(encoding="utf-8"), before)
        self.assertEqual(self.mark("Missed", True, "2026-11-16", "2026-11-02"), 200)
        self.assertEqual([c for c, t in self.rows() if t == "Test Missed"], ["Mon 16 Nov", "Mon 2 Nov"])
        self.assertEqual(self.mark("Missed", False, "2026-11-16", "2026-11-02"), 200)
        self.assertEqual((record.read_text(encoding="utf-8"), self.rows()), (before, rows))

    def test_a_class_that_does_not_take_place_is_not_coming_up(self):
        changes = (
            "  - {date: 2026-11-23, course: TST1001, kind: Cancelled}\n"
            "  - {date: 2026-11-25, course: TST1001, kind: Moved, to: 2026-11-26}\n"
        )
        (self.term / "Term.yaml").write_text(TERM + changes, encoding="utf-8")
        now = dt.datetime.fromisoformat("2026-11-18T08:00")
        with mock.patch.object(server.Addresses, "now", now):
            pages = [self.lib.route(a, "")[2].decode() for a in ("/", "/test-2026-27/TST1001/")]
        for page in pages:
            self.assertNotIn("Mon 23 Nov", page)
            self.assertIn("Moved from Wed 25 Nov", page)

    def test_once_a_day_is_over_the_next_one_with_something_is_shown(self):
        for clock, day in (("08:00", "Today"), ("10:31", "Mon 23 Nov")):
            with mock.patch.object(server.Addresses, "now", dt.datetime.fromisoformat(f"2026-11-18T{clock}")):
                page = self.lib.route("/", "")[2].decode()
            self.assertRegex(
                page, rf'<section class="now"><h2 class="label">{day}</h2><ul><li class="meeting"><span>09:00</span>'
            )

    def test_someone_elses_notes_are_external_and_named_only_to_tell_several_apart(self):
        self.add("Test", "2026-11-09.md")
        self.add("Test", "2026-11-11_Sam.md")
        self.add("Test", "2026-11-11_Sam.pdf", "scan")
        self.assertEqual([n for n, _ in self.notes()], ["11 November Wednesday · External", "9 November Monday"])
        self.add("Test", "2026-11-11_Alex.pdf", "scan")
        self.assertEqual(
            [n for n, _ in self.notes()],
            ["11 November Wednesday · External (Alex)", "11 November Wednesday · External (Sam)", "9 November Monday"],
        )

    def test_the_notes_to_transcribe_show_how_far_the_agent_is(self):
        def box():
            page = self.lib.route("/test-2026-27/TST1001/", "")[2].decode()
            found = re.search(r'<div class="waits.*?(?=<ol class="notes">)', page, re.S)
            return " ".join(re.sub(r"<[^>]+>", " ", found[0]).split()) if found else ""

        for d in ("2026-11-02", "2026-11-04", "2026-11-09"):
            self.add("Test", d + ".pdf", "scan")
        (self.term / "Term.yaml").write_text(
            TERM.replace("exceptions:\n", "exceptions:\n  - {date: 2026-11-02, course: TST1001, kind: Admin only}\n"),
            encoding="utf-8",
        )
        self.assertEqual(
            self.notes(),
            [
                ("9 November Monday", "Not transcribed"),
                ("4 November Wednesday", "Not transcribed"),
                ("2 November Monday", "Only course admin"),
            ],
        )
        self.assertRegex(box(), "^2 classes not transcribed .*Transcribe$")
        run = self.lib.ask.new()
        self.lib.ask.chats[run.path.stem] = run
        run.turn = mock.Mock(asked=None)
        run.events = [
            {"ask": "", "agent": "claude", "aside": "inbox", "title": "Test", "about": [{"path": "Inbox"}], "at": 1.0}
        ]
        self.assertRegex(box(), "Transcribe$")  # it waits for the Inbox then
        path = self.term.relative_to(self.lib.data).as_posix() + "/Test"
        after = self.lib.ask.new()
        self.lib.ask.chats[after.path.stem] = after
        after.events = [
            {
                "ask": "",
                "agent": "claude",
                "aside": "notes",
                "title": "Test",
                "about": [{"path": path}],
                "queued": True,
                "at": 2.0,
            }
        ]
        self.assertRegex(box(), "^2 classes not transcribed .*Starts next Cancel$")
        del self.lib.ask.chats[after.path.stem]
        run.events[0].update(aside="notes", about=[{"path": self.term.relative_to(self.lib.data).as_posix() + "/Test"}])
        self.assertIn("0 of 2 done Looking through your notes Stop 9 November Monday 4 November", box())
        self.add("Test", "2026-11-04.md")
        run.events += [{"text": "Transcribing 9 November.", "at": 2.0}]
        self.assertIn("1 of 2 done Transcribing 9 November", box())
        self.assertTrue(box().endswith("9 November Monday Being transcribed"))
        run.turn = None
        run.events += [{"error": "Limit", "at": 3.0}]
        self.assertIn("Transcription failed.", box())
        self.add("Test", "2026-11-09.md")
        self.assertEqual(box(), "")

    def test_an_edit_of_a_record_shows_even_at_the_same_size_and_time(self):
        record = self.term / "Term.yaml"
        self.assertIn("Test Lab", self.lib.route("/test-2026-27/", "")[2].decode())
        before = record.stat()
        record.write_text(TERM.replace("Test Lab", "Best Lab"), encoding="utf-8")
        os.utime(record, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertEqual(record.stat().st_size, before.st_size)
        page = self.lib.route("/test-2026-27/", "")[2].decode()
        self.assertIn("Best Lab", page)
        self.assertNotIn("Test Lab</a>", page)

    def test_notes_of_a_topic(self):
        self.add("Test", "Limits.md", class_transcript("TST1001", "2026-11-09").replace("date: 2026-11-09\n", ""))
        self.add("Test", "Module 10.docx", "x")
        self.add("Test", "Module 9_Sam.txt", "Series\n")
        self.add("Test", "2026-11-09.md")
        self.assertEqual(
            self.notes(),
            [
                ("Module 9 · External", "Not transcribed"),
                ("Module 10", "Not transcribed"),
                ("9 November Monday", "1 place to check"),
                ("Limits", "1 place to check"),
            ],
        )
        status, _, body = self.lib.route("/test-2026-27/TST1001/notes/Limits", "")
        self.assertEqual(status, 200, body.decode()[-300:])
        status, headers, body = self.lib.route("/test-2026-27/TST1001/notes/Module 9_Sam.txt", "")
        self.assertEqual(
            (status, headers["Content-Type"], body.split()), (200, "text/plain; charset=utf-8", [b"Series"])
        )


class Exceptions(unittest.TestCase):
    """Editing the exceptions of a Term.yaml in the form it has."""

    NEW: ClassVar[dict] = {"date": "2026-11-16", "course": "TST1001", "kind": "Missed"}
    ITEM = "{date: 2026-11-16, course: TST1001, kind: Missed}"

    def test_an_entry_goes_in_by_date_and_out_again(self):
        first, last = "{date: 2026-11-02, course: A, kind: Missed}", "{date: 2026-12-01, course: A, kind: Missed}"
        for before, after in (
            ("number: 1\n", f"number: 1\n\nexceptions:\n  - {self.ITEM}\n"),
            ("exceptions: []\nnumber: 1\n", f"exceptions:\n  - {self.ITEM}\nnumber: 1\n"),
            (
                f"exceptions:\n- {first}  # why\n\n# later\n- {last}\n",
                f"exceptions:\n- {first}  # why\n- {self.ITEM}\n\n# later\n- {last}\n",
            ),
            (
                "exceptions:\n  - date: 2026-11-02\n    course: A\n    kind: Missed\nnumber: 1",
                f"exceptions:\n  - date: 2026-11-02\n    course: A\n    kind: Missed\n  - {self.ITEM}\nnumber: 1",
            ),
            (f"exceptions: [{first}, {last}]\n", f"exceptions: [{first}, {self.ITEM}, {last}]\n"),
        ):
            with self.subTest(before=before):
                self.assertEqual(exceptions.changed(before, self.NEW, True), after)
                self.assertEqual(
                    resolve.loads(exceptions.changed(after, self.NEW, False)).get("exceptions") or [],
                    resolve.loads(before).get("exceptions") or [],
                )

    def test_an_entry_that_says_more_stays(self):
        with self.assertRaises(exceptions.Unchanged):
            exceptions.changed(
                "exceptions:\n  - {date: 2026-11-16, course: TST1001, kind: Missed, reason: Ill}\n", self.NEW, False
            )

    def test_the_time_tells_two_classes_of_a_day_apart(self):
        new = exceptions.changed("exceptions: []\n", self.NEW | {"at": "09:00"}, True)
        self.assertEqual(resolve.loads(new)["exceptions"], [self.NEW | {"at": "09:00"}])


class Delete(unittest.TestCase):
    """Deleting practice material picked on its course page."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.folder = self.data / "Terms/01. Test 2026-27/Test [A]/Practice"
        self.folder.mkdir(parents=True)
        self.names = ["2026-11-09 Test problem set.md", "2026-11-09 Test MCQs.yaml", "2026-11-10 More MCQs.yaml"]
        for name in self.names:
            (self.folder / name).write_text(DOCUMENT if name.endswith(".md") else BANK, encoding="utf-8")
        (self.folder / "notes.txt").write_text("not practice material", encoding="utf-8")
        self.lib = server.Library(self.data, Path(self.tmp.name) / "cache", "http://compendium.localhost:8642")
        self.course = at(self.lib, "Terms/01. Test 2026-27/Test [A]")

    def tearDown(self):
        self.tmp.cleanup()

    def files(self) -> list[dict]:
        """The files the course page lists, as it names them for deleting."""
        status, _, body = self.lib.route(self.course, "")
        self.assertEqual(status, 200)
        return [
            {"path": html.unescape(n), "version": v}
            for n, v in re.findall(r'data-path="([^"]*)" data-version="([0-9a-f.-]+)"', body.decode())
        ]

    def post(self, value: dict, origin="http://compendium.localhost:8642", path=None) -> tuple[int, dict]:
        headers = {"Origin": origin, "Content-Type": "application/json"}
        status, _, body = self.lib.post(path or self.course, headers, json.dumps(value).encode())
        return status, json.loads(body)

    def test_the_picked_files_are_deleted(self):
        files = self.files()
        self.assertEqual(sorted(f["path"] for f in files), sorted(self.names))
        picked = [f for f in files if f["path"].endswith(".yaml")]
        self.assertEqual(self.post({"action": "delete", "from": "practice", "files": picked}), (200, {"deleted": 2}))
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["2026-11-09 Test problem set.md", "notes.txt"])
        self.assertEqual([f["path"] for f in self.files()], ["2026-11-09 Test problem set.md"])

    def test_a_file_changed_or_gone_since_the_page_was_made_keeps_them_all(self):
        files = self.files()
        (self.folder / files[0]["path"]).write_text(BANK + "\n", encoding="utf-8")
        self.assertEqual(self.post({"action": "delete", "from": "practice", "files": files})[0], 409)
        self.assertEqual(len(list(self.folder.iterdir())), 4)
        files, path = self.files(), self.folder / self.files()[0]["path"]
        was = path.stat()
        path.with_name("new").write_bytes(path.read_bytes()[::-1])  # as large and as old
        os.utime(path.with_name("new"), ns=(was.st_atime_ns, was.st_mtime_ns))
        path.with_name("new").replace(path)
        self.assertEqual(self.post({"action": "delete", "from": "practice", "files": files})[0], 409)
        files = self.files()
        path.unlink()
        self.assertEqual(self.post({"action": "delete", "from": "practice", "files": files})[0], 409)
        self.assertEqual(len(list(self.folder.iterdir())), 3)

    def test_a_course_left_with_nothing_has_nothing_to_delete(self):
        files = self.files()
        for f in self.folder.iterdir():
            f.unlink()
        self.assertEqual(self.post({"action": "delete", "from": "materials", "files": files[:1]})[0], 409)

    def test_only_practice_material_of_the_course_and_only_from_the_library(self):
        files = self.files()
        self.assertEqual(
            self.post({"action": "delete", "from": "practice", "files": files}, origin="http://example.com")[0], 403
        )
        version = review.version(b"not practice material")
        for name in ("notes.txt", "../Practice/2026-11-09 Test MCQs.yaml", "2026-11-09 x/../../y.md"):
            self.assertEqual(
                self.post({"action": "delete", "from": "practice", "files": [{"path": name, "version": version}]})[0],
                400,
                name,
            )
        self.assertEqual(self.post({"action": "delete", "from": "practice", "files": []})[0], 400)
        self.assertEqual(self.post({"action": "delete", "files": files})[0], 400)
        self.assertEqual(self.post({"action": "delete", "from": "practice", "files": files[:1] * 2})[0], 400)
        self.assertEqual(
            self.post({"action": "delete", "from": "practice", "files": files}, path=self.course.rstrip("/"))[0], 404
        )
        self.assertEqual(len(list(self.folder.iterdir())), 4)

    def test_a_material_goes_with_its_copies_and_its_text_version(self):
        folder = self.folder.parent / "Materials"
        for rel in (
            "Originals/Unit 1/Lecture 3.pdf",
            "Originals/Unit 1/Lecture 3.pptx",
            "Originals/Unit 1/Lecture 4.pdf",
            "Transcribed/Unit 1/Lecture 3.md",
        ):
            (folder / rel).parent.mkdir(parents=True, exist_ok=True)
            (folder / rel).write_text(MATERIAL if rel.endswith(".md") else "x", encoding="utf-8")
        listed = html.unescape(self.lib.route(self.course, "")[2].decode())
        self.assertIn(
            '["Originals/Unit 1/Lecture 3.pdf", "Originals/Unit 1/Lecture 3.pptx", "Transcribed/Unit 1/Lecture 3.md"]',
            listed,
        )
        picked = [f for f in self.files() if "Lecture 3" in f["path"]]
        self.assertEqual(len(picked), 1)
        self.assertEqual(
            self.post(
                {
                    "action": "delete",
                    "from": "materials",
                    "files": [picked[0] | {"path": "Originals/Unit 1/../Unit 1/Lecture 4.pdf"}],
                }
            )[0],
            409,
        )
        self.assertEqual(self.post({"action": "delete", "from": "materials", "files": picked}), (200, {"deleted": 1}))
        self.assertEqual([f.name for f in folder.rglob("*") if f.is_file()], ["Lecture 4.pdf"])


MATERIAL = """---
title: "Lecture 3"
course: TST1001
source: "Test [A]/Materials/Originals/Unit 1/Lecture 3.pdf"
_sha256: 0123456789abcdef
---
## Slide 1

Text with $x^2$.
"""


class Materials(unittest.TestCase):
    """A course's materials: originals, and their text versions."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.course_rel = "Terms/01. Test 2026-27/Test [A]"
        self.course = self.data / self.course_rel
        self.address = "/test-2026-27/Test [A]/"
        self.originals = self.course / "Materials" / "Originals"
        self.lib = server.Library(self.data, Path(self.tmp.name) / "cache", "http://compendium.localhost:8642")

    def tearDown(self):
        self.tmp.cleanup()

    def original(self, path: str, content: bytes = b"data") -> Path:
        f = self.originals / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(content)
        return f

    def text(self, source: str, text: str = MATERIAL) -> None:
        """The text version of the original at source (under Originals/), made from it."""
        f = self.course / "Materials" / "Transcribed" / Path(source).with_suffix(".md")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text.replace("Unit 1/Lecture 3.pdf", source), encoding="utf-8")

    def get(self, path: str, query: str = "") -> tuple[int, dict[str, str], bytes]:
        return self.lib.route(path, query)

    def test_related_material_accepts_a_course_relative_text_path(self):
        from compendium.library import related

        self.text("Unit 1/Lecture 3.pdf")
        two_page_pdf(self.original("Unit 1/Lecture 3.pdf"))
        guide = self.course / "Practice/2026-11-09 Worked examples.md"
        guide.parent.mkdir()
        guide.write_text(
            """---
title: Worked examples
course: TST1001
date: 2026-11-09
kind: Chapter
sources: ["Materials/Transcribed/Unit 1/Lecture 3.md"]
---

## Rates

```references
{"source":1,"page":2,"relation":"example"}
```

Compare the rates.
""",
            encoding="utf-8",
        )
        self.lib.addresses = server.Addresses(self.data)
        groups = related.groups(self.lib, guide.relative_to(self.data))
        self.assertEqual(len(groups), 1)
        link = groups[0]["links"][0]
        self.assertEqual(link["section"], "rates")
        self.assertEqual(address(link["image"]), self.address + "materials/Unit 1/Lecture 3.pdf?page=2")
        self.assertEqual(self.get(self.address + "materials/Unit 1/Lecture 3.pdf", "page=2")[0], 200)

    def course_page(self) -> str:
        status, _, body = self.get(self.address)
        self.assertEqual(status, 200)
        return body.decode()

    def count(self) -> int | None:
        """The count on the course page's Materials tab, or None without the tab."""
        m = re.search(r'<a href="#materials">Materials<span class="count">(\d+)</span>', self.course_page())
        return int(m[1]) if m else None

    def cards(self) -> list[tuple]:
        """The course page's materials: each group, as ("", "<name> (<count>)", open), and each
        item, as (name, address of its main link, the line under the name, [(label, address of
        each link under it), ...]), in order."""
        out = []
        for m in re.finditer(
            r'<details class="mat-group fold"( open)?><summary>(.*?)<span class="count">(\d+)</span>|'
            r'<li class="mat".*?<a class="t" href="([^"]*)">(.*?)</a>.*?</p>'
            r'(?:<p class="sub">(.*?)</p>)?(?:<p class="copies">(.*?)</p>)?</div></li>',
            self.course_page(),
        ):
            if m[2] is not None:
                out.append(("", f"{html.unescape(m[2])} ({m[3]})", bool(m[1])))
                continue
            links = [(html.unescape(t), address(h)) for h, t in re.findall(r'<a href="([^"]*)">(.*?)</a>', m[7] or "")]
            out.append((html.unescape(m[5]), address(m[4]), html.unescape(m[6] or ""), links))
        return out

    def test_a_material_reference_prefers_the_text_even_when_the_pdf_opens_first(self):
        self.text("Unit 1/Lecture 3.pdf")
        self.assertEqual(self.count(), 1)
        self.assertEqual(self.cards()[1][1], self.address + "materials/Unit 1/Lecture 3")
        self.assertIn("Materials/Transcribed/Unit 1/Lecture 3.md", self.course_page())
        self.assertNotIn("Lecture%203.pdf?thumb", self.course_page())
        self.original("Unit 1/Lecture 3.pdf")
        self.assertEqual(self.count(), 1)
        self.assertTrue(self.cards()[1][1].endswith("Lecture 3.pdf"))
        self.assertRegex(self.course_page(), r'data-file="Terms/[^"]+/Materials/Transcribed/Unit 1/Lecture 3.md"')

    def test_copies_of_one_material_are_one_item_with_a_link_to_its_pdf_and_its_text_version(self):
        o = self.address + "materials/Mid Term/"
        for name in ("Lecture 1.pptx", "Lecture 1.pdf", "Lecture 1.docx"):
            self.original("Mid Term/" + name)
        self.assertEqual(
            self.cards(),
            [
                ("", "Mid Term (1)", True),
                ("Lecture 1", o + "Lecture 1.pdf", "", [("PDF", o + "Lecture 1.pdf")]),
            ],
        )
        self.text("Mid Term/Lecture 1.pdf")
        self.assertEqual(
            self.cards()[1][1:],
            (o + "Lecture 1.pdf", "Lecture 3", [("Text", o + "Lecture 1"), ("PDF", o + "Lecture 1.pdf")]),
        )
        self.assertEqual(self.count(), 1)

    def test_a_material_page_can_be_previewed_without_downloading_the_pdf(self):
        pdf = self.original("Lecture 1.pdf")
        two_page_pdf(pdf)
        path = self.address + "materials/Lecture 1.pdf"
        status, headers, body = self.get(path, "page=2")
        self.assertEqual((status, headers["Content-Type"]), (200, "image/jpeg"))
        self.assertTrue(body.startswith(b"\xff\xd8"))
        for page in ("", "0", "-1", "3", "1.5", "²", "9" * 5000):
            with self.subTest(page=page):
                self.assertEqual(self.get(path, f"page={page}")[0], 404)
        for flag in ("raw", "download"):
            self.assertEqual(self.get(path, "page=2&" + flag)[2], pdf.read_bytes())

    def test_a_pdf_preview_stays_inside_the_data_folder(self):
        outside = Path(self.tmp.name) / "outside.pdf"
        two_page_pdf(outside)
        self.originals.mkdir(parents=True)
        (self.originals / "Alias.pdf").symlink_to(outside)
        self.assertEqual(self.get(self.address + "materials/Alias.pdf", "page=1")[0], 404)

    def test_a_text_version_links_only_to_an_original_of_its_course(self):
        self.original("Lecture 1.pdf")
        other = self.data / "Terms/01. Test 2026-27/Other [B]/Materials/Originals/Lecture 1.pdf"
        other.parent.mkdir(parents=True)
        other.write_bytes(b"other")
        for source in (
            "Other [B]/Materials/Originals/Lecture 1.pdf",
            "Test [A]/Materials/Originals/../../Other [B]/Materials/Originals/Lecture 1.pdf",
            "Test [A]/Materials/Originals/Missing.pdf",
        ):
            self.text("Lecture 1.pdf", MATERIAL.replace("Test [A]/Materials/Originals/Unit 1/Lecture 3.pdf", source))
            page = self.get(self.address + "materials/Lecture 1")[2].decode()
            self.assertNotIn("<span>Original</span>", page, source)

    def test_only_originals_inside_the_data_folder_are_served(self):
        outside = Path(self.tmp.name) / "secret.pdf"
        outside.write_bytes(b"%PDF secret")
        inside = self.original("Real.pdf")
        (self.originals / "Link.pdf").symlink_to(outside)
        (self.originals / "Inner.pdf").symlink_to(inside)
        base = self.address + "materials/"
        self.assertEqual(self.get(base + "Link.pdf", "raw")[0], 404)
        self.assertEqual(self.get(base + "Link.pdf")[0], 404)
        self.assertEqual(self.get(base + "Inner.pdf", "raw")[0], 200)
        for path in (
            "../../../../../../secret.pdf",
            "Unit 1/../../Practice/x.md",
            "../Transcribed/x.md",
            "/etc/passwd",
            ".lock",
        ):
            self.assertEqual(self.get(base + path)[0], 404, path)
            self.assertEqual(self.get(base + path, "raw")[0], 404, path)
        self.assertEqual([c[0] for c in self.cards()], ["Inner", "Real"])
        self.assertEqual(self.count(), 2)


class Addresses(unittest.TestCase):
    """Addresses made from the record: each file the Library shows has one that leads
    back to it, and it stays while a course's folder is renamed."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        (self.data / ".compendium").mkdir(parents=True)
        (self.data / ".compendium/config.yaml").write_text(
            'folders:\n  course: "{name}< [{section}]>"\n', encoding="utf-8"
        )
        self.term = self.data / "Terms/01. Test 2026-27"
        self.term.mkdir(parents=True)
        self.record("A")
        self.base = "Terms/01. Test 2026-27/Test [A]/"
        self.lib = server.Library(self.data, Path(self.tmp.name) / "cache", "http://compendium.localhost:8642")

    def tearDown(self):
        self.tmp.cleanup()

    def test_each_term_has_an_address_of_its_own(self):
        for number, name in ((2, "Degree 3"), (3, "Degree")):  # an address the site uses itself, so the number is added
            self.write(f"Terms/0{number}. {name}/Term.yaml", f"name: {name}\nnumber: {number}\ncourses: []\n")
        a = server.Addresses(self.data)
        self.assertEqual([t.slug for t in a.terms], ["test-2026-27", "degree-3", "degree-3-3"])
        self.assertEqual(len(a.by_slug), 3)

    def test_overlapping_terms_label_classes_and_assessments_even_for_the_same_course(self):
        events = "[{date: 2026-11-19, scope: [TST1001], kind: Assessment, title: Quiz}]"
        self.record("A", events)
        other = (
            (self.term / "Term.yaml").read_text().replace("Test 2026-27", "Second").replace("number: 1", "number: 2")
        )
        self.write("Terms/02. Second/Term.yaml", other)
        with mock.patch.object(server.Addresses, "now", dt.datetime(2026, 11, 18, 8)):
            page = self.lib.route("/", "")[2].decode()
        for heading in ("Today", "Coming up"):
            section = page.split(heading + "</h2>", 1)[1].split("</section>", 1)[0]
            for name in ("Test 2026-27", "Second"):
                self.assertIn(name, section)

    def test_an_event_has_its_details_under_it(self):
        self.record(
            "A", "[{date: 2026-11-19, scope: [TST1001], kind: Exam, title: Midterm, details: Bring <two> pens.}]"
        )
        with mock.patch.object(server.Addresses, "now", dt.datetime(2026, 11, 18, 8)):
            pages = [self.lib.route(a, "")[2].decode() for a in ("/", "/test-2026-27/TST1001/")]
        for page in pages:
            self.assertIn('class="details">Bring &lt;two&gt; pens.<', page)

    def test_an_unreadable_term_is_reported_even_when_another_can_be_shown(self):
        self.write("Terms/02. Second/Term.yaml", "courses: [")
        page = self.lib.route("/", "")[2].decode()
        self.assertIn("Second could not be read", page)
        self.assertIn("Test 2026-27", page)

    def test_a_config_that_does_not_read_shows_its_problem_until_it_is_fixed(self):
        file = self.data / ".compendium/config.yaml"
        good = file.read_text(encoding="utf-8")
        course = "/test-2026-27/TST1001/"
        for text, line, message in (
            (good + "site: {port: 8642\nnotes: 1\n", "line 4", "that starts on line 3"),
            ("folders: 5\n", "", "folders: 5 is not of type"),
        ):
            file.write_text(text, encoding="utf-8")
            started = server.Library(self.data, self.data.parent / "cache2", "http://compendium.localhost:8642")
            for lib in (self.lib, started):
                for path in ("/", "/inbox", "/search", course):
                    status, headers, page = lib.route(path, "")
                    page = html.unescape(page.decode())
                    self.assertEqual((status, headers["Content-Type"]), (422, "text/html; charset=utf-8"))
                    self.assertIn("<h1>.compendium/config.yaml</h1>", page)
                    self.assertIn(f'<span class="ln">{line}</span>', page)
                    self.assertIn(message, page)
                    self.assertIn("Ask your agent to fix", page)
                status, _, reply = lib.post(course, {"Origin": lib.address, "Content-Type": "application/json"}, b"{}")
                self.assertEqual(status, 422)
                self.assertIn("config.yaml", json.loads(reply)["error"])
            file.write_text(good, encoding="utf-8")
            for lib in (self.lib, started):
                self.assertEqual(lib.route(course, "")[0], 200)

    def test_a_mixed_guide_is_one_file_and_its_export_leaves_reading_data_behind(self):
        guide = DOCUMENT.replace("Problem set", "Study guide").replace(
            "## A. Code", "## Reading\n\nTry a sum.\n\n## Practice"
        )
        self.write(self.base + "Practice/2026-11-09 Example.md", guide)
        path = "/test-2026-27/TST1001/practice/2026-11-09 Example"
        course = address(self.lib.route("/test-2026-27/TST1001/", "")[2].decode())
        self.assertEqual(course.count(f'href="{path}"'), 1)
        self.assertNotIn("Add each element", course)
        other = server.Library(
            self.data.parent / "other", self.data.parent / "cache2", "http://compendium.localhost:8642"
        )
        self.assertNotEqual(self.lib.dataset, other.dataset)
        status, _, viewed = self.lib.route(path, "")
        self.assertEqual(status, 200)
        self.assertIn(self.lib.dataset.encode(), viewed)
        self.assertNotIn(str(self.data).encode(), viewed)
        status, _, exported = self.lib.route(path, "download")
        self.assertEqual(status, 200)
        self.assertNotIn(self.lib.dataset.encode(), exported)
        self.assertIn(b"libraryAsk.into", viewed)
        self.assertNotIn(b"libraryAsk.into", exported)

    def record(self, section: str, events: str = "[]") -> None:
        text = TERM.replace("    teacher: A\n", f"    teacher: A\n    section: {section}\n", 1)
        (self.term / "Term.yaml").write_text(text.replace("events: []", f"events: {events}"), encoding="utf-8")

    def write(self, rel: str, text: str = "x") -> None:
        f = self.data / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    def checked(self, rel: str) -> str | None:
        a = server.Addresses(self.data).checked(rel)
        return None if a is None else address(a)

    def test_each_file_shown_has_an_address_that_leads_back_to_it(self):
        course = "/test-2026-27/TST1001/"
        files = {
            "Class Notes/Transcribed/2026-11-09.md": "notes/2026-11-09",
            "Class Notes/Transcribed/2026-11-09_External.md": "notes/2026-11-09_External",
            "Class Notes/Originals/2026-11-09.pdf": "notes/2026-11-09.pdf",
            "Practice/2026-11-09 Test problem set.md": "practice/2026-11-09 Test problem set",
            "Practice/2026-11-10 Test MCQs.yaml": "practice/2026-11-10 Test MCQs",
            "Materials/Transcribed/Unit 1/Lecture 3.md": "materials/Unit 1/Lecture 3",
            "Materials/Originals/Unit 1/Lecture 3.pdf": "materials/Unit 1/Lecture 3.pdf",
            "Course.md": "#about",
            "": "",
        }
        for name in files:
            if name:
                self.write(self.base + name)
        for name, want in files.items():
            self.assertEqual(self.checked(self.base + name), course + want, name)
        self.assertEqual(self.checked(""), "/")
        self.assertEqual(self.checked("Terms/01. Test 2026-27"), "/test-2026-27/")
        self.assertEqual(self.checked("Terms/01. Test 2026-27/Term.yaml"), "/test-2026-27/")

    def test_an_invalid_degree_record_does_not_block_reading(self):
        self.write(self.base + "Practice/2026-11-09 Example.md", DOCUMENT)
        for text in ("timezone: Asia/Nowhere", "timezone: ["):
            self.write("Degree.yaml", text)
            self.assertEqual(self.lib.route("/test-2026-27/TST1001/practice/2026-11-09 Example", "")[0], 200)
            self.assertIn(b"system time zone", self.lib.route("/", "")[2])

    def test_practice_in_both_formats_under_one_name_shows_the_clash(self):
        self.write(self.base + "Practice/2026-11-09 Test.md", DOCUMENT)
        self.write(self.base + "Practice/2026-11-09 Test.yaml", BANK)
        status, _, body = self.lib.route("/test-2026-27/TST1001/practice/2026-11-09 Test", "")
        self.assertEqual(status, 422)
        self.assertIn("2026-11-09 Test.yaml", html.unescape(body.decode()))
        (self.data / self.base / "Practice/2026-11-09 Test.yaml").unlink()
        self.assertEqual(self.lib.route("/test-2026-27/TST1001/practice/2026-11-09 Test", "")[0], 200)


class Search(unittest.TestCase):
    """Search over every term's transcripts, text versions and practice material."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.course = self.data / "Terms/01. Test 2026-27/Test [A]"
        self.write(
            "Class Notes/Transcribed/2026-11-09.md",
            class_transcript(
                "TST1001",
                "2026-11-09",
                "## Rates\n\nThe **reaction rate** grows with heat.\n\n## Heat\n\nNo rate here.\n",
            ),
        )
        self.write(
            "Class Notes/Transcribed/2026-11-11.md",
            class_transcript("TST1001", "2026-11-11", "## Kinetics\n\nReaction only.\n"),
        )
        self.write("Materials/Transcribed/Unit 1/Lecture 3.md", MATERIAL)
        self.write("Practice/2026-11-09 Test MCQs.yaml", BANK)
        self.write("Practice/.2026-11-09 Hidden.md", "reaction rate")
        self.lib = server.Library(self.data, Path(self.tmp.name) / "cache", "http://compendium.localhost:8642")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel: str, text: str) -> None:
        f = self.course / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    def hits(self, q: str) -> list[tuple[str, list[str]]]:
        """Each result's link and the text of its lines."""
        status, _, body = self.lib.route("/search", "q=" + q)
        self.assertEqual(status, 200)
        page = body.decode()

        def text(h):
            return html.unescape(re.sub(r"<[^>]+>", "", h))

        return [
            (address(html.unescape(href)), [text(x) for x in re.findall(r'<p class="hit-line">(.*?)</p>', inner)])
            for href, inner in re.findall(r'<a class="hit passage" href="([^"]*)">(.*?)</a>', page, re.DOTALL)
        ]

    def test_the_best_passage_links_to_the_rendered_block_and_section(self):
        for query in ("REACTION rate", "rate reaction"):
            href, lines = self.hits(query)[0]
            path, block = href.split("?passage=")
            self.assertEqual(path, "/test-2026-27/Test [A]/notes/2026-11-09")
            self.assertTrue(block.endswith("#rates"))
            page = self.lib.route(path, "")[2].decode()
            self.assertIn(f'data-passage="{block.split("#")[0]}"', page)
            self.assertEqual(lines, ["The reaction rate grows with heat."])
        self.assertEqual(self.hits("reaction here")[0], ("/test-2026-27/Test [A]/notes/2026-11-09", []))

    def test_numbers_and_private_parts_of_sources(self):
        self.write(
            "Practice/2026-11-10 Areas.md",
            """---
title: Areas
---
## Rectangle

Draw 185 squares.

```numeric Area
fields: [[Area, 12345, hiddenclue]]
```

<solution>
A privateanswer.
</solution>
""",
        )
        for query in ("85", "12345", "hiddenclue", "0123456789abcdef", "16"):
            self.assertEqual(self.hits(query), [], query)
            self.assertEqual(json.loads(self.lib.route("/search", "suggest=1&q=" + query)[2])["results"], [], query)
        self.assertEqual(self.hits("privateanswer")[0][1], ["Inside solution"])
        self.assertIn("185", self.hits("185")[0][1][0])
        self.assertEqual(self.hits("squares&kind=material"), [])
        self.assertEqual(self.hits("squares&course=/other/"), [])
        (self.course / "Practice/2026-11-10 Areas.md").unlink()
        self.assertEqual(self.hits("squares"), [])

    def test_without_words_the_newest_files_are_listed(self):
        found = json.loads(self.lib.route("/search", "suggest=1&q=")[2])["results"]
        self.assertEqual(
            [r["title"] for r in found], ["Lecture 3", "Notes of Wed 11 Nov", "Test MCQs", "Notes of Mon 9 Nov"]
        )
        self.assertEqual(address(found[1]["url"]), "/test-2026-27/Test [A]/notes/2026-11-11")
        self.assertEqual(
            [h[0] for h in self.hits("&kind=practice")], ["/test-2026-27/Test [A]/practice/2026-11-09 Test MCQs"]
        )
        self.assertEqual(self.hits("&course=/other/"), [])

    def test_an_activity_is_found_by_the_text_it_shows_not_by_its_code(self):
        self.write(
            "Practice/2026-11-10 Waves.md",
            "---\ntitle: Waves\n---\n\n```activity Scaling\n"
            "<label for=s>Wavelength slider</label>\n<script>const hiddenVariable = 1;</script>\n```\n",
        )
        self.assertEqual(
            [h[0].split("?")[0] for h in self.hits("wavelength slider")],
            ["/test-2026-27/Test [A]/practice/2026-11-10 Waves"],
        )
        self.assertEqual(self.hits("hiddenVariable"), [])


class Photos(unittest.TestCase):
    """The photos in an answer."""

    ORIGIN = "http://compendium.localhost:8642"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.data.mkdir()
        self.lib = server.Library(self.data, Path(self.tmp.name) / "cache", self.ORIGIN)

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, content: bytes, origin: str = ORIGIN) -> tuple[int, dict]:
        status, _, body = self.lib.add_photo({"Origin": origin}, len(content), io.BytesIO(content))
        return status, json.loads(body)

    def saved(self, kind: str, *more: Image.Image) -> bytes:
        buf = io.BytesIO()
        Image.new("RGB", (3000, 1000), "white").save(
            buf, kind, **({"save_all": True, "append_images": more} if more else {})
        )
        return buf.getvalue()

    def kept(self) -> int:
        return len(list((self.data / ".compendium/photos").glob("*[!e]")))

    def test_a_photo_is_kept_shown_and_forgotten(self):
        status, reply = self.add(self.saved("PNG"))
        self.assertEqual((status, len(reply["photos"])), (200, 1))
        address = "/_library/ask/photos/" + reply["photos"][0]
        status, headers, body = self.lib.route(address, "")
        self.assertEqual(
            (status, headers["Content-Type"], max(Image.open(io.BytesIO(body)).size)), (200, "image/jpeg", 2200)
        )
        self.assertEqual(self.lib.ask.post("forget", json.dumps({"photo": reply["photos"][0]}).encode(), None)[0], 200)
        self.assertEqual(self.lib.route(address, "")[0], 404)

    def test_each_page_of_a_pdf_is_a_photo(self):
        page = Image.new("RGB", (600, 800), "white")
        self.assertEqual(len(self.add(self.saved("PDF", page, page))[1]["photos"]), 3)
        self.assertEqual(self.add(self.saved("PDF", *[page] * 20))[0], 422)

    def test_nothing_else_is_kept_or_reached(self):
        self.assertEqual(self.add(b"words")[0], 422)
        self.assertEqual(self.add(b"%PDF-1.7 broken")[0], 422)
        self.assertEqual(self.add(self.saved("PNG"), "http://elsewhere")[0], 403)
        self.assertEqual(self.kept(), 0)
        for name in ("../conversations/x.jsonl", ".gitignore", ""):
            self.assertEqual(self.lib.route("/_library/ask/photos/" + name, "")[0], 404)


class Inbox(unittest.TestCase):
    """The Inbox page: adding files, taking them out, and what became of each batch."""

    ORIGIN = "http://compendium.localhost:8642"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.inbox = self.data / "Inbox"
        term = self.data / "Terms/01. Test 2026-27"
        term.mkdir(parents=True)
        (term / "Term.yaml").write_text(TERM, encoding="utf-8")
        self.lib = server.Library(self.data, Path(self.tmp.name) / "cache", self.ORIGIN)

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, name: str, content: bytes = b"x", origin: str = ORIGIN) -> int:
        self.lib.addresses = server.Addresses(self.data)
        return self.lib.add(name, {"Origin": origin}, len(content), io.BytesIO(content))[0]

    def post(self, **request) -> int:
        return self.lib.post(
            "/inbox", {"Origin": self.ORIGIN, "Content-Type": "application/json"}, json.dumps(request).encode()
        )[0]

    def page(self) -> str:
        status, _, body = self.lib.route("/inbox", "")
        self.assertEqual(status, 200)
        return html.unescape(
            re.sub(
                r"\s+",
                " ",
                re.sub(
                    r"<[^>]+>",
                    " ",
                    body.decode().split('<section id="files">')[1].split('<section id="notes-to-add">')[0],
                ),
            )
        )

    def job(self, kind, path="", at=1.0, queued=False):
        chat = self.lib.ask.new()
        self.lib.ask.chats[chat.path.stem] = chat
        chat.events = [
            {
                "ask": "",
                "agent": "claude",
                "aside": kind,
                "title": "Test",
                "about": [{"path": path}] if path else [],
                "at": at,
            }
            | ({"queued": True} if queued else {})
        ]
        return chat

    def test_files_and_folders_are_added_under_free_names(self):
        for name in ("scan.pdf", "scan.pdf", "Week 5/Sheet.pdf"):
            self.assertEqual(self.add(name), 200)
        self.assertEqual(
            sorted(f.relative_to(self.inbox).as_posix() for f in self.inbox.rglob("*") if f.is_file()),
            ["Week 5/Sheet.pdf", "scan (2).pdf", "scan.pdf"],
        )
        self.assertIn("Week 5 1 file", self.page())

    def test_nothing_is_added_outside_the_inbox_or_by_another_site(self):
        for name in ("../x.pdf", "/x.pdf", "a/../../x.pdf", ".hidden", "a\\b.pdf", ""):
            self.assertEqual(self.add(name), 403, name)
        for origin in ("http://example.com", "http://compendium.localhost:9999"):
            self.assertEqual(self.add("x.pdf", origin=origin), 403)
        self.assertEqual([f for f in self.data.rglob("*") if f.is_file() and f.name != "Term.yaml"], [])

    def test_a_row_is_taken_out(self):
        for name in ("scan.pdf", "Week 5/Sheet.pdf"):
            self.add(name)
        version = self.versions()["Week 5"]
        for name in ("../Terms", "Week 5/Sheet.pdf", "other.pdf"):
            self.assertEqual(self.post(action="remove", name=name, version=version), 409, name)
        self.add("Week 5/Sheet 2.pdf")  # arrived since the page was made
        self.assertEqual(self.post(action="remove", name="Week 5", version=version), 409)
        self.assertEqual(self.post(action="remove", name="Week 5", version=self.versions()["Week 5"]), 200)
        self.assertEqual([f.name for f in self.inbox.iterdir()], ["scan.pdf"])

    def versions(self) -> dict[str, str]:
        return dict(re.findall(r'data-path="([^"]*)" data-version="([^"]*)"', self.lib.route("/inbox", "")[2].decode()))

    def test_uploads_of_one_name_at_the_same_time_both_arrive(self):
        class Slow(io.BytesIO):
            def read(source, n=-1):
                if not source.tell():
                    self.assertEqual(self.add("scan.pdf", b"second"), 200)
                return super().read(n)

        self.assertEqual(self.lib.add("scan.pdf", {"Origin": self.ORIGIN}, 5, Slow(b"first"))[0], 200)
        self.assertEqual(
            {f.name: f.read_bytes() for f in self.inbox.iterdir()}, {"scan.pdf": b"second", "scan (2).pdf": b"first"}
        )

    @unittest.skipIf(os.name == "nt", "links need a permission on Windows")
    def test_nothing_is_added_through_a_link_out_of_the_inbox(self):
        self.inbox.mkdir()
        (self.inbox / "Course").symlink_to(self.data / "Terms")
        self.assertEqual(self.add("Course/New/x.pdf"), 403)
        self.assertEqual([f.name for f in (self.data / "Terms").iterdir()], ["01. Test 2026-27"])

    def test_the_run_under_way_shows_how_far_each_file_is(self):
        originals = self.data / "Terms/01. Test 2026-27/Test/Class Notes/Originals"
        originals.mkdir(parents=True)
        for name in ("a.pdf", "b.pdf", "c.pdf"):
            self.add(name)
        run = self.job("inbox", "Inbox/a.pdf", at=time.time() - 5)
        run.turn = mock.Mock(asked=None)
        # before the agent has begun the batch, of the files it was asked for
        self.assertRegex(
            self.page(),
            "Inbox 0 of 1 done Looking through your files Stop a.pdf Waiting 2 files waiting .* b.pdf PDF c.pdf PDF .* Sort only Sort and transcribe",
        )
        run.events[0]["about"] = [{"path": "Inbox"}]
        self.assertIn(
            "Inbox 0 of 3 done Looking through your files Stop a.pdf Waiting b.pdf Waiting c.pdf Waiting Nothing else waiting",
            self.page(),
        )
        run.turn.asked = {"allow": "1", "wants": "Codex wants to run a command", "what": "git push"}
        self.assertIn(
            f'data-c="{run.path.stem}" data-allow="{{&quot;allow&quot;', self.lib.route("/inbox", "")[2].decode()
        )
        run.turn.asked = None
        at = dt.datetime(2026, 11, 10, 9, 5, tzinfo=self.lib.addresses.now.tzinfo).timestamp()
        run.events += [
            {"text": "Looking through", "at": at},
            {"text": " `your` 3 files.", "at": at + 1},
            {"step": "1", "at": at + 2},
            {"text": "\n\nWriting up Test.", "at": at + 60},
            {"text": "\n\nWri", "at": at + 120},
        ]
        (originals / "2026-11-09.pdf").write_bytes(b"x")
        reports = self.data / ".compendium/reports"
        reports.mkdir(parents=True)
        (reports / "2026-11-10 0900.yaml").write_text(
            """started: 2026-11-10 09:00
items:
- file: a.pdf
  became: [Terms/01. Test 2026-27/Test/Class Notes/Originals/2026-11-09.pdf]
- file: b.pdf
- file: c.pdf
  left: Which course is this from?
""",
            encoding="utf-8",
        )
        (self.inbox / "a.pdf").unlink()
        self.add("d.pdf")
        page = self.page()
        self.assertNotIn("Latest report", page)  # it is under way
        self.assertRegex(
            page,
            "2 files waiting Add files Add folder c.pdf PDF Which course is this from\\? d.pdf PDF .*Show in folder Sort only Sort and transcribe",
        )
        self.assertIn(
            "Inbox 0 of 3 done Writing up Test 09:05 Looking through your 3 files 09:06 Writing up Test Stop a.pdf Being transcribed b.pdf Waiting c.pdf Which course",
            page,
        )
        (originals.parent / "Transcribed").mkdir()
        (originals.parent / "Transcribed/2026-11-09.md").write_text(
            class_transcript("TST1001", "2026-11-09"), encoding="utf-8"
        )
        # each job that waits has its files, and those left are offered
        self.job("inbox", "Inbox/d.pdf", at=time.time(), queued=True)
        self.assertRegex(
            self.page(),
            "Inbox 1 file Starts next Cancel d.pdf PDF 1 file waiting .* c.pdf PDF .* Sort only Sort and transcribe",
        )
        self.job("degree", at=time.time() + 1, queued=True)
        self.job("inbox", "Inbox", at=time.time() + 2, queued=True)
        self.assertRegex(
            self.page(),
            "Degree and grades Waiting Cancel Inbox 1 file Waiting Cancel c.pdf PDF .* Nothing else waiting",
        )
        self.assertIn(
            "Inbox 1 of 3 done Writing up Test 09:05 Looking through your 3 files 09:06 Writing up Test Stop a.pdf Test: Notes of Mon 9 Nov",
            self.page(),
        )
        # once it failed, its report has what was done and what went wrong
        self.lib.ask.chats = {run.path.stem: run}
        run.turn = None
        run.events += [{"error": "It ended.", "at": time.time() + 5}]
        with mock.patch.object(self.lib.ask, "began", lambda started: run):
            waiting, reported = self.page().split("Latest report All reports")
        self.assertRegex(waiting, "^ Files 3 files waiting ")
        self.assertRegex(reported, "Inbox 3 files, 2 not processed, 1 place to check .* It ended. Ask about this")

    def test_a_paused_job_says_when_it_goes_on(self):
        now = dt.datetime(2026, 11, 18, 14, tzinfo=self.lib.addresses.now.tzinfo)
        run = self.job("coursework", at=now.timestamp())
        run.events += [{"error": "Used up."}, {"resume": now.timestamp() + 3720, "at": now.timestamp()}]
        with mock.patch.object(resolve, "now_in", lambda data: now):
            self.assertIn("Your coursework Usage limit reached, resumes at 15:02 Stop Nothing waiting", self.page())
            run.events[-1]["resume"] += 2 * 86400
            self.assertIn("resumes on Friday at 15:02", self.page())

    def test_an_empty_inbox_leads_to_finding_coursework(self):
        self.assertIn(
            "Nothing waiting Add files Add folder Add notes, slides or anything else from your courses. "
            "Coursework mixed in with other files? Let your agent pick it out Reports All reports",
            self.page(),
        )
        self.assertIn('href="/inbox/find"', self.lib.route("/inbox", "")[2].decode())
        page = self.lib.route("/inbox/find", "")[2].decode()
        self.assertIn('data-give="coursework" data-title="Your coursework"', page)
        self.assertNotIn(
            "data-clip", page.split('data-give="coursework"')[1].split("</textarea>")[1].split("</div></div>")[0]
        )
        self.assertEqual(self.lib.route("/inbox/find/", "")[:2], (301, {"Location": "/inbox/find"}))

    def test_a_report_says_what_each_file_became_or_why_it_stays(self):
        notes = self.data / "Terms/01. Test 2026-27/Test/Class Notes"
        for name, folder in (("2026-11-09.pdf", "Originals"), ("2026-11-09.md", "Transcribed")):
            (notes / folder).mkdir(parents=True)
            (notes / folder / name).write_text(
                class_transcript("TST1001", "2026-11-09") if name.endswith(".md") else "scan", encoding="utf-8"
            )
        self.add("odd.pdf")
        reports = self.data / ".compendium/reports"
        reports.mkdir(parents=True)
        (reports / "2026-11-10 0900.yaml").write_text(
            """started: 2026-11-10 09:00
items:
- file: scan.pdf
  became: [Terms/01. Test 2026-27/Test/Class Notes/Originals/2026-11-09.pdf]
- file: odd.pdf
  left: Which course is this from?
""",
            encoding="utf-8",
        )
        waiting, reported = self.page().split("Latest report All reports")
        self.assertIn("odd.pdf PDF Which course is this from?", waiting)
        self.assertIn("2 files, 1 not processed, 1 place to check", reported)
        self.assertIn("Test Notes of Mon 9 Nov 1 place to check", reported)
        self.assertIn("Not processed odd.pdf Which course is this from?", reported)
        # under them, what the agent said at the end of the run that began the batch
        at = dt.datetime(2026, 11, 10, 9, tzinfo=self.lib.addresses.now.tzinfo).timestamp()
        self.lib.ask.chats["run"] = run = self.lib.ask.new()
        run.events = [
            {"ask": "", "agent": "claude", "aside": "inbox", "at": at - 5},
            {"text": "Reading."},
            {"step": "1"},
            {"text": "**Check** the last"},
            {"text": " line."},
            {"end": "done", "at": at + 60},
            {"ask": "Thanks", "at": at + 90},
            {"text": "Bye."},
            {"end": "done", "at": at + 95},
        ]
        self.assertRegex(self.page(), "odd.pdf Which course is this from\\? Check the last line. Ask about this *$")
        self.assertNotIn("Reading.", self.page())
        for change in ({"end": "stopped", "at": at + 60}, {"end": "done", "at": at - 1}):
            run.events[5] = change
            self.assertNotIn("Check the last", self.page())

    def test_a_report_groups_files_by_where_they_went(self):
        reports, term = self.data / ".compendium/reports", "Terms/01. Test 2026-27"
        reports.mkdir(parents=True)
        items = "".join(
            f"- file: chem/{n}.pdf\n  became: ['{term}/Test/Materials/Originals/Sheet {n}.pdf']\n" for n in range(1, 7)
        )
        items += f"- file: plan.pdf\n  became: ['{term}/Exam plan.pdf']\n- file: card.pdf\n  became: [Extra/Card.pdf]\n- file: page 1.jpg\n  became: [Extra/Pages.pdf]\n- file: page 2.jpg\n  became: [Extra/Pages.pdf]\n- file: late.pdf\n"
        (reports / "2026-11-10 090000.yaml").write_text("started: 2026-11-10 09:00\nitems:\n" + items, encoding="utf-8")
        page = self.page()
        self.assertRegex(
            page,
            "11 files, 1 not processed Tue 10 Nov, 09:00 Test Sheet 1.pdf Sheet 2.pdf Sheet 3.pdf 3 more Sheet 4.pdf Sheet 5.pdf Sheet 6.pdf "
            "Test 2026-27 Exam plan.pdf Extra Card.pdf Pages.pdf Not processed late.pdf Ask about this",
        )

    def test_help_links_to_the_pages_it_speaks_of(self):
        status, _, body = self.lib.route("/help", "")
        self.assertEqual(status, 200)
        article = body.decode().split("<article", 1)[1].split("</article>")[0]
        self.assertIn("Edit your ", article)
        self.assertIn('href="/settings/calendar" class="go-to"', article)
        links = set(re.findall(r'href="(/[^"#]*)"', article))
        self.assertGreater(len(links), 3)
        for href in links:
            self.assertEqual(self.lib.route(href, "")[0], 200, href)

    def test_help_shows_a_request_in_handwritten_notes_and_what_it_becomes(self):
        page = self.lib.route("/help", "")[2].decode()
        before, after = page.split('<div class="before-after">')[1].split(">Transcribed</p>")
        self.assertIn("[@add]</text>", before)
        self.assertIn('data-kind="added"', after)
        self.assertNotIn("EXAMPLE", page)
        self.assertEqual(self.lib.route(re.search(r'"Reenie Beanie"; src: url\("([^"]+)"', page)[1], "")[0], 200)

    def test_reports_lists_every_run_the_latest_first(self):
        reports = self.data / ".compendium/reports"
        reports.mkdir(parents=True)
        (reports / "2026-11-10 090000.yaml").write_text(
            "started: 2026-11-10 09:00\nitems:\n- file: odd.pdf\n  left: Which course?\n", encoding="utf-8"
        )
        at = dt.datetime(2026, 11, 10, 9, tzinfo=self.lib.addresses.now.tzinfo).timestamp()
        self.lib.ask.chats["run"] = run = self.lib.ask.new()
        run.events = [
            {
                "ask": "",
                "about": [{"path": "Terms/01. Test 2026-27/Test"}],
                "agent": "claude",
                "aside": "notes",
                "title": "Test",
                "at": at + 3600,
            },
            {"text": "The notes of 9 November stop early."},
            {"end": "done", "at": at + 3700, "transcribed": ["2026-11-02", "2026-11-09"]},
        ]
        page = self.lib.route("/reports", "")[2].decode()
        body = " ".join(re.sub("<[^>]+>", " ", page[page.index('class="listed') : page.index("</main>")]).split())
        self.assertRegex(
            body,
            "Test 2 classes transcribed Tue 10 Nov, 10:01 The notes of 9 November stop early. Ask about this Inbox 1 file, 1 not processed Tue 10 Nov, 09:00 Not processed odd.pdf Which course\\?",
        )
        run.events[1:] = [{"error": "It ended.", "at": at + 3700}]
        self.assertRegex(self.reports(), "^Test Failed Tue 10 Nov, 10:01 It ended. Ask about this Inbox 1 file")
        run.events[1]["transcribed"] = ["2026-11-02"]
        self.assertRegex(self.reports(), "^Test 1 class transcribed Tue 10 Nov, 10:01 It ended. Ask about this")
        run.events[1] = {"end": "stopped", "transcribed": [], "at": at + 3700}  # before it did anything
        self.assertRegex(self.reports(), "^Inbox 1 file")

    def reports(self):
        page = self.lib.route("/reports", "")[2].decode()
        return " ".join(
            re.sub("<[^>]+>", " ", page[page.index('class="listed') : page.index("</main>")]).split()
        ).removeprefix('class="listed reports"> ')

    def test_reports_of_coursework_and_the_degree(self):
        at = dt.datetime(2026, 11, 10, 9, tzinfo=self.lib.addresses.now.tzinfo).timestamp()
        term, chat = "Terms/01. Test 2026-27", self.job("coursework", at=at)
        files = (
            [f"{term}/Test/Class Notes/Originals/2026-11-09.pdf"]
            + [f"{term}/Test/Materials/Originals/Sheet {n}.pdf" for n in range(1, 6)]
            + [f"{term}/Other/Work/Essay/essay.docx"]
        )
        chat.events += [{"text": "I left out **Games**.", "at": at}, {"end": "done", "copied": files, "at": at + 60}]
        self.job("degree", at=at).events.extend(
            [{"text": "What is an A+ worth?", "at": at}, {"end": "done", "at": at + 120}]
        )
        self.job("inbox", "Inbox", at=at).events.extend(
            [{"text": "Nothing to sort.", "at": at}, {"end": "done", "at": at + 180}]
        )
        self.job("inbox", "Inbox", at=at).events.append({"error": "It could not start.", "at": at + 240})
        self.job("degree", at=at).events.append({"end": "stopped", "at": at + 300})
        self.assertEqual(
            self.reports(),
            "Inbox Failed Tue 10 Nov, 09:04 It could not start. Ask about this Inbox Tue 10 Nov, 09:03 Nothing to sort. Ask about this "
            "Degree and grades Tue 10 Nov, 09:02 What is an A+ worth? Ask about this Your coursework 7 files copied Tue 10 Nov, 09:01 "
            "Other Test 2026-27 essay.docx Test Test 2026-27 Notes of Mon 9 Nov Sheet 1.pdf Sheet 2.pdf 3 more Sheet 3.pdf Sheet 4.pdf Sheet 5.pdf "
            "I left out Games . Ask about this",
        )


class WrittenCode(unittest.TestCase):
    def test_every_language_offered_has_colours(self):
        script = (Path(server.__file__).parent / "pages" / "write.js").read_text(encoding="utf-8")
        for language in re.search(r"LANGUAGES = `(.*?)`", script, re.S)[1].split(","):
            self.assertIsNotNone(engine.highlight("x", language.split()[0].lower()), language)
