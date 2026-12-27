"""Authoring checks for teaching documents."""

import tempfile
import unittest
from pathlib import Path

from compendium import document, numeric

HEADER = """---
title: Areas
sources: [2030-03-11]
summary: Compare two shapes.
shortcuts: [Triangles]
---

## Triangles

"""
FIELDS = """places: 1
fields:
  - ["Rectangle", 15, "Multiply."]
  - ["Triangle", 7.5, "Halve it."]
"""
CHECK = (
    "```numeric Areas\n"
    + FIELDS
    + """```

<solution>
Half of 15 is 7.5.
</solution>
"""
)
REF = '```references\n{"source":1,"page":2,"aliases":["half the area"]}\n```\n'
FIGURE = """```activity Scale
<script>lab.draw(g => g.dot(0, 0));</script>
```
"""


class Teaching(unittest.TestCase):
    def test_check_markup_and_optional_assets(self):
        body = document.render_text(HEADER + CHECK.replace("Multiply.", "<b>Multiply.</b>"))
        self.assertIn('class="numeric panel"', body["BODY"])
        self.assertNotIn("<b>Multiply.", body["BODY"])
        self.assertIn("BigInt(", document.assemble(body))
        self.assertNotIn("const exact = text", document.assemble(document.render_text(HEADER)))
        self.assertIn('sandbox="allow-scripts"', document.render_text(HEADER + FIGURE)["BODY"])

    def test_bad_keys_are_diagnostics(self):
        for wrong in ["7.55", '"7.5"', ".inf", ".nan", "1e3", "!!float 7.5", "&x 7.5", "*x", "true"]:
            with self.subTest(wrong=wrong):
                self.assertIsNone(numeric.read_check(FIELDS.replace("7.5", wrong))[0])
        for extra in ["places: 1", "unit: cm", "---\nplaces: 1"]:
            with self.subTest(extra=extra):
                self.assertIsNone(numeric.read_check(FIELDS + extra)[0])

    def test_structure_and_references(self):
        result = document.render_text(HEADER + REF + CHECK)
        self.assertEqual(result["shortcuts"][0]["title"], "Triangles")
        self.assertEqual(result["references"][0]["source_name"], "2030-03-11")
        for bad in [
            HEADER + CHECK.split("<solution>")[0],
            HEADER + "Body\n\n" + REF,
            HEADER + REF.replace('"page":2', '"page":0'),
            HEADER + REF.replace('"source":1', '"source":2'),
            HEADER + "## Triangles",
            HEADER.replace("[Triangles]", "[[Triangles]]"),
            HEADER.replace("[Triangles]", "[Other]"),
            HEADER.replace("Compare two shapes.", "<i>Title</i>"),
        ]:
            with self.subTest(bad=bad), self.assertRaises(document.BuildError):
                document.render_text(bad)

    def test_interactions_only_in_teaching_documents(self):
        for block in (CHECK, REF, FIGURE):
            for role in ("material", "transcript"):
                with self.subTest(role=role, block=block), self.assertRaises(document.BuildError):
                    document.render_text(HEADER + block, role)
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / "Materials/Transcribed/Unit 1/Lesson.md"
            src.parent.mkdir(parents=True)
            src.write_text(HEADER + FIGURE, encoding="utf-8")
            with self.assertRaises(document.BuildError):
                document.build(src, None, document.role_at(src))
