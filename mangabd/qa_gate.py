"""Automatic pre-export quality gate (pure stdlib).

Audits translation rows before export/publishing and reports structured
issues per region: untranslated English left in the Bengali field,
empty bubbles, leaked SoM metadata tags, repetition collapse,
consecutive duplicate dialogue, and bbox/font overflow risk.
Reuses ``mangabd.text`` helpers — no duplicated text logic.
"""
import math

from .text import is_bengali_text, normalize_pair_key, strip_som_metadata_tags

_SFX_MARKERS = {"[SFX]", "sfx"}


def _issue(code, severity, page, region, detail):
    return {"code": code, "severity": severity, "page": page,
            "region": region, "detail": detail}


def _texts(row):
    source = str(row.get("original_text") or row.get("source") or "")
    bengali = str(row.get("translated_text") or row.get("bengali") or "")
    return source, bengali


def _page_region(row):
    page = str(row.get("page_id") or row.get("page") or "")
    region = row.get("id", row.get("region_id", ""))
    return page, region


def _has_repeated_tokens(bengali):
    tokens = [t.strip(".,!?;:।…\"'()[]{}").lower() for t in str(bengali or "").split()]
    run = 1
    for i in range(1, len(tokens)):
        if tokens[i] and tokens[i] == tokens[i - 1]:
            run += 1
            if run >= 3:
                return tokens[i]
        else:
            run = 1
    return None


def _overflow_risk(row, bengali):
    """Heuristic crowding check when bbox dims + font_size are present."""
    try:
        bbox = row.get("bbox") or None
        w = h = 0.0
        if isinstance(bbox, (list, tuple)) and len(bbox) == 4:
            w = abs(float(bbox[2]) - float(bbox[0]))
            h = abs(float(bbox[3]) - float(bbox[1]))
        else:
            w = float(row.get("width") or 0)
            h = float(row.get("height") or 0)
        font_size = float(row.get("font_size") or row.get("fontSize") or 0)
        if w <= 0 or h <= 0 or font_size <= 0:
            return None
        if font_size > min(w, h) * 0.9:
            return f"font_size {font_size:g}px nearly fills the {w:g}x{h:g} bubble"
        cap_per_line = max(1.0, w / (font_size * 0.55))
        est_lines = max(1, math.ceil(len(bengali) / cap_per_line))
        est_height = est_lines * font_size * 1.25
        if est_height > h * 1.15:
            return (f"estimated {est_lines} line(s) need ~{est_height:.0f}px "
                    f"but bubble height is {h:g}px")
    except Exception:
        return None
    return None


def check_region(row):
    """Audit one translation row; returns a list of issue dicts
    ``{"code", "severity", "page", "region", "detail"}`` (empty = clean)."""
    if not isinstance(row, dict):
        return []
    page, region = _page_region(row)
    source_raw, bengali_raw = _texts(row)
    source = strip_som_metadata_tags(source_raw).strip()
    bengali = strip_som_metadata_tags(bengali_raw).strip()
    style = str(row.get("style_tag") or row.get("region_type") or
                row.get("container_type") or "").strip().lower()
    issues = []

    if strip_som_metadata_tags(bengali_raw) != bengali_raw.strip():
        issues.append(_issue("leaked_som_tag", "warning", page, region,
                             "leaked SoM metadata tag in translation"))

    is_sfx = style in _SFX_MARKERS or source.upper() in _SFX_MARKERS or \
        str(row.get("region_type") or "").strip().lower() == "sfx"
    if source and not is_sfx and source not in _SFX_MARKERS and not bengali:
        issues.append(_issue("empty_bubble", "error", page, region,
                             "source present but Bengali translation is empty"))

    if source and bengali and not is_bengali_text(bengali) and any(
            ("a" <= ch.lower() <= "z") for ch in bengali):
        issues.append(_issue("untranslated_english", "error", page, region,
                             "translation has Latin text and no Bengali characters"))

    if bengali:
        repeated = _has_repeated_tokens(bengali)
        if repeated:
            issues.append(_issue("repetition_collapse", "error", page, region,
                                 f"token '{repeated}' repeated 3+ times consecutively"))
        elif len(source) >= 20 and (len(bengali) > 3.0 * len(source)
                                    or len(bengali) < 0.25 * len(source)):
            issues.append(_issue(
                "repetition_collapse", "error", page, region,
                f"extreme length mismatch: {len(bengali)} chars vs source {len(source)} chars"))

    risk = _overflow_risk(row, bengali)
    if risk:
        issues.append(_issue("overflow_risk", "warning", page, region, risk))

    return issues


def audit_rows(rows):
    """Run :func:`check_region` over all rows plus consecutive-duplicate
    detection per page. Returns ``{"total_regions", "clean_regions",
    "issues", "by_code", "by_page", "pass_rate"}``.
    """
    rows = list(rows or [])
    issues = []
    dirty_rows = set()
    last_by_page = {}  # page -> (normalized_bengali, region)
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        row_issues = check_region(row)
        _src, bengali = normalize_pair_key(
            row.get("original_text") or row.get("source") or "",
            row.get("translated_text") or row.get("bengali") or "")
        page, region = _page_region(row)
        prev = last_by_page.get(page)
        if prev is not None and bengali and bengali == prev[0] and len(bengali) >= 10:
            row_issues.append(_issue(
                "duplicate_consecutive", "error", page, region,
                f"identical dialogue to previous region #{prev[1]} on this page"))
        last_by_page[page] = (bengali, region)
        if row_issues:
            dirty_rows.add(idx)
            issues.extend(row_issues)
    by_code = {}
    by_page = {}
    for issue in issues:
        by_code[issue["code"]] = by_code.get(issue["code"], 0) + 1
        if issue["page"]:
            by_page[issue["page"]] = by_page.get(issue["page"], 0) + 1
    total = len(rows)
    clean = total - len(dirty_rows)
    return {
        "total_regions": total,
        "clean_regions": clean,
        "issues": issues,
        "by_code": by_code,
        "by_page": by_page,
        "pass_rate": round(clean / total, 4) if total else 1.0,
    }


def format_qa_summary(report, max_items=5):
    """Crisp mobile-friendly multi-line QA summary, e.g.
    ``QA Gate: 19/20 clean (95%) · 1 issue`` followed by one line per
    issue (truncated past ``max_items``).
    """
    report = report or {}
    total = int(report.get("total_regions") or 0)
    clean = int(report.get("clean_regions") or 0)
    issues = list(report.get("issues") or [])
    pct_val = float(report.get("pass_rate") or 0) * 100.0
    pct = str(int(pct_val)) if float(pct_val).is_integer() else f"{pct_val:.1f}"
    lines = [f"QA Gate: {clean}/{total} clean ({pct}%) · {len(issues)} issue(s)"]
    limit = max(0, int(max_items or 0))
    for issue in issues[:limit]:
        page = issue.get("page") or "?"
        region = issue.get("region", "")
        code = issue.get("code", "issue")
        detail = str(issue.get("detail") or "").strip()
        head = f"  {page} #{region} {code}" if str(region) != "" else f"  {page} {code}"
        lines.append(f"{head}: {detail}" if detail else head)
    remaining = len(issues) - limit
    if remaining > 0:
        lines.append(f"  … +{remaining} more")
    return "\n".join(lines)
