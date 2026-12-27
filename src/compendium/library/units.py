"""The Library's systemd user units, two for each compendium folder: compendium-<port>.socket,
which listens on its port, and compendium-<port>.service, which systemd starts on the
first request and which exits by itself when idle.

The student's agent runs as a child of the service and needs the user's
settings and the network. Diagram code runs separately under artist.guard.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

DATA = re.compile(r'--data "((?:[^"\\]|\\.)*)"')  # the compendium folder in the service's ExecStart


def folder() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user"


def unit(port: int, kind: str) -> Path:
    return folder() / f"compendium-{port}.{kind}"


def log(port: int) -> str:
    return f"read `journalctl --user -u {unit(port, 'service').name}`"


def unavailable() -> str | None:
    """Why this machine cannot run the Library as a service, or None."""
    if not shutil.which("systemctl") or not Path("/run/systemd/system").is_dir():
        return "systemd is not running"
    if subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True).returncode:
        return "no systemd user manager is running"
    return None


def quoted(value: str) -> str:
    """value as one quoted word of a unit file, with % kept from being a specifier."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'


def socket_text(port: int) -> str:
    return f"""# Written by compendium setup. Where the Library listens: site.port in the
# compendium folder's config.
[Unit]
Description=Compendium on port {port} (socket)

[Socket]
ListenStream=127.0.0.1:{port}
ListenStream=[::1]:{port}
BindIPv6Only=ipv6-only

[Install]
WantedBy=sockets.target
"""


def programs(exe: Path) -> str:
    """Where the service first looks for the student's agent and the compendium command: the folders
    of the shell running setup, which a service does not have by itself, those still to be made
    included. programs.py finds what is installed elsewhere later."""
    dirs = dict.fromkeys([str(exe.parent), *os.environ.get("PATH", os.defpath).split(os.pathsep)])
    return os.pathsep.join(d for d in dirs if Path(d).is_absolute())


def service_text(exe: Path, data: Path, port: int) -> str:
    return f"""# Written by compendium setup. Started by {unit(port, "socket").name} on the first request;
# exits by itself after site.idle_minutes without one.
[Unit]
Description=Compendium on port {port}
Requires={unit(port, "socket").name}

[Service]
ExecStart={quoted(str(exe))} serve --port {port} --data {quoted(str(data))}
Environment=PYTHONDONTWRITEBYTECODE=1
Environment={quoted("PATH=" + programs(exe))}
CacheDirectory=compendium
"""


def installed() -> dict[int, Path]:
    """The compendium folder each installed service serves, by port."""
    out = {}
    for f in folder().glob("compendium-*.service"):
        port, m = f.stem.removeprefix("compendium-"), DATA.search(f.read_text(encoding="utf-8"))
        if port.isdigit() and m:
            out[int(port)] = Path(re.sub(r"\\(.)", r"\1", m[1]).replace("%%", "%"))
    return dict(sorted(out.items()))


def systemctl(*args: str) -> None:
    from compendium.library.service import Failed

    r = subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, errors="replace")
    if r.returncode:
        raise Failed(f"systemctl {' '.join(args)} failed: {r.stderr.strip()}")


def show(folder: Path) -> bool:
    """Open a folder in the file manager; whether that could be done."""
    try:
        subprocess.Popen(
            ["xdg-open", str(folder)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        return False
    return True


def stop(port: int) -> None:
    subprocess.run(["systemctl", "--user", "stop", unit(port, "service").name], capture_output=True)


def apply(exe: Path, data: Path, port: int) -> None:
    """Install or update the units for data on port. The running server, if any,
    stops, so the next request starts one with the package as it is now."""
    texts = {"socket": socket_text(port), "service": service_text(exe, data, port)}
    socket = unit(port, "socket").name
    changed = [
        k
        for k, text in texts.items()
        if not unit(port, k).is_file() or unit(port, k).read_text(encoding="utf-8") != text
    ]
    folder().mkdir(parents=True, exist_ok=True)
    for kind in changed:
        unit(port, kind).write_text(texts[kind], encoding="utf-8")
    if changed:
        systemctl("daemon-reload")
    stop(port)
    systemctl("enable", socket)
    systemctl("restart" if changed else "start", socket)


def remove(port: int) -> None:
    subprocess.run(["systemctl", "--user", "disable", "--now", unit(port, "socket").name], capture_output=True)
    stop(port)
    for kind in ("socket", "service"):
        unit(port, kind).unlink(missing_ok=True)
    subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
