"""How you study: the short list of how the student wants their agents to work, which their agent makes from
what they say in their own words. It is in Settings, and a step of setup. habits.py keeps the list in AGENTS.md."""

from __future__ import annotations

import json
import re

from compendium import agents, edits, habits
from compendium.library import agents_page, readings
from compendium.library.forms import Refused
from compendium.library.views import esc, icon, part

TITLE = "How you study"
LEAD = "Say what helps you learn, what doesn’t and how you like to practice."
LIST = "Your agents follow this list."  # the lead once there is one
MOST = 8  # lines an agent may make of it


def read(lib) -> tuple[bytes, str]:
    """AGENTS.md, b"" without one, and its text. Raises Refused when it is not text."""
    path = lib.data / habits.FILE
    try:
        raw = path.read_bytes() if path.exists() else b""
        return raw, raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        raise Refused(f"{habits.FILE} in your compendium could not be read as UTF-8 text.") from None


# ---------------------------------------------------------------- the page


def summary(lib) -> str:
    try:
        now = habits.section(read(lib)[1])
    except Refused as e:
        return str(e)
    count = len(now.items) if now else 0
    return "Not set up" if not count else "1 line" if count == 1 else f"{count} lines"


def opens_on_list(lib) -> bool:
    """Whether the page shows the list first. Without an agent there is only the list, to fill in by hand."""
    try:
        now = habits.section(read(lib)[1])
    except Refused:
        return True
    return bool(now and now.items) or not any(s["usable"] for s in agents_page.checked())


def lead(lib) -> str:
    return LIST if opens_on_list(lib) else LEAD


def form(lib, setup: bool = False) -> str:
    """The list, or the box in which the student says how they study."""
    try:
        text = read(lib)[1]
    except Refused as e:
        return f'<p class="notice">{esc(str(e))}</p>'
    now = habits.section(text)
    data = {
        "version": habits.version(text),
        "lines": [i.text for i in now.items] if now else [],
        "list": opens_on_list(lib),
        "agent": any(s["usable"] for s in agents_page.checked()),
        "setup": setup,
        "title": TITLE,
        "leads": {"say": LEAD, "list": LIST},
    }
    return (
        f'<style>\n{part("study.css")}\n</style><div class="study" data-study="{esc(json.dumps(data, ensure_ascii=False))}"></div>'
        f"<template data-clip>{icon('clip')}</template>"
    )


def foot() -> str:
    """The buttons under the list, which study.js shows with it."""
    return '<button type="button" class="btn" data-change hidden>Change</button><button class="btn btn-primary" data-save hidden>Save</button>'


def script() -> str:
    return part("give.js") + "\n" + part("study.js")


def save(lib, sent: dict) -> None:
    lines = sent.get("lines")
    if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
        raise Refused("Compendium couldn’t read the request.")
    raw, text = read(lib)
    if habits.version(text) != sent.get("version"):
        raise edits.Changed(
            "Your study preferences changed while this page was open. Reload the page and reapply your changes."
        )
    new = habits.changed(text, lines).encode("utf-8")
    if new != raw:
        edits.save((lib.data / habits.FILE, raw, new))


# ---------------------------------------------------------------- the list an agent makes

REPLY = readings.form(lines={"type": "array", "items": readings.TEXT})
MAKE = """A student keeps a short list of how they study, and has now said something about it. Return the list as it should be now. Its lines go into a file that AI agents obey in every later job: explaining things, writing study guides, practice problems and quizzes, and transcribing class notes. A wrong line there does lasting harm, and a missing one does none, since the student can tell an agent what they want at any time.

You are given the list, which may be empty, and what the student said.
- When they ask for a change to the list, such as removing or rewording a line, make exactly that change.
- A line that what they said replaces or contradicts goes. Every other line stays, word for word.
- What is new becomes a new line only as below.

For each thing the student said, ask: what would an agent make differently because of this, and did the student really ask for it or clearly imply it? Write a line only when both answers are clear.
- Each line is one plain sentence telling the agent what to do. At most eight in the whole list.
- Keep the strength of what was said: a dislike is not a ban, and a habit is not a wish.
- Goals, feelings, promises and labels such as "visual learner" are not instructions, unless the student says what they want because of them.
- A way of studying the student relies on, such as past papers, is worth a line when material can be made to fit it.
- Leave out what would make every later explanation or guide worse at teaching, such as wanting only answers when short of time. The student can still ask for that when they need it.
- Add no study advice of your own.
Reply with only JSON: {"lines": ["..."]}, the whole list, which may be empty."""


def problems(reply: dict, had: list[str]) -> list[str]:
    """What is wrong with the lines of a reply, given those there were, which may stay whatever they are."""
    lines, out = reply["lines"], []
    if len(lines) > max(MOST, len(had)):
        out.append(f"There are {len(lines)} lines, and at most {MOST} may be there.")
    for line in lines:
        if line in had:
            continue
        if not line.strip():
            out.append("A line is empty.")
        elif len(line.strip().splitlines()) > 1:
            out.append(f"{line!r} is more than one line.")
        elif re.match(r"\s*(#{1,6}(\s|$)|[-*+]\s|\d+[.)]\s|>|```|~~~)", line) or re.search(r"<[a-z/!?]", line, re.I):
            out.append(f"{line!r} has Markdown or HTML in it. Write a plain sentence.")
    return out


def make(under_way: readings.Readings, sent: dict) -> tuple[int, dict]:
    """The list as it should be now that the student has said something, as {lines}, or {error} for the page to show."""
    had = sent.get("lines")
    if not isinstance(had, list) or not all(isinstance(line, str) for line in had):
        return 400, {"error": "Compendium couldn’t read the request."}
    had = [line for line in map(habits.one_line, had) if line]
    try:
        asked = readings.asked(under_way, sent)
    except ValueError:
        return 400, {"error": "Compendium couldn’t read the request."}
    listed = "\n".join(f"- {line}" for line in had) or "It is empty."
    said = asked.text if asked.text.strip() else "It is in the photos."
    try:
        found = asked.ask(
            MAKE, f"The list\n{listed}\n\nWhat the student said\n{said}", REPLY, lambda reply: problems(reply, had)
        )
    except agents.Failed as e:
        return 200, {"error": asked.why(e, "made your list")}
    return 200, {"lines": list(dict.fromkeys(map(habits.one_line, found["lines"])))} if found else {"none": True}
