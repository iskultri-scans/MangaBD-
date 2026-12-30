"""Character & terminology consistency glossary (pure stdlib).

Extracts recurring proper-noun/honorific candidates from source rows,
formats them as a compact prompt block for AI/SoM translation, audits
rows for glossary violations, and persists glossaries atomically.
Issue dicts match ``mangabd.qa_gate``'s shape.
"""
import json
import os
import re
import string
import tempfile
from pathlib import Path

from .text import normalize_pair_key

_HONORIFIC_RE = re.compile(
    r"[A-Za-z][A-Za-z'\-]*(?:-kun|-chan|-san|-sama|-sensei|-senpai)\b", re.IGNORECASE)
_PHRASE_RE = re.compile(r"[A-Z][a-zA-Z']+(?:\s+[A-Z][a-zA-Z']+)*")
_KNOWN_WORDS = {
    "guild", "hunter", "dungeon", "quest", "sword", "magic", "tower",
    "slayer", "party", "master", "lord", "king", "queen", "princess",
    "prince", "dragon", "hero", "villain", "academy", "school",
}


def normalize_term(term):
    """Normalize a glossary term for matching: strip surrounding
    whitespace/punctuation, collapse internal whitespace, lowercase."""
    t = str(term or "").strip().lower().strip(string.punctuation + " \t\r\n")
    return " ".join(t.split())


def _source_of(row):
    return str(row.get("original_text") or row.get("source") or "")


def _bengali_of(row):
    return str(row.get("translated_text") or row.get("bengali") or "")


def extract_candidate_terms(rows, min_count=2):
    """Recurring proper-noun/honorific candidates across rows.

    Finds honorific tokens (``-kun``/``-chan``/…), capitalized phrases,
    and known fantasy vocabulary; counts each normalized term once per
    row. Returns ``[{"term", "count", "normalized"}, ...]`` sorted by
    count (desc) then term, filtered to ``count >= min_count``.
    """
    counts = {}
    display = {}
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        text = _source_of(row)
        if not text.strip():
            continue
        found = {}
        for m in _HONORIFIC_RE.finditer(text):
            found[normalize_term(m.group(0))] = m.group(0)
        for m in _PHRASE_RE.finditer(text):
            phrase = m.group(0).strip()
            # single capitalized words at sentence starts are weak signals;
            # keep multi-word phrases and honorifics, plus known words below.
            # Drop a leading article so "The Black Sword Guild" and
            # "the Black Sword Guild" share one normalized key.
            _parts = phrase.split()
            if len(_parts) > 1 and _parts[0].lower() in ("the", "a", "an"):
                phrase = " ".join(_parts[1:])
            if " " in phrase:
                found.setdefault(normalize_term(phrase), phrase)
        for token in re.findall(r"[A-Za-z][A-Za-z'\-]*", text):
            key = normalize_term(token)
            if key in _KNOWN_WORDS:
                found.setdefault(key, token)
        for key, disp in found.items():
            if not key:
                continue
            counts[key] = counts.get(key, 0) + 1
            display.setdefault(key, disp)
    out = [{"term": display[k], "count": c, "normalized": k}
           for k, c in counts.items() if c >= max(1, int(min_count or 1))]
    out.sort(key=lambda d: (-d["count"], d["normalized"]))
    return out


def format_glossary_prompt_block(glossary_dict, max_terms=40):
    """Compact prompt-ready glossary block: ``Keep these terms
    consistent: Term = রেন্ডারিং; …`` (terms sorted by normalized form,
    truncated past ``max_terms`` with a ``(+N more)`` suffix). Empty
    glossary returns ``""``.
    """
    if not isinstance(glossary_dict, dict) or not glossary_dict:
        return ""
    items = [(str(k), str(v)) for k, v in glossary_dict.items()
             if str(k).strip() and str(v or "").strip()]
    if not items:
        return ""
    items.sort(key=lambda kv: normalize_term(kv[0]))
    limit = max(0, int(max_terms or 0))
    shown = items[:limit] if limit else items
    parts = [f"{src.strip()} = {dst.strip()}" for src, dst in shown]
    block = "Keep these terms consistent: " + "; ".join(parts)
    remaining = len(items) - len(shown)
    if remaining > 0:
        block += f" (+{remaining} more)"
    return block


def audit_glossary_consistency(rows, glossary_dict):
    """Flag rows whose source mentions a glossary term but whose
    Bengali rendering lacks the expected term. Returns qa_gate-shaped
    issue dicts with code ``glossary_mismatch`` (severity ``warning``).
    """
    if not isinstance(glossary_dict, dict) or not glossary_dict:
        return []
    terms = [(str(k), normalize_term(k), normalize_term(v))
             for k, v in glossary_dict.items() if str(k).strip() and str(v or "").strip()]
    issues = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        source_norm, bengali_norm = normalize_pair_key(_source_of(row), _bengali_of(row))
        page = str(row.get("page_id") or row.get("page") or "")
        region = row.get("id", row.get("region_id", ""))
        for term, term_norm, expected_norm in terms:
            if term_norm and term_norm in source_norm.lower() \
                    and expected_norm and expected_norm not in bengali_norm.lower():
                issues.append({
                    "code": "glossary_mismatch",
                    "severity": "warning",
                    "page": page,
                    "region": region,
                    "detail": f"term '{term.strip()}' should be '{expected_norm}'",
                })
    return issues


def load_glossary(path):
    """Load a glossary JSON dict; missing/corrupt/non-dict → ``{}``."""
    try:
        p = Path(path)
        if not p.is_file():
            return {}
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_glossary(path, data):
    """Atomically write the glossary JSON (temp file + os.replace)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", suffix=".json.tmp", dir=str(p.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(dict(data or {}), fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(str(tmp), str(p))
    except Exception:
        try:
            tmp.unlink()
        except Exception:
            pass
        raise
    return p
