"""Unit tests for mangabd.dataset (pure stdlib, run: python3 -m unittest tests/test_dataset.py)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mangabd.dataset import (
    append_dataset_jsonl,
    build_dataset_records,
    format_batch_summary,
    strip_som_metadata_tags,
)


class TestStripSomTags(unittest.TestCase):
    def test_real_leaked_examples(self):
        cases = [
            ("আমি জানি [শিরোনাম|দৃঢ়]", "আমি জানি"),
            ("তুমি কি জানো [স্বাভাবিক/দুঃখিত | নারী থেকে পুরুষ]", "তুমি কি জানো"),
            ("আমি সত্যিই দুঃখিত [স্বাভাবিক/ক্ষ্যাপাপ্রার্থী | নারী থেকে পুরুষ]", "আমি সত্যিই দুঃখিত"),
            ("সত্যিই [স্বাভাবিক/বিস্মিত | পুরুষ থেকে নারী]", "সত্যিই"),
            ("ঠিক আছে [স্বাভাবিক/নিরপেক্ষ]", "ঠিক আছে"),
            ("[বর্ণনা/বিস্মিত]", ""),
            ("হ্যালো [স্বাভাবিক/দুঃখিত | নারী] [শিরোনাম|দৃঢ়]", "হ্যালো"),
        ]
        for src, exp in cases:
            self.assertEqual(strip_som_metadata_tags(src), exp, src)

    def test_clean_dialogue_untouched(self):
        for src in [
            "আমি জানি আমরা বন্ধু আর সবকিছু...",
            "তাই... আমি সত্যিই দুঃখিত, ওতেয়ারাই-কুন!",
            "সে [কথা] বলল",
            "শেষ [কথা]",
            "",
        ]:
            self.assertEqual(strip_som_metadata_tags(src), src, src)


class TestBuildRecords(unittest.TestCase):
    def test_skips_and_strips_and_aliases(self):
        rows = [
            {"original_text": "Hello", "translated_text": "হ্যালো [স্বাভাবিক/দুঃখিত | নারী]",
             "style_tag": "normal", "emotion": "sad", "speaker_hint": "woman", "page_id": "01.jpg"},
            {"source": "Thanks", "bengali": "ধন্যবাদ", "page": "01.jpg"},  # alias keys
            {"original_text": "", "translated_text": "খালি"},  # empty source -> skip
            {"original_text": "Hello", "translated_text": "Hello"},  # untranslated -> skip
            {"original_text": "Hello", "translated_text": ""},  # empty bengali -> skip
            {"original_text": "Hello", "translated_text": "হ্যালো [স্বাভাবিক/দুঃখিত | নারী]"},  # dup pair -> skip
            {"original_text": "Marker", "translated_text": "[EMPTY]"},  # non-Bengali -> skip
        ]
        recs = build_dataset_records(rows, chapter_label="S1/Ch01")
        self.assertEqual(len(recs), 2)
        self.assertEqual(recs[0]["bengali"], "হ্যালো")
        self.assertEqual(recs[0]["style_tag"], "normal")
        self.assertEqual(recs[0]["emotion"], "sad")
        self.assertEqual(recs[0]["speaker_hint"], "woman")
        self.assertEqual(recs[0]["page"], "01.jpg")
        self.assertEqual(recs[0]["chapter"], "S1/Ch01")
        self.assertEqual(len(recs[0]["id"]), 16)
        self.assertEqual(recs[1]["source"], "Thanks")
        self.assertEqual(set(recs[0].keys()),
                         {"id", "source", "bengali", "style_tag", "emotion", "speaker_hint", "page", "chapter"})

    def test_empty_input(self):
        self.assertEqual(build_dataset_records([]), [])
        self.assertEqual(build_dataset_records(None), [])


class TestAppendJsonl(unittest.TestCase):
    def _rows(self, *pairs):
        return [{"original_text": s, "translated_text": b} for s, b in pairs]

    def test_cross_chapter_dedupe(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "dataset.jsonl"
            r1 = build_dataset_records(self._rows(("One", "এক"), ("Two", "দুই")), chapter_label="Ch01")
            added, total = append_dataset_jsonl(r1, path)
            self.assertEqual((added, total), (2, 2))
            r2 = build_dataset_records(self._rows(("Two", "দুই"), ("Three", "তিন")), chapter_label="Ch02")
            added, total = append_dataset_jsonl(r2, path)
            self.assertEqual((added, total), (1, 3))
            lines = path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 3)
            self.assertEqual([json.loads(x)["chapter"] for x in lines], ["Ch01", "Ch01", "Ch02"])
            # re-appending everything adds nothing
            added, total = append_dataset_jsonl(r1 + r2, path)
            self.assertEqual((added, total), (0, 3))

    def test_malformed_existing_lines_tolerated(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "dataset.jsonl"
            recs = build_dataset_records(self._rows(("One", "এক")))
            append_dataset_jsonl(recs, path)
            with open(path, "a", encoding="utf-8") as f:
                f.write("NOT-JSON-GARBAGE\n")
            added, total = append_dataset_jsonl(
                build_dataset_records(self._rows(("Two", "দুই"))), path)
            self.assertEqual((added, total), (1, 2))


class TestFormatSummary(unittest.TestCase):
    def test_full(self):
        self.assertEqual(
            format_batch_summary(10, 10, 0, elapsed_s=128, extra="WebP 6.4 MB"),
            "Batch done: 10/10 rendered · 0 failed · 2m 08s · WebP 6.4 MB")

    def test_without_elapsed_and_extra(self):
        self.assertEqual(format_batch_summary(3, 5, 2), "Batch done: 3/5 rendered · 2 failed")

    def test_elapsed_variants(self):
        self.assertEqual(format_batch_summary(1, 1, 0, elapsed_s=45),
                         "Batch done: 1/1 rendered · 0 failed · 45s")
        self.assertEqual(format_batch_summary(1, 1, 0, elapsed_s=3725),
                         "Batch done: 1/1 rendered · 0 failed · 1h 02m")
        self.assertTrue(format_batch_summary(0, 0, 0, extra="").endswith("0 failed"))


if __name__ == "__main__":
    unittest.main()
