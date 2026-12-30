"""Curved-bubble contour-aware typesetting helpers (pure stdlib).

Bubble-shaped text layouts: an oval (or diamond) bubble is widest in
the middle and narrows toward the top/bottom, so dialogue lines should
follow that horizontal profile instead of a flat rectangle. These
helpers compute safe insets, width profiles, balanced profile-aware
wrapping, layout scoring, and exact chord measurements from a real
binary bubble mask. All measuring is injected via ``measure_fn`` so
the module stays free of PIL/font dependencies.
"""
import math

_SHAPES = ("oval", "diamond", "rect")


def _check_shape(shape):
    if shape not in _SHAPES:
        raise ValueError(f"unknown bubble shape: {shape!r} (expected one of {_SHAPES})")
    return shape


def compute_safe_inset(bbox, shape="oval", margin_ratio=0.12):
    """Safe inset rectangle ``(x1, y1, x2, y2)`` inside a bubble bbox.

    ``bbox`` is ``(x1, y1, x2, y2)``. For ``rect`` the inset is simply
    ``margin_ratio`` of width/height on every side. For ``oval`` the
    classic maximal inscribed rectangle in an ellipse
    (per-side fraction ``(1 - 1/sqrt(2)) / 2 ≈ 0.146``) is used when it
    exceeds the margin; for ``diamond`` the maximal inscribed rectangle
    (per-side fraction 0.25) is used likewise. The effective per-side
    fraction is the max of the margin and the shape fraction, clamped
    so a non-degenerate rectangle always remains.
    """
    _check_shape(shape)
    x1, y1, x2, y2 = (float(v) for v in bbox)
    w = max(0.0, x2 - x1)
    h = max(0.0, y2 - y1)
    margin = min(0.45, max(0.0, float(margin_ratio or 0.0)))
    if shape == "oval":
        shape_frac = (1.0 - 1.0 / math.sqrt(2.0)) / 2.0
    elif shape == "diamond":
        shape_frac = 0.25
    else:
        shape_frac = 0.0
    fx = min(0.45, max(margin, shape_frac))
    fy = min(0.45, max(margin, shape_frac))
    # Conservative rounding: never expand beyond the theoretical safe rect.
    ix1 = int(math.ceil(x1 + fx * w))
    iy1 = int(math.ceil(y1 + fy * h))
    ix2 = int(math.floor(x2 - fx * w))
    iy2 = int(math.floor(y2 - fy * h))
    if ix2 <= ix1 or iy2 <= iy1:  # degenerate bbox: collapse to center line
        cx = int(round((x1 + x2) / 2))
        cy = int(round((y1 + y2) / 2))
        return (cx, cy, max(cx + 1, ix2), max(cy + 1, iy2)) if w and h else (int(x1), int(y1), int(x2), int(y2))
    return (ix1, iy1, ix2, iy2)


def slice_width_ratios(n_lines, shape="oval", min_ratio=0.55):
    """Symmetric per-line width profile for ``n_lines`` lines.

    Returns ``[r_0, ..., r_{n-1}]`` with each ratio in
    ``[min_ratio, 1.0]``. ``rect`` is all ``1.0``. ``oval`` uses the
    ellipse chord at each line's center height; ``diamond`` uses the
    linear chord. Narrow at top/bottom, widest in the middle.
    """
    _check_shape(shape)
    n = int(n_lines or 0)
    if n <= 0:
        return []
    lo = min(1.0, max(0.0, float(min_ratio)))
    if shape == "rect":
        return [1.0] * n
    out = []
    for i in range(n):
        y = ((i + 0.5) / n) * 2.0 - 1.0  # -1..1 across the bubble height
        if shape == "oval":
            chord = math.sqrt(max(0.0, 1.0 - y * y))
        else:  # diamond
            chord = 1.0 - abs(y)
        out.append(lo + (1.0 - lo) * chord)
    return out


def _line_width(measure_fn, words, i, j):
    return float(measure_fn(" ".join(words[i:j])))


def _best_partition(words, measure_fn, max_width, ratios):
    """Best contiguous partition of words into len(ratios) lines (DP).

    Cost: heavy overflow penalty per line beyond its profile width,
    plus squared slack so lines fill their shaped widths evenly.
    Returns the list of lines.
    """
    n = len(ratios)
    k = len(words)
    if n == 0 or k == 0:
        return []
    if n >= k:
        return list(words)
    widths = {}
    def lw(i, j):
        key = (i, j)
        if key not in widths:
            widths[key] = _line_width(measure_fn, words, i, j)
        return widths[key]
    INF = float("inf")
    # dp[line][word_end] = (cost, prev_word_start)
    dp = [[(INF, -1)] * (k + 1) for _ in range(n + 1)]
    dp[0][0] = (0.0, -1)
    for line in range(n):
        avail = ratios[line] * max_width
        for end in range(line + 1, k + 1):
            best = (INF, -1)
            # last line must leave at least one word per remaining line
            for start in range(line, end):
                prev_cost = dp[line][start][0]
                if prev_cost == INF:
                    continue
                w = lw(start, end)
                if w > avail:
                    cost = prev_cost + 1e6 + (w - avail) * 1000.0
                else:
                    slack = (avail - w) / max_width if max_width else 0.0
                    cost = prev_cost + slack * slack * 100.0
                if cost < best[0]:
                    best = (cost, start)
            dp[line + 1][end] = best
    if dp[n][k][0] == INF:
        return None
    lines = []
    end = k
    for line in range(n, 0, -1):
        start = dp[line][end][1]
        lines.append(" ".join(words[start:end]))
        end = start
    lines.reverse()
    return lines


def find_best_contour_wrap(text, measure_fn, max_width, shape="oval"):
    """Highest-scoring profile-aware wrap of ``text`` into lines.

    Tries a small range of line counts around the greedy minimum and
    keeps the layout with the best :func:`score_layout`. Never drops
    or duplicates words; empty text returns ``[]``.
    """
    _check_shape(shape)
    words = str(text or "").split()
    if not words:
        return []
    max_width = float(max_width or 0)
    if max_width <= 0:
        return [" ".join(words)]
    # greedy minimum line count at full width
    greedy_n = 1
    cur = ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if cur and float(measure_fn(trial)) > max_width:
            greedy_n += 1
            cur = word
        else:
            cur = trial
    best_lines = None
    best_score = None
    for n in range(min(greedy_n, len(words)), min(len(words), greedy_n + 3) + 1):
        ratios = slice_width_ratios(n, shape=shape)
        cand = _best_partition(words, measure_fn, max_width, ratios)
        if not cand:
            continue
        sc = score_layout(cand, measure_fn, max_width, shape=shape)
        if best_score is None or sc > best_score or (sc == best_score and len(cand) < len(best_lines)):
            best_score, best_lines = sc, cand
    if best_lines is None:
        best_lines = [" ".join(words)]
    return best_lines


def wrap_text_to_profile(text, measure_fn, max_width, shape="oval", min_ratio=0.55):
    """Balanced word wrap matching the bubble's vertical width profile.

    ``measure_fn(line) -> width`` measures candidate lines. Words are
    split on whitespace (Bengali punctuation stays attached to its
    word) and every word is preserved exactly once, in order.
    """
    _check_shape(shape)
    words = str(text or "").split()
    if not words:
        return []
    max_width = float(max_width or 0)
    if max_width <= 0:
        return [" ".join(words)]
    # line count estimate at full width, then profile-aware refinement
    greedy_n = 1
    cur = ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if cur and float(measure_fn(trial)) > max_width:
            greedy_n += 1
            cur = word
        else:
            cur = trial
    best_lines = None
    best_cost = None
    for n in range(min(greedy_n, len(words)), min(len(words), greedy_n + 3) + 1):
        ratios = slice_width_ratios(n, shape=shape, min_ratio=min_ratio)
        cand = _best_partition(words, measure_fn, max_width, ratios)
        if not cand:
            continue
        cost = 0.0
        for i, line in enumerate(cand):
            avail = ratios[i] * max_width
            w = float(measure_fn(line))
            if w > avail:
                cost += 1e6 + (w - avail) * 1000.0
            else:
                slack = (avail - w) / max_width
                cost += slack * slack * 100.0
        cost += n  # mild preference for fewer lines
        if best_cost is None or cost < best_cost:
            best_cost, best_lines = cost, cand
    return best_lines if best_lines is not None else [" ".join(words)]


def score_layout(lines, measure_fn, max_width, shape="oval"):
    """Numeric balance score for a wrapped layout (higher = better).

    Starts at 100; penalizes overflow beyond each line's profile width,
    slack inside the profile, orphaned single-word lines, and empty
    lines. ``rect`` scoring still penalizes overflow/slack uniformly.
    """
    _check_shape(shape)
    lines = list(lines or [])
    if not lines:
        return 0.0
    max_width = float(max_width or 0)
    if max_width <= 0:
        return 0.0
    ratios = slice_width_ratios(len(lines), shape=shape)
    score = 100.0
    total_words = sum(len(str(l).split()) for l in lines)
    for i, line in enumerate(lines):
        if not str(line).strip():
            score -= 100.0
            continue
        w = float(measure_fn(line))
        avail = ratios[i] * max_width
        if w > avail:
            score -= 40.0 + 60.0 * ((w - avail) / max_width)
        else:
            score -= 12.0 * ((avail - w) / max_width)
        n_words = len(str(line).split())
        if total_words > 4 and n_words == 1 and len(lines) > 1:
            score -= 15.0 if i in (0, len(lines) - 1) else 8.0
    return score


def row_widths_from_binary_mask(rows, padding_px=4):
    """Exact interior chord width per mask row.

    ``rows`` is an iterable of per-row iterables of foreground values
    (nonzero = inside the bubble). Each row's width is
    ``last - first + 1 - 2*padding_px`` clamped at 0; empty rows
    measure 0.
    """
    pad = max(0, int(padding_px or 0))
    out = []
    for row in rows or []:
        first = None
        last = None
        for idx, val in enumerate(row):
            if val:
                if first is None:
                    first = idx
                last = idx
        if first is None:
            out.append(0)
        else:
            out.append(max(0, (last - first + 1) - 2 * pad))
    return out
