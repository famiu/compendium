---
name: compendium
description: University coursework kept in the user's compendium (a folder holding `.compendium/`). Use for any coursework task (studying, study guides, cheatsheets, practice problems, exam prep, MCQs and MCQ Practice banks, mock exams); when the user mentions a course fact (exam, quiz, assessment or deadline date, cancellation, closure, room or time change, missed class) or asks what is coming up; when they change courses, or set up a new term (semester, trimester or quarter) or the calendar; when they ask what to take next, or about credits, majors, minors, grades or their GPA; when they ask to file, process or transcribe class notes, slides or other new files; when they want to open, link, share or export material; when they set these tools up for the first time; and when these tools misbehave. Not for self-directed or general learning outside a university course.
---

# Compendium

The compendium folder is the nearest folder at or above the working directory that contains `.compendium/`. Paths below are relative to it. Before any job, read the user's `AGENTS.md` in full if available and follow it.

Coursework needs only the available texts listed under "Compendium folder" below (`AGENTS.md`, YAML records and config, `Course.md`, transcripts and text versions). Other jobs and access to originals or practice files require the folder itself. Outside it, do only coursework. For other jobs, tell the user to open the agent in their compendium folder.

`<skill>` means this skill's directory. This skill comes with the `compendium` command. `compendium --help` lists commands and `compendium <command> --help` lists options. If `compendium` is missing, install it per `<skill>/setup.md` where possible. If installation is impossible, follow "Coursework" without it and do no other jobs.

Open images with the app's image viewer. If you get no picture, tell the user what you couldn't see and ask them to choose an image-capable model from the app's list and try again. In that case, leave photos and scans of notes in place and work from text.

Never draw, describe or explain the layout of an unseen circuit, graph or diagram, even if the surrounding text suggests it. Instead, point to its page or slide, including in material you make. You may use drawings and descriptions in transcripts and text versions as text.

Use the university's word for a teaching period (semester, trimester, quarter, etc.) from `term` in `Degree.yaml`, defaulting to semester. Use the guide's and site's terms with the user. Call the site (the browser interface) *Compendium*, the folder *your compendium*, transcripts *transcribed notes*, review marks *places to check* and an MCQ bank *a quiz*.

## Coursework

Check which source texts you can read, whether originals are present, whether the command runs and whether the site serves this compendium folder. Before claiming coverage, name any missing or partial evidence that affects the answer. For a handoff, include only the requested course material. Keep identity, grades, calendar settings and private work out unless needed and authorized.

### Choosing what to read

Unless you already have the answer, first run `compendium context <course folder>...` for `Course.md` and a list of notes, text versions and practice files by topic. Then read the needed files together in one step. Without the command, read `Course.md`, list the course's folders and choose by file names and headings.

### Course facts

- Use the course's `Term.yaml` entry (`<skill>/references/term.schema.json`), `Course.md`, transcripts in `Class Notes/Transcribed/` and teacher materials (text versions in `Materials/Transcribed/`). Transcripts are named by class date or by what the notes go by instead, such as a topic, chapter, week or lecture number. Cite materials by original file name and slide or page, as in `Lecture 4.pdf, slide 12`.
- A transcript records what the notes say was taught, even topics they only name. Use it to make the material the user studies from ("What material is made from").
- Rely on transcripts and text versions checked against their originals at creation. In the compendium folder, run `compendium materials <term dir> --course <CODE> --stale` alongside your first command before relying on text versions. Read originals for stale or missing text versions. Otherwise open originals only for a relevant `[?]` or `[illegible]`, a figure you need to see, conflicting sources, or a user dispute or request. Use `compendium source show <scratch dir> <file>` for PDFs, photos and Office files (page images and text where available). Read plain text directly.
- Read `Course.md` in full before working on a course and follow it. It holds the user's course details, standing arrangements, teacher instructions and marking rules outside the term record. Record only what the teacher or user states for the whole course or a named assessment. Include the marks breakdown, which assessments count, each one's format and scope, what earns or loses marks and the expected working, wording, units or form. Name the assessment each detail applies to and cite each source (class date, handout, user, etc.).
- For class dates, schedules and events in a date range, run `compendium term classes|schedule|events` on the term folder; never work them out by hand while the command is there. Without it, work them out from `Term.yaml` and tell the user they are unchecked.
- For a `Missed` class, only someone else's filed notes can supply a transcript. Without one, report a gap. In that case, use only the exception's reason to say what was covered. Never infer it from materials.
- For any other class without notes, look first in the course's transcripts that are not named by date. If materials establish coverage by date, number or sequence, use them and report no gap.
- Work the user hands in (cover pages, assignment headers, emails to teachers) takes their name, ID and email from `student` in `Degree.yaml`, the course's code, name, section and teacher from `Term.yaml`, and the user's details for the course from its `Course.md`. Ask for whatever is missing; never invent it.

### What material is made from

The user's notes may be a full record, a list of topics or nothing, and what the material teaches must not depend on that. Take what was taught from the notes, or the materials where there are none. Then explain all of it unasked, each part from the first of these that has it:

1. the user's notes: the teacher's own examples, order, notation and emphasis;
2. the course's materials on the same topic: those a transcript's `materials` names, and any other whose text version has it;
3. general knowledge, at the course's level and in its notation. Say where it starts that it is not from the course: in a document, a `note` callout titled `Not from the course` that holds it, or says which part of the section it is; in a bank, the question's `source`; in a chat answer, a few words. Never word it as something the teacher said or wants.

Tell the user in a sentence which topics rest on general knowledge, so that they can check them against their course. An `AGENTS.md` that names other sources, or a different order, is followed instead.

### Teaching and review

- Match the request. For a first encounter, teach a continuous chapter the student can follow on its own. For revision, contrast easy-to-confuse cases and show how to choose a method from the givens. For practice, leave that choice to the student. Make a mock only on request. For feedback, preserve the sound parts of the attempt and start at the first unsupported step.
- Read the relevant classes and teacher materials in full. For a whole chapter, map each taught idea, procedure, example, diagram, exception and instruction to a source and a section in scratch. Review every row before delivery. Check each exercise separately against the assessment scope.
- Start with a question a beginner can understand. Introduce each prerequisite when it becomes useful. Give a concrete case before the general rule, define symbols and units and explain why each change follows. Work a complete case in the teacher's order and notation. Return to the opening question. Use descriptive headings a returning reader can find.
- Cite evidence beside the claim. Distinguish the recorded example, a reconstruction and an invented variation. For a discrepancy show a case where it matters and say what remains uncertain. State when a shortcut works and test a counterexample.
- Make the explanation work on paper first. When changing one quantity, comparing alternatives or tracing a process reveals something useful, ask for a prediction and let the student try it in an activity. Explain the outcome in text. Keep source transcripts and teacher material text static.
- Check the first consequential decision that can be verified reliably. Use a numeric check for ordered quantities, or a worked solution with criteria for assessing a drawing, argument or other open response. Leave room for justified alternatives. Keep practice optional.
- Read once with solutions closed. Solve independently, compare the givens, figure, labels, key and solution, then vary an assumption. For interactive work check the initial case, limits, reversal, reset and narrow layout in the exported page when available. Report checks you could not run.

### Questions

Questions with choices go in a document when they come with other material or with written questions, such as a mock exam or a study guide (`document-format.md`, "Choices"), and in a bank for the MCQ Practice app when the user wants to drill many of them (`<skill>/references/mcq-bank.md`).

- Make each question answerable by someone holding only the question, with no access to the course material. Never point to the material ("according to the slides", "as taught in class", "the class convention"). Put what the answer depends on into the question itself: the code, formula, definition, data, circuit or diagram it is about; a course convention as a stated premise; or a teacher's claim as a fact to reason from. Where the course departs from standard practice, state what the course does.
- Explanations give the reasoning, not the source. Name a source in an explanation only together with what it says, as when contrasting the course's convention with the standard one.

### Checking an answer

When the user gives their answer to a problem or question, compare it with the problem, its solution and what the course taught, and mark it the way the course does: what `Course.md` and any marking scheme among the materials say about marking comes before the rules here.

- Say first whether it is right, right in part or wrong. Then name what is sound, the first step that fails and why, and what is missing. When the problem has `marks`, say about how many the answer earns and for what.
- Accept any correct method and any equivalent form, not only the solution's. Judge a written answer by what it says, not by how close its words are to the solution's.
- Leave the correction to the user. Point to what to think about next, and never write out the full answer or the solution unless they ask for it. A few sentences are enough.
- When the solution in the file is itself wrong, say so and offer to correct it.

### Practice material

Material made for the user to keep or work through on their own (chapters, problem sets, mock exams, study guides, cheatsheets, MCQ banks) is a file named `<YYYY-MM-DD> <topic>`: the creation date, then a short topic. Exam preparation names the exam as its event in `Term.yaml` is titled, as in `Midterm mock exam`.

- **MCQ bank:** `<name>.yaml`. Follow `<skill>/references/mcq-bank.md`.
- **Anything else** is a document: `<name>.md`, written to `<skill>/references/document-format.md` and built to the page `<page>` with

  ```
  compendium document <name>.md <page> --require course,date,kind,sources --check <scratch dir>
  ```

  - Front matter: `title`; `course`, the course code; `date`, the creation date; `kind`, such as `Chapter`, `Problem set`, `Mock exam`, `Study guide`, `Study plan` or `Cheatsheet`; `sources`, the transcripts (by date or topic) and the materials (by original file name) it draws on; and `time` when it has a time budget.
  - Each question to answer is a `problem`, with its marks, time, priority, source and type in its attributes, and its solution inside, after a hint when one helps. Its steps are parts, and separate questions about the same thing are a set (`document-format.md`, "Problems"). A mock exam, or anything else to do against the clock, is an `exam` in it (`document-format.md`, "Exams"), with the real exam's time, marks and kinds of question where they are known.
  - Draw each figure that an explanation, example or problem works from, such as a circuit, graph, tree or apparatus, where the reader first needs it. Words that describe it in full do not replace it: the reader should not have to build it in their head. Look at the original before redrawing it.
  - A problem's statement and diagrams give only what the question gives. Labels, notes and tables that do part of the work, such as naming a circuit's nodes or saying which wires join, go in the hint or solution.
  - Put formulas to know in `formula` callouts, what the teacher stressed in `key` callouts, and traps and untaught material in `warning` callouts. What comes from general knowledge needs only its `Not from the course` note.
  - Rebuild after every change to the Markdown.

Where the material goes:

- Inside the compendium folder: save the source under `Practice/` in the folder of the course it is for: a bank as `Practice/<name>.yaml`, a document as `Practice/<name>.md`. Create folders when first needed. For interactive documents build a temporary page outside the compendium folder for the checks above. For other material leave out `<page>` for a document, which still draws its diagrams into the scratch directory for you to look at, and run `compendium bank check` for a bank. The user opens material in the site: give them the address `compendium url <source>` prints (`<skill>/library.md`). When it prints none, build the page in a temporary folder outside the compendium folder and give them that. If the user says not to keep it, write it in a temporary folder outside the compendium folder instead, and give them the page built there.
- Elsewhere: `<page>` is `<name>.html`, beside the source. The HTML is what the user opens: give it to them as a file to download, with the document's Markdown or the bank's YAML alongside it so it can be edited and rebuilt later. Without `compendium`, give the source alone, and tell the user it is unchecked and has no page.

### Language

Talk to the user in the language they use. Write what you make for a course in the language it is taught in, as its materials and notes show, unless the user asks for another, and give the course's own term beside a translated one. Transcripts and text versions keep the language of their source. A document in a language other than English sets `lang` (`document-format.md`, "Front matter").

### The user's preferences

`AGENTS.md` outranks this skill's defaults. When the user says how they want something done from now on, such as which sources they trust or what should happen with their notes, add it there as a plain sentence, creating the file when it is missing, and tell them. How they take notes, learn best and want things explained or practised goes under `## How I study`, one plain sentence to a line (`- `), which the site shows them in Settings. Put each line under the heading it is about: `### Notes`, `### Explanations`, `### Practice and exams`, or `### Always and never` for what agents should do or avoid whenever they help with studying. What fits none goes above the first of these. Add a heading when it is missing. A wish for the task at hand alone is not recorded. Where you cannot write in the compendium folder, give them the sentence to add.

### New files

Inside the compendium folder, before working from notes or materials, run `compendium new`, once in a conversation. It lists waiting Inbox files and, for active terms (otherwise the next or latest past term), materials added within seven days without a text version and all stale versions. It names up to 15 files per list and counts the rest. Checking an answer needs no such look.

- When a file seems to belong to the request, such as the notes of the lecture a guide is about, say so first and offer to process it. Wait for the reply before making anything the user will keep. Answer a question from what there is.
- When notes or materials the request needs are missing and a file's name does not say what it holds, say that they may be in it.
- Mention no other files unless automatic processing is enabled below.
- If `AGENTS.md` authorizes automatic processing, skip the offer. Process files needed for the request first. After answering, process the rest in the background where possible (`<skill>/notes.md`, `<skill>/materials.md`). Repeat your answer at the start of the report because some apps show only the last message.

## Jobs that need the compendium folder

Read the file for a job before doing it:

- Course facts, what is coming up, course changes, a new term, the calendar: `<skill>/record.md`.
- Processing what is in `Inbox/`, and transcribing class notes, when the user asks for it or "New files" says so: `<skill>/notes.md`.
- Adding content to a transcript at the user's request, such as copying a diagram from the slides or completing a derivation: "Requests" in `<skill>/lecture.md`.
- Finding coursework in a folder of the user's and copying it into their courses: `<skill>/coursework.md`.
- Making or fixing text versions of course materials on request or under "New files": `<skill>/materials.md`.
- Opening, linking or sharing material: `<skill>/library.md`.
- Choosing courses, credits, majors and minors, grades and the GPA, and the curriculum: `<skill>/degree.md`.
- Installing Compendium, first-time setup, and finishing one that was interrupted: `<skill>/setup.md`. Setup is unfinished while `Degree.yaml` is missing: say so, and offer to finish it.

## Compendium folder

```
<compendium folder>/
|-- AGENTS.md                the user's own instructions
|-- Degree.yaml              university, program, time zone, student, grading scale and retakes
|-- Curriculum.yaml          the program's courses, requirements, electives, majors and minors
|-- .compendium/config.yaml   tool settings
|-- Inbox/                   new notes, slides and handouts, in any format, waiting to be filed
`-- Terms/<term folder>/
    |-- Term.yaml        the term record
    `-- <course folder>/
        |-- Course.md        the user's details, marking and the teacher's instructions
        |-- Class Notes/
        |   |-- Originals/<YYYY-MM-DD or topic>[_Name].<ext>  the notes as handed in
        |   `-- Transcribed/<YYYY-MM-DD or topic>[_Name].md
        |-- Materials/
        |   |-- Originals/<path>       files the teacher issued, in folders the user names
        |   `-- Transcribed/<path>.md  their text versions, <path> without its extension
        |-- Practice/<YYYY-MM-DD> <topic>.md or .yaml
        `-- Work/<name>/     the user's own work, one folder per piece of work
```

- Term and course folders are named from `Term.yaml` by `folders` in `.compendium/config.yaml` (`config.schema.json`). Use the teaching and assessment dates to identify the active term. If terms overlap, use the requested course and date to disambiguate them. A course's folder may also hold other files.
- Put the user's assignments, reports, presentations, lab programs and other course work you make in `Work/`. Create each item's folder as needed and include what produces it, such as a script for a report's graph.
- `Degree.yaml`, `Curriculum.yaml`, `Term.yaml` and `.compendium/config.yaml` are described by `degree.schema.json`, `curriculum.schema.json`, `term.schema.json` and `config.schema.json` in `<skill>/references/`. Every config key is optional.
- A `_<Name>` or `_External` suffix marks someone else's notes and carries over to every file derived from them.
- A transcript and a material's text version are Markdown written to `<skill>/references/document-format.md`; `Practice/` holds documents in that format and MCQ banks. No HTML page is written into the compendium folder: the site shows them (`library.md`).
- Keep scripts and temporary files outside the compendium folder unless they are part of the user's work; run `python3` with `-I`.
- Folder names may contain spaces and glob characters such as `[ ]`: quote them, and escape glob characters when globbing.

## Upkeep

Setup links this skill into agents' skills folders or copies it on Windows. Never edit it here. When asked to update Compendium, run `compendium upgrade` to update the package, skill and site. After changing `site` in `.compendium/config.yaml`, run `compendium setup`.

When the tools misbehave (unexplained command failure, unresponsive site, calendar publishing failure), run `compendium doctor` and fix what it reports.
