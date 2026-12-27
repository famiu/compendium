"""Compendium: the Compendium skill, the tools it uses and the Library."""

import os
import tempfile
from functools import cache
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
SKILL = PACKAGE / "skill"  # what agents load: SKILL.md, the job files and references/
REFERENCES = SKILL / "references"  # the formats and schemas, which the tools also read
ASSETS = PACKAGE / "assets"  # the page templates, fonts and scripts the pages are built from


def version() -> str:
    """The installed version of the package."""
    from importlib.metadata import version

    return version("compendium")


@cache
def cache_folder() -> Path:
    """The folder for what can be made again: ~/.cache/compendium, or one in the system's
    temporary folder where that cannot be written, as in an agent's sandbox."""
    folder = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "compendium"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=folder):
            return folder
    except OSError:
        folder = Path(tempfile.gettempdir()) / f"compendium-{Path.home().name}"
        folder.mkdir(parents=True, exist_ok=True)
        return folder
