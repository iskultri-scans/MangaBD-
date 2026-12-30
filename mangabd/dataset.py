"""Clean translation-pair dataset collection (pure stdlib).

Builds deduplicated (source, bengali) records from pipeline translation
rows and appends them to a JSONL dataset file atomically. Used by the
Control Studio Dataset (.jsonl) export and by offline dataset builds.
"""
import hashlib
import json
import os
import re
from pathlib import Path

_TAG_RE = re.compile(r"\s*\[[^\[\]]*[|/][^\[\]]*\]\s*$")
_WS_RE = re.compile(r"\s+")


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


def _norm(text):
    return _WS_RE.sub(" ", str(text or "")).strip()


def _has_bengali(text):
    return any("\u0980" <= ch <= "\u09ff" for ch in str(text or ""))


def _pair_id(source, bengali):
    return hashlib.sha256(f"{source}\n{bengali}".encode("utf-8")).hexdigest()[:16]


def build_dataset_records(rows, chapter_label=""):
    """Clean translation rows into deduplicated dataset records.

    Each input row may carry ``original_text``/``source``,
    ``translated_text``/``bengali``, ``style_tag``, ``emotion``,
    ``speaker_hint`` and ``page_id``/``page``. Rows that are empty,
    untranslated (non-Bengali or identical to source) are skipped;
    leaked SoM metadata tags are stripped; duplicates are removed on
    the normalized (source, bengali) pair (first occurrence wins).

    Returns dicts: {"id", "source", "bengali", "style_tag", "emotion",
    "speaker_hint", "page", "chapter"} — ``id`` is the first 16 hex
    chars of the pair's SHA-256.
    """
    records = []
    seen = set()
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        source = _norm(strip_som_metadata_tags(
            str(row.get("original_text") or row.get("source") or "")))
        bengali = _norm(strip_som_metadata_tags(
            str(row.get("translated_text") or row.get("bengali") or "")))
        if not source or not bengali:
            continue
        if not _has_bengali(bengali):
            continue
        if bengali == source:
            continue
        digest = _pair_id(source, bengali)
        if digest in seen:
            continue
        seen.add(digest)
        records.append({
            "id": digest,
            "source": source,
            "bengali": bengali,
            "style_tag": str(row.get("style_tag") or "").strip(),
            "emotion": str(row.get("emotion") or "").strip(),
            "speaker_hint": str(row.get("speaker_hint") or "").strip(),
            "page": str(row.get("page_id") or row.get("page") or ""),
            "chapter": str(chapter_label or ""),
        })
    return records


def append_dataset_jsonl(records, output_path):
    """Append only genuinely new records to a JSONL dataset file.

    Existing records are loaded leniently (malformed lines are kept in
    the file but ignored for dedupe/counts). Deduplication is by record
    ``id`` and by normalized (source, bengali) pair, so re-appending
    the same pairs from another chapter adds nothing. The write is
    atomic: full new content goes to a temp file in the same directory
    and is ``os.replace``d over the dataset.

    Returns ``(added_count, total_count)`` where total counts valid
    existing records plus newly added ones.
    """
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = ""
    existing_ids = set()
    existing_pairs = set()
    existing_valid = 0
    if path.exists():
        raw = path.read_text(encoding="utf-8", errors="ignore")
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if not isinstance(rec, dict):
                continue
            existing_valid += 1
            if rec.get("id"):
                existing_ids.add(str(rec["id"]))
            pair = (_norm(rec.get("source") or ""), _norm(rec.get("bengali") or ""))
            if pair[0] and pair[1]:
                existing_pairs.add(pair)
    new_records = []
    for rec in records or []:
        if not isinstance(rec, dict):
            continue
        rid = str(rec.get("id") or "")
        pair = (_norm(rec.get("source") or ""), _norm(rec.get("bengali") or ""))
        if (rid and rid in existing_ids) or pair in existing_pairs:
            continue
        new_records.append(rec)
        if rid:
            existing_ids.add(rid)
        existing_pairs.add(pair)
    text = raw
    if text and not text.endswith("\n"):
        text += "\n"
    text += "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in new_records)
    tmp = path.parent / (path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(str(tmp), str(path))
    return len(new_records), existing_valid + len(new_records)


def format_batch_summary(rendered, total, failed, elapsed_s=None, extra=""):
    """Crisp one-line batch status, e.g.
    ``Batch done: 10/10 rendered · 0 failed · 2m 08s · WebP 6.4 MB``.
    """
    rendered = max(0, int(rendered or 0))
    total = max(0, int(total or 0))
    failed = max(0, int(failed or 0))
    out = f"Batch done: {rendered}/{total} rendered · {failed} failed"
    if elapsed_s is not None:
        try:
            sec = int(round(float(elapsed_s)))
        except Exception:
            sec = None
        if sec is not None and sec >= 0:
            if sec >= 3600:
                h, rem = divmod(sec, 3600)
                m, _s = divmod(rem, 60)
                out += f" · {h}h {m:02d}m"
            elif sec >= 60:
                m, _s = divmod(sec, 60)
                out += f" · {m}m {_s:02d}s"
            else:
                out += f" · {sec}s"
    extra = str(extra or "").strip()
    if extra:
        out += f" · {extra}"
    return out
