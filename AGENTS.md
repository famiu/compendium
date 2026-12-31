# Compendium

This file is for changing Compendium. To set it up for a student, follow "Instructions for AI
agents" in `README.md` instead.

The `compendium` package contains the coursework skill, the `compendium` command
and the Library. Given the repository link, an agent can install the package with
uv and follow `setup.md` to finish setup. Students can also install it manually
(`docs/guide.md`). Each student's compendium folder holds their coursework,
settings (`.compendium/config.yaml`) and their own `AGENTS.md`.

## Layout

- `pyproject.toml`: the package, its one list of dependencies, the `compendium` command, and
  the tools for working on it (the `dev` group) with their settings.
- `src/compendium/`: all the code.
  - `cli.py`: the `compendium` command, which hands each command to its module.
  - `setup.py`: `setup`, `upgrade`, `uninstall`, `skill-path` and `skill-export`.
  - `doctor.py`: the health check.
  - `config.py`: reads a compendium folder's config for every other part.
  - `loaders.py`: how YAML files that people write are read, with a repeated key as an error. Read each such file through it.
  - `records.py` and `resolve.py`: the term record, its classes, schedules
    and events, and the notes' state. `materials.py`: the materials' state. `ical.py`: the calendar and
    its publishing. `folders.py`: how the folders of terms and courses are named. `inbox.py`: what the
    user has handed over that is still to process.
  - `context.py`: what a course holds, listed for agents, and what they are given with a question.
  - `degree.py` and `grades.py`: the curriculum, the grading scale, what can be taken
    next, and the degree's progress.
  - `document.py` and `bank.py`: documents and MCQ banks, checked and built into pages,
    with their tags, such as `<problem>` (`blocks.py`), questions (`questions.py`), numeric checks (`numeric.py`), maths (`maths.py`), diagrams (`diagrams.py`, whose Python code
    `artist.py` runs in processes that can do little else), fonts (`fonts.py`) and the
    JavaScript engine that draws some of it (`engine.py`).
  - `source.py`, with `pdf.py` and `office.py`: showing, comparing and filing the notes,
    slides and handouts a user hands over.
  - `edits.py`: changing YAML files that people write too, as text, and saving files whole. `term_edit.py`: changing a
    term's record and the folders named after it. `exceptions.py`: marking a class as missed or without notes to
    come. `habits.py`: the instructions in the folder's `AGENTS.md` on how the student studies. `dates.py`: how dates and times are shown.
  - `programs.py`: finding the agents and `gh`, also when they were installed after the site started.
  - `agents.py`: running the student's own agent for Ask, with its own sign-in,
    model and settings. Only the agent talks to its provider.
  - `library/`: the local site. See “Files” in `docs/library.md` for the server,
    routes, pages, forms, Ask, background jobs and platform services.
  - `assets/`: the document page template, fonts, KaTeX and Graphviz scripts,
    `mcq-practice/` (the MCQ practice page; see `docs/mcq-practice.md`), and in
    `shared/` the styles and script they share: the fonts, colors, sizes and
    controls of every page, the Library's own included (see Look in
    `docs/library.md`).
  - `skill/`: Markdown instructions and reference schemas.
    - `SKILL.md`: the coursework rules (the one part that needs only the compendium
      folder's text files), which file covers each other job, the compendium folder's
      layout, and upkeep.
    - `record.md`: the term record (`Term.yaml`) and the calendar.
    - `notes.md`, with `filing.md`, `transcription.md` and `lecture.md`: processing
      the Inbox, from filing to transcribing class notes.
    - `materials.md`: text versions of course materials.
    - `coursework.md`: finding coursework in a folder of the user's and copying it in.
    - `degree.md`: the curriculum, grades and choosing courses.
    - `library.md`: using the Library.
    - `setup.md`: installing, and first-time setup of a compendium folder, as a
      conversation.
    - `references/`: the document and MCQ bank formats, and the schemas, which
      the code reads too.
- `docs/`: `guide.md`, the user's guide; notes for working on the Library and the MCQ
  practice page; and `images/`, the logo and the README's pictures.
- `scripts/`: `refresh-shiki.mjs`, which rebuilds the Shiki bundle in `assets/js/`, which colors
  code, from an npm install of `shiki`.
- `tests/`: tests of the skill, the command and the Library.
- `LICENSE-EXCEPTIONS.md`: the additional permissions to the license. What others wrote is
  listed in `src/compendium/assets/THIRD-PARTY.md`, with its licenses beside it: update both
  with any bundled file.

## Install and setup

- `uv tool install <repository>/releases/latest/download/compendium.tar.gz` installs the latest
  release, and `compendium upgrade` checks the same link for a later one. `compendium setup
  [<compendium folder>]` links the skill into `~/.agents/skills/compendium` and, when
  `~/.claude` exists, `~/.claude/skills/compendium` (on Windows it copies it); with a compendium folder, it also
  creates the folder and its config and installs a service that runs the Library for it
  (`docs/library.md`, "Installing"). It never runs sudo.
- `uv run compendium` runs the clone's code. To have every agent and the Library use a
  change, install the clone as students have it, with `uv tool install --reinstall .`, then
  on Linux restart the Library with `systemctl --user stop 'compendium-*.service'`; it starts at
  the next request. Run `compendium setup` too after a change to the Library's units or to
  how setup or the config works.
- `config.find()` selects the nearest folder at or above the working directory that
  contains `.compendium/`. Read settings such as the Library's address from that
  folder's config.
- On every system the Library runs as the user, with the network and home folder
  the student's agent needs. Run diagram Python only through `artist.py`.
- Support Linux, macOS and Windows with uv alone for the base installation. Use
  UTF-8 for text, `pathlib` for paths and separate modules for platform-specific
  behavior (see `service.py`). CI tests a real installation (`tests/install_check.py`)
  and runs the test suite on all three.

## Rules

- Edit the skill here. The linked copies agents read are this package's own files.
- “Coursework” in `SKILL.md` must work with the skill and the student's text files
  alone. These are `AGENTS.md`, `Degree.yaml`, `Curriculum.yaml`, `.compendium/config.yaml`,
  each `Term.yaml` and `Course.md`, transcripts and text versions of materials.
  Keep git, the Library and other files optional. Use `compendium` when available
  and specify the fallback. Where access to the folder enables more, distinguish
  “Inside the compendium folder” from “Elsewhere”. Other jobs may require the folder.
- Handle only the current format, without compatibility code, adapters or checks that
  exist to detect an old one. Change a format only for a substantial gain and with the
  user's approval.
- Keep the skill generic: it names no university, person or fixed path, and its examples are
  invented. Facts go in the compendium folder (`Degree.yaml`, `Curriculum.yaml`,
  `Term.yaml`), settings in `.compendium/config.yaml`, and how the user wants the tools
  used, including how they want to study, in its `AGENTS.md`, which the tools never require.
  Prefer a setting in the config to prose when it is genuinely a setting.
- What students read (the Library, the MCQ practice page, `README.md` and `docs/guide.md`) uses
  the words `SKILL.md` gives for talking with the user, such as *transcribed notes* for a transcript,
  and the university's own word for a term. Code and instructions keep the exact terms.
  *Library* is a word of the code and of `docs/library.md`: the site is *Compendium* to
  students, and *the site* in the skill and in what commands print.
- Name an agent, app or platform only where a feature needs it, such as the
  skills folders that setup links into.
- Keep executable code in the package. In skill instructions, name the commands
  and leave the full option lists to `compendium <command> --help`.
- The transcription instructions (`filing.md`, `transcription.md`, `lecture.md`)
  protect the quality of transcripts nobody reviews: change only what a change
  requires, and reword nothing else.
- When generated output is wrong, fix the instruction, template or code that
  allowed it, then regenerate. Prefer a failing build or check to a prose rule.
- Instruction files are for agents: concise, each rule stated in one file and
  referenced from the others. `README.md` and `docs/guide.md` are written for the user, who
  may be new to all of this: `README.md` introduces it, and `docs/guide.md` is the manual.

## Verifying a change

Run the affected command on real files, writing test output to a scratch
directory:

- Term record: `compendium term check <term dir>`;
  `compendium term ics` is unchanged unless the change was meant
  to alter the calendar.
- Degree: `compendium degree check` and `compendium degree status`.
- Documents: build one transcript (`--marks`) and one practice document with
  `compendium document`, and open the pages.
- MCQ banks: `compendium bank build` on an existing bank.
- Ask: `uv run python -m unittest tests.test_ask` uses local stand-ins. For a
  real agent use made-up coursework in a scratch compendium folder. A real agent uses the
  student's account and counts toward its limits.
- Python code: `uv run ruff check --fix` and `uv run ruff format`, which CI checks. Read what a
  fix changed.
- Types: `uv run ty check`, which CI runs too. It covers the code for every system in one run. Prefer
  clearer code or a better annotation to an assert or a `ty: ignore`, and say why beside one.
- The tests: `uv run python -m unittest discover tests`. To look at pages, run
  the server for testing as `docs/library.md` says.
- Instructions: read `SKILL.md` as an agent would, once in the compendium folder and
  once with only the skill and the compendium folder's text files.
- Setup: `compendium setup <scratch folder>`, then `compendium doctor` in that folder, and
  `compendium setup <scratch folder> --no-service` afterwards.

After a change to "Coursework" in `SKILL.md` or to anything it uses, tell the user
that the skill changed so they can refresh any copies installed by hand outside the package.

## Releases

Students get a release, never `main`. uv installs an upgrade only when the version differs,
so every release has a version of its own. With the user's approval for each step:

1. Set `version` in `pyproject.toml`, run `uv lock`, and merge it into `main`.
2. Tag that commit `v<version>` and push the tag. `.github/workflows/release.yml` drafts the
   release with `compendium.tar.gz`, the name the installation link needs.
3. Edit the draft's notes to say what changes for students, then publish it.

## Commits

- Commit messages follow Conventional Commits.
- The subject is one sentence of at most 72 characters, and most commits are the
  subject alone. Add a body, kept short, only for a detail a reader needs and the
  subject cannot hold.

## Pull requests

The user merges pull requests with "Rebase and merge", so a branch's commits land on `main`
as they are. Squash each revision into the commit it revises and rebase onto `main` instead of
merging it in, pushing with `--force-with-lease`. Do this as you go, so that the pull request
can be merged at any time, unless it would hinder the work, and always before calling the pull
request ready.

A pull request that changes the interface includes screenshots that show the change well
enough to review it. Add a video when the change is important and screenshots don't do it
justice. Use made-up coursework only, as pull requests are public.
