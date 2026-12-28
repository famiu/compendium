"""The Inbox: what the user has handed over that is still to process, and a report of each
batch of it.

Usage: compendium new [DATA_DIR]
       compendium inbox start [FILE...]
       compendium inbox done FILE RESULT...
       compendium inbox left FILE REASON

`new` prints the files in the compendium folder's Inbox/ and, for the terms under way (else the
next or latest one), the originals of course materials that have no text version and
arrived in the last 7 days, and those that changed since their text version was made, or
"nothing new" when there is none. It changes nothing.

`start` begins a batch of every file in Inbox/, or of each FILE given, and prints them. Each file of the batch then
ends in one of two ways, which the user sees in the Library's Inbox:

`done` records what a file became, once all of it is filed, and deletes the file if it is
still in Inbox/ as it was when the batch began. RESULT is the path of each file it was filed as, or of the filed one it
duplicates, which must be there.
`left` records why a file stays in Inbox/: a sentence for the user, with the question that
settles it.

FILE is a path as `start` prints it, from the compendium folder. A folder stands for every file in it.
DATA_DIR defaults to the compendium folder holding the working directory. The reports are in
.compendium/reports/, one file for each batch.
"""

import datetime as dt
import hashlib
import sys
import time
from collections.abc import Iterable
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from compendium import config, materials, resolve

INBOX = "Inbox"
REPORTS = Path(".compendium/reports")
RECENT = 7 * 86400  # seconds
NAMED = 15  # files named before the rest are only counted
# Files that are no one's notes: a download still under way, an Office file's lock and what the system leaves.
IGNORED = (".part", ".crdownload", ".download", ".tmp", ".ini", ".db", ".lnk")


def waiting(folder: Path) -> list[Path]:
    """The files in a folder and the folders in it, without those that hold nothing to process."""
    if not folder.is_dir():
        return []
    files = (folder / f for f in sorted(materials.files_under(folder), key=materials.natural_key))
    return [f for f in files if f.is_file() and not f.name.startswith("~$") and f.suffix.lower() not in IGNORED]


def rows(data: Path) -> dict[str, list[Path]]:
    """What is waiting in the Inbox as the user sees it there: the files of each file or folder
    directly in it, by its name."""
    out: dict[str, list[Path]] = {}
    for f in waiting(data / INBOX):
        out.setdefault(f.relative_to(data / INBOX).parts[0], []).append(f)
    return out


def remove(data: Path, files: list[Path]) -> None:
    """Delete files of the Inbox, and the folders in it that this leaves empty."""
    for f in files:
        f.unlink(missing_ok=True)
        for folder in f.parents:
            if folder == data / INBOX or not folder.is_dir() or any(folder.iterdir()):
                break
            folder.rmdir()


def arrived(path: Path) -> float:
    """When a file came to where it is: a copy may keep the date of what it was copied from."""
    s = path.stat()
    return max(s.st_mtime, s.st_ctime)  # ty: ignore[deprecated]  # on Windows only, where it is when the file was made


def unfinished(data: Path) -> tuple[list[str], list[str]]:
    """The recent originals without a text version and the stale ones, by their paths in the compendium folder."""
    recent, stale = [], []
    terms, _ = resolve.load_all(data)
    for term in resolve.select(terms, resolve.today_in(data)).terms:
        for course in term.courses.values():
            folder = term.dir / course.folder / "Materials" / "Originals"
            for m in materials.course_materials(term, course).items:
                path = folder / m.path
                if m.state == "stale":
                    stale.append(path.relative_to(data).as_posix())
                elif m.state == "unconverted" and time.time() - arrived(path) < RECENT:
                    recent.append(path.relative_to(data).as_posix())
    return recent, stale


def section(title: str, names: list[str]) -> list[str]:
    if not names:
        return []
    more = [f"  and {len(names) - NAMED} more"] if len(names) > NAMED else []
    return [f"{title} ({len(names)}):"] + [f"  {n}" for n in names[:NAMED]] + more


def data_folder(argv: list[str]) -> Path:
    """The compendium folder named by at most one argument, else the one holding the working directory."""
    if len(argv) > 1 or (argv[:1] and argv[0].startswith("-")):
        sys.exit(__doc__)
    at = Path(argv[0]).expanduser() if argv else Path.cwd()
    data = config.find(at)
    if data is None:
        sys.exit(f"{at} is not inside a compendium folder (a folder holding .compendium/)")
    return data


def main(argv: list[str]) -> None:
    data = data_folder(argv)
    recent, stale = unfinished(data)
    lines = (
        section("In the Inbox", [f.relative_to(data / INBOX).as_posix() for f in waiting(data / INBOX)])
        + section("Materials without a text version", recent)
        + section("Materials changed since their text version was made", stale)
    )
    print("\n".join(lines) or "nothing new")


# ---------------------------------------------------------------- batches


@dataclass
class Item:
    """A file of a batch, by its path in Inbox/."""

    file: str
    digest: str = ""  # of its content when the batch began
    became: list[str] = field(default_factory=list)  # paths in the compendium folder
    left: str = ""  # why it stays


@dataclass
class Batch:
    path: Path
    started: dt.datetime
    items: list[Item]

    def save(self) -> None:
        items = [
            {"file": i.file, "sha256": i.digest}
            | ({"became": i.became} if i.became else {})
            | ({"left": i.left} if i.left else {})
            for i in self.items
        ]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        part = self.path.with_suffix(".part")  # only one command writes at a time (alone)
        part.write_text(
            yaml.safe_dump(
                {"started": f"{self.started:%Y-%m-%d %H:%M}", "items": items},
                allow_unicode=True,
                sort_keys=False,
                width=1000,
            ),
            encoding="utf-8",
        )
        part.replace(self.path)


def batches(data: Path) -> list[Batch]:
    """Every batch, the latest first. A report that does not read is left out."""
    out = []
    for path in sorted((data / REPORTS).glob("*.yaml"), reverse=True):
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
            out.append(
                Batch(
                    path,
                    dt.datetime.strptime(str(raw["started"]), "%Y-%m-%d %H:%M"),
                    [
                        Item(
                            str(i["file"]),
                            str(i.get("sha256", "")),
                            [str(b) for b in i.get("became", [])],
                            str(i.get("left", "")),
                        )
                        for i in raw["items"]
                    ],
                )
            )
        except (OSError, ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError):
            continue
    return out


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@contextmanager
def alone(data: Path):
    """One command at a time reads and changes the reports."""
    lock = data / REPORTS / ".lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            lock.touch(exist_ok=False)
            break
        except (FileExistsError, PermissionError):  # Windows refuses while the last one is being removed
            try:
                if time.time() - lock.stat().st_mtime > 60:  # left by a command that was killed
                    lock.unlink()
            except OSError:
                pass
            time.sleep(0.05)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def start(argv: list[str]) -> None:
    if any(a.startswith("-") for a in argv):
        sys.exit(__doc__)
    data = here()
    files = {f.relative_to(data / INBOX).as_posix(): f for f in waiting(data / INBOX)}
    if argv:
        chosen = {given: under(inside(data, given), files) for given in argv}
        if missing := [given for given, names in chosen.items() if not names]:
            sys.exit(f"no batch was started: {', '.join(missing)} not in {INBOX}/")
        files = {name: f for name, f in files.items() if any(name in names for names in chosen.values())}
    items = [Item(name, digest(f)) for name, f in files.items()]
    if not items:
        print("nothing in the Inbox")
        return
    with alone(data):
        now = resolve.now_in(data).replace(tzinfo=None, microsecond=0)
        while (path := data / REPORTS / f"{now:%Y-%m-%d %H%M%S}.yaml").exists():
            now += dt.timedelta(seconds=1)
        Batch(path, now, items).save()
    print("\n".join(f"{INBOX}/{i.file}" for i in items))


def here() -> Path:
    data = config.find(Path.cwd())
    if data is None:
        sys.exit("run this in the compendium folder (a folder holding .compendium/)")
    return data


def inside(data: Path, file: str) -> str:
    """The path in Inbox/ that a path from the compendium folder names."""
    path = Path(file).expanduser()
    for p in (path, path.parent.resolve() / path.name):  # its folder may be reached through a link
        for inbox in (data / INBOX, (data / INBOX).resolve(), Path(INBOX)):
            if p.is_relative_to(inbox):
                return p.relative_to(inbox).as_posix()
    return path.as_posix()


def under(name: str, files: Iterable[str]) -> list[str]:
    """Those of the files that a path in Inbox/ stands for: the file itself, or every file in the folder."""
    return [f for f in files if f == name or f.startswith(name + "/")]


def named(data: Path, file: str) -> tuple[Batch, list[Item]]:
    """The latest batch and the items of it that a path from the compendium folder names."""
    batch = next(iter(batches(data)), None)
    if batch is None:
        sys.exit("no batch has been started: run `compendium inbox start`")
    names = under(inside(data, file), [i.file for i in batch.items])
    items = [i for i in batch.items if i.file in names]
    if not items:
        sys.exit(
            f"{file} is not in the batch started {batch.started:%Y-%m-%d %H:%M}: one that arrived since is for the next"
        )
    return batch, items


def done(argv: list[str]) -> None:
    if len(argv) < 2 or argv[0].startswith("-"):
        sys.exit(__doc__)
    data, results = here(), []
    for given in argv[1:]:
        path = next((p for p in (Path(given).expanduser().resolve(), (data / given).resolve()) if p.is_file()), None)
        if path is None:
            sys.exit(f"nothing was recorded: {given} does not exist")
        if not path.is_relative_to(data.resolve()) or path.is_relative_to((data / INBOX).resolve()):
            sys.exit(f"nothing was recorded: {given} is not a filed copy in the compendium folder")
        results.append(path.relative_to(data.resolve()).as_posix())
    kept = []
    with alone(data):
        batch, items = named(data, argv[0])
        for item in items:
            item.became, item.left = results, ""
        batch.save()
        for item in items:
            source = data / INBOX / item.file
            if source.is_file() and digest(source) != item.digest:
                kept.append(item.file)
            else:
                remove(data, [source])
    for name in kept:
        print(f"{INBOX}/{name} is not the file it was when the batch began, so it stays for the next one")
    print(
        f"{len(items)} file{'' if len(items) == 1 else 's'} done, {sum(not i.became and not i.left for i in batch.items)} to go"
    )


def left(argv: list[str]) -> None:
    if len(argv) != 2 or argv[0].startswith("-"):
        sys.exit(__doc__)
    data = here()
    with alone(data):
        batch, items = named(data, argv[0])
        for item in items:
            item.became, item.left = [], argv[1].strip()
        batch.save()
    print(f"{sum(not i.became and not i.left for i in batch.items)} to go")
