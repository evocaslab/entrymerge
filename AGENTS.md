# Instructions for AI agents

Keep this project simple, readable and easy to extend. Prefer the smallest change that solves the task. This file holds
what is specific to entrymerge (library); HQ's `practices/` hold the general rules and this file wins where they differ.

- Never edit on `main`: work in a branch inside a worktree.
- `just q-check` (the hooks over every file) must pass before committing. Fix, don't silence: no `--no-verify`, no bare
  `# noqa` or skipped test.
- Never commit a secret. Keep `needs.yaml` current: a new tool or service is added in the commit that introduces it.
- Change repo files with the Edit and Write tools, never `cat >`, `sed -i` or a heredoc through Bash.
- Development flow: this repo follows HQ practices/dev-flow.md (section below).
- Test-first for behaviour changes: a merge rule gets its case in `tests/` before the code.
- The command stays a small Python program, not Rust: it is a few hundred lines that git starts a few times a merge.
- A change of merge behaviour bumps the version in `pyproject.toml` and `src/entrymerge/__init__.py` and gets a
  `CHANGELOG.md` line: consumers pin a commit.

## Tasks live in HQ

This repo keeps no `docs/backlog/B-*.md` files: its tasks live in HQ's backlog (`backlog_repo.source = hub`,
exported at `22423476c8e5c214a1feea8552c90e51ed46ccc4`). Pick, claim, note, file and close them with the `hq` MCP (`backlog_next`,
`backlog_file`, `backlog_done`) or `hq backlog`; the `no-backlog-files` hook refuses an item file. The old
text of an item: `git show 22423476c8e5c214a1feea8552c90e51ed46ccc4:docs/backlog/<id>.md`. Practice: `tasks-in-hq` in HQ's
`practices/` (no link: HQ is private and this file may be public).

## Development flow

- T0 commit: `git commit`, with the hooks of `.pre-commit-config.yaml`. T2 landing: `just q-check` on the branch merged with `origin/main`.
- A refusal is fixed at its cause, never with `--no-verify` or `SKIP=`.
- WIP is committed (T0) and pushed. An unlanded or WIP branch merges `origin/main` first, then continues, and lands
  only by the dev flow.
