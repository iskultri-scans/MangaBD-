"""MangaBD pure-stdlib helpers (text, dataset, atomic ZIP publishing)."""

from .cache import (
    compute_page_render_hash,
    format_cache_summary,
    load_render_cache,
    plan_pages_to_render,
    save_render_cache,
)
from .dataset import (
    append_dataset_jsonl,
    build_dataset_records,
    format_batch_summary,
    strip_som_metadata_tags,
)
from .qa_gate import audit_rows, check_region, format_qa_summary
from .text import is_bengali_text, normalize_pair_key, validate_bengali_line
from .typeset import (
    compute_safe_inset,
    find_best_contour_wrap,
    row_widths_from_binary_mask,
    score_layout,
    slice_width_ratios,
    wrap_text_to_profile,
)
from .zipio import atomic_replace_zip, atomic_tmp_for, verify_zip_crc

__all__ = [
    "append_dataset_jsonl",
    "audit_rows",
    "atomic_replace_zip",
    "atomic_tmp_for",
    "build_dataset_records",
    "check_region",
    "compute_page_render_hash",
    "compute_safe_inset",
    "find_best_contour_wrap",
    "format_batch_summary",
    "format_cache_summary",
    "format_qa_summary",
    "is_bengali_text",
    "load_render_cache",
    "normalize_pair_key",
    "plan_pages_to_render",
    "row_widths_from_binary_mask",
    "save_render_cache",
    "score_layout",
    "slice_width_ratios",
    "strip_som_metadata_tags",
    "validate_bengali_line",
    "verify_zip_crc",
    "wrap_text_to_profile",
]
