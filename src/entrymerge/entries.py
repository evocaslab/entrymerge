"""Merge a YAML list entry by entry: a three-way merge of the items of one top-level list, matched by a key.

A file of the handled shape is a header, a top-level `<list>:` line and a list of maps whose first key is `<key>`:

    # header comment
    items:
      # why this one is off
      - id: a
        enabled: false
      - id: b

Git merges lines, so two branches that edit neighbouring entries conflict although a person resolves it without any
judgment. Here:

- an entry changed on one side only takes that side; one deleted on one side and unchanged on the other is dropped;
- entries added on both sides are kept (an identical one once); the order is ours, and each new entry of theirs goes
  right after the entry it follows in theirs;
- an entry both sides changed is merged key by key the same way (the comment lines above it are one unit, each
  top-level key with its deeper lines another);
- the same key changed differently on both sides, an entry changed on one side and deleted on the other, or one added
  on both with different text, is a real conflict: the entry is written with conflict markers and the exit code is 1;
- the lines up to `<list>:` and after the last entry merge as text.

Entries are line blocks, not a YAML round-trip, so comments stay byte for byte with their entry. A file of another
shape (or a result that does not load as YAML) is merged by plain `git merge-file`, exactly what git would have done.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeIs, cast

import yaml

from entrymerge.textmerge import ERROR, merge_file, merge_text, with_plain_line_ends, write_file

__all__ = ["Layout", "Merged", "Shape", "entry_keys", "merge", "merge_bytes", "merge_text", "parse", "run_driver"]

_KEY = re.compile(r"^ *(?P<key>[\w.-]+):(?:\s|$)")
_SCALAR = r""""(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s#].*?"""  # a quoted scalar may hold ` #`, a plain one ends there


# An id that YAML reads as this very text: a letter, and a hyphen that no number, date or truth value has there.
_PLAIN_ID = re.compile(r"[A-Za-z]+-[\w-]*")


def _loaded_id(text: str) -> str | None:
    """Return the id that a YAML scalar stands for, however it is spelled; None when it is not one value."""
    if _PLAIN_ID.fullmatch(text):
        return text
    try:
        value = cast("object", yaml.safe_load(text))
    except (yaml.YAMLError, ValueError):
        return None
    return None if text.startswith(("|", ">")) or isinstance(value, (list, dict, set)) else str(value)


@dataclass(frozen=True)
class Shape:
    """Which list to merge and which key names an entry (it must be the first key of every entry)."""

    list_key: str = "items"
    id_key: str = "id"

    @property
    def item(self) -> re.Pattern[str]:
        """Return the pattern of the first line of an entry; a comment after the id is not part of the id."""
        return re.compile(rf"^(?P<indent> *)- {re.escape(self.id_key)}:[ \t]+(?P<id>{_SCALAR})(?:[ \t]+#.*|[ \t]*)$")


@dataclass(frozen=True)
class Layout:
    """A file cut into line blocks: the header up to the list key, the entries by id, the lines after them."""

    head: str
    entries: dict[str, str]  # id -> block (leading comment and blank lines, then the entry's lines), in file order
    tail: str


@dataclass
class Merged:
    """The result of a merge: the text (with markers where `conflicts` is not empty) and the conflicting parts."""

    text: str
    conflicts: list[str] = field(default_factory=list)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def parse(text: str, shape: Shape) -> Layout | None:
    """Cut a file into header, entries and tail; None when it does not have the shape."""
    lines = text.splitlines(keepends=True)
    head_line = f"{shape.list_key}:"
    start = next((i for i, line in enumerate(lines) if line.rstrip() == head_line), None)
    if start is None:
        return None
    pattern = shape.item
    entries: dict[str, list[str]] = {}
    current: list[str] | None = None
    pending: list[str] = []
    level = -1
    for line in lines[start + 1 :]:
        bare = line.strip()
        item = pattern.match(line.rstrip("\r\n"))
        if item and (level < 0 or len(item["indent"]) == level):
            level = len(item["indent"])
            ident = _loaded_id(item["id"])
            if ident is None or ident in entries:
                return None
            current = entries[ident] = [*pending, line]
            pending = []
        elif not bare or (bare.startswith("#") and (level < 0 or _indent(line) <= level)):
            pending.append(line)
        elif current is not None and _indent(line) > level:
            current.extend([*pending, line])
            pending = []
        else:
            return None
    head = "".join(lines[: start + 1])
    return Layout(head, {ident: "".join(block) for ident, block in entries.items()}, "".join(pending))


def _with_newline(block: str) -> str:
    return block if not block or block.endswith("\n") else block + "\n"


def _markers(ours: str, base: str, theirs: str, size: int) -> str:
    """Return one entry's conflict block in diff3 style."""
    return "".join(
        (
            f"{'<' * size} ours\n",
            _with_newline(ours),
            f"{'|' * size} base\n",
            _with_newline(base),
            f"{'=' * size}\n",
            _with_newline(theirs),
            f"{'>' * size} theirs\n",
        )
    )


def _decide(ident: str, base: dict[str, str], ours: dict[str, str], theirs: dict[str, str]) -> tuple[str | None, bool]:
    """Return (the merged block or None when it is dropped, conflict) for one id."""
    b, o, t = base.get(ident), ours.get(ident), theirs.get(ident)
    if o == t:
        return o, False
    if o == b:
        return t, False
    if t == b:
        return o, False
    return None, True


def _order(base: dict[str, str], ours: dict[str, str], theirs: dict[str, str]) -> list[str]:
    """Return the ids of the result in order: ours, then theirs' own entries after their anchor."""
    order = list(ours)
    ours_new = {ident for ident in ours if ident not in base}
    previous: str | None = None
    for ident in theirs:
        if ident not in ours:
            at = order.index(previous) + 1 if previous is not None else 0
            while at < len(order) and order[at] in ours_new:
                at += 1
            order.insert(at, ident)
        previous = ident
    return order  # an entry deleted on both sides is in neither list, so it is gone


def entry_keys(block: str, shape: Shape) -> dict[str, str] | None:
    """Cut one entry into units: `#lead` (the lines above it), `-` (its first line) and one per further key.

    A key unit is its `key:` line plus every deeper line after it; a comment or blank line at the key's indentation
    goes with the key below it. None when the block has another shape.
    """
    pattern = shape.item
    lines = block.splitlines(keepends=True)
    at = next((i for i, line in enumerate(lines) if pattern.match(line.rstrip("\r\n"))), None)
    if at is None:
        return None
    units: dict[str, list[str]] = {"#lead": lines[:at], "-": [lines[at]]}
    level = len(lines[at]) - len(lines[at].lstrip(" -"))  # the column of the first key
    current = units["-"]
    pending: list[str] = []
    for line in lines[at + 1 :]:
        key = _KEY.match(line)
        if key and _indent(line) == level:
            if key["key"] in units:
                return None
            current = units[key["key"]] = [*pending, line]
            pending = []
        elif not line.strip() or (line.lstrip().startswith("#") and _indent(line) <= level):
            pending.append(line)
        elif _indent(line) > level:
            current.extend([*pending, line])
            pending = []
        else:
            return None
    current.extend(pending)
    return {key: "".join(unit) for key, unit in units.items()}


def _merge_entry(base: str, ours: str, theirs: str, shape: Shape) -> str | None:
    """Merge one entry both sides changed, key by key; None when a key (or the lead comment) conflicts."""
    units = [entry_keys(x, shape) if x else {} for x in (base, ours, theirs)]
    if any(u is None for u in units):
        return None
    b, o, t = (u for u in units if u is not None)
    out: list[str] = []
    for key in _order(b, o, t):
        unit, conflict = _decide(key, b, o, t)
        if conflict:
            return None
        if unit is not None:
            out.append(_with_newline(unit))
    return "".join(out)


def _lead(block: str) -> str:
    """Return the comment and blank lines a block starts with; empty when there is no comment."""
    lines: list[str] = []
    for line in block.splitlines(keepends=True):
        if line.strip() and not line.lstrip().startswith("#"):
            break
        lines.append(line)
    return "".join(lines) if any(line.strip() for line in lines) else ""


def _without_second_lead(base: Layout, ours: Layout, theirs: Layout) -> dict[str, str]:
    """Return theirs' entries without a comment that a new entry on each side took over from the same place in base."""

    def leads(side: Layout) -> dict[str | None, str]:
        return {None: _lead(side.tail), **{ident: _lead(block) for ident, block in side.entries.items()}}

    b, o, t = leads(base), leads(ours), leads(theirs)
    taken = [lead for ident, lead in b.items() if lead and lead not in {o.get(ident), t.get(ident)}]
    entries = dict(theirs.entries)
    for lead in taken:
        first = any(ident not in b and text.startswith(lead) for ident, text in o.items())
        second = next((i for i, text in t.items() if i is not None and i not in b and text.startswith(lead)), None)
        if first and second is not None and second not in ours.entries:
            entries[second] = entries[second].removeprefix(lead)
    return entries


def _merge_layouts(base: Layout, ours: Layout, theirs: Layout, shape: Shape, marker_size: int) -> Merged:
    theirs = Layout(theirs.head, _without_second_lead(base, ours, theirs), theirs.tail)
    out: list[str] = []
    conflicts: list[str] = []
    head, clean = merge_text(base.head, ours.head, theirs.head, marker_size)
    out.append(head)
    if not clean:
        conflicts.append("header")
    for ident in _order(base.entries, ours.entries, theirs.entries):
        block, conflict = _decide(ident, base.entries, ours.entries, theirs.entries)
        if conflict and ident in base.entries and ident in ours.entries and ident in theirs.entries:
            sides = (base.entries[ident], ours.entries[ident], theirs.entries[ident])
            if (block := _merge_entry(*sides, shape)) is not None:
                conflict = False
        if conflict:
            conflicts.append(ident)
            sides = (ours.entries.get(ident, ""), base.entries.get(ident, ""), theirs.entries.get(ident, ""))
            out.append(_markers(*sides, marker_size))
        elif block is not None:
            out.append(_with_newline(block))
    tail, clean = merge_text(base.tail, ours.tail, theirs.tail, marker_size)
    out.append(tail)
    if not clean:
        conflicts.append("tail")
    return Merged("".join(out), conflicts)


def _is_mapping(value: object) -> TypeIs[dict[object, object]]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeIs[list[object]]:
    return isinstance(value, list)


def _loads(text: str, shape: Shape) -> bool:
    """Return True when the text loads as YAML into a mapping that holds the list, no id twice."""
    try:
        data = cast("object", yaml.safe_load(text))
    except (yaml.YAMLError, ValueError):  # ValueError: a date that does not exist
        return False
    entries = data.get(shape.list_key) if _is_mapping(data) else None
    if not _is_list(entries):
        return False
    ids = [str(entry.get(shape.id_key)) for entry in entries if _is_mapping(entry)]
    return len(ids) == len(set(ids))


def merge(base: str, ours: str, theirs: str, shape: Shape, marker_size: int = 7) -> Merged | None:
    """Merge three texts entry by entry; None when a side has another shape or the result does not load."""
    (base, ours, theirs), line_end = with_plain_line_ends(base, ours, theirs)
    layouts = [parse(x, shape) for x in (base, ours, theirs)]
    if any(x is None for x in layouts) or not all(_loads(x, shape) for x in (ours, theirs)):
        return None
    b, o, t = (x for x in layouts if x is not None)
    result = _merge_layouts(b, o, t, shape, marker_size)
    if not result.conflicts and not (_loads(result.text, shape) and parse(result.text, shape) is not None):
        return None
    if line_end != "\n":
        result.text = result.text.replace("\n", line_end)
    return result


def merge_bytes(base: bytes, ours: bytes, theirs: bytes, shape: Shape) -> bytes | None:
    """Return the clean entry-wise merge, or None (not UTF-8, another shape, a conflict)."""
    try:
        result = merge(base.decode("utf-8"), ours.decode("utf-8"), theirs.decode("utf-8"), shape)
    except (UnicodeDecodeError, OSError):
        return None
    if result is None or result.conflicts:
        return None
    return result.text.encode("utf-8")


def run_driver(base: Path, ours: Path, theirs: Path, shape: Shape, marker_size: int = 7) -> tuple[int, str]:
    """Merge THEIRS into OURS in place (the git merge driver contract); return (exit code, one line).

    An error exits with 129, and OURS is as it was.
    """
    result, why = None, f"not a `{shape.list_key}` list"
    try:
        b, o, t = (p.read_bytes().decode("utf-8") for p in (base, ours, theirs))
        result = merge(b, o, t, shape, marker_size)
    except (UnicodeDecodeError, OSError) as exc:
        why = str(exc)
    try:
        if result is None:
            code = merge_file(base, ours, theirs, marker_size)
            return code, f"plain merge ({why}), exit {code}"
        write_file(ours, result.text.encode("utf-8"))
    except OSError as exc:
        return ERROR, f"error, nothing merged: {exc}"
    if result.conflicts:
        return 1, f"conflict in {len(result.conflicts)} entr(y/ies): {', '.join(result.conflicts[:5])}"
    return 0, "merged entry by entry"
