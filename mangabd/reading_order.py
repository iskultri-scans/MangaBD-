"""Reading-order sorting for manga/manhwa regions (pure stdlib).

Inspired by manga-image-translator / BallonsTranslator: bubbles are
grouped into horizontal reading tiers by vertical overlap (not naive
y-sorting), ordered right-to-left for Japanese manga or left-to-right
for Korean manhwa/webtoons within each tier, optionally grouped by
explicit ``panel_id`` first. Input rows are never mutated and never
dropped.
"""


def _bbox(row):
    bbox = row.get("bbox") if isinstance(row, dict) else None
    if isinstance(bbox, (list, tuple)) and len(bbox) == 4:
        try:
            return tuple(float(v) for v in bbox)
        except Exception:
            pass
    try:
        x = float(row.get("x") or 0)
        y = float(row.get("y") or 0)
        w = float(row.get("width") or 0)
        h = float(row.get("height") or 0)
    except Exception:
        return (0.0, 0.0, 0.0, 0.0)
    return (x, y, x + w, y + h)


def _panel_key(row):
    pid = row.get("panel_id") if isinstance(row, dict) else None
    if pid is None:
        return ""
    return str(pid).strip()


def _panel_sort_key(panel_id, appearance):
    try:
        return (0, float(panel_id), appearance)
    except Exception:
        return (1, appearance, appearance)


def _sort_group(rows, direction, tier_overlap):
    # Seed by (y1, x1) for deterministic tier assignment, then cluster
    # into horizontal tiers by vertical-overlap ratio.
    seeded = sorted(rows, key=lambda r: (_bbox(r)[1], _bbox(r)[0]))
    tiers = []  # each: {"rows": [...], "y1": float, "y2": float}
    for row in seeded:
        _x1, y1, _x2, y2 = _bbox(row)
        h = y2 - y1
        placed = False
        for tier in tiers:
            th = tier["y2"] - tier["y1"]
            overlap = min(y2, tier["y2"]) - max(y1, tier["y1"])
            if h > 0 and th > 0:
                ratio = overlap / min(h, th)
            else:
                ratio = 1.0 if overlap >= 0 else 0.0
            if ratio >= tier_overlap:
                tier["rows"].append(row)
                tier["y1"] = min(tier["y1"], y1)
                tier["y2"] = max(tier["y2"], y2)
                placed = True
                break
        if not placed:
            tiers.append({"rows": [row], "y1": y1, "y2": y2})
    out = []
    for tier in tiers:
        if direction == "ltr":
            tier["rows"].sort(key=lambda r: ((_bbox(r)[0] + _bbox(r)[2]) / 2.0, _bbox(r)[1], _bbox(r)[0]))
        else:
            tier["rows"].sort(key=lambda r: (-((_bbox(r)[0] + _bbox(r)[2]) / 2.0), _bbox(r)[1], _bbox(r)[0]))
        out.extend(tier["rows"])
    return out


def sort_regions_reading_order(rows, direction="rtl", tier_overlap=0.45):
    """Sort region rows into reading order without dropping any row.

    Rows carrying a non-empty ``panel_id`` are grouped by panel first
    (numeric panel ids ascending, otherwise first-appearance order);
    the rest form a single implicit group. Inside each group, bubbles
    are clustered into horizontal tiers by vertical overlap
    (``overlap_h / min(h1, h2) >= tier_overlap``) and ordered within a
    tier by center-x: descending for ``rtl`` (Japanese manga),
    ascending for ``ltr`` (Korean manhwa/webtoons). Ties resolve by
    ``(y1, x1)``. Returns a new list; input rows are never mutated.
    """
    direction = str(direction or "rtl").strip().lower()
    if direction not in ("rtl", "ltr"):
        direction = "rtl"
    try:
        overlap = float(tier_overlap)
    except Exception:
        overlap = 0.45
    rows = list(rows or [])
    if not rows:
        return []
    if any(_panel_key(r) for r in rows if isinstance(r, dict)):
        groups = {}
        appearance = {}
        for row in rows:
            key = _panel_key(row) if isinstance(row, dict) else ""
            if key not in groups:
                groups[key] = []
                appearance[key] = len(appearance)
            groups[key].append(row)
        ordered_keys = sorted(groups.keys(), key=lambda k: _panel_sort_key(k, appearance[k]))
        out = []
        for key in ordered_keys:
            out.extend(_sort_group(groups[key], direction, overlap))
        return out
    return _sort_group(rows, direction, overlap)


def detect_likely_direction(rows, page_width=None, page_height=None):
    """Heuristic reading direction: ``"ltr"`` for tall vertical
    webtoon/manhwa strips (``height > width * 2.0``), else ``"rtl"``.

    Uses explicit page dimensions when given, otherwise the union of
    row bounding boxes. Empty input defaults to ``"rtl"``.
    """
    try:
        w = float(page_width or 0)
        h = float(page_height or 0)
    except Exception:
        w = h = 0.0
    if w > 0 and h > 0:
        return "ltr" if h > w * 2.0 else "rtl"
    boxes = [_bbox(r) for r in (rows or []) if isinstance(r, dict)]
    boxes = [b for b in boxes if b[2] > b[0] or b[3] > b[1]]
    if not boxes:
        return "rtl"
    width = max(b[2] for b in boxes) - min(b[0] for b in boxes)
    height = max(b[3] for b in boxes) - min(b[1] for b in boxes)
    if width > 0 and height > width * 2.0:
        return "ltr"
    return "rtl"
