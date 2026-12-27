"""The box in which the student gives the agent something to work on in a job of its own (pages/give.js): text and, where they
are of use, files, with what works on it and the button that starts it."""

from __future__ import annotations

from compendium.library.addresses import INBOX
from compendium.library.ask import JOBS
from compendium.library.views import esc, icon


def box(
    job: str, action: str, label: str, request: str, *, files: bool = True, example: str = "", then: str = INBOX
) -> str:
    """The box of a job (ask.JOBS), where action is what its button says and label what the text is. request says what to do with
    what is given: it is asked when that is files alone, and comes first when an agent elsewhere gets it. files is whether the box takes
    any, example what it says while empty, and then the page that shows the job."""
    clip = (
        (
            f'<button type="button" class="icon-btn" data-clip title="Attach from your computer" aria-label="Attach from your computer">{icon("clip")}</button>'
            '<input type="file" multiple hidden>'
        )
        if files
        else ""
    )
    return (
        f'<div class="give needs-js" data-give="{job}" data-title="{esc(JOBS[job])}" data-request="{esc(request)}" data-then="{esc(then)}"><div class="files-in"></div>'
        f'<textarea rows="3" aria-label="{esc(label)}" placeholder="{esc(example)}"></textarea>'
        f'<div>{clip}<button type="button" class="ask-using" title="Choose what works on this" aria-expanded="false" hidden></button>'
        f'<button type="button" class="btn btn-primary btn-small" data-send disabled>{action}</button></div></div>'
    )
