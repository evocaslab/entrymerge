# Why entrymerge

Branches written in parallel keep colliding on two kinds of files: lists where every branch adds or edits one entry,
and files that a script rebuilds. Neither conflict needs judgment.

## When not to use it

- Your conflicts are in source code. Use a syntax-aware driver.
- Your file is not one YAML list whose entries start with a key such as `id`. Anything else falls back to git's merge.
- You want the driver itself to run the generator. `entrymerge` keeps generated text out of the conflict; you rebuild
  the file after the merge.

## Compared with

Checked on 2026-12-31.

| Alternative | Best at | Pick it instead when |
| --- | --- | --- |
| [Mergiraf](https://codeberg.org/mergiraf/mergiraf) | Source code and data files in many languages. It matches YAML and JSON keys in any order | The conflict is in code, or in a map and not in a list. Its [YAML profile](https://codeberg.org/mergiraf/mergiraf/src/branch/main/src/supported_langs.rs) reorders mappings only, so list entries are not matched by `id` |
| [Weave](https://github.com/Ataraxy-Labs/weave) | Functions, classes and keys as units, with a preview of the merge | You want one driver for code and keys. We found no option in its README to match list entries by a key |
| [merge-drivers-cli](https://github.com/charpeni/merge-drivers-cli) | Installing merge drivers for a team from one config file | You need a way to set drivers up, not the drivers. It can be used together with `entrymerge` |
| git's [`union`](https://git-scm.com/docs/gitattributes) driver | Nothing to install | The file is a plain list of lines. In a structured file a changed value appears twice |

Two ways need no other tool. A script that loads and rewrites the YAML takes any shape, when comments and layout do not
matter; they often hold the reason for a setting. `merge=ours` is enough for a file with no line written by hand.

Use them together: Mergiraf for code, `entrymerge` for the list files, each set by its own line in `.gitattributes`.

## What stays out

It does one job per driver, reads three files and writes one, and reports by exit code and `--json`. Code merging,
driver installation and running generators belong to the tools above.

## Sources

Searched for: git merge driver yaml list by id; git merge driver json array key; semantic merge driver tree-sitter;
merge driver regenerate generated files; lock file merge driver. The project pages in the table were read; other tools
may exist.
