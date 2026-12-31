# EXPERIMENT_LOG — MangaBD Experimental যাত্রা

> সংক্ষিপ্ত লগ: `mangabd-experimental` (Step 1–3) → `mangabd-experimental-2` (Experiment 1–3)।
> প্রতিটি ধাপ pure-stdlib মডিউল + unittest দিয়ে যাচাই করা; `main` (`7cd5c85`) অপরিবর্তিত।

## ধাপসমূহ

| ধাপ | কমিট | কী করা হলো |
|---|---|---|
| Step 1 | `23d905d` | Dead-code cleanup: 29 → 24 cells (−2,854 lines); idx14/17/19/22/27 removed, idx20-তে `qa_validate_bengali` inline |
| Step 2 | `54971d1` | `mangabd/dataset.py`: JSONL collector (SHA-256 dedupe, atomic append) + Studio **Dataset (.jsonl)** বোতাম + ১-লাইনের **Batch Summary** |
| Step 3 | `4d5181f` | `mangabd/text.py` (canonical text helpers) + `mangabd/zipio.py` (atomic ZIP) + `tests/verify_notebook.py` হেলথ চেক + Bengali README |
| Experiment 1 | `cbd7d14` | `mangabd/typeset.py`: curved-bubble contour typesetting — oval profile wrap স্কোর **83.12** বনাম flat greedy **−12.47** (একই oval bubble-এ); Studio-তে opt-in `ENABLE_CONTOUR_TYPESET=True` |
| Experiment 2 | `bb7616c` | `mangabd/qa_gate.py`: pre-export quality gate — `untranslated_english`, `empty_bubble`, `leaked_som_tag`, `repetition_collapse`, `duplicate_consecutive`, `overflow_risk` অডিট + Studio-তে `QA Gate:` সামারি |
| Experiment 3 | `dd2f314` | `mangabd/cache.py`: smart render hash — পেজ-প্রতি SHA-256 (bbox/text/style/font/ink/shape + opts); ১ অক্ষর বদলালে শুধু সেই পেজ dirty, বাকি skip |
| Experiment 4 | `de0c523` | `mangabd/reading_order.py` (panel + tier grouping, RTL/LTR) + `mangabd/glossary.py` (term extraction, prompt block, consistency audit) |
| Experiment 5 | (এই কমিট) | Full live integration: shim-এ `mangabd` auto-bootstrap (Colab clone fallback) + Studio-তে smart render cache (`SMART_RENDER_CACHE`) + glossary/reading-order QA |

## Experiment 4 — Reading Order & Glossary

- `mangabd/reading_order.py`: `panel_id` থাকলে panel-প্রথম গ্রুপিং, নাহলে vertical-overlap **tier** গ্রুপিং (naive y-sort নয়); tier-এর ভেতরে center-x অনুযায়ী RTL (manga) / LTR (manhwa); tall strip (`height > width*2`) heuristic-এ `ltr`।
- `mangabd/glossary.py`: recurring honorific (`-kun`/`-chan`/…) ও capitalized phrase extraction, token-efficient `Keep these terms consistent: …` prompt block, source-এ term থাকলেও Bengali-তে expected rendering না থাকলে `glossary_mismatch` issue (qa_gate আকারের dict), atomic JSON load/save।
- Notebook-এ এখনো wiring হয়নি — এই ধাপে শুধু মডিউল + টেস্ট (পরের ধাপে Studio/SoM prompt-এ সংযোগ)।

## Experiment 5 — Full Live Integration

- **Auto-bootstrap (shim, idx0):** Colab-এ `mangabd` importable না হলে shallow-clone (`-b mangabd-experimental-2`) করে `/content/MangaBD-` এর `sys.path`-এ বসায় — GitHub থেকে সরাসরি নোটবুক খুললে `No module named 'mangabd.qa_gate'` আর হবে না; offline/non-Colab-এ try/except fallback (Studio inline fallback-ই চলবে)।
- **Smart Render Cache (Studio `on_final`):** render-এর আগে `plan_pages_to_render` দিয়ে dirty/skipped পেজ ঠিক হয়; skipped পেজ `force_render=False`-এ cache-hit হয়, dirty পেজের `render` stage reset হয়; শেষে `Smart Cache: X rendered, Y skipped (unchanged)` প্রিন্ট হয় এবং শুধু cleanly-rendered পেজের hash `<session_dir>/render_cache.json`-এ অ্যাটমিক সেভ হয়। `SMART_RENDER_CACHE=False` করলে আগের full-render আচরণই ফিরে আসে।
- **Glossary + Reading Order QA:** `<session_dir>/glossary.json` থাকলে `audit_glossary_consistency` চলবে (mismatch থাকলে প্রথম ৫টি প্রিন্ট); QA রিপোর্টের row order এখন `detect_likely_direction` + `sort_regions_reading_order` অনুযায়ী — issue নম্বর আসল manga (RTL) / manhwa (LTR) পড়ার ক্রমেই আসবে।

## Colab-এ যাচাইয়ের চেকলিস্ট (৬টি)

- [ ] **Fresh full run:** Upload → 1-Pass SoM → Apply Translation → Inpaint + Render — console-এ `Batch done: N/N rendered · …` আর তারপর `QA Gate: …` দুটো লাইনই দেখা যায়, কোনো `Render failed` নেই।
- [ ] **Contour দেখা:** একটি bubble পেজে oval বাবলে লেখা বাবলের আকৃতি মেনে বসেছে কি না; title/sfx অঞ্চল rect-ই আছে কি না (`ENABLE_CONTOUR_TYPESET` toggle করে তুলনা করুন)।
- [ ] **Dataset export:** Studio-র **Dataset (.jsonl)** বোতামে ক্লিক — `dataset_<session>.jsonl` ডাউনলোড হয়, প্রতিটি লাইন valid JSON, duplicate pairs নেই; দ্বিতীয়বার ক্লিক করলে `+0 new` দেখায়।
- [ ] **QA gate দৃশ্যতা:** ইচ্ছাকৃতভাবে একটি English-only অনুবাদ রেখে render করুন — `QA Gate:` সামারিতে সঠিক page/region-এ `untranslated_english` দেখা যায় কি না।
- [ ] **Smart Cache second run:** একই চ্যাপ্টার আবার Inpaint + Render করুন কোনো বদল ছাড়া — `Smart Cache: 0 rendered, N skipped (unchanged)` দেখা যায় কি না; তারপর ১টি বাবলের অনুবাদ বদলে আবার চালান — শুধু সেই পেজ re-render হয় কি না।
- [ ] **Glossary + reading order:** `<session_dir>/glossary.json`-এ একটি term দিয়ে render করুন — ভুল rendering-এ `glossary_mismatch` লাইন আসে কি না এবং QA issue-গুলো সঠিক RTL/LTR ক্রমে সাজানো কি না।

> নোট: `cache.py` Experiment 5-এ Studio `on_final`-এ ওয়ার্ড করা হয়েছে (নিচের চেকলিস্টের ৫ নম্বর আইটেমে যাচাই) — `render_page` নিজে অপরিবর্তিত, skip হয় canonical cache-hit পথেই।
