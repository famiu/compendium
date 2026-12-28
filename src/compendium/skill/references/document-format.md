# Document format

Every document (transcript, text version, practice material, study guide, cheatsheet) is Markdown in this format, built into an HTML page by `compendium document`. The Markdown is the master: edit it and rebuild; never edit a page.

The page is one file that opens from disk with no network, with the maths, diagrams and fonts built in.

## Front matter

Start with YAML front matter between `---` lines. Every document needs `title`. Use `--require` to enforce the additional fields the skill specifies for that document type. Quote a value that contains `: `, starts with a special character, or contains `[ ]`.

```yaml
---
title: "Midterm mock exam: Reaction kinetics"
course: CHEM102
date: 2030-03-11
kind: Mock exam
sources: [2030-02-18, 2030-02-25, 2030-03-04]
time: 90 minutes
---
```

The header shows `kind` above the title and `course` beside `kind` unless the title contains the code. The title may contain inline math. The header skips `summary`, `shortcuts`, `lang` and keys starting with `_`. Other fields appear in source order with their keys as labels, except `date` (YYYY-MM-DD), which appears as a formatted date without a label. Lists longer than three items fold under their labels after the other fields.

A document in a language other than English names it as `lang`, its code in quotes, such as `lang: "es"`, which sets how its words are hyphenated. The words this format gives stay in English in any language: the front matter's keys, the names of tags and blocks, the attributes, and the labels the page gives problems, hints and solutions.

For a teaching document, optional `summary` gives one plain sentence for the Study list. For `shortcuts`, optionally list one to three distinct titles exactly as written, without numbering. Each must identify a single heading or problem. Use plain text without HTML or URLs. Otherwise the site chooses a paragraph and headings.

## Body

- The title is the page's only top-level heading: the body uses `##` and below. `##` headings are the page's sections; `###` headings are listed under them in the contents. A `##` heading written `## 2. Title` or `## B. Title` shows the number or letter as a section label.
- Text before the first `##` is the document's opening.
- Mathematics is KaTeX-compatible LaTeX. Inline maths is `$...$` with no space just inside the dollars; display maths is `$$` on its own line, the expression, then `$$` on its own line. No other delimiters. A literal dollar sign is `\$`.
- Consecutive display blocks read as one derivation: the run is centred as a whole and its lines share a left edge. Results to compare at the `=`, such as the currents of one circuit, go in one `aligned` block.
- Display maths holds mathematics and short labels. A remark on a formula of more than three words goes in the prose, not in `\text{}`.
- Tables are Markdown tables. A cell with a phrase or more of text wraps; a short cell stays on one line, so a table of many short columns is wide. Put the longer dimension down the rows, and split a table that needs more than about six columns.
- Inline maths wraps only after a relation or binary operator outside brackets. Display maths wider than the page is set in lines that share a left edge: formulas separated by `\quad` or `\qquad` take a line each, a lone arrow or word such as `\text{or}` between them opening the line of the formula after it; a formula still too wide wraps before a top-level relation, then before a top-level binary operator, its continuation lines indented. A left-hand side stays with its first relation. Nothing inside brackets, a fraction, a root or a row of `aligned` breaks: give each step of a derivation its own row or display block, and break a long row by hand.
- A code block names its language after the opening fence, as in `` ```cpp ``, and its code is highlighted when it is one of the languages courses commonly use. `text` is plain text, such as program output.
- A table, code block, display formula or diagram still wider than the text takes the free space to its right, then a table wraps every cell and maths shrinks slightly; only what remains too wide scrolls sideways.
- The symbols ★ (stressed in class), ⚠ (a disagreement or gap) and ✓ are highlighted wherever they appear in text.

## Tags and fenced blocks

A tag such as `<problem>` or `<hint>` holds Markdown with a special meaning. A fenced block (`` ``` ``) holds anything that is not Markdown: diagrams, activities, numeric checks, references and code.

```
<problem id="binary-search" title="Binary search" marks="5">

Explain why binary search has logarithmic time complexity.

<hint>
Consider how the search space changes.
</hint>

<solution>
Each comparison rules out half of what is left.
</solution>

</problem>
```

- A document is Markdown, not HTML or XML: it has the tags below and no others, and Markdown and maths keep their meaning inside them. A drawing goes in an `svg` block.
- An opening tag and its closing tag each stand on a line of their own, starting at the edge of what holds them, and every tag is closed. A short paragraph may share one line with its tags, as in `<hint>Try $n = 1$.</hint>`.
- An attribute is `name="value"`, always in quotes. A value may be in single quotes to hold double ones, and backslashes and `<` are ordinary characters in it.
- Tags in code and maths are left alone. Write `\<hint>` for a line of text that starts with a tag's name.

| Tag | May hold | Never inside |
|---|---|---|
| `exam` | `problem` and `set`, and prose such as instructions, no headings | another tag, a list or a quote |
| `set` | what its problems share, then two or more `problem` | any tag but `exam`, a list or a quote |
| `problem` | anything but `exam`, `set` and `problem`, no headings | any tag but `set` and `exam`, a list or a quote |
| `part` | anything a `problem` may but `part` | anything but a `problem` |
| `choices` | a list of choices | anything but a `problem` or `part` |
| `hint`, `solution`, `reveal` | callouts and figure groups | each other |
| callouts | `hint`, `solution` and `reveal`, no headings | each other |
| `figure` | diagrams and their captions only | a callout or another figure group |
| `ask` | one request, in one paragraph without links or images | another tag |

## Problems

In practice material, each question the user answers is a `problem`, under a `##` section (`## A. Array operations`, or `## Questions` when there is one group). The page numbers the problems 1, 2, 3, ... through the document. The contents list every problem, with a filter by priority and a box to jump to a number.

```
<problem id="insert-delete" title="Insert and delete: simulation" marks="10" priority="first">
<problem id="half-life" source="Problem sheet 3, Q4 (p. 12)" type="K2 Rate laws" untaught="true">
```

| Attribute | Value |
|---|---|
| `id` | required: a short name of letters, digits and hyphens that no other problem in the document has. The user's saved answer is kept under it, so it stays the same while the question does |
| `title` | a few words naming the problem. Leave it out of a short question, such as one with choices |
| `marks` | a number. Leave it out when every part has its own: the page adds them up |
| `time` | a time budget, as in `time="10 min"` |
| `priority` | `first` (do first), `if-time` (do if time allows) or `skip` (safe to skip) |
| `source` | where the problem comes from |
| `type` | the technique or topic; a leading ID such as `L14` is set in bold and shown in the contents |
| `untaught` | `true`: the problem needs something the class has not covered |

`title`, `source` and `type` may contain inline maths.

The statement comes first, then what it is answered in, then a `hint` when one helps, then the `solution`. Nothing follows the last solution in the problem. Each problem or part is answered in one way:

- **In writing:** on the site it has a box for the user's answer, before its first hint or solution. This needs nothing in the document.
- **Choices:** a `choices` list.
- **Numbers:** a `numeric` block.

### Choices

```
<problem id="visited-third" marks="1">

In a breadth-first search from A, neighbours in alphabetical order, which vertex is visited third?

<choices>
- [ ] B
  <why>B is the first neighbour of A, so it comes second.</why>
- [x] C
- [ ] D
  <why>D joins the queue when B is visited, behind C.</why>
</choices>

<solution>
A adds B and C to the queue. B adds D behind C, so C comes third.
</solution>

</problem>
```

- Mark the one right choice `[x]` and every other `[ ]`. Give two to eight.
- The page letters the choices and shuffles them, so nothing refers to a choice by its letter or place. Add `shuffle="false"` when their order means something, such as increasing numbers or a last "None of these".
- `why` says in a sentence or two why the choice it is in is right or wrong, such as the mistake that leads a student to a wrong one. It is optional, and shows once the user has checked their answer. The full reasoning always goes in the `solution`.
- Write the choices alike in length and detail, so the right one does not stand out. "Questions" in `SKILL.md` applies too.

### Parts

Steps of one problem, asked under one number, are `part` tags:

```
<problem id="bfs-code" title="Writing the search">

Consider this incomplete function.

<part id="missing-step" marks="2">

Complete the missing step.

<solution>
Mark each neighbour as it joins the queue.
</solution>

</part>

<part id="running-time" marks="2">

State its running time.

<solution>
$O(V+E)$
</solution>

</part>

</problem>
```

- The page letters them a, b, c. Each has an `id`, which no other part of the problem has, may have `marks`, and has its own answer, hints and solution.
- What the parts share comes before the first. A problem with parts has no answer or solution outside them.

### Sets

Separate questions about the same passage, figure or data are problems in a `set`:

```
<set title="Breadth-first search">

Start at A in this graph and visit neighbours in alphabetical order.

<problem id="visited-third" marks="1">
...
</problem>

<problem id="visited-last" marks="1">
...
</problem>

</set>
```

- What they share comes first, then two or more problems and nothing after them. The page heads it "Problems 1–2", so the text need not say which problems it is for. `title` is optional.
- Use a `set` when each question stands alone given what is shared, and parts when they are steps of one problem. For a paper being copied, follow its own numbering.

### Exams

An `exam` is what the user can take against the clock. The page keeps its problems hidden until they start it or open them as practice without the clock, and marks everything when they submit it.

```
## Paper

<exam id="midterm" time="60">

Answer all the questions.

<problem id="half-life" marks="1">
...
</problem>

<problem id="rate-law" marks="4">
...
</problem>

</exam>
```

- `id` is required, and no problem or other exam in the document has it. `time` is required: whole minutes, only for answering, as photos of written work can be added after it. `title` is optional; without it the section's heading names the exam.
- It goes in one `##` section. Problems outside it are ordinary, and a document may have several exams.
- Every problem has `marks`, on itself or on each of its parts, in whole or half marks. Choices and numbers get all their marks or none.
- Give each problem a solution: it is what the user sees after submitting, and what written answers are marked against. Put nothing in the exam or before it that gives an answer away.

## Hints, solutions and reveals

These are closed until the user opens them. They go in problems and anywhere else in a document.

- `hint` and `solution` take no title.
- `reveal` is for anything else to show on demand. Its title, required, says what it holds:

```
<reveal title="Connections">
- $R_1$, 4 Ω: from A to B.
</reveal>
```

## Requests to press

```
Then solve five problems on it without looking at the notes.

<ask>Make me 5 practice problems on finding the order of a reaction from initial rates.</ask>
```

- `ask` holds something for the user to ask their agent, in the words they would type. On the site it is a button that opens Ask with the request written in, with the document attached, for them to send.
- Use it where asking the agent is itself a step for the reader, as in a study plan, and not to offer more material at the end of a guide.
- An exported or printed page leaves it out, so the text around it says what to do and reads whole without it.

## Callouts

```
<formula title="Second shifting">
$$
\mathcal{L}\{f(t)\,u_a(t)\}=e^{-as}\,\mathcal{L}\{f(t+a)\}
$$
</formula>
```

A callout may have a `title`.

| Kind | Use |
|---|---|
| `formula` | a formula or set of formulas to know |
| `key` | what the teacher stressed or the notes boxed, starred or underlined |
| `note` | an aside, such as where a solution departs from the class notes |
| `tip` | advice on method or exam technique |
| `warning` | a trap, a disagreement between sources, or material that was not taught |
| `added` | in a transcript, content the user's request added to the notes; the title, required, says how it was made and from what: `Copied from <source>`, `Adapted from <source>`, `Worked by the agent`, `Worked by the agent from <sources>` or `Checked by the agent against <source>` (`lecture.md`, "Requests") |

## Review marks

In a transcript, a review mark flags a spot to check against the scan, the notes as they were handed in. It has one of these forms, always with the scan's page:

| Mark | Meaning |
|---|---|
| `[? p3]`, `[? p3: note]` | an unsure reading, right after it; the note says what it refers to or what else it could be |
| `[illegible p3]`, `[illegible p3: note]` | an unreadable part |
| `[fixed p3: note]` | a slip that was fixed; the note says what the scan has |
| `[completed p3: note]` | something unfinished or unreadable that was completed; the note says what was added, and where it came from when that is not the notes themselves |

A mark never goes inside maths or a code span:

- after display maths, on its own line, saying what it refers to: `[? p3: exponent in the second line]`;
- after a code span, straight after the closing backtick;
- in a code block, in a comment in the code's language: `x = n + 1;  // [? p3]`;
- in a diagram, in a label.

## Diagrams

Draw every diagram inside the file as a fenced block that the build turns into a picture. Choose the block by what the diagram is:

- **`schemdraw`:** circuits, logic gates, timing diagrams, K-maps. Python using [schemdraw](https://schemdraw.readthedocs.io), with `schemdraw`, `elm` and `logic` already imported, creating one `schemdraw.Drawing(show=False)`.
- **`plot`:** graphs of a function or of data, qualitative graphs (axes without a scale, a curve through labelled points), and figures on a coordinate plane, such as points, vectors, circles, regions and the roots of a complex number on the Argand plane. Python using matplotlib, with `plt` and `np` already imported, drawing one figure created with `fig, ax = plt.subplots(...)`.
  - Compute positions from the mathematics, such as `r * np.cos(theta)`, never by eye.
  - For a coordinate plane, draw the axes through the origin instead of a box: `ax.spines[["top", "right"]].set_visible(False)` and `ax.spines[["left", "bottom"]].set_position("zero")`.
  - Curves take black, then the palette colours below, in order.
- **`dot`:** trees, linked lists, arrays, stacks, queues and other node-and-pointer structures, graphs, flowcharts, classification trees and state diagrams. Graphviz.
  - For a tree, use `ordering=out` and an invisible node for a missing child, so children keep their order and sides.
  - Draw an array, stack, queue or linked list node as a node with `shape=plain` and an HTML-like `<table>` label: one cell per slot, with its index and any pointer such as `top` in cells beside it, or one per field of a linked list node, whose links start at the `port` of their cell. `sides=` draws a cell with open edges, such as a stack's open top.
- **`svg`:** only for a diagram none of the blocks above can show, such as a sketch of physical apparatus. One `<svg>` drawing, without `<style>` or `<foreignObject>`.
  - Give it a `viewBox` sized in pixels as it should appear, at most 700 wide.
  - The first child is a `<desc>` that says what the drawing shows: its parts, every label, and how they relate. An agent reading the file understands the drawing from the `<desc>`, not from the shapes.
  - Give every shape an explicit `fill` (`none` for outlines only).

For every diagram:

- A title after the block's name, as in `` ```dot Insertion into a binary search tree ``, heads the diagram and sets it on a panel. The title may contain inline maths.
- Keep every label, value, direction and polarity, and any order that carries meaning, such as a tree's children. Leave a visible gap around the whole label. On a slope, anchor the label to the line and offset it perpendicular to the line in points (`annotate` with `textcoords="offset points"`). Check the nearest corner of long labels.
- The build warns when a label in a `plot` or `schemdraw` diagram overlaps a line, marker, outline or another label. Plots also warn about tight spacing. Move the label, or in a `plot`, add `gid="overlap-ok"` to it if the overlap is intended.
- Leave text fonts to the build, which draws every label in the page's own fonts.
- Draw on the default background, in black for structure and text: axes, outlines, connections, labels. Use colour only to tell apart what the diagram compares or highlights, such as an original and a transformed region, different curves, or a highlighted path, and keep it consistent within a document.
- The only colours are black, white and this palette, which the page maps to its light or dark theme: blue `#2563eb`, red `#dc2626`, green `#16a34a`, orange `#ea580c`, purple `#9333ea`. Shade a region with its colour at `fill-opacity` around 0.15, outlined in the same colour.
- A diagram is shown at its natural size, shrinks to fit a narrow page down to 40% of it, and scrolls sideways beyond that. Size it so its labels read well at natural size.
- A caption is the paragraph straight after the diagram, starting `Caption:`, as in `Caption: The loop arrows are drawn clockwise [? p2].` Say there what the drawing alone does not, such as which parts are uncertain. A `Caption:` paragraph anywhere else stops the build.
- A circuit in a transcript carries only the dots and labels the source drew. Elsewhere, a dot marks a junction of three or more wires, and labels mark only the terminals and points the text refers to.
- For a circuit, also list each component, its value and the two points it connects. Name a point by its label on the drawing, or else by its position or the elements that meet there, such as "the junction of $R_1$, $R_2$ and $R_3$" or "the bottom wire". Later work reasons from that list, not from the drawing. The list goes in a `reveal` titled `Connections`, straight after the diagram and its caption, or in a problem, after the statement and before its hint and solution.

### Figure groups

Diagrams to compare, such as a structure before and after an operation, go side by side in a `figure`, a figure group:

````
<figure title="Rotating right at $x$">

```dot
digraph { x -> y; x -> c; y -> a; y -> b }
```

Caption: Before.

```dot
digraph { y -> a; y -> x; x -> b; x -> c }
```

Caption: After.

</figure>

Caption: The in-order sequence $a, y, b, x, c$ is unchanged.
````

The `title` is optional. A group holds two or more diagrams, each with an optional caption, and nothing else. They sit side by side where the page is wide enough and one above the other where it is not. A caption after the closing tag describes the whole group.

## Activities

In a problem set, study guide or other study material, an `activity` block holds a small interactive figure. A slider can redraw a graph, for example, or a button can step through an algorithm. Transcripts and text versions of materials have none.

```activity Scaling a square
<label for="side">Side <output id="out">2</output></label>
<input id="side" type="range" min="1" max="5" value="2">
<p>Area: <output id="area">4</output></p>
<script>
  const side = document.getElementById('side');
  side.addEventListener('input', () => {
    document.getElementById('out').value = side.value;
    document.getElementById('area').value = side.value ** 2;
  });
</script>
```

- The title after `activity` is required. The block is HTML: elements, `<style>` and `<script>`, with no Markdown or maths.
- It runs as its own page in a sandboxed frame, with no network and no access to the document: everything it uses is in the block, and an image is inline SVG or a `data:` URL.
- Use native controls (`<button>`, `<input>`, `<select>`), which the frame styles to match the page, with a `<label>` for each. A toggle button carries `aria-pressed`.
- Colour it with the page's variables, which follow the light and dark theme: `var(--ink)`, `var(--ink-2)` and `var(--ink-3)` for text and lines, `var(--rule)` for faint lines, and `var(--d-blue)`, `var(--d-red)`, `var(--d-green)`, `var(--d-orange)` and `var(--d-purple)` as in diagrams. They work wherever a colour goes in CSS or SVG, as in `fill="var(--d-blue)"`; a `<canvas>` cannot use them, so draw with SVG.
- Draw in an SVG with a `viewBox` cropped to the drawing and no fixed width: it scales down to a phone's width. Space tick labels and keep every label clear of lines, points and other labels at that size; a label something moves behind takes a halo, `paint-order: stroke; stroke: var(--sheet); stroke-width: 3px`.
- The frame takes the height of its content.
- The text around it states what the activity shows, so the document reads in full without it. A caption may follow it, as after a diagram.

### Drawing with lab

For a relationship that changes with one or two values, use the frame’s optional `lab` helper. Give the reader a question first. For example, will doubling the side double the area? A side of 2 cm gives 4 cm². At 4 cm the area is 16 cm² because both dimensions double.

```activity Side and area
<script>
const side = lab.slider("Side", 1, 8, 2, 1, "cm");
lab.draw(g => {
  const a = side.value;
  g.path([[0,0], [a,0], [a,a], [0,a], [0,0]], "accent");
  g.drag(a, a, (x, y) => side.set(x));
  g.read("Area", a * a, "cm²");
  g.note("Each row has " + a + " squares and there are " + a + " rows.");
});
</script>
```

The drawing spans −10 to 10 horizontally and −6 to 6 vertically, with equal scales and positive y up. Keep labels apart at phone width. Set up controls before calling `lab.draw(g => { … })` once. The callback redraws the whole figure each time a value changes.

- `lab.slider(label, min, max, initial, step, unit)` returns a control with numeric `.value`. Step defaults to 1 and unit to empty. Call `.set(number)` from a drag or button, never while drawing.
- `lab.choice(label, ["First", "Second"])` returns a control whose `.value` is the selected index, starting at 0. `lab.button(label, action)` runs a function on click. Reset restores the sliders and choices.
- `g.line(x1,y1,x2,y2)`, `g.arrow(x1,y1,x2,y2)`, `g.path([[x,y], …])`, `g.dot(x,y)` and `g.text(x,y,string)` take an optional final colour name, one of `ink` (default), `accent`, `muted`, `rule` or `blue`. A nonfinite point breaks a path.
- `g.drag(x,y,(x,y) => …)` adds a handle. Give the same quantity a slider for keyboard use. Describe the result in words and numbers using `g.read(label, value, unit)` (unit optional) and one `g.note(string)`. The drawing itself is hidden from screen readers.

## Numeric checks

In practice material, use a titled `numeric` block for quantities with one numeric answer each, in a problem or outside one. The question is the Markdown above it. Put the first decision first. Follow the block immediately with a `solution` that works on paper.

A triangle has base 5 cm and perpendicular height 3 cm. Find the enclosing rectangle’s area, then the triangle’s.

```numeric Area of a triangle
places: 1
fields:
  - ["Rectangle (cm²)", 15, "Multiply the base by the perpendicular height."]
  - ["Triangle (cm²)", 7.5, "What fraction of the rectangle does the diagonal cut off?"]
```

<solution>
The rectangle covers $5 × 3 = 15$ cm². The triangle covers half, $15/2 = 7.5$ cm².
</solution>

Use 1–6 rows of [plain label, unquoted decimal number, plain clue]. Put units in the label. Omit `places` for exact integers. For decimals set it to 1–4 and round each key to that precision. Answers within half a unit in the last place count. The reader sees the clue for the first incorrect value. Use a worked solution alone for symbolic answers or several valid methods. Keep the YAML under 16 KiB, without tags, aliases or anchors.

## Section sources

In teaching documents put a `references` block directly after the relevant heading, or the opening tag of a problem. Each line is one JSON object. Number the front matter’s `sources` from 1. Use course files, class dates or the topics of notes. Give the printed page or the page of the notes, starting at 1, and the exact source heading when known.

```references
{"source":1,"page":3,"relation":"example","aliases":["area by halving"]}
```

Only `source` is required. Optional keys are `page`, `heading`, `relation` (`definition`, `example`, `contrast` or `extension`) and `aliases` (other names a reader might search for). Check the source itself before citing it. Keep the explanation complete in the exported file.

## Build

```
compendium document <doc>.md [<html path>] [--require KEY,...] [--marks] [--check <scratch dir>]
```

- Without `<html path>` the build checks and renders the file and writes no page.
- The build first checks the file against this format. A format problem, a formula KaTeX cannot render or a failing diagram stops it with a line number; fix the Markdown and rebuild.
- `--marks`: the document is a transcript. Review marks are checked and shown.
- `--check` writes a PNG of every diagram (`diagramNN_<kind>.png`, numbered in document order) and lists the `svg` blocks and the labels marked `overlap-ok`. Look at each PNG to confirm the diagram is right and no label overlaps anything, and for each `svg` block listed, confirm that no other block can show it. It needs the Cairo library.
