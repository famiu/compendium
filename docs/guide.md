# Guide

New to Compendium? Start with the [README](../README.md).

Setup creates *your compendium*, a folder for your coursework. Open your agent there or
in any subfolder. It can run the commands and edit the files for you.

- [Choosing an agent](#choosing-an-agent)
- [Setup](#setup), [new files](#new-files), [class notes](#class-notes) and
  [course materials](#course-materials)
- [Course facts](#course-facts), [courses and grades](#courses-and-grades) and the
  [calendar](#calendar)
- [Compendium in your browser](#compendium-in-your-browser) and [studying](#studying)
- [Using it elsewhere](#using-it-elsewhere)

## Choosing an agent

Choose Claude Code, Codex, OpenCode or Antigravity to use **Ask** inside Compendium.
Other agents that support skills, such as Cursor and GitHub Copilot, can work directly
in your compendium.

Most agents require a paid plan or limit usage. Transcribing a whole term of notes
can use much of your allowance.

OpenCode offers free models without an account. Type `/models` and choose
DeepSeek V4.1 Flash Free, which can read photos of your notes. Expect a few jobs
before you hit the limit and have to wait a few hours.

If you use a cloud model, its provider receives what it reads, including your notes, slides, dates
and grades. Some of OpenCode's free models may train on it. Check the agent's privacy
settings and your university's rules on AI and sharing course files. Compendium itself has
no accounts, remote server or tracking.

### Using a model on your own computer

OpenCode can use a model that runs on your computer, through Ollama, LM Studio or llama.cpp.
It's free, and your notes stay with you. Ask your agent to set it up, then choose the model in
Ask. Small models can answer questions about your notes, but larger ones are much better at
transcribing handwriting and making quizzes.

### Paying with an API key

Some agents can use an API key instead of a subscription. You pay for what you use, so set a
spending limit with the provider first.

## Setup

When you first open Compendium, enter your university and courses. You can add a photo
of your timetable or paste it as text. Check the courses your agent fills in and correct
any mistakes.

You can then describe how you study, set up your degree page, have your agent find
earlier coursework and get the calendar on your phone. Skip any of these steps and
come back later. If you close the page, setup resumes where you left off.

Without one of the four agents above, Compendium still keeps your notes, courses and calendar, but Ask
and everything else that needs an agent is left out.

To make changes later, open **Settings** in the top right menu.

- **Your studies** covers your university, program, time zone and date format. Set the
  word your university uses for a term, such as quarter or trimester. Compendium uses
  that word in its menus.
- **How you study** asks how you take notes, like things explained and prepare for exams,
  and what your agents should always or never do. Your agent turns your answers into
  instructions that all your agents follow. Edit them here, or tell your agent what to change.
- **Agents** shows which agents are ready and how to set up the others.

### Where your coursework goes

- `AGENTS.md` tells agents how your university does things, where to find course
  information, how you like to study and which folders to leave alone. Keep the
  first line, which setup wrote: it points agents to the Compendium skill, their
  instructions for handling your coursework.
- `.compendium/config.yaml` holds settings for the tools. Every setting is optional.
  [`config.schema.json`](../src/compendium/skill/references/config.schema.json) lists
  them and their defaults. After changing the `site` settings, ask your agent to run
  `compendium setup` or run it yourself.

### Coursework you already have

During setup, tell your agent where you keep your notes and slides. You can also
choose **Let your agent pick it out** in **Inbox** when no files are waiting and no
Inbox job is running. Other files can share that folder. Your agent copies only
coursework, lists each copy in a report and leaves the folder unchanged. You can
then request transcription one course at a time (see "Class notes").

### What gets installed

The only program Compendium needs is [uv](https://docs.astral.sh/uv/), which installs and
updates Python programs. It installs the `compendium` command and the skill together.

Setup links the skill into `~/.agents/skills` and, if you have it, `~/.claude/skills`.
On Windows, setup puts a copy there and replaces it on each update. If your agent looks
elsewhere, it can link to the folder that `compendium skill-path` prints.

These extras are optional.

- LibreOffice lets agents see the layout of Office files when there's no PDF.
  Without it, agents can still read text and pictures in `.docx` and `.pptx` files.
- A calendar that updates automatically needs a GitHub account and the GitHub CLI (`gh`).
- To keep a history of changes to your coursework's text files, you need git.

### Installing by hand

With uv installed, run the following commands.

```sh
uv tool install https://github.com/famiu/compendium/releases/latest/download/compendium.tar.gz
compendium setup ~/University     # asks what it needs; compendium setup --help lists it
```

Open the address it prints. Compendium takes you through the rest.

### Updates and troubleshooting

Ask your agent to update Compendium or run `compendium upgrade` to get the latest
[release](https://github.com/famiu/compendium/releases).

If something stops working, ask your agent to check Compendium. It runs `compendium doctor`
and fixes the problems it finds.

To remove Compendium, run `compendium uninstall`, then `uv tool uninstall compendium`.
Your compendium stays as it is.

## New files

Drag notes, slides, handouts or problem sheets onto **Inbox**, or use **Add files**
or **Add folder**. Choose what your agent should do.

- Choose **Sort and transcribe** to have your agent file your class notes and
  course materials and transcribe the notes.
- Choose **Sort only** to have your agent file what it can. You can request
  transcription later on each course page.

You can also put files in `Inbox/` in your compendium and ask your agent to process them.

If your agent can't place a file, it leaves it in **Inbox** until you answer. The
report lists what went into each course, what stayed in **Inbox** and why, and
anything your agent wants you to know or check. Open **Reports** in the top right
menu for earlier reports and reports from course pages.

To process just a few files, press **Select**, choose the files and press either button.
To select a range in any list, select one end, then hold `Shift` and click the other
end. On a phone, press and hold the other end.

**Inbox** shows each file's progress. You can queue more files or a course's notes.
Your agent starts each job when the previous one finishes. If you reach your plan's
limit and your agent gives a reset time, the job resumes automatically after that time.

On other pages, the button at the bottom right shows the job count. Press it to see
the jobs, stop one or open a finished job's report.

**Inbox** starts with the model you use in **Ask**. To switch, click the model beside
the sorting buttons. **Inbox** remembers your choice.

You can add PDFs, photos, Word and PowerPoint files, plain text and other formats.
For audio or video, provide captions or a transcript. Your agent can't process
the recording itself.

It helps to include the course in the file name and, for notes, the class date
(`Chemistry 2 2030-03-05.pdf`).

If something you ask for needs a file that's still waiting there, your agent tells you first.
To have it process new files without asking, tell it once.

## Class notes

Scans, photos, typed notes and exports from a notebook app all work. You can keep one
file per class or per topic. If you export the whole notebook after each class, your
agent files only what's new.

Number photos from the same class in page order (`Chemistry 2 1.jpg`, `Chemistry 2 2.jpg`).
For someone else's notes, end the file name with `_External_<Name>`. For photos in
no particular order, such as ones from a chat, name a folder that way instead
(`Chemistry 2_External_Sam`). Your agent works out the page order.

Your agent keeps the originals in the course's `Class Notes/Originals/`, transcribes them
into `Class Notes/Transcribed/` and records quiz dates, deadlines and other course details.
These transcribed notes are the agent's record of what you covered in class, as brief as your own.
Study from the material you ask your agent to make (see "Studying").

If notes are filed but not transcribed, such as those of an older course, a box in the course's
**Notes** tab lists them. Press **Transcribe** there to have your agent do them all. This can use
much of your plan, so it starts only when you ask.

To see which classes you haven't added notes for, open **Notes to add** on the Inbox page.
Click ⋯ beside a class, then choose
**Missed** if you weren't there, **Nothing to note** if the class covered nothing
new, or **Ignore** if you won't be adding any notes for it. The classes you missed have their
own tab, **Missed classes**, where each stays until you add someone else's notes for it or choose **Ignore**.
To change several at once, press **Select**, or hold a class on a phone, pick them and press ⋯.
To undo any of these, click **Undo** in the message that appears, or press `Ctrl` + `Z`, before
its border runs out.

You can also tell your agent you missed a class. Add someone else's notes at any
time. Your agent names the transcribed notes after the writer, uses your course's
notation, checks the writer's work and marks any corrections.

### Notes on the slides

If you write on your teacher's slides or handouts, add the file with your writing on it. Your
agent transcribes only what you wrote, with the slide each part is about, and files the slides
themselves with the course materials.

### Leaving requests in your notes

If you don't have time to copy a circuit, write `[@add: the circuit from the slides]`
where it belongs. A plain `[@add]` works when the surrounding notes make it clear
what's missing. You can also put it after an unfinished solution, derivation or diagram
to have your agent finish it.

Your agent copies what it can from course materials or earlier notes and adapts it to
your course's conventions. If it can't find the item, it tries to work it out using
methods taught by that class. To allow only a copy, write `[@add: exactly as on the slides]`.

Use `[@note: …]` to explain how to read the notes around it. You can say which symbol
you meant, point out that part of the work is yours or give permission to correct it.

A box in the transcribed notes shows what your agent added, how it did it and where it came
from. If it can't fill a request, it leaves a place to check explaining why. You can make
the same requests in chat after your agent has transcribed the notes.

### Places to check

Your agent also marks a place when it isn't sure what you wrote. Click the mark
to see the original page. The mark and the text around it appear below the page,
where you can edit the transcribed notes. Look under "Places to check" in the contents for
marks in diagrams.

**Save** keeps your correction and leaves the mark in place. **Resolve** saves any
correction and removes the mark. To reverse the last **Resolve**, click **Undo** in
the message at the bottom of the page.

Press **Ask** to have your agent check or fix a marked passage. To ask about several
at once, select them under **Places to check**.

## Course materials

Your teacher's slides, handouts, problem sheets, outlines and past questions go in the
course's `Materials/Originals/`. Let your agent file them from the Inbox or put them
there yourself in folders you name.

Ask for text versions of the files you want agents to use. PDFs work best. For slides
and Word files, installing LibreOffice helps preserve more of the original.

Your agent copies the text page by page or slide by slide. It redraws diagrams
where possible and describes other figures that carry information.
It saves the result under `Materials/Transcribed/` with the same folder structure and
file name, changing the extension to `.md`. Agents can then use and cite the material
even when they don't have the original.

If an original moves or changes, your agent tells you when it processes new files. Ask it
to update the text version.

## Course facts

Tell your agent when something changes. Try "the quiz moved to Thursday", "Monday's
class is canceled" or "I'm dropping this course".

To edit courses or class times yourself, press the term name on the home page.
Choose **Edit** for the term you want or **New** for the next one. For example, if
your university uses quarters, look for **Edit quarter** or **New quarter**. A time
change can apply from a particular date or for the whole term. Renaming a course
keeps its notes and materials.

Tell your agent about course rules and arrangements too. Try "My lab group is 3,"
"The teacher wants units on every answer" or "Quizzes are 15% of the grade."

Ask "what's coming up?" to see exams, assessments and deadlines, including tentative dates.
Tell your agent anything you want to see with an event, such as what to bring. It shows under the
event in Compendium and in your calendar.

## Courses and grades

To set up your degree, open **Degree** and add your transcript, or your university's published
curriculum as a file or link. When results come out, press **Update degree/grades** there, or tell your agent
your grades. For terms before you started using Compendium, the courses and grades are enough. Your
agent uses these records and the curriculum, which it copies into `Curriculum.yaml` in your compendium.

Ask "what can I take next term?" to see which courses you can take, which depend
on your current courses and what's blocking the rest. For one course, try "what does
Machine Learning need?" Your agent won't know which courses are on offer or fit your
timetable, so tell it if you want advice on that.

Once you choose a major or minor, your agent records it in `Degree.yaml`. Until then,
courses only for that major or minor appear as blocked.

You can also ask "how many credits do I have left?" or "what's my CGPA?" Compendium
uses points for letter grades. For numerical grades such as percentages, marks out
of 20 or grades from 1.0 to 5.0, it gives averages instead of a GPA.

Tell your agent whether your university counts the latest grade, the best grade or
all attempts when you retake a course. If it has no policy to go by, it will ask.

Compendium can't apply every rule, such as how your university weights each year to
decide your degree class. Put those in `AGENTS.md`.

## Calendar

Open **Settings**, then **Calendar**, and turn it on. It shows what's missing, if anything, and then an
address to subscribe to in your calendar app. The calendar updates whenever you or your agent change your
courses, exams or deadlines. Anyone who has the address can see it, so keep it to yourself.

If you don't have a GitHub account, ask for a calendar file and import it into your app.
You'll need to do that again after each change.

Tentative events say so in the title. You choose when to be reminded on the same page.

## Compendium in your browser

Open the address `compendium setup` gave you, usually `http://localhost:8642/`. By default, only
your computer can open Compendium. On your phone you can use the calendar and exported files.

### Finding a class or a passage

The home page shows your courses and what's left today. Once today's schedule ends,
it shows the next day with a class or event within 60 days. **Coming up** lists
events for the following two weeks. Expand **Classes in the next week** for classes
within a week of today. Press the term name to open an earlier term.

Open a course to see its next date, its guides and practice, its materials, what each class
covered and the course's `Course.md`. The **Materials** tab marks items added in the
past week as new. Select a name to open the PDF or another available copy. Choose
**Text** for a text version when available. Each class's transcribed notes link to
the original notes, materials on the same topics and the classes before and after it.

To find a passage, open **Search** with the magnifying glass or `/`. It searches all your
class notes, text versions of course materials and practice material. Pick a result to
go straight to the passage. Before you type, it lists your newest files.

### Asking your agent

Press **Ask** to ask a question or request study material. A new conversation on
a course page or in a file includes that page. To narrow the question, press the
speech bubble beside a problem or section heading, select a passage or ask about
a quiz answer you got wrong.

Pick files with **Select** on a course page or **Add** in the panel. Use the paperclip
for a file on your computer, such as a photo or PDF. It stays with the conversation.
Ask your agent to file it if you want it in your coursework.

Drag the panel's left edge to resize it. Double-click the edge to restore the usual
width. The corner button expands the panel to fill the page.

Some documents, such as a study plan, have requests you can press, each with a speech bubble. Pressing one
opens Ask with the request written in. You can change it before you send it.

Answers can include formulas and drawings. To check that you understood something,
ask for a quick question, pick a choice and press **Check**. For more questions, ask
for a quiz. Your agent links to any guide or quiz it makes.

You can close the page or start another conversation while your agent works. A dot
on **Ask** pulses while you wait and stays lit until you open the answer. Press the
clock to see earlier conversations. Deleting one there also deletes your agent's own copy of it.

For a lot of work at once, such as review material for every final, describe it all in one
conversation. Your agent answers with a list of conversations, one for each piece. Click one to
read or change its prompt and send it, or press **Start all**.

Ask uses Claude Code, Codex, OpenCode or Antigravity, whichever you have installed and
signed in to on this computer, and counts toward that plan's limits. The question box shows
the model that will answer: click it to choose another model or agent, or how much effort it
puts in. New conversations start with the model you last chose.

Your agent may ask before it does something, such as running a command or opening a file outside your
compendium. Allow only what you'd expect it to need. The arrow beside **Allow once** lets it do
the same from then on without asking, if your agent supports that. OpenCode asks the most; the others
decide for themselves what's safe enough.

It may also ask you something first, such as which exam a study guide is for. Pick from its choices or type
your own answer, or press **Skip** to leave it to the agent.

If your plan's limit stops an answer and the agent says when it resets, press **Resume at
reset** and it goes on by itself. If your computer is off or asleep then, it goes on the
next time you open Compendium.

### Checking your answers

For a written problem in a guide or problem set, type your answer or use the paperclip
to attach photos or a PDF of your work. Press **Check**. You can do this in a mock
exam in **Practice** mode too.

Your agent compares your answer with the solution and what your course taught.
It tells you what's right, where you went wrong and, for problems with marks, about
how many you'd earn. Tell your agent once about any special grading rules, such as
losing marks for missing units. It records them for the course and applies them
when checking your answers.

A question with choices, or one that asks for a number, is checked right there, without an agent:
pick your answer and press **Check**. If a choice is wrong, you're told which one is right and,
where your agent wrote it down, why the others are not.

Improve a written answer and check again, or press **Continue in Ask** to talk about it. To have
another model check your answers, press its name beside **Check**. Changing this model leaves your model in **Ask** unchanged. **Clear feedback** removes
the feedback, and the next check starts over without your earlier attempts.

The conversation behind a check is deleted a week after you last used it, or 30 days for an exam answer. Your answer and its
feedback stay on the page, and you can still check again or continue in Ask. Conversations you continued in Ask stay until you delete them.

### Taking a mock exam

Ask your agent for a mock exam and say how long it should be. Its problems stay hidden until
you press **Start exam**, and then the clock runs, even if you close the page. **Practice** opens the
same problems without a clock, so you can check them one by one.

Choose the model for written answers before you start. If the exam has written
questions, press **Finish writing** to stop early. When you stop or time runs out,
your answers are locked. You can still add photos of your work for as long as
you need. Press **Submit** to have the whole exam marked. For exams with only
choices and numbers, use **Submit** to finish.

Compendium checks choices and numbers immediately. Your agent marks each written
answer in a separate conversation. Open it with **Continue in Ask**. If an answer
can't be marked, the total excludes it. Press **Try again** beside that problem to
have it marked.

Written answers count toward your plan's limits. To stop without having anything marked, press **Quit**.
Your answers stay in **Practice**. **Take it again** clears them and starts over.

An exam in a page you exported works offline, but only marks choices and numbers.

### Writing formulas and code

Use these shortcuts in your answers and in **Ask**.

- **Formula:** press the √x button or Alt+=, or type `$$`. `/` makes a fraction, `^` a power and
  `_` an index, and Enter takes you back to your text. To keep `$$` as text, press Backspace.
- **Code:** press the `<>` button, or type ```` ``` ```` and press Enter, with a language after it if you
  like: ```` ```python ````. Click the language at the top of the code to choose or change it. The down arrow
  takes you back to your text.

### Reading and sharing

In a document, press `[` to open or close Contents and `]` for Related material when
available. The menu at the top right changes the text size and the theme, and has **Help**. Diagrams, and tables too wide for the page,
have a button at the top right that opens them larger. There you can zoom a diagram by scrolling or
pinching, and drag it around.

Press `/` to search and `?` to ask. When you've selected text in a document, `?` asks about
it. Press `Ctrl` + `/` (`⌘` + `/` on a Mac) to see every shortcut of the page you're on.

The first page offers to take you back to where you left off reading.

When you copy a passage, you keep its formatting as Markdown and its equations as
LaTeX.

**Export** saves a document or quiz as an HTML file you can open offline, with its interactive figures.
You can also ask your agent for a copy, which it saves in your Downloads folder unless you
name another.

### Practice

Your browser saves your progress in a quiz by its address. Moving or renaming the quiz
resets your progress. Back it up from the page's menu. To change a question, ask your agent.

To delete guides, practice or materials, press **Select** on the course page, or hold one on a
phone, pick them and choose **Delete** under ⋯. Once you confirm, the files are deleted from your compendium.

### Planning your degree

Once your degree is set up (see "Courses and grades"), open **Degree** to see how many credits
you've earned, where you stand on core courses, electives, majors and minors, and the
minimum number of terms left. It also lists the courses you can take next and the
requirements for each course.

The page shows each term's grades, GPA and CGPA (or averages). Try different grades
for your current courses to see how they'd affect your GPA and CGPA. Nothing you try is
saved.

Open the plan on the **Degree** page to plan future terms. Its name follows your
university's wording, for example **Quarter plan**. Add courses to each term to
see which you can't take then, why and how much of your degree you'd have left.
Your browser saves the plan. Each time you open it, courses you've passed or started
drop out. Print it or copy it as text to keep a snapshot or share it.

### How it runs

`compendium serve`, run in your compendium, opens the site until you stop it. Setup installs
a service that does this for you. On Linux it starts when you first visit and stops when
idle. On macOS and Windows it runs while you're logged in. macOS may ask once for permission to read your
compendium.

Your conversations are kept in your compendium's `.compendium/conversations/`, what you
attach to them in `.compendium/attachments/`, and photos of your answers in `.compendium/photos/`.

To change the port, set `site.port`. If you forward another address to that port,
set `site.address` to the forwarded address and set a password.

### Password

You don't need a password if you're the only one who uses your computer and you only open Compendium on it. Set one
under **Settings**, **Password** if others have accounts on the computer or can reach Compendium from
another device. Each browser asks for it once a year, and changing it signs out all the others.

To sign out of a browser, such as on a borrowed computer, open the menu and choose **Sign out**. Your agents finish
what they're doing. A message you haven't sent stays in its tab until you sign in again or close the tab. Your quiz answers and degree plan are saved in the browser and stay there. To remove
those too, clear the browser's data for Compendium's address.

The password protects Compendium's pages, not your files: anyone who can use your account on the computer can
open those. Your agents are told not to touch the password. If you forget it, run
`compendium password --remove` in your compendium folder.

## Studying

> Teach me the last lecture from scratch. Show me how to choose a method when the
> numbers change, then give me a problem to try.

Even a topic you only named in your notes gets a full explanation. Your agent starts
with your notes, checks course materials and tells you where it used general
knowledge to fill gaps.

Tell your agent which topics, classes or exam to cover, how much time you have and how
prepared you feel. You can ask for an exact number of questions. You only need to
explain how you learn best and which sources you trust once. Your agent writes that
in your compendium's `AGENTS.md` for other agents to follow, and what's under **How you study** in Settings is there too.

Your agent saves chapters, problem sets, study guides, cheatsheets and quizzes in
the course's `Practice/` folder and links to each file it makes. Some diagrams let you
change an input to see what happens. In a calculation, **Check answers** can show
you which entry to revisit first.

> [!WARNING]
> Drawings in Compendium use code that runs on your computer. While Compendium tries to
> limit what the code can do, it is still vulnerable to malicious code and prompt
> injections. Only open study guides or course materials from sources you trust.

Your own work, including assignments, reports, presentations and lab programs, goes
in the course's `Work/` folder, one folder per piece of work.

## Using it elsewhere

Outside your compendium, agents can help you study. For other tasks, such as filing
notes or updating grades, open your agent in your compendium.

Give the agent the skill and a copy of the following text files. You can sync them
from your compendium's git repository.

- `AGENTS.md`, `Degree.yaml`, `Curriculum.yaml` and `.compendium/config.yaml`
- Each `Term.yaml` and each course's `Course.md`
- The transcribed notes and the text versions of course materials

Supply anything else it needs yourself, such as a handout with no text version.

If your app accepts skill uploads, run `compendium skill-export [folder]` and upload
the `compendium.skill` file it creates. It's a zip file, so rename it to `.zip` if the
app requires that extension. Export and upload it again after the tools change.

If your agent can install packages, it follows `setup.md` to install `compendium` and uses
it as usual. Otherwise it can still do coursework, but it works out class dates by hand and
gives you practice material as Markdown or YAML files instead of pages.
