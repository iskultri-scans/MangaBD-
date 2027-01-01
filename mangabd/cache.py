"""Smart 1-page render cache (pure stdlib).

Deterministic per-page render hashes over the exact inputs that affect
pixels (region bbox, translated text, style tag, ink color, bubble
shape, plus render options). The computed ``font_size`` is deliberately
excluded: render_page writes it back into the rows after rendering, so
including it would change the hash on every run. Unchanged pages can then be
skipped on re-render; editing one bubble invalidates only its page.
Cache persistence is atomic (temp file + ``os.replace``) and lenient:
missing/corrupt cache files degrade to an empty dict, never an error.
"""
import hashlib
import json
import os
import tempfile
from pathlib import Path

from .text import strip_som_metadata_tags


def _norm_text(value):
    return " ".join(strip_som_metadata_tags(str(value or "")).split())


def _norm_bbox(row):
    bbox = row.get("bbox")
    if isinstance(bbox, (list, tuple)) and len(bbox) == 4:
        try:
            return [int(float(v)) for v in bbox]
        except Exception:
            return []
    try:
        x = float(row.get("x") or 0)
        y = float(row.get("y") or 0)
        w = float(row.get("width") or 0)
        h = float(row.get("height") or 0)
    except Exception:
        return []
    if w or h:
        return [int(x), int(y), int(x + w), int(y + h)]
    return []


def _norm_ink(value):
    if value is None or value == "":
        return ""
    if isinstance(value, (list, tuple)):
        try:
            return [int(float(v)) for v in value]
        except Exception:
            return [str(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _norm_ink(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    return str(value).strip().lower()


def _canonical_row(row):
    if not isinstance(row, dict):
        row = {}
    return {
        "bbox": _norm_bbox(row),
        "translated_text": _norm_text(row.get("translated_text") or row.get("bengali") or ""),
        "style_tag": str(row.get("style_tag") or "").strip().lower(),
        # NOTE: font_size is deliberately EXCLUDED — render_page writes the
        # computed font_size back into translation_df after rendering, so
        # including it would change the hash on every run and defeat the
        # cache. It is an output, not a render input.
        "ink_color": _norm_ink(row.get("ink_color") or row.get("text_color") or ""),
        "shape": str(row.get("shape") or "").strip().lower(),
    }


def compute_page_render_hash(page_rows, render_opts=None):
    """Deterministic SHA-256 (first 16 hex chars) over a page's render inputs.

    Rows are canonicalized (bbox/coords, stripped+collapsed translated
    text, style tag, font size, ink color, shape) and sorted, and
    ``render_opts`` is serialized with sorted keys — so identical
    inputs always hash identically regardless of row/option ordering,
    and editing a single character changes exactly that page's hash.
    """
    canon_rows = sorted(
        (_canonical_row(r) for r in (page_rows or [])),
        key=lambda r: json.dumps(r, ensure_ascii=False, sort_keys=True),
    )
    payload = {"rows": canon_rows, "opts": render_opts or {}}
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def load_render_cache(cache_path):
    """Load the JSON render cache; missing/corrupt/non-dict → ``{}``."""
    try:
        path = Path(cache_path)
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_render_cache(cache_path, cache_dict):
    """Atomically write ``cache_dict`` as JSON (temp file + os.replace)."""
    path = Path(cache_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", suffix=".json.tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(dict(cache_dict or {}), fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(str(tmp), str(path))
    except Exception:
        try:
            tmp.unlink()
        except Exception:
            pass
        raise
    return path


def _iter_pages(pages_with_rows):
    if isinstance(pages_with_rows, dict):
        return list(pages_with_rows.items())
    out = []
    for item in pages_with_rows or []:
        if isinstance(item, dict):
            page = item.get("page_id") or item.get("page") or ""
            out.append((str(page), item.get("rows") or []))
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            out.append((str(item[0]), item[1]))
    return out


def plan_pages_to_render(pages_with_rows, cache_dict, render_opts=None, force=False):
    """Split pages into ``(dirty_pages, skipped_pages, new_hashes)``.

    A page is dirty when ``force`` is set, when it is missing from the
    cache, or when its current render hash differs from the cached
    one; otherwise it is skipped. ``new_hashes`` maps every page to
    its current hash (ready to persist via :func:`save_render_cache`).
    """
    cache = cache_dict if isinstance(cache_dict, dict) else {}
    dirty, skipped, new_hashes = [], [], {}
    for page, rows in _iter_pages(pages_with_rows):
        digest = compute_page_render_hash(rows, render_opts=render_opts)
        new_hashes[page] = digest
        if force or cache.get(page) != digest:
            dirty.append(page)
        else:
            skipped.append(page)
    return dirty, skipped, new_hashes


def format_cache_summary(rendered_count, skipped_count):
    """Crisp one-line cache status, e.g.
    ``Smart Cache: 1 rendered, 19 skipped (unchanged)``."""
    return (f"Smart Cache: {max(0, int(rendered_count or 0))} rendered, "
            f"{max(0, int(skipped_count or 0))} skipped (unchanged)")
