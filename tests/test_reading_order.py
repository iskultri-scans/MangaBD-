"""Unit tests for mangabd.reading_order (pure stdlib)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mangabd.reading_order import detect_likely_direction, sort_regions_reading_order


def _row(region, bbox, **kw):
    row = {"id": region, "bbox": bbox, "translated_text": "বাংলা"}
    row.update(kw)
    return row


class TestTierSorting(unittest.TestCase):
    def test_rtl_right_before_left_even_if_left_higher(self):
        # Left bubble is 15px higher, but same tier (85% vertical overlap):
        # RTL must still read the right bubble first.
        right = _row("R", (600, 100, 900, 200))
        left = _row("L", (100, 85, 400, 185))
        out = sort_regions_reading_order([left, right], direction="rtl")
        self.assertEqual([r["id"] for r in out], ["R", "L"])

    def test_ltr_manhwa_left_first(self):
        right = _row("R", (600, 100, 900, 200))
        left = _row("L", (100, 85, 400, 185))
        out = sort_regions_reading_order([right, left], direction="ltr")
        self.assertEqual([r["id"] for r in out], ["L", "R"])

    def test_separate_tiers_top_before_bottom_regardless_x(self):
        top_left = _row("TL", (100, 0, 400, 100))
        bottom_right = _row("BR", (600, 95, 900, 195))  # overlap 5/100 = 0.05 < 0.45
        out = sort_regions_reading_order([bottom_right, top_left], direction="rtl")
        self.assertEqual([r["id"] for r in out], ["TL", "BR"])

    def test_tie_break_by_y_then_x(self):
        a = _row("A", (300, 100, 500, 200))
        b = _row("B", (300, 110, 500, 210))  # same center-x, lower y1 wins tie
        out = sort_regions_reading_order([b, a], direction="rtl")
        self.assertEqual([r["id"] for r in out], ["A", "B"])


class TestPanels(unittest.TestCase):
    def test_panel_id_grouping_numeric_order(self):
        rows = [
            _row("p2-right", (600, 300, 900, 400), panel_id=2),
            _row("p1-left", (100, 300, 400, 400), panel_id=1),
            _row("p1-right", (600, 10, 900, 110), panel_id=1),
        ]
        out = sort_regions_reading_order(rows, direction="rtl")
        # panel 1 first (its own tiers: p1-right tier above p1-left), then panel 2,
        # even though p1-left visually overlaps panel 2's band.
        self.assertEqual([r["id"] for r in out], ["p1-right", "p1-left", "p2-right"])


class TestDirectionHeuristic(unittest.TestCase):
    def test_explicit_dims(self):
        self.assertEqual(detect_likely_direction([], page_width=800, page_height=2000), "ltr")
        self.assertEqual(detect_likely_direction([], page_width=1000, page_height=1400), "rtl")
        self.assertEqual(detect_likely_direction([], page_width=1000, page_height=2000), "rtl")  # not >2x

    def test_inferred_from_rows(self):
        tall = [_row(1, (100, 0, 300, 900)), _row(2, (100, 1000, 300, 1900))]
        self.assertEqual(detect_likely_direction(tall), "ltr")
        square = [_row(1, (0, 0, 400, 400)), _row(2, (500, 0, 900, 400))]
        self.assertEqual(detect_likely_direction(square), "rtl")
        self.assertEqual(detect_likely_direction([]), "rtl")


class TestPreservation(unittest.TestCase):
    def test_zero_dropped_rows_and_input_untouched(self):
        rows = [_row(i, (i * 10, i * 7, i * 10 + 90, i * 7 + 80)) for i in range(1, 9)]
        snapshot = [r["id"] for r in rows]
        out = sort_regions_reading_order(rows, direction="rtl")
        self.assertEqual(len(out), len(rows))
        self.assertEqual(sorted(r["id"] for r in out), sorted(snapshot))
        self.assertEqual([r["id"] for r in rows], snapshot)  # input order untouched
        self.assertIsNot(out, rows)

    def test_empty_and_xywh_rows(self):
        self.assertEqual(sort_regions_reading_order([]), [])
        rows = [{"id": 1, "x": 600, "y": 100, "width": 300, "height": 100},
                {"id": 2, "x": 100, "y": 100, "width": 300, "height": 100}]
        out = sort_regions_reading_order(rows, direction="rtl")
        self.assertEqual([r["id"] for r in out], [1, 2])


if __name__ == "__main__":
    unittest.main()
