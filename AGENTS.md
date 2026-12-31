# Instructions for AI agents

Keep this project simple, readable and easy to extend. Prefer the smallest change that solves the task. This file holds
what is specific to entrymerge (library); HQ's `practices/` hold the general rules and this file wins where they differ.

- Never edit on `main`: work in a branch inside a worktree.
- `just q-check` (the hooks over every file) must pass before committing. Fix, don't silence: no `--no-verify`, no bare
  `# noqa` or skipped test.
- Never commit a secret. Keep `needs.yaml` current: a new tool or service is added in the commit that introduces it.
- Change repo files with the Edit and Write tools, never `cat >`, `sed -i` or a heredoc through Bash.
- Development flow: this repo follows HQ practices/dev-flow.md.
- Test-first for behaviour changes: a merge rule gets its case in `tests/` before the code.
- The command stays a small Python program, not Rust: it is a few hundred lines that git starts a few times a merge.
- A change of merge behaviour bumps the version in `pyproject.toml` and `src/entrymerge/__init__.py` and gets a
  `CHANGELOG.md` line: consumers pin a commit.
