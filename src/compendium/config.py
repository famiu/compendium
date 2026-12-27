"""Read a compendium folder's tool settings, DATA_DIR/.compendium/config.yaml.

The compendium folder is the folder holding .compendium/; agents take the nearest one
at or above the working directory (find()). The file is validated against the
skill's references/config.schema.json; an absent file means every default.

find() gives the compendium folder holding a path, folder() the one a command works on, read() the file as written and its
problems, settings() the settings with every default filled in, address() the
Library's address, and init() writes a new config holding only comments: its
format and the defaults. change() gives settings new values. The other modules and the Library read the config
through it.
"""

import json
import re
import sys
from functools import lru_cache
from pathlib import Path

import yaml

from compendium import REFERENCES, edits, folders

SCHEMA = REFERENCES / "config.schema.json"
CONFIG = Path(".compendium") / "config.yaml"  # in the compendium folder


def find(start: Path) -> Path | None:
    """The compendium folder at or above start: the nearest folder holding .compendium/."""
    start = start.resolve()
    return next((p for p in (start, *start.parents) if (p / ".compendium").is_dir()), None)


def folder(given: str | None) -> Path:
    """The compendium folder a command was given, or else the one holding the working directory."""
    data = Path(given).expanduser().resolve() if given else find(Path.cwd())
    if data is None:
        sys.exit(f"{Path.cwd()} is not inside a compendium folder (a folder holding .compendium/)")
    return data


def schema() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


def defaults(schema: dict) -> dict:
    """The default of every key in an object schema, nested objects included."""
    out = {}
    for key, prop in schema.get("properties", {}).items():
        if "default" in prop:
            out[key] = prop["default"]
        elif prop.get("type") == "object":
            out[key] = defaults(prop)
    return out


def merged(base: dict, over: dict) -> dict:
    out = dict(base)
    for key, value in over.items():
        out[key] = merged(base[key], value) if isinstance(value, dict) and isinstance(base.get(key), dict) else value
    return out


def read(data: Path) -> tuple[dict, list[str]]:
    """The config as written, and its problems, each as '<path>: <where>: <message>'.
    An absent file is an empty config; a config with problems reads as empty."""
    path = data / CONFIG
    if not path.is_file():
        return {}, []
    try:
        raw = yaml.safe_load(path.read_bytes())
    except yaml.YAMLError as e:
        return {}, [f"{path}: {yaml_problem(e)}"]
    raw = {} if raw is None else raw
    problems = [f"{path}: {p}" for p in problems_in(raw)]
    return ({} if problems else raw), problems


def problems_in(raw) -> list[str]:
    """The problems of a config's data, each as '<where>: <message>'."""
    import jsonschema

    errors = sorted(
        jsonschema.Draft202012Validator(schema()).iter_errors(raw), key=lambda e: list(map(str, e.absolute_path))
    )
    return [f"{'.'.join(map(str, e.absolute_path)) or 'top level'}: {e.message}" for e in errors] or [
        f"folders.{p}" for p in folder_problems(raw.get("folders") or {})
    ]


def yaml_problem(e: yaml.YAMLError) -> str:
    """What is wrong in a file that is not valid YAML, as 'line <n>: <message>'."""
    if not isinstance(e, yaml.MarkedYAMLError) or not e.problem_mark:
        return " ".join(str(e).split())
    message = f"line {e.problem_mark.line + 1}: {e.problem}"
    if e.context and e.context_mark:
        message += f" ({e.context} that starts on line {e.context_mark.line + 1})"
    return message


def folder_problems(given: dict) -> list[str]:
    """The problems of the folder templates given, each as '<key>: <message>'."""
    out = []
    for key, fields in (("term", folders.TERM_FIELDS), ("course", folders.COURSE_FIELDS)):
        if key in given:
            try:
                parts = folders.template_parts(given[key], fields)
            except ValueError as e:
                out.append(f"{key}: {e}")
                continue
            if key == "term" and not any(isinstance(x, tuple) and x[0] == "number" for x in parts):
                out.append(f"{key}: '{given[key]}' must hold {{number}} outside <...>")
    return out


def settings(data: Path) -> tuple[dict, list[str]]:
    """The settings, every default filled in, and the config's problems."""
    raw, problems = read(data)
    return merged(defaults(schema()), raw), problems


@lru_cache(maxsize=16)
def _site(raw: bytes, data: Path) -> dict:
    return settings(data)[0]["site"]


def site(data: Path) -> dict:
    """The site settings of a compendium folder, with their defaults, name too. The file is read again when it changes."""
    path = data / CONFIG
    found = _site(path.read_bytes() if path.is_file() else b"", data)
    return {"name": data.name} | found


def address(site: dict) -> str:
    """The address the Library is opened at, from the site settings."""
    return site.get("address") or f"http://localhost:{site['port']}"


def init(data: Path) -> None:
    path = data / CONFIG
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    shown = yaml.safe_dump(defaults(schema()), sort_keys=False, default_flow_style=None).splitlines()
    shown = [re.sub(r"^(\s*time: )(\d\d:\d\d)$", r'\1"\2"', line) for line in shown]  # quoted, as the schema asks
    lines = [
        "# Format: compendium skill, references/config.schema.json",
        "# Every setting is optional. Without calendar.gist the calendar is not published.",
        "# The defaults:",
    ] + [f"#   {line}" for line in shown]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def change(data: Path, **parts: dict) -> None:
    """Give settings of the config new values, {key: value} for each part named, None to leave one to its
    default. The rest of the file stays as written; raises ValueError for a value the format does not take."""
    edits.save(changed(data, **parts))


def changed(data: Path, **parts: dict) -> tuple[Path, bytes, bytes]:
    """What change() writes, as edits.save() takes it."""
    path = data / CONFIG
    raw = path.read_bytes() if path.is_file() else b""  # before it is read, so that a change since is noticed
    had, problems = read(data)
    if problems:
        raise ValueError("\n".join(problems))
    want = dict(had)
    for name, values in parts.items():
        part = {k: v for k, v in ((want.get(name) or {}) | values).items() if v is not None}
        want[name] = part
        if not part:
            del want[name]
    if errors := problems_in(want):
        raise ValueError("\n".join(errors))
    try:
        return path, raw, edits.edited(raw.decode("utf-8"), want, yaml.safe_load, CONFIG.as_posix()).encode("utf-8")
    except edits.Unchanged:
        if path.is_file() and path.read_bytes() != raw:
            raise edits.Changed(f"{path.name} changed just now, so nothing was saved. Try again.") from None
        raise


def set_port(data: Path, port: int) -> None:
    """Make site.port in the config port."""
    if read(data)[0].get("site", {}).get("port") == port:
        return
    try:
        change(data, site={"port": port})
    except edits.Unchanged:
        raise ValueError(f"{data / CONFIG}: set site.port to {port} yourself") from None
