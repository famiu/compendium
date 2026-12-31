# Library

The Library is Compendium's local website. Students call it Compendium and the
skill calls it the site. It renders transcripts, practice material and course
materials on demand without writing pages into the compendium folder.

The server saves conversations and transcript edits, adds and removes Inbox
files, and deletes selected practice files and course materials. Setup, Settings
and term forms update student records. The student's agent can also change
coursework through Ask and background jobs.

## Addresses

`addresses.py` uses record names and course codes, so a section change can
rename a course folder without breaking links. Append these paths to `site.address`.

| Address | Page |
|---|---|
| `/` | the term (see "Pages") |
| `/inbox` | the Inbox (see "The Inbox") |
| `/inbox/find` | finding coursework in a folder of the student's (see "The agent's jobs") |
| `/reports` | completed job and batch reports (see "Reports") |
| `/help` | Help (see "The menu") |
| `/degree` | the degree (see "The Degree page"); `Degree.yaml` and `Curriculum.yaml` are at this address |
| `/degree/plan` | the planner (see "The plan") |
| `/search?q=<words>` | search (see "Search") |
| `/settings`, `/settings/<part>` | Settings, and each part of it (see "Settings") |
| `/edit/<term>`, `/new` | the form of a term, and of a new one (see "The form of a term") |
| `/setup/<step>` | setup (see "Setup") |
| `/<term>/` | the named term |
| `/<term>/<course>/` | the course (see "Pages") |
| `…/<course>/notes/<YYYY-MM-DD or topic>[_Name]` | the transcript `Class Notes/Transcribed/<name>.md` |
| `…/<course>/notes/<YYYY-MM-DD or topic>[_Name].<ext>` | the notes as handed in, `Class Notes/Originals/<name>.<ext>`: a PDF in a page that shows it, with `?raw` the PDF itself and with `?page=N` its page N as a JPEG image; a text as plain text; any other file as a download |
| `…/<course>/practice/<YYYY-MM-DD> <topic>` | `Practice/<name>.md`, a practice document, or `Practice/<name>.yaml`, an MCQ bank as the MCQ Practice page |
| `…/<course>/materials/<path>` | the text version `Materials/Transcribed/<path>.md`, as a document, else the original `Materials/Originals/<path>`: a PDF in a page that shows it, with `?raw` the PDF itself and with `?thumb` its first page as a JPEG thumbnail and with `?page=N` its Nth page as a JPEG image, a text as plain text, any other file as a download |
| a document's address with `?figure=<key>` | one of its diagrams, as JSON (see "Diagrams") |

`<term>` comes from the recorded term name or, failing that, the folder name.
`slug` folds case, replaces runs of nonalphanumeric characters with hyphens
and trims leading and trailing hyphens. For example, `Fall 2030-31` becomes
`fall-2030-31`. An empty slug uses the term number. A duplicate or reserved
slug takes a numeric suffix, as in `degree-3`. See `RESERVED` in `addresses.py`
for the full list, including `degree`, `inbox` and `search`.

`<course>` is the course code. For a shared folder, use the first code. An
unlisted folder uses its name. A text version uses the original's address
without the extension, so it takes precedence over an extensionless original.
Practice files in both formats under the same name produce a 422 response
naming both files until one is renamed. `compendium url <path>` returns a
file's address or fails if the Library cannot show it.

## Pages

The navigation bar (`views.bar`) has a logo linking home, **Home**, **Inbox**
with a count of waiting files and folders, **Degree**, search, Ask and the menu.
On phones, the three tabs move to the bottom of the Library's own pages.
Documents, quizzes and PDFs hide the tabs on phones to leave room for reading.
A pulsing dot on Ask means the agent is working. A steady dot means Ask will
open an unread answer.

Above a file's title, `views.trail` links to the course and tab that list it,
beside actions such as Previous, Original and Export. If the referring page
is missing from the trail, `bar.html` prepends it. Following that link back to
the Inbox, a search or a guide restores the scroll position and expanded sections.
An arrow marks the first link in the trail and the term above a course title.

**Home** (`/`, `home.py`) shows the term under way, else the next or the latest one;
terms that overlap are shown together. Its name opens a menu of the others, which leads to editing the term and to a new one. It has:

- its courses, each a link to its page, with **New materials** where it has some;
- **Today**, or the next day with something once today is over, up to `AHEAD` days ahead;
- **Coming up**: what stands out in the `COMING_DAYS` after that day, with the ordinary classes of the next week folded below;
- **Continue reading**, when there is a reading position (see "Reading").

Earlier terms show course grades and link the term GPA to Grades on the Degree
page. `schedule.py` uses the degree's time zone. It lists events with their
`details` and classes on the dates they actually meet. In-class quizzes and tests
get separate entries. The schedule flags time and room changes and omits
canceled classes and the original dates of moved classes.

A **course page** (`course_page.py`) has a header with the course's code, section, teacher and
class times, the courses of its group ("Studied with"), its grade once it has one, and its next
date, with the others folded beside it. `?event=<key>` shows another date in its place. Under it
are up to three suggested requests for Ask, and its tabs: Study, for guides and practice, Materials, Notes
and About, each when it has something. About displays `Course.md` without the title or raw HTML.
A tab with `FIND_FROM` rows or more has a field to find one of them. Every course of the record
has a page, before its folder exists too, and so does each other folder that holds any of these.

The Notes tab counts level 2 headings that only name problems or examples.
It links other level 2 headings to their transcript sections and shows
the number of places to check. The course page lists documents without rendering them
(see "Listing" under "Behavior"). Notes awaiting transcription appear
in a separate list (see “Transcribing a course's notes”). `writer` labels other
students' notes External and includes names when several people contributed
notes for the same class. The record supplies course names, codes and groups.
Unlisted courses use the folder name.

The reader and its exports share the Copy button and browser copy handler
in `assets/selection.html`. Each formula carries its TeX once, so selecting
part of a wrapped equation copies the whole equation. A code block copied
alone keeps its indentation and has no Markdown fences. Closed solutions
stay out of the excerpt.

A material page is the document page or MCQ Practice page as `compendium document`
and `compendium bank build` write it, with the bar and the trail above the content and an
export link in the trail. A text version's trail also has a link to
its original, when it exists; a transcript's has the notes it was made from, and the
transcripts of the course's classes before and after it.
`?download` on the address returns the standalone page, the same file the
scripts write, as a download. A viewed document links the font files, which
the server serves at `/_library/fonts/`; an exported one embeds them, subset. A
source that fails its checks shows its problems, with line numbers, and status
422.

The quiz page stores progress by path in the browser. Rebuilding preserves
records with matching question IDs and answers (see [Saved data](mcq-practice.md#saved-data)).
`MCQ_PROGRESS` in `course_page.py` reads the same key. Once any question has
been attempted, the row shows the number attempted at least once out of
`data-questions`, counting each question in a set separately.

## The Degree page

`/degree` shows what `compendium degree status` reports (`degree.py`), from the same
structured results (`degree.progress` and `degree.options`), in `degree_pages.py`:

- **Progress**: the credits and the core courses, then the elective pools, then the
  declared majors and minors (each offered one while none is declared), each group
  under its heading and each measure a bar of what is passed and what is in progress;
  then the longest chain of courses left that core courses need, each requiring the
  one before (`degree.chain`), which takes at least as many more terms.
- **Grades**: each term, the latest first, as a table of its courses, their
  credits and grades, with its GPA and the CGPA after it, or the averages on a numeric
  scale (`grades.py`). A missing grade is flagged once the
  term ends. Each active term has grade menus (number fields, on a numeric
  scale) for ungraded courses. With
  no dated terms the highest number is used. The page shows each term's GPA and
  the CGPA with the grades picked, a picked grade replacing the course's earlier
  result as a graded retake does, by `retakes` in `Degree.yaml`. Nothing picked is saved.
- **Eligible courses**: the courses not passed or in progress, as the command sorts
  them (by how many courses need them, directly or through others), in four groups:
  those that can be taken now, those that can once the courses in progress they need
  pass, those that depend on what cannot be checked, and, closed, those blocked. Each
  opens to its conditions, each course in them marked passed, in progress or not and a
  major or minor marked when it is declared, and the courses that require it directly. A
  link to a course (`#c-<code>`) opens the
  groups around it.

A course missing from the curriculum appears without credits. The page explains
the exclusion and `compendium degree check` reports it. **Update degree/grades**
opens the agent's input form (see "The agent's jobs"). Without `Curriculum.yaml`
the same form starts setup. Both the Degree page and the planner show validation
errors with status 422 if the degree files fail `compendium degree check`.

## The plan

`/degree/plan` lists courses by term after the latest recorded term. The browser
stores this draft in `localStorage` as `{"terms": [[code, ...], ...]}` under
`compendium.plan.<dataset>`. Without a dataset ID it uses `compendium.plan`.
If a folder has no plan, `degreeRules.plans` can copy an unclaimed plan from
that bare key when at least one course matches the curriculum. A successful
copy marks the original with the folder's dataset ID.

`plan_page` in `degree_pages.py` sends `pages/plan.html` JSON with each course's
name, credits, core status, conditions and dependent count. It includes passed
and current courses, declared majors and minors, pools as shown on the Degree
page and future term names (`degree.names_after`). Each term shows its number
and, when `Degree.yaml` supplies `terms`, its name.

Opening the page removes and lists courses already passed, in progress or gone
from the curriculum. The planner checks requirements as `compendium degree status`
does, assuming current courses and earlier planned terms pass. It flags unmet
and unverifiable requirements separately. Each term's menu groups courses by
eligibility (eligible, needs confirmation, blocked), then orders them by the
number of courses they unlock. Totals below the plan assume every planned course
passes, including blocked ones. They show credits, core courses and pools as on
the Degree page, plus outstanding core courses outside the plan.

**Print** hides the controls via `library.css`. **Copy as text** copies the
plain-text plan. **Clear** asks for confirmation before clearing a nonempty plan.

## Reading

The reader keeps a single return position in the browser. A hash of the canonical compendium folder
scopes it to one Library collection. A brief visit leaves the position intact. Reaching a second
section or scrolling one viewport qualifies for Continue reading, which
expires after seven days of inactivity. It is left out while the Library has no page at
its address, as when the file was deleted, and comes back with the file. The reading
position, live answers and Library links are omitted from exports.

Related material groups links by document. A guide’s sources can point to
class dates and original filenames. A references fence can refine the link
to a heading or page. Page previews use the same JPEG cache for PDFs and
scans. The reader shows a text preview when one is available.

## Search

`/search?q=<words>` (`search.py`) looks through the sources of every term's
transcripts, text versions of materials and practice material, names that start with
a dot left out. The dialog requests results from `/search?suggest=1&q=<words>`.
Without words, both list the newest files, on the page those of the course and kind chosen.
The normal search URL works without the dialog. Keep scripts, serialized
answers and diagram instructions out of snippets. Source changes invalidate
the affected search entries independently of the rendered document cache.
A result can include `?passage=<block>` before its heading fragment. The renderer
and index derive that key from the block’s Markdown and occurrence number.
The reader highlights the block, falling back to the heading if the text changed.
Matches inside closed disclosures show only the disclosure label.

## Diagrams

For each uncached diagram, the document shows a placeholder while `figures.html`
requests diagrams in page order, three at a time. Each replaces its placeholder
on arrival. Until the reader scrolls, the page keeps the `#…` target in view as
diagrams load above it. Exports and transcript saves wait for all diagrams.

A placeholder is a `figure.diagram` with `data-figure`, the diagram's key: a hash
of its kind and code (`diagrams.figure_key`). `?figure=<key>` on the document's
address draws it, unless it is in the cache, and returns `{"svg", "width"}`; a
diagram that fails to draw returns `{"error"}`, which names its line, with status
422, and the placeholder shows the error; a key the document no longer has returns
status 409, and the placeholder asks for a reload. Once a diagram has failed, the
document's page shows its problems as for any other check.

A diagram is drawn once for its code, whichever document holds it: an edit to a
document draws only the diagrams whose code it changed. The Library does not check
diagrams' labels for overlaps; `compendium document` does.

## Course materials

A course's `Materials/Originals/` holds the files its teacher issued, in folders of any
names and depth, and `Materials/Transcribed/` the text versions of some of them.
Originals of one folder whose names differ only in their last extension are copies of
one item: `Mid Term/Lecture 1.pdf` and `Mid Term/Lecture 1.pptx`, or `Notes` and
`Notes.pdf`. The same name in another folder is another item. An item has at most one
text version, at its path with `.md` for the extension (`Transcribed/Mid Term/Lecture
1.md`), made from its PDF, else its Office file, else its photo, which its front
matter's `source` names. A text version is a
document with the front matter keys `title`, `course` and `source`; the page shows it
like a transcript's, without review marks, and keeps the keys that start with `_` out of
its header. Its trail also leads to the course's materials (its page's
`#materials`), and to the original its `source` names when that is one of the course's
originals. Names that start with a dot are ignored everywhere, and
so are symlinks to files outside the compendium folder; a symlinked folder is not entered.

A course's Materials tab gives the number of items, and shows the items at
the top of `Originals/` first, then a group for each folder there, with the items
directly in it and then those in its folders, in natural order (`Lecture 2` before
`Lecture 10`). The groups are ordered by when their newest item arrived, latest first;
the first is open and the others closed. An item arrives when its newest copy was last
modified, and is new for `NEW_DAYS` (7) days after: its row says so, and its group, its
tab and the course's row on the term's page have a dot (`views.dot`), whose tooltip says how many.

Each row shows a PDF thumbnail or, without a PDF, the first copy's extension.
The name and image open the PDF if present, otherwise the first copy. Below
the extensionless name are the text version's title if different and the PDF
page count when known. **Text** and **PDF** link to available versions.
For nested items, the subfolders below the group (such as `Experiment 1`)
appear above the item name (`Lab Manual`) to distinguish identically named files.
For a text version alone, the row says Text, the name opens the document and
its modification time determines order and age.

A thumbnail is drawn with its longer side `THUMB_PX` (480) pixels, and its
frame shows the top of the page, whatever its shape.

An original that is a PDF, of materials or notes, opens in a page with the bar and the trail
(whose export link downloads the PDF) over the browser's own PDF viewer, which fills the rest of the window. The viewer loads the same
address with `?raw`, which returns the PDF as `application/pdf`, shown inline. A text
file (`.txt`, `.md`,
captions) is shown inline as plain text. Any other original is returned as an attachment
with the content type its extension gives,
`application/octet-stream` for an unknown one, and so is a PDF with `?download`. A file
that is not inside the compendium folder once symlinks are followed, such as a symlink to
one outside it, gets status 404.

## Review marks

Click a mark in the transcript or its button in the contents to open
`review.html`. Only the contents can open a mark in a diagram label.
The dialog shows the submitted PDF (the scan) at the marked page, with an
editor below for the mark and its source block. A standalone mark after
display math or a diagram includes that block. The top arrows or
Alt+Shift+↑ and Alt+Shift+↓ extend the edit by one block without losing typed
text, up to the current `##` or `###` section boundary.

- **Resolve** saves edits, removes the mark and any space, code comment or
  line needed only for it, then closes the dialog.
- **Save** saves edits and reopens the mark. The navigation arrows or Alt+↑
  and Alt+↓ move between marks.
- Before editing, **Ask** closes the dialog and opens Ask beside the mark.
  The agent receives the source line in `mark`.

In the contents, hovering turns a mark's dot into a checkbox. Click the box,
long-press the mark or press Space to select it. All checkboxes then appear
and tapping a mark toggles it. Otherwise tapping a mark or clicking outside
its box navigates to it.

Shift-click a checkbox or press Shift+Space to apply the new selection state
from the last clicked mark through the current one. With a selection, you
can also Shift-click or long-press the mark itself to select a range.
A bar stays visible below the list with the count, **All** to select the
rest, Ask for the selection, a check button to resolve all selected marks
after a confirmation listing them, and × to clear the selection. Bulk
resolution removes marks the same way as **Resolve**.

**Undo** (`offerUndo`) restores the transcript before the last resolution,
including undoing any edit saved with it. A mark resolved in the dialog
reopens. Undo requires the version left by that change and expires after
`UNDO_SECONDS` (`server.py`). The server stores the undo data in memory,
so it also expires on shutdown (see “Starting and stopping” below).

`?page=N` returns one scan page at the resolution of its largest scanned
image, clamped to 72–400 dpi, or 200 dpi without one. Use arrow buttons or
keys to turn pages. Zoom ranges from fitting the page to four times that
size or twice the scan's pixel dimensions. Scroll or pinch at the pointer,
use the zoom buttons or `+`, `-` and `0`, or click to zoom in and back out.
Drag to pan. Without a PDF the dialog shows only the editor.

The dialog POSTs JSON to the transcript's address (`post` in `server.py`).
`review.py` reads and edits the source.

- Each mark in the contents' list carries `data-mark`: its text (`src`), the
  lines `[start, end)` of the block it stands in (`at`), the lines edited with
  it (`block`), how many marks with the same text come before it there
  (`nth`), and the lines `block` can be widened to, nearest first, a block's
  first line above it (`above`) and the line after a block's last below it
  (`below`), as `document.py` records them. The dialog sends the mark with
  `block` widened. The page carries the version of
  the source it was made from, a hash of its bytes.
- `{"action": "read", "version", ...the mark}` returns the block's `text`,
  where the mark is in it (`mark`, offsets) and the mark's `line`.
  `{"action": "refer", "version", "marks": [...]}` returns each mark's `text`
  as the source has it and its `line`, for references.
  `{"action": "save", "version", ...the mark, "text", "resolve", "reopen"}` replaces the
  block with `text` and, with `resolve`, removes the mark, found where the
  edit left it; an edit that changed the mark itself keeps it as edited. It
  returns `{"removed": true|false}`. `reopen` is the mark's place in the list,
  to open again if the change is undone.
  `{"action": "resolve", "version", "marks": [...]}` removes each of the marks
  and returns `{"removed": true}`; if any of them is not where the page shows
  it, none is removed.
  `{"action": "undo", "version"}` puts the source back as it was before the
  last request that removed marks from it, and returns `{}`. Its version must
  be the one that request left; after `UNDO_SECONDS`, once the source has
  changed since, or when the server has exited since, it changes nothing and
  gets status 409. While it can be undone, the page's review dialog carries
  `data-undo`: how many marks the request removed (`marks`), whether it saved an
  edit (`edited`), `reopen` (`at`), the seconds left (`seconds`) and
  `UNDO_SECONDS` (`of`).
- A request whose version is not the source's, because the file changed since
  the page was made, changes nothing and gets status 409. So does an edit
  that would leave the transcript failing its checks, with status 422 and the
  problems. The new source is rendered before it is written, and that render
  goes into the cache.
- Only the Library's own pages may ask: a request without an `Origin` naming
  the Library's host, or not sent as `application/json`, gets status 403.

## Transcribing a course's notes

The Notes tab groups notes awaiting transcription in a collapsed box above
the list (`course_page.to_transcribe`). Admin-only classes stay in the list.
**Transcribe** starts a `notes` job for the whole box using the Inbox model
(see "The agent's jobs"). Queued jobs show their status and **Cancel**.
During transcription, `run.py` and `run.js` show progress as in the Inbox.
`begun` flags notes the agent mentions by file or date in remarks or steps.

## Selecting

`pick.html` handles `.pickable` lists on course pages and in the Inbox.
**Select** at the right of the tabs starts selection. Long-pressing a row
also selects it. Checkboxes appear, and clicking, tapping, Space or Enter
toggles the row. Shift or a long press extends the change from the last
clicked row.

A fixed bar replaces the tabs with a close button (also Esc), the selection
count and the ⋯ action menu (`views.choices`). A row's own ⋯ (`data-choose`)
opens that menu for just the row. Pages track selection through the `picked`
event and `picking.picked()`.

## Deleting files

For selected guides, practice or materials (see "Selecting"), **Ask** starts
a conversation about the selection and **Delete** asks for confirmation before
deleting the files (`course.js`).

Each row carries its file's name, or a material's path in the course's `Materials/`
(`data-path`), the version of its files the page was made from (`data-version`, their times
and sizes), and the file an agent reads (`data-file`). Deleting POSTs `{"action": "delete",
"from": "practice" or "materials", "files": [{"path", "version"}, ...]}` to the course's
address, and gets `{"deleted": <how many>}`. A material goes with all its copies and its text
version. A name that is not a practice file's gets status 400. If any file is gone or has
changed, none is deleted and the request gets status 409. Only the Library's own pages may ask,
as for a transcript. The cache entries of deleted files are removed with the
others whose source is gone, when the cache is next cleaned.

## The Inbox

`/inbox` (`inbox_page.py`) has three tabs. **Files** lists what waits in the compendium folder's
`Inbox/`, a row for each file or folder directly in it, and the latest report (see "Reports"). The reason a file was left is on its row too, with a button that starts Ask from it.

Each row has a bin that deletes it after a confirmation. **Select** (see "Selecting") selects
several, to delete them or have only them processed.

**Sort and transcribe** and **Sort only** start an `inbox` job for the selection
or, outside selection mode, everything waiting (see "The agent's jobs").
The request's `about` names the files or `Inbox` for the whole folder.

`libraryAsk.chooser` beside the buttons prefers this browser's last Inbox
choice, then the last Inbox job's model, then Ask's model. Course transcription
shares the Inbox choice. Written checks and exams each have their own choice
(`APART` in `ask.js`). Setup and Degree share the Ask model.

Above the list, `files` shows a card for every active or queued job. An
Inbox job's files move to its card, which tracks each file (`under_way`).
Notes stay in transcription until the transcript exists. The latest agent
remark appears under the title and expands to show all remarks (`ask.PROGRESS`
requests them and `ask.remarks` extracts them). The page refreshes automatically
and opens the report when the job finishes.

Buttons and drag-and-drop accept files and folders. Each upload POSTs the file's
bytes to `/inbox?file=<name, or path in an added folder>` and gets an unused
name. POST JSON to `/inbox` with `{"action": "remove", "name", "version"}` to
delete a row's contents if unchanged, or `{"action": "show"}` to open the
local folder.

The other tabs list classes so far this term without filed notes. **Missed classes**
lists those the student missed. **Notes to add** lists the rest. ⋯ on a row, or on several selected (see
"Selecting"), has **Missed**, **Nothing to note** and **Ignore**, or **Not missed** and **Ignore**
for missed classes. A choice POSTs `{"action": "class", "kind": "Missed", "No new material" or "No
notes", "on", "classes": [{"term", "course", "date", "at"}, ...]}`: `compendium/exceptions.py`
adds an entry for each to the exceptions in `Term.yaml`, or takes it out, and refuses them all when the
rest of the record would not stay the same. Each choice can be undone (`offerUndo`).

## Reports

`/reports` (`reports.py`) lists the latest `LISTED` reports. Each opens to the
agent's final message (`ask.closing`) or the reason for failure, with a button
to ask about it. A job stopped before doing anything has no report.

Inbox reports group linked files and counts of places to check by destination
course, term or folder. Files left behind come last with the reasons.
`compendium inbox` stores batches in `.compendium/reports/` (`inbox.py`).
`Conversations.began` matches each batch to its job. Batches outside jobs
get their own reports. For `notes` and `coursework` jobs the final event
lists files under `transcribed` and `copied` respectively.

## The agent's jobs

A job is a page-initiated conversation hidden from Ask's list. `JOBS` in
`ask.py` defines `inbox`, `notes` (one course), `coursework` and `degree`.
Jobs run one at a time in request order. Any number can wait. Duplicate
requests reuse the existing job, except that a running Inbox job can have
another identical request queued behind it.

The initial `queued` event survives a restart. `Conversations.advance` starts
the next job when none is active and also runs from the server ticker.
A future reset time on a usage-limit error schedules automatic resumption
and holds the queue. If the server exits during a running job, startup
marks it interrupted and the next job can start.

- **`coursework`** (`/inbox/find`, `coursework.py`) reads the folders named in what the student wrote and copies what is coursework into the courses, as
  `coursework.md` in the skill says. Only those folders open to the agent, for reading (`ask.folders`, `reads` in `agents.py`).
- **`degree`** (`degree_pages.py`) sets up or updates `Curriculum.yaml`, the grading scale and the grades, as `degree.md` says. It may use the web.

Both take what the student gives in a box (`give.py`, `give.js`): text, with files kept as Ask's attachments.

Outside the Inbox and the final setup page, `jobs.js` and `jobs.css` show
a button at the foot of the page. It shows the job count or a status
(permission needed, paused, failed or done) and opens the list. The browser
remembers active jobs across page visits and reports completions on the
next visit. The button stays until the student sees each outcome in the
list, Inbox or Reports.

## Starting the agent

Wherever a page has the agent do something, the model (`.ask-using`) is right before the button that
starts it, a small `.btn-primary`, at the right end of its box. The arrow points where the list opens:
up, unless the button is `.opens-down`.

## Settings

`/settings` (`settings.py`) lists each module's summary. Modules supply a
reusable form for Settings and setup, a `save()` function and a summary.
`forms.js` sends JSON. `Library.form` returns 422 for validation errors
and 409 for concurrent file changes. `edits.py` preserves comments and layout
by editing text. `edits.save` writes complete files as a group or none.

The browser shows all errors it can detect beside their fields and clears
them as the student corrects them. The server identifies a rejected field
with `Refused.at`. Only errors without a field appear below the form.

- **Your studies** (`studies.py`): `Degree.yaml`, and `site.name` and `site.dates` in the config. `site.dates` chooses the order of day and month and the clock
  for all pages (`dates.py`, `dates.js`); files keep ISO dates.
- **How you study** (`study_page.py`): the instructions under `## How I study` in `AGENTS.md`, each under the heading of the question it answers (`habits.GROUPS`). Lines under none of these headings are shown as “Other instructions”. The agent makes up to three from each answer. One request covers all the answers, or later those of one question. The agent is given every other line, so that it repeats none and names those a new one contradicts, which the page crosses out. The page only saves what the student accepts.
- **Agents** (`agents_page.py`): which agents are ready, checked again while the page is open, and how to install and sign in to the others.
- **Calendar** (`calendar_page.py`): publishes the calendar through `gh`, and has its address and reminders. While it is off, what is still to do first is checked again while the page is open. A saved term or Your studies publishes it again in the background.
- **Password** (`login.py`): see "Password".

For timetable and study preference forms, the agent can use no tools. OpenCode is
offered one, reading, and refused each use of it, because its free models answer a
request without tools with "Free usage limit reached". OpenCode does not document this.
`readings.py` validates the structured reply before the page uses it.

## The form of a term

`/edit/<term>` and `/new` (`term_form.py`, `term.js`) edit a term's name,
number, dates, courses and class times. `term_edit.py` updates the record.
After teaching starts, a time change can take effect on a chosen date via
`changes`. A course with files, a grade, an event of its own or a class exception
can only be dropped. It stays in the record (`term_edit.unused`).

A rename updates folders and references to them. `.compendium/renaming.json`
tracks work in progress so startup can finish or roll back an interrupted
rename. Renames wait while an agent handles a job or question.

## Setup

With neither `Degree.yaml` nor a recorded term, the Library opens
`/setup/<step>` (`setup_pages.py`). After `welcome.html`, setup offers agent
configuration unless an agent is ready. The steps cover studies, term,
study preferences, degree, existing coursework and calendar. Steps after
the term are optional. Without an agent, only studies, term and calendar remain.

`.compendium/setup.json` tracks progress until setup finishes. `setup.js`
keeps unsaved input in the browser until the step is saved. Degree setup
and coursework import start jobs. If either starts, the last page shows
job progress.

## Password

The password is optional and there is one for each compendium. `.compendium/login/password.json`, which git ignores and only its owner can read, holds its scrypt hash and the key that signs the sessions. A file that is damaged keeps
the site closed. `compendium password --remove` removes it.

- **What is open without a session** (`login.gate`): the sign-in page, which stands at every address, its fonts, and `/_library/info` at `127.0.0.1`, which gives a hash of the
  folder's path instead of the path. A new address is closed without doing anything; `tests/test_password.py` lists them all.
- **A session** is a cookie, `compendium-<hash of the folder>`, for a year. A new password or its removal ends all of them, streams under way and requests half sent included.
- **Signing out** (`login.sign_out`, in the menu) ends the browser's session for its streams and for any copy of its cookie: an empty file in `.compendium/login/signed-out/`, named after the session, stands for it until its year is over. Other tabs are
  told they are signed out at their next request, and a page the browser brings back from memory loads again (`menu.html`). Agents go on working. What pages keep in the browser stays there: a message being written in Ask until its
  tab is closed (`sessionStorage`), and quiz answers and the plan (`localStorage`).
- **Tries** are checked one at a time and a wrong one takes a second longer. `QUEUE` of them wait, `EACH` of them from one device; those who are signed in wait in a line of their own.
- **Agents:** each is told to leave the file alone, `compendium password` is refused, no other `compendium` command takes a path in that folder, and the student is never asked to allow either. In Codex's
  sandbox the folder cannot be read, except on Windows. For the others this only stops them from opening it by its name: a program they run could still read it.
- **What it does not protect:** files, from anyone with the student's account. Browsers also send a site's cookies to every other port of the same host, so another user of the computer could take a session with a
  site of their own on `localhost` that the student opens.

## The menu

The shared bar ends in a menu (`menu.html`): the compendium's name with the coursework's pages that are not in the bar (Reports); how Compendium looks and works (the theme, Settings, Help and the keyboard shortcuts); and, with a password, Sign out. A
page that has a text size, or more to do when the theme changes, gives the menu both as
`window.reading`. A document or a quiz exported as a file has no menu, and buttons of its own for them.

**Help** (`help_page.py`) is a document, `pages/help.md`, that links to the pages it speaks of and has requests for Ask.

## Ask

The server starts the student's own agent in the compendium folder for each question.
The program uses its own sign-in and settings, and its own default model unless the student
chooses another of those it lists (`agents.models`). The Library passes it the
question, the paths and selections the student included, the instructions in
`ask.py`, and the skill's `SKILL.md`, once in a conversation. It neither handles credentials nor contacts a provider. The agent
can send coursework to its provider, and the turn counts toward the student's
limits. Some free OpenCode models may use submitted material for training.

Each conversation is a file in `.compendium/conversations/`, which git ignores, named
`<id>.jsonl`. Each line is an event, including the question, the agent's session
id and each piece of the answer as it comes in. Closing the page leaves the
turn running. Several conversations can be answered at once. Any of them may edit
files: agents are told to read a file again right before editing it and change only what they need to.
If the server dies during a turn, a helper watching a pipe from the server
ends the child process. On starting, the server marks unfinished turns
interrupted. The next question continues the saved session. While it answers, a conversation
has a scratch directory, `.compendium/scratch/<id>/`, since agents may read only in the compendium folder.

The Ask panel (`ask.html`, `ask.js`) floats over the right side without moving
the page and can expand to fill it. `sessionStorage` keeps its state per tab.
The model button shows the maker's logo when identifiable (`MAKERS`) and
the chosen effort. It lists models by agent. Switching agents starts a new
conversation about the same files. New conversations default to the last choice.

**Add** lists compendium files above the input. The paperclip, paste and
drag-and-drop attach local files. `attachments.py` keeps them in the git-ignored
`.compendium/attachments/` until conversation deletion. Unsent attachments
expire after a week.

New conversations take their context from the current page, selected text,
a quiz answer, a row or selected files. An open conversation follows the
student across pages. If a job changes the page, it reloads in place with
the panel intact, waiting until the tab is visible. During a dialog, quiz
or edit, the page offers to reload. The Inbox refreshes itself.

Other scripts use `libraryAsk` as documented in `ask.js`. An `<ask>` in a
document prefills a new conversation. In a reply it prefills the current
one. Without a usable agent, Send copies the request and **Connect an agent**
lists setup requirements.

When an answer ends, the Library moves the agent's new quizzes and guides saved elsewhere in a course into its
`Practice/`, and checks that those it changed render. A file is the agent's when its program reports writing it
(`Turn.edited`) or the answer has its link alone in a paragraph. Any other that is new or changed is left as it is,
since the student or another conversation may have saved it. What is wrong goes back to the agent, in the same session, up to
`FIXES` times (`ask.py`). The panel shows that a fix is under way, and at the end which files are
still broken. A file the answer does not link gets its link.

Diagrams in the answer that fail to draw go back in the same way. The agent replies with the corrected ones alone, and a
`redrawn` event puts them in place of the old, wherever the answer has them: `[old lines, new lines]` for each. In a fix
the agent cannot ask questions, and only one of a file can ask to be allowed something. A diagram that still fails says so in the answer.

For several large pieces of work the agent offers a conversation for each, in a `chats` fence
(`INSTRUCTIONS` in `ask.py`). The panel lists them (`offer` in `ask.js`). A row opens a new
conversation with its prompt in the box, about its course and with the agent, model and effort of the
one that offers it, to change and send as any other. **Start all** sends every prompt that is left.
The first question of what starts says which conversation offered it and which row it was
(`from`). The row then shows how it is going and opens it, and an arrow at the top leads back.

An answer may ask a question with choices, which is checked in the browser and not kept. Of any other question the
panel shows the text (`questions.in_answer`): quizzes, exams and what is marked or kept are files.

### How long conversations are kept

The agent keeps a copy of its own, the session, which holds all it has read. The Library's file is the conversation,
and the session only continues it. There are three kinds:

| Kind | Used for | Kept |
|---|---|---|
| One-off | replies in a form (`agents.reply`, `readings.py`) and listing models | neither copy |
| Temporary | checks of answers (`Conversation.temporary`) | until the page no longer needs it (`end`), or 7 days after its last question, 30 for an exam's answer (`Conversations.end_unused`) |
| Persistent | Ask, and the agent's jobs | until the student deletes it |

`Conversations.end` deletes both copies, with every session that an edited or lost one left behind. One that is being answered
is stopped first. **Continue in Ask** makes a temporary conversation persistent, with the same session (`kept`).

`agents.forget` deletes a session by its exact id, which must look like one:

- Codex and OpenCode have a request for it (`thread/delete`, `session/delete`).
- Antigravity has only a command, `agy conversations clean --yes <id>`.
- Claude Code has neither, so its `<id>.jsonl` and `<id>/` are removed from `projects` in its settings folder, as Anthropic's
  Agent SDK does. If those files move, nothing is found and its own cleanup removes them later. Before a release, check with the
  real Claude Code that deleting a conversation removes them.

An agent may have removed a session by itself, as Claude Code does after about 30 days. `Turn` then starts a new one
with `anew`: what the conversation held so far (`history`, its latest `HISTORY` characters) and the pages the question is about.

### What comes with a question

`context.given` supplies the pages a question is about. At the start of a session it
also supplies `AGENTS.md` unless the agent reads it itself, and course folders
for the terms selected by `resolve.select`. A written answer check includes
the course's `Course.md`. Each part of a page, such as its outline or a section, comes once in a session,
and again only when it has changed since: the events keep a digest of each that was sent (`given`).

Short documents include a problem list with line numbers, problem numbers,
titles and IDs. For Markdown longer than `WHOLE`, the agent gets a numbered
outline and the relevant problem or section when identified. Long YAML files
are omitted. For other sources, `compendium context` lists course files by topic.

### Checking answers

`answers.html` puts a box in each problem of a practice document, or in each part of one that has parts, where the builder left a place for
it (`answer_place` in `document.py`): before the first hint or solution, or at the end without either.
A problem or part with a `numeric` check or `<choices>` has those instead. **Check** asks
the agent in a conversation of the question's own, which the next attempt goes on in unless another
agent checks it. That starts its own and ends the first, as do a check that fails or is stopped and **Clear feedback**, once Undo is over. The page shows what comes back under the box (`libraryAsk.into`). The model is chosen
beside the button (`libraryAsk.chooser`), for every answer, and is what Ask uses until then. Those questions are marked `aside`: the conversation
joins the list of earlier ones with **Continue in Ask**. The answer and its feedback stay on the page when the conversation has ended,
and another check or **Continue in Ask** then begins one from them (`reopen`). How an answer is judged is in `SKILL.md`,
"Checking an answer". The answers and what came back are kept in the browser, by the document
and the problem's id. The photos in an answer, and each page of a PDF, are kept as
JPEGs in `.compendium/photos/` (`photos.py`), which git ignores, until they are removed from it.

### Exams

An `<exam>` of a document is a `section.exam`, whose problems the page hides until it starts (`exam.css`).
`exam.js` keeps its state and `exam-view.js` draws the start panel, the clock and the marks. `document.py` adds them to a page that has an exam,
so an exported page has them too. `data-state` is where the exam is: `wait`, `practice`, `on`, `up` (writing is over, and photos can still be added) or `done`.

The browser keeps the exam's stage, the end of its time and, after **Finish writing**, the seconds it `took` under `compendium.exam:`, with its document and id, and each answer
under a key of its own, with the attempt, so that two tabs do not write over each other. Choices, numbers and answer boxes each
give the exam an object, `exam`, with which it reads and restores them. Starting again removes the answers of the earlier
attempt, with their photos and the conversations that did not go on in Ask.

Submitting sends each written answer in a conversation of its own, with `marks`, what it is out of, and `attempt`, which makes sending it
twice the same as once. The server runs two at a time. The agent gives the marks in a `<score>` before its feedback (`MARKING` in `ask.py`), and the
`end` of the turn has them as `score`. A reply without possible marks is an error, never a 0.

### Formulas and code

Ask and the answer boxes write in a `<write-box>` (`write.js`). Its value is Markdown, with a formula
as `$LaTeX$` and code as a fenced block. Code has a picker (`picker.js`) for its language, which offers those of `LANGUAGES`; another can be typed after the backticks. [MathLive](https://mathlive.io) edits the formulas. A page
loads it, from `/_library/mathlive.js`, once it has one to show or write. Shiki colors the code of a named
language, in a worker (`/_library/shiki.js`) that starts with the first such code. Code with a line too long for its box gets a button
that wraps its lines or lets them scroll sideways (`codeWrap` in `assets/shared/content.js`), one choice for all
code, kept in the browser.

### Requests

Paths below start with `/_library/ask/`. POSTs require the Library's origin,
including the port, and use JSON except for photo and file uploads. Replies
use JSON with `{"error"}` on failure, except for streamed events and file
responses. Times are Unix seconds.

**Conversation summary**

- `id`, `title` (offered title, agent title or first question), `agent` and `from`.
- `at`, `model` and `effort` for the latest question.
- `aside` from the first question and `listed` if any question came from the panel or the student continued it there.
- `job` with `name`, `began`, `ended`, `doing` and `asks` for a job.
- `state` (`idle`, `running`, `queued` or `waiting` for a limit reset), `asks`
  (agent name while awaiting permission or a reply) and `resume` (time or 0).
- `asked` (number of events when the latest question was asked or its wait began),
  `done` (latest question answered) and `error` (why it failed).

**Endpoints**

- GET `agents` returns `{"agents": [{"id", "name", "installed", "usable", "reason"}, ...], "default"}`.
  The default is the last agent used if usable, else the first usable agent,
  else null. The local checks run together. An ACP agent may first report that
  sign-in is needed when it receives a question.
- GET `models?agent=<id>` returns `{"models": [{"id", "name", "about", "group", "efforts",
  "effort"}, ...], "current"}`, the models the agent lists, the one it uses by default, and each
  one's efforts and default effort. It starts the agent and asks no
  question. An agent that lists none gives an empty list.
- GET `files` returns `{"files": [{"path", "title", "about"}, ...]}`, the files of the
  current terms available to include in a question.
- GET `open?file=<path>` opens what a question is about: it leads to a file's page, and shows a file the
  student added or one in the Inbox. `#<heading>` after it scrolls a document to the heading with that id, and `#about=<selection>` to a passage.
- GET `conversations` returns `{"conversations": [...summaries]}`, newest first.
- POST `send` takes `{"c", "agent", "model", "effort", "text", "about": [{"path", "selection", "mark", "heading", "problem"}, ...]}`
  and returns `{"c", "state", "n"}`, where `n` is the number of the question's event. Set `c` to null for a new conversation, else its
  id. An existing conversation keeps its agent, and each question can have another model
  and effort; without them, the agent uses its default. Paths are relative to the compendium
  folder. The list, a selection, `mark`, the line of the review mark it quotes, `heading`, the id on the page of the heading it is about, and `problem`, the `{"number", "id"}` of the problem it is in, may be left out. A conversation another one offered also has
  `title`, and `from`: `{"c", "item"}`, the other's id and the row there. `"aside"` marks a question asked outside the panel: `answer` to check an answer, or one of the jobs (see "The agent's jobs"), which waits while another is under way. With `edit`, the number of
  a question's event, the text replaces that question and all after it, about the same files. The agent
  gets a new session that starts with what was said before. Files already changed stay as they are.
- POST `resume` takes `{"c"}`, a conversation whose last answer a used-up limit stopped, and
  returns `{}`. It continues 30 seconds after the limit resets, one conversation at a time and
  only while no other is being answered, or at once when that time has passed. Its last event
  holds the wait, so another question, `cancel` or deleting it ends the wait.
- POST `allow` takes `{"c", "id", "answer"}`, the id of an `allow` event and `once`, `always` or `no`, and
  returns `{}`, or status 409 when it was answered already.
- POST `answer` takes `{"c", "id", "answers", "about"}`, the id of an `asked` event, what the student answered
  to each of its questions and files as `send` takes them, and returns the same. An answer is `{"picked", "typed"}`,
  the numbers of the choices from 0 and the student's own words, both empty for a question left to the agent.
- POST `stop`, `delete` or `cancel` (of continuing after a limit) takes `{"c"}` and returns `{}`. Sending another question
  to a busy conversation or deleting it gets status 409. When the agent's copy could not be deleted, `delete` returns
  `{"left"}`, the agent's name.
- POST `end` takes `{"c"}` and deletes the conversation if it is temporary, a busy one once it has stopped.
- POST `reopen` takes `{"c", "agent", "model", "effort", "text", "about", "aside": "answer", "said"}` and returns `{"c"}`: the same
  conversation, or when it has ended, a new one that holds the question and `said`, the feedback. With `keep`, it joins Ask's.
- GET `events?c=<id>&after=<count>` sends server-sent events. Each message is
  `{"events": [...], "state"}`, first with the events after the count given
  (default 0), then with new events and changes of state. Its id is the total
  count, so EventSource resumes with `Last-Event-ID`. Without `c`, each message
  gives the whole list of summaries in `events`, and in `state` `idle` when all of them are, else `running`.
- POST `folder` takes `{"link"}`, a button's `data-link`, and opens its folder on
  the computer the Library runs on. It answers 409 unless an answer has that link and the file
  is there.
- POST `photo` takes a photo or PDF as its body and returns `{"photos"}`, the names it is kept
  under, or status 422 when it is neither. GET `photos/<name>` returns one, and POST `forget`
  with `{"photo"}` deletes it.
- POST `attach?file=<name>` takes a file as its body and returns `{"path"}`, for a question's `about`.
  POST `forget` with `{"file"}`, that path, deletes it unless a conversation has it.
- POST `render` takes `{"text", "writing"}` and returns `{"html"}`. It renders the answer
  so far as a document body, waiting for a fence or display formula to close, and with `writing`, for a tag and a
  question with choices too.
  It uses the document lock and diagram cache. A drawing that fails says so
  in place. An activity gets the same sandboxed frame as in a
  document. HTML other than a drawing or plain formatting shows as text, and a
  rendering failure gives the whole answer as text.
  Each answer gets its own ids. A link to a file by its URL-encoded path
  becomes a link to its Library page with the path in `data-file`. One to a file or folder the
  Library has no page for, inside the compendium folder or not, becomes a button with the
  folder's name in words in `data-folder` and its address in `data-link`, and one to a file that is not there loses its address. A `chats` fence becomes an
  element with the list in `data-chats`, and shows as code when it is not one.

Each event in a conversation has `at` and one of the following sets of fields.

| Fields | Meaning |
|---|---|
| `ask`, `agent`, `about` | question text, agent id, paths and selections; with `title` and `from` when another conversation offered it; with `aside` when asked outside the panel; with `queued` when it waits for other jobs; with `edit`, the number of the question it replaces, and all after it; with `given`, a digest of each part of a page that was sent with it (see "What comes with a question") |
| `session` | id to resume with this agent |
| `named` | the title its agent gave it |
| `text` | append to the answer |
| `step`, `title`, `state` | update the step with this id to `running`, `done` or `failed` |
| `allow`, `wants`, `what` | id of a question for the student: what the agent wants to do, in words, and the command or file; with `always`, what it can go on doing without asking, empty when the agent does not say |
| `allowed`, `answer` | the student's answer to it: `once`, `always` or `no` |
| `asked`, `questions` | id of questions the agent puts to the student: a list of `{"question", "options", "several"}`, an option being `{"label", "about"}` |
| `answered`, `answers`, `about` | the student's answers to them, a list of `{"question", "answer"}` with an empty answer for one left to the agent. An `ask` has `answers` when the agent had ended its turn with its questions |
| `started` | a job that waited has begun |
| `fix` | the practice files the agent was asked to fix |
| `limit` | `{"used", "minutes", "resetsAt"}`, percentage used, window length and reset time when reported |
| `end` | `done` or `stopped`; with `score`, the marks of an exam's answer; with `broken`, the practice files the Library still cannot show; with `transcribed` or `copied`, the files a job made |
| `error` | what went wrong, in place of `end`; with `resetsAt` when a used-up limit is why |
| `resume` | when the conversation continues by itself, or 0 when that was canceled |
| `given` | what a new session was sent of the pages, when the agent had lost the one before |
| `kept` | the student continued the check of an answer in Ask |

### Agents

Each agent decides which actions require approval and saves standing permissions
in its own settings. `Turn.allow` in `agents.py` waits for the student.
`permission` in `ask.js` displays requests above the input or, for jobs, in
the Inbox and job list. A dot on Ask or the Inbox tab flags pending requests
elsewhere. Answer checks refuse permission requests because nobody sees them.

Only turns in the Ask panel can prompt the student for clarification. `Turn.pose`
waits for the answers, and Ask shows the questions on the box, one at a time (`quizzing` in `ask.js`). Claude Code asks with its
AskUserQuestion tool, OpenCode and Antigravity with an ACP form (`elicitation/create`). Codex sends its questions with a
message and does not wait, so the answers are the student's next message.

A `compendium` command on its own never needs approval (`allowed_command`), apart from `setup`,
`upgrade`, `uninstall`, `serve` and `password`, which the instructions rule out for all agents, and the rules of
Claude Code and OpenCode too. The same goes for opening other conversations. The instructions also rule
out the web, except in a `degree` job.

- Claude Code (`claude`) runs `claude -p` with streaming JSON in its auto mode, and sends its questions
  on the same stream. It names the rules it would save. For Inbox and course transcription jobs it can also start
  subagents, which ask in the same way and run while it waits (`ask.SUBAGENTS`).
- Codex (`codex`) runs `codex app-server` over standard input and output, in its `workspace-write`
  sandbox. Its automatic reviewer decides on what goes beyond that, such as a commit, and the student
  on what the reviewer leaves.
- OpenCode (`opencode`) and Antigravity (`antigravity`) use the Agent Client Protocol, through
  `opencode acp` and `agy acp`. Antigravity runs in its auto mode. OpenCode has none and by default asks
  about nothing, so `OPENCODE_CONFIG_CONTENT` gives it rules: it asks before any command but a few that
  only look, and before going outside the compendium folder. An agent that ends its turn at a refusal
  is told to go on without it.

## Look

Every page (the Library's own, the documents, MCQ Practice and the page of an
original PDF) is made of the same parts. `assets/shared/tokens.css` holds the
fonts, the colors and the sizes, and `assets/shared/controls.css` the parts:
buttons, fields, tabs, disclosures, panels, dialogs, drawers and messages. A
page's own styles say where its parts stand and add what only it has.
The tabs of a page's sections (`.tabrow`) top a panel that holds the section shown (`.tabbed`). On a
phone, panels run to the edges of the screen, and what does not fit in a row goes to another.
`assets/shared/icon.html` is the icon of every page's tab, drawn as `docs/images/logo/mark.svg`.

- **Sizes** come from the tokens: text (`--fs-h1` to `--fs-fine`), the page's
  width and edges (`--page-max`, `--gutter`, `--page-top`), the space between
  sections, above and below a row and inside a panel (`--section`, `--row`,
  `--pad`), the height of controls (`--control`, `--control-s`), corners
  (`--r-s`, `--r`, `--r-l`) and shadows (`--shadow-pop`, `--shadow-dialog`). On a
  phone the spaces shrink in `tokens.css` alone. The body of a
  document has its own scale, which follows the reader's text size.
- **Weight:** 400 for text, 500 for controls, links and the titles of rows, 600
  for headings and for what is selected.
- **Color:** ink on paper, with the accent for links, progress and whatever is
  selected. Status has its own colors (`--green`, `--amber`, `--red`).
- **Where things open:** a choice or a question opens beside the control that was pressed for it
  (`assets/shared/near.js`, and the lists above Ask's box). What can't be undone asks first, with a red
  button and Cancel in focus. A dialog in the middle of the page is
  for work of its own, such as reviewing marks, or an enlarged drawing.
- **Motion:** what the user opens comes from where they asked for it in under a quarter of a second,
  and what a page draws again on its own stands still (`controls.css`, Motion). Longer effects are
  kept for a result, such as a round's circles filling in. None runs with reduced motion.
- **Undoing:** what a page can take back it offers with `offerUndo` (`undo.js`): a message at the
  foot of the page with Undo, whose border runs down with the time left, and Ctrl+Z. Undone, it
  offers the change before it.
- **Larger views:** a diagram, and a table that still scrolls once fitted, has a button
  (`document.LARGER`) that opens a copy of it in a dialog as large as the window allows
  (`assets/shared/content.js`), in documents, quizzes, exported pages and Ask's answers. There a
  diagram zooms as the scan does while checking a mark (`zoomable`).
- **Keys** are single characters that do nothing while the student types. `keys.html` lists those
  of the page (Ctrl+/); add a new one there. An MCQ bank lists its own in its Help.
- **Lists** are rows with a rule above each, not cards. Fields have a
  `--rule-strong` edge and panels a `--rule` one, as do the filter and the
  problem field over a document's contents, which stay quieter than the list.
- **Buttons** are a soft fill (`--fill`), and the main one of a page the accent. Those in rows,
  toolbars and panels are quiet, without a fill (`.btn-quiet`), and those that lead to Ask have an
  outline (`.btn-ask`).
- **Ask** is in the bar, about the page. A button elsewhere leads there only with what the bar
  cannot know: an answer given, a selection, files picked, or a question the agent left.
- **Under the mouse,** a control and a row inside a box take a wash, and a row of
  a page's own list turns its title to the accent.

The pages switch between light and dark with the theme the document pages save
(`compendium.theme` in `localStorage`).

## Files

In `src/compendium/library/`:

```
server.py           the server, `compendium serve`: routing
rendering.py        rendering documents, quizzes and pages of notes, and the cache
ask.py              Ask's conversations, their turns and rendering of answers
photos.py           the photos in answers
login.py            the password: sessions, signing in and its part of Settings; `compendium password`
setup_pages.py      setup's steps and its results
settings.py         Settings, with its parts studies.py, study_page.py, agents_page.py and calendar_page.py
forms.py            what pages with a form share, with pages/forms.js and forms.css
term_form.py        the form of a term, with pages/term.js; its changes are made by compendium/term_edit.py
readings.py         what an agent reads for a form while its page waits
give.py             the box that gives an agent a job, with pages/give.js
coursework.py       finding coursework in a folder of the student's
help_page.py        Help, from pages/help.md, with help.css and the example of a request, help-example.html and .md
reports.py          the reports of the agent's jobs
attachments.py      the student's own files in questions
addresses.py        the addresses, made from the term records
courses.py          what the compendium folder holds, as the pages show it
views.py            what every page is made of: its shell, the Ask panel, PDFs, and errors
home.py             the page of a term
course_page.py      a course's page
inbox_page.py       the Inbox page, and what it adds
run.py              how far a job of the agent is, with pages/run.js
schedule.py         the classes and events of the term's and a course's page
degree_pages.py     the Degree page and the planner
teaching.py         what a document or bank teaches, for its row on the course page
search.py           search
passages.py         the text of each source, for search and related material
related.py          the sources a document draws on, and the documents that draw on it
pages/plan.html     the planner's page and script
review.py           changing a transcript's source from its page
service.py          the Library as a service: units.py (systemd, Linux), launchd.py (macOS)
                    or startup.py (Windows), installed by `compendium setup`
status.py           whether the Library serves a compendium folder; `compendium url`
pages/page.html     the shell of the Library's own pages
pages/library.css   their styles
pages/bar.html      the bar of every page, and the styles of the trail
pages/menu.html     the menu, with the theme switch
pages/pdf.html      the page that shows an original PDF
pages/review.html   the review dialog put on a viewed transcript
pages/ask.html      the Ask panel, with its script ask.js, and its button ask-button.html
pages/answers.html  the answer boxes put on a viewed practice document
pages/write.js      the text field that takes formulas and code, with its styles write.css
pages/jobs.js       the list of the agent's jobs at the foot of a page, with jobs.css
pages/undo.js       offering to undo what a page did
pages/keys.html     the list of keyboard shortcuts
pages/welcome.html  the first page of setup
pages/pick.html     selecting files on a course page, to ask about or delete them
pages/home.js, tabs.js, course.js, inbox.js, inbox.html   what those pages do
pages/figures.html  the script put on a viewed document with diagrams left to draw
```

Rendering uses `document.py`, `bank.py`, their dependencies, `assets/` and
`skill/references/`.

## Behavior

- **Rendering.** Documents and banks render one at a time, as the embedded V8
  engine is not thread-safe, and a request's rendering goes before the
  background's. V8 draws `dot` diagrams too. The others are drawn in processes of
  their own (`artist.py`), up to `WORKERS` at a time (half the CPUs, from 2 to 4),
  which start when a diagram is to be drawn and end after `WORKERS_REST` (120)
  seconds without one, or with the server. The background uses all but one of
  them, which leaves one for the requests. A document's
  formulas go to KaTeX in one call.
- **Listing.** Course pages and the reports take a document's title, outline,
  summary, shortcuts and number of review marks from `Renderer.listed`. It reads the
  document with the code that renders it (`document.render_text` with `plain`), so a list
  shows the same headings and finds the same problems as the page. It colours no code,
  builds no activity and draws no diagram. Every formula still goes to KaTeX, as one that
  does not render is a problem. A diagram that failed is a problem once it has been drawn.
- **Rendering ahead.** On starting, the server loads V8 in the background. A
  document viewed with diagrams left to draw is then rendered, with all of them,
  into the cache in the background, the latest viewed first, so that it opens
  complete the next time.
- **Cache.** `server.py` picks the base directory from `--cache`, then systemd's
  `CACHE_DIRECTORY`, then `cache_folder()`. The latter uses `compendium` under
  `XDG_CACHE_HOME` or `~/.cache` and falls back to a user-specific temporary
  folder if necessary.

  `<cache>` is a subfolder keyed by compendium folder and rendering version.
  `cache_key` covers the package's code, `assets/` and `skill/references/`, and the
  versions of the packages in `RENDERING_PACKAGES`. At startup `remove_old_caches`
  removes older versions for this compendium folder only. Edits to `SKILL.md`
  reuse the cache.

  | Entry | Contents |
  |---|---|
  | `<cache>/<path of the source>.json.gz` | Rendered document JSON |
  | `<cache>/<path of the source>.list.json` | What the lists say of a document |
  | `<cache>/<path of the bank>.html.gz` | Quiz page without the bar and trail |
  | `<cache>/<path of the PDF>.p<N>.jpg` | Viewed PDF page |
  | `<cache>/<path of the original>.thumb.jpg` | PDF thumbnail |
  | `<cache>/_figures/<key>.json` | Diagram |

  A document's entries hold the version of the source they were made from, a hash of its
  contents, and are used while the source has that version. The entry of a quiz or a
  picture must be newer than its source. Stamping it one nanosecond past
  the source timestamp makes it stale if the source changes during rendering.
  The background removes entries whose sources disappeared when the server starts and
  every `CLEAN_EVERY` (24 hours) after that. Diagrams have no
  source path and stay until the cache directory goes.

  Under `cache_folder()`, `matplotlib/` holds the font list by default and
  `diagram-fonts/` holds fonts generated once from the page fonts for all
  builds. Deleting the cache loses no coursework. A running server can serve
  uncached pages until it exits. systemd recreates its cache directory on
  the next start.
- **What a page may load.** A document page's Content-Security-Policy allows its
  own inline styles and scripts, those from the Library (MathLive), images and fonts from the Library or embedded,
  and requests to the Library alone, which the review tools and Ask make. An MCQ page may make
  them only while the Library's bar is on it. An activity's
  frame (`srcdoc`) is under that policy and its own (`activity-frame.html`),
  which forbids every request, and its sandbox gives it an opaque origin, so it
  reaches neither the page nor the Library.
- **Starting and stopping.** On Linux, started by systemd with sockets, the server serves them
  and exits after `site.idle_minutes` without a request, once no turn is
  running and no conversation waits to continue. The next request starts it again.
- **Addresses it answers.** It listens on loopback only (the socket units bind
  `127.0.0.1` and `[::1]`) and refuses, with status 421 (403 for Ask), any request whose `Host`
  names another host than `site.address` does. The port is not compared, so
  a reverse proxy may answer at the address and forward to the Library's port. No other site may show a page in a frame.
- **Settings.** `site.address`, `site.port` and `site.idle_minutes` from
  `<data>/.compendium/config.yaml`, read with `config.py`, defaulting to
  `http://localhost:<port>`, `8642` and `10`. A config with problems is
  reported and the defaults are used. While its problems leave the folder names
  unknown, as when it is not valid YAML, every page shows them instead, with status
  422, until the file is fixed. Under socket activation the port is the socket's.

## Running it for testing

`compendium serve` uses the compendium folder containing the working directory
or the folder named by `--data`. Without socket activation it listens on
`127.0.0.1` and `::1` until stopped, even when idle. It answers at `site.address`
or, by default, `localhost`.

```sh
uv run compendium serve --data <data dir> --port 18642 --cache <scratch dir>
# open http://localhost:18642/
```

Socket activation and idle exit can be tried without installing anything:

```sh
systemd-socket-activate -l 127.0.0.1:18643 -l '[::1]:18643' \
    .venv/bin/compendium serve --data <data dir> --cache <scratch dir>
```

Its tests:

```sh
uv run python -m unittest tests.test_library tests.test_degree_pages tests.test_numeric tests.test_ask tests.test_password \
    tests.test_forms tests.test_term_form tests.test_study tests.test_setup_pages
```

## Installing

`compendium setup <compendium folder>` installs the Library as a service of the user's own
account (`service.py`), with `<exe>` the `compendium` command by a path that stays the
same across upgrades (in uv's bin folder), `<data>` the compendium folder (absolute) and
`<port>` its `site.port`. Each compendium folder has a service and a port of its own, and the
installed services are the only record of which folder has which port. A folder whose config
sets no port gets the first free one from 8642. After a change of `site.port`, setup replaces
the folder's service. Without a folder, setup updates every service and removes those whose
folder is gone. Then `/_library/info` on the port must have the key of `<data>` (`status.py`), which
`compendium url` and the health check ask the same way.

- **macOS** (`launchd.py`): the launch agent `compendium-<port>` in
  `~/Library/LaunchAgents/`, which starts the server at login and again if it fails.
  macOS asks the user before it may read a compendium folder in Documents, Desktop,
  Downloads or iCloud Drive.
- **Windows** (`startup.py`): the value `compendium-<port>` in the user's `Run` key,
  which starts the server at login with `pythonw.exe`, without a window. The running
  server keeps the package's files open, so `compendium upgrade` stops every one and prints the
  commands that finish the upgrade.
- **Linux** (`units.py`): the systemd user units `compendium-<port>.socket` and
  `compendium-<port>.service` in `~/.config/systemd/user/`. The socket listens on
  `<port>`; the service runs `<exe> serve --port <port> --data <data>`. Applying them is
  `systemctl --user daemon-reload` when a unit changed, then `systemctl --user stop
  compendium-<port>.service`, so that the next request runs the code installed now,
  `systemctl --user enable compendium-<port>.socket`, and a restart of the socket when a
  unit changed.

On macOS and Windows the server does not exit when idle. Its
messages go to `library-<port>.log` in the cache folder.

The server looks for the agents and `gh` on its PATH, which on Linux and macOS starts as that
of the shell that ran setup, and on Windows as that of the login. When one is not
there, `programs.py` adds the folders a terminal opened now would have to the server's PATH, so that a program
installed since is found without a restart: on Linux and macOS as the user's shell (`SHELL`) prints
them, at most every 15 seconds, and on Windows from the registry.

Nothing here needs root. A port below 1024 works only where the system lets
users bind it (`net.ipv4.ip_unprivileged_port_start`).

On every system the server runs without a sandbox so its child agents can reach
the network and their settings in the home folder. Keep the Library local to
the student's computer, or set a password where others can reach it. Python in a
diagram runs in a separate process under the guard in `artist.py`. The guard
refuses ordinary attempts to use files, the internet and other programs.
Deliberately hostile Python may get past it.
