"""An error is never a conflict: git reads an exit code above 128 as one, and our file is whole or untouched."""

from __future__ import annotations

import os
import resource
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

import pytest

from entrymerge import run_generated
from entrymerge.cli import main
from entrymerge.textmerge import merge_file, merge_text

COMMAND = [sys.executable, "-c", "from entrymerge.cli import main; main()"]
LIST = "items:\n" + "".join(f"  - id: entry-{n}\n    text: some words to fill the file\n" for n in range(60))
REGION = [("index:start", "index:end")]


def files(tmp_path: Path, *texts: str | bytes) -> list[Path]:
    paths = [tmp_path / name for name in ("base", "ours", "theirs")]
    for path, text in zip(paths, texts, strict=True):
        _ = path.write_bytes(text.encode() if isinstance(text, str) else text)
    return paths


def small_disk() -> None:
    resource.setrlimit(resource.RLIMIT_FSIZE, (512, 512))


@pytest.mark.parametrize(
    ("args", "texts"),
    [
        (["driver"], (LIST, LIST + "  - id: ours\n", "# theirs\n" + LIST)),
        (["driver"], ("text\n" * 900, "ours\n" + "text\n" * 900, "text\n" * 900 + "theirs\n")),
        (["generated", "--region", "index:start..index:end"], ("a\n" * 900, "o\n" + "a\n" * 900, "a\n" * 900 + "t\n")),
    ],
)
def test_a_write_that_fails_leaves_ours_and_is_an_error(
    tmp_path: Path, args: list[str], texts: tuple[str, str, str]
) -> None:
    paths = files(tmp_path, *texts)
    done = subprocess.run([*COMMAND, *args, *paths], capture_output=True, check=False, preexec_fn=small_disk)
    assert done.returncode > 128, done.stderr
    assert paths[1].read_text() == texts[1]
    assert sorted(path.name for path in tmp_path.iterdir()) == ["base", "ours", "theirs"]


def test_a_file_that_cannot_be_read_is_an_error(tmp_path: Path) -> None:
    base, ours, theirs = files(tmp_path, LIST, LIST, LIST)
    theirs.unlink()
    done = subprocess.run([*COMMAND, "driver", base, ours, theirs], capture_output=True, check=False)
    assert done.returncode > 128
    assert run_generated(base, ours, theirs, REGION)[0] > 128


def test_a_wrong_setup_is_an_error_not_a_conflict(tmp_path: Path) -> None:
    paths = files(tmp_path, LIST, LIST, LIST)
    for args in (["generated", "--region", "nothing"], ["driver", "--no-such-option"], ["no-such-command"]):
        done = subprocess.run([*COMMAND, *args, *paths], capture_output=True, check=False)
        assert done.returncode == 129, args
    assert subprocess.run([*COMMAND, "driver"], capture_output=True, check=False).returncode == 129
    assert subprocess.run([*COMMAND, "--version"], capture_output=True, check=False).returncode == 0


def test_a_binary_file_stays_ours_and_conflicts_as_in_git(tmp_path: Path) -> None:
    base, ours, theirs = files(tmp_path, b"\0a", b"\0b", b"\0c")
    assert merge_file(base, ours, theirs) == 1
    assert ours.read_bytes() == b"\0b"


def test_the_result_keeps_the_mode_of_the_file(tmp_path: Path) -> None:
    base, ours, theirs = files(tmp_path, "a\nb\nc\n", "o\na\nb\nc\n", "a\nb\nc\nt\n")
    ours.chmod(0o750)
    assert merge_file(base, ours, theirs) == 0
    assert ours.read_text() == "o\na\nb\nc\nt\n"
    assert ours.stat().st_mode & 0o777 == 0o750


def test_git_stops_a_merge_whose_driver_fails(tmp_path: Path) -> None:
    # in a commit hook these name the repo that is committed to
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}

    def git(*args: str) -> subprocess.CompletedProcess[bytes]:
        who = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null"]
        return subprocess.run(["git", *who, *args], cwd=tmp_path, env=env, capture_output=True, check=False)

    def commit(text: str) -> None:
        _ = (tmp_path / "items.yaml").write_text(text)
        assert git("add", "-A").returncode == 0
        assert git("commit", "-qm", "x").returncode == 0

    _ = git("init", "-qb", "main")
    call = f'"{sys.executable}" -c "from entrymerge.cli import main; main()" driver "$@"'
    driver = f"sh -c 'ulimit -f 1; exec {call}' -"
    _ = git("config", "merge.entries.driver", f"{driver} %O %A %B %P")
    _ = (tmp_path / ".gitattributes").write_text("items.yaml merge=entries\n")
    commit(LIST)
    _ = git("checkout", "-qb", "side")
    commit("# theirs\n" + LIST)
    _ = git("checkout", "-q", "main")
    commit(LIST + "  - id: ours\n")
    assert git("merge", "side").returncode != 0
    assert (tmp_path / "items.yaml").read_text() == LIST + "  - id: ours\n"


def test_a_region_on_one_line_is_text(tmp_path: Path) -> None:
    line = "<!-- index:start --> count: {} <!-- index:end -->\n"
    around = "above\nmore\n{}below\nmore\n<!-- index:start -->\n{}<!-- index:end -->\nlast\n"
    base = around.format(line.format(1), "x\n")
    theirs = around.format(line.format(2), "their x\n")
    ours = "ours\n" + around.format(line.format(1), "our x\n")
    old, mine, new = files(tmp_path, base, ours, theirs)
    assert run_generated(old, mine, new, REGION)[0] == 0
    assert mine.read_text() == "ours\n" + around.format(line.format(2), "our x\n")
    old, mine, new = files(tmp_path, base, around.format(line.format(3), "x\n"), theirs)
    assert run_generated(old, mine, new, REGION)[0] == 1
    assert "count: 2" in mine.read_text()


def test_a_region_on_one_line_inside_another_is_left_to_git(tmp_path: Path) -> None:
    text = "<!-- index:start -->\na\n<!-- index:start --> b <!-- index:end -->\nc\n<!-- index:end -->\n"
    old, mine, new = files(tmp_path, text, "ours\n" + text, text.replace(" b ", " their b "))
    code, line = run_generated(old, mine, new, REGION)
    assert "plain merge" in line
    assert code in {0, 1}
    assert "their b" in mine.read_text()


def test_127_or_more_conflicts_in_git_merge_file_is_a_conflict_not_an_error(tmp_path: Path) -> None:
    def text(tag: str) -> str:
        return "".join(f"a {n}\nb {n}\nc {n}\n{tag} {n}\n" for n in range(130))

    base, ours, theirs = files(tmp_path, text("base"), text("ours"), text("theirs"))
    merged, clean = merge_text(text("base"), text("ours"), text("theirs"))
    assert clean is False
    assert "<<<<<<< ours\n" in merged
    assert merge_file(base, ours, theirs) == 1
    assert "<<<<<<< ours\n" in ours.read_text()


def test_unexpected_exception_in_main_exits_129(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base, ours, theirs = files(tmp_path, LIST, LIST, LIST)

    def boom(*_args: object, **_kwargs: object) -> NoReturn:
        raise RuntimeError("boom")

    monkeypatch.setattr("entrymerge.cli.run_driver", boom)
    monkeypatch.setattr(sys, "argv", ["entrymerge", "driver", str(base), str(ours), str(theirs)])
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 129
    assert "entrymerge: error, nothing merged:" in capsys.readouterr().err
