"""Runs the Python of `plot` and `schemdraw` diagrams in processes that can draw and do little
else, as the code may come from someone else or from an agent that was misled.

An artist is such a process. It loads what drawing needs, then guard() refuses the code
files, the internet and other programs, and it draws what it is sent until its input
closes. The guard stops ordinary harmful code. It is not a sandbox: Python code written to
get around it can. So nothing an artist sends back is trusted: it is read as JSON, and
diagrams.draw() checks the picture.
"""

import base64
import faulthandler
import json
import os
import subprocess
import sys
import threading
import time

TIME_LIMIT = 60  # seconds a diagram may take
READABLE = (".ttf", ".otf", ".ttc")  # fonts, wherever the system keeps them
REFUSED = (
    "os.",
    "shutil.",
    "subprocess.",
    "socket.",
    "ctypes.",
    "winreg.",
    "_winapi.",
    "sqlite3.",
    "gc.",
    "sys.addaudithook",
)
HARMLESS = {"os.putenv", "os.unsetenv"}
# These run code or programs without telling the guard.
MODULES = {"_posixsubprocess", "_interpreters", "_testcapi", "_cffi_backend"}
WRITING = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


class Failed(Exception):
    """A diagram was not drawn, with why."""


def guard() -> None:
    """Refuse everything this process runs from now on to read files other than Python's, the
    package's and fonts, to write files, to use the internet and to start programs."""
    from compendium import PACKAGE, cache_folder

    folders = (sys.prefix, sys.base_prefix, PACKAGE, cache_folder() / "diagram-fonts", cache_folder() / "matplotlib")
    readable = tuple(os.path.normcase(os.path.realpath(f)) + os.sep for f in folders)

    def may_read(path) -> bool:
        real = os.path.normcase(os.path.realpath(os.fsdecode(path)))
        return (real + os.sep).startswith(readable) or real.endswith(READABLE)

    def check(event, args):
        if event == "open":
            path, mode, flags = args
            if (flags or 0) & WRITING or set(mode or "") & set("wax+"):
                raise PermissionError("a diagram cannot write files")
            if not isinstance(path, int) and not may_read(path):
                raise PermissionError("a diagram cannot read files")
        elif event in ("os.listdir", "os.scandir"):
            if not may_read(args[0] or "."):
                raise PermissionError("a diagram cannot look through folders")
        elif event == "import":
            if args[0] in MODULES:
                raise PermissionError(f"a diagram cannot use {args[0]}")
        elif event.startswith(REFUSED) and event not in HARMLESS:
            raise PermissionError(f"a diagram cannot use {event}")

    for name in MODULES:
        sys.modules.pop(name, None)
    if hasattr(subprocess, "_fork_exec"):
        subprocess._fork_exec = None
    sys.addaudithook(check)


def work() -> None:
    """An artist: draws the requests on its input, one JSON object a line, and answers each
    with {"svg", "png", "overlaps", "overlap_ok"} or {"error"}."""
    answers = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # what the code prints
    sys.dont_write_bytecode = True
    import numpy.random  # noqa: F401

    from compendium import diagrams

    # What drawing loads on first use may need what the guard refuses.
    diagrams.run_plot("plt.title('$x$')", True, True)
    diagrams.run_schemdraw("d = schemdraw.Drawing(show=False)\nd.add(elm.Resistor().label('$R$'))", True, True)
    os.environ.clear()  # it may hold keys
    guard()
    for line in sys.stdin:
        ask = json.loads(line)
        faulthandler.dump_traceback_later(ask["seconds"], exit=True)
        try:
            svg, png, found, marked = diagrams.RUN[ask["kind"]](ask["code"], ask["png"], ask["lint"])
            answer = {
                "svg": svg,
                "png": png and base64.b64encode(png).decode(),
                "overlaps": found,
                "overlap_ok": marked,
            }
        except BaseException as e:  # diagram code may raise anything
            answer = {"error": f"{type(e).__name__}: {e}"}
        faulthandler.cancel_dump_traceback_later()
        print(json.dumps(answer), file=answers, flush=True)


class Artist:
    def __init__(self):
        self.process = subprocess.Popen(
            [sys.executable, "-I", "-c", "from compendium import artist; artist.work()"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="utf-8",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.used = time.monotonic()

    def draw(self, **ask) -> dict:
        start = time.monotonic()
        try:
            print(json.dumps(ask | {"seconds": TIME_LIMIT}), file=self.process.stdin, flush=True)
            assert self.process.stdout  # a pipe
            answer = json.loads(self.process.stdout.readline())
        except (OSError, ValueError):
            self.process.kill()
            self.process.wait()  # so that it is not kept for the next diagram
            late = time.monotonic() - start >= TIME_LIMIT
            raise Failed(
                f"it took longer than {TIME_LIMIT} seconds" if late else "the program drawing it ended"
            ) from None
        finally:
            self.used = time.monotonic()
        if "error" in answer:
            raise Failed(answer["error"])
        return answer

    def end(self) -> None:
        self.process.kill()
        self.process.communicate()


class Artists:
    """Artists that are kept for the next diagram, one for each drawn at the same time."""

    def __init__(self):
        self.lock = threading.Lock()
        self.free: list[Artist] = []

    def draw(self, kind: str, code: str, png: bool, lint: bool) -> dict:
        """The answer to a request (see work); raises Failed."""
        with self.lock:
            artist = self.free.pop() if self.free else None
        artist = artist or Artist()
        try:
            return artist.draw(kind=kind, code=code, png=png, lint=lint)
        finally:
            if artist.process.poll() is None:
                with self.lock:
                    self.free.append(artist)
            else:
                artist.end()

    def rest(self, seconds: float = 0) -> None:
        """End the artists that have drawn nothing for this long."""
        with self.lock:
            tired = [a for a in self.free if time.monotonic() - a.used >= seconds]
            self.free = [a for a in self.free if a not in tired]
        for artist in tired:
            artist.end()


artists = Artists()
