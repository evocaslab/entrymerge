"""Entries merge by id, comments stay with their entry, real conflicts keep markers; then real git merges."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from entrymerge import Shape, entry_keys, merge, merge_bytes, merge_text, parse, run_driver

SHAPE = Shape("items", "id")
HEAD = "# Tools.\n# Marks: see docs.\nitems:\n"
A = "  - id: a\n    owner: team\n    branch: main\n"
B = "  - id: b\n    owner: team\n    branch: main\n"
C = "  - id: c\n    owner: team\n    branch: main\n"
D_OFF = "  # 2026-01-05: registered but off.\n  - id: d\n    disabled: true\n"


def doc(*entries: str) -> str:
    return HEAD + "".join(entries)


def edited(entry: str, old: str, new: str) -> str:
    assert old in entry
    return entry.replace(old, new)


def merged(base: str, ours: str, theirs: str) -> str | None:
    result = merge(base, ours, theirs, SHAPE)
    assert result is not None
    return None if result.conflicts else result.text


A_DEV = edited(A, "branch: main", "branch: dev")
B_NOTE = "  # open since 2026\n" + B  # the line right after A's last one


def test_parse_keeps_the_comment_above_an_entry_with_it() -> None:
    layout = parse(doc(A, D_OFF), SHAPE)
    assert layout is not None
    assert list(layout.entries) == ["a", "d"]
    assert layout.entries["d"].startswith("  # 2026-01-05")
    assert layout.head == HEAD


def test_parse_keeps_a_deeper_comment_inside_its_entry() -> None:
    entry = "  - id: e\n    # reason for the pause\n    paused: busy\n"
    layout = parse(doc(entry, A), SHAPE)
    assert layout is not None
    assert layout.entries["e"] == entry


@pytest.mark.parametrize(
    "text",
    [
        "other:\n  - id: a\n",
        doc(A, A),
        doc(A) + "other: 1\n",
        doc("  - owner: team\n    id: a\n"),
    ],
)
def test_other_shapes_are_not_handled(text: str) -> None:
    assert parse(text, SHAPE) is None


@pytest.mark.parametrize(
    ("line", "ident"),
    [
        ("- id: x # note", "x"),
        ("- id: 'x' # note", "x"),
        ('- id: "x"\t# note', "x"),
        ('- id: "x # y"', "x # y"),
        ("- id: x#1", "x#1"),
        ("- id: it's # note", "it's"),
    ],
)
def test_a_comment_after_the_id_is_not_part_of_it(line: str, ident: str) -> None:
    layout = parse(doc(f"  {line}\n"), SHAPE)
    assert layout is not None
    assert list(layout.entries) == [ident]


def test_one_id_added_on_both_sides_is_never_kept_twice() -> None:
    noted = edited(C, "id: c", "id: c # note")
    result = merge(doc(A), doc(A, C), doc(A, noted), SHAPE)
    assert result is not None
    assert result.conflicts == ["c"]
    assert merged(doc(A, C), doc(A, C), doc(A, noted)) == doc(A, noted)


def test_one_id_added_on_both_sides_with_different_keys_is_a_conflict() -> None:
    ours = doc(A, "  - id: b\n    owner: alice\n")
    theirs = doc(A, "  - id: b\n    disabled: true\n")
    result = merge(doc(A), ours, theirs, SHAPE)
    assert result is not None
    assert result.conflicts == ["b"]
    assert "<<<<<<< ours\n" in result.text


@pytest.mark.parametrize("indicator", ["|", "|-", ">", ">-"])
def test_block_scalar_id_is_not_handled(indicator: str) -> None:
    base = f"items:\n  - id: {indicator}\n      foo\n    owner: team\n"
    ours = f"items:\n  - id: {indicator}\n      bar\n    owner: team\n"
    theirs = f"items:\n  - id: {indicator}\n      foo\n    owner: solo\n"
    assert parse(base, SHAPE) is None
    assert merge(base, ours, theirs, SHAPE) is None


def test_plain_strings_without_space_after_colon_are_not_entries() -> None:
    base = "items:\n  - id:0\n"
    ours = "items:\n  - id:0\n  - id:1\n"
    theirs = "items:\n  - id:0\n  - id:0x1\n"
    assert parse(base, SHAPE) is None
    assert merge(base, ours, theirs, SHAPE) is None


def test_a_key_that_stands_twice_in_an_entry_is_never_merged_away() -> None:
    # YAML loads a duplicate key without a word; merging key by key would keep only one of the two lines
    base = doc("  - id: a\n    x: 1\n    y: 1\n")
    ours = doc("  - id: a\n    x: 2\n    x: 3\n    y: 1\n")
    theirs = doc("  - id: a\n    x: 1\n    y: 2\n")
    result = merge(base, ours, theirs, SHAPE)
    assert result is not None
    assert result.conflicts == ["a"]
    assert "    x: 2\n    x: 3\n" in result.text


@pytest.mark.parametrize("ident", ["2026-13-45", r'"\q"', "[a"], ids=["no-such-date", "bad-escape", "unclosed"])
def test_an_id_that_yaml_cannot_load_is_another_shape(ident: str) -> None:
    text = doc(f"  - id: {ident}\n")
    assert parse(text, SHAPE) is None
    assert merge(text, text, text, SHAPE) is None


def test_a_failed_git_merge_file_is_an_error_not_a_result() -> None:
    with pytest.raises(OSError, match="binary"):  # git refuses to merge text that holds a zero byte
        _ = merge_text("a\0\n", "b\0\n", "c\0\n")


def test_the_list_and_key_are_configurable() -> None:
    shape = Shape("repos", "url")
    text = "repos:\n  - url: https://x/a.git\n    branch: main\n"
    layout = parse(text, shape)
    assert layout is not None
    assert list(layout.entries) == ["https://x/a.git"]


def test_adjacent_entries_edited_on_each_side_both_survive() -> None:
    base = doc(A, B, C)
    ours, theirs = doc(A_DEV, B, C), doc(A, B_NOTE, C)
    assert merged(base, ours, theirs) == doc(A_DEV, B_NOTE, C)
    assert merge_text(base, ours, theirs)[1] is False  # git's line merge conflicts here


def test_one_side_changed_takes_that_side() -> None:
    base = doc(A, B)
    theirs = doc(A, edited(B, "branch: main", "branch: trunk"))
    assert merged(base, base, theirs) == theirs
    assert merged(base, theirs, base) == theirs


def test_entries_added_on_both_sides_are_kept_ours_first() -> None:
    assert merged(doc(A, C), doc(A, B, C), doc(A, D_OFF, C)) == doc(A, B, D_OFF, C)


def test_theirs_new_entry_lands_after_its_anchor() -> None:
    theirs = doc(D_OFF, A, B, C)
    assert merged(doc(A, B), doc(A, B), theirs) == theirs


def test_deleted_on_one_side_unchanged_on_the_other_is_dropped() -> None:
    changed = edited(C, "main", "dev")
    assert merged(doc(A, B, C), doc(A, C), doc(A, B, changed)) == doc(A, changed)


def test_the_same_key_changed_differently_is_a_conflict_with_markers() -> None:
    base = doc(A, B)
    ours = doc(edited(A, "main", "dev"), B)
    theirs = doc(edited(A, "main", "trunk"), edited(B, "team", "solo"))
    result = merge(base, ours, theirs, SHAPE)
    assert result is not None
    assert result.conflicts == ["a"]
    assert "<<<<<<< ours\n" + edited(A, "main", "dev") + "||||||| base\n" + A in result.text
    assert "=======\n" + edited(A, "main", "trunk") + ">>>>>>> theirs\n" in result.text
    assert edited(B, "team", "solo") in result.text


def test_different_keys_of_one_entry_settle() -> None:
    base = doc(A, B)
    theirs = doc(edited(A, "owner: team", "owner: solo"), B)
    assert merged(base, doc(A_DEV, B), theirs) == doc(edited(A_DEV, "owner: team", "owner: solo"), B)


def test_the_comment_above_an_entry_rewritten_on_both_sides_is_a_conflict() -> None:
    ours = edited(D_OFF, "registered but off.", "off.")
    theirs = edited(D_OFF, "registered but off.", "archived.")
    result = merge(doc(A, D_OFF), doc(A, ours), doc(A, theirs), SHAPE)
    assert result is not None
    assert result.conflicts == ["d"]


def test_entry_keys_keeps_a_key_comment_with_its_key() -> None:
    entry = "  # lead\n  - id: e\n    owner: team\n    # why off\n    disabled: true\n"
    assert entry_keys(entry, SHAPE) == {
        "#lead": "  # lead\n",
        "-": "  - id: e\n",
        "owner": "    owner: team\n",
        "disabled": "    # why off\n    disabled: true\n",
    }


def test_changed_on_one_side_deleted_on_the_other_is_a_conflict() -> None:
    result = merge(doc(A, B), doc(A), doc(A, edited(B, "main", "dev")), SHAPE)
    assert result is not None
    assert result.conflicts == ["b"]


def test_header_edits_merge_as_text() -> None:
    base = doc(A, B)
    ours = base.replace("# Marks: see docs.", "# Marks: see the design.")
    theirs = doc(A, edited(B, "main", "dev"))
    assert merged(base, ours, theirs) == ours.replace(B, edited(B, "main", "dev"))


def test_merge_bytes_gives_clean_results_only() -> None:
    base, ours = doc(A, B).encode(), doc(edited(A, "main", "dev"), B).encode()
    assert merge_bytes(base, ours, doc(A, edited(B, "main", "dev")).encode(), SHAPE) is not None
    assert merge_bytes(base, ours, doc(edited(A, "main", "trunk"), B).encode(), SHAPE) is None


def test_merge_bytes_returns_none_on_bytes_that_are_not_utf8() -> None:
    text = doc(A).encode()
    assert merge_bytes(b"\xff", text, text, SHAPE) is None
    assert merge_bytes(text, b"\xff", text, SHAPE) is None


@pytest.mark.parametrize("entry", ["  - id: a\n    tags: [unclosed\n", "  - id: a\n    date: 2026-02-30\n"])
def test_an_entry_that_does_not_load_is_not_merged(entry: str) -> None:
    assert parse(doc(entry), SHAPE) is not None
    assert merge(doc(A), doc(entry), doc(A), SHAPE) is None
    assert merge(doc(A), doc(A), doc(entry), SHAPE) is None


def test_a_merged_text_that_does_not_load_falls_back_to_plain_git(tmp_path: Path) -> None:
    sides = ("items:\n", "items:\n  - id: a\n", "items:\n    - id: b\n")
    assert merge(*sides, SHAPE) is None
    base, ours, theirs = (tmp_path / name for name in ("o", "a", "b"))
    for file, text in zip((base, ours, theirs), sides, strict=True):
        _ = file.write_text(text)
    assert "plain merge" in run_driver(base, ours, theirs, SHAPE)[1]


def test_driver_falls_back_to_a_plain_merge_for_other_shapes(tmp_path: Path) -> None:
    files = {name: tmp_path / name for name in ("o", "a", "b")}
    _ = files["o"].write_text("x:\n  - 1\n")
    _ = files["a"].write_text("x:\n  - 1\n  - 2\n")
    _ = files["b"].write_text("x:\n  - 0\n  - 1\n")
    code, line = run_driver(files["o"], files["a"], files["b"], SHAPE)
    assert code == 0, line
    assert "plain merge" in line
    assert files["a"].read_text() == "x:\n  - 0\n  - 1\n  - 2\n"


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    # Drop GIT_* so a run inside a git hook does not act on the surrounding repo.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env |= {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull}
    env |= {"GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False, env=env)


def commit(repo: Path, text: str) -> None:
    _ = (repo / "items.yaml").write_text(text)
    _ = git(repo, "add", "-A")
    assert git(repo, "commit", "-q", "-m", "edit").returncode == 0


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "r"
    root.mkdir()
    _ = git(root, "init", "-q", "-b", "main")
    command = f"{shlex.quote(sys.executable)} -c 'from entrymerge.cli import app; app()'"
    _ = git(root, "config", "merge.entries.driver", f"{command} driver %O %A %B %P --marker-size %L")
    _ = (root / ".gitattributes").write_text("items.yaml merge=entries\n")
    commit(root, doc(A, B, C))
    return root


def branches(repo: Path, feat: str, main: str) -> None:
    _ = git(repo, "checkout", "-q", "-b", "feat")
    commit(repo, feat)
    _ = git(repo, "checkout", "-q", "main")
    commit(repo, main)


@pytest.mark.skipif(os.name != "posix", reason="the driver line is a POSIX shell command")
def test_git_merges_adjacent_entry_edits(repo: Path) -> None:
    branches(repo, doc(A, B_NOTE, C), doc(A_DEV, B, C))
    done = git(repo, "merge", "--no-edit", "-q", "feat")
    assert done.returncode == 0, done.stdout + done.stderr
    assert (repo / "items.yaml").read_text() == doc(A_DEV, B_NOTE, C)


@pytest.mark.skipif(os.name != "posix", reason="the driver line is a POSIX shell command")
def test_git_leaves_a_real_conflict_unmerged(repo: Path) -> None:
    branches(repo, doc(edited(A, "main", "trunk"), B, C), doc(edited(A, "main", "dev"), B, C))
    assert git(repo, "merge", "--no-edit", "-q", "feat").returncode != 0
    assert git(repo, "diff", "--name-only", "--diff-filter=U").stdout.split() == ["items.yaml"]
    assert "<<<<<<< ours\n" in (repo / "items.yaml").read_text()
