"""The Library: a local web site that shows a compendium folder's coursework, rendered
from its sources.

Usage: compendium serve [--data DIR] [--port N] [--cache DIR]

DIR is the compendium folder; without it, the one holding the working directory.

Its addresses are made from the term records (addresses.py): / is the
term under way (home.py), /<term>/ any term and /<term>/<course>/ a course
(course_page.py), whose class notes, practice material and materials are under notes/,
practice/ and materials/. /inbox is the Inbox (inbox_page.py),
/inbox/find has the agent find coursework (coursework.py) and /reports what became of what was processed (reports.py). ?download on a document's or bank's address returns its
standalone page as a download. A PDF of notes as handed in is served as it is, and ?page=N on its address
returns its page N as an image, for the review dialog. An original that
is a PDF opens in a page that shows it, and ?raw on its address returns the PDF
itself; any other original is returned as a download, and so is a PDF with
?download, and ?thumb on a PDF's address returns its first page as a small image. A
viewed document shows the diagrams not yet drawn as placeholders, which its script
fills in from ?figure=<key> on its address. A POST to a transcript's address reads
or saves the source around one of its review marks (review.py), or undoes the last
change that resolved marks, for the page's review dialog; a POST to a course's
address deletes files picked on the course page; one to /inbox adds a file or takes one out.
/_library/ask/ connects the page to the student's agent (ask.py).

Started by systemd with sockets (socket activation), it serves those and exits
after site.idle_minutes without a request or a turn in progress. Otherwise it listens on
127.0.0.1 and, where there is IPv6, ::1 at --port (default site.port) until stopped. Settings are
read from DIR/.compendium/config.yaml. Requests whose Host names another host
than site.address does are refused. The server writes to the compendium folder
to save conversations and edits, for the Inbox and to delete files picked on a
course page. Rendered content is cached in
--cache (default: the cache folder systemd gives the service, else
the tools' own: compendium.cache_folder), in a folder of its own for each compendium folder
and version of Compendium (cache_key), so a change to either starts a fresh cache.
A document viewed with diagrams left to draw is then rendered into the cache in
the background.
With a password (login.py), every request needs a session but those of the sign-in page and
/_library/info at 127.0.0.1.
/_library/info answers with a key of the compendium folder served (addresses.folder_key),
the address and the server's process id, as JSON.
"""

import argparse
import errno
import hashlib
import json
import mimetypes
import os
import re
import socket
import socketserver
import sys
import tempfile
import threading
import time
import traceback
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote, urlsplit

import yaml

from compendium import (
    ASSETS,
    agents,
    cache_folder,
    config,
    dates,
    diagrams,
    document,
    edits,
    exceptions,
    inbox,
    materials,
    pdf,
    resolve,
    term_edit,
)
from compendium.artist import artists
from compendium.library import (
    ask,
    attachments,
    calendar_page,
    courses,
    coursework,
    help_page,
    inbox_page,
    login,
    photos,
    readings,
    related,
    reports,
    review,
    service,
    settings,
    setup_pages,
    study_page,
    term_form,
    views,
)
from compendium.library.addresses import (
    DEGREE,
    EDIT,
    FIND,
    HELP,
    INBOX,
    NEW,
    PRACTICE,
    REPORTS,
    SETTINGS,
    SETUP,
    Addresses,
    Place,
    folder_key,
    inside,
)
from compendium.library.course_page import course_page
from compendium.library.courses import front_matter
from compendium.library.degree_pages import PLAN, degree_page, plan_page
from compendium.library.forms import Refused
from compendium.library.home import home
from compendium.library.rendering import WORKERS, WORKERS_REST, Renderer, Warmer, cache_key, remove_old_caches
from compendium.library.search import ADDRESS as SEARCH
from compendium.library.search import KINDS, search_page, suggestions
from compendium.library.views import FONT_PREFIX, esc, fill, not_found, tool, trail

FONTS = ASSETS / "fonts"
INFO = "/_library/info"
PHOTOS = ask.PREFIX + "photos/"
SCRIPTS = {
    "/_library/mathlive.js": "mathlive.min.js",
    "/_library/shiki.js": "shiki.min.js",
}  # loaded once a page needs them
SHOWN = {
    "application/pdf",
    "text/plain; charset=utf-8",
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
}  # opened in the browser
MAX_POST = 4 << 20  # bytes: the largest request the review dialog sends
STALE = "These notes have changed since this page was made. Reload the page and try again."
UNDO_SECONDS = 10  # how long the last change that resolved marks can be undone


# ---------------------------------------------------------------- compendium folder


@dataclass
class Undo:
    """The last change to a transcript that resolved marks, undone for UNDO_SECONDS
    while the transcript is as it left it."""

    before: bytes  # the source before the change
    after: str  # the version the change left
    marks: int  # how many marks it resolved
    edited: bool  # whether it also saved an edit
    reopen: int  # the mark, by its place in the list, to open again once undone, or -1
    until: float  # time.monotonic() when it can no longer be undone

    def offer(self) -> str:
        """What the page shows to offer undoing it, with the seconds left and of how many."""
        return json.dumps(
            {
                "marks": self.marks,
                "edited": self.edited,
                "at": self.reopen,
                "seconds": round(self.until - time.monotonic()),
                "of": UNDO_SECONDS,
            }
        )


# ---------------------------------------------------------------- pages


def review_tools(file: Path, version: str, scan: str, pages: int, undo: str) -> str:
    """The review dialog put on a viewed transcript: file is its source, version the
    source's version, scan the address of its scan and pages its number of pages, or
    "" and 0 when the Library cannot show the scan, and undo the offer to undo the last
    change that resolved marks (Undo.offer), or "" when there is none."""
    return fill(
        "review.html",
        {"FILE": esc(str(file)), "VERSION": esc(version), "SCAN": esc(scan), "PAGES": str(pages), "UNDO": esc(undo)},
    )


# ---------------------------------------------------------------- server

EXPORT = tool("Export", "?download", "Download as a page that opens without Compendium")


def reader_data(value: dict) -> str:
    """What a file's page knows of its file, for the scripts of the page and of the Library."""
    return f'<script type="application/json" id="reader-data">{views.as_json(value)}</script>\n'


def unsaved(e: OSError) -> str:
    """Why something could not be saved, for the student."""
    return f"This could not be saved: {e.strerror or e}."


@contextmanager
def received(folder: Path, length: int, source, still):
    """The file a page sends, as a temporary one in folder. still, called once it has arrived, raises when the page may not send it any more."""
    fd, part = tempfile.mkstemp(".part", ".", folder)
    part = Path(part)
    try:
        with os.fdopen(fd, "wb") as f:
            while length > 0:
                got = source.read(min(length, 1 << 20))
                if not got:
                    raise ConnectionError("the page closed before the file had arrived")
                f.write(got)
                length -= len(got)
        still()
        yield part
    finally:
        part.unlink(missing_ok=True)


class Library:
    def __init__(self, data: Path, cache_dir: Path, address: str, workers: int = 1):
        self.data = data
        self.dataset = hashlib.sha256(os.fsencode(data.resolve())).hexdigest()[:24]
        self.address, self.host = address, urlsplit(address).hostname
        self.renderer = Renderer(data, cache_dir, workers)
        self.writing = threading.Lock()  # one edit of the compendium folder at a time
        self.ask = ask.Conversations(data)
        self.readings = readings.Readings(data)
        self.calendar_fault = ""  # why the published calendar is behind (calendar_page.py)
        self.undo: dict[str, Undo] = {}  # by transcript, the last change that resolved marks
        self.active = 0
        self.last = time.monotonic()
        self.state = threading.Lock()
        self.addresses = Addresses(data)  # made again for each request

    def allowed_host(self, value: str | None, path: str) -> bool:
        # The port is not compared: a request sent to the wrong site differs in its name.
        # The tools ask what the Library serves by its number, whatever its address is.
        host = urlsplit(f"//{value or ''}").hostname
        return host == self.host or (path, host) == (INFO, "127.0.0.1")

    def route(self, path: str, query: str) -> tuple[int, dict[str, str], bytes]:
        """Status, headers and body for a GET of path (decoded) with query."""
        if path == ask.PREFIX + "agents":
            return self.reply(200, self.ask.available())
        if path == ask.PREFIX + "models":
            agent = dict(parse_qsl(query)).get("agent")
            return (
                self.reply(200, agents.models(agent, self.data))
                if agent in agents.AGENTS
                else self.reply(404, {"error": "No such agent."})
            )
        if path == ask.PREFIX + "conversations":
            return self.reply(200, {"conversations": self.ask.summaries()})
        if path == ask.PREFIX + "files":
            self.addresses = Addresses(self.data)
            return self.reply(
                200,
                {
                    "files": [
                        {"path": f.rel, "title": f.title, "about": f"{f.course.name} · {KINDS[f.kind]}"}
                        for f in courses.files(self, self.addresses.visible)
                    ]
                },
            )
        if path.startswith(PHOTOS):
            photo = photos.file(self.data, path.removeprefix(PHOTOS))
            return (
                (200, {"Content-Type": "image/jpeg", "Cache-Control": "private, max-age=86400"}, photo.read_bytes())
                if photo
                else self.reply(404, {"error": "This photo is gone."})
            )
        if path == ask.PREFIX + "open":
            return self.asked_about(dict(parse_qsl(query)).get("file", ""))
        if path.startswith(ask.PREFIX):
            return self.reply(404, {"error": "No such address."})
        if path.startswith(FONT_PREFIX):
            name = path[len(FONT_PREFIX) :]
            f = FONTS / name
            if "/" in name or not name.endswith(".woff2") or not f.is_file():
                return self.html(404, not_found(self))
            return 200, {"Content-Type": "font/woff2", "Cache-Control": "max-age=86400"}, f.read_bytes()
        if path in SCRIPTS:
            return (
                200,
                {"Content-Type": "text/javascript; charset=utf-8", "Cache-Control": "max-age=86400"},
                (ASSETS / "js" / SCRIPTS[path]).read_bytes(),
            )
        if path == INFO:
            return (
                200,
                {"Content-Type": "application/json", "Cache-Control": "no-store"},
                json.dumps({"folder": folder_key(self.data), "address": self.address, "pid": os.getpid()}).encode(),
            )
        self.addresses = Addresses(self.data)
        if self.addresses.config_problems:
            return self.html(422, views.config_page(self))
        if path == SETUP or (path == "/" and setup_pages.under_way(self)):
            return (
                302,
                {
                    "Location": setup_pages.current(self) if setup_pages.under_way(self) else "/",
                    "Cache-Control": "no-store",
                },
                b"",
            )
        if path.startswith(SETUP + "/"):
            text = setup_pages.step_page(self, path.removeprefix(SETUP + "/")) if setup_pages.under_way(self) else None
            return self.html(200, text) if text else (302, {"Location": "/", "Cache-Control": "no-store"}, b"")
        if path == "/":
            self.renderer.prune()
            return self.html(200, home(self))
        if path in (INBOX + "/", FIND + "/", REPORTS + "/", DEGREE + "/", SETTINGS + "/", HELP + "/"):
            return 301, {"Location": path.rstrip("/")}, b""
        if path == INBOX:
            return self.html(200, inbox_page.inbox_page(self))
        if path == FIND:
            return self.html(200, coursework.coursework_page(self))
        if path == REPORTS:
            return self.html(200, reports.reports_page(self))
        if path == HELP:
            return self.html(200, help_page.help_page(self))
        if path == SETTINGS:
            return self.html(200, settings.settings_page(self))
        if path.startswith(SETTINGS + "/"):
            text = settings.part_page(self, path.removeprefix(SETTINGS + "/"))
            return self.html(200, text) if text else self.html(404, not_found(self))
        if path == NEW:
            return self.html(200, term_form.new_page(self))
        if path.startswith(EDIT + "/"):
            text = term_form.edit_page(self, path.removeprefix(EDIT + "/"))
            return self.html(200, text) if text else self.html(404, not_found(self))
        if path == DEGREE:
            return self.html(*degree_page(self))
        if path == PLAN:
            return self.html(*plan_page(self))
        if path == SEARCH:
            params = dict(parse_qsl(query))
            words = params.get("q", "")
            if params.get("suggest") == "1":
                return self.reply(200, suggestions(self, words, params.get("from", "")))
            return self.html(200, search_page(self, words, params.get("course", ""), params.get("kind", "")))
        place = self.addresses.place(path)
        if place is None:
            return self.html(404, not_found(self))
        if place.kind in ("term", "course"):
            if not path.endswith("/"):
                return 301, {"Location": quote(path) + "/"}, b""
            self.renderer.prune()
            text = (
                home(self, place.term)
                if place.kind == "term"
                else course_page(self, place.term, place.course, dict(parse_qsl(query)).get("event", ""))
            )
            return self.html(200, text) if text else self.html(404, not_found(self))
        if place.kind == "clash":
            name = place.rel.rsplit("/", 1)[1]
            return self.html(
                422,
                views.problems_page(
                    self,
                    name,
                    [
                        f"Two practice files have this name, {name}.md and {name}.yaml, so neither can be shown: rename one."
                    ],
                ),
            )
        if not (self.data / place.rel).is_file() or not inside(self.data, self.data / place.rel):
            return self.html(404, not_found(self))
        if place.kind in ("original", "notes"):
            params = dict(parse_qsl(query, keep_blank_values=True))
            if "page" in params and courses.is_pdf(place.rel) and not {"raw", "download", "thumb"}.intersection(params):
                return self.scan_page(place.rel, params["page"])
            return self.original(place, query.split("&"))
        figure = dict(parse_qsl(query)).get("figure")
        if figure is not None and place.kind != "bank":
            return self.figure(place.rel, figure)
        return self.material(place, "download" in query.split("&"))

    def asked_about(self, rel: str) -> tuple[int, dict[str, str], bytes]:
        """What a question is about: its page, or a file the student added to it or left in the Inbox."""
        self.addresses = Addresses(self.data)
        file = Path(os.path.normpath(self.data / rel))
        if not file.is_relative_to(self.data) or not inside(self.data, file) or not file.is_file():
            return self.html(404, not_found(self))
        rel = file.relative_to(self.data).as_posix()
        photo = rel.removeprefix(photos.FOLDER.as_posix() + "/")
        address = PHOTOS + quote(photo) if photo != rel else self.addresses.checked(rel)
        if address:
            return 302, {"Location": address, "Cache-Control": "no-store"}, b""
        if not attachments.PATH.fullmatch(rel) and not rel.startswith(inbox.INBOX + "/"):
            return self.html(404, not_found(self))
        kind = (
            "text/plain; charset=utf-8"
            if file.suffix.lower() in materials.TEXTS
            else mimetypes.guess_type(file.name)[0]
        )
        shown = kind in SHOWN  # any other could run as a page of this site
        return (
            200,
            {
                "Content-Type": kind if shown else "application/octet-stream",
                "Content-Disposition": f"{'inline' if shown else 'attachment'}; filename*=UTF-8''{quote(file.name)}",
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
            },
            file.read_bytes(),
        )

    def figure(self, rel: str, key: str) -> tuple[int, dict[str, str], bytes]:
        """A diagram of the document at rel, named by its key (diagrams.figure_key):
        {"svg", "width"}, or {"error"} with status 422 when it fails to draw, or 409
        when the document no longer has it."""
        try:
            found = [
                (k, code, line)
                for k, code, line in document.diagram_blocks(document.decoded((self.data / rel).read_bytes()))
                if diagrams.figure_key(k, code) == key
            ]
        except (OSError, document.BuildError):
            found = []
        if not found:
            return self.reply(409, {"error": "The document has changed since this page was made. Reload the page."})
        k, code, line = found[0]
        try:
            fig = self.renderer.figure(k, code)
        except diagrams.DiagramError as e:
            return self.reply(422, {"error": f"Line {line}: the {k} block failed: {e}"})
        return self.reply(200, {"svg": fig["svg"], "width": fig["width"]})

    def post(self, path: str, headers, body: bytes) -> tuple[int, dict[str, str], bytes]:
        """Status, headers and body for a POST of a request of the review tools
        (review.html) to a transcript's address, of the course page's tools to delete
        (pick.html) to a course's address, or of the Inbox page to its (path, decoded)."""
        reply = self.reply
        if not self.own(headers) or headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            return reply(403, {"error": "Only Compendium's own pages can change your compendium."})
        if path.startswith(ask.PREFIX):
            return reply(*self.ask.post(path.removeprefix(ask.PREFIX), body, self.renderer))
        if path == login.SIGN_OUT:
            return login.sign_out(self, headers)
        self.addresses = Addresses(self.data)
        if self.addresses.config_problems:
            return reply(
                422,
                {
                    "error": f"Nothing was changed: {config.CONFIG.as_posix()} has a problem to fix. Reload the page to see it."
                },
            )
        if path == INBOX:
            return self.inbox_request(body)
        if path == readings.PREFIX + "timetable":
            return self.read_for(body, readings.timetable)
        if path == readings.PREFIX + "study":
            return self.read_for(body, study_page.make)
        if path == NEW or path.startswith(EDIT + "/"):
            return self.form(
                body,
                lambda sent: term_form.save(self, path.removeprefix(EDIT + "/") if path != NEW else None, sent),
                self.writing,
                True,
            )
        if path == SETUP or path.startswith(SETUP + "/"):
            return self.form(
                body, lambda sent: setup_pages.save(self, path.removeprefix(SETUP).lstrip("/"), sent), self.writing
            )
        if path == login.ADDRESS:  # a wrong password takes a while, which holds up no other edit
            status, about, data = self.form(body, lambda sent: login.save(self, sent), nullcontext())
            return status, about | (login.cookie(self) if status == 200 else {}), data
        if path.startswith(SETTINGS + "/"):
            key = path.removeprefix(SETTINGS + "/")
            return self.form(
                body,
                lambda sent: settings.save(self, key, sent),
                nullcontext() if key in settings.WAITING else self.writing,
                key == "studies",
            )
        place = self.addresses.place(path)
        if place and place.kind == "course" and path.endswith("/") and self.course_dir(place).is_dir():
            return self.delete(place, body)
        if not place or place.kind != "transcript" or not (self.data / place.rel).is_file():
            return reply(404, {"error": "This address is not a page of transcribed notes."})
        return self.review(place.rel, body)

    def form(self, body: bytes, save, writing, dated: bool = False) -> tuple[int, dict[str, str], bytes]:
        """The reply to a form (forms.js), which save saves: it takes what was sent and gives the reply, or
        None when there is no such form. It runs within writing. dated is whether the calendar is made from what it saves."""
        try:
            sent = json.loads(body)
            if not isinstance(sent, dict):
                raise ValueError(sent)
        except ValueError:
            return self.reply(400, {"error": "Compendium couldn’t read the request."})
        try:
            with writing:
                done = save(sent)
        except Refused as e:
            return self.reply(422, {"error": str(e)} | ({"at": e.at} if e.at else {}))
        except (edits.Unchanged, edits.Changed) as e:
            return self.reply(409, {"error": str(e)})
        except OSError as e:
            traceback.print_exc()
            return self.reply(500, {"error": unsaved(e)})
        if done is None:
            return self.reply(404, {"error": "No such address."})
        if dated:
            calendar_page.republish(self)
        return self.reply(200, done)

    def read_for(self, body: bytes, read) -> tuple[int, dict[str, str], bytes]:
        """The reply to a page that has an agent read something for it, as read does, once it is read, or that stops this ({"stop": key})."""
        try:
            sent = json.loads(body)
            if isinstance(sent.get("stop"), str):
                self.readings.stop(sent["stop"])
                return self.reply(200, {})
        except (ValueError, AttributeError):
            return self.reply(400, {"error": "Compendium couldn’t read the request."})
        return self.reply(*read(self.readings, sent))

    def review(self, rel: str, body: bytes) -> tuple[int, dict[str, str], bytes]:
        """The reply to a request of the review dialog of the transcript at rel, one of
        {"action", "version"} with "read" or "save" and a mark, "refer" or "resolve" and
        "marks", or "undo". version is the source's that the page was made from."""
        reply = self.reply

        def mark_of(d: dict) -> dict:
            mark = {
                "src": str(d["src"]),
                "at": [int(x) for x in d["at"]],
                "block": [int(x) for x in d["block"]],
                "nth": int(d["nth"]),
            }
            if len(mark["at"]) != 2 or len(mark["block"]) != 2:
                raise ValueError(mark)
            return mark

        try:
            req = json.loads(body)
            action, version = req["action"], str(req["version"])
            if action in ("refer", "resolve"):  # several marks: where they are, to ask about them, or removing them
                marks = [mark_of(d) for d in req["marks"]]
            elif action in ("read", "save"):
                mark = mark_of(req)
            elif action != "undo":
                raise ValueError(action)
            if action == "save":
                new_block, resolve_it, reopen = str(req["text"]), bool(req["resolve"]), int(req["reopen"])
        except (ValueError, KeyError, TypeError):
            return reply(400, {"error": "Compendium couldn’t read the request."})
        with self.writing:
            raw = (self.data / rel).read_bytes()
            if action == "undo":
                return self.take_back(rel, raw, version)
            if review.version(raw) != version:
                return reply(409, {"error": STALE})
            text = document.decoded(raw)
            try:
                if action == "read":
                    return reply(200, review.read(text, mark))
                if action == "refer":
                    return reply(200, {"marks": [review.where(text, m) for m in marks]})
                if action == "resolve":
                    out, removed = review.resolve(text, marks), len(marks)
                    edited, reopen = False, -1
                else:
                    edited = new_block.rstrip("\n") != review.read(text, mark)["text"].rstrip("\n")
                    out, removed = review.save(text, mark, new_block, resolve_it)
            except review.Conflict as e:
                return reply(409, {"error": f"{str(e)[0].upper()}{str(e)[1:]}. Reload the page and try again."})
            new = review.encoded(out, raw)
            if refused := self.rewrite(rel, raw, new):
                return refused
            if removed:
                self.undo[rel] = Undo(
                    raw, review.version(new), int(removed), edited, reopen, time.monotonic() + UNDO_SECONDS
                )
            return reply(200, {"removed": bool(removed)})

    def take_back(self, rel: str, raw: bytes, version: str) -> tuple[int, dict[str, str], bytes]:
        """Undo the last change that resolved marks in the transcript at rel, now raw. Only
        while it is as the change left it: anything written since stays."""
        last = self.undo.get(rel)
        if not last:
            return self.reply(409, {"error": "Compendium restarted and can no longer undo that change."})
        if last.until <= time.monotonic():
            return self.reply(409, {"error": "The time to undo this has passed."})
        if review.version(raw) != version or last.after != version:
            return self.reply(409, {"error": "The notes changed again. Compendium can no longer undo this edit."})
        if refused := self.rewrite(rel, raw, last.before):
            return refused
        del self.undo[rel]
        return self.reply(200, {})

    def rewrite(self, rel: str, raw: bytes, new: bytes) -> tuple[int, dict[str, str], bytes] | None:
        """Write new as the transcript at rel, which held raw, and keep its page in the
        cache; or the reply that refuses to, when new has problems or the file has changed."""
        src = self.data / rel
        try:
            content = self.renderer.render(rel, new)
        except document.BuildError as e:
            return self.reply(
                422,
                {
                    "error": "Compendium couldn’t save your edit because it would introduce these problems.",
                    "problems": e.problems,
                },
            )
        try:
            edits.save((src, raw, new))
        except edits.Changed:
            return self.reply(409, {"error": STALE})
        except OSError as e:
            return self.reply(500, {"error": unsaved(e)})
        self.renderer.store(rel, content, src.stat().st_mtime_ns)
        return None

    def delete(self, place: Place, body: bytes) -> tuple[int, dict[str, str], bytes]:
        """Delete the practice files or the materials a course page names, each as the page showed
        it: {"action": "delete", "from": "practice" or "materials", "files": [{"path",
        "version"}, ...]}. A material goes with all its copies and its text version. If any is
        gone or has changed since the page was made, none is deleted."""
        reply, folder = self.reply, self.course_dir(place)
        try:
            req = json.loads(body)
            if req["action"] != "delete" or req["from"] not in ("practice", "materials"):
                raise ValueError(req)
            files = [(str(f["path"]), str(f["version"])) for f in req["files"]]
            names = [n for n, _ in files]
            if (
                not files
                or len(set(names)) != len(names)
                or (req["from"] == "practice" and any("/" in n or not PRACTICE.fullmatch(n) for n in names))
            ):
                raise ValueError(names)
        except (ValueError, KeyError, TypeError):
            return reply(400, {"error": "Compendium couldn’t read the request."})
        with self.writing:
            chosen = []
            course = courses.course(self, place.term, folder)
            listed = {i.source: i for i in course.materials} if course and req["from"] == "materials" else {}
            for name, version in files:
                item = listed.get(name)
                paths = (
                    courses.files_of(course, item)
                    if item
                    else [folder / "Practice" / name]
                    if req["from"] == "practice"
                    else []
                )
                if not paths or not all(p.is_file() for p in paths) or courses.stamp(paths) != version:
                    return reply(
                        409,
                        {
                            "error": f"{name.rsplit('/', 1)[-1]} has changed or gone since this page was made, so nothing "
                            "was deleted. Reload the page and try again."
                        },
                    )
                chosen += paths
            for path in chosen:
                path.unlink()
        return reply(200, {"deleted": len(files)})

    def inbox_request(self, body: bytes) -> tuple[int, dict[str, str], bytes]:
        """The reply to a request of the Inbox page: {"action": "remove", "name", "version"} deletes
        the files a row of it stands for, unless they have changed since; {"action": "show"} opens the folder on this
        computer; and {"action": "class", "kind", "on", "classes": [{"term", "course", "date", "at"}, ...]}
        is mark_classes'."""
        folder = self.data / inbox.INBOX
        try:
            req = json.loads(body)
            if req["action"] == "class":
                if req["kind"] not in exceptions.KINDS or not req["classes"]:
                    raise ValueError(req["kind"])
                marked: dict[str, list[dict]] = {}
                for c in req["classes"]:
                    marked.setdefault(str(c["term"]), []).append(
                        {"date": str(c["date"]), "course": str(c["course"]), "kind": req["kind"]}
                        | ({"at": str(c["at"])} if c.get("at") else {})
                    )
                return self.mark_classes(marked, bool(req["on"]))
            if req["action"] not in ("remove", "show"):
                raise ValueError(req["action"])
            name, version = (str(req["name"]), str(req["version"])) if req["action"] == "remove" else ("", "")
        except (ValueError, KeyError, TypeError):
            return self.reply(400, {"error": "Compendium couldn’t read the request."})
        if req["action"] == "show":
            folder.mkdir(exist_ok=True)
            return (
                self.reply(200, {})
                if service.show(folder)
                else self.reply(500, {"error": f"The folder could not be opened. It is at {folder}."})
            )
        with self.writing:
            files = inbox.rows(self.data).get(name)
            if not files:
                return self.reply(409, {"error": f"{name} is no longer in the Inbox."})
            if courses.stamp(files) != version:
                return self.reply(
                    409, {"error": f"{name} has changed since this page was made, so nothing was deleted."}
                )
            inbox.remove(self.data, files)
        return self.reply(200, {})

    def mark_classes(self, marked: dict[str, list[dict]], on: bool) -> tuple[int, dict[str, str], bytes]:
        """Record classes, by the address of their term, as missed or as having no notes to come
        (exceptions.py), or take that back: all of them, or none when one cannot be."""
        terms = {s.slug: s for s in self.addresses.visible}
        if not marked.keys() <= terms.keys():
            return self.reply(409, {"error": "The course list has changed. Reload the page."})
        with self.writing:
            try:
                files = [exceptions.marked(terms[slug].folder, entries, on) for slug, entries in marked.items()]
            except edits.Unchanged as e:
                return self.reply(409, {"error": str(e)})
            except (ValueError, KeyError, yaml.YAMLError):
                return self.reply(422, {"error": "Open Home to see what needs fixing in Term.yaml."})
            try:
                edits.save(*files)
            except edits.Changed as e:
                return self.reply(409, {"error": str(e)})
            except OSError as e:
                return self.reply(500, {"error": unsaved(e)})
        return self.reply(200, {})

    def own(self, headers) -> bool:
        """Whether a request comes from one of the Library's own pages: a page elsewhere, another
        port of this computer included, sends its own Origin."""
        return headers.get("Origin") == self.address

    def still(self, headers) -> None:
        """Raises login.SignedOut unless a request may still change something, now that all of it has arrived."""
        if not login.signed_in(self, headers):
            raise login.SignedOut

    def add(self, name: str, headers, length: int, source) -> tuple[int, dict[str, str], bytes]:
        """Put a file sent by the Inbox page (POST /inbox?file=<its path>) in the Inbox, read from source."""
        folder = inbox_page.folder_for(self.data, name) if self.own(headers) else None
        if folder is None:
            return self.reply(403, {"error": f"{name} cannot be added."})
        with received(folder, length, source, lambda: self.still(headers)) as part, self.writing:
            path = inbox_page.free_name(folder, name.split("/")[-1])
            part.replace(path)
        return self.reply(200, {"name": path.name})

    def attach(self, name: str, headers, length: int, source) -> tuple[int, dict[str, str], bytes]:
        """Keep a file of the student's own, read from source, for a question."""
        if not self.own(headers) or not (folder := attachments.folder(self.data)):
            return self.reply(403, {"error": f"{name} cannot be added."})
        with received(folder, length, source, lambda: self.still(headers)) as part:
            path = attachments.add(self.data, name, part)
        self.ask.forget(attachments.unsent(self.data, self.ask.sent()))
        return self.reply(200, {"path": path})

    def add_photo(self, headers, length: int, source) -> tuple[int, dict[str, str], bytes]:
        """Keep a photo or PDF of the student's work, read from source, for an answer."""
        if not self.own(headers):
            return self.reply(403, {"error": "Only Compendium's own pages can change your compendium."})
        try:
            with received(photos.folder(self.data), length, source, lambda: self.still(headers)) as part:
                return self.reply(200, {"photos": photos.add(self.data, part)})
        except photos.Refused as e:
            return self.reply(422, {"error": str(e)})

    @staticmethod
    def reply(status: int, value: dict) -> tuple[int, dict[str, str], bytes]:
        """A JSON reply for the current request only."""
        return status, {"Content-Type": "application/json", "Cache-Control": "no-store"}, json.dumps(value).encode()

    def course_dir(self, place: Place) -> Path:
        return place.term.folder / place.course

    def material(self, place: Place, download: bool) -> tuple[int, dict[str, str], bytes]:
        """The page of a transcript, practice document, MCQ bank or text version of a material."""
        rel = place.rel
        name = rel.rsplit("/", 1)[1]
        try:
            if place.kind == "bank":
                text, problems = self.renderer.bank(rel, "" if download else self.around_bank(place))
            else:
                content = self.renderer.content(rel, wait=download)
                text, problems = self.renderer.page(content, None if download else self.around(place, content)), []
        except document.BuildError as e:
            text, problems = None, e.problems
        if problems:
            title = courses.title(rel)
            return self.html(
                422,
                views.problems_page(
                    self,
                    title,
                    problems,
                    above=trail(self.steps(place)),
                    subject={"path": rel, "title": title, "starts": ["Fix this file so that it opens"]},
                ),
            )
        headers = {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"}
        if download:
            stem = name.rsplit(".", 1)[0]
            headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(stem + '.html')}"
        else:
            headers["Content-Security-Policy"] = (
                "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; "
                "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
                "base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
            )
        return 200, headers, text.encode("utf-8")

    def around(self, place: Place, content: dict) -> tuple[str, str]:
        """What a viewed document has around its content: in its bar the Library's links, a
        transcript's review tools, the answer boxes of practice, the search and source dialogs
        and what draws its pending diagrams, and above its title the trail."""
        rel = place.rel
        up, up_href = self.course_link(place)
        own, tools = "", ""
        if place.kind == "material":
            own = tool("Original", self.original_of(place), "The file this text was made from")
        elif place.kind == "transcript":
            notes = courses.transcripts(self, self.course_dir(place))
            at = next(n for n, i in enumerate(notes) if i.rel == rel)
            own = (
                tool("Previous", notes[at + 1].href if at + 1 < len(notes) else "", "The class before")
                + tool("Next", notes[at - 1].href if at > 0 else "", "The class after")
                + tool("Original", self.handed_in(rel), "The notes this text was made from")
            )
            last = self.undo.get(rel)
            live = last and last.after == content["version"] and last.until - time.monotonic() >= 1
            tools = review_tools(self.data / rel, content["version"], *self.scan(rel), last.offer() if live else "")
        reader = {
            "dataset": self.dataset,
            "path": self.addresses.of(rel),
            "course": up,
            "reference": rel,
            "courseUrl": up_href,
            "title": courses.title(rel),
            "version": content["version"],
            "related": related.groups(self, Path(rel)),
        }
        out = (
            views.bar(self, "home")
            + reader_data(reader)
            + tools
            + fill("search-dialog.html", {})
            + views.part("reference.html")
            + views.ask_panel(self, {"path": rel, "title": courses.title(rel)})
        )
        if place.kind == "practice":
            out += views.part("answers.html")
        if content["pending"]:
            out += fill("figures.html", {})
            if self.renderer.warmer:
                self.renderer.warmer.add(rel)  # complete in the cache for the next time
        return out, trail(self.steps(place), tools=own + EXPORT)

    def around_bank(self, place: Place) -> str:
        """What a viewed MCQ bank has above it: the bar, the trail and the Ask panel. The page puts
        its own menu in .app-tools."""
        version = hashlib.sha256((self.data / place.rel).read_bytes()).hexdigest()
        return (
            f'<header class="topbar"><div class="topbar-in">{views.bar(self, "home")}</div></header>'
            + trail(self.steps(place), tools=EXPORT + '<span class="app-tools"></span>')
            + reader_data({"version": version})
            + views.ask_panel(self, {"path": place.rel, "title": courses.title(place.rel)})
        )

    def steps(self, place: Place) -> list[tuple[str, str]]:
        """The pages a file's page belongs to, as trail() takes them: its course and the tab it is in."""
        name, href = self.course_link(place)
        key, tab = {
            "transcript": ("notes", "Notes"),
            "notes": ("notes", "Notes"),
            "practice": ("practice", "Study"),
            "bank": ("practice", "Study"),
        }.get(place.kind, ("materials", "Materials"))
        return [(name, href), (tab, f"{href}#{key}")]

    def course_link(self, place: Place) -> tuple[str, str]:
        """The name and the address of the course a page belongs to."""
        return courses.course_name(self, place.term, place.course), place.term.course_href(place.course)

    def original_of(self, place: Place) -> str:
        """The address of the original that a text version was made from, its source in the
        front matter, or "" when that is not one of the course's originals."""
        source = front_matter(self.data / place.rel).get("source")
        if not isinstance(source, str):
            return ""
        target = Path(os.path.normpath(place.term.folder / source))
        if (
            not target.is_relative_to(self.course_dir(place) / "Materials" / "Originals")
            or not target.is_file()
            or not inside(self.data, target)
        ):
            return ""
        return self.addresses.checked(target.relative_to(self.data).as_posix()) or ""

    def original(self, place: Place, flags: list[str]) -> tuple[int, dict[str, str], bytes]:
        """An original: a PDF opens in a page that shows it in the browser's viewer, with ?raw
        it is the PDF itself. A text is shown as it is, and any other file, or one with
        ?download, is a download."""
        rel = place.rel
        target = self.data / rel
        name = rel.rsplit("/", 1)[1]
        is_pdf = courses.is_pdf(name)
        if is_pdf and "thumb" in flags:
            image = self.renderer.thumb(rel)
            if image is None:
                return self.html(404, not_found(self))
            return 200, {"Content-Type": "image/jpeg", "Cache-Control": "private, max-age=300"}, image
        if is_pdf and "raw" not in flags and "download" not in flags:
            address, written = (
                self.addresses.of(rel),
                Path(rel.replace("/Originals/", "/Transcribed/", 1)).with_suffix(".md").as_posix(),
            )
            text = (
                self.addresses.checked(written)
                if inside(self.data, self.data / written) and (self.data / written).is_file()
                else ""
            )
            above = trail(
                self.steps(place),
                Path(name).stem,
                tool("Text", text or "", "The text made from this file")
                + tool("Export", address + "?download", "Download this file"),
            )
            status, headers, text = self.html(200, views.pdf_page(self, name, address + "?raw", above, rel))
            headers["Content-Security-Policy"] = headers["Content-Security-Policy"] + "; frame-src 'self'"
            return status, headers, text
        is_text = Path(name).suffix.lower() in materials.TEXTS
        shown = (is_pdf or is_text) and "download" not in flags
        return (
            200,
            {
                "Content-Type": "application/pdf"
                if is_pdf
                else "text/plain; charset=utf-8"
                if is_text
                else mimetypes.guess_type(name)[0] or "application/octet-stream",
                "Content-Disposition": f"{'inline' if shown else 'attachment'}; filename*=UTF-8''{quote(name)}",
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
            },
            target.read_bytes(),
        )

    def notes_of(self, rel: str) -> Path | None:
        """The notes that the transcript at rel was made from, by their name: the PDF, else the first."""
        path = self.data / rel
        files = [
            f
            for f in resolve.note_files(path.parents[2], resolve.ORIGINALS)
            if f.stem == path.stem and inside(self.data, f)
        ]
        return resolve.main_file(files) if files else None

    def handed_in(self, rel: str) -> str:
        """The address of the notes a transcript was made from, or "" without them."""
        notes = self.notes_of(rel)
        return self.addresses.checked(notes.relative_to(self.data).as_posix()) or "" if notes else ""

    def scan(self, rel: str) -> tuple[str, int]:
        """The address of the PDF a transcript was made from and its number of pages; "" and
        0 when the Library cannot show it."""
        notes, address = self.notes_of(rel), self.handed_in(rel)
        pages = pdf.page_count(notes) if address and courses.is_pdf(notes.name) else 0
        return (address, pages) if pages else ("", 0)

    def scan_page(self, rel: str, page: str) -> tuple[int, dict[str, str], bytes]:
        """A page of the PDF at rel as an image, by its number."""
        if not re.fullmatch(r"[0-9]{1,8}", page) or not 1 <= int(page) <= pdf.page_count(self.data / rel):
            return self.html(404, not_found(self))
        image = self.renderer.scan_page(rel, int(page))
        if image is None:
            return self.html(404, not_found(self))
        return 200, {"Content-Type": "image/jpeg", "Cache-Control": "private, max-age=300"}, image

    @staticmethod
    def html(status: int, text: str) -> tuple[int, dict[str, str], bytes]:
        return (
            status,
            {
                "Content-Type": "text/html; charset=utf-8",
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'none'; script-src 'self' 'unsafe-inline'; "
                "style-src 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; "
                "base-uri 'none'; form-action 'self'; frame-ancestors 'self'",
            },
            text.encode("utf-8"),
        )


class Handler(BaseHTTPRequestHandler):
    library: Library
    server_version = "Library"
    protocol_version = "HTTP/1.1"
    length = 0  # bytes of its body

    def measured(self) -> bool:
        """Whether the length of a request's body is known. A body that is not read ends the connection:
        what it holds would be taken for the next request."""
        lengths = set(self.headers.get_all("Content-Length") or ["0"])
        known = (
            len(lengths) == 1
            and bool(re.fullmatch("[0-9]{1,18}", *lengths))
            and "Transfer-Encoding" not in self.headers
        )
        self.length = int(*lengths) if known else 0
        if not known or (self.length and self.command != "POST"):
            self.close_connection = True
        return known

    def do_GET(self) -> None:
        self.respond()

    def do_HEAD(self) -> None:
        self.respond()

    def do_POST(self) -> None:
        self.respond()

    def events(self, query: str) -> None:
        """Send events until the page closes the stream. On reconnection its last id
        takes the place of the count in the address."""
        chats = self.library.ask
        params = dict(parse_qsl(query, keep_blank_values=True))
        key = params.get("c")
        try:
            after = int(self.headers.get("Last-Event-ID") or params.get("after", 0))
            if after < 0:
                raise ValueError
        except ValueError:
            self.answer(*self.library.reply(400, {"error": "Invalid event number."}))
            return
        if key is not None and key not in chats.chats:
            self.answer(*self.library.reply(404, {"error": "This conversation is gone."}))
            return
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            for count, message in chats.events(key, after):
                if not login.signed_in(self.library, self.headers):
                    break
                line = f"id: {count}\ndata: {json.dumps(message)}\n\n" if message is not None else ":\n\n"
                self.wfile.write(line.encode())
        except OSError:  # the page closed
            pass

    def respond(self) -> None:
        lib = self.library
        with lib.state:
            lib.active += 1
        try:
            if not self.measured():
                self.answer(*lib.reply(400, {"error": "Compendium couldn’t read the request."}))
                return
            dates.use(lib.data)
            u = urlsplit(self.path)
            path = unquote(u.path)
            asking = path.startswith(ask.PREFIX)
            if asking and (
                not lib.allowed_host(self.headers.get("Host"), self.path)
                or self.headers.get("Origin", lib.address) != lib.address
                or self.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none")
            ):
                self.close_connection = True
                self.answer(*lib.reply(403, {"error": "Only Compendium's own pages can ask."}))
                return
            if not lib.allowed_host(self.headers.get("Host"), self.path):
                status, headers, data = (
                    421,
                    {"Content-Type": "text/plain; charset=utf-8"},
                    b"This server answers only to its own address.\n",
                )
            else:
                closed = True
                try:
                    if (closed := login.gate(lib, self, path, INFO)) is not None:
                        status, headers, data = closed
                    elif self.command == "POST":
                        length = self.length
                        file = dict(parse_qsl(u.query)).get("file") if u.path == INBOX else None
                        if file is not None:
                            self.close_connection = True  # a refused file is not read
                            status, headers, data = lib.add(file, self.headers, length, self.rfile)
                        elif path == ask.PREFIX + "attach":
                            self.close_connection = True
                            status, headers, data = lib.attach(
                                dict(parse_qsl(u.query)).get("file", ""), self.headers, length, self.rfile
                            )
                        elif path == ask.PREFIX + "photo":
                            self.close_connection = True
                            status, headers, data = lib.add_photo(self.headers, length, self.rfile)
                        elif length > MAX_POST:
                            self.close_connection = True  # its body is not read
                            status, headers, data = lib.reply(413, {"error": "Too large."})
                        else:
                            body = self.rfile.read(length)
                            lib.still(self.headers)
                            status, headers, data = lib.post(path, self.headers, body)
                    elif path == ask.PREFIX + "events":
                        return self.events(u.query)
                    else:
                        status, headers, data = lib.route(path, u.query)
                except login.SignedOut:
                    status, headers, data = lib.reply(401, {"error": login.SIGNED_OUT})
                except Exception:  # a fault shows as a page, and the server keeps running
                    traceback.print_exc()
                    if asking:
                        self.answer(*lib.reply(500, {"error": "Compendium could not finish this request."}))
                        return
                    status, headers, data = (
                        500,
                        {"Content-Type": "text/plain; charset=utf-8"},
                        (
                            "Compendium couldn’t load this page"
                            + (".\n" if closed else ":\n\n" + traceback.format_exc())
                        ).encode(),
                    )
            self.answer(status, headers, data)
        finally:
            with lib.state:
                lib.active -= 1
                lib.last = time.monotonic()

    def answer(self, status: int, headers: dict, data: bytes) -> None:
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def log_message(self, format, *args) -> None:  # noqa: A002
        sys.stderr.write(f"{self.command} {self.path} {args[1] if len(args) > 1 else ''}\n")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # on Windows it would let two servers share the port

    def server_bind(self) -> None:
        """Without the lookup of this computer's name that HTTPServer adds, which can take half a minute on macOS."""
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def listening_sockets() -> list[socket.socket]:
    """The sockets systemd passed (socket activation), or []."""
    if os.environ.get("LISTEN_PID") != str(os.getpid()):
        return []
    return [socket.socket(fileno=3 + i) for i in range(int(os.environ.get("LISTEN_FDS", "0")))]


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(prog="compendium serve", usage=__doc__)
    ap.add_argument("--data")
    ap.add_argument("--port", type=int)
    ap.add_argument("--cache")
    a = ap.parse_args(argv)
    if sys.stderr is None:  # Windows started the service, without a window (startup.py)
        from compendium.library import startup

        sys.stdout = sys.stderr = startup.log_file(a.port).open("w", encoding="utf-8", buffering=1)
    data = config.folder(a.data)
    cfg, problems = config.settings(data)
    for p in problems:
        print(f"{p}; the defaults are used instead", file=sys.stderr)
    settings = cfg["site"]
    # systemd names the unit's cache folder in CACHE_DIRECTORY.
    base = Path(a.cache or os.environ.get("CACHE_DIRECTORY") or cache_folder())
    key = cache_key(data)
    cache_dir = base / key
    cache_dir.mkdir(parents=True, exist_ok=True)
    remove_old_caches(base, key)
    port = a.port or settings["port"]
    address = config.address(settings | {"port": port})
    lib = Library(data, cache_dir, address, WORKERS)
    Handler.library = lib
    try:
        term_edit.recover(data)
    except (OSError, ValueError) as e:
        print(f"a renaming that was cut off could not be undone: {e}", file=sys.stderr)
    Warmer(lib.renderer)

    sockets = listening_sockets()
    servers = []
    if sockets:
        for s in sockets:
            srv = Server(s.getsockname()[:2], Handler, bind_and_activate=False)
            srv.socket = s
            servers.append(srv)
    else:

        class Server6(Server):
            address_family = socket.AF_INET6

        try:
            servers = [Server(("127.0.0.1", port), Handler)]
        except OSError as e:
            if e.errno != errno.EADDRINUSE:
                raise
            sys.exit(f"port {port} is in use, by Compendium itself when its service is set up; --port takes another")
        try:
            servers.append(Server6(("::1", port), Handler))
        except OSError as e:  # a machine without IPv6
            if e.errno == errno.EADDRINUSE:  # a browser would sign in to whoever has it
                sys.exit(f"port {port} is in use on ::1 by another program; --port takes another")
            print(f"not listening on ::1: {e}", file=sys.stderr)
    for srv in servers:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"Compendium for {data} at {address}/", file=sys.stderr)

    idle = settings["idle_minutes"] * 60 if sockets else None
    try:
        while True:
            time.sleep(min(idle / 4, 15) if idle else 15)
            artists.rest(WORKERS_REST)
            try:
                lib.ask.resume(lib.renderer)
                lib.ask.advance(lib.renderer)
            except OSError as e:
                print(f"a conversation could not continue: {e}", file=sys.stderr)
            if idle:
                with lib.state:
                    quiet = lib.active == 0 and not lib.ask.busy() and time.monotonic() - lib.last > idle
                if quiet:
                    print("idle; exiting", file=sys.stderr, flush=True)
                    # Leave at once: once V8 has started, an ordinary exit waits on it forever.
                    os._exit(0)
    except KeyboardInterrupt:
        pass
