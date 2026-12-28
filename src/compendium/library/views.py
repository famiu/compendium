"""What the Library's pages share: their frame (page.html, library.css) with the Ask panel,
the bar of every page, the trail above a file's title, and the pages for what cannot be shown.

The pages themselves are home.py, course_page.py, inbox_page.py, search.py and
degree_pages.py. What a page lists follows from the compendium folder's files and records alone;
each link is an address from addresses.py. A page that shows what a transcript covered, how
many review marks it has, or what a teaching document is about, asks the server's renderer
for its content without waiting for its diagrams (lib.renderer.content(rel, wait=False)).
"""

from __future__ import annotations

import html
import json
import re
from functools import cache
from pathlib import Path

from compendium import ASSETS, config, document, inbox
from compendium.fonts import linked_fonts_css
from compendium.library.addresses import DEGREE, INBOX
from compendium.library.courses import Term

PAGES = Path(__file__).resolve().parent / "pages"  # the Library's own page templates and styles
SHARED = ASSETS / "shared"  # styles every page has in common, documents and MCQ Practice too
FONT_PREFIX = "/_library/fonts/"
esc = html.escape


def listing(names: list[str]) -> str:
    """Names in a sentence: "A, B and C"."""
    return " and ".join(filter(None, (", ".join(names[:-1]), *names[-1:])))


# ---------------------------------------------------------------- page frame


@cache
def fonts_css() -> str:
    return linked_fonts_css(FONT_PREFIX)


def fill(template: str, parts: dict[str, str]) -> str:
    """A template of the pages folder with its {{PLACEHOLDERS}} filled in."""
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: parts[m[1]], (PAGES / template).read_text(encoding="utf-8"))


def styles() -> dict[str, str]:
    return {
        "FONTS_CSS": fonts_css(),
        "ICON": (SHARED / "icon.html").read_text(encoding="utf-8").rstrip(),
        "TOKENS_CSS": (SHARED / "tokens.css").read_text(encoding="utf-8").rstrip(),
        "CONTROLS_CSS": (SHARED / "controls.css").read_text(encoding="utf-8").rstrip(),
        "LIBRARY_CSS": (PAGES / "library.css").read_text(encoding="utf-8").rstrip(),
    }


def part(name: str) -> str:
    """A file of the pages folder that a page carries as it is."""
    return (PAGES / name).read_text(encoding="utf-8").rstrip()


ICONS = {
    "ask": '<path d="M4.5 2.75h7A2.25 2.25 0 0 1 13.75 5v4a2.25 2.25 0 0 1-2.25 2.25H8L5 13.75v-2.5h-.5A2.25 2.25 0 0 1 2.25 9V5A2.25 2.25 0 0 1 4.5 2.75z"/>',
    "close": '<path d="m4 4 8 8M12 4l-8 8"/>',
    "previous": '<path d="M10 3.5 5.5 8l4.5 4.5"/>',
    "next": '<path d="M6 3.5 10.5 8 6 12.5"/>',
    "original": '<path d="M3.8 1.8h5.4l3 3v9.4H3.8z"/><path d="M9.2 1.8v3h3"/>',
    "text": '<path d="M3 4h10M3 8h10M3 12h6"/>',
    "absent": '<path d="M3 3.5h10v10H3zM3 6.5h10M5.5 2v2.5M10.5 2v2.5m-4 4 3 3m0-3-3 3"/>',
    "attended": '<path d="M3 3.5h10v10H3zM3 6.5h10M5.5 2v2.5M10.5 2v2.5m-4.5 5.5 1.5 1.5 2.75-3"/>',
    "blank": '<path d="M3.8 1.8h5.4l3 3v9.4H3.8z"/><path d="M9.2 1.8v3h3M6 9.5h4"/>',
    "ignore": '<circle cx="8" cy="8" r="5.5"/><path d="m4.2 4.2 7.6 7.6"/>',
    "home": '<path d="M2.5 7.2 8 2.5l5.5 4.7v6.3h-3.7V9.7H6.2v3.8H2.5z"/>',
    "inbox": '<path d="M2.2 9.2 4 3h8l1.8 6.2v4H2.2z"/><path d="M2.2 9.2h3.4a2.4 2.4 0 0 0 4.8 0h3.4"/>',
    "degree": '<path d="M8 3 1.5 6.2 8 9.4l6.5-3.2z"/><path d="M4.2 7.8v3.4c1 1 2.3 1.5 3.8 1.5s2.8-.5 3.8-1.5V7.8M14.5 6.2v3.6"/>',
    "delete": '<path d="M2.8 4.2h10.4M6 4.2V2.6h4v1.6M4 4.2l.6 9.2h6.8l.6-9.2M6.8 6.8v4M9.2 6.8v4"/>',
    "more": '<path d="M3.5 8h.01M8 8h.01M12.5 8h.01" stroke-width="2.5"/>',
    "report": '<path d="M4 2.25h5.5L12.5 5v8.75H4zM9.25 2.5v2.75h3M6 8h4.5M6 10.75h3"/>',
    "keys": '<path d="M2 4.5h12v7H2zM4.5 7h.01M7 7h.01M9.5 7h.01M12 7h.01M5.5 9.3h5"/>',
    "settings": '<path d="M2 5h5m4 0h3M2 11h3m4 0h5"/><circle cx="9" cy="5" r="1.75"/><circle cx="7" cy="11" r="1.75"/>',
    "help": '<circle cx="8" cy="8" r="5.75"/><path d="M6.4 6.4a1.6 1.6 0 1 1 2.4 1.4c-.5.3-.8.6-.8 1.2M8 11h.01"/>',
    "pencil": '<path d="m10.8 2.7 2.5 2.5-7.6 7.6-3.2.7.7-3.2z"/>',
    "plus": '<path d="M8 3v10M3 8h10"/>',
    "sign-out": '<path d="M6.5 2.75H3v10.5h3.5M6.5 8h7M10.75 5.25 13.5 8l-2.75 2.75"/>',
    "clip": '<path d="m13.2 7.3-5.6 5.6a3.3 3.3 0 0 1-4.7-4.7l5.8-5.8a2.2 2.2 0 0 1 3.1 3.1l-5.7 5.7a1.1 1.1 0 0 1-1.6-1.6l5.2-5.1"/>',
    "export": '<path d="M8 2.5v7.5M4.8 7 8 10.2 11.2 7M3 13.2h10"/>',
}


def icon(name: str) -> str:
    return (
        '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4" '
        f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>'
    )


def choice(name: str, about: str, drawn: str, attributes: str) -> str:
    """One of the things a menu (pick.html) can do."""
    return f'<button type="button" role="menuitem" {attributes}>{icon(drawn)}<span>{name}<small>{about}</small></span></button>'


def choices(*of: str) -> str:
    """A menu of choice()s."""
    return f'<div class="choices" role="menu" popover="manual">{"".join(of)}</div>'


def tab(key: str, title: str, body: str, count: int = 0, new: int = 0) -> tuple[str, str]:
    """A tab and its section, for tabbed()."""
    n = f'<span class="count">{count}</span>' if count else ""
    return (
        f'<a href="#{key}">{title}{n}{dot(new)}</a>',
        f'<section id="{key}"><h2 class="label">{title}</h2>{body}</section>',
    )


def tabbed(tabs: list[tuple[str, str]]) -> str:
    """A page's sections under their tabs (tabs.js)."""
    return (
        f'<div class="tabrow"><nav class="tabs" aria-label="On this page">{"".join(t for t, _ in tabs)}</nav></div>'
        f'<div class="tabbed" data-tabs>{"".join(s for _, s in tabs)}</div>'
    )


def dot(new: int) -> str:
    """The mark beside a count that some of what it counts is new, or nothing."""
    return f'<span class="dot-new" role="img" aria-label="{new} new" title="{new} new"></span>' if new else ""


def ask_button(path: str, title: str, selection: str = "") -> str:
    """The button of a row that asks about its file, or about a text that goes with it."""
    return (
        f'<button type="button" class="icon-btn needs-js" data-ask="{esc(path)}" data-title="{esc(title)}" '
        f'{f'data-selection="{esc(selection)}" ' if selection else ""}title="Ask about this" '
        f'aria-label="Ask about {esc(title)}">{icon("ask")}</button>'
    )


@cache
def makers() -> dict[str, str]:
    """The logo of each maker of models, by its name in ask.js."""
    return {
        f.stem: re.sub(r"<title>.*?</title>", "", f.read_text(encoding="utf-8")).replace(
            "<svg ", '<svg aria-hidden="true" ', 1
        )
        for f in sorted((ASSETS / "icons").glob("*.svg"))
    }


def ask_panel(lib, subject: dict | None = None) -> str:
    """The Ask panel of a page (ask.html). subject is what a conversation started on the page is
    about, {"path", "title"}, and the requests it suggests, "starts"."""
    shared = {
        f"{name.upper()}_{kind.upper()}": (SHARED / f"{name}.{kind}").read_text(encoding="utf-8").rstrip()
        for name, kind in (("content", "css"), ("article", "css"), ("dates", "js"), ("content", "js"), ("near", "js"))
    }
    return fill(
        "ask.html",
        shared
        | {
            "PAGE": as_json({"dataset": lib.dataset} | (subject or {})),
            "MAKERS": as_json(makers()),
            "UNDO_JS": part("undo.js"),
            "QUESTIONS_CSS": (ASSETS / "questions.css").read_text(encoding="utf-8").rstrip(),
            "QUESTIONS_JS": (ASSETS / "questions.js").read_text(encoding="utf-8").rstrip(),
            "PICKER_CSS": part("picker.css"),
            "PICKER_JS": part("picker.js"),
            "WRITE_CSS": part("write.css"),
            "WRITE_JS": part("write.js"),
            "ASK_JS": part("ask.js"),
            "JOBS_CSS": part("jobs.css"),
            "JOBS_JS": part("jobs.js"),
        },
    ) + part("keys.html")


def as_json(value) -> str:
    """A value for a script element of type application/json."""
    return json.dumps(value, ensure_ascii=False).replace("<", r"\u003c")


def bar(lib, at: str = "") -> str:
    """The Library's part of the bar on every page: the way Home, to the Inbox and the
    Degree page, to Search and Ask, and the menu. at names the one the page is in
    ("home", "inbox", "degree", "search", "reports", "settings" or "help")."""
    from compendium.library import login  # its pages are made of this module's parts

    waiting = len(inbox.rows(lib.data))
    links = [("home", "/", "Home", 0), ("inbox", INBOX, "Inbox", waiting), ("degree", DEGREE, "Degree", 0)]
    site = config.site(lib.data)
    return fill(
        "bar.html",
        {
            "DATES": site["dates"],
            "LINKS": "".join(
                f'<a href="{esc(h)}"{' aria-current="page"' if key == at else ""}>{icon(key)}<span>{t}</span>'
                + (f'<span class="badge">{n}</span>' if n else "")
                + "</a>"
                for key, h, t, n in links
            ),
            "SEARCH_CURRENT": ' aria-current="page"' if at == "search" else "",
            "ASK_BUTTON": part("ask-button.html"),
            "MENU": fill(
                "menu.html",
                {
                    "NAME": esc(site["name"]),
                    "REPORTS_CURRENT": ' aria-current="page"' if at == "reports" else "",
                    "SETTINGS_CURRENT": ' aria-current="page"' if at == "settings" else "",
                    "HELP_CURRENT": ' aria-current="page"' if at == "help" else "",
                    "HELP_ICON": icon("help"),
                    "SETTINGS_ICON": icon("settings"),
                    "REPORTS_ICON": icon("report"),
                    "KEYS_ICON": icon("keys"),
                    "SIGN_OUT_ADDRESS": login.SIGN_OUT,
                    "SIGN_OUT": f'<hr>\n<button type="button" id="sign-out">{icon("sign-out")}Sign out</button>'
                    if login.read(lib.data)
                    else "",
                },
            ),
        },
    )


def trail(steps: list[tuple[str, str]], here: str = "", tools: str = "") -> str:
    """The line above the title of a file's page: the (name, address) of each page it belongs to,
    the file's own name, here, where the page has no title, and what there is to do with it
    (tool)."""
    links = "".join(f'<a href="{esc(href)}">{esc(name)}</a>' for name, href in steps)
    return (
        f'<div class="trail"><nav aria-label="Where this is">{links}'
        + (f'<span aria-current="page">{esc(here)}</span>' if here else "")
        + f'</nav><span class="page-tools">{tools}</span></div>'
    )


def tool(name: str, href: str, title: str) -> str:
    """A link among a page's tools (trail), or nothing without its address."""
    return (
        f'<a class="tb-btn" href="{esc(href)}" title="{esc(title)}">{icon(name.lower())}<span>{name}</span></a>'
        if href
        else ""
    )


def titled(lib, title: str) -> str:
    """The title of a page's tab: what it shows and the compendium's name."""
    return esc(" · ".join(filter(None, (title, config.site(lib.data)["name"]))))


def page(lib, title: str, body: str, at: str = "", script: str = "", subject: dict | None = None) -> str:
    """A page of the Library under its bar, where at says where it is (bar). script is its own
    and subject what Ask takes it to be about (ask_panel). Its body element carries the compendium
    folder's id, which scripts keep what they save under."""
    if lib.addresses.clock_warning:
        body = (
            '<p class="notice">Could not read the time zone in Degree.yaml. Dates use the system time zone.</p>' + body
        )
    return fill(
        "page.html",
        styles()
        | {
            "TITLE": titled(lib, title),
            "BAR": bar(lib, at),
            "BODY": body,
            "DATASET": esc(lib.dataset),
            "SEARCH_DIALOG": part("search-dialog.html"),
            "ASK": ask_panel(lib, subject),
            "SCRIPT": script,
        },
    )


# ---------------------------------------------------------------- pieces


def review_marks(lib, rel: str) -> int | None:
    """How many review marks a transcript has; None when it fails its checks."""
    try:
        return lib.renderer.content(rel, wait=False)["marks"]
    except document.BuildError:
        return None


def unread(term: Term) -> str:
    """The notice on a page that cannot show a term's record."""
    return (
        f'<p class="notice">Term.yaml of {esc(term.name)} could not be read, so nothing is shown from it: {esc(term.error)}</p>'
        if term.error
        else ""
    )


# ---------------------------------------------------------------- other pages


def pdf_page(lib, title: str, src: str, above: str, path: str) -> str:
    """The page that shows a PDF, at path in the compendium folder and src on the site (its raw
    address), in the browser's viewer, under the bar and above, its trail."""
    return fill(
        "pdf.html",
        styles()
        | {
            "TITLE": titled(lib, title),
            "BAR": bar(lib, "home"),
            "TRAIL": above,
            "ASK": ask_panel(lib, {"path": path, "title": Path(path).stem}),
            "SRC": esc(src),
        },
    )


def problems_page(
    lib, title: str, problems: list[str], note: str = "", above: str = "", subject: dict | None = None
) -> str:
    """The page shown instead of a source with problems, each '<line>: <message>' or a message.
    note replaces the sentence above them, above is the page's trail and subject what Ask takes it to be about (page)."""
    items = []
    for p in problems:
        m = re.match(r"(\d+): (.*)", p, re.DOTALL)
        ln, msg = (f"line {m[1]}", m[2]) if m else ("", p)
        items.append(f'<li><span class="ln">{esc(ln)}</span><span class="msg">{esc(msg)}</span></li>')
    note = note or "Compendium can’t open this file. Ask your agent to fix the problems listed below."
    body = (
        above + f'<header class="head">{"" if above else '<p class="kicker">Can’t be shown</p>'}<h1>{esc(title)}</h1>'
        f'<p class="meta"><span>{esc(note)}</span></p></header>'
        f'<details class="fold"{"" if above else " open"}><summary>What’s wrong</summary><ol class="problems sheet">{"".join(items)}</ol></details>'
    )
    return page(lib, title, body, "home" if above else "", subject=subject)


def config_page(lib) -> str:
    """The page shown at every address while the config's problems leave the courses unknown."""
    name = config.CONFIG.as_posix()
    problems = [
        p.removeprefix(f"{lib.data / config.CONFIG}: ").removeprefix("line ") for p in lib.addresses.config_problems
    ]
    return problems_page(
        lib,
        name,
        problems,
        "An error in your settings prevents Compendium from showing your courses. "
        f"Ask your agent to fix {name}, or correct it yourself, then reload this page.",
    )


def not_found(lib) -> str:
    return page(
        lib,
        "Not found",
        '<header class="head"><h1>Nothing here</h1>'
        '<p class="meta"><span>No course or file has this address. It may have been renamed or deleted.</span></p>'
        '</header><p><a class="back" href="/">Back to your courses</a></p>',
    )
