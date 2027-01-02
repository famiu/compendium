# Term record

Work in the compendium folder's `Terms/`. The current term is the one `compendium term active` lists as `active`. When it lists several, they overlap: settle which one the user means from the course or date, and ask when those fit more than one. When none is active it lists the next to start (`upcoming`) or the latest past one (`archive`).

## Term.yaml

Each term's `Term.yaml` records its courses, standing changes, events and exceptions. Read `<skill>/references/term.schema.json`, which describes its keys and how they combine, before editing the file. Never repeat in it the facts that hold across terms, which are in `Degree.yaml`.

- Record only facts the user states or that appear in the user's own notes, unless `AGENTS.md` names another source for a fact. Never add facts from other outside sources such as a university website or a published timetable; closures and holidays come only from the user or their notes.
- `courses` holds each course as it was at the first class; a course the user does not take is not recorded. A change from a date onward (schedule, one weekday's slot, teacher, added, dropped) is appended to `changes`; never rewrite `courses` for it.
- A course may have several classes on one weekday, and a class every few weeks (`Fri 14:00-16:00 every 2 weeks from 2030-10-18 @ Lab 1`). Leave out the room, and its `@`, while it is not known. A course without weekly classes, such as a self-paced course, a thesis or an internship, has no `slots`.
- Grades, and terms recorded without their classes: `<skill>/degree.md`.
- `events` hold one entry per occasion: when an event moves, gets a room or time, or is confirmed (remove `tentative`), edit its entry. Several assessments on one occasion (e.g. a presentation and viva) are one event; assessments in different courses are separate events unless they are one shared occasion.
- Event titles: number quizzes as the teacher does when stated (`Quiz 2`), never inferring a number; leave other titles, such as assignments, unnumbered.
- An event's `details` are a short note the user would want to see on opening it in their calendar: something easily forgotten or particular to that event, such as what to bring.
- The user's details for a course, how it is marked, its standing arrangements and the teacher's standing instructions go in the course's `Course.md` (`<skill>/SKILL.md`, "Course facts"), not in `Term.yaml`. When a new statement replaces one already there, such as a revised marks breakdown, edit it and update its source. Create the file when there is first something to record, starting with `# <course name>`.
- An exception names a class by its course and date, and by the time it starts (`at`) on a day with several classes of the course. Notes of a day count for all the course's classes that day; when they turn out to cover only one, record what happened to the other.
- What happened to one class (cancelled, moved, extra, changed, missed, no new material, admin only) is appended to `exceptions`. Record a class the user did not attend as missed even when someone else's notes of it are filed.
- After every edit run `compendium term check <term dir>` and fix every error.

## What is coming up

When the user asks what is coming up, answer from `compendium term events` and `compendium term classes`, run on every term `compendium term active` lists. Always give both `--from` and `--to`: today and the end of the period asked about, or two weeks from today when the user names none. Without them the commands cover other ranges: `classes` ends today. Combine several terms' answers in date and time order and name each one's term. Include the notes on those dates, say which events are tentative, and mention any files waiting in `Inbox/`.

## Procedures

- **New term:** its `number` is one higher than the latest, and its `name` is as the user's instructions give it. Create its folder in `Terms/`, named as `folders.term` in `.compendium/config.yaml` gives. Print a skeleton with `compendium term new <new dir>`, fill it in from what the user says, write it, run `scaffold`, then `check`.
- **Course changes** (current term), then run `scaffold` and `check`:
  - Add a course during the term: give it its full entry in `courses` and append an `Added` change.
  - Drop a course: append a `Dropped` change; never remove its entry, folder or history. Its events and exceptions after that date stay too, and are left out wherever the term is shown.
  - A course's section changes: edit its `section`, and append any new teacher or slots as changes.
  - A change to a course's `name`, `code` or `section`, or to `folders` in `.compendium/config.yaml`, can change folder names (`folders` in `<skill>/references/config.schema.json`): move each folder to its new name, with `git mv` when the compendium folder is a git repository, before running `scaffold` on each term with a renamed folder. `scaffold` then gives the new name to the `source` of each transcript and text version in it.

## Calendar

A calendar to subscribe to, which follows every change, needs a GitHub account and the GitHub CLI (`gh`) logged in. For a user without one, `compendium term ics --out <file>` writes the calendar to a file they import into their calendar app, and import again after a change; offer to write it again when you record one.

With `calendar.gist` set in `.compendium/config.yaml`, a secret gist holds the calendar of classes, assessments, exams, deadlines and admin dates. It covers the latest two terms with `first_class` and any others under way. Set it up once with `compendium term publish --init`, which creates the gist, sets `calendar.gist` to its id and prints the URL to subscribe to; the user can also turn it on themselves on the site, under Settings. While a term has no `last_class`, its dated events are in the calendar and its classes are not, which the command says: ask the user for the date. Each event kind has built-in default reminders; `calendar.reminders` in the config overrides them.

While `calendar.gist` is set, every change to what the calendar is made from (a `Term.yaml`, `Degree.yaml`, or `calendar` or `folders` in the config) is to be published. The site does that by itself while it runs, so leave it to the site in a conversation there. Elsewhere, end the change with `compendium term publish`, once `check` passes. It uploads only if the calendar changed.

