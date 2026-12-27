"""How far a job of the agent is (ask.JOBS), as the pages show it: its card in the Inbox, and the box of a course's
notes (pages/run.js)."""

from __future__ import annotations

import datetime as dt
import json

from compendium import dates, resolve
from compendium.library.ask import remarks
from compendium.library.views import esc

START = {"inbox": "Looking through your files", "notes": "Looking through your notes"}  # until it has said something


def when(lib, at: float) -> str:
    """A time in words, with its day unless that is within a day."""
    now = resolve.now_in(lib.data)
    on = dt.datetime.fromtimestamp(at, now.tzinfo)
    return (f"on {on:%A} " if abs(on - now) >= dt.timedelta(days=1) else "") + f"at {dates.time(on.time())}"


def progress(lib, chat) -> str:
    """When a job continues or begins, or what the agent wants the student to allow, or what it is doing now, which opens to
    what it has done so far."""
    if chat.queued:
        return f'<p class="held">{"Starts next" if chat in lib.ask.jobs("queued")[:1] else "Waiting"}</p>'
    if chat.resume:
        return f'<p class="held">Usage limit reached, resumes {when(lib, chat.resume)}</p>'
    if asks := chat.asks:  # run.js fills it in
        return f'<div class="ask-allow" role="group" aria-label="Allow this?" data-c="{chat.path.stem}" data-allow="{esc(json.dumps(asks))}"></div>'
    said, zone = remarks(chat.events), resolve.now_in(lib.data).tzinfo
    if not said:
        return f'<p class="doing">{START.get(chat.job, "Starting")}</p>'
    rows = "".join(
        f"<li><time>{dates.time(dt.datetime.fromtimestamp(at, zone).time())}</time><span>{esc(text.rstrip('.:'))}</span></li>"
        for at, text in said
    )
    return f'<details class="more doing"><summary><span>{esc(said[-1][1].rstrip(".:"))}</span></summary><ol>{rows}</ol></details>'


def head(lib, chat, title: str, count: str = "") -> str:
    """The top of a job's card: its name, how much there is of it, how far it is, and what ends it."""
    end = f'data-stop="{chat.path.stem}">{"Cancel" if chat.queued else "Stop"}'
    count = f'<span class="count">{count}</span>' if count else ""
    return (
        f'<div class="card-head"><div><h2>{esc(title)}{count}</h2>{progress(lib, chat)}</div>'
        f'<button type="button" class="btn btn-small needs-js" {end}</button></div>'
    )


def card(lib, chat, count: str = "", body: str = "") -> str:
    """A job in the Inbox."""
    return f'<section class="card {"up-next" if chat.queued else "at-work"}">{head(lib, chat, chat.report()["name"], count)}{body}</section>'
