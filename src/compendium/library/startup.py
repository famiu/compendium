"""The Library on Windows: a program for each compendium folder, which the user's Run key
starts when they log in, with no window, and which runs until they log out.
"""

import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

from compendium import cache_folder

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
LONGEST = 260  # characters Windows runs of a Run key's value


def name(port: int) -> str:
    """The Run key's value for the service on port."""
    return f"compendium-{port}"


def log_file(port: int) -> Path:
    return cache_folder() / f"library-{port}.log"


def log(port: int) -> str:
    return f"read {log_file(port)}"


def unavailable() -> str | None:
    return None


def command(data: Path, port: int) -> list[str]:
    # pythonw is Python without a console window.
    python = Path(sys.executable).with_name("pythonw.exe")
    return [str(python), "-m", "compendium", "serve", "--port", str(port), "--data", str(data)]


def installed() -> dict[int, Path]:
    """The compendium folder each installed service serves, by port."""
    import winreg

    out = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            values = [winreg.EnumValue(key, i)[:2] for i in range(winreg.QueryInfoKey(key)[1])]
    except OSError:
        return out
    for its_name, value in values:
        m = re.search(r'--port (\d+) --data (?:"([^"]+)"|(\S+))\s*$', str(value))
        if m and its_name == name(int(m[1])):
            out[int(m[1])] = Path(m[2] or m[3])
    return dict(sorted(out.items()))


def running(data: Path, port: int) -> int | None:
    """The process id of the Library serving data on port, or None."""
    from compendium.library import status
    from compendium.library.addresses import folder_key

    i = status.info({"port": port})
    return i["pid"] if isinstance(i, dict) and i["folder"] == folder_key(data) else None


def show(folder: Path) -> bool:
    """Open a folder in Explorer; whether that could be done."""
    try:
        os.startfile(folder)
    except OSError:
        return False
    return True


def stop(port: int) -> None:
    data = installed().get(port)
    pid = running(data, port) if data else None
    if data is None or pid is None:
        return
    try:
        os.kill(pid, signal.SIGTERM)  # ends the process at once; its workers follow it
    except OSError:
        return
    for _ in range(50):
        if running(data, port) is None:
            return
        time.sleep(0.1)


def apply(exe: Path, data: Path, port: int) -> None:
    import winreg

    from compendium.library.service import Failed

    stop(port)
    args = command(data, port)
    value = subprocess.list2cmdline(args)
    if len(value) > LONGEST:
        raise Failed(
            f"the command that starts it is {len(value)} characters long, and Windows runs at most {LONGEST} "
            f"at login: move the compendium folder to a shorter path ({value})"
        )
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        winreg.SetValueEx(key, name(port), 0, winreg.REG_SZ, value)
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP

    def start(flags: int) -> None:
        subprocess.Popen(
            args,
            creationflags=flags,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=Path.home(),
            close_fds=True,
        )

    try:  # outside the job of an agent's shell, which ends all it started
        start(flags | subprocess.CREATE_BREAKAWAY_FROM_JOB)
    except OSError:
        start(flags)


def remove(port: int) -> None:
    import winreg

    stop(port)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.DeleteValue(key, name(port))
