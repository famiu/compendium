"""How the YAML files that students and agents write are read. A key given twice in a mapping is an error,
as only one of its values could count."""

from __future__ import annotations

from typing import Any

import yaml
from yaml.composer import Composer, ComposerError

MERGE = "tag:yaml.org,2002:merge"  # of <<, which takes in the keys of other mappings


class Unique(Composer):
    """For a loader, before the PyYAML loader it is made from. Keys are compared as they are written,
    before those of a merge are among them, which may repeat them."""

    def compose_mapping_node(self, anchor):
        node, seen = super().compose_mapping_node(anchor), {}
        for key, _ in node.value:
            if not isinstance(key, yaml.ScalarNode) or key.tag == MERGE:
                continue
            if first := seen.get((key.tag, key.value)):
                raise ComposerError(
                    None,
                    None,
                    f"the key {key.value!r} is given twice, first on line {first.start_mark.line + 1}",
                    key.start_mark,
                )
            seen[key.tag, key.value] = key
        return node


class Typed(Unique, yaml.SafeLoader):
    """Reads numbers, dates and the like as such."""


class Plain(Unique, yaml.BaseLoader):
    """Reads every value as it is written."""


def typed(source: str | bytes) -> Any:
    return yaml.load(source, Loader=Typed)


def placed(e: yaml.YAMLError) -> tuple[int | None, str]:
    """The line of a file that is not valid YAML where it goes wrong, when that is known, and what is wrong."""
    if not isinstance(e, yaml.MarkedYAMLError) or not e.problem_mark:
        return None, " ".join(str(e).split())
    message = e.problem or ""
    if e.context and e.context_mark:
        message += f" ({e.context} that starts on line {e.context_mark.line + 1})"
    return e.problem_mark.line + 1, message


def problem(e: yaml.YAMLError) -> str:
    """What is wrong in a file that is not valid YAML, as 'line <n>: <message>'."""
    line, message = placed(e)
    return f"line {line}: {message}" if line else message
