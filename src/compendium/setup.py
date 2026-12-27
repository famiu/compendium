"""Set Compendium up on this machine: the skill for agents, and a compendium folder with
its site when one is given.

Usage: compendium setup [FOLDER] [--port N] [--no-service] [--no-input]
       compendium upgrade
       compendium uninstall
       compendium skill-path
       compendium skill-export [OUT]

setup links the skill into ~/.agents/skills/compendium and, when ~/.claude
exists, ~/.claude/skills/compendium, replacing only what it put there. On Windows it
copies the skill there instead, so run it again after the skill has changed. With FOLDER it
also creates the folder, its .compendium/config.yaml and its AGENTS.md when they are absent,
installs a service that runs the site for that folder on site.port, and lists the programs
that are missing beside the feature each one switches off. Every compendium folder has a
service and a port of its own: --port sets the port, and a folder without one gets the first
free port from 8642. Without FOLDER, every service already installed is set up again, and
one whose folder is gone is removed. In a terminal it asks what the arguments and an existing config
leave open; with --no-input, or without a terminal, it never asks and takes the
defaults. Running it again changes only what is out of date.

--no-service removes the service of FOLDER instead, or without FOLDER every service;
`compendium serve` then runs the site.

upgrade upgrades the package with uv, then runs setup again (on Windows, where a
running program cannot be replaced, it says which commands do that). uninstall removes
the skill's links, the services and the cache; the package itself goes with
`uv tool uninstall compendium`. skill-path prints the skill's folder, for agents
that read neither skills folder. skill-export writes the skill as a .skill file (a
zip, its files in a folder named as the skill), for apps that add skills by
upload: to OUT, or to compendium.skill in OUT when it is a folder (default: the
working directory).
"""

import argparse
import filecmp
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import zipfile
from importlib.metadata import distribution
from pathlib import Path

from compendium import SKILL, cache_folder, config, office, programs
from compendium.library import service, status

# An app shows a model many skills by name alone, so the folder itself sends agents to this one.
AGENTS = """Use the `compendium` skill for everything in this folder: before any job, read its `SKILL.md` in full and follow it. `compendium skill-path` prints its folder.
"""

failed = False


def say(status_: str, what: str) -> None:
    global failed
    failed = failed or status_ == "FAIL"
    print(f"{status_:<5} {what}")


def ask(question: str, default: str = "") -> str:
    shown = f" [{default}]" if default else ""
    try:
        answer = input(f"{question}{shown}: ").strip()
    except EOFError:
        answer = ""
    return answer or default


# ---------------------------------------------------------------- the skill


def skill_folders() -> list[Path]:
    """The skills folders agents read, each once, however they are linked."""
    home = Path.home()
    folders = [home / ".agents" / "skills"] + ([home / ".claude" / "skills"] if (home / ".claude").is_dir() else [])
    out: list[Path] = []
    for f in folders:
        if all(f.resolve() != o.resolve() for o in out):
            out.append(f)
    return out


COPIED = ".copied-by-compendium"  # the file that marks a copy of the skill made by copy_skill()


def ours(place: Path) -> bool:
    """Whether place is a link to a Compendium skill, this one or an earlier install's, or
    a copy of it that setup made."""
    if place.is_symlink():
        return Path(os.readlink(place)).parts[-2:] == ("compendium", "skill")
    return (place / COPIED).is_file()


def skill_files(folder: Path) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and p.name != COPIED}


def installed(place: Path) -> bool:
    """Whether place leads to this package's skill or holds a copy equal to it."""
    if place.resolve() == SKILL:
        return True
    names = skill_files(SKILL)
    return (
        ours(place)
        and skill_files(place) == names
        and all(filecmp.cmp(SKILL / n, place / n, shallow=False) for n in names)
    )


def copy_skill(place: Path) -> None:
    """Make place a copy of the skill, changing only the files that differ."""
    place.mkdir(exist_ok=True)
    (place / COPIED).write_text("compendium setup writes this folder; changes made here are lost.\n", encoding="utf-8")
    names = skill_files(SKILL)
    for gone in skill_files(place) - names:
        (place / gone).unlink()
    for name in names:
        if not (place / name).is_file() or not filecmp.cmp(SKILL / name, place / name, shallow=False):
            (place / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SKILL / name, place / name)


def link_skill() -> None:
    for folder in skill_folders():
        folder.mkdir(parents=True, exist_ok=True)
        place = folder / "compendium"
        if installed(place):
            say("ok", f"skill: {place}")
            continue
        if (place.exists() or place.is_symlink()) and not ours(place):
            say("FAIL", f"skill: {place} was not put there by Compendium; remove it, then run setup again")
            continue
        if place.is_symlink():
            place.unlink()
        if sys.platform == "win32":
            copy_skill(place)
            say("ok", f"skill: copied to {place}")
        else:
            place.symlink_to(SKILL, target_is_directory=True)
            say("ok", f"skill: linked {place}")


def unlink_skill() -> None:
    home = Path.home()
    for folder in (home / ".agents" / "skills", home / ".claude" / "skills"):
        place = folder / "compendium"
        if ours(place):
            if place.is_symlink():
                place.unlink()
            else:
                shutil.rmtree(place)
            print(f"removed {place}")


# ---------------------------------------------------------------- the compendium folder


def missing(program: str) -> bool:
    return not programs.find(program)


def uv() -> str | None:
    """The uv command: on PATH, or beside this one, where its installer puts it before a new
    session has the folder on PATH."""
    return shutil.which("uv") or shutil.which("uv", path=str(Path(sys.argv[0]).absolute().parent))


def lacking() -> list[tuple[str, str, str]]:
    """What this machine lacks for some feature: (feature, why it is off, what to install)."""
    out = []
    if uv() is None:
        out.append(("upgrading", "missing uv", "install uv"))
    if office.libreoffice() is None:
        out.append(
            (
                "pages of slides and Word files",
                "missing LibreOffice, so .pptx and .docx files are read without "
                "their drawings, and older Office files not at all",
                "install LibreOffice, or use a PDF of the file",
            )
        )
    if missing("gh"):
        out.append(("publishing the calendar", "missing gh", "install the GitHub CLI"))
    return out


def missing_programs() -> None:
    for feature, why, fix in lacking():
        say("off", f"{feature}: {why} ({fix})")


def data_folder(folder: Path, port: int | None, interactive: bool) -> dict | None:
    """Create the folder, its config and its AGENTS.md as needed; its settings, or None on a problem."""
    folder.mkdir(parents=True, exist_ok=True)
    new = not (folder / config.CONFIG).exists()
    config.init(folder)
    if not (folder / "AGENTS.md").exists():
        (folder / "AGENTS.md").write_text(AGENTS, encoding="utf-8")
    say("ok", f"compendium folder: {folder}" + (" (new)" if new else ""))
    if (
        port is None
        and folder not in service.installed().values()
        and "port" not in config.read(folder)[0].get("site", {})
    ):
        port = free_port()
        if new and interactive:
            answer = ask("Port for the site", str(port))
            port = int(answer) if answer.isdigit() else port
        if port == default_port():
            port = None
    if port is not None:
        if taken(folder, port):
            return None
        try:
            config.set_port(folder, port)
        except ValueError as e:
            say("FAIL", str(e))
            return None
    cfg, problems = config.settings(folder)
    if problems:
        say("FAIL", "config: " + "; ".join(problems))
        return None
    return cfg


# ---------------------------------------------------------------- the site


def executable() -> Path:
    """The compendium command, by a path that stays the same across upgrades."""
    arg = Path(sys.argv[0])
    if arg.stem == "compendium" and arg.is_file():
        return arg.absolute()
    found = shutil.which("compendium")
    if not found:
        sys.exit("cannot find the compendium command; install it with uv tool install")
    return Path(found)


def default_port() -> int:
    return config.defaults(config.schema())["site"]["port"]


def free_port() -> int:
    """The first port from the default one that no compendium folder has and nothing answers on."""
    port, installed = default_port(), service.installed()
    while True:
        if port not in installed:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            except OSError:
                return port
        port += 1


def taken(folder: Path, port: int) -> bool:
    """Whether port is another compendium folder's, which it reports."""
    owner = service.installed().get(port, folder)
    if owner != folder:
        say("FAIL", "Site: " + status.another(folder, port, owner))
    return owner != folder


def remove_services(folder: Path | None) -> None:
    """Remove the service of folder, or every one."""
    for port, served in service.installed().items():
        if folder in (None, served):
            service.remove(port)
            say("ok", f"Site: removed the service of {served}")


def remove_gone() -> None:
    """Remove the services whose compendium folder was moved or deleted."""
    for port, folder in service.installed().items():
        try:
            (folder / config.CONFIG.parent).stat()
        except (FileNotFoundError, NotADirectoryError):
            service.remove(port)
            say("ok", f"Site: removed the service on port {port}, whose compendium folder is gone: {folder}")
        except OSError:
            pass  # there, but not readable now


def libraries() -> None:
    """Set every installed service up again."""
    for folder in service.installed().values():
        cfg, problems = config.settings(folder)
        if problems:
            say("FAIL", f"Site: the config of {folder}: " + "; ".join(problems))
        else:
            library(folder, cfg)


def library(folder: Path, cfg: dict) -> None:
    """Install or update the service of folder, and wait until it answers."""
    if taken(folder, cfg["site"]["port"]):
        return
    why = service.unavailable()
    if why:
        say("off", f"Site: {why}, so the site is not set up as a service (`compendium serve` runs it)")
        return
    lib = cfg["site"]
    try:
        service.apply(executable(), folder, lib["port"])
    except service.Failed as e:
        say("FAIL", f"Site: {e}")
        return
    for port, served in service.installed().items():
        if served == folder and port != lib["port"]:
            service.remove(port)
    state, detail = status.status(folder, lib)
    for _ in range(40):  # it may still be starting
        if state != "broken":
            break
        time.sleep(0.5)
        state, detail = status.status(folder, lib)
    if state == "serving":
        say("ok", f"Site: {detail}/ serves {folder}")
    else:
        say("FAIL", f"Site: {detail}; {service.log(lib['port'])}")


# ---------------------------------------------------------------- commands


def setup_main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(prog="compendium setup", usage=__doc__)
    ap.add_argument("folder", nargs="?")
    ap.add_argument("--port", type=int)
    ap.add_argument("--no-service", action="store_true")
    ap.add_argument("--no-input", action="store_true")
    a = ap.parse_args(argv)
    interactive = not a.no_input and sys.stdin.isatty()
    link_skill()
    remove_gone()
    folder = a.folder
    if folder is None and interactive and not service.installed():
        folder = ask("Compendium folder to set up (empty for none)") or None
    folder = Path(folder).expanduser().resolve() if folder else None
    cfg = data_folder(folder, a.port, interactive) if folder else None
    if a.no_service:
        remove_services(folder)
    elif folder is None:
        libraries()
    elif cfg is not None:
        library(folder, cfg)
    if folder:
        missing_programs()
    if folder and not (folder / "Degree.yaml").is_file():
        where = config.address(cfg["site"]) if cfg else ""
        print(f"\nNext: open {where}/ in a browser, which asks for your university and courses." if where else "")
    sys.exit(1 if failed else 0)


def editable() -> bool:
    try:
        return (
            json.loads(distribution("compendium").read_text("direct_url.json") or "{}")
            .get("dir_info", {})
            .get("editable", False)
        )
    except Exception:  # noqa: BLE001  (no record of how it was installed)
        return False


def upgrade_main(argv: list[str]) -> None:
    if argv:
        sys.exit(__doc__)
    if editable():
        print("Compendium is installed from a clone (--editable): it already runs the clone's code")
        setup_main(["--no-input"])
    exe = executable()
    if sys.platform == "win32":
        for port in service.installed():
            service.stop(port)
        sys.exit("The site is stopped. Now run, in this order:\n  uv tool upgrade compendium\n  compendium setup")
    tool = uv() or sys.exit("cannot find uv, which upgrades Compendium; install it")
    r = subprocess.run([tool, "tool", "upgrade", "compendium"])
    if r.returncode:
        sys.exit(r.returncode)
    sys.stdout.flush()
    os.execv(exe, [str(exe), "setup", "--no-input"])


def uninstall_main(argv: list[str]) -> None:
    if argv:
        sys.exit(__doc__)
    unlink_skill()
    remove_services(None)
    shutil.rmtree(cache_folder(), ignore_errors=True)
    print(f"removed {cache_folder()}")
    print("Compendium folders are left as they are. To remove the package: uv tool uninstall compendium")


def skill_path_main(argv: list[str]) -> None:
    if argv:
        sys.exit(__doc__)
    print(SKILL)


def export_skill(out: Path) -> None:
    """Write the skill to the zip out, inside a folder named compendium as SKILL.md names it."""
    files = sorted(
        p
        for p in SKILL.rglob("*")
        if p.is_file() and not any(part.startswith(".") or part == "__pycache__" for part in p.relative_to(SKILL).parts)
    )
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f"compendium/{f.relative_to(SKILL).as_posix()}")


def skill_export_main(argv: list[str]) -> None:
    if len(argv) > 1 or (argv and argv[0].startswith("-")):
        sys.exit(__doc__)
    out = Path(argv[0] if argv else ".").expanduser().absolute()
    if out.is_dir():
        out /= "compendium.skill"
    export_skill(out)
    print(out)
