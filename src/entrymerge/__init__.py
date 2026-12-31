"""Git merge drivers: entry-wise merge of YAML lists, and generated files that never conflict."""

from entrymerge.entries import (
    Layout,
    Merged,
    Shape,
    entry_keys,
    merge,
    merge_bytes,
    merge_text,
    parse,
    run_driver,
)
from entrymerge.generated import run_generated

__version__ = "0.2.0"

__all__ = [
    "Layout",
    "Merged",
    "Shape",
    "__version__",
    "entry_keys",
    "merge",
    "merge_bytes",
    "merge_text",
    "parse",
    "run_driver",
    "run_generated",
]
