"""Unit tests for mangabd.qa_gate (pure stdlib)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mangabd.qa_gate import audit_rows, check_region, format_qa_summary


def _row(src="Hello there friend", ben="হ্যালো বন্ধু", page="01.jpg", region=1, **kw):
    row = {"original_text": src, "translated_text": ben, "page_id": page, "id": region}
    row.update(kw)
    return row


class TestCheckRegion(unittest.TestCase):
    def test_clean_row_zero_issues(self):
        self.assertEqual(check_region(_row()), [])

    def test_untranslated_english(self):
        issues = check_region(_row(ben="Hello there friend"))
        codes = [i["code"] for i in issues]
        self.assertIn("untranslated_english", codes)
        issue = [i for i in issues if i["code"] == "untranslated_english"][0]
        self.assertEqual(issue["severity"], "error")
        self.assertEqual(issue["page"], "01.jpg")
        self.assertEqual(issue["region"], 1)
        self.assertEqual(set(issue.keys()), {"code", "severity", "page", "region", "detail"})

    def test_empty_bubble(self):
        issues = check_region(_row(ben=""))
        self.assertIn("empty_bubble", [i["code"] for i in issues])
        # SFX rows are exempt
        self.assertEqual(check_region(_row(ben="", style_tag="sfx")), [])

    def test_leaked_som_tag(self):
        issues = check_region(_row(ben="হ্যালো [স্বাভাবিক/দুঃখিত | নারী]"))
        codes = [i["code"] for i in issues]
        self.assertIn("leaked_som_tag", codes)
        self.assertEqual([i for i in issues if i["code"] == "leaked_som_tag"][0]["severity"], "warning")

    def test_repetition_collapse_tokens(self):
        issues = check_region(_row(ben="হ্যালো হ্যালো হ্যালো বন্ধু"))
        self.assertIn("repetition_collapse", [i["code"] for i in issues])

    def test_repetition_collapse_length(self):
        long_ben = "হ্যালো " * 30
        issues = check_region(_row(src="Short source text here ok fine then", ben=long_ben.strip()))
        self.assertIn("repetition_collapse", [i["code"] for i in issues])

    def test_overflow_risk(self):
        row = _row(ben="একটি খুব লম্বা বাংলা বাক্য যা এই ছোট বাবলের মধ্যে কিছুতেই আঁটবে না বন্ধু",
                   bbox=(0, 0, 80, 40), font_size=20)
        issues = check_region(row)
        self.assertIn("overflow_risk", [i["code"] for i in issues])
        self.assertEqual([i for i in issues if i["code"] == "overflow_risk"][0]["severity"], "warning")
        # no bbox/font_size -> no overflow flag
        self.assertNotIn("overflow_risk", [i["code"] for i in check_region(_row())])


class TestAuditRows(unittest.TestCase):
    def test_duplicate_consecutive(self):
        rows = [
            _row(ben="আমি তোমাকে ভালোবাসি বন্ধু", region=3),
            _row(ben="আমি তোমাকে ভালোবাসি বন্ধু", region=4),
            _row(ben="ভালো আছি ধন্যবাদ", region=5),
        ]
        rep = audit_rows(rows)
        codes = [i["code"] for i in rep["issues"]]
        self.assertEqual(codes.count("duplicate_consecutive"), 1)
        self.assertEqual(rep["issues"][0]["region"], 4)
        self.assertEqual(rep["total_regions"], 3)
        self.assertEqual(rep["clean_regions"], 2)
        self.assertEqual(rep["by_code"], {"duplicate_consecutive": 1})
        self.assertEqual(rep["by_page"], {"01.jpg": 1})
        self.assertAlmostEqual(rep["pass_rate"], 2 / 3, places=4)

    def test_duplicate_not_flagged_across_pages_or_short(self):
        rows = [
            _row(ben="আমি তোমাকে ভালোবাসি বন্ধু", page="01.jpg", region=1),
            _row(ben="আমি তোমাকে ভালোবাসি বন্ধু", page="02.jpg", region=1),
        ]
        self.assertEqual(audit_rows(rows)["issues"], [])

    def test_empty_list_clean(self):
        rep = audit_rows([])
        self.assertEqual(rep["total_regions"], 0)
        self.assertEqual(rep["clean_regions"], 0)
        self.assertEqual(rep["issues"], [])
        self.assertEqual(rep["pass_rate"], 1.0)
        summary = format_qa_summary(rep)
        self.assertIn("0/0 clean (100%)", summary)
        self.assertIn("0 issue(s)", summary)

    def test_mixed_counts(self):
        rows = [_row(ben=f"বাংলা বাক্য নম্বর {i} বন্ধু", region=i) for i in range(1, 21)]
        rows[3] = _row(ben="Hello untranslated", region=4)
        rep = audit_rows(rows)
        self.assertEqual(rep["clean_regions"], 19)
        self.assertAlmostEqual(rep["pass_rate"], 0.95, places=4)


class TestFormatSummary(unittest.TestCase):
    def test_example_shape(self):
        rows = [_row(ben=f"বাংলা বাক্য নম্বর {i} বন্ধু", region=i) for i in range(1, 21)]
        rows[3] = _row(ben="Hello untranslated", region=4)
        s = format_qa_summary(audit_rows(rows))
        self.assertTrue(s.startswith("QA Gate: 19/20 clean (95%) · 1 issue(s)"), s)
        self.assertIn("01.jpg #4 untranslated_english", s)

    def test_truncation(self):
        issues = [{"code": "empty_bubble", "severity": "error", "page": "01.jpg",
                   "region": i, "detail": "x"} for i in range(1, 9)]
        rep = {"total_regions": 10, "clean_regions": 2, "issues": issues,
               "by_code": {"empty_bubble": 8}, "by_page": {"01.jpg": 8}, "pass_rate": 0.2}
        s = format_qa_summary(rep, max_items=3)
        lines = s.splitlines()
        self.assertEqual(len(lines), 5)  # header + 3 items + "+5 more"
        self.assertIn("+5 more", lines[-1])
        s_all = format_qa_summary(rep, max_items=20)
        self.assertEqual(len(s_all.splitlines()), 9)

    def test_clean_summary_single_line(self):
        rep = audit_rows([_row()])
        s = format_qa_summary(rep)
        self.assertEqual(s, "QA Gate: 1/1 clean (100%) · 0 issue(s)")


if __name__ == "__main__":
    unittest.main()
