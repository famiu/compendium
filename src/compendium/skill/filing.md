# Filing

`Inbox/` holds whatever the user dropped there: class notes in any format, slides, handouts, alone or in folders. File each file where it belongs, by what it holds:

- **Class notes**, the user's own or someone else's, go to `<Course Folder>/Class Notes/Originals/`, as `<YYYY-MM-DD>[_Name].<ext>` for notes of a class. Notes without class dates that go by something else, such as a module, chapter, week or lecture number, or one lecture's slides with the user's writing on them, are named by that as they or the course name it: `<topic>[_Name].<ext>`, as in `Module 3.pdf`, `Week 2.pdf` or `Lecture 5.pdf`.
- **Course materials**, what the teacher issued (slides, handouts, problem sheets, past questions, a lecture's captions), go to `<Course Folder>/Materials/Originals/` under their own names, in the subfolder where the course's others like them are.
- **Course materials the user wrote on**, such as slides with their notes in the margins, are class notes: file them as those, whole, with everything printed on them. File a copy under its own name in `Materials/Originals/` too, unless the same material is there already, with or without the writing. When the writing is the teacher's, as in slides put online after the class, they are course materials alone. Whose it is shows in the hand of the user's other notes and in what it says; when nothing settles it, leave the file in `Inbox/` and ask in the report.
- **Anything else** stays where it is. Report it, with where it could go.

Begin with `compendium inbox start`, which lists the files of this batch. When the user asks for only some of the files in `Inbox/`, give it those, as `compendium inbox start <file>...`, and leave the others as they are. As soon as a file of it is finished, record it, and the user sees it on the site: `compendium inbox done <file> <filed path>...` once everything in it is filed, which removes the Inbox copy unless it changed after the batch began, or `compendium inbox left <file> "<reason>"` when it stays, with the question that settles it.

If nothing qualifies, say so and still check for unexpected dates in step 4.

Use `compendium source show <scratch dir> <files>` for PDFs, photos and Office files. It writes images and available text. Office page images need LibreOffice. Without it, only `.pptx` and `.docx` yield text and pictures. Read text files directly. File notes with `compendium source file`, which leaves the source in place, checks the copy and never overwrites; a material is moved as it is, unless it is photos of a document's pages, never over a file that is there.

## Notes in one or several files

The file name, or the folder it is in, may identify the course (e.g. `Chemistry 2`), may give the class date (`Chemistry 2 2030-03-05.pdf`), and may end in `_External_<Name>` or `_External` for someone else's notes. Those are filed as `<YYYY-MM-DD>_<Name>.pdf` or `<YYYY-MM-DD>_External.pdf`, next to the user's own.

Photos of pages (`.jpg`, `.jpeg`, `.png`, `.heic`, `.webp`, in any case) are filed as one PDF per class, or for course materials one per document, named by its title: `compendium source file <destination>.pdf <photos in page order>`. Treat matching names with trailing page numbers (`Chemistry 2 1.jpg`, `Chemistry 2 2.jpg`) as one set in that order unless the pages show otherwise. For photos named by a camera, take the classes and the page order from what the pages show, and the order they were taken in.

Pay attention to how `Inbox/` is organized: files in a folder may be the pages of one document, or belong to the same course. Photos in a folder may be in any order, whatever their names say: look at every photo and order the pages by their dates and page numbers, how the content runs on from one page to the next, and the writing that shows through from the other side. Two photos of the same page are one page: use the clearer. When two orders are equally plausible, or a page seems to be missing, say so in the report.

Give a photo that is sideways or upside down `--turn`, and one with much besides the page `--crop`, leaving a margin around the page (`compendium source file --help`). Then look at each page of the PDF beside its photo: it must be upright and hold everything written on the page.

Files of the same class in different formats, such as a typed page and a photo of a diagram, get the same name before their extension: they are one set of notes with one transcript.

## Judgment

Flag questions immediately, continue with the other files and ask unresolved questions in the report. Act on your best reading and report your judgment calls. Stop only where there is no safe action.

- **Course:** match the filename against the course names in `Term.yaml` and their folders, allowing for abbreviations and number or format differences; without a name to go by, take the course from what the file holds. Theory or lab follows the page header when it says. If two folders are equally plausible, or none is, leave the file untouched.
- **Date in the filename:** a `YYYY-MM-DD` date in the filename is the class's date and is used before the page header. A file holding several classes takes each class's date from its header (Splitting).
- **Date:** if the header is unclear, show the page at a higher `--dpi` and check the other pages. If it is still unreadable, or falls outside the term, leave the file untouched. Never invent a date. When two readings are plausible, the course's classes around those dates (`compendium term classes <term dir> --course <CODE> --from <date> --to <date>`) may decide between them.
- **No date:** notes that go by a module, chapter, week or lecture number keep that name, unless the course's other notes go by date and the evidence below gives theirs. Other notes without a date are dated only from evidence that fits exactly one class of the course: the day a photo was taken (`source show` prints it), a weekday together with other evidence of the week, a lecture number that the materials or `Term.yaml` tie to a date, notes of the classes before and after that leave only one place for it. Counting classes up to a lecture number is not evidence: lectures and classes rarely match one to one. The report says what the date rests on. When several classes fit, file the notes under their title as a topic (leaving out `_` and what a file name cannot hold), and ask in the report which of those classes they are of. Without a title, leave the file untouched and ask.
- **Unexpected date:** a date on which `compendium term classes` lists no class for the course may be a misread or an unrecorded extra class. File it if the reading is clear, and flag it in the report.
- **Several classes that day:** a course's notes of one day are one set and cover all its classes that day. When they seem to cover only one of them, say so in the report.

## Notes that are filed already

Before filing a PDF or photos, run `compendium source match <files> <Course Folder>/Class Notes/Originals`, which says page by page what is filed already: a notebook is often exported again whole after each class.

- **Every page is the same as a filed one or part of one:** a duplicate. File nothing; check that the filed classes have their transcripts and that those hold these pages, then record the source as done, with the filed ones as what it became.
- **Some pages are new:** file only those, each class's pages as "Splitting" says.
- **The class already has a PDF** (a page the match says adds to a filed one, or more pages of that class or day): `compendium source add <filed>.pdf <file> [--pages <pages>]`. It keeps everything filed. The pages it changed or added are transcribed into the class's transcript, which keeps the rest as it is.
- **Typed notes:** compare the text. The filed file is replaced only when the new one holds everything it does and more; then update its transcript with what is new.
- **Otherwise**, as when the new version lacks something the filed one has, change nothing, leave the file in `Inbox/` and ask in the report.

When the user says which class notes filed under a title are of, rename the filed notes and their transcript to its date, and change the transcript's `title`, `date` and `source` to match. When that class has notes already, add these to them as above instead.

A material whose name is taken: when the two are the same file, record the source as done. Otherwise leave it in `Inbox/` and ask whether it replaces the filed one.

## Steps

1. **Date and type:** look at every page and read the headers (date, and theory/lab if present), checking each whole page and ignoring crossed-out headers. If the file holds more than one class, split it (below).
2. **File** it to its destination, creating the folder if needed.
3. **Record the source as done** (`compendium inbox done`), which deletes it, only after everything in it is filed, and, where pages or text were added to notes that already have a transcript, after that transcript is updated. Until then the source stays, so a failed run is safe to repeat.
4. **Dates:** run `compendium term check <term dir>`, which warns of notes dated on a day with no class. Do not ask about classes without notes.
5. **Report** (below).

## Report

- **Filed:** source -> destination, date or topic.
- **Judgment calls**, including dates flagged as unexpected, what the date of undated notes rests on, undated pages kept with the class before them, and the page order of each folder of photos.
- **Filed without a date** though they are of one class: the title, and the classes they may be of, as a question.
- **Left in the Inbox**, with the reason, and the question that settles it, as recorded with `compendium inbox left`.
- **Materials:** the originals `compendium materials <term dir>` lists as unconverted or stale. Offer to convert them (`<skill>/materials.md`): a request to process files does not ask for this. Convert them unasked only when the user's `AGENTS.md` says to process new files without asking.
- **Filed paths:** end with the absolute path of every file filed this run, grouped by destination folder. Omit duplicates and files left untouched.

## Splitting

A PDF holding several classes (dates, topics, or theory and lab) is split into one file per class:

1. A class can start mid-page. A headerless page belongs to the previous class, unless rule 2 makes it another's. A page shared by two classes goes in both.
2. In notes that date only some classes, a part without a date is another class's only when both of these hold. Date or name it as "No date" under Judgment says.
   - It starts as a class does: with a lecture number, words such as `second class`, or a title of its own at the top of a page. A change of topic alone is no start.
   - `compendium term classes` lists a class of the course that has no notes, here or filed, between the dates before and after the part, or after the last date.

   A part that fails either belongs to the previous class. When you cannot tell whether one holds, keep the part with the previous class and say so in the report, with its pages and why.
3. Verify dates are in order and within the term. A header that is unreadable, or a date outside the term, follows the Date rule under Judgment (leave the source untouched). Report out-of-sequence dates.
4. File each class's pages with `compendium source file <destination>.pdf <file> --pages <pages>`, keeping the author suffix on every piece.
5. Record the source as done only after every page appears in a split or was filed already, and the split page total equals the pages to file plus the shared ones.
6. Report a table of source, page range, date or topic, destination, with shared pages marked.

A typed document holding several classes, such as one that grows all term, is split by its text: each class's part goes to `<YYYY-MM-DD>.md`, or the topic's name, copied word for word by a command or script and never retyped, and its pictures, which `source show` writes out, to a PDF of the same name. The document itself then moves to `Class Notes/Originals/Whole/<today's date> <its name>`, as it came. When it comes again, only the classes that are new, or that hold more than their filed part, are filed.

## Sorting only

Sorting puts each file in its course and leaves what takes longer until the notes are transcribed. All of the above holds, except:

- Look at a file only as far as it takes to tell its course, whether it is class notes or a material, and whose the writing is: its name and folder first, then a page or two.
- Class notes with the class's date in the filename are filed under it. Others are filed whole under their own name, `<name>[_Name].<ext>`, without reading their dates or splitting them.
- Photos of pages are the exception: their files are the pages of a document, so group, order and turn them as above and file one PDF for each set, under the date when the pages show one.
- A file that adds pages or text to notes that have a transcript stays in `Inbox/`, with the reason that it has to be transcribed too.
- Skip the date check in step 4. Do not list materials without a text version.

## Notes that were only sorted

Notes of classes that were sorted without their dates are dated and split before they are transcribed. The filed file is then the source: find the dates as "Judgment" says and file its pages as "Steps" and "Splitting" say, next to it, with `compendium source file`. Delete it once every page of it is in a file of its class. When those rules give neither a date nor a name, leave the file as it is, transcribe nothing of it, and ask in the report. Notes that go by something other than the date keep their name, or get their topic's when it says nothing, such as `scan0012`.
