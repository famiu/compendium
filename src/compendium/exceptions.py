"""Records in Term.yaml that the user missed a class, that it taught nothing new, or that
nobody's notes of it are coming, and takes such an entry out again. The rest of the file stays as it is written."""

from __future__ import annotations

from pathlib import Path

from compendium import records, resolve
from compendium.edits import Unchanged, edited

KINDS = ("Missed", "No new material", "No notes")


def changed(text: str, entry: dict, on: bool) -> str:
    """The record with entry, {"date", "course", "kind"} and "at" on a day with several classes of
    the course, added to its exceptions in order of date (on), or without it."""
    record = resolve.loads(text)
    had = record.get("exceptions") or []
    same = [x for x in had if all(x.get(k) == entry.get(k) for k in ("date", "course", "kind", "at"))]
    if bool(same) == on:
        return text
    if on:
        at = next((i for i, x in enumerate(had) if x["date"] > entry["date"]), len(had))
        want = [*had[:at], entry, *had[at:]]
    else:
        if set(same[0]) - set(entry):
            raise Unchanged("There is more recorded about this class. Ask your agent to change it.")
        want = [x for x in had if x is not same[0]]
    return edited(text, record | {"exceptions": want}, resolve.loads, "Term.yaml")


def marked(folder: Path, entries: list[dict], on: bool) -> tuple[Path, bytes, bytes]:
    """A term's Term.yaml with changed() for each entry, as edits.save takes it: the file, what it holds and what it
    is to hold. Raises Unchanged when a class is not in the record or something else is recorded about it."""
    path = folder / "Term.yaml"
    raw = path.read_bytes()
    term, old = resolve.load(folder), raw.decode("utf-8")
    new = old
    for entry in entries:
        day = resolve.date(entry["date"])
        if entry["course"] not in term.courses or not any(
            c.is_at(entry.get("at")) for c in term.classes(day, day, [entry["course"]])
        ):
            raise Unchanged(
                ("One of these classes" if len(entries) > 1 else "This class")
                + " is no longer in the record. Reload the page."
            )
        new = changed(new, entry, on)
    if set(records.entry_errors(folder, resolve.loads(new))) - set(records.entry_errors(folder, resolve.loads(old))):
        raise Unchanged("The record for this class has changed. Reload the page.")
    return path, raw, new.encode("utf-8")
