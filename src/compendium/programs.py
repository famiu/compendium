"""Finding a program that may have been installed after this process started. The site's service starts with
the PATH that `compendium setup` had, or on Windows with that of the login, and an installer may add a folder to it."""

import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ENVIRONMENT = "Environment"  # the registry key of the user's own variables
SYSTEM_ENVIRONMENT = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
MARK = "compendium-path"  # around PATH in what the shell prints, which its startup files may add to
LONGEST = 5  # seconds the shell may take to start
AGAIN = 15  # the fewest seconds between two looks
looking = threading.Lock()
due = 0.0  # when the next look may be


def find(name: str) -> str | None:
    """Where a program is, or None. One that is not on PATH is looked for in the folders a terminal opened
    now would have, which are then on PATH for the programs this one starts too."""
    found = shutil.which(name)
    if not found:
        look_again()
        found = shutil.which(name)
    return found


def look_again() -> None:
    """Add to PATH the folders it lacks. Starting a shell takes a moment, so a slow one is asked less often."""
    global due
    with looking:
        began = time.monotonic()
        if began < due:
            return
        now = os.environ.get("PATH", os.defpath).split(os.pathsep)
        new = [d for d in dict.fromkeys(terminal_path().split(os.pathsep)) if Path(d).is_absolute() and d not in now]
        if new:
            os.environ["PATH"] = os.pathsep.join(now + new)
        ended = time.monotonic()
        due = ended + max(AGAIN, 20 * (ended - began))


def terminal_path() -> str:
    """The PATH of a terminal opened now, or "" when that cannot be told."""
    return registry_path() if sys.platform == "win32" else shell_path()


def registry_path() -> str:
    """The computer's folders and then the user's, with the variables they name as they are now."""
    import winreg

    paths, values = [], {}
    for root, name in ((winreg.HKEY_LOCAL_MACHINE, SYSTEM_ENVIRONMENT), (winreg.HKEY_CURRENT_USER, ENVIRONMENT)):
        try:
            with winreg.OpenKey(root, name) as key:
                own = {
                    name.lower(): str(value)
                    for name, value, _ in (winreg.EnumValue(key, i) for i in range(winreg.QueryInfoKey(key)[1]))
                }
        except OSError:
            continue
        paths.append(own.pop("path", ""))
        values |= own
    named = re.sub("%([^%;]+)%", lambda m: values.get(m[1].lower(), m[0]), os.pathsep.join(paths))
    return os.path.expandvars(named)  # what a login sets, such as USERPROFILE, is not in these keys


def shell_path() -> str:
    """As the startup files of the user's shell set it: some are read only by a login shell, others only by an interactive one."""
    # A file, since a program left running by a startup file would keep a pipe open. A session of its own, since
    # an interactive shell would otherwise take over the terminal.
    with tempfile.TemporaryFile() as out:
        try:
            shell = subprocess.Popen(
                [os.environ.get("SHELL") or "/bin/sh", "-lic", f"echo {MARK}; printenv PATH; echo {MARK}"],
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError:
            return ""
        try:
            shell.wait(LONGEST)
        except subprocess.TimeoutExpired:
            os.killpg(shell.pid, signal.SIGKILL)
            shell.wait()
        out.seek(0)
        said = os.fsdecode(out.read()).split(f"{MARK}\n")
    return said[1].strip() if len(said) == 3 else ""
