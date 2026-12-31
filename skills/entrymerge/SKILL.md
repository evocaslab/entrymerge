---
name: entrymerge
description: Set up git merge drivers that merge YAML lists entry by entry and keep generated files out of conflicts. Use when parallel branches keep conflicting on a registry-like list or on a generated file.
---

# entrymerge

Git calls the drivers during a merge or rebase; you only set them up, once per clone.

1. Check the file's shape: a header, one top-level list, every entry a map whose first key names it.
2. Run `evocaslab-entrymerge agent-help` for the exact `git config` and `.gitattributes` lines.
3. A generated file (or region) is rebuilt after the merge by the repo's own command; the driver does not rebuild it.

Exit codes: 0 merged, 1 conflict markers left (resolve them by hand), 129 an error or wrong usage (git stops the
merge). `--json` prints an object with `schema_version`.
