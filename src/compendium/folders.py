"""The names of the folders of terms and their courses, from the templates in a compendium folder's config."""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from compendium import REFERENCES, loaders

CONFIG_SCHEMA = REFERENCES / "config.schema.json"
TERM_FIELDS = ("name", "number")
COURSE_FIELDS = ("name", "code", "section")
PLACEHOLDER = re.compile(r"\{(\w+)(?::(\d+))?\}")


def folder_templates(data: Path) -> dict[str, str]:
    """The term and course folder templates: folders in the compendium folder's config,
    each key left out taking its default from the config schema."""
    props = json.loads(CONFIG_SCHEMA.read_text(encoding="utf-8"))["properties"]["folders"]["properties"]
    out = {k: v["default"] for k, v in props.items()}
    cfg = data / ".compendium" / "config.yaml"
    if cfg.is_file():
        with cfg.open("rb") as f:
            out.update((yaml.load(f, Loader=loaders.Typed) or {}).get("folders") or {})
    return out


def template_parts(template: str, fields: tuple[str, ...]) -> list:
    """A folder template as a list of parts: literal text, a field as (name, width), or an
    optional part, a list of text and fields. Raises ValueError for a template that breaks
    the rules in config.schema.json (folders)."""

    def scan(s: str) -> list:
        out, pos = [], 0
        for m in PLACEHOLDER.finditer(s):
            if m[1] not in fields:
                raise ValueError(f"'{template}': {{{m[1]}}} is not one of {', '.join(fields)}")
            out += [s[pos : m.start()], (m[1], int(m[2] or 0))]
            pos = m.end()
        out.append(s[pos:])
        if any(isinstance(x, str) and ("{" in x or "}" in x) for x in out):
            raise ValueError(f"'{template}' has a brace outside a {{field}}")
        return [x for x in out if x != ""]

    if re.search(r"[<>]", re.sub(r"<[^<>]*>", "", template)):
        raise ValueError(f"'{template}' has an unmatched < or >, or a <...> inside another")
    out, pos = [], 0
    for m in re.finditer(r"<([^<>]*)>", template):
        out += scan(template[pos : m.start()])
        inner = scan(m[1])
        if not any(isinstance(x, tuple) for x in inner):
            raise ValueError(f"'{template}': <{m[1]}> holds no field")
        out.append(inner)
        pos = m.end()
    return out + scan(template[pos:])


def render(template: str, fields: tuple[str, ...], values: dict[str, object]) -> str:
    """The folder name a template gives. An optional part with an empty field is left out;
    a required field that is empty raises ValueError."""

    def value(f: tuple[str, int]) -> str:
        """What stands for a field, "" for one that is empty."""
        v = values.get(f[0])
        return "" if v in (None, "") else str(v).zfill(f[1])

    out = []
    for x in template_parts(template, fields):
        if isinstance(x, str):
            out.append(x)
        elif isinstance(x, tuple):
            if not (v := value(x)):
                raise ValueError(f"'{template}' needs {x[0]}, which is empty")
            out.append(v)
        elif all(isinstance(y, str) or value(y) for y in x):
            out += [y if isinstance(y, str) else value(y) for y in x]
    return "".join(out)


def template_pattern(template: str, fields: tuple[str, ...]) -> re.Pattern:
    """A pattern matching the names a template gives, with a named group per field."""
    seen: set[str] = set()

    def piece(x) -> str:
        if isinstance(x, str):
            return re.escape(x)
        if x[0] in seen:
            return f"(?P={x[0]})"
        seen.add(x[0])
        value = r"\d+" if x[0] == "number" else ".+?"
        return f"(?P<{x[0]}>{value})"

    return re.compile(
        "".join(
            f"(?:{''.join(map(piece, x))})?" if isinstance(x, list) else piece(x)
            for x in template_parts(template, fields)
        )
    )


def term_dirs(data: Path) -> list[tuple[int, Path]]:
    """The term folders in data/Terms, those whose names fit folders.term, by number."""
    pattern = template_pattern(folder_templates(data)["term"], TERM_FIELDS)
    out = []
    root = data / "Terms"
    if root.is_dir():
        for d in root.iterdir():
            if d.is_dir() and (m := pattern.fullmatch(d.name)) and m["number"]:
                out.append((int(m["number"]), d))
    return sorted(out)


def file_name(s: str) -> str:
    """s with what Windows, macOS or Linux does not take in a file's name replaced or left out."""
    s = re.sub(r"[/\\|]", "-", re.sub(r"\s*:", " -", s))
    return re.sub(r"\s+", " ", re.sub(r'[*?"<>\x00-\x1f]', "", s)).strip().rstrip(". ")


def course_folder(template: str, c: dict) -> str:
    """A course's folder name, from its Term.yaml entry."""
    return file_name(render(template, COURSE_FIELDS, {k: c.get(k) for k in COURSE_FIELDS}))
