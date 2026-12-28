# The site

The site runs on the user's computer and renders transcripts, practice material and course materials from source when opened. In the compendium folder, get the home address from `compendium url` and file addresses from `compendium url <file>`. Never compose addresses yourself. If the command prints none, tell the user why (the site doesn't serve this folder or show this file) and give them a page instead (`SKILL.md`, "Practice material").

## What it shows

- `/` shows current terms, otherwise the next or latest past term. It lists courses and upcoming classes and events. The term name opens the other terms. `/search?q=<words>` searches transcribed notes, text versions and practice material across terms.
- `/inbox` lists what waits in the Inbox, lets the user add files and take them out and have them sorted, with or without transcribing the notes, and shows what became of each file of the latest batch, as `<skill>/filing.md` has them recorded. `/reports` has a report of each earlier batch and of each other job that an agent did from the site.
- The menu's **Settings** has what the user can set themselves: their studies and how dates look, how they study, the agents, the calendar and a password. The term's name on the first page leads to editing its courses and class times, and to a new term. The site then changes `Degree.yaml`, `AGENTS.md`, `.compendium/config.yaml` or `Term.yaml`, and renames folders when a name in them changes.
- **Ask**, on every page, puts the user's question to an agent of theirs, in the compendium folder.
- A course's page (`/<term>/<course code>/`) has its next date, guides and practice, materials, class notes and `Course.md`. A source that fails its checks shows its problems with line numbers instead of its page.
- `/degree` shows what `compendium degree status` reports, and lets the user try grades for the courses in progress; nothing is saved. `/degree/plan` is a planner for the terms ahead, kept in the user's browser alone: a plan the user wants kept or shared they print or copy from there.
- The user can resolve or edit review marks on a transcript's page, and delete practice material and materials on a course's page. The site changes the files, so a transcript can change and a file disappear without an agent: treat that as the user's own doing.

After writing or changing a transcript, practice material or a material's text version, give the user its address.

## A standalone copy

When the user wants a copy to share or keep outside the site, build it into their Downloads folder, or the folder they name: one HTML file that opens anywhere without a network. The export link on the file's page gives the same.

- a document, a material's text version, or a transcript with `--marks`: `compendium document <file>.md "<folder>/<name>.html"`
- an MCQ bank: `compendium bank build <bank>.yaml "<folder>/<name>.html"`

An MCQ bank's copy keeps its progress apart from the site's page of the same bank.

## Its password

The user can set a password on the site. They keep it to themselves: never ask for it, and leave `.compendium/login/` alone. When they have forgotten it, they run `compendium password --remove` in the compendium folder themselves; the site then opens without one. With a password, the menu’s **Sign out** signs out the browser they are using. What commands print about the site stays the same.

## When it does not answer

On Linux the service starts on demand and stops when idle, so the first page may take a moment. On macOS and Windows it runs while the user is logged in. If the address does not answer or shows a server error, follow "Upkeep" in `SKILL.md`.
