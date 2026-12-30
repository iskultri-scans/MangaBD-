"""MangaBD pure-stdlib helpers (dataset collection)."""

from .dataset import (
    append_dataset_jsonl,
    build_dataset_records,
    format_batch_summary,
    strip_som_metadata_tags,
)

__all__ = [
    "append_dataset_jsonl",
    "build_dataset_records",
    "format_batch_summary",
    "strip_som_metadata_tags",
]
