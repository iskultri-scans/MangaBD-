"""Unit tests for mangabd.glossary (pure stdlib)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mangabd.glossary import (
    audit_glossary_consistency,
    extract_candidate_terms,
    format_glossary_prompt_block,
    load_glossary,
    normalize_term,
    save_glossary,
)


class TestNormalizeTerm(unittest.TestCase):
    def test_strips_and_lowercases(self):
        self.assertEqual(normalize_term("  Kirito-Kun! "), "kirito-kun")
        self.assertEqual(normalize_term("'Black  Sword'"), "black sword")
        self.assertEqual(normalize_term(""), "")
        self.assertEqual(normalize_term(None), "")


class TestExtractCandidates(unittest.TestCase):
    ROWS = [
        {"original_text": "Kirito-kun, welcome to the Black Sword Guild!", "translated_text": "স্বাগতম"},
        {"original_text": "Thank you, Kirito-kun. The Hunter arrived.", "translated_text": "ধন্যবাদ"},
        {"original_text": "The Black Sword Guild needs a Hunter today.", "translated_text": "আজ দরকার"},
        {"original_text": "A quiet ordinary day passes by.", "translated_text": "একটি দিন"},
    ]

    def test_recurring_honorific_and_phrases(self):
        cands = extract_candidate_terms(self.ROWS, min_count=2)
        by_norm = {c["normalized"]: c["count"] for c in cands}
        self.assertEqual(by_norm.get("kirito-kun"), 2)
        self.assertEqual(by_norm.get("black sword guild"), 2)
        self.assertEqual(by_norm.get("hunter"), 2)
        # sorted by count desc
        counts = [c["count"] for c in cands]
        self.assertEqual(counts, sorted(counts, reverse=True))
        for c in cands:
            self.assertEqual(set(c.keys()), {"term", "count", "normalized"})

    def test_min_count_filters(self):
        cands = extract_candidate_terms(self.ROWS, min_count=3)
        self.assertTrue(all(c["count"] >= 3 for c in cands))
        self.assertEqual(extract_candidate_terms([], min_count=1), [])


class TestPromptBlock(unittest.TestCase):
    def test_format_and_truncation(self):
        glossary = {"Kirito": "কিরিতো", "Guild": "গিল্ড", "Hunter": "হান্টার"}
        block = format_glossary_prompt_block(glossary)
        self.assertTrue(block.startswith("Keep these terms consistent: "))
        self.assertIn("Kirito = কিরিতো", block)
        self.assertIn("Guild = গিল্ড", block)
        one = format_glossary_prompt_block(glossary, max_terms=1)
        self.assertIn("(+2 more)", one)
        self.assertEqual(one.count("="), 1)

    def test_empty(self):
        self.assertEqual(format_glossary_prompt_block({}), "")
        self.assertEqual(format_glossary_prompt_block(None), "")


class TestAuditConsistency(unittest.TestCase):
    GLOSSARY = {"Kirito": "কিরিতো", "Guild": "গিল্ড"}

    def test_correct_rendering_passes(self):
        rows = [{"original_text": "Kirito smiled at the Guild", "translated_text": "কিরিতো গিল্ডের দিকে হাসল",
                 "page_id": "01.jpg", "id": 1}]
        self.assertEqual(audit_glossary_consistency(rows, self.GLOSSARY), [])

    def test_wrong_rendering_flagged_with_qa_shape(self):
        rows = [{"original_text": "Kirito smiled", "translated_text": "সে হাসল",
                 "page_id": "01.jpg", "id": 4}]
        issues = audit_glossary_consistency(rows, self.GLOSSARY)
        self.assertEqual(len(issues), 1)
        issue = issues[0]
        self.assertEqual(set(issue.keys()), {"code", "severity", "page", "region", "detail"})
        self.assertEqual(issue["code"], "glossary_mismatch")
        self.assertEqual(issue["severity"], "warning")
        self.assertEqual(issue["page"], "01.jpg")
        self.assertEqual(issue["region"], 4)
        self.assertIn("Kirito", issue["detail"])

    def test_term_absent_from_source_no_issue(self):
        rows = [{"original_text": "A quiet day", "translated_text": "একটি শান্ত দিন",
                 "page_id": "01.jpg", "id": 1}]
        self.assertEqual(audit_glossary_consistency(rows, self.GLOSSARY), [])
        self.assertEqual(audit_glossary_consistency(rows, {}), [])


class TestPersistence(unittest.TestCase):
    def test_atomic_roundtrip_and_tolerance(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "sub" / "glossary.json"
            data = {"Kirito": "কিরিতো", "Guild": "গিল্ড"}
            out = save_glossary(path, data)
            self.assertEqual(Path(out), path)
            self.assertEqual(load_glossary(path), data)
            leftovers = [p.name for p in path.parent.iterdir() if ".tmp" in p.name]
            self.assertEqual(leftovers, [])
            self.assertEqual(load_glossary(Path(td) / "missing.json"), {})
            bad = Path(td) / "bad.json"
            bad.write_text("NOT-JSON{{{", encoding="utf-8")
            self.assertEqual(load_glossary(bad), {})
            bad.write_text(json.dumps(["not", "a", "dict"]), encoding="utf-8")
            self.assertEqual(load_glossary(bad), {})


if __name__ == "__main__":
    unittest.main()
