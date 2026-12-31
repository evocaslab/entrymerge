# Architecture

One command that git starts during a merge. It reads three files (base, ours, theirs), writes the result into ours and
exits 0 (merged), 1 (conflict) or 129 (an error or wrong usage, so git stops the merge). It keeps no state and uses no
network.

```mermaid
flowchart LR
    git[git merge or rebase] -->|base, ours, theirs| cli[entrymerge]
    cli --> entries[entries.py: match entries by key]
    cli --> generated[generated.py: keep generated parts]
    entries -->|other shape or header text| mf[git merge-file]
    generated -->|text around regions| mf
    cli -->|result and exit code| git
```

The library (`entrymerge.merge`, `entrymerge.merge_bytes`) is the same code for tools that resolve conflicts without
git calling a driver.
