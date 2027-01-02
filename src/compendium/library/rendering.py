"""Rendering the Library's documents, quizzes and pages of notes, and the cache of what was rendered."""

import gzip
import hashlib
import html
import json
import os
import re
import shutil
import threading
import time
import traceback
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager, nullcontext, suppress
from pathlib import Path

from compendium import PACKAGE, bank, dates, diagrams, document, pdf
from compendium.engine import engine
from compendium.library import review, teaching
from compendium.library.views import FONT_PREFIX

NAV_SLOT = "<!--library-nav-->"  # where a cached bank page takes its bar and trail
# A scan page is drawn at the resolution of the scanned image on it, which shows all the
# detail the scan has, within these bounds; a page without one is drawn at SCAN_DPI.
SCAN_DPI, SCAN_DPI_MIN, SCAN_DPI_MAX = 200, 72, 400
CACHED = re.compile(
    r"(.+)\.(json\.gz|list\.json|html\.gz|p\d+\.jpg|thumb\.jpg)"
)  # a cache entry: its source's path, then what it holds
THUMB_PX = 480  # the longer side of a material's thumbnail
WORKERS = max(2, min(4, (os.cpu_count() or 2) // 2))  # the most diagrams drawn at the same time
CLEAN_EVERY = 24 * 60 * 60  # seconds between two cleanings of the cache by a server that stays up
WORKERS_REST = 120  # seconds without a diagram after which a process that draws them ends
# Front matter keys a document of each role must have, as the skill builds them.
REQUIRE = {
    "transcript": ("course", "source"),
    "practice": ("course", "date", "kind", "sources"),
    "material": ("course", "source"),
}


class Renderer:
    """Renders documents and banks, and keeps each document's rendered content and what the
    lists say of it, each diagram and each bank's page in the cache until its source changes.

    Documents and banks render one at a time (the V8 engine is not thread-safe), a
    request's before the background's (turn). So do `dot` diagrams, which the engine draws;
    the others are drawn at the same time, up to workers of them, all but one of those for
    the background."""

    def __init__(self, data: Path, cache_dir: Path, workers: int = 1):
        self.data = data
        self.cache = cache_dir
        self.lock = threading.Lock()
        self.waiting = 0  # requests waiting for the lock
        self.quiet = threading.Condition()
        self.warmer: Warmer | None = None
        self.workers = workers
        self.places = threading.BoundedSemaphore(workers)
        self.slots = threading.BoundedSemaphore(max(1, workers - 1))  # the background's share of the places
        self.flight = threading.Lock()
        self.drawing: dict[str, Future] = {}  # by figure_key, the diagrams being drawn
        self.partial: dict[Path, tuple[int, dict]] = {}  # by cache entry, what has diagrams left to draw
        self.draws = 0  # diagrams drawn so far, which makes partial content out of date

    @contextmanager
    def turn(self, background: bool = False):
        """Hold the lock to render; the background waits until no request is waiting."""
        if background:
            with self.quiet:
                self.quiet.wait_for(lambda: self.waiting == 0)
            self.lock.acquire()
        else:
            with self.quiet:
                self.waiting += 1
            try:
                self.lock.acquire()
            finally:
                with self.quiet:
                    self.waiting -= 1
                    self.quiet.notify_all()
        try:
            yield
        finally:
            self.lock.release()

    def entry(self, rel: str) -> Path:
        return self.cache / (rel + ".json.gz")

    def current(self, entry: Path, version: str, partial: bool) -> dict | None:
        """What the cache entry holds, or None unless it was made from this version of its
        source. With partial, also what is complete but for diagrams that are still not drawn."""
        draws, kept = self.partial.get(entry, (None, {}))
        if partial and draws == self.draws and kept["version"] == version:
            return kept
        try:
            raw = entry.read_bytes()
            kept = json.loads(gzip.decompress(raw) if entry.suffix == ".gz" else raw)
        except (OSError, ValueError, EOFError):
            return None
        return kept if kept["version"] == version else None

    def keep(self, entry: Path, made: dict, draws: int) -> None:
        """Keep what was made of a source: in the cache, or in memory while it has diagrams left
        to draw, until one more than the draws so far is drawn."""
        if made["pending"]:
            self.partial[entry] = draws, made
            return
        self.partial.pop(entry, None)
        raw = json.dumps(made).encode()
        self.write(entry, gzip.compress(raw, 6) if entry.suffix == ".gz" else raw)

    def content(self, rel: str, wait: bool = True, background: bool = False) -> dict:
        """A document's rendered content (document.render_text), with "version",
        the version of the source it was rendered from; raises BuildError. With
        wait False, the diagrams not yet drawn are left as placeholders ("pending"
        counts them)."""
        raw, draws = (self.data / rel).read_bytes(), self.draws
        content = self.current(self.entry(rel), review.version(raw), partial=not wait)
        if content is None:
            content = self.render(rel, raw, wait, background)
            self.keep(self.entry(rel), content, draws)
        return content

    def listed(self, rel: str) -> dict:
        """What the lists say of a document: "title", "outline", "marks" and "shortcuts" as in its
        content, and "summary", as HTML, its front matter's or its first sentences; raises
        BuildError for the problems that its page shows. Nothing is drawn or coloured for it, and
        a diagram counts as a problem once it was drawn and failed."""
        raw, draws = (self.data / rel).read_bytes(), self.draws
        entry = self.cache / (rel + ".list.json")
        found = self.current(entry, review.version(raw), partial=True)
        if found is None:
            role = document.role_at(Path(rel))
            with self.turn():
                content = document.render_text(
                    document.decoded(raw), role, REQUIRE[role], figures=self.drawn, plain=True
                )
            found = {k: content[k] for k in ("outline", "marks", "shortcuts", "pending")} | {
                "title": content["TITLE"],
                "summary": html.escape(content["summary"]) or teaching.lead(content["BODY"]),
                "version": review.version(raw),
            }
            self.keep(entry, found, draws)
        return found

    def render(self, rel: str, raw: bytes, wait: bool = True, background: bool = False) -> dict:
        """The rendered content of raw as the source of the document at rel (see content)."""
        role = document.role_at(Path(rel))
        text = document.decoded(raw)
        drawn = {}
        if wait:
            todo = list(dict.fromkeys((k, code) for k, code, _ in document.diagram_blocks(text)))

            def get(fig):
                try:
                    return fig, self.figure(*fig, background)
                except diagrams.DiagramError:
                    return fig, None  # the render below reports it with its line

            if len(todo) > 1:
                with ThreadPoolExecutor(self.workers) as threads:
                    drawn = dict(threads.map(get, todo))
            else:
                drawn = dict(map(get, todo))
        with self.turn(background):
            content = document.render_text(
                text, role, REQUIRE[role], figures=lambda k, code: drawn.get((k, code)) or self.drawn(k, code)
            )
        return content | {"version": review.version(raw)}

    def figure_entry(self, kind: str, code: str) -> Path:
        return self.cache / "_figures" / (diagrams.figure_key(kind, code) + ".json")

    def kept(self, kind: str, code: str) -> dict | None:
        """A diagram as the cache keeps it: {"svg", "width"}, or {"error"} when it
        fails; None when it is not drawn yet."""
        try:
            return json.loads(self.figure_entry(kind, code).read_bytes())
        except (OSError, ValueError):
            return None

    def drawn(self, kind: str, code: str) -> dict | None:
        """A diagram from the cache (see diagrams.draw), or None when it is not drawn yet;
        raises DiagramError for one that failed. One that takes no time to draw is drawn here."""
        if kind not in diagrams.DRAWN:
            return diagrams.draw(kind, code)
        fig = self.kept(kind, code)
        if fig and "error" in fig:
            raise diagrams.DiagramError(fig["error"])
        return fig

    def figure(self, kind: str, code: str, background: bool = False) -> dict:
        """A diagram (see diagrams.draw, without its overlaps), drawn once and kept in
        the cache; raises DiagramError."""
        fig = self.drawn(kind, code)
        if fig is not None:
            return fig
        key = diagrams.figure_key(kind, code)
        with self.flight:
            job = self.drawing.get(key)
            mine = job is None
            if mine:
                job = self.drawing[key] = Future()
        if mine:
            try:
                fig = self.kept(kind, code) or self.draw(kind, code, background)
                job.set_result(fig)
            except BaseException as e:
                job.set_exception(e)
                raise
            finally:
                with self.flight:
                    del self.drawing[key]
        else:
            fig = job.result()
        if "error" in fig:
            raise diagrams.DiagramError(fig["error"])
        return fig

    def draw(self, kind: str, code: str, background: bool) -> dict:
        """Draw a diagram and keep it in the cache (see kept)."""
        with self.slots if background else nullcontext(), self.turn(background) if kind == "dot" else self.places:
            try:
                fig = diagrams.draw(kind, code, lint=False)
                fig = {"svg": fig["svg"], "width": fig["width"]}
            except diagrams.DiagramError as e:
                fig = {"error": str(e)}
        self.write(self.figure_entry(kind, code), json.dumps(fig).encode())
        self.draws += 1
        return fig

    def page(self, content: dict, around: tuple[str, str] | None) -> str:
        """The page of rendered content: viewed (with what is around it, the HTML in its bar and
        above its title, and its fonts linked) or exported."""
        if around is None:
            with self.turn():
                return dates.in_page(document.assemble(content))
        return dates.in_page(document.assemble(content, FONT_PREFIX, *around))

    def bank(self, rel: str, nav: str) -> tuple[str | None, list[str]]:
        """The MCQ Practice page of a bank with nav above it, or None and its problems.
        Kept in the cache, without the nav, until the bank changes. What nav brings asks the
        Library, which the page by itself may not."""

        def with_nav(text: str) -> str:
            return (text.replace("connect-src 'none'", "connect-src 'self'", 1) if nav else text).replace(
                NAV_SLOT, nav, 1
            )

        src = self.data / rel
        entry = self.cache / (rel + ".html.gz")
        stamp = src.stat().st_mtime_ns
        try:
            if entry.stat().st_mtime_ns == stamp:
                return with_nav(gzip.decompress(entry.read_bytes()).decode()), []
        except (OSError, ValueError):
            pass
        with self.turn():
            text, problems = bank.page(src, NAV_SLOT)
        if text is None:
            return None, problems
        self.write(entry, gzip.compress(text.encode(), 6), stamp)
        return with_nav(text), []

    def picture(self, rel: str, name: str, draw) -> bytes | None:
        """A page of the PDF at rel as a JPEG image, which draw makes from the PDF's path as
        an image and a quality, or None when the PDF cannot be drawn. Kept in the cache,
        under name, until the PDF changes."""
        src = self.data / rel
        entry = self.cache / f"{rel}.{name}.jpg"
        stamp = src.stat().st_mtime_ns
        try:
            if entry.stat().st_mtime_ns == stamp:
                return entry.read_bytes()
        except OSError:
            pass
        try:
            image, quality = draw(src)
        except pdf.Unreadable:
            return None
        data = pdf.jpeg(image, quality).getvalue()
        self.write(entry, data, stamp)
        return data

    def scan_page(self, rel: str, page: int) -> bytes | None:
        """Page page of the scan at rel, at the resolution of the scan (scan_dpi)."""
        return self.picture(rel, f"p{page}", lambda src: (pdf.render(src, page, scan_dpi(src, page)), 85))

    def thumb(self, rel: str) -> bytes | None:
        """The first page of the PDF at rel, small."""
        return self.picture(rel, "thumb", lambda src: (pdf.render(src, 1, 400, THUMB_PX), 80))

    @staticmethod
    def write(entry: Path, data: bytes, stamp: int | None = None) -> None:
        """Write a cache entry. One that does not hold its source's version is given stamp, the
        source's mtime when it was read."""
        part = entry.with_name(entry.name + ".part")
        try:
            entry.parent.mkdir(parents=True, exist_ok=True)
            part.write_bytes(data)
            # The source's own time, so that any other makes the entry stale: a change during rendering, or an older file.
            if stamp is not None:
                os.utime(part, ns=(stamp, stamp))
            part.replace(entry)
        except OSError:
            pass  # the cache folder was deleted under the running server: serve uncached

    def prune(self) -> None:
        """Remove the entries whose source is gone. Diagrams stay: they are
        named by their code, not by a source."""
        if not self.cache.is_dir():
            return
        for entry in self.cache.rglob("*"):
            m = CACHED.fullmatch(entry.relative_to(self.cache).as_posix())
            if m and not (self.data / m[1]).is_file():
                with suppress(OSError):  # one being read, on Windows: it goes the next time
                    entry.unlink(missing_ok=True)


class Warmer:
    """Works in the background, after the requests: first it loads the V8 engine and cleans
    the cache, then renders each document added, with all its diagrams, into the cache, the
    latest added first, and cleans the cache again every CLEAN_EVERY seconds."""

    def __init__(self, renderer: Renderer):
        self.renderer = renderer
        self.queue: dict[str, None] = {}  # in the order added
        self.ready = threading.Condition()
        renderer.warmer = self
        threading.Thread(target=self.run, daemon=True).start()

    def add(self, rel: str) -> None:
        with self.ready:
            self.queue.pop(rel, None)
            self.queue[rel] = None
            self.ready.notify()

    def run(self) -> None:
        with self.renderer.turn(background=True):
            engine()
        clean = time.monotonic()
        while True:
            if time.monotonic() >= clean:
                try:
                    self.renderer.prune()
                except Exception:  # the warmer keeps going
                    traceback.print_exc()
                clean = time.monotonic() + CLEAN_EVERY
            with self.ready:
                if not self.ready.wait_for(lambda: self.queue, clean - time.monotonic()):
                    continue
                rel = self.queue.popitem()[0]
            try:
                self.renderer.content(rel, background=True)
            except (document.BuildError, OSError):
                pass  # shown when its page is opened
            except Exception:  # the warmer keeps going
                traceback.print_exc()


def scan_dpi(path: Path, page: int) -> int:
    """The resolution to draw a page of a scan at: that of the largest image on it, within
    SCAN_DPI_MIN and SCAN_DPI_MAX, or SCAN_DPI without one."""
    found = pdf.scan_ppi(path, page)
    return min(max(round(found), SCAN_DPI_MIN), SCAN_DPI_MAX) if found else SCAN_DPI


# ---------------------------------------------------------------- the cache's folder

# The packages that make what the cache holds, with Compendium's own code.
RENDERING_PACKAGES = (
    "markdown-it-py",
    "mdit-py-plugins",
    "mini-racer",
    "matplotlib",
    "schemdraw",
    "fonttools",
    "pyyaml",
    "pypdfium2",
    "pillow",
)


def remove_old_caches(base: Path, key: str) -> None:
    """Remove the compendium folder's caches of other versions."""
    for old in base.glob(f"{key.split('-')[0]}-*"):
        if old.name != key:
            shutil.rmtree(old, ignore_errors=True)


def cache_key(data: Path) -> str:
    """Names a cache, as <compendium folder>-<version>. The version is of all that may change its entries:
    the package's code, assets and references, and RENDERING_PACKAGES."""
    from importlib.metadata import PackageNotFoundError
    from importlib.metadata import version as package_version

    h = hashlib.sha256()
    for f in sorted(
        [
            *PACKAGE.rglob("*.py"),
            *(f for d in ("assets", "skill/references") for f in (PACKAGE / d).rglob("*") if f.is_file()),
        ]
    ):
        h.update(f.relative_to(PACKAGE).as_posix().encode() + b"\0" + f.read_bytes())
    for name in RENDERING_PACKAGES:
        with suppress(PackageNotFoundError):
            h.update(f"{name}=={package_version(name)}".encode())
    return f"{hashlib.sha256(str(data).encode()).hexdigest()[:16]}-{h.hexdigest()[:16]}"
