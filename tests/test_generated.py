"""Generated files keep ours; generated regions never conflict while the text around them merges."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from entrymerge import run_generated
from entrymerge.cli import app

REGION = [("index:start", "index:end")]


def doc(intro: str, table: str, outro: str = "end\n") -> str:
    return f"{intro}a\nb\nc\n<!-- index:start -->\n{table}<!-- index:end -->\nd\ne\nf\n{outro}"


def files(tmp_path: Path, base: str, ours: str, theirs: str) -> list[Path]:
    paths = [tmp_path / name for name in ("base", "ours", "theirs")]
    for path, text in zip(paths, (base, ours, theirs), strict=True):
        _ = path.write_text(text)
    return paths


def test_a_generated_file_keeps_ours(tmp_path: Path) -> None:
    base, ours, theirs = files(tmp_path, "0\n", "1\n", "2\n")
    assert run_generated(base, ours, theirs, [])[0] == 0
    assert ours.read_text() == "1\n"


def test_text_merges_and_the_region_keeps_ours(tmp_path: Path) -> None:
    base, ours, theirs = files(tmp_path, doc("x\n", "0\n"), doc("ours\n", "1\n"), doc("x\n", "2\n", outro="theirs\n"))
    assert run_generated(base, ours, theirs, REGION)[0] == 0
    assert ours.read_text() == doc("ours\n", "1\n", outro="theirs\n")


def test_a_conflict_outside_the_region_stays_a_conflict(tmp_path: Path) -> None:
    base, ours, theirs = files(tmp_path, doc("x\n", "0\n"), doc("ours\n", "1\n"), doc("theirs\n", "2\n"))
    assert run_generated(base, ours, theirs, REGION)[0] == 1
    assert "<<<<<<< ours" in ours.read_text()


END = "<!-- index:end -->\n"


@pytest.mark.parametrize("side", ["base", "ours", "theirs"])
def test_a_region_without_its_end_keeps_the_text_after_it(tmp_path: Path, side: str) -> None:
    texts = {name: doc("x\n", "0\n", outro="by hand\n") for name in ("base", "ours", "theirs")}
    texts[side] = texts[side].replace(END, "")
    base, ours, theirs = files(tmp_path, texts["base"], texts["ours"], texts["theirs"])
    code, line = run_generated(base, ours, theirs, REGION)
    assert "d\ne\nf\nby hand\n" in ours.read_text()
    assert "plain merge" in line, code


def test_a_region_whose_end_is_lost_before_the_next_region_keeps_the_text_between(tmp_path: Path) -> None:
    text = doc("x\n", "0\n", outro="between\n") + doc("", "1\n")
    base, ours, theirs = files(tmp_path, text, text, text.replace(END, "", 1))
    code, line = run_generated(base, ours, theirs, REGION)
    assert code == 0
    assert "plain merge" in line
    assert "between\n" in ours.read_text()


def test_a_merge_that_leaves_a_region_open_is_done_as_text(tmp_path: Path) -> None:
    # Each side is well formed; together they drop both the old end and the new one.
    base = "s1 index:start\n0\nold index:end\nA\nB\nC\nD\nE\nnew index:end\nz\n"
    ours_text = base.replace("old index:end\n", "")  # the later end closes the region now
    theirs_text = base.replace("new index:end\n", "")
    base_file, ours, theirs = files(tmp_path, base, ours_text, theirs_text)
    assert run_generated(base_file, ours, theirs, REGION)[0] == 0
    assert ours.read_text() == base.replace("old index:end\n", "").replace("new index:end\n", "")


def test_an_end_marker_that_contains_the_start_marker_keeps_each_body_in_its_region(tmp_path: Path) -> None:
    text = "# gen\n1\n# gen end\ntext\n# gen\n2\n# gen end\n"
    base, ours, theirs = files(tmp_path, text, text, text + "theirs\n")
    code, line = run_generated(base, ours, theirs, [("# gen", "# gen end")])
    assert code == 0
    assert line == "generated regions kept, text merged"
    assert ours.read_text() == text + "theirs\n"


def test_cli_prints_json(tmp_path: Path) -> None:
    base, ours, theirs = files(tmp_path, "0\n", "1\n", "2\n")
    done = CliRunner().invoke(app, ["generated", str(base), str(ours), str(theirs), "out.json", "--json"])
    assert done.exit_code == 0
    assert json.loads(done.stdout) == {
        "schema_version": 1,
        "path": "out.json",
        "exit": 0,
        "result": "generated file: kept ours",
    }


def test_cli_refuses_a_malformed_region(tmp_path: Path) -> None:
    base, ours, theirs = files(tmp_path, "0\n", "1\n", "2\n")
    done = CliRunner().invoke(app, ["generated", str(base), str(ours), str(theirs), "--region", "oops"])
    assert done.exit_code == 2
