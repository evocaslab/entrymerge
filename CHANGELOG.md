# Changelog

## 0.2.0

- Fixed (stricter): `generated --region`: a region without its `END` line, or with another `START` before it, is
  no longer taken as generated up to the end of the file. The file is merged as git would, so a conflict can appear.
- Fixed: `generated --region`: an `END` text that contains the `START` text no longer moves generated lines.
- Fixed (stricter): `driver`: a comment after the id (`- id: x # note`) is not part of the id, so one id is never kept
  twice. Adding it with different text on both sides is a conflict.
- Fixed: `generated --region`: regions are matched by their `START` line, so a region that the other side adds or removes
  no longer moves generated lines into another region.
- Fixed (stricter): `driver`: ids are compared by value, so one id spelled two ways (quotes, escapes, `0x1`, `yes`) is
  never kept twice. An id that is a list or map leaves the file to git.
- Fixed: `driver`: a comment that both sides append entries after stays once.
- Fixed: both drivers: line ends are no longer mixed when the sides differ in LF and CRLF; the side that changed them
  wins. Conflict markers have the file's line ends.
- Fixed (stricter): an error or a wrong option exits with 129, so git stops the merge and does not take it for a conflict.
  The result replaces the file as a whole; when a write fails, the file is as it was.
- Fixed: `generated --region`: a `START` and its `END` on one line are text and merge as text.
- Fixed: `generated --region`: a file that is not UTF-8 is merged as git would, not an error.

## 0.1.0

- `driver`: merge a YAML list entry by entry, matched by a key.
- `generated`: keep generated files and generated regions out of conflicts.
