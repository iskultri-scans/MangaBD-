"""Canonical text helpers (pure stdlib).

SoM metadata-tag stripping, Bengali detection/validation, and
(source, bengali) pair normalization shared by the dataset collector.
"""
import re

_TAG_RE = re.compile(r"\s*\[[^\[\]]*[|/][^\[\]]*\]\s*$")
_WS_RE = re.compile(r"\s+")
_MARKERS = {
    "[EMPTY]",
    "[OCR_FAILED]",
    "[SFX]",
    "[SKIP:OCR_FAILED]",
    "[TRANS_FAILED]",
    "[UNTRANSLATED]",
    "nan",
}


def strip_som_metadata_tags(text):
    """Strip trailing/standalone SoM metadata tags like ``[শিরোনাম|দৃঢ়]``.

    Only trailing bracket groups containing ``|`` or ``/`` are removed
    (repeatedly, so stacked tags go too); normal dialogue, punctuation
    and non-tag brackets are preserved. Standalone tag-only text
    becomes ``""``. Never raises.
    """
    try:
        t = str(text or "")
        while True:
            u = _TAG_RE.sub("", t).strip()
            if u == t:
                return t
            t = u
    except Exception:
        return str(text or "")


def is_bengali_text(text):
    """True when the text contains at least one Bengali character."""
    return any("\u0980" <= ch <= "\u09ff" for ch in str(text or ""))


def validate_bengali_line(text):
    """True for a usable translated line: non-empty after stripping any
    leaked SoM tags, not a special marker, and containing Bengali."""
    t = strip_som_metadata_tags(str(text or "")).strip()
    if not t:
        return False
    if t in _MARKERS:
        return False
    return is_bengali_text(t)


def normalize_pair_key(source, bengali):
    """Normalized (source, bengali) dedupe key: SoM tags stripped and
    whitespace collapsed on both sides."""
    return (
        _WS_RE.sub(" ", strip_som_metadata_tags(str(source or ""))).strip(),
        _WS_RE.sub(" ", strip_som_metadata_tags(str(bengali or ""))).strip(),
    )
