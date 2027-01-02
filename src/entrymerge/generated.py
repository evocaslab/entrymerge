"""A merge driver for generated content: it never conflicts, because a later step generates it again.

Without regions the whole file is generated: ours stays. With regions (`START`, `END` marker texts) only the lines
between a line holding START and the next line holding END are generated: the text around them merges as usual, the
marker lines stay and the generated lines go back below their own START line: ours', or theirs' for a region that only
theirs has. A START and its END on one line are text.

A region without its END line (or with another START before it) has no known extent, so nothing in the file counts as
generated: it is merged by plain `git merge-file`, on any side and also when only the merged text is like that. So is
a file where one START line stands twice and both sides changed which regions there are, and one that is not UTF-8.
"""

from __future__ import annotations

from pathlib import Path

from entrymerge.textmerge import ERROR, merge_file, merge_text, with_plain_line_ends, write_file

type Region = tuple[str, list[str]]  # its START line without the line end, and its generated lines


def _is_whole(line: str, regions: list[tuple[str, str]]) -> bool:
    """Return True when a START and its END stand on this one line: it is text, there is no line between them."""
    return any(start in line and end in line.split(start, 1)[1] for start, end in regions)


def split(text: str, regions: list[tuple[str, str]]) -> tuple[str, list[Region]] | None:
    """Return (the text without the generated lines, the regions in order of appearance).

    None when a region is not closed before the next one starts or the text ends.
    """
    kept: list[str] = []
    found: list[Region] = []
    end: str | None = None
    for line in text.splitlines(keepends=True):
        opens = next((stop for start, stop in regions if start in line), None)
        if _is_whole(line, regions):
            if end is not None:
                return None
            opens = None
        if end is None:
            kept.append(line)
            end = opens
            if end is not None:
                found.append((line.strip(), []))
        elif end in line:
            kept.append(line)
            end = None
        elif opens is not None:
            return None
        else:
            found[-1][1].append(line)
    return None if end is not None else ("".join(kept), found)


def _bodies(
    markers: list[str], base: list[Region], ours: list[Region], theirs: list[Region]
) -> list[list[str]] | None:
    """Return the generated lines for each START line of the merged text: ours', or theirs' for a region ours lacks.

    None when one START line stands twice and both sides changed which regions there are: no telling which is which.
    """
    b, o, t = ([marker for marker, _ in side] for side in (base, ours, theirs))
    if all(len(set(side)) == len(side) for side in (b, o, t)):
        lines = dict(theirs) | dict(ours)
        return [lines[marker] for marker in markers] if lines.keys() >= set(markers) else None
    if markers == o and t == b:
        return [body for _, body in ours]
    if markers == t and o == b:
        return [body for _, body in theirs]
    return None


def join(
    text: str, regions: list[tuple[str, str]], sides: tuple[list[Region], list[Region], list[Region]]
) -> str | None:
    """Put the generated lines of (base, ours, theirs) back below their START lines; None when that is not certain."""
    parts = split(text, regions)
    if parts is None or any(body for _, body in parts[1]):
        return None
    bodies = _bodies([marker for marker, _ in parts[1]], *sides)
    if bodies is None:
        return None
    out: list[str] = []
    rest = iter(bodies)
    inside = False
    for line in text.splitlines(keepends=True):
        out.append(line)
        inside = not inside and not _is_whole(line, regions) and any(start in line for start, _ in regions)
        if inside:
            out.extend(next(rest, list[str]()))
    return "".join(out)


def _merge_regions(texts: tuple[str, str, str], regions: list[tuple[str, str]], size: int) -> tuple[str, bool] | None:
    """Return (the merged text, whether it was clean); None when the regions cannot be told apart."""
    plain, line_end = with_plain_line_ends(*texts)
    b, o, t = (split(text, regions) for text in plain)
    if b is None or o is None or t is None:
        return None
    merged, clean = merge_text(b[0], o[0], t[0], size)
    text = join(merged, regions, (b[1], o[1], t[1]))
    if text is None:
        return None
    return text if line_end == "\n" else text.replace("\n", line_end), clean


def run_generated(
    base: Path, ours: Path, theirs: Path, regions: list[tuple[str, str]], marker_size: int = 7
) -> tuple[int, str]:
    """Merge THEIRS into OURS in place (the git merge driver contract); return (exit code, one line).

    An error exits with 129, and OURS is as it was.
    """
    if not regions:
        return 0, "generated file: kept ours"
    result, why = None, "a generated region is not closed or not unique"
    try:
        b, o, t = (path.read_bytes().decode("utf-8") for path in (base, ours, theirs))
        result = _merge_regions((b, o, t), regions, marker_size)
    except UnicodeDecodeError:
        why = "not UTF-8"
    except OSError as exc:
        why = str(exc)
    try:
        if result is None:
            code = merge_file(base, ours, theirs, marker_size)
            return code, f"plain merge ({why}), exit {code}"
        text, clean = result
        write_file(ours, text.encode("utf-8"))
    except OSError as exc:
        return ERROR, f"error, nothing merged: {exc}"
    return (0, "generated regions kept, text merged") if clean else (1, "conflict outside the generated regions")
