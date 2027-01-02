"""The plain three-way text merge both drivers fall back to (`git merge-file`)."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Final

ERROR: Final = 129  # the exit code of a failed driver: git reads 1 to 128 as a conflict
_BINARY_LOOK: Final = 8000  # where git looks for the zero byte of a binary file
_GIT_ERROR = 128  # git merge-file exits with the number of conflicts, capped at 127; an error is 128 or above


def _line_end(text: str) -> str | None:
    """Return the one line end a text has; None when it mixes them or has no line."""
    lines = text.count("\n")
    windows = text.count("\r\n")
    if lines == 0 or windows not in {0, lines}:
        return None
    return "\r\n" if windows else "\n"


def with_plain_line_ends(base: str, ours: str, theirs: str) -> tuple[tuple[str, str, str], str]:
    """Return (the texts with `\\n` as their line end, the line end of the result).

    The line end merges like a line: the side that changed it wins. When a side mixes them, all three stay as they are.
    """
    b, o, t = (_line_end(text) for text in (base, ours, theirs))
    if o is None or t is None or "\r\n" not in {b, o, t}:
        return (base, ours, theirs), "\n"
    plain = (base.replace("\r\n", "\n"), ours.replace("\r\n", "\n"), theirs.replace("\r\n", "\n"))
    return plain, t if o == b else o


def _check(done: subprocess.CompletedProcess[bytes]) -> None:
    if done.returncode < 0 or done.returncode >= _GIT_ERROR:
        raise OSError(done.stderr.decode("utf-8", "replace").strip() or "git merge-file failed")


def merge_text(base: str, ours: str, theirs: str, marker_size: int = 7) -> tuple[str, bool]:
    """Return (the line merge of three texts, whether it was clean)."""
    if theirs in {ours, base}:
        return ours, True
    if ours == base:
        return theirs, True
    with tempfile.TemporaryDirectory(prefix="entrymerge-") as tmp:
        names: list[str] = []
        for name, data in (("ours", ours), ("base", base), ("theirs", theirs)):
            file = Path(tmp) / name
            _ = file.write_bytes(data.encode("utf-8"))
            names.append(str(file))
        cmd = ["git", "merge-file", "-p", f"--marker-size={marker_size}", "-L", "ours", "-L", "base", "-L", "theirs"]
        done = subprocess.run([*cmd, *names], capture_output=True, check=False)
    _check(done)
    return done.stdout.decode("utf-8"), done.returncode == 0


def write_file(path: Path, data: bytes) -> None:
    """Replace the file as a whole: when a write fails, the old one is still there."""
    path = path.resolve()
    handle, name = tempfile.mkstemp(prefix=".entrymerge-", dir=path.parent)
    new = Path(name)
    try:
        with os.fdopen(handle, "wb") as file:
            _ = file.write(data)
        new.chmod(path.stat().st_mode & 0o7777)
        _ = new.replace(path)
    finally:
        new.unlink(missing_ok=True)


def merge_file(base: Path, ours: Path, theirs: Path, marker_size: int = 7) -> int:
    """Merge THEIRS into OURS in place, as git would without a driver; return 0 when clean, else 1.

    A binary file stays ours and is a conflict, as in git. Raises OSError when git or the write fails.
    """
    if any(b"\0" in path.read_bytes()[:_BINARY_LOOK] for path in (base, ours, theirs)):
        return 1
    cmd = ["git", "merge-file", "-p", f"--marker-size={marker_size}", "-L", "ours", "-L", "base", "-L", "theirs"]
    done = subprocess.run([*cmd, str(ours), str(base), str(theirs)], capture_output=True, check=False)
    _check(done)
    write_file(ours, done.stdout)
    return 0 if done.returncode == 0 else 1
