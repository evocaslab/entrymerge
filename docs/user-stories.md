# User stories: entrymerge

Reviewed against the code on 2026-12-22.

One entry per goal a user reaches with `entrymerge`, the Given/When/Then lines that confirm it, and the test that
proves each. Status: `built` (every line names a test that exists).

## Index

| Id | Goal | Actor | Status |
| --- | --- | --- | --- |
| US-1 | land two branches that edit different entries of a list | developer | built |
| US-2 | keep generated content out of merge conflicts | developer | built |

## US-1: land two branches that edit different entries of a list

```yaml
schema: 1
id: US-1
actor: developer
goal: land two branches that edit different entries of a list
why: so that a conflict without judgment does not stop a landing
status: built
accept:
  - gwt: Given two sides that edit neighbouring entries, when merged, then both edits are kept.
    test: test_adjacent_entries_edited_on_each_side_both_survive
  - gwt: Given both sides set one key to different values, when merged, then it is a conflict with markers.
    test: test_the_same_key_changed_differently_is_a_conflict_with_markers
proof:
  cmd: uv run --locked pytest
```

## US-2: keep generated content out of merge conflicts

```yaml
schema: 1
id: US-2
actor: developer
goal: keep generated content out of merge conflicts
why: so that a file a script rebuilds is never resolved by hand
status: built
accept:
  - gwt: Given a generated region both sides changed, when merged, then the text around it merges and ours stays.
    test: test_text_merges_and_the_region_keeps_ours
  - gwt: Given both sides changed the text around the region, when merged, then it stays a conflict.
    test: test_a_conflict_outside_the_region_stays_a_conflict
proof:
  cmd: uv run --locked pytest
```
