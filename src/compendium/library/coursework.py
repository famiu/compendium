"""Finding your coursework: the student says which folder of theirs to look in, and the agent copies the coursework it finds into
their courses, in a job of its own. It is a page under the Inbox and a step of setup."""

from __future__ import annotations

from compendium.library import give
from compendium.library.addresses import INBOX
from compendium.library.forms import panel_page
from compendium.library.views import part

TITLE = "Find your coursework"
LEAD = "Choose a folder. Your agent copies coursework into your courses and leaves the original folder unchanged."


def form(lib) -> str:
    return f'<div class="given">{give.box("coursework", "Find and copy", "Which folder to look in", "Find the coursework in this folder and copy it into my courses.", files=False)}</div>'


def script() -> str:
    return part("give.js")


def coursework_page(lib) -> str:
    return panel_page(lib, TITLE, form(lib), up=("Inbox", INBOX), lead=LEAD, script=script())
