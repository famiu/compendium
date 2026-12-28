"""Setup: what a new compendium folder still needs, one step to a page, and the results of the jobs it began.
Its steps are pages of their own elsewhere, mostly in Settings; this strings them together.

It is under way while the folder has neither a Degree.yaml nor a term, and from then on while STATE is there, which
keeps how far it is. The site opens on it (server.py), so closing the browser loses nothing."""

from __future__ import annotations

import json

from compendium.library import agents_page, calendar_page, coursework, degree_pages, run, studies, study_page, term_form
from compendium.library.addresses import SETUP
from compendium.library.ask import JOBS
from compendium.library.forms import Refused, panel_page, posted, word
from compendium.library.reports import reported
from compendium.library.views import FONT_PREFIX, fill, part, styles

STATE = ".compendium/setup.json"  # {"step": the furthest one reached, "plain": whether it is without an agent}
STEPS = ("studies", "term", "study", "degree", "coursework", "calendar")
PLAIN = ("studies", "term", "calendar")  # without an agent


def under_way(lib) -> bool:
    return (lib.data / STATE).is_file() or (not (lib.data / "Degree.yaml").is_file() and not lib.addresses.terms)


def state(lib) -> dict:
    try:
        found = json.loads((lib.data / STATE).read_text(encoding="utf-8"))
        if found["step"] in (*STEPS, "end") and type(found["plain"]) is bool:
            return found
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {"step": "studies", "plain": False}


def ready() -> bool:
    return any(s["usable"] for s in agents_page.checked(agents_page.NOW))


def steps(now: dict) -> tuple[str, ...]:
    return PLAIN if now["plain"] else STEPS


def began(lib) -> bool:
    """Whether a step began a job."""
    return bool(lib.ask.jobs("queued", "running", "waiting") or lib.ask.ended("degree", "coursework"))


def current(lib) -> str:
    """The address of the step it is at, which is the welcome until something is saved."""
    return f"{SETUP}/{state(lib)['step'] if (lib.data / STATE).is_file() else 'welcome'}"


# ---------------------------------------------------------------- the pages


def framed(lib, step: str, title: str, body: str, foot: str = "", lead: str = "", script: str = "") -> str:
    """The page of a step. foot is what stands under it, "" when that is in the body."""
    now = state(lib)
    of = steps(now)
    above = f"Step {of.index(step) + 1} of {len(of)}" if step in of else ""
    return panel_page(
        lib,
        title,
        f'<style>\n{part("setup.css")}\n</style>\n<div data-step="{step}">{body}{f'<div class="form-foot">{foot}</div>' if foot else ""}</div>',
        above=above,
        lead=lead,
        at="setup",
        script=script + "\n" + part("setup.js"),
    )


def back(lib, step: str) -> str:
    of = steps(state(lib))
    return f'<a class="btn btn-quiet btn-back" href="{SETUP}/{of[of.index(step) - 1]}">Back</a>'


SKIP = '<button type="button" class="btn btn-quiet btn-skip" data-next>Skip</button>'
CONTINUE = '<button class="btn btn-primary">Continue</button>'
NEXT = '<button type="button" class="btn btn-primary" data-next>Continue</button>'


def given(lib, step: str) -> str:
    """What goes on from a step that begins a job of the same name: it leaves the step out unless the job was begun already."""
    return (
        NEXT if any(c.job == step for c in lib.ask.jobs("queued", "running", "waiting") + lib.ask.ended(step)) else SKIP
    )


def results(lib) -> str:
    """The jobs that setup began, those that are over as their reports."""
    cards = "".join(run.card(lib, chat) for chat in lib.ask.jobs("running", "waiting") + lib.ask.jobs("queued"))
    over = "".join(make() for make in reported(lib))
    shown = cards + (f'<section class="reports">{over}</section>' if over else "")
    return f'<div class="listed results">{shown}</div>' if shown else '<div class="results"></div>'


def step_page(lib, step: str) -> str | None:
    """The page of a step, or None for one that is not reached or does not exist."""
    now = state(lib)
    of = (*steps(now), "end")
    if step == "welcome" and not (lib.data / STATE).is_file():  # the agent comes next, unless one is ready
        first, to = ("get to know you", "studies") if ready() else ("set up your agent", "agent")
        return fill(
            "welcome.html",
            styles() | {"HAND": FONT_PREFIX + "reenie-beanie.woff2", "FIRST": first, "NEXT": f"{SETUP}/{to}"},
        )
    if step == "agent":
        body = agents_page.form(lib, setup=True) + (
            '<div class="form-foot without"><p>Don’t see your agent? You can still use the rest of Compendium.</p>'
            '<button type="button" class="btn btn-quiet" data-plain>Continue without an agent</button></div>'
        )
        return framed(
            lib,
            step,
            "Your agent",
            body,
            script=agents_page.script(),
            lead="Set up an AI agent on this computer to transcribe notes, make study guides and answer questions.",
        )
    if step not in of or of.index(step) > of.index(now["step"]):
        return None
    if step == "studies":
        return framed(
            lib, step, studies.TITLE, posted(f"{SETUP}/studies", studies.form(lib), CONTINUE), script=studies.script()
        )
    if step == "term":
        at = max(lib.addresses.terms, key=lambda t: t.number, default=None)
        foot = back(lib, step) + term_form.foot("Continue without courses", "Continue")
        return framed(
            lib,
            step,
            f"Your {word(lib)}",
            posted(f"{SETUP}/term", term_form.form(lib, at, fresh=True), foot),
            script=term_form.script(),
        )
    if step == "calendar":
        on = calendar_page.summary(lib) == "On"
        return framed(
            lib,
            step,
            calendar_page.TITLE,
            calendar_page.form(lib, setup=True),
            back(lib, step) + (NEXT if on else SKIP),
            calendar_page.LEAD,
            calendar_page.script(),
        )
    if step == "study":
        return framed(
            lib,
            step,
            study_page.TITLE,
            posted(f"{SETUP}/study", study_page.form(lib, setup=True), back(lib, step) + study_page.foot() + SKIP),
            lead=study_page.LEAD,
            script=study_page.script(),
        )
    if step == "degree":
        return framed(
            lib,
            step,
            JOBS["degree"],
            degree_pages.form(),
            back(lib, step) + given(lib, step),
            degree_pages.LEAD,
            coursework.script(),
        )
    if step == "coursework":
        return framed(
            lib,
            step,
            coursework.TITLE,
            coursework.form(lib),
            back(lib, step) + given(lib, step),
            coursework.LEAD,
            coursework.script(),
        )
    return framed(
        lib,
        step,
        "Your degree and coursework",
        results(lib),
        '<button type="button" class="btn btn-primary" data-done>Open Compendium</button>',
        "You can open Compendium now, even if your agent is still working.",
        part("run.js") + "\n" + part("reports.js"),
    )


# ---------------------------------------------------------------- going on


def after(lib, step: str) -> dict:
    """Go on from a step, and the reply that leads the page there."""
    now = state(lib)
    of = steps(now)
    if step not in of:
        raise Refused("Compendium couldn’t read the request.")
    n = of.index(step) + 1
    if n == len(of) and not began(lib):
        return done(lib)
    to = of[n] if n < len(of) else "end"
    if (order := (*of, "end")).index(to) > order.index(now["step"]):
        keep(lib, now | {"step": to})
    return {"go": f"{SETUP}/{to}"}


def keep(lib, now: dict) -> None:
    path = lib.data / STATE
    new = path.with_suffix(".part")
    new.write_text(json.dumps(now) + "\n", encoding="utf-8")
    new.replace(path)


def done(lib) -> dict:
    (lib.data / STATE).unlink(missing_ok=True)
    return {"go": "/"}


def save(lib, step: str, sent: dict) -> dict | None:
    """What a step's form sent, saved, and the way on; or without a step what its buttons ask for: {"next": step},
    {"plain": true} to go on without an agent, or {"done": true}. None for a step without a form. Raises Refused."""
    if not under_way(lib):
        return {"go": "/"}
    if not step:
        if sent.get("plain") is True:
            keep(lib, {"step": "studies", "plain": True})
            return {"go": f"{SETUP}/studies"}
        if sent.get("done") is True:
            return done(lib)
        if sent.get("next") == "agent":
            keep(lib, state(lib) | {"plain": False})
            return {"go": f"{SETUP}/studies"}
        return after(lib, str(sent.get("next")))
    if step == "studies":
        studies.save(lib, sent)
    elif step == "term":
        at = max(lib.addresses.terms, key=lambda t: t.number, default=None)
        term_form.save(lib, at and at.slug, sent)
        (lib.data / "Inbox").mkdir(exist_ok=True)
    elif step == "study":
        study_page.save(lib, sent)
    else:
        return None
    return after(lib, step)
