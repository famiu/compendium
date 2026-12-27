"""Rendering the Library's documents, quizzes and pages of notes, and the cache of what was rendered."""

import gzip
import hashlib
import json
import os
import re
import shutil
import threading
import time
import traceback
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from pathlib import Path

from compendium import PACKAGE, bank, dates, diagrams, document, pdf
from compendium.engine import engine
from compendium.library import review
from compendium.library.views import FONT_PREFIX

NAV_SLOT = "<!--library-nav-->"  # where a cached bank page takes its bar and trail
# A scan page is drawn at the resolution of the scanned image on it, which shows all the
# detail the scan has, within these bounds; a page without one is drawn at SCAN_DPI.
SCAN_DPI, SCAN_DPI_MIN, SCAN_DPI_MAX = 200, 72, 400
CACHED = re.compile(
    r"(.+)\.(json\.gz|html\.gz|p\d+\.jpg|thumb\.jpg)"
)  # a cache entry: its source's path, then what it holds
THUMB_PX = 480  # the longer side of a material's thumbnail
WORKERS = max(2, min(4, (os.cpu_count() or 2) // 2))  # the most diagrams drawn at the same time
WORKERS_REST = 120  # seconds without a diagram after which a process that draws them ends
# Front matter keys a document of each role must have, as the skill builds them.
REQUIRE = {
    "transcript": ("course", "source"),
    "practice": ("course", "date", "kind", "sources"),
    "material": ("course", "source"),
}


class Renderer:
    """Renders documents and banks, and keeps each document's rendered content, each
    diagram and each bank's page in the cache until its source changes.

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
        self.partial: dict[str, tuple[int, int, dict]] = {}  # by document, content with diagrams left to draw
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

    def cached(self, rel: str) -> dict | None:
        """A document's rendered content from the cache, or None when it has none newer than the source."""
        try:
            if self.entry(rel).stat().st_mtime_ns > (self.data / rel).stat().st_mtime_ns:
                return json.loads(gzip.decompress(self.entry(rel).read_bytes()))
        except (OSError, ValueError):
            pass
        return None

    def content(self, rel: str, wait: bool = True, background: bool = False) -> dict:
        """A document's rendered content (document.render_text), with "version",
        the version of the source it was rendered from; raises BuildError. With
        wait False, the diagrams not yet drawn are left as placeholders ("pending"
        counts them)."""
        content = self.cached(rel)
        if content is not None:
            return content
        src = self.data / rel
        stamp = src.stat().st_mtime_ns
        draws = self.draws
        if not wait and self.partial.get(rel, (None,))[:2] == (stamp, draws):
            return self.partial[rel][2]
        raw = src.read_bytes()
        content = self.render(rel, raw, wait, background)
        if content["pending"]:
            self.partial[rel] = stamp, draws, content
        else:
            self.partial.pop(rel, None)
            self.store(rel, content, stamp)
        return content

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
        self.write(self.figure_entry(kind, code), json.dumps(fig).encode(), time.time_ns())
        self.draws += 1
        return fig

    def store(self, rel: str, content: dict, stamp: int) -> None:
        """Cache content as rendered from the source whose mtime was stamp."""
        self.write(self.entry(rel), gzip.compress(json.dumps(content).encode(), 6), stamp)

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
            if entry.stat().st_mtime_ns > stamp:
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
            if entry.stat().st_mtime_ns > stamp:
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
    def write(entry: Path, data: bytes, stamp: int) -> None:
        """Write a cache entry made from a source whose mtime was stamp."""
        part = entry.with_name(entry.name + ".part")
        try:
            entry.parent.mkdir(parents=True, exist_ok=True)
            part.write_bytes(data)
            # Newer than the source as it was read, so a change during rendering makes the entry stale.
            os.utime(part, ns=(stamp + 1, stamp + 1))
            os.replace(part, entry)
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
                entry.unlink(missing_ok=True)


class Warmer:
    """Renders in the background, after the requests: first it loads the V8 engine,
    then renders each document added, with all its diagrams, into the cache, the
    latest added first."""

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
        while True:
            with self.ready:
                self.ready.wait_for(lambda: self.queue)
                rel = self.queue.popitem()[0]
            try:
                self.renderer.content(rel, background=True)
            except (document.BuildError, OSError):
                pass  # shown when its page is opened
            except Exception:  # noqa: BLE001  (the warmer keeps going)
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
        try:
            h.update(f"{name}=={package_version(name)}".encode())
        except PackageNotFoundError:
            pass
    return f"{hashlib.sha256(str(data).encode()).hexdigest()[:16]}-{h.hexdigest()[:16]}"
