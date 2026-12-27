"""Questions in documents: choices, the parts of a problem and sets of problems."""

import re
import unittest

from compendium import context, document

HEAD = "---\ntitle: T\n---\n\n## Questions\n\n"  # its text starts on line 7
CHOICES = "<choices>\n- [ ] $n$\n  <why>That is one term.</why>\n- [x] $2n$\n- [ ] $n^2$\n- [ ] $n+2$\n</choices>\n"


def ask(id_, text=CHOICES, tag="problem", more=""):
    return f'<{tag} id="{id_}"{more}>\n\n{text}\n</{tag}>\n'


class Questions(unittest.TestCase):
    def render(self, text):
        return document.render_text(HEAD + text)

    def order(self, body):
        return [m for m in re.findall(r'<li class="mcq-choice"[^>]*>.*?data-tex="([^"]*)"', body, re.S)]

    def test_choices_are_shuffled_the_same_way_every_time(self):
        orders = set()
        for n in range(12):
            body = self.render(ask(f"q{n}"))["BODY"]
            self.assertEqual(self.order(body), self.order(self.render(ask(f"q{n}"))["BODY"]))
            self.assertEqual(sorted(self.order(body)), sorted(["n", "2n", "n^2", "n+2"]))
            right = int(re.search(r'data-right="(\d+)"', body)[1])
            self.assertEqual(self.order(body)[right], "2n")
            orders.add(tuple(self.order(body)))
        self.assertGreater(len(orders), 4)

    def test_choices_keep_their_order_when_it_means_something(self):
        body = self.render(ask("q", CHOICES.replace("<choices>", '<choices shuffle="false">')))["BODY"]
        self.assertEqual(self.order(body), ["n", "2n", "n^2", "n+2"])

    def test_a_choice_is_answered_there_and_not_in_writing(self):
        content = self.render(ask("q"))
        self.assertNotIn("answer-place", content["BODY"])
        self.assertIn("That is one term.", content["BODY"])
        self.assertIn(".mcq-choice", document.assemble(content))
        self.assertNotIn(".mcq-choice", document.assemble(self.render(ask("q", "Why?\n"))))

    def test_untitled_problems_have_numbers_in_the_contents_even_without_a_plain_prompt(self):
        toc = self.render(ask("first", "Which of A & B?\n\n" + CHOICES) + "\n" + ask("second"))["TOC"]
        self.assertIn('<span class="rn">1</span><span class="rt">Which of A &amp; B?</span>', toc)
        self.assertIn('<span class="rn">2</span><span class="rt">Problem</span>', toc)

    def test_parts_are_lettered_answered_apart_and_add_up(self):
        body = self.render(
            ask(
                "q",
                "Shared.\n\n"
                + ask("a", "One?\n", "part", ' marks="2"')
                + "\n"
                + ask("b", CHOICES, "part", ' marks="1.5"'),
            )
        )["BODY"]
        self.assertEqual(re.findall(r'class="part-letter"[^>]*>(\w)', body), ["a", "b"])
        self.assertIn("3.5 marks", body)
        self.assertEqual(body.count('class="answer-place"'), 1)

    def test_a_set_says_which_problems_share_it(self):
        body = self.render(
            ask("a") + '\n<set title="A graph">\n\nLook.\n\n' + ask("b") + "\n" + ask("c") + "\n</set>\n"
        )["BODY"]
        self.assertIn("Problems 2–3", body)
        self.assertRegex(body, r"(?s)Problems 2–3.*A graph.*Look\..*id=\"p2\".*id=\"p3\"")

    def test_mistakes_are_reported_where_they_are(self):
        part = ask("a", "One?\n", "part")
        for text, line, said in (
            (ask("q", CHOICES.replace("[x]", "[ ]")), 9, "one choice is the right one"),
            (ask("q", CHOICES.replace("[ ] $n^2$", "[x] $n^2$")), 9, "one choice is the right one"),
            (ask("q", "<choices>\n- [x] One\n</choices>\n"), 9, "2 to 26 choices"),
            (ask("q", CHOICES.replace("[ ] $n+2$", "$n+2$")), 14, "a choice starts with '[x]'"),
            (ask("q", CHOICES + "\n" + CHOICES), 17, "answered in one way"),
            (CHOICES, 7, "<choices> goes in a <problem> or a <part>"),
            (part, 7, "a <part> goes in a <problem>"),
            (ask("q", part), 9, "two parts or more"),
            (ask("q", part + "\n" + part), 15, "another part of this problem has the id 'a'"),
            (
                ask("q", part + "\n" + part.replace('"a"', '"b"') + "\n" + CHOICES),
                21,
                "a problem with parts is answered in them",
            ),
            ("<set>\n\nLook.\n\n" + ask("q") + "\n</set>\n", 7, "two problems or more"),
            ("<set>\n\n" + ask("q") + "\nLook.\n\n" + ask("r") + "\n</set>\n", 21, "goes before the first of them"),
        ):
            with self.subTest(text=text), self.assertRaises(document.BuildError) as caught:
                self.render(text)
            self.assertTrue(
                any(p.startswith(f"{line}: ") and said in p for p in caught.exception.problems),
                (text, line, caught.exception.problems),
            )

    def test_an_agent_asked_about_a_problem_in_a_set_gets_what_it_shares(self):
        lines = ("<set>\n\nLook here.\n\n" + ask("a", "One?\n") + "\n" + ask("b", "Two?\n") + "\n</set>\n").split("\n")
        parts = context.parts("\n".join(["## Questions", "", *lines]), 3)
        second = next(p for p in parts if "Problem 2" in str(p))
        self.assertTrue(second.shared)


if __name__ == "__main__":
    unittest.main()
