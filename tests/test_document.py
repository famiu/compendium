"""Tests of documents: what `compendium document` renders from a document's source.

Usage: uv run python -m unittest tests.test_document
"""

import html
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from compendium import artist, diagrams, document, maths

ACTIVITY = """```activity Scaling a square
<label for="side">Side</label>
<input id="side" type="range">
<script>document.querySelector('#side').value = 2;</script>
```
"""


def problems(text: str, role: str = "practice") -> list[str]:
    try:
        document.render_text("---\ntitle: T\n---\n\n" + text, role)
    except document.BuildError as e:
        return e.problems
    return []


class Equations(unittest.TestCase):
    def test_uneven_groups_stack_only_independent_equations(self):
        def rows(tex):
            block = r"\begin{aligned}" + tex + r"\end{aligned}"
            return maths.flow_points(maths.render_tex(block, True)).count("<mtr>")

        self.assertEqual(rows(r"a&=1 & b&=2 \\ c&=3"), 3)
        self.assertEqual(rows(r"a&=1 & b&=2 \\ c&=3 & d&=4"), 2)
        self.assertEqual(rows(r"a&=1 & b&=2 \\ &=3"), 2)


class Words(unittest.TestCase):
    def test_an_operator_between_words_keeps_its_room(self):
        self.assertNotIn(
            "<mtext>", maths.render_tex(r"\text{rate} = \text{speed}", False)
        )  # browsers take mtext for a space
        self.assertIn("<mtext>", maths.render_tex(r"T_{\text{max}}", False))


class Functions(unittest.TestCase):
    def test_a_thin_space_sets_a_function_name_apart(self):
        def drawn(tex, display=False):
            out = maths.render_tex(tex, display).replace(maths.THIN, "_")
            return re.sub(r"<[^>]+>", "", out).replace("\u2061", "")

        for tex, text in (
            (r"\ln 0.80", "ln_0.80"),
            (r"2\ln x", "2_ln_x"),
            (r"x\ln x", "x_ln_x"),
            (r"(a)\ln x", "(a)_ln_x"),
            (r"\ln\ln x", "ln_ln_x"),
            (r"\sin^2 x\cos x", "sin2_x_cos_x"),
            (r"\sin\frac{a}{b}", "sin_ab"),
            (r"e^{x\ln x}", "ex_ln_x"),
            (r"\sin(x)", "sin(x)"),
            (r"\sin\left(x\right)", "sin(x)"),
            (r"(\ln x)", "(ln_x)"),
            (r"a + \ln x = b", "a+ln_x=b"),
            (r"\ln -x", "ln−x"),
            (r"\sin\,x", "sin\u2009x"),
            (r"\operatorname*{arg\,max}_x f", "arg\u2009maxx_f"),
        ):
            with self.subTest(tex=tex):
                self.assertEqual(drawn(tex), text)
        self.assertEqual(drawn(r"\lim_{n} a", True), "limn_a")

    def test_a_function_name_fills_one_place_of_a_script_or_fraction(self):
        for tex in (r"x^{\max}", r"x_{\sup_A}", r"\frac{\log_2}{x}", r"\frac{\max}{x}"):
            with self.subTest(tex=tex):
                element = maths.math_children(maths.MATH_ROOT.match(maths.render_tex(tex, False))[2])[0]
                self.assertEqual(len(maths.math_children(element[element.index(">") + 1 : element.rindex("</")])), 2)


class Roles(unittest.TestCase):
    def test_a_course_folder_says_what_a_document_is(self):
        for path, role in (
            ("Class Notes/Transcribed/2030-02-18.md", "transcript"),
            ("Materials/Transcribed/Practice/Sheet 1.md", "material"),
            ("Practice/2030-02-18_guide.md", "practice"),
            ("Notes.md", None),
        ):
            with self.subTest(path=path):
                self.assertEqual(document.role_at(Path("Autumn 2030/ABC101") / path), role)


class Figures(unittest.TestCase):
    def test_a_group_holds_two_or_more_diagrams_and_takes_a_caption(self):
        group = '<figure title="Pair">\n\n```dot\ndigraph { a }\n```\n\nCaption: One.\n\n```dot\ndigraph { b }\n```\n\n</figure>\n\nCaption: Both.\n'
        self.assertEqual(problems(group), [])
        body = document.render_text("---\ntitle: T\n---\n\n" + group)["BODY"]
        self.assertRegex(
            body,
            r'(?s)<figure class="figure-group panel"><p class="figure-title">Pair</p><div class="figure-panels">'
            r'.*</div><figcaption data-passage="[^"]+">Both\.</figcaption><button[^>]*class="icon-btn larger".*</button></figure>',
        )
        self.assertEqual(
            problems("<figure>\n\n```dot\ndigraph { a }\n```\n\n</figure>\n"),
            ["5: a figure group holds two or more diagrams"],
        )
        self.assertIn(
            "a figure group holds only diagrams, each with its caption",
            problems("<figure>\n\nText.\n\n```dot\ndigraph { a }\n```\n\n```dot\ndigraph { b }\n```\n\n</figure>\n")[0],
        )


SECTION = "---\ntitle: T\n---\n\n## Questions\n\n"  # its text starts on line 7
PROBLEM = """<problem id="sum" title="Sum of $n$" marks="5">

State it.

<hint>
Pair them.
</hint>

<solution>
Half of $n(n+1)$.

</problem>
"""  # its solution is not closed


def ask(id_, text="Text.\n"):
    return f'<problem id="{id_}">\n{text}</problem>\n'


class Blocks(unittest.TestCase):
    def body(self, text):
        return document.render_text(SECTION + text)["BODY"]

    def found(self, text, role="practice"):
        try:
            document.render_text(SECTION + text, role)
        except document.BuildError as e:
            return e.problems
        return []

    def test_a_problem_is_numbered_and_named_and_has_a_place_for_its_answer(self):
        content = document.render_text(
            SECTION
            + '<problem id="sum" title="Sum of $n$" marks="5" untaught="true">\nState it.\n\n<hint>\nPair them.\n</hint>\n\n'
            "<solution>Half.</solution>\n</problem>\n\nShared.\n\n" + ask("second", "Why?\n")
        )
        body = re.sub(r' data-passage="[^"]*"| data-tex="n"|<math.*?</math>', "", content["BODY"])
        self.assertIn(
            '<section class="problem" aria-labelledby="p1" data-number="1" data-id="sum" data-marks="5" data-untaught="true">\n'
            '<h3 id="p1"><span class="h-num">1</span> Sum of <span class="katex"></span></h3>\n<div class="pmeta">',
            body,
        )
        self.assertIn(
            '<p>State it.</p>\n<div class="answer-place" hidden></div>\n<details class="reveal fold" data-kind="hint">'
            "<summary>Hint</summary>",
            body,
        )
        self.assertIn(
            '</div></details>\n</section>\n<p>Shared.</p>\n<section class="problem is-untitled" aria-labelledby="p2" data-number="2" data-id="second">\n'
            '<h3 id="p2"><span class="p-word">Problem </span>2</h3>\n<p>Why?</p>\n<div class="answer-place" hidden></div>\n</section>',
            body,
        )
        self.assertIn('<span class="rn">2</span><span class="rt">Why?</span>', content["TOC"])
        self.assertEqual(
            [(h["id"], h["problem"]) for h in content["outline"]], [("questions", 0), ("p1", 1), ("p2", 2)]
        )

    def test_only_a_problem_without_a_numeric_check_has_a_place_for_an_answer(self):
        check = "```numeric Sum\nfields: [[n, 1, Count.]]\n```\n\n<solution>\nOne.\n</solution>\n"
        for text in ask("a", check), check, "<solution>\nAlone.\n</solution>\n", "### 1. Heading\n\nText.\n":
            with self.subTest(text=text):
                self.assertNotIn("answer-place", self.body(text))
        self.assertRegex(
            self.body(ask("a", "- One\n\n  <solution>\n  Two.\n  </solution>\n")), r"(?s)answer-place.*<ul>"
        )
        self.assertRegex(self.body(ask("a", "- One\n\n  <hint>\n  Two.\n  </hint>\n")), r"(?s)answer-place.*<ul>")

    def test_a_solution_holds_callouts_and_a_callout_a_reveal(self):
        body = self.body(
            ask("a", '<solution>\n<note title="Aside">\nText.\n</note>\n</solution>\n')
            + '\n<tip>\n<reveal title="Two $n$">\nMore.\n</reveal>\n</tip>\n'
        )
        self.assertIn(
            '<div class="details-body">\n<aside class="callout" data-kind="note"><p class="callout-title">Aside</p>',
            body,
        )
        self.assertRegex(
            body,
            r'<aside class="callout" data-kind="tip"><details class="reveal fold" data-kind="reveal"><summary>Two <span',
        )

    def test_a_tag_in_code_is_code(self):
        body = self.body("<note>\n```text\n</note>\n```\n\nInside.\n</note>\n")
        self.assertRegex(body, r"(?s)<aside[^>]*><pre.*&lt;/note&gt;\n</code></pre>\n<p[^>]*>Inside\.</p>\n</aside>")

    def test_a_wrong_structure_is_reported_where_it_is(self):
        for text, line, said in (
            (PROBLEM, 18, "</problem> comes before </solution>, for the <solution> opened on line 15"),
            ("<note>\nText.\n", 7, "<note> is never closed with </note>"),
            (
                "<details>\n<summary>Solution</summary>\n\nText.\n\n</details>\n",
                7,
                "<details> is not a tag of a document",
            ),
            ("</div>\n", 7, "<div> is not a tag of a document"),
            ('<svg viewBox="0 0 9 9">\n<desc>A line.</desc>\n</svg>\n', 7, "a drawing is an ```svg block"),
            ('<svg viewBox="0 0 9 9"><desc>A line.</desc></svg>\n', 7, "a drawing goes in an ```svg block"),
            ('```svg\n<svg viewBox="0 0 9 9"></svg>\n```\n', 7, "a drawing needs a <desc>"),
            ('```svg\n<svg><desc>A.</desc><path d="M0 0"/></svg>\n```\n', 7, "<path> has no fill"),
            (
                '```svg\n<svg><desc>A.</desc><path fill="#123456"/></svg>\n```\n',
                7,
                "is not black, white or a palette colour",
            ),
            ("```svg\n<svg><desc>A.</desc>\n```\n", 7, "the drawing is not valid XML"),
            ("Text.\n\n</note>\n", 9, "</note> closes nothing: no <note> is open here"),
            (
                "<note>\n- One\n  </note>\n",
                9,
                "is inside a list or quote, and the <note> it closes was opened outside it, on line 7",
            ),
            ("<note>\n<tip>\nText.\n</tip>\n</note>\n", 8, "a <tip> cannot go inside the <note> opened on line 7"),
            (
                "<hint>\n<solution>\nText.\n</solution>\n</hint>\n",
                8,
                "a <solution> cannot go inside the <hint> opened on line 7",
            ),
            (ask("a", ask("b")), 8, "a <problem> cannot go inside the <problem> opened on line 7"),
            ('- One\n\n  <problem id="a">\n  Text.\n  </problem>\n', 9, "a <problem> cannot go inside a list or quote"),
            (ask("a", "#### Part\n"), 8, "no headings inside the <problem> opened on line 7"),
            ("<note>\n#### Part\n</note>\n", 8, "no headings inside the <note> opened on line 7"),
            (
                ask("a", "<solution>\nText.\n</solution>\n\nMore.\n"),
                12,
                "nothing follows a problem's last solution, which closes on line 10",
            ),
            ('<problem title="Sum">\nText.\n</problem>\n', 7, "a problem has an id"),
            (ask("a") + "\n" + ask("a"), 11, "the problem on line 7 has the id 'a' already"),
            ('<problem id="a" points="2">\nText.\n</problem>\n', 7, "unknown attribute 'points'"),
            ('<problem id="a" id="b">\nText.\n</problem>\n', 7, "'id' is given twice"),
            ("<problem id=a>\nText.\n</problem>\n", 7, "each value in quotes"),
            ("<reveal>\nText.\n</reveal>\n", 7, "a <reveal> has a title"),
            ('<solution title="Why">\nText.\n</solution>\n', 7, "unknown attribute 'title'; <solution> takes none"),
            ("<notes>\nText.\n</notes>\n", 7, "unknown tag <notes>; did you mean <note>?"),
        ):
            with self.subTest(text=text):
                found = self.found(text)
                self.assertTrue(found and found[0].startswith(f"{line}: "), found)
                self.assertEqual(len(found), 2 if "id=a>" in text else 1, found)
                self.assertIn(said, found[0])

    def test_problems_go_only_in_practice_material_and_under_a_section(self):
        self.assertEqual(
            self.found(ask("a"), "transcript"), ["7: a problem goes in practice material, not in a transcript"]
        )
        self.assertEqual(problems(ask("a")), ["5: a problem belongs to a ## section"])
        self.assertEqual(
            self.found('### 1. Heading\n\n<reveal title="Connections">\nText.\n</reveal>\n', "material"), []
        )


class Activities(unittest.TestCase):
    def test_an_activity_runs_in_a_sandboxed_frame_with_the_pages_palette(self):
        body = document.render_text("---\ntitle: T\n---\n\n" + ACTIVITY + "\nCaption: Its area.\n")["BODY"]
        frame = re.search(
            r'<iframe class="activity-frame" title="Scaling a square" sandbox="allow-scripts" loading="lazy" '
            r'srcdoc="([^"]*)"></iframe><figcaption data-passage="[^"]+">Its area\.</figcaption>',
            body,
        )
        page = html.unescape(frame[1])
        self.assertIn("default-src 'none'", page)
        self.assertIn("--accent:", page)
        self.assertIn('@font-face{font-family:"IBM Plex Sans"', page)
        self.assertIn("document.querySelector('#side').value = 2;", page)

    def test_an_activity_goes_only_in_a_document_that_is_not_a_transcript(self):
        self.assertEqual(
            problems(ACTIVITY, "transcript"), ["5: an activity goes in practice material, not in a transcript"]
        )
        self.assertEqual(
            problems("```activity\n<p>x</p>\n```\n"),
            ["5: an activity has a title after 'activity' and its HTML in the block"],
        )
        with self.assertRaises(document.BuildError) as e:
            document.render_fragment(ACTIVITY)
        self.assertEqual(e.exception.problems, ["1: an activity goes in a document, not here"])

    def test_a_script_that_does_not_compile_is_reported_on_its_line(self):
        self.assertRegex(
            problems("```activity Broken\n<p>x</p>\n<script>\nlet a = 1;\nlet = = ;\n</script>\n```\n")[0],
            r"^9: the activity's script does not compile: SyntaxError",
        )


@unittest.skipIf(os.name != "posix", "no sandbox on Windows refuses send")
class Sandbox(unittest.TestCase):
    def test_a_document_builds_where_sending_on_a_socket_is_refused(self):
        code = (
            "import socket\n"
            "class Socket(socket.socket):\n"
            "    def send(self, *args):\n"
            "        raise PermissionError(1, 'Operation not permitted')\n"
            "socket.socket = Socket\n"
            "from compendium.engine import engine\n"
            "print(engine().eval('1 + 1'))\n"
        )
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stdout.strip(), "2", out.stderr)


class Engine(unittest.TestCase):
    def test_threads_that_draw_at_once_start_one_engine(self):
        code = (
            "import threading\n"
            "from compendium import engine, maths\n"
            "starts, v8 = [], engine.v8\n"
            "engine.v8 = lambda: starts.append(1) or v8()\n"
            "at_once = threading.Barrier(4)\n"
            "def draw(n):\n"
            "    at_once.wait()\n"
            "    maths.render_tex(f'x_{n}', False)\n"
            "    engine.highlight('x = 1', 'python')\n"
            "threads = [threading.Thread(target=draw, args=(n,)) for n in range(4)]\n"
            "for t in threads: t.start()\n"
            "for t in threads: t.join()\n"
            "print(len(starts))\n"
        )
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "1"), out.stderr[-500:])


class FrontMatter(unittest.TestCase):
    def test_a_key_without_a_value_is_left_out(self):
        header = document.render_text("---\ntitle: T\nkind:\nteacher:\nsources:\n---\n\nText.\n")["HEADER"]
        self.assertNotIn("None", header)
        self.assertNotIn("eacher", header)

    def test_a_formula_in_the_front_matter_that_does_not_render_is_a_problem(self):
        with self.assertRaises(document.BuildError) as e:
            document.render_text("---\ntitle: Limits of $\\frac{1$\n---\n\nText.\n")
        self.assertTrue(e.exception.problems[0].startswith("1: maths in the front matter does not render"))

    def test_a_documents_language_is_on_its_text_and_not_in_its_header(self):
        content = document.render_text('---\ntitle: T\nlang: "es"\n---\n\nTexto.\n')
        self.assertNotIn("lang", content["HEADER"])
        self.assertIn('<article class="doc" lang="es">', document.assemble(content))
        norwegian = document.render_text("---\ntitle: T\nlang: no\n---\n\nTekst.\n")
        self.assertIn('lang="no"', document.assemble(norwegian))
        with self.assertRaises(document.BuildError):
            document.render_text("---\ntitle: T\nlang: Spanish language\n---\n\nTexto.\n")

    def test_values_are_kept_as_they_are_written(self):
        meta, _, problems = document.front_matter(
            "---\ntitle: 010\nsection: 1.10\ntime: 1:30\nanswer: yes\ndate: 2030-09-02\nsources: [007, on]\n---\n", []
        )
        self.assertEqual(
            (meta, problems),
            (
                {
                    "title": "010",
                    "section": "1.10",
                    "time": "1:30",
                    "answer": "yes",
                    "date": "2030-09-02",
                    "sources": ["007", "on"],
                },
                [],
            ),
        )


class Problems(unittest.TestCase):
    def test_the_problems_of_a_line_are_listed_as_they_are_found(self):
        found = problems(" ".join(f"[? {c}]" for c in "hgfedcba"), "transcript")
        self.assertEqual([re.search(r"\[\? (.)\]", p)[1] for p in found], list("hgfedcba"))

    def test_code_is_not_read_as_text(self):
        for text in (
            "~~~sh\n# comment\n~~~\n",
            "````md\n```\n# Title\n```\n````\n",
            "- One\n\n  ```tex\n  \\[ x \\]\n  ```\n",
            "Displays start with `\\[` in LaTeX.\n",
            "Text.\n\n    # comment\n",
        ):
            with self.subTest(text=text):
                self.assertEqual(problems(text), [])
        self.assertIn("no '# ' heading", problems("```sh\nls\n```\n\n# Title\n")[0])
        self.assertTrue(
            problems("- One\n\n  ```plot\n  x = 1\n  c = '#123456'\n  ```\n")[0].startswith("9: colour '#123456'")
        )


class Requests(unittest.TestCase):
    def test_a_request_left_in_a_transcript_is_a_problem(self):
        for request in "[@add]", "[@add: the diagram of $a[i]$]", "[@note: this part\nis mine]":
            for text in request, f"```c\nint x;  // {request}\n```":
                with self.subTest(text=text):
                    self.assertRegex(
                        problems(f"Text.\n\n{text}\n", "transcript")[0], r"request '\[@.*left in the transcript"
                    )

    def test_only_a_request_as_defined_is_one(self):
        for text in (
            "[@add ",
            "[@add:]",
            "[@adding: x]",
            "[@Add]",
            "[@copy]",
            "mail [@note]",
            "[add: x]",
            "[? p3: request not filled: [@add: the diagram]; the course has none]",
        ):
            with self.subTest(text=text):
                self.assertEqual(problems(f"{text}\n", "transcript"), [])
        self.assertEqual(problems("[@add]\n"), [])  # not a transcript


class RequestsToPress(unittest.TestCase):
    def test_a_link_that_stands_alone_is_set_apart(self):
        body = document.render_body(
            "[Notes](/a)\n\n[Site](https://example.org)\n\nSee [Notes](/a).\n\n- [Notes](/a)\n", False, None
        )[0]
        self.assertEqual(re.findall(r'<a href="([^"]*)" class="go-to">', body), ["/a", "https://example.org"])
        self.assertEqual((body.count(document.GO_ICON), body.count(document.LEAVE_ICON)), (1, 1))

    def test_requests_in_a_row_are_buttons_that_fill_in_ask(self):
        body = document.render_text(
            "---\ntitle: T\n---\n\n- Read on.\n\n  <ask>First.</ask>\n\nThen:\n\n"
            '<ask>Is $n < 2$ "small"?</ask>\n\n<ask>\nSecond.\n</ask>\n\nEnd.\n'
        )["BODY"]
        self.assertEqual(
            re.findall('data-fill="(.*?)"', body), ["First.", "Is $n &lt; 2$ &quot;small&quot;?", "Second."]
        )
        self.assertEqual((body.count('<div class="asks">'), body.count("data-ask-new")), (2, 3))
        self.assertNotRegex(body, r"<button[^>]*>(?:(?!</button>).)*<p>")

    def test_a_request_holds_one_paragraph_and_stands_outside_other_tags(self):
        for text, line, message in (
            ("<ask>One.\n\nTwo.</ask>\n", 5, "what <ask> holds"),
            ("<ask>\nOne.\n\nTwo.\n</ask>\n", 5, "one paragraph"),
            ("<ask></ask>\n", 5, "<ask> is empty"),
            ("<ask>See [this](x.md).</ask>\n", 5, "without links"),
            ("<tip>\n<ask>One.</ask>\n</tip>\n", 6, "cannot go inside the <tip>"),
            ("<ask>\n<tip>One.</tip>\n</ask>\n", 6, "a <tip> cannot go inside the <ask>"),
        ):
            with self.subTest(text=text):
                found = problems(text)
                self.assertTrue(any(p.startswith(f"{line}: ") and message in p for p in found), found)
        self.assertTrue(any("goes in practice material" in p for p in problems("<ask>One.</ask>\n", "transcript")))


class Code(unittest.TestCase):
    def test_a_review_mark_in_code_stays_whole_inside_its_token(self):
        body = document.render_text(
            "---\ntitle: T\n---\n\n```cpp\nint a;  // size [? p2: a or n]\n```\n", "transcript"
        )["BODY"]
        self.assertRegex(
            body,
            r'<span class="token comment"> *// size <span class="rm-code" id="rm-1" data-kind="unsure">'
            r"\[\? p2: a or n\]</span></span>",
        )


class Diagrams(unittest.TestCase):
    def test_a_graph_that_loses_an_edge_or_a_label_fails(self):
        for code, said in (
            (
                'digraph { node [shape=record]; a [label="1|2"]; b [label="3|4"]; {rank=same; a -> b} }',
                "cannot draw a -> b: .* shape=plain",
            ),
            ("digraph { a [label=<<b>x</b><br>y>] }", "in label of node a"),
        ):
            with self.assertRaisesRegex(diagrams.DiagramError, said):
                diagrams.draw("dot", code)

    def test_a_link_that_runs_code_fails(self):
        for kind, code in (("dot", 'digraph { a [URL="%s"] }'), ("plot", 'plt.text(.5, .5, "a", url="%s")')):
            with self.subTest(kind):
                self.assertIn("<a ", diagrams.draw(kind, code % "https://example.com")["svg"])
                with self.assertRaisesRegex(diagrams.DiagramError, "cannot go in a diagram"):
                    diagrams.draw(kind, code % "javascript:alert(1)")

    def test_an_svg_block_holds_one_drawing_that_runs_nothing(self):
        for code in (
            '<svg onload="run()"></svg>',
            "<svg><script>run()</script></svg>",
            '<svg><a href="javascript:run()"/></svg>',
            "<svg></svg><p>x</p>",
            "<p>x</p><svg></svg>",
            "<svg></svg><svg></svg>",
            "<svg><style>a{}</style></svg>",
            "<svg><foreignObject/></svg>",
            "<svg>",
            "Text.",
        ):
            with self.subTest(code), self.assertRaises(diagrams.DiagramError):
                diagrams.draw("svg", code)

    def test_an_svg_block_is_a_diagram_like_the_others(self):
        drawing = '```svg A {} $n$\n<svg viewBox="0 0 90 9">\n<desc>A line.</desc>\n\n<path d="M0 0h9" fill="none" stroke="#000"/>\n</svg>\n```\n\nCaption: Drawn.\n\n'
        text = SECTION + ask(
            "a",
            "Look.\n\n<solution>\n<figure>\n"
            + drawing.format("line")
            + drawing.format("copy")
            + "</figure>\n</solution>\n",
        )
        body = document.render_text(text)["BODY"]
        self.assertEqual(
            len(
                re.findall(
                    r'<figure class="diagram panel" id="figure-\d" data-kind="svg"[^>]*><p class="figure-title">A (?:line|copy) <span',
                    body,
                )
            ),
            2,
        )
        self.assertEqual(body.count('<path d="M0 0h9" fill="none" style="stroke: var(--d-ink)"/>'), 2)
        self.assertEqual(body.count("Drawn.</figcaption>"), 2)

    def test_diagram_code_cannot_reach_files_the_internet_or_programs(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        secret, made = Path(tmp.name, "secret.txt"), Path(tmp.name, "made.txt")
        secret.write_text("secret")
        start = f"[{sys.executable!r}, '-c', {f'open({str(made)!r}, chr(119))'!r}]"
        for code in (
            f"open({str(secret)!r}).read()",
            f"np.fromfile({str(secret)!r})",
            f"import os; os.remove({str(secret)!r})",
            f"open({str(made)!r}, 'w')",
            f"plt.savefig({str(made.with_suffix('.png'))!r})",
            f"import os; os.listdir({tmp.name!r})",
            "import socket; socket.create_connection(('127.0.0.1', 9))",
            f"import subprocess; subprocess.run({start})",
            f"import os; os.spawnv(os.P_WAIT, {sys.executable!r}, {start})",
            "import ctypes; ctypes.CDLL(None)",
            "import _interpreters",
        ):
            with self.subTest(code), self.assertRaises(diagrams.DiagramError):
                diagrams.draw("plot", code)
        self.assertEqual([p.name for p in Path(tmp.name).iterdir()], ["secret.txt"])

    def test_a_diagram_that_never_ends_is_stopped_and_the_next_one_drawn(self):
        with (
            mock.patch.object(artist, "TIME_LIMIT", 1),
            self.assertRaisesRegex(diagrams.DiagramError, "longer than 1 seconds"),
        ):
            diagrams.draw("plot", "while True: pass")
        self.assertIn("<svg", diagrams.draw("plot", "plt.plot([0, 1])")["svg"])

    def test_a_label_at_the_end_of_an_upright_component_is_reported(self):
        for part, reported in (
            ('SourceV().up().label("6 V", loc="left")', True),
            ('Resistor().down().label("6 V", loc="right")', True),
            ('SourceV().up().label("6 V", loc="top")', False),
            ('Resistor().right().label("6 V", loc="right")', False),
            ('Resistor().down().label(("+", "6 V", "-"), loc="left")', True),
            ('Resistor().down().label("", loc="left")', False),
            ('Resistor().down().label(("", " "), loc="left")', False),
            ('Line().up().label("6 V", loc="right")', False),
        ):
            found = diagrams.draw("schemdraw", f"d = schemdraw.Drawing()\nd.add(elm.{part})")["overlaps"]
            self.assertEqual(any("end of an upright component" in f for f in found), reported, part)

    def test_plots_and_circuits_draw_text_in_the_pages_font_once_made(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows keeps fonts in use
        self.addCleanup(tmp.cleanup)
        artist.artists.rest()  # an artist keeps the cache folder it started with
        self.addCleanup(artist.artists.rest)
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": tmp.name}):
            plot = diagrams.draw("plot", 'plt.plot([0, 1], [0, 1]); plt.xlabel("t")')["svg"]
            circuit = diagrams.draw("schemdraw", 'd = schemdraw.Drawing()\nd.add(elm.Resistor().label("R"))')["svg"]
        self.assertIn('id="CompendiumDiagramSans-', plot)
        self.assertIn('id="CompendiumDiagramSans-', circuit)
        made = sorted(p.name for p in Path(tmp.name).rglob("*.ttf"))
        self.assertEqual(
            made,
            [
                "diagram-sans-bold-italic.ttf",
                "diagram-sans-bold.ttf",
                "diagram-sans-italic.ttf",
                "diagram-sans-regular.ttf",
                "diagram-sans-semibold.ttf",
            ],
        )


if __name__ == "__main__":
    unittest.main()
