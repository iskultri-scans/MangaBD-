"""MangaBD pure-stdlib helpers (text, dataset, atomic ZIP publishing)."""

from .dataset import (
    append_dataset_jsonl,
    build_dataset_records,
    format_batch_summary,
    strip_som_metadata_tags,
)
from .text import is_bengali_text, normalize_pair_key, validate_bengali_line
from .zipio import atomic_replace_zip, atomic_tmp_for, verify_zip_crc

__all__ = [
    "append_dataset_jsonl",
    "atomic_replace_zip",
    "atomic_tmp_for",
    "build_dataset_records",
    "format_batch_summary",
    "is_bengali_text",
    "normalize_pair_key",
    "strip_som_metadata_tags",
    "validate_bengali_line",
    "verify_zip_crc",
]
