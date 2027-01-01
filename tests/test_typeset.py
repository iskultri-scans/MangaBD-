"""Unit tests for mangabd.typeset (pure stdlib)."""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mangabd.typeset import (
    compute_safe_inset,
    find_best_contour_wrap,
    row_widths_from_binary_mask,
    score_layout,
    slice_width_ratios,
    wrap_text_to_profile,
)


def _measure(line):
    return float(len(str(line)) * 10)


def _greedy_flat(text, measure_fn, max_width):
    lines, cur = [], ""
    for word in str(text).split():
        trial = word if not cur else cur + " " + word
        if cur and measure_fn(trial) > max_width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


class TestProfiles(unittest.TestCase):
    def test_oval_symmetric_widest_middle(self):
        r = slice_width_ratios(5, shape="oval")
        self.assertEqual(len(r), 5)
        for a, b in zip(r, reversed(r)):
            self.assertAlmostEqual(a, b, places=9)
        self.assertEqual(max(r), 1.0)
        self.assertLess(r[0], r[4 - 0] if False else r[1])
        self.assertGreater(r[2], r[1])
        self.assertTrue(all(0.55 <= x <= 1.0 for x in r))
        # ellipse chord at second line of 5: y=-0.4 -> sqrt(1-0.16)
        self.assertAlmostEqual(r[1], 0.55 + 0.45 * math.sqrt(1 - 0.16), places=9)

    def test_rect_all_one_and_empty(self):
        self.assertEqual(slice_width_ratios(4, shape="rect"), [1.0] * 4)
        self.assertEqual(slice_width_ratios(0), [])
        self.assertEqual(slice_width_ratios(1, shape="oval"), [1.0])

    def test_diamond_profile(self):
        r = slice_width_ratios(3, shape="diamond")
        self.assertAlmostEqual(r[0], 0.55 + 0.45 * (1 - 2 / 3), places=9)
        self.assertEqual(r[1], 1.0)
        self.assertAlmostEqual(r[0], r[2], places=9)

    def test_unknown_shape_raises(self):
        with self.assertRaises(ValueError):
            slice_width_ratios(3, shape="hexagon")


class TestSafeInset(unittest.TestCase):
    def test_rect_margin(self):
        self.assertEqual(compute_safe_inset((0, 0, 200, 100), shape="rect", margin_ratio=0.1),
                         (20, 10, 180, 90))

    def test_oval_tighter_than_rect(self):
        rect = compute_safe_inset((0, 0, 200, 200), shape="rect", margin_ratio=0.05)
        oval = compute_safe_inset((0, 0, 200, 200), shape="oval", margin_ratio=0.05)
        self.assertGreater(oval[0] - 0, rect[0] - 0)  # oval insets more on x
        self.assertGreater(oval[1] - 0, rect[1] - 0)
        self.assertLess(oval[2] - oval[0], rect[2] - rect[0])
        # corners of oval inset must lie inside the ellipse
        cx, cy, rx, ry = 100.0, 100.0, 100.0, 100.0
        for px, py in [(oval[0], oval[1]), (oval[2], oval[1]), (oval[0], oval[3]), (oval[2], oval[3])]:
            self.assertLessEqual(((px - cx) / rx) ** 2 + ((py - cy) / ry) ** 2, 1.0 + 1e-9)

    def test_diamond_inset(self):
        d = compute_safe_inset((0, 0, 200, 200), shape="diamond", margin_ratio=0.05)
        self.assertEqual(d, (50, 50, 150, 150))


class TestWrap(unittest.TestCase):
    TEXT = "আমি জানি আমরা বন্ধু আর সবকিছু ঠিক হয়ে যাবে একদিন নিশ্চয়ই"

    def test_preserves_every_word_in_order(self):
        lines = wrap_text_to_profile(self.TEXT, _measure, 180, shape="oval")
        self.assertTrue(lines)
        self.assertEqual(" ".join(lines).split(), self.TEXT.split())

    def test_preserves_punctuation(self):
        text = "তাই... আমি সত্যিই দুঃখিত, ওতেয়ারাই-কুন! সত্যি বলছি।"
        lines = wrap_text_to_profile(text, _measure, 170, shape="oval")
        self.assertEqual(" ".join(lines).split(), text.split())

    def test_empty_and_single(self):
        self.assertEqual(wrap_text_to_profile("", _measure, 100), [])
        self.assertEqual(wrap_text_to_profile("হ্যালো", _measure, 100), ["হ্যালো"])
        self.assertEqual(find_best_contour_wrap("", _measure, 100), [])
        self.assertEqual(find_best_contour_wrap("হ্যালো", _measure, 100), ["হ্যালো"])

    def test_long_word_never_dropped(self):
        long_word = "অ" * 30
        text = f"শুরু {long_word} শেষ"
        lines = find_best_contour_wrap(text, _measure, 100, shape="oval")
        self.assertEqual(" ".join(lines).split(), text.split())

    def test_two_line_short_dialogue(self):
        lines = find_best_contour_wrap("হ্যালো বন্ধু কেমন আছো", _measure, 120, shape="oval")
        self.assertEqual(" ".join(lines).split(), "হ্যালো বন্ধু কেমন আছো".split())
        self.assertGreaterEqual(len(lines), 1)

    def test_contour_beats_flat_greedy_on_oval(self):
        text = "আমি জানি আমরা বন্ধু আর সবকিছু ঠিক হয়ে যাবে একদিন নিশ্চয়ই সত্যি"
        max_w = 190
        best = find_best_contour_wrap(text, _measure, max_w, shape="oval")
        flat = _greedy_flat(text, _measure, max_w)
        sb = score_layout(best, _measure, max_w, shape="oval")
        sf = score_layout(flat, _measure, max_w, shape="oval")
        print(f"contour={best} score={sb:.2f} | flat={flat} score={sf:.2f}")
        self.assertGreater(sb, sf)
        self.assertEqual(" ".join(best).split(), text.split())


class TestScore(unittest.TestCase):
    def test_overflow_penalized(self):
        good = score_layout(["হ্যালো"], _measure, 200, shape="rect")
        bad = score_layout(["হ্যালো হ্যালো হ্যালো হ্যালো হ্যালো হ্যালো"], _measure, 100, shape="rect")
        self.assertGreater(good, bad)

    def test_empty_lines(self):
        self.assertEqual(score_layout([], _measure, 100), 0.0)


class TestRowWidths(unittest.TestCase):
    def test_synthetic_oval_mask(self):
        # 9 rows x 11 cols ellipse-ish mask
        rows = []
        for i in range(9):
            y = (i + 0.5) / 9 * 2 - 1
            half = 5 * (max(0.0, 1 - y * y) ** 0.5)
            row = [0] * 11
            lo = int(round(5 - half)); hi = int(round(5 + half))
            for x in range(max(0, lo), min(11, hi + 1)):
                row[x] = 1
            rows.append(row)
        widths = row_widths_from_binary_mask(rows, padding_px=1)
        self.assertEqual(len(widths), 9)
        self.assertEqual(widths[4], 11 - 2)  # middle row full width minus padding
        self.assertLess(widths[0], widths[4])
        self.assertEqual(widths[0], widths[8])  # symmetric

    def test_empty_and_blank_rows(self):
        self.assertEqual(row_widths_from_binary_mask([], padding_px=4), [])
        self.assertEqual(row_widths_from_binary_mask([[0, 0, 0], [0, 1, 0]], padding_px=0), [0, 1])
        self.assertEqual(row_widths_from_binary_mask([[1] * 10], padding_px=99), [0])


if __name__ == "__main__":
    unittest.main()
