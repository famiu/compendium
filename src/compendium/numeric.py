"""The `numeric` block of a document: values the reader works out and checks.

read_check() reads the block's YAML (document-format.md, "Numeric checks") and gives its problems,
and check_html() is the form the page shows. The form's blanks work on paper; the script
(assets/numeric.js) adds the button that compares them, in order, with the answers.
"""

import html
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal

MAX_BYTES = 16 * 1024
MAX_FIELDS = 6
MAX_PLACES = 4
KEYS = ("places", "fields")
NUMBER = re.compile(r"[+-]?(?:0|[1-9]\d{0,14})(?:\.\d{1,15})?")


@dataclass
class Check:
    places: int = 0  # decimal places of the answers
    fields: list[tuple[str, str, str]] = field(default_factory=list)  # label, answer as a plain decimal, clue


def read_check(source: str) -> tuple[Check | None, list[tuple[int, str]]]:
    """The check a block's YAML describes, or None with its problems, each with its
    line in the block, counted from 0."""
    import yaml

    if len(source.encode("utf-8")) > MAX_BYTES:
        return None, [(0, f"a check is at most {MAX_BYTES // 1024} KiB")]
    problems: list[tuple[int, str]] = []

    def at(node, message: str) -> None:
        problems.append((node.start_mark.line, message))

    try:
        documents = 0
        for event in yaml.parse(source, yaml.SafeLoader):
            documents += isinstance(event, yaml.DocumentStartEvent)
            if isinstance(event, yaml.AliasEvent) or getattr(event, "anchor", None):
                at(event, "a check has no YAML anchors or aliases")
            elif getattr(event, "tag", None):
                at(event, "a check has no YAML tags")
        root = yaml.compose(source, yaml.SafeLoader) if documents == 1 and not problems else None
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        return None, [(mark.line if mark else 0, f"the check is not valid YAML: {getattr(e, 'problem', None) or e}")]
    if problems:
        return None, problems
    if not isinstance(root, yaml.MappingNode):
        return None, [(0, "a check is one mapping with the key fields and, when needed, places")]

    def text(node, what: str) -> str:
        if not isinstance(node, yaml.ScalarNode) or node.tag != "tag:yaml.org,2002:str" or not node.value.strip():
            at(node, f"{what} must be text that is not empty, in quotes")
            return ""
        return node.value.strip()

    values = {}
    for key, value in root.value:
        name = key.value if isinstance(key, yaml.ScalarNode) else None
        if name not in KEYS:
            at(
                key,
                f"unknown key {name!r} in a check; use {', '.join(KEYS)}" if name else "a check's keys are plain names",
            )
        elif name in values:
            at(key, f"'{name}' is given twice")
        else:
            values[name] = value
    if "fields" not in values:
        problems.append((0, "a check needs 'fields'"))

    check = Check()
    if "places" in values:
        node = values["places"]
        if (
            isinstance(node, yaml.ScalarNode)
            and node.tag == "tag:yaml.org,2002:int"
            and re.fullmatch(rf"[0-{MAX_PLACES}]", node.value)
        ):
            check.places = int(node.value)
        else:
            at(node, f"places must be a whole number from 0 to {MAX_PLACES}")
    rows = values.get("fields")
    if rows is not None and not (isinstance(rows, yaml.SequenceNode) and 1 <= len(rows.value) <= MAX_FIELDS):
        at(rows, f"fields must list 1 to {MAX_FIELDS} rows of [label, answer, clue]")
    elif rows is not None:
        for n, row in enumerate(rows.value, 1):
            if not isinstance(row, yaml.SequenceNode) or len(row.value) != 3:
                at(row, f"row {n} must be [label, answer, clue]")
                continue
            label, answer, clue = row.value
            check.fields.append(
                (
                    text(label, f"row {n}: the label"),
                    number(answer, check.places, n, at),
                    text(clue, f"row {n}: the clue"),
                )
            )
    return (None, sorted(problems, key=lambda p: p[0])) if problems else (check, [])


def number(node, places: int, row: int, at) -> str:
    """A row's answer as a plain decimal, to the precision asked for."""
    import yaml

    if (
        not isinstance(node, yaml.ScalarNode)
        or node.tag not in ("tag:yaml.org,2002:int", "tag:yaml.org,2002:float")
        or not NUMBER.fullmatch(node.value)
    ):
        at(node, f"row {row}: the answer must be a number in plain decimal digits, without quotes, such as -6.25")
        return "0"
    value = Decimal(node.value)
    if value != round(value, places):
        at(node, f"row {row}: the answer {node.value} has more decimal places than places: {places}")
    return f"{abs(value) if value == 0 else value:f}"


def check_html(check: Check, title: str, n: int) -> str:
    """The form of the nth check of a page. Its inputs have no name, so that nothing could
    send them, and no numeric keyboard, since a phone's lacks the minus sign. Only the
    script shows and enables the button."""
    esc = html.escape
    uid = f"check_{n}"  # no heading's id holds an underscore
    data = json.dumps(
        {"places": check.places, "fields": [[answer, clue] for _, answer, clue in check.fields]},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    rows = "".join(
        f'<div class="check-row"><label for="{uid}_{i}">{esc(label)}</label>'
        f'<input class="input" id="{uid}_{i}" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="60">'
        f'<p class="check-clue" id="{uid}_{i}_clue"></p></div>\n'
        for i, (label, _, _) in enumerate(check.fields, 1)
    )
    return (
        f'<form class="numeric panel" id="{uid}" aria-labelledby="{uid}_title" autocomplete="off" novalidate '
        f'data-check="{esc(data)}">\n'
        f'<p class="check-title" id="{uid}_title">{esc(title)}</p>\n{rows}'
        '<div class="check-actions" hidden><button type="submit" class="btn" disabled>Check answers</button>'
        '<output></output><span class="check-live" role="status"></span></div>\n</form>\n'
    )
