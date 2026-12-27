"""Check that the tools work. Changes nothing.

Usage: compendium doctor

Anywhere: whether the skill agents load is this package's and what the machine lacks
for some feature. Inside a compendium folder (the nearest folder at or above the working
directory that holds .compendium/), also the config, Degree.yaml, Curriculum.yaml
(with `compendium degree check`) and each Term.yaml (with `compendium term
check`), each course's Materials/ folder (orphaned or badly fronted text
versions, unreadable originals, anything stray in Materials/), whether the published calendar is current, and whether the
Library serves this folder, on its port and at its address.

Prints the version and the system, then one line per check: ok, FAIL (followed by what to do) or off (a feature
not set up). Exits 1 when any check fails.
"""

from __future__ import annotations

import platform
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from compendium import SKILL, config, degree, folders, ical, materials, records, resolve, setup, version
from compendium.library import service, status

SETUP = "run `compendium setup`"
failed = False


def report(status: str, what: str, fix: str = "") -> None:
    global failed
    print(f"{status:<5} {what}")
    if status == "FAIL":
        failed = True
        if fix:
            print(f"      fix: {fix}")


def problems(what: str, errors: list[str], fix: str) -> None:
    if errors:
        report("FAIL", f"{what}:\n" + "\n".join("        " + e for e in errors), fix)
    else:
        report("ok", what)


def check_skill() -> None:
    for folder in setup.skill_folders():
        place = folder / "compendium"
        if setup.installed(place):
            report("ok", f"skill: {place}")
        else:
            report("FAIL", f"skill: {place} is not this package's skill as it is now ({SKILL})", SETUP)


def check_programs() -> None:
    for feature, why, fix in setup.lacking():
        if feature != "publishing the calendar":  # reported with the calendar
            report("off", f"{feature}: {why} ({fix})")


def check_gh(cfg: dict) -> bool:
    """Whether the calendar can be published: it has a gist, which gh can reach."""
    if not cfg["calendar"].get("gist"):
        report("off", "calendar: calendar.gist is not set, so the calendar is not published")
    elif (state := ical.gh_state()) == "missing":
        report("FAIL", "calendar: missing gh (GitHub CLI), so the calendar is not published", "install the GitHub CLI")
    elif state == "old":
        report("FAIL", "calendar: gh is too old, so the calendar is not published", "update the GitHub CLI")
    elif state == "signed out":
        report("FAIL", "calendar: gh is not logged in, so the calendar is not published", "run gh auth login")
    else:
        report("ok", "calendar: gh is installed and logged in")
        return True
    return False


def check_records(data: Path, cfg_errors: list[str]) -> list[resolve.Term]:
    """Check the records and return the terms that load."""
    loaded: list[resolve.Term] = []
    problems(".compendium/config.yaml", cfg_errors, "correct it as references/config.schema.json describes")
    if not (data / "Degree.yaml").is_file():
        report("FAIL", "Degree.yaml is missing", "finish setting up the compendium folder (setup.md)")
    else:
        problems("Degree.yaml", records.read_degree(data)[1], "write it as references/degree.schema.json describes")
    if cfg_errors:
        return loaded  # the term folders are found by the config's templates
    if (data / degree.CURRICULUM).is_file():
        problems(degree.CURRICULUM, degree.read(data)[1], "fix each error, then run `compendium degree check`")
    found = [d for _, d in folders.term_dirs(data)]
    if not found:
        report("FAIL", "no term folder in Terms/", "set up the current term (record.md, New term)")
    for term_dir in found:
        if (term_dir / "Term.yaml").is_file():
            term, all_errors = records.check(term_dir)
            errors = [e for e in all_errors if not e.startswith(str(data / "Degree.yaml"))]  # reported above
            problems(
                f"{term_dir.name}/Term.yaml",
                errors,
                "fix each error as record.md says, then run `compendium term check`",
            )
            if term:
                loaded.append(term)
        elif term_dir == found[-1]:
            report(
                "FAIL", f"{term_dir.name}: no Term.yaml in the newest term folder", "create it (record.md, New term)"
            )
    return loaded


def check_materials(terms: list[resolve.Term]) -> None:
    """Each course's Materials/ folder. Originals still to convert, stale text versions and copies
    of an item are work to do, not faults; a skipped course (no Originals/) is not checked for orphans."""
    failing = []
    for term in terms:
        for course in term.courses.values():
            cm = materials.course_materials(term, course)
            errors = [
                f"Materials/Transcribed/{m.path}: orphaned, with nothing of the same name in the same "
                "folder of Originals/ that it could be made from"
                for m in cm.items
                if m.state == "orphaned"
            ]
            errors += [
                f"Materials/Transcribed/{m.path}: bad front matter: {m.problem}"
                for m in cm.items
                if m.state == "bad front matter"
            ]
            errors += [
                f"Materials/Originals/{m.path}: cannot be read (a broken link?)"
                for m in cm.items
                if m.state == "unreadable"
            ]
            errors += [f"Materials/{name}: not Originals/ or Transcribed/, so move or delete it" for name in cm.strays]
            if errors:
                failing.append((f"{term.dir.name}/{course.folder}/Materials", errors))
    for what, errors in failing:
        problems(what, errors, "fix each item as materials.md says")
    if not failing:
        report("ok", "course materials: text versions match their originals")


def check_calendar(data: Path, cfg: dict) -> None:
    """Whether the gist holds the calendar the records make."""
    try:
        current = ical.same(ical.published(cfg["calendar"]["gist"]), ical.calendar(data))
    except SystemExit as e:
        report("FAIL", f"calendar: cannot be compared with the published one: {e}", "fix what it names (record.md)")
        return
    if current:
        report("ok", "calendar: the published calendar is current")
    else:
        report(
            "FAIL",
            "calendar: the published calendar is out of date",
            f'run `compendium term publish "{data}"` (record.md, Calendar)',
        )


def answer(url: str, host: str) -> str:
    """ "status <code>" or "no answer (<why>)" for a GET of url sent with the Host header host."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Host": host}), timeout=60) as r:
            return f"status {r.status}"
    except urllib.error.HTTPError as e:
        return f"status {e.code}"
    except OSError as e:
        return f"no answer ({getattr(e, 'reason', e)})"


def check_library(data: Path, cfg: dict) -> None:
    """Whether the site serves this folder, then its address when something else answers there."""
    port, address = cfg["site"]["port"], config.address(cfg["site"])
    state, detail = status.status(data, cfg["site"])
    if state in ("off", "other"):
        report("off", f"Site: {detail}")
        return
    if state == "broken":
        report("FAIL", f"Site: {detail}", f"{SETUP}; if it still fails, {service.log(port)}")
        return
    split = urllib.parse.urlsplit(address)
    if (split.port or {"http": 80, "https": 443}[split.scheme]) == port:
        report("ok", f"Site: {address}/ serves this folder")
        return
    result = answer(f"{address}/", split.netloc)
    if result == "status 200":
        report("ok", f"Site: {address}/ serves this folder, forwarded to port {port}")
    else:
        report(
            "FAIL",
            f"Site: serves this folder on port {port}, but {address}/ gives {result}",
            f"make what serves {address} (site.address in the config) forward to 127.0.0.1:{port}",
        )


def main(argv: list[str]) -> None:
    if argv:
        sys.exit(__doc__)
    print(f"compendium {version()}, {platform.platform()}")
    check_skill()
    check_programs()
    data = config.find(Path.cwd())
    if data is None:
        report("off", f"compendium folder: {Path.cwd()} is not inside one, so only the checks above ran")
        sys.exit(1 if failed else 0)
    print(f"Compendium folder: {data}")
    cfg, cfg_errors = config.settings(data)
    published = check_gh(cfg)
    check_materials(check_records(data, cfg_errors))
    if published:
        check_calendar(data, cfg)
    check_library(data, cfg)
    sys.exit(1 if failed else 0)
