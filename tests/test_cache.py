"""Unit tests for mangabd.cache (pure stdlib)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mangabd.cache import (
    compute_page_render_hash,
    format_cache_summary,
    load_render_cache,
    plan_pages_to_render,
    save_render_cache,
)


def _row(text="হ্যালো বন্ধু", region=1, **kw):
    row = {"id": region, "bbox": (10, 10, 110, 60), "translated_text": text,
           "style_tag": "normal", "font_size": 24, "ink_color": (0, 0, 0), "shape": "oval"}
    row.update(kw)
    return row


class TestHash(unittest.TestCase):
    def test_identical_inputs_identical_hash(self):
        rows = [_row(), _row("দ্বিতীয় লাইন", region=2)]
        self.assertEqual(compute_page_render_hash(rows), compute_page_render_hash(list(rows)))

    def test_row_order_independent(self):
        rows = [_row(region=1), _row("দ্বিতীয়", region=2), _row("তৃতীয়", region=3)]
        self.assertEqual(compute_page_render_hash(rows),
                         compute_page_render_hash(list(reversed(rows))))

    def test_render_opts_key_order_independent(self):
        rows = [_row()]
        h1 = compute_page_render_hash(rows, render_opts={"a": 1, "b": {"x": 1, "y": 2}})
        h2 = compute_page_render_hash(rows, render_opts={"b": {"y": 2, "x": 1}, "a": 1})
        self.assertEqual(h1, h2)
        self.assertEqual(len(h1), 16)

    def test_font_size_writeback_does_not_change_hash(self):
        # render_page writes the computed font_size back into the rows after
        # rendering; that output must not invalidate the cache on re-runs.
        rows = [_row(font_size=24)]
        before = compute_page_render_hash(rows)
        rows[0]["font_size"] = 37
        self.assertEqual(before, compute_page_render_hash(rows))
        rows[0]["font_size"] = 11
        self.assertEqual(before, compute_page_render_hash(rows))

    def test_each_field_changes_hash(self):
        base = compute_page_render_hash([_row()])
        for changed in [
            _row("হ্যালো বন্ধু!"),                       # text edit
            _row(bbox=(10, 10, 120, 60)),                # bbox move
            _row(style_tag="shout"),                     # style
            _row(ink_color=(255, 0, 0)),                 # ink
            _row(shape="rect"),                          # shape
        ]:
            self.assertNotEqual(base, compute_page_render_hash([changed]), changed)


class TestPlan(unittest.TestCase):
    def _pages(self, edits=None):
        pages = {
            "01.jpg": [_row("প্রথম পেজ", region=1)],
            "02.jpg": [_row("দ্বিতীয় পেজ", region=1)],
            "03.jpg": [_row("আসসালামু আলাইকুম বন্ধু", region=1)],
        }
        for page, rows in (edits or {}).items():
            pages[page] = rows
        return pages

    def test_one_char_edit_invalidates_only_that_page(self):
        v1 = self._pages()
        _, _, hashes = plan_pages_to_render(v1, {})
        edited = self._pages({"03.jpg": [_row("আসসালামু আলাইকুম বন্ধূ", region=1)]})  # 1 char changed
        dirty, skipped, _ = plan_pages_to_render(edited, hashes)
        self.assertEqual(dirty, ["03.jpg"])
        self.assertEqual(skipped, ["01.jpg", "02.jpg"])

    def test_contour_flag_invalidates_cleanly(self):
        pages = self._pages()
        _, _, h_on = plan_pages_to_render(pages, {}, render_opts={"ENABLE_CONTOUR_TYPESET": True})
        dirty, skipped, _ = plan_pages_to_render(
            pages, h_on, render_opts={"ENABLE_CONTOUR_TYPESET": False})
        self.assertEqual(sorted(dirty), ["01.jpg", "02.jpg", "03.jpg"])
        self.assertEqual(skipped, [])

    def test_force_marks_all_dirty(self):
        pages = self._pages()
        _, _, hashes = plan_pages_to_render(pages, {})
        dirty, skipped, _ = plan_pages_to_render(pages, hashes, force=True)
        self.assertEqual(sorted(dirty), ["01.jpg", "02.jpg", "03.jpg"])
        self.assertEqual(skipped, [])

    def test_font_size_writeback_keeps_pages_skipped(self):
        pages = self._pages()
        _, _, hashes = plan_pages_to_render(pages, {})
        edited = {pg: [dict(r, font_size=37) for r in rows] for pg, rows in pages.items()}
        dirty, skipped, _ = plan_pages_to_render(edited, hashes)
        self.assertEqual(dirty, [])
        self.assertEqual(sorted(skipped), ["01.jpg", "02.jpg", "03.jpg"])

    def test_unchanged_all_skipped(self):
        pages = self._pages()
        _, _, hashes = plan_pages_to_render(pages, {})
        dirty, skipped, _ = plan_pages_to_render(pages, hashes)
        self.assertEqual(dirty, [])
        self.assertEqual(sorted(skipped), ["01.jpg", "02.jpg", "03.jpg"])


class TestPersistence(unittest.TestCase):
    def test_missing_and_corrupt_degrade_to_empty(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "cache.json"
            self.assertEqual(load_render_cache(path), {})  # missing
            path.write_text("NOT-JSON{{{", encoding="utf-8")
            self.assertEqual(load_render_cache(path), {})  # corrupted
            path.write_text("[1, 2, 3]", encoding="utf-8")
            self.assertEqual(load_render_cache(path), {})  # non-dict JSON

    def test_roundtrip_and_no_tmp_leftovers(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "sub" / "cache.json"
            data = {"01.jpg": "abc123", "02.jpg": "def456"}
            out = save_render_cache(path, data)
            self.assertEqual(Path(out), path)
            self.assertEqual(load_render_cache(path), data)
            leftovers = [p.name for p in path.parent.iterdir() if ".tmp" in p.name]
            self.assertEqual(leftovers, [])


class TestSummary(unittest.TestCase):
    def test_format(self):
        self.assertEqual(format_cache_summary(1, 19), "Smart Cache: 1 rendered, 19 skipped (unchanged)")
        self.assertEqual(format_cache_summary(0, 0), "Smart Cache: 0 rendered, 0 skipped (unchanged)")


if __name__ == "__main__":
    unittest.main()
