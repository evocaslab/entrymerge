# entrymerge

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/generated/banner-dark.svg">
  <img alt="entrymerge" src="brand/generated/banner.svg" width="403">
</picture>

Git merge drivers for teams and agents that land many branches: they merge YAML lists entry by entry and keep
generated files out of conflicts.

Status: beta

## In plain words

`entrymerge` tells git how to merge two kinds of files that it otherwise gets wrong.

Think of a shared address book. Two people update two different contacts that happen to sit next to each other on the
page. A clerk who compares pages line by line sees two edits in the same spot and asks you to sort it out. A clerk who
compares contact by contact just takes both changes.

Example: one branch sets `branch: dev` on entry `a`, another adds a comment above entry `b` right below it. Git reports
a conflict; `entrymerge` keeps both changes.

Where the analogy breaks:

- It reads lines, not parsed YAML, so it handles one shape of file (below). Anything else is merged by git as usual.
- A real disagreement (the same key set to two values) is still a conflict, with markers.

## Install

```bash
uv tool install git+https://github.com/evocaslab/entrymerge
```

## Quick start

In a clone:

```bash
git config merge.entries.driver "entrymerge driver --list items --key id %O %A %B %P --marker-size %L"
git config merge.generated.driver "entrymerge generated %O %A %B %P --marker-size %L"
```

In `.gitattributes`:

```text
data/items.yaml merge=entries
docs/index.json merge=generated
```

Git config is per clone: put the two `git config` lines in your setup recipe.

## The two drivers

**`entrymerge driver`** merges a file with a header, one top-level list (`--list`, default `items`) and entries whose
first key is `--key` (default `id`). Entries are matched by that key's value, however it is quoted or escaped. Comments above an entry stay with it. Edits to
different entries, or to different keys of one entry, merge. Line ends (LF or CRLF) are never mixed. A file of another shape falls back to git's line merge.

**`entrymerge generated`** is for files a later step rebuilds. Without options it keeps our version. With
`--region 'START..END'` only the lines between a line holding `START` and the next one holding `END` are treated as
generated; the text around them merges as usual:

```bash
git config merge.index.driver "entrymerge generated --region 'index:start..index:end' %O %A %B %P"
```

Regions are matched by their `START` line, so a region that only the other side has comes with its own text. A region
without its `END` line, on any side, makes the whole file merge as git would, so no text is dropped; so do two regions
with the same `START` line when both sides added or removed regions.

Regenerate after the merge; this tool does not do it.

Exit codes: 0 merged, 1 conflict, 129 an error or wrong usage (git stops the merge, the file is as it was). `--json` prints one object with `schema_version`, `path`, `exit` and
`result`.

## Use with AI agents

[`skills/entrymerge/SKILL.md`](skills/entrymerge/SKILL.md) is the
agent skill; `evocaslab-entrymerge agent-help` prints the setup. `evocaslab-entrymerge` and `entrymerge` are the same
command.

## Docs map

- [ARCHITECTURE.md](ARCHITECTURE.md): the parts and the flow
- [WHY.md](WHY.md): why not the other ways
- [User stories](docs/user-stories.md)
- [Brand book](docs/brand.md): name, voice and logo
- [CHANGELOG.md](CHANGELOG.md),
  [SECURITY.md](SECURITY.md),
  [CONTRIBUTING.md](CONTRIBUTING.md),
  [AGENTS.md](AGENTS.md)

## How this is built

Most of this code and documentation is written by AI coding agents (Claude Code and others) under the maintainer's
direction. Changes pass the repository's automated checks before they land: tests, lints and a type check. Not every
line is reviewed by a person. The working rules are in
[AGENTS.md](AGENTS.md).

## License

`MIT OR Apache-2.0`, see [LICENSE](LICENSE).

## Needs

What it takes to run and work on this repo: [docs/needs.md](docs/needs.md), generated from `needs.yaml`.
