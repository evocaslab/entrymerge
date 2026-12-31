---
id: 0001-line-blocks-not-yaml-round-trip
status: accepted
date: 2026-12-22
---

# Merge line blocks, not a parsed document

## Context

The comments above an entry often hold the reason for a setting. Loading a YAML file and writing it back moves or drops
comments and reformats lines that nobody changed.

## Considered options

| Option | Good | Bad |
| --- | --- | --- |
| Load the YAML, merge the data, write it back | any shape of file | loses or moves comments, reformats lines |
| Cut the text into line blocks per entry and merge the blocks | every unchanged byte stays | one file shape only |

## Decision

An entry is a block of lines. Blocks are matched by key and copied byte for byte; YAML is parsed only to check that the
result loads.

## Consequences

Only one file shape is handled. Every other file is merged by `git merge-file`, so the driver never does worse than
git.
