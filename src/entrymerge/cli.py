"""The `entrymerge` command: the two merge drivers git calls, and help for agents."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated, Final

import typer

from entrymerge import __version__
from entrymerge.entries import Shape, run_driver
from entrymerge.generated import run_generated
from entrymerge.textmerge import ERROR

SCHEMA_VERSION: Final[int] = 1
AGENT_HELP: Final[str] = """entrymerge: git merge drivers. Git calls them; do not call them by hand to resolve a merge.

Configure once per clone (the file names go in .gitattributes):
  git config merge.entries.driver "entrymerge driver --list items --key id %O %A %B %P --marker-size %L"
  git config merge.generated.driver "entrymerge generated %O %A %B %P --marker-size %L"
  data/items.yaml merge=entries
  docs/index.json merge=generated

Exit codes: 0 merged, 1 conflict markers left in the file, 129 an error or wrong usage (git stops the merge).
--json prints one object with schema_version, path, exit and result.
"""

app = typer.Typer(
    add_completion=False, no_args_is_help=True, help="Git merge drivers for YAML lists and generated files."
)

Base = Annotated[Path, typer.Argument(help="%O: the merge base's version.")]
Ours = Annotated[Path, typer.Argument(help="%A: ours; the result is written here.")]
Theirs = Annotated[Path, typer.Argument(help="%B: theirs.")]
Shown = Annotated[str, typer.Argument(help="%P: the path in the repo (shown only).")]
MarkerSize = Annotated[int, typer.Option(help="%L: the conflict marker size.")]
Json = Annotated[bool, typer.Option("--json", help="Print the result as one JSON object.")]


def _finish(path: str, code: int, line: str, *, as_json: bool) -> None:
    if as_json:
        report = {"schema_version": SCHEMA_VERSION, "path": path, "exit": code, "result": line}
        _ = sys.stdout.write(json.dumps(report) + "\n")
    else:
        _ = sys.stderr.write(f"{path}: {line}\n")
    raise typer.Exit(code)


def _version(value: bool) -> None:
    if value:
        _ = sys.stdout.write(f"entrymerge {__version__} (evocaslab-entrymerge)\n")
        raise typer.Exit(0)


@app.callback()
def root(
    version: Annotated[bool, typer.Option("--version", callback=_version, is_eager=True)] = False,
) -> None:
    """Git merge drivers for YAML lists and generated files."""
    _ = version


@app.command()
def driver(
    base: Base,
    ours: Ours,
    theirs: Theirs,
    path: Shown = "",
    list_key: Annotated[str, typer.Option("--list", help="The top-level key that holds the list.")] = "items",
    id_key: Annotated[str, typer.Option("--key", help="The first key of every entry; it names the entry.")] = "id",
    marker_size: MarkerSize = 7,
    as_json: Json = False,
) -> None:
    """Merge a YAML list entry by entry."""
    code, line = run_driver(base, ours, theirs, Shape(list_key, id_key), marker_size)
    _finish(path or str(ours), code, line, as_json=as_json)


@app.command()
def generated(
    base: Base,
    ours: Ours,
    theirs: Theirs,
    path: Shown = "",
    region: Annotated[
        list[str] | None,
        typer.Option(help="START..END: marker texts around a generated region (repeatable); none: the whole file."),
    ] = None,
    marker_size: MarkerSize = 7,
    as_json: Json = False,
) -> None:
    """Never conflict on generated content: keep ours."""
    regions: list[tuple[str, str]] = []
    for text in region or []:
        start, sep, end = text.partition("..")
        if not (start and sep and end):
            raise typer.BadParameter(f"a region is START..END, got {text!r}")
        regions.append((start, end))
    code, line = run_generated(base, ours, theirs, regions, marker_size)
    _finish(path or str(ours), code, line, as_json=as_json)


@app.command("agent-help")
def agent_help() -> None:
    """Print how an agent sets the drivers up and reads their result."""
    _ = sys.stdout.write(AGENT_HELP)


def main() -> None:
    """Run the command; whatever is neither merged nor a conflict exits with 129, which git does not take for one."""
    try:
        app()
    except SystemExit as done:
        raise SystemExit(done.code if done.code in {0, 1} else ERROR) from done
    except Exception as exc:
        _ = sys.stderr.write(f"entrymerge: error, nothing merged: {exc!r}\n")
        raise SystemExit(ERROR) from exc
