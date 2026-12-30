"""Unit tests for mangabd.text (pure stdlib)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mangabd.text import (
    is_bengali_text,
    normalize_pair_key,
    strip_som_metadata_tags,
    validate_bengali_line,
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


class TestBengaliDetection(unittest.TestCase):
    def test_is_bengali_text(self):
        self.assertTrue(is_bengali_text("হ্যালো"))
        self.assertTrue(is_bengali_text("Hello হ্যালো"))
        self.assertFalse(is_bengali_text("Hello world"))
        self.assertFalse(is_bengali_text(""))
        self.assertFalse(is_bengali_text(None))

    def test_validate_bengali_line(self):
        self.assertTrue(validate_bengali_line("হ্যালো বন্ধু"))
        self.assertTrue(validate_bengali_line("হ্যালো [স্বাভাবিক/দুঃখিত | নারী]"))
        self.assertFalse(validate_bengali_line(""))
        self.assertFalse(validate_bengali_line("   "))
        self.assertFalse(validate_bengali_line("Hello only"))
        self.assertFalse(validate_bengali_line("[EMPTY]"))
        self.assertFalse(validate_bengali_line("[স্বাভাবিক/দুঃখিত]"))
        self.assertFalse(validate_bengali_line(None))


class TestNormalizePairKey(unittest.TestCase):
    def test_strips_and_collapses(self):
        self.assertEqual(
            normalize_pair_key("  Hello   [SHOUT|angry]  ", "হ্যালো [স্বাভাবিক/দুঃখিত]  "),
            ("Hello", "হ্যালো"))

    def test_returns_tuple_of_clean_strings(self):
        key = normalize_pair_key("a  b", "ক  খ")
        self.assertIsInstance(key, tuple)
        self.assertEqual(key, ("a b", "ক খ"))


if __name__ == "__main__":
    unittest.main()
