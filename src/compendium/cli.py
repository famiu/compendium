"""compendium: university coursework kept in a compendium folder, for coding agents.

Usage: compendium COMMAND [ARGS]

Setting up:
  setup        set up this machine, and a compendium folder when one is given
  upgrade      upgrade Compendium, then set it up again
  uninstall    remove the skill's links and the site from this machine
  skill-path   print the skill's folder
  skill-export write the skill as a .skill file, for apps that add skills by upload
  doctor       check that the tools work, and the compendium folder holding the working directory

The term record:
  term     Term.yaml: checks, classes, schedules, events, reports and the calendar
  materials    the state of each course's materials and their text versions
  context  what a course holds: its Course.md, and its files with their topics
  new          the files waiting in the Inbox, and materials without a current text version
  inbox        process the Inbox as a batch with a report: start it (inbox start), and say what
               each file became (inbox done) or why it stays (inbox left)

The degree:
  degree       Curriculum.yaml and grades: checks, what can be taken next, and progress

Documents:
  document     check a Markdown document and build its page
  bank         check an MCQ bank (bank check), or build its practice page (bank build)
  source       show the pages of notes, slides and handouts (source show), compare them with
               filed ones (source match), and file them (source file, source add)

The site:
  serve        run the site for a compendium folder until stopped; setup installs a service that
               does it in the background
  password     remove the site's password when it is forgotten (password --remove)
  url          print the address of a file or folder on the site

`compendium COMMAND --help` describes a command, and `compendium --version` prints the version.
"""

import importlib
import io
import sys
from pathlib import Path

import yaml

from compendium import version

# command -> (module, function); a command with subcommands maps each of them.
COMMANDS = {
    "setup": ("compendium.setup", "setup_main"),
    "upgrade": ("compendium.setup", "upgrade_main"),
    "uninstall": ("compendium.setup", "uninstall_main"),
    "skill-path": ("compendium.setup", "skill_path_main"),
    "skill-export": ("compendium.setup", "skill_export_main"),
    "doctor": ("compendium.doctor", "main"),
    "term": ("compendium.records", "main"),
    "materials": ("compendium.materials", "main"),
    "context": ("compendium.context", "main"),
    "new": ("compendium.inbox", "main"),
    "inbox": {name: ("compendium.inbox", name) for name in ("start", "done", "left")},
    "degree": ("compendium.degree", "main"),
    "document": ("compendium.document", "main"),
    "bank": {name: ("compendium.bank", f"{name}_main") for name in ("check", "build")},
    "source": {name: ("compendium.source", name) for name in ("show", "match", "file", "add")},
    "serve": ("compendium.library.server", "main"),
    "password": ("compendium.library.login", "main"),
    "url": ("compendium.library.status", "main"),
}


def doc(module) -> str:
    """How a module's commands are used."""
    return (module.__doc__ or "").strip()


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    for stream in (sys.stdout, sys.stderr):  # Windows writes to a pipe in an older encoding
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return
    if argv[0] == "--version":
        print(f"compendium {version()}")
        return
    name, rest = argv[0], argv[1:]
    target = COMMANDS.get(name)
    if target is None:
        sys.exit(f"compendium: no command {name!r}\n\n{__doc__.strip()}")
    if isinstance(target, dict):
        if not rest or rest[0] not in target:
            usage = f"Usage: compendium {name} {' | '.join(target)} ..."
            if rest and rest[0] in ("-h", "--help"):
                modules = {module for module, _ in target.values()}
                print(doc(importlib.import_module(modules.pop())) if len(modules) == 1 else usage)
                return
            sys.exit(usage)
        target, rest = target[rest[0]], rest[1:]
    from compendium.agents import in_login

    if any(in_login(Path(word.split("=", 1)[-1])) for word in rest):  # an agent runs these without asking
        sys.exit("The folder .compendium/login is private: it holds the site's password.")
    module = importlib.import_module(target[0])
    if rest[:1] in (["-h"], ["--help"]):
        print(doc(module))
        return
    try:
        getattr(module, target[1])(rest)
    except OSError as e:
        if e.filename is None:
            raise
        sys.exit(f"{e.filename}: {e.strerror}")
    except yaml.YAMLError as e:  # of the config or a record, which the error names
        sys.exit(str(e))
