# Setup

## Installing

Compendium is a Python package, installed from the latest release of its repository, `https://github.com/famiu/compendium`; it brings this skill and the `compendium` command. `<release>` below is `https://github.com/famiu/compendium/releases/latest/download/compendium.tar.gz`. Installing is for an agent that runs commands on the person's own machine. Elsewhere, in a sandbox that does not outlive the conversation, install only the package (`uv tool install <release>`, or `pip install <release>` without uv) and do the job at hand; on a machine where you cannot run commands, tell the person and stop.

1. **uv** installs and updates Compendium, and brings the Python it needs. When `uv --version` fails, say what uv is for and ask before installing it: `curl -LsSf https://astral.sh/uv/install.sh | sh` on Linux and macOS, `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"` on Windows. It goes in `~/.local/bin`, as does `compendium`: when a session that was already open does not find them, use their full paths.
2. **Install:** `uv tool install <release>`. When `compendium` is already installed, run `compendium upgrade` instead. When it fails because uv is too old, update uv (`uv self update`, or the package manager it came from) and try again.

On Windows a running program cannot replace itself. Run the commands `compendium upgrade` prints. To remove Compendium, run `compendium uninstall`, then `uv tool uninstall compendium`. This leaves compendium folders intact.

## Setting up this computer

1. **Ask**, in one message, whether to keep the coursework in a compendium folder on this machine, which every job but coursework needs, and where: a new or empty folder, or an existing compendium folder. Ask too whether they already keep coursework in a folder of their own; it stays as it is and is copied from later, so the compendium folder is a new one beside it. Suggest one directly in their home folder, such as `University`: macOS asks for permission before the site may read a folder in Documents, Desktop, Downloads or iCloud, and Windows may keep Documents in OneDrive. If you know that your model takes text only, say in the same message that it cannot read photos of notes or a screenshot of a timetable, and that choosing one that reads images in this app's model list fixes it.
2. **Set up:** `compendium setup [<folder>] [--port <port>] --no-input`. It gives the site a port of its own, from 8642 up, and prints the address; mention the port only if the person asks. Tell them what else it reports: a missing program, with the feature it switches off, is optional; install one only when they want its feature and agree. Fix each `FAIL` as it says, then run it again. When it runs in your sandbox and cannot write to the home folder or start the site, ask to run it outside the sandbox.
3. **The compendium folder:** open the site's address in the person's browser, or give it to them. In a new folder it asks, one step at a time, for their university, this term's courses, how they study, their degree and earlier coursework, and the calendar, and it starts an agent for what needs one. Then end as "How you use it" below says. Do it in conversation instead, as the rest of this file says, when the person prefers that or cannot open the site; read this skill where `compendium skill-path` prints it, so no new session is needed.

## The compendium folder

For setup in conversation, start after `compendium setup` has installed the config and skill. Check every step's completion criteria in the files, even when resuming or repeating setup. Tell the person in a line or two what's done and what's left. Leave existing course records alone unless asked to change them.

- Ask only for what a step cannot do without, and put a step's questions in one message.
- Where you choose for the person (a time zone, folder names), say in one line what you chose.
- Work only in the compendium folder. The person never runs the tools; you do.
- When the person tells you a convention of their own (how their university names terms, where course information comes from, folders to leave alone, how they want to study), add it to `AGENTS.md` as "The user's preferences" in `SKILL.md` says, below the line `compendium setup` wrote there, which sends agents to this skill. The rest of the file is theirs, and agents follow it.

### 1. Degree

Done when `Degree.yaml` exists.

Ask for the university's full name, the short name the person uses, the degree program and the optional `student` details. Choose the IANA time zone for the university's location. Write `Degree.yaml` per `<skill>/references/degree.schema.json`, starting with `# Format: compendium skill, references/degree.schema.json`.

### 2. This term

Done when the highest-numbered folder in `Terms/` has a `Term.yaml` and `Inbox/` exists.

1. Ask for this term's courses and weekly class times, in whatever form the person has them: text pasted from the university's registration page, a screenshot, or typed. In the same message ask what the term is called, as the university names it (when it is not a semester, set `term` in `Degree.yaml`); which term of the program it is (its `number`); the date of the first class; and the date of the last class if they know it (the calendar holds no classes until then, and it can be added later). Ask also how they keep notes, if at all (by hand, typed, on the slides, in some classes only; one file per class or one that grows), how they like things explained, how they practice and prepare for exams, and whether there is anything their agents should always or never do.
2. Each course needs a code, its full name, its section if it has one, its teacher at the first class, and its weekly slots with their rooms. Ask once, in one message, for missing details. Use `TBA` for an unknown teacher. Omit an unknown room and its `@`. Where the university gives courses no codes, make a short one from each name, such as `ORGCHEM`, without asking.
   - Courses studied together, such as a theory course and a lab listed as a course of its own, share a `group`.
   - Record lasting details about their notes and how they learn in `AGENTS.md` as above. When an answer does not say what agents should do differently, such as "I'm a visual learner", ask once what they would like, and nothing further about notes or study habits.
   - Term and course folders keep their default names unless the person says how they want them named: then set `folders` in `.compendium/config.yaml` (`<skill>/references/config.schema.json`).
3. Follow "New term" in `<skill>/record.md`.
4. Create `Inbox/` in the compendium folder if it is missing: new files go there.

### 3. Coursework they already have

Done when the person has none outside the compendium folder, or has said what to bring in and it is there. `AGENTS.md` says so once it is settled: `Earlier coursework: <none, or what was brought in from where>`.

Their folder is only read: copy from it, and never move, change or delete anything in it.

1. Record each earlier term the person wants to bring in and the record does not hold, as "Grades" in `<skill>/degree.md` says.
2. Copy the coursework as `<skill>/coursework.md` says, of this term too.
3. Report what was copied where, what was left out, and that their own folder is unchanged. Say how many notes are not transcribed: transcribing many can use much of the person's plan, so they choose what to transcribe and when, on each course's page or by asking.

### 4. Optional features

Offer, in one message, each feature below that is not done, with one line on what it gives and what it needs. Set up the ones the person takes; they can ask for the others at any time.

- **Calendar** (done when `calendar.gist` is set in `.compendium/config.yaml`): a calendar of classes, exams, assessments and deadlines to subscribe to, for example on a phone, republished whenever an agent changes a course fact. Classes are in it once the term has its `last_class`. It needs a GitHub account with the GitHub CLI (`gh`) logged in; without those, a file to import instead. Follow "Calendar" in `<skill>/record.md`, and give the person the address to subscribe to.
- **Courses and grades** (done when `Curriculum.yaml` exists): what can be taken next, credits and progress toward the degree, and the GPA. It needs the program's published curriculum and the university's grading scale, and the grades of earlier terms. Follow `<skill>/degree.md`: write the curriculum and the scale, and record the earlier terms.
- **History in git** (done when the compendium folder is a git repository): the text files kept in a git repository, which agents elsewhere can be given.
  1. Make the folder a git repository (`git init`) with a `.gitignore` that keeps original notes, slides and other large files out unless the person wants them in: the text files (`AGENTS.md`, `Degree.yaml`, `Curriculum.yaml`, `.compendium/config.yaml`, each `Term.yaml`, each course's `Course.md`, transcripts, the text versions in each course's `Materials/Transcribed/` and practice material) are what matter.
  2. Ask whether agents should commit after changing a tracked file, and push if the repository has a remote, and write the answer, with what is tracked, in `AGENTS.md`.

When the person wants to use a model that runs on their own computer, connect it to OpenCode, which Ask can use. It must support tool calls and have a context of at least 32,000 tokens, set where the model is served, and it needs image input to read photos of notes. OpenCode finds Ollama and LM Studio by itself; add llama.cpp or any other server to its settings as a custom provider (https://opencode.ai/docs/providers#custom). Once `opencode models` lists the model, tell the person to choose it in Ask.

### 5. Health check

If this conversation changed `site` in the config, run `compendium setup`. Then run `compendium doctor`. Fix each `FAIL` as its `fix` line says and run it again, until only `ok` and `off` remain. A program to install, or a command needing sudo, is for the person: tell them what to run and why.

### 6. How you use it

End by telling the person, in a few lines and in their terms:

- From now on: open the agent in the compendium folder, whose path you give, and say what they want. The agent finds this skill by itself in a new session.
- The site, whose address you give (`library.md`): its home page shows what is coming up, and **Ask** there puts a question or a request to their agent from any page, so most of what follows works in either place.
- Notes, slides and handouts: add them on the site's Inbox page and press **Sort and transcribe**, or drop them in `Inbox/` and ask an agent to process them. For audio or video, provide captions or a transcript. The agent works out what each is, files it, transcribes the notes, and can make text versions of the slides to work from. A file name with the course, and the class date for notes (`<course> <YYYY-MM-DD>.pdf`), saves it from having to work them out or ask. In the compendium folder, agents flag relevant new files before making study material. The person can ask them to process new files automatically.
- Agents explain even topics the notes only name. Without notes, they use course materials where these establish what was taught. They flag gaps for missed classes without a transcript and identify additions from general knowledge.
- Course facts: tell an agent when something changes (a quiz date, a canceled class, a dropped course), and ask what is coming up.
- Courses and grades: tell an agent your grades when results come out, and ask what you can take next, how far your degree is, or your GPA.
- Studying: material made on request is what to study from; the transcribed notes are the agents' record of what was taught. Ask for practice problems, a study guide, a cheatsheet, a quiz or a mock exam for a course and an exam. Material and notes open on the site.
- `AGENTS.md` in the compendium folder is theirs: what they write there about how they want to study or how their university works, agents follow, and agents add to it what the person tells them to do from now on.
- Their guide is https://github.com/famiu/compendium/blob/main/docs/guide.md.
