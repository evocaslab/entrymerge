"""Nothing is kept twice, moved or mixed up when the sides write one thing in two ways."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from entrymerge import Shape, run_driver, run_generated

SHAPE = Shape()
REGION = [("index:start", "index:end")]
A = "<!-- index:start a -->\n"
B = "<!-- index:start b -->\n"
END = "<!-- index:end -->\n"


def files(tmp_path: Path, *texts: str | bytes) -> list[Path]:
    paths = [tmp_path / name for name in ("base", "ours", "theirs")]
    for path, text in zip(paths, texts, strict=True):
        _ = path.write_bytes(text.encode() if isinstance(text, str) else text)
    return paths


def drive(tmp_path: Path, *texts: str | bytes) -> tuple[int, str]:
    base, ours, theirs = files(tmp_path, *texts)
    return run_driver(base, ours, theirs, SHAPE)[0], ours.read_bytes().decode()


def generate(tmp_path: Path, *texts: str | bytes) -> tuple[int, bytes]:
    base, ours, theirs = files(tmp_path, *texts)
    return run_generated(base, ours, theirs, REGION)[0], ours.read_bytes()


def region(start: str, body: str) -> str:
    return f"text above\nmore\n{start}{body}{END}text below\nmore\n"


def test_a_region_theirs_adds_above_keeps_its_own_text(tmp_path: Path) -> None:
    old = region(A, "a\n")
    code, text = generate(tmp_path, old, old, region(B, "b\n") + old)
    assert (code, text.decode()) == (0, region(B, "b\n") + old)


def test_a_region_theirs_removes_takes_its_text_along(tmp_path: Path) -> None:
    a, b = region(A, "a\n"), region(B, "b\n")
    code, text = generate(tmp_path, a + b, a + b.replace("b\n" + END, "new b\n" + END), b)
    assert (code, text.decode()) == (0, region(B, "new b\n"))


def test_regions_with_one_marker_text_are_not_guessed(tmp_path: Path) -> None:
    a, b, c = (region(A, body) for body in ("1\n", "2\n", "3\n"))
    code, text = generate(tmp_path, a + b, a + b, c + a + b)
    assert (code, text.decode()) == (0, c + a + b)
    code, text = generate(tmp_path, a + b, "ours\n" + a + b, c + a + b)
    assert (code, text.decode()) == (0, "ours\n" + c + a + b)


@pytest.mark.parametrize(
    ("ours", "theirs"),
    [
        ('"caf\\u00e9"', "café"),
        ("1", "0x1"),
        ("!!str z", "z"),
        ("'it''s'", '"it\'s"'),
        ("yes", "true"),
        ("'a b'", "a b"),
    ],
)
def test_one_id_spelled_two_ways_is_never_kept_twice(tmp_path: Path, ours: str, theirs: str) -> None:
    base = "items:\n  - id: a\n    x: 1\n"
    code, text = drive(tmp_path, base, f"{base}  - id: {ours}\n    x: 1\n", f"{base}  - id: {theirs}\n    x: 2\n")
    assert code == 1, text


def test_an_id_that_is_not_one_value_is_left_to_git(tmp_path: Path) -> None:
    base = "items:\n  - id: a\n"
    code, _ = drive(tmp_path, base, f"{base}  - id: [b]\n", f"{base}  - id: [ b ]\n")
    assert code == 1


@pytest.mark.parametrize("more", ["", "    # about c\n"])
def test_a_trailing_comment_both_sides_append_after_stays_once(tmp_path: Path, more: str) -> None:
    base = "items:\n  - id: a\n  # new ones below\n"
    code, text = drive(tmp_path, base, f"{base}  - id: b\n", f"{base}{more.replace('    ', '  ')}  - id: c\n")
    assert code == 0
    assert text == f"{base}  - id: b\n{more.replace('    ', '  ')}  - id: c\n"


def test_a_comment_both_sides_copy_stays_on_each_entry(tmp_path: Path) -> None:
    base = "items:\n  # checked\n  - id: a\n"
    code, text = drive(tmp_path, base, f"{base}  # checked\n  - id: b\n", f"{base}  # checked\n  - id: c\n")
    assert code == 0
    assert text.count("# checked") == 3


LIST = "items:\n  - id: a\n    x: 1\n  - id: b\n    x: 1\n"


def crlf(text: str) -> str:
    return text.replace("\n", "\r\n")


def test_line_ends_are_never_mixed(tmp_path: Path) -> None:
    ours, theirs = LIST.replace("a\n    x: 1", "a\n    x: 2"), LIST.replace("b\n    x: 1", "b\n    x: 2")
    both = LIST.replace("x: 1", "x: 2")
    assert drive(tmp_path, LIST, ours, crlf(theirs)) == (0, crlf(both))  # theirs changed the line ends
    assert drive(tmp_path, LIST, crlf(ours), theirs) == (0, crlf(both))
    assert drive(tmp_path, crlf(LIST), crlf(ours), crlf(theirs)) == (0, crlf(both))


def test_the_markers_of_a_conflict_have_the_file_s_line_ends(tmp_path: Path) -> None:
    ours, theirs = (crlf(LIST.replace("x: 1", f"x: {n}")) for n in (2, 3))
    code, text = drive(tmp_path, crlf(LIST), ours, theirs)
    assert code == 1
    assert "\n" not in text.replace("\r\n", "")


def test_a_generated_region_does_not_mix_line_ends(tmp_path: Path) -> None:
    old = region(A, "a\n")
    code, text = generate(tmp_path, old, old, crlf(old + "theirs\n"))
    assert (code, text.decode()) == (0, crlf(old + "theirs\n"))


def test_a_file_that_is_not_utf_8_is_merged_as_git_would(tmp_path: Path) -> None:
    old = region(A, "a\n").encode()
    code, text = generate(tmp_path, old, old, old + b"caf\xe9\n")
    assert (code, text) == (0, old + b"caf\xe9\n")


def test_the_result_never_holds_an_id_twice(tmp_path: Path) -> None:
    # an id that goes on in the next line is not the text of its first line
    base = "items:\n  - id: a\n"
    code, text = drive(tmp_path, base, f"{base}  - id: b\n      c\n", f"{base}  - id: b c\n")
    loaded: dict[str, list[dict[str, str]]] = yaml.safe_load(text) if code == 0 else {"items": []}
    ids = [entry["id"] for entry in loaded["items"]]
    assert len(ids) == len(set(ids))
