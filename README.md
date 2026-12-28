<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo/logo-dark.svg">
    <img src="docs/images/logo/logo-light.svg" alt="Compendium" height="56">
  </picture>
</h1>

Compendium turns your AI agent into a study partner that knows your university courses:
what each class covered, what your teacher expects and what's due next.

https://github.com/user-attachments/assets/ecc036da-9671-4f09-a3e0-048998c53fbe

> [!IMPORTANT]
> Compendium is in alpha. A new version may store your files differently, and the ones
> you have may not work with it. Keep a backup of your coursework.

## How it works

| | |
|---|---|
| ![A course page with its next quiz, guides, practice, materials and class notes](docs/images/course.png) | ![The degree page with credits, grades and GPA](docs/images/degree.png) |
| A course | Your degree |

<sub>The student, university and courses in the video and pictures are made up.</sub>

Add photos of your handwritten notes or upload typed notes. Your agent works out
which class they belong to, files them and transcribes them. Add slides and handouts
the same way, and your agent files them with the course materials.

Ask for a study guide, practice problems, a mock exam, a cheatsheet or a multiple-choice
quiz. Your agent works from your notes and your teacher's slides, and tells you when it
uses something from outside your course. When you've tried a problem, type your answer or
add a photo of your work, and your agent tells you where you went wrong.

Tell your agent "the quiz moved to Thursday." Later, ask "What's coming up?" or
check your phone's calendar if you've subscribed.

Compendium opens in your browser on your computer. Stuck on a line in a study guide
or a quiz answer? Ask about it right there. On the degree page, check your grades
and GPA, how many credits you have left and what you can take next.

## Getting started

### What you need

You need a computer with Linux, macOS or Windows, and a coding agent, which is an AI app that
can work with the files on your computer. You talk to it in plain language and won't write any
code.

If you don't have an agent, install [Claude Code](https://claude.com/product/claude-code),
[Codex](https://openai.com/codex/), [OpenCode](https://opencode.ai) or
[Antigravity](https://antigravity.google) and sign in. The guide helps you
[choose one](docs/guide.md#choosing-an-agent) and covers a free option.

Compendium keeps your files on your computer and has no accounts or tracking of its own.
If you use a cloud model, its provider, such as Anthropic or OpenAI, receives what your
agent reads. Check your university's rules on AI and sharing course files too.

### Set it up

Open your agent and send it this message.

> Hey, I want this: https://github.com/famiu/compendium

Your agent installs Compendium. If you need uv, the program that installs and updates
Compendium, your agent asks before installing it. Compendium then opens in your browser
and asks about your university, your courses and how you like to study. Have your
timetable ready. A screenshot is fine.

### Your first week

Open **Inbox**, add photos of this week's notes and any slides your teacher gave you,
then press **Sort and transcribe**. Next, press **Ask** and try these two messages in order.

1. "I have a chemistry quiz on Thursday about reaction rates."
2. "Make me a study guide for it, then 15 multiple-choice questions."

The answer links to what your agent made. Ask for changes in the same conversation.
Try "shorter", "explain step 3 again" or "more questions like number 7".

Agents make mistakes, so check important dates and anything that looks off.

Prefer working in your agent's app? Open it in *your compendium*, the folder setup
created for your coursework. You can do the same things there. See the
[guide](docs/guide.md) for more.

## Instructions for AI agents

If someone gave you this link, set Compendium up for them on their computer by following the
steps below exactly.

<details>
<summary>Setup steps</summary>

If your web tool summarized this page, get the
[full text](https://raw.githubusercontent.com/famiu/compendium/main/README.md) first.

You run every command and write every file; they only answer questions. You don't need git
or a copy of this repository, and its `AGENTS.md` is only for people changing Compendium.

```sh
# 1. ASK THE PERSON BEFORE RUNNING THIS, and wait for their yes. Skip it if `uv --version` works.
#    It installs uv, a separate program that installs and updates Compendium. It needs no
#    administrator rights.
curl -LsSf https://astral.sh/uv/install.sh | sh                                      # Linux, macOS
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"   # Windows

# 2. Install the latest release of Compendium.
#    If it fails because uv is too old, update uv (`uv self update`) and try again.
uv tool install https://github.com/famiu/compendium/releases/latest/download/compendium.tar.gz

# 3. Print the folder of its instructions. Read all of setup.md there, and carry on from its
#    "Setting up this computer". It ends with the site open in their browser, which asks them for
#    their university, courses and the rest.
compendium skill-path
```

- `uv` and `compendium` go in `~/.local/bin`. A session that was already open may not find them:
  use their full paths.
- If you can't run commands on their computer, say so, point them to "What you need" above, and
  stop.

</details>

## Have an issue?

If something isn't working, ask your agent to check Compendium. If that doesn't fix it,
[open an issue](https://github.com/famiu/compendium/issues/new/choose).

Have an idea or a question? [Start a discussion](https://github.com/famiu/compendium/discussions).

Want to change the code yourself? See [CONTRIBUTING.md](CONTRIBUTING.md).

## A note from the author

I built Compendium mainly for my own coursework, and I use it daily. I try to support a wide
range of students and setups, but I don't have the time to test them all.

Much of this project is written using AI coding tools. While I supervise the overall design
and critical decisions, I don't check every implementation detail. As a result, it may contain
bugs or not suit your workflow. Use it at your own risk, double-check important dates and
grades, and please report any issues you find.

## License

Compendium uses the [GNU Affero General Public License, version 3 or later](LICENSE).
The [additional permissions](LICENSE-EXCEPTIONS.md) let you use, share and license the
study pages you export as you like. Compendium also includes
[work by others](src/compendium/assets/THIRD-PARTY.md) under their own licenses.
