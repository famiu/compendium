"""Changes values in a YAML file that people and agents write too, as text: its comments, order and
layout stay, and only what differs is written.

edited() gives the text of a file that is to hold other data, and raises Unchanged when what it
wrote does not read back as exactly that. save() writes files unless one has changed since it was read.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from difflib import SequenceMatcher
from pathlib import Path

import yaml

SPREAD = ("courses",)  # the lists whose items are written over several lines, unless those there are not


class Unchanged(ValueError):
    """The file cannot be edited here; the message says why."""


class Changed(ValueError):
    """The file is no longer what was read."""


def held(path: Path) -> bytes:
    """What a file holds, b"" when there is none."""
    return path.read_bytes() if path.exists() else b""


def save(*files: tuple[Path, bytes, bytes]) -> None:
    """Write files, each given with what it held (b"" when there was none) and what it is to hold: all of them, or none
    when one cannot be. One that someone else has changed by then keeps their change."""
    files = tuple((path.resolve(), raw, new) for path, raw, new in files)
    parts, done = [], []
    try:
        for path, _, new in files:
            path.parent.mkdir(parents=True, exist_ok=True)
            part = path.with_name(f".{path.name}.part")
            parts.append(part)
            part.write_bytes(new)
            if path.exists():
                part.chmod(path.stat().st_mode & 0o7777)
        for path, raw, _ in files:
            if held(path) != raw:
                raise Changed(f"{path.name} changed just now, so nothing was saved. Try again.")
        for part, (path, raw, new) in zip(parts, files, strict=True):
            part.replace(path)
            done.append((path, raw, new))
    except BaseException:
        for path, raw, new in done:
            if held(path) == new:
                path.write_bytes(raw) if raw else path.unlink()
        for part in parts:
            part.unlink(missing_ok=True)
        raise


def lines_ended(text: str, new: str) -> str:
    """new, with the line ends of a text that has several kinds: each line's own, and those of its first line for one that is new."""
    had, now = text.splitlines(keepends=True), new.splitlines(keepends=True)
    plain, usual = [line.replace("\r\n", "\n") for line in had], "\r\n" if had[0].endswith("\r\n") else "\n"
    out = [line.replace("\n", usual) for line in now]
    for a, b, size in SequenceMatcher(None, plain, now, autojunk=False).get_matching_blocks():
        out[b : b + size] = had[a : a + size]
    return "".join(out)


def edited(text: str, want: dict, load: Callable[[str], object], name: str) -> str:
    """text changed to hold want, as load reads it. name is the file's, for the message."""
    had = load(text) or {}
    if had == want:
        return text
    if "\r\n" in text:
        return lines_ended(text, edited(text.replace("\r\n", "\n"), want, load, name))
    if text and not text.endswith("\n"):
        return edited(text + "\n", want, load, name).removesuffix("\n")
    root = yaml.compose(text, Loader=yaml.SafeLoader)
    try:
        writer = Writer(text, load)
        if root is None or isinstance(root, yaml.ScalarNode):
            new = text + writer.block(want, 0)
        else:
            writer.change(root, had, want)
            new = writer.done()
        kept = load(new) or {}
    except (yaml.YAMLError, ValueError):
        kept = None
    if kept != want:
        raise Unchanged(f"Compendium could not edit {name} as it is written. Ask your agent to make this change.")
    return new


def is_flow(node) -> bool:
    return isinstance(node, yaml.ScalarNode) or bool(node.flow_style)


class Writer:
    """The changes to one text: change() collects them and done() makes them."""

    def __init__(self, text: str, load: Callable[[str], object]):
        self.text, self.load = text, load
        self.changes: list[tuple[int, int, str]] = []  # from, to and what stands there
        self.flows: set[tuple[int, int]] = set()  # those that replace or cut a {...} or [...]

    def done(self) -> str:
        out, at = [], 0
        for start, end, new in sorted(self.changes, key=lambda c: c[:2]):
            if start < at:
                raise ValueError("two changes in one place")
            if (start, end) in self.flows and re.search(r"(^|\s)#.*\n", self.text[start:end]):
                raise ValueError("a comment among what is replaced")
            out += [self.text[at:start], new]
            at = end
        return "".join(out) + self.text[at:]

    # ---- what is written

    def scalar(self, value, flow: bool = False) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if not isinstance(value, str):
            return str(value)
        if value and value == value.strip() and "\n" not in value and not re.match(r"\d[\d:-]*:", value):
            try:
                if self.load(f"[{value}]" if flow else f"- {value}\n") == [value] and self.load(f"k: {value}\n") == {
                    "k": value
                }:
                    return value
            except yaml.YAMLError:
                pass
        return json.dumps(value, ensure_ascii=False)

    def flow(self, value) -> str:
        if isinstance(value, dict):
            return "{" + ", ".join(f"{k}: {self.flow(v)}" for k, v in value.items()) + "}"
        if isinstance(value, list):
            return "[" + ", ".join(map(self.flow, value)) + "]"
        return self.scalar(value, True)

    def after_key(self, key: str, value, indent: int) -> str:
        """What follows a key and its colon in a block, line end included."""
        if isinstance(value, dict) and value:
            return "\n" + self.block(value, indent + 2)
        if isinstance(value, list) and value and any(isinstance(v, (dict, list)) or " " in str(v) for v in value):
            return "\n" + "".join(self.item(v, indent + 2, key in SPREAD) for v in value)
        return f" {self.flow(value) if isinstance(value, (dict, list)) else self.scalar(value)}\n"

    def block(self, value: dict, indent: int) -> str:
        return "".join(f"{' ' * indent}{k}:{self.after_key(k, v, indent)}" for k, v in value.items())

    def item(self, value, indent: int, spread: bool) -> str:
        if spread and isinstance(value, dict) and value:
            return f"{' ' * indent}- {self.block(value, indent + 2).lstrip(' ')}"
        return f"{' ' * indent}- {self.flow(value) if isinstance(value, (dict, list)) else self.scalar(value)}\n"

    # ---- where it goes

    def lines_of(self, first, last) -> tuple[int, int]:
        """Where the lines from the start of a node to the end of another start and end, without the
        comments and empty lines after them."""
        while not is_flow(last):  # the end of a block is only marked where the next thing starts
            last = last.value[-1][1] if isinstance(last, yaml.MappingNode) else last.value[-1]
        start, end = first.start_mark.index - first.start_mark.column, last.end_mark.index - (last.end_mark.column == 0)
        while True:
            line = self.text.rfind("\n", 0, max(end, start)) + 1
            if line <= start or (self.text[line:end].strip() and not self.text[line:end].lstrip().startswith("#")):
                break
            end = line - 1
        return start, self.text.index("\n", end) + 1

    def put(self, start: int, end: int, new: str) -> None:
        self.changes.append((start, end, new))

    def put_flow(self, start: int, end: int, new: str) -> None:
        self.flows.add((start, end))
        self.put(start, end, new)

    def change(self, node, had, want, key=None) -> None:
        """Turn a node whose data is had into want. key is the node of the key it is the value of, if any."""
        if type(had) is type(want) and had == want:
            return
        if isinstance(node, yaml.MappingNode) and isinstance(want, dict) and (key is None or set(had) & set(want)):
            return self.mapping(node, had, want)
        if isinstance(node, yaml.SequenceNode) and node.value and isinstance(want, list) and want:
            return self.sequence(node, had, want, key)
        if is_flow(node):
            if key is not None and self.in_block(key) and isinstance(want, (dict, list)) and want:
                colon = self.text.index(":", key.end_mark.index) + 1
                line_end = self.text.index("\n", node.end_mark.index)
                rest = self.text[node.end_mark.index : line_end].rstrip()
                new = self.after_key(key.value, want, key.start_mark.column)
                return self.put(
                    colon, line_end + 1, rest + new if new.startswith("\n") else new.rstrip("\n") + rest + "\n"
                )
            return self.put_flow(
                node.start_mark.index,
                node.end_mark.index,
                self.flow(want) if isinstance(want, (dict, list)) else self.scalar(want, True),
            )
        if key is None:
            raise ValueError("a whole block to replace")
        colon = self.text.index(":", key.end_mark.index) + 1
        self.put(colon, colon, self.after_key(key.value, want, key.start_mark.column).rstrip("\n"))
        self.put(*self.lines_of(node, node), "")

    def in_block(self, key) -> bool:
        """Whether a key starts its line, or its item of a block list."""
        line = self.text.rfind("\n", 0, key.start_mark.index) + 1
        return not self.text[line : key.start_mark.index].strip(" -")

    def without(self, pairs: list, n: int) -> None:
        """Take part n out of a {...} or [...], given where each starts and ends."""
        start, end = pairs[n]
        if n + 1 < len(pairs):
            self.put_flow(start, pairs[n + 1][0], "")
        else:
            self.put_flow(pairs[n - 1][1] if n else start, end, "")

    def mapping(self, node, had: dict, want: dict) -> None:
        nodes = {k.value: (k, v) for k, v in node.value}
        order, places = list(nodes), [(k.start_mark.index, v.end_mark.index) for k, v in node.value]
        gone = [k for k in order if k not in want]
        for k in gone:
            if node.flow_style:
                if len(gone) > 1:
                    return self.put_flow(node.start_mark.index, node.end_mark.index, self.flow(want))
                self.without(places, order.index(k))
            elif self.text[self.lines_of(*nodes[k])[0] : nodes[k][0].start_mark.index].strip():
                raise ValueError("the first line of an item")
            else:
                self.put(*self.lines_of(*nodes[k]), "")
        last = None
        for k, v in want.items():
            if k in nodes:
                self.change(nodes[k][1], had[k], v, nodes[k][0])
                last = k
                continue
            after = nodes[last or order[-1]]
            if node.flow_style:
                self.put(after[1].end_mark.index, after[1].end_mark.index, f", {k}: {self.flow(v)}")
            else:
                where = self.lines_of(*after)[1]
                new = self.block({k: v}, node.start_mark.column)
                apart = not node.start_mark.column and new.count("\n") > 1  # a part of the file
                self.put(where, where, "\n" * apart + new)

    def sequence(self, node, had: list, want: list, key) -> None:
        def names(items: list) -> list:
            return [
                v["code"] if isinstance(v, dict) and "code" in v else json.dumps(v, sort_keys=True, default=str)
                for v in items
            ]

        spread = key is not None and key.value in SPREAD and not is_flow(node.value[-1])
        for what, a, b, c, d in SequenceMatcher(None, names(had), names(want), autojunk=False).get_opcodes():
            if what == "equal" or (what == "replace" and b - a == d - c):
                for n in range(b - a):
                    self.change_item(node, a + n, had[a + n], want[c + n], spread)
                continue
            if node.flow_style and what != "insert":
                self.changes = [x for x in self.changes if not node.start_mark.index <= x[0] < node.end_mark.index]
                return self.put_flow(node.start_mark.index, node.end_mark.index, self.flow(want))
            for n in range(a, b):
                self.put(*self.lines_of(node.value[n], node.value[n]), "")
            if not want[c:d]:
                continue
            if node.flow_style:
                new = ", ".join(map(self.flow, want[c:d]))
                at = node.value[a - 1].end_mark.index if a else node.value[0].start_mark.index
                self.put(at, at, f", {new}" if a else f"{new}, ")
            else:
                at = (
                    self.lines_of(node.value[a - 1], node.value[a - 1])[1]
                    if a
                    else self.lines_of(node.value[0], node.value[0])[0]
                )
                self.put(at, at, "".join(self.item(v, node.start_mark.column, spread) for v in want[c:d]))

    def change_item(self, node, n: int, had, want, spread: bool) -> None:
        item = node.value[n]
        if had == want:
            return
        if is_flow(item) or (isinstance(item, yaml.MappingNode) and isinstance(want, dict) and set(had) & set(want)):
            if isinstance(item, yaml.ScalarNode) and not node.flow_style and not isinstance(want, (dict, list)):
                return self.put(item.start_mark.index, item.end_mark.index, self.scalar(want))
            return self.change(item, had, want)
        self.put(*self.lines_of(item, item), self.item(want, node.start_mark.column, spread))
