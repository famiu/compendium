"""The Library's launch agents on macOS, one for each compendium folder: launchd starts the server when the user logs in and
again if it fails, and it runs until they log out.
"""

import os
import plistlib
import subprocess
import time
from pathlib import Path

from compendium import cache_folder
from compendium.library.units import programs


def folder() -> Path:
    return Path.home() / "Library" / "LaunchAgents"


def label(port: int) -> str:
    return f"compendium-{port}"


def plist(port: int) -> Path:
    return folder() / f"{label(port)}.plist"


def log_file(port: int) -> Path:
    return cache_folder() / f"library-{port}.log"


def log(port: int) -> str:
    return f"read {log_file(port)}"


def domain() -> str:
    return f"gui/{os.getuid()}"


def launchctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["launchctl", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")


def unavailable() -> str | None:
    if launchctl("print", domain()).returncode:
        return "no one is logged in to this Mac's desktop"
    return None


def content(exe: Path, data: Path, port: int) -> bytes:
    return plistlib.dumps(
        {
            "Label": label(port),
            "ProgramArguments": [str(exe), "serve", "--port", str(port), "--data", str(data)],
            "EnvironmentVariables": {"PATH": programs(exe)},
            "RunAtLoad": True,
            "KeepAlive": {"SuccessfulExit": False},
            "ProcessType": "Interactive",  # it answers someone who waits: launchd slows the other kinds down
            "StandardOutPath": str(log_file(port)),
            "StandardErrorPath": str(log_file(port)),
        }
    )


def installed() -> dict[int, Path]:
    """The compendium folder each installed service serves, by port."""
    out = {}
    for f in folder().glob("compendium-*.plist"):
        try:
            args = plistlib.loads(f.read_bytes())["ProgramArguments"]
            out[int(f.stem.removeprefix("compendium-"))] = Path(args[args.index("--data") + 1])
        except (OSError, plistlib.InvalidFileException, KeyError, ValueError, IndexError):
            continue
    return dict(sorted(out.items()))


def show(folder: Path) -> bool:
    """Open a folder in the Finder; whether that could be done."""
    return subprocess.run(["open", str(folder)], capture_output=True).returncode == 0


def stop(port: int) -> None:
    launchctl("bootout", f"{domain()}/{label(port)}")
    for _ in range(50):  # bootout returns before the server has stopped
        if launchctl("print", f"{domain()}/{label(port)}").returncode:
            return
        time.sleep(0.2)


def apply(exe: Path, data: Path, port: int) -> None:
    from compendium.library.service import Failed

    stop(port)
    folder().mkdir(parents=True, exist_ok=True)
    plist(port).write_bytes(content(exe, data, port))
    for _ in range(5):
        r = launchctl("bootstrap", domain(), str(plist(port)))
        if not r.returncode:
            return
        time.sleep(1)  # launchd may still be putting the stopped one away
    raise Failed(f"launchctl bootstrap failed: {(r.stderr or r.stdout).strip()}")


def remove(port: int) -> None:
    stop(port)
    plist(port).unlink(missing_ok=True)
