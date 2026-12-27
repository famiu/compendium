"""Settings: a page that lists what can be set, and a page for each part of it."""

from __future__ import annotations

from compendium.library import agents_page, calendar_page, login, studies, study_page
from compendium.library.addresses import SETTINGS
from compendium.library.forms import SAVE, panel_page, posted
from compendium.library.views import esc, icon

UP = ("Settings", SETTINGS)
WAITING = ("agents", "calendar")  # the parts that ask other programs, whose save() takes lib.writing by itself


def rows(lib) -> list[tuple[str, str, str]]:
    """Each part: the end of its address, its name and how it is set."""
    return [
        ("studies", studies.TITLE, studies.summary(lib)),
        ("study", study_page.TITLE, study_page.summary(lib)),
        ("agents", agents_page.TITLE, agents_page.summary(lib)),
        ("calendar", calendar_page.TITLE, calendar_page.summary(lib)),
        ("password", login.TITLE, login.summary(lib)),
    ]


def settings_page(lib) -> str:
    listed = "".join(
        f'<a class="line" href="{SETTINGS}/{key}"><span><b>{esc(name)}</b><small>{esc(now)}</small></span>{icon("next")}</a>'
        for key, name, now in rows(lib)
    )
    return panel_page(lib, "Settings", f'<div class="panel lines">{listed}</div>', up=("Home", "/"), at="settings")


def part_page(lib, key: str) -> str | None:
    """The page of a part, or None for an address without one."""
    if key == "studies":
        return panel_page(
            lib,
            studies.TITLE,
            posted(f"{SETTINGS}/studies", studies.form(lib), SAVE),
            up=UP,
            at="settings",
            script=studies.script(),
        )
    if key == "study":
        return panel_page(
            lib,
            study_page.TITLE,
            posted(f"{SETTINGS}/study", study_page.form(lib), study_page.foot()),
            up=UP,
            lead=study_page.lead(lib),
            at="settings",
            script=study_page.script(),
        )
    if key == "agents":
        return panel_page(
            lib, agents_page.TITLE, agents_page.form(lib), up=UP, at="settings", script=agents_page.script()
        )
    if key == "calendar":
        return panel_page(
            lib,
            calendar_page.TITLE,
            calendar_page.form(lib),
            up=UP,
            lead=calendar_page.LEAD,
            at="settings",
            script=calendar_page.script(),
        )
    if key == "password":
        return panel_page(
            lib, login.TITLE, login.form(lib), up=UP, lead=login.lead(lib), at="settings", script=login.script()
        )
    return None


def save(lib, key: str, sent: dict) -> dict | None:
    """What the page of a part sent, saved, and the reply; None for an address without one. Raises Refused."""
    if key == "studies":
        studies.save(lib, sent)
        return {"go": SETTINGS}
    if key == "study":
        study_page.save(lib, sent)
        return {"go": SETTINGS}
    if key == "agents":
        return agents_page.save(lib, sent)
    if key == "calendar":
        return calendar_page.save(lib, sent)
    return None
