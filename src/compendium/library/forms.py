"""What the pages that hold a form share (pages/forms.css and forms.js): Settings, a term and setup.

Such a page has a module of its own with what stands in its form, and save(), which checks what was sent
and writes it, and raises Refused with what the student is told instead."""

from __future__ import annotations

import datetime as dt

from compendium import edits, loaders, records, resolve
from compendium.library.views import esc, page, part, trail

COPY = (
    '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round">'
    '<rect x="5.5" y="5.5" width="8" height="8" rx="1"/><path d="M10.5 5.5v-3h-8v8h3"/></svg>'
)


class Refused(Exception):
    """What was sent is not saved; the message says why. at is the name of the field it is about, which then shows it."""

    def __init__(self, message: str, at: str = ""):
        super().__init__(message)
        self.at = at


def panel_page(
    lib,
    title: str,
    body: str,
    *,
    up: tuple[str, str] | None = None,
    above: str = "",
    lead: str = "",
    at: str = "",
    script: str = "",
    tab: str = "",
) -> str:
    """A page around one form: up is the page it belongs to and above the line over the title in its place."""
    head = (
        (trail([up]) if up else "")
        + '<header class="head">'
        + (f'<p class="kicker">{above}</p>' if above else "")
        + f"<h1>{esc(title)}</h1>"
        + (f'<p class="lead">{lead}</p>' if lead else "")
        + "</header>"
    )
    return page(
        lib,
        tab or title,
        f'<style>\n{part("forms.css")}\n</style>\n<div class="narrow">{head}{body}</div>',
        at,
        script=part("forms.js") + "\n" + script,
    )


def posted(address: str, body: str, foot: str) -> str:
    """A form that is sent to address (forms.js), with what stands under it."""
    return f'<form data-post="{esc(address)}" autocomplete="off">{body}<div class="form-foot">{foot}</div></form>'


SAVE = '<button class="btn btn-primary">Save</button>'


def field(
    label: str,
    name: str,
    value: str = "",
    size: str = "",
    placeholder: str = "",
    optional: bool = False,
    longest: int = 200,
) -> str:
    return (
        f'<label class="field {size}"><span>{label}{" <i>(optional)</i>" if optional else ""}</span>'
        f'<input class="input" name="{name}" value="{esc(value)}" maxlength="{longest}"{f' placeholder="{esc(placeholder)}"' if placeholder else ""}{"" if optional else " required"}></label>'
    )


def day(
    label: str, name: str, value: dt.date | None, unset: str = "Choose a date", size: str = "", required: bool = False
) -> str:
    """A date, which can be left out when it says so with unset."""
    return (
        f'<label class="field {size}"><span>{label}</span><input class="input" type="date" name="{name}" value="{value or ""}" '
        f'data-day="{unset}"{" required" if required else f' data-none="{unset}"'}></label>'
    )


def copied(text: str) -> str:
    """A command or an address, with a button that copies it (forms.js)."""
    return f'<div class="copy"><span>{esc(text)}</span><button type="button" class="icon-btn" data-copy title="Copy" aria-label="Copy">{COPY}</button></div>'


def text_of(sent: dict, name: str, what: str = "", longest: int = 200) -> str:
    """A text that was sent, in one line. what names it in the message that it is missing, "" when it may be."""
    value = sent.get(name, "")
    if not isinstance(value, str) or len(value) > longest:
        raise Refused("Compendium couldn’t read the request.")
    value = " ".join(value.split())
    if what and not value:
        raise Refused(f"{what} is missing.", name)
    return value


def word(lib) -> str:
    """What the university calls a term, in lower case."""
    return degree_of(lib).get("term", "semester")


def degree_of(lib) -> dict:
    """Degree.yaml as it is written, {} without one or while it does not read."""
    try:
        found = resolve.read(lib.data / "Degree.yaml")
    except Exception:  # the pages that need it say what is wrong
        return {}
    return found if isinstance(found, dict) else {}


def changed_degree(lib, values: dict) -> tuple:
    """Degree.yaml with values, None taking a key out, as edits.save() takes it; raises Refused."""
    path = lib.data / "Degree.yaml"
    raw = path.read_bytes() if path.is_file() else b""
    text = raw.decode("utf-8") or "# Format: compendium skill, references/degree.schema.json\n"
    try:
        had = resolve.loads(text) or {}
        if not isinstance(had, dict):
            raise Refused("Degree.yaml has a problem to fix first: it must hold names with their values.")
        want = {k: v for k, v in (had | values).items() if v is not None}
        if errors := records.schema_errors(want, "degree.schema.json"):
            raise Refused(f"Degree.yaml has a problem to fix first: {errors[0]}.")
        return path, raw, edits.edited(text, want, resolve.loads, path.name).encode("utf-8")
    except (edits.Unchanged, UnicodeDecodeError) as e:
        raise Refused(str(e)) from None
    except resolve.yaml.YAMLError as e:
        raise Refused(f"Degree.yaml has a problem to fix first: {loaders.problem(e)}.") from None
