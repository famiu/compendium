"""Files of the student's own added to a question, kept in the compendium folder for the agent to
see until their conversation is deleted."""

import re
import shutil
import time
import uuid
from pathlib import Path

from compendium.library.addresses import inside

FOLDER = Path(".compendium", "attachments")
PATH = re.compile(rf"{re.escape(FOLDER.as_posix())}/[0-9a-f]{{32}}/[^/]+")
UNSENT = 7 * 86400  # seconds that one which was never sent is kept


def folder(data: Path) -> Path | None:
    """The folder, made if need be, or None when it leads out of the compendium folder."""
    if not inside(data, data / FOLDER):
        return None
    (data / FOLDER).mkdir(parents=True, exist_ok=True)
    (data / FOLDER / ".gitignore").write_text("*\n", encoding="utf-8")  # private, in a compendium folder kept with git
    return data / FOLDER


def add(data: Path, name: str, file: Path) -> str:
    """Keep the file under this name. Returns its path from the compendium folder."""
    name = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", name).strip(". ")[-120:] or "file"
    path = FOLDER / uuid.uuid4().hex / name
    (data / path).parent.mkdir()
    file.replace(data / path)
    return path.as_posix()


def remove(data: Path, path: str) -> None:
    if PATH.fullmatch(path) and inside(data, data / path):
        shutil.rmtree((data / path).parent, ignore_errors=True)


def unsent(data: Path, sent: set[str]) -> list[str]:
    """Those never sent, once they are old."""
    return [
        p
        for f in (data / FOLDER).glob("*/*")
        if (p := f.relative_to(data).as_posix()) not in sent and f.parent.stat().st_mtime < time.time() - UNSENT
    ]
