# MangaBD V12

**EN/JP মাঙ্গা ও ম্যানহোয়া → স্বাভাবিক বাংলায় স্ক্যানলেশন — এক নোটবুকেই সম্পূর্ণ পাইপলাইন, সাথে LipiManga Studio-র জন্য লেয়ার্ড `.lipi` প্রোজেক্ট ও ওয়েবের জন্য কমপ্যাক্ট ZIP।**

![Python / Colab](https://img.shields.io/badge/Python%20%2F%20Colab-3.13-blue)
![Bengali HarfBuzz](https://img.shields.io/badge/Bengali-HarfBuzz%20Shaping-2ea44f)
![SoM VLM](https://img.shields.io/badge/SoM%20VLM-Qwen3--VL--8B-instruct-8957e5)
![LipiManga](https://img.shields.io/badge/Export-.lipi%20LipiManga%20Studio-f778ba)
![Dark Web UI](https://img.shields.io/badge/Web%20UI-Dark%20SVG%20Mobile-334155)

MangaBD V12 একটি সিঙ্গল-নোটবুক বাংলা অনুবাদ পাইপলাইন। পেজ আপলোড করার পর এটি বাবল/টেক্সট অঞ্চল শনাক্ত করে, লোকাল OCR অথবা VLM দিয়ে OCR + আবেগ/স্টাইল/স্পিকার ট্যাগ বের করে, বাংলা অনুবাদ বসায় (ম্যানুয়াল copy-paste, OpenRouter অটো-ট্রান্সলেট, অথবা `ai_text_export.txt` ওয়ার্কফ্লো), স্মার্ট মাস্ক দিয়ে পরিষ্কার করে (`LaMa` ইনপেইন্টিং), LipiManga Studio-র ফন্ট অনুযায়ী HarfBuzz শেপিংসহ বাংলা রেন্ডার করে — এবং শেষে `.lipi` লেয়ার্ড প্রোজেক্ট, সাইডকার ও কমপ্যাক্ট WebP/JPEG/PNG ZIP এক্সপোর্ট দেয়।

---

## মূল ফিচারসমূহ

| ফিচার | বিবরণ |
|---|---|
| ডিটেকশন | `RT-DETR v2` প্রাইমারি + `CTD` ফলব্যাক (`ctd_detection_size=1024`), রিডিং-অর্ডার সর্টিং, প্যারেন্ট বাবল অ্যাসাইনমেন্ট |
| ক্লিন মাস্ক | Smart Color Mask (`LAB` বর্ডার-রিং মডেল) + Bubble Border Guard (বাবল আউটলাইন সুরক্ষা) + Soft Inpaint Feathering — স্কাই/ক্রেডিট/কভারে ভুয়া বক্স আঁকে না |
| `1-Pass Detect + SoM` | `Qwen3-VL-8B` (`qwen3-vl:8b-instruct`, ডিফল্ট) দিয়ে এক ধাপে ডিটেকশন + OCR + কনটেক্সট; লম্বা ম্যানহোয়া স্ট্রিপের জন্য **vertical overlapping chunking**; anti-hallucination ও **repetition-collapse guard**; ব্যর্থ পেজে রিট্রাই |
| ইনপেইন্টিং | `LaMa Large` — ওয়ার্ম-আপের পর প্রায় `~1.1s/page` |
| বাংলা রেন্ডার | HarfBuzz শেপিং (যুক্তাক্ষর/কার ভাঙে না) — ডাইরেক্ট রেন্ডার সবসময় অরিজিনাল **Noto Sans Bengali** Regular/Bold ব্যবহার করে; ৬টি LipiManga Studio ফন্ট পরিবার (`LIPI_STYLE_FONT_MAP`) শুধু `.lipi` এক্সপোর্টে এম্বেড হয় |
| ডুয়াল UI সিস্টেম | (১) মূল Colab **Control Studio** (`ipywidgets`, Cell 25) আর (২) Cloudflare দিয়ে প্রকাশিত **Dark SVG Mobile Web App** (`web_ui/`, Cell 28 লঞ্চার) |
| ডেটাসেট সংগ্রহ | **Dataset (.jsonl)** স্টুডিও এক্সপোর্ট — পরিষ্কার, ডিডুপ করা translation pairs (`mangabd/dataset.py`, SHA-256 dedupe); প্রতিটি ব্যাচ শেষে ১-লাইনের **Batch Summary** |
| ওয়াটারমার্ক | নন-ডেস্ট্রাকটিভ Telegram ওয়াটারমার্ক — শুধু এক্সপোর্ট-টাইম PNG/WebP/JPEG ZIP-এ, অরিজিনাল ও `.lipi` লেয়ারে কখনোই নয় |
| এক্সপোর্ট স্যুট | `.lipi` (`per_region` clean layers, LipiManga Studio), `Single-Page .LIPI`, `.lipi.json` Sidecars, `WebP q88` / `JPEG q90` / `PNG` ZIP |

---

## রিপোজিটরি স্ট্রাকচার

```text
MangaBD-/
├── MangaBD_V12.ipynb                 # মূল পাইপলাইন নোটবুক (Colab #1): 24 cells (trimmed experimental)
├── MangaBD_VLM_Server_Colab.ipynb    # SoM VLM সার্ভার নোটবুক (Colab #2): Ollama + Cloudflare টানেল
├── README.md                         # এই ডকুমেন্টেশন
├── web_ui/
│   ├── app.py                        # FastAPI ব্যাকএন্ড (থিন র‍্যাপার; routes নিচে)
│   └── index.html                    # ডার্ক SVG-only মোবাইল ওয়েব অ্যাপ
├── mangabd/                          # pure-stdlib প্যাকেজ (কোনো ভারী import নেই)
│   ├── text.py                       # SoM ট্যাগ স্ট্রিপ, বাংলা যাচাই, pair normalization
│   ├── dataset.py                    # JSONL ডেটাসেট সংগ্রহ + ব্যাচ সামারি
│   └── zipio.py                      # অ্যাটমিক ZIP পাবলিশিং (temp + CRC + replace)
├── tests/
│   ├── verify_notebook.py            # ২-সেকেন্ড হেলথ চেক (JSON/AST/emoji/drift)
│   ├── test_text.py                  # mangabd.text ইউনিট টেস্ট
│   ├── test_dataset.py               # mangabd.dataset ইউনিট টেস্ট
│   └── test_zipio.py                 # mangabd.zipio ইউনিট টেস্ট
├── assets/
│   └── fonts/
│       ├── NotoSansJP[wght].ttf      # ভেন্ডর করা JP ফলব্যাক ফন্ট
│       └── OFL-NotoSansJP.txt
└── models/                           # ~139 MB ভেন্ডর করা লোকাল OCR ওজন
    ├── kellenok/
    │   ├── det/manga_det_v0.2.onnx
    │   ├── rec/manga_rec_v0.2.onnx
    │   └── ppocrv6_dict.txt
    └── baberu/
        ├── onnx/vision_int4.onnx
        ├── onnx/decoder_prefill_int8.onnx
        ├── onnx/decoder_step_int8.onnx
        └── tokenizer/{tokenizer_config.json, vocab.json}
```

> বাংলা স্টাইল ফন্টগুলো (`assets/fonts/`-এ) রিপোতে বাল্ক আকারে রাখা হয় না — প্রথম রেন্ডারে Colab-এ অটো-ডাউনলোড হয়ে ডিস্কে ক্যাশ হয় (বিস্তারিত: ফন্ট ম্যাপিং টেবিল)।

---

## ধাপে ধাপে চালু করার গাইড (Quick Start — Google Colab)

### A) Colab #2 — VLM সার্ভার (`MangaBD_VLM_Server_Colab.ipynb`)

আলাদা একটি **T4 GPU** রানটাইমে সেলগুলো উপর থেকে নিচে চালান, আর এই রানটাইমটি Colab #1 থেকে SoM কল চলাকালীন জীবিত রাখুন:

1. **GPU চেক** — `nvidia-smi` ও CUDA যাচাই (T4 GPU runtime বেছে নিন)।
2. **ইনস্টল** — `zstd` + সর্বশেষ `ollama` (≥ 0.12.7) + `cloudflared`।
3. **সার্ভার + মডেল** — `ollama serve` (`OLLAMA_KEEP_ALIVE=-1`: মডেল VRAM-এ পিন থাকে) ও `qwen3-vl:8b-instruct` পুল; প্রথম ভিশন রিকোয়েস্ট দিয়ে অটো ওয়ার্ম-আপ।
4. **Cloudflare টানেল** — `trycloudflare.com` URL-এর **Copy Card** পাবেন; URL-টিই Colab #1-এ বসবে।
5. **হেলথ চেক** — localhost ও পাবলিক টানেল দুটোতেই `/v1/models` প্রোব।
6. **মনিটর** — প্রতি `5s`-এ হেলথ পিং করে একটাই কমপ্যাক্ট স্ট্যাটাস কার্ড আপডেট করে (থামাতে Stop/Ctrl-C; Ollama ও টানেল ব্যাকগ্রাউন্ডে চলতেই থাকে)।

নোট:
- ডিফল্ট ট্যাগ: `qwen3-vl:8b-instruct`। ফলব্যাক ট্যাগ: `qwen3-vl:8b` (লাইব্রেরি ট্যাগ)। আগের ডিফল্ট `hf.co/unsloth/Qwen3.5-9B-GGUF:UD-Q4_K_XL` বিকল্প হিসেবে কমেন্টে রাখা আছে।
- Ollama ছাড়াও SoM এন্ডপয়েন্ট যেকোনো OpenAI-কম্প্যাটিবল `/v1` হতে পারে — যেমন Google AI Studio-র Gemini API (ফ্রি টিয়ার) URL + key + মডেল বসিয়ে সরাসরি ব্যবহার করা যায়।

### B) Colab #1 — মূল নোটবুক (`MangaBD_V12.ipynb`)

রানটাইমে সেলগুলো উপর থেকে নিচে চালান। পরিচালনার দুটি উপায়:

**Option 1 — In-Colab Control Studio (Cell 25):** নিচের ধাপগুলো অনুসরণ করুন — STEP 0 (OpenRouter key, ঐচ্ছিক) → STEP 1–2 (Upload + OCR) → STEP 3 (Translation: copy-paste / OpenRouter / SoM) → STEP 4 (Render) → STEP 5 (Download) → Session / Danger Zone / Live Console।

**Option 2 — Cloudflare Mobile Dark Web App (Cell 28 লঞ্চার):** শেষ সেলটি (Cell 28) চালালে `web_ui/` পাওয়া না গেলে অটো-ক্লোন হয়, `cloudflared` না থাকলে অটো-ইনস্টল হয়, এবং Python 3.13-এ `uvicorn` ক্র্যাশ এড়াতে ম্যানুয়াল `asyncio` লুপে সার্ভার চলে। প্রিন্ট করা লিংক/কার্ড থেকে মোবাইল ব্রাউজারে খুলুন।

### C) প্রতিদিনের কাজের নিয়ম (Step 1 → Step 2 → Step 3)

1. **Upload** — পেজগুলো আপলোড করুন (নতুন ছবি একই ফাইলের নামে আপলোড করলে পেজটি অটো-রিপ্লেস হয়; নতুন চ্যাপ্টারের জন্য **New Session** চাপুন)।
2. **Step 1 — Detect & OCR / SoM:** `Detect + OCR` (লোকাল), অথবা `1-Pass Detect + SoM` (VLM), ব্যর্থ পেজে `Retry Failed`।
3. **Step 2 — Translation:** `Copy AI Payload`-এ ১-ট্যাপে ক্লিপবোর্ডে কপি → যেকোনো AI অ্যাপে পেস্ট করে অনুবাদ → `Paste` + `Apply Translation`। বিকল্প: `Download ai_text_export.txt` ফাইল-ওয়ার্কফ্লো, অথবা Advanced Settings-এ ইঞ্জিন `OpenRouter` করে `Auto Translate`।
4. **Step 3 — Inpaint & Render** (অথবা এক ধাপে `Run Full Pipeline`; ম্যানুয়াল ইঞ্জিন হলে পাইপলাইন Step 2-এর জন্য থামবে)। শেষে ১-লাইনের **Batch Summary** দেখাবে (যেমন `Batch done: 10/10 rendered · 0 failed · 2m 08s`)।
5. **Preview Lightbox** — পেজ ধরে ধরে দেখুন, ভুল থাকলে Single-Page `.LIPI` ফিক্স করুন।
6. **Export** — প্রকাশের জন্য `WebP`/`JPEG` ZIP, আর্কাইভের জন্য `.lipi` / `PNG`; ডেটাসেটের জন্য স্টুডিওর **Dataset (.jsonl)** বোতাম।

---

## ফন্ট ম্যাপিং টেবিল (`LIPI_STYLE_FONT_MAP`)

এই ম্যাপিংটি **`.lipi` এক্সপোর্টে** ব্যবহৃত হয় (LipiManga Studio-তে প্রতিটি স্টাইল তার নিজের ফন্টে দেখায়)। ডাইরেক্ট Colab রেন্ডার এগুলো ব্যবহার করে **না** — ওটা সবসময় অরিজিনাল config **Noto Sans Bengali** Regular/Bold ব্যবহার করে (সবচেয়ে ক্রিস্প ফলাফলের জন্য); `style_tag` প্যারামিটার শুধু signature-সামঞ্জস্যের জন্য accepted থাকে।

| `style_tag` | Font Family | Weight | Style | Scale |
|---|---|---|---|---|
| `shout` | Alkatra | 700 | normal | 1.08 |
| `thought` | Tiro Bangla | 400 | italic | 1.00 |
| `whisper` | Noto Sans Bengali | 400 | normal | 0.88 |
| `narration` | Noto Serif Bengali | 600 | normal | 1.00 |
| `sfx` | Atma | 700 | normal | 1.05 |
| `title` | Galada | 400 | normal | 1.10 |
| `normal` | Noto Sans Bengali | 600 | normal | 1.00 |

অ্যালিয়াস: `narrator` → `narration`, `bubble` → `normal`। অজানা ট্যাগ → `normal` (Noto Sans Bengali)।

- `.lipi` এক্সপোর্ট স্টাইল ফ্যামিলির নাম এম্বেড করে; LipiManga Studio নিজে সেই ফন্ট লোড/ডাউনলোড করে।
- ডাইরেক্ট রেন্ডারের জন্য config **Noto Sans Bengali** Regular/Bold অপরিহার্য; ফাইল না পাওয়া গেলে রেন্ডার নিরাপদে PIL ডিফল্টে ফলব্যাক হয় (একবার loud WARN সহ) — রেন্ডার কখনো থামে না।

---

## গুরুত্বপূর্ণ কনফিগারেশন ও ফ্ল্যাগ রেফারেন্স

সব ফ্ল্যাগই shim সেল (Cell 1-এর আগে) থেকে দেখা যায়; ওয়েব অ্যাপের Advanced Studio Settings থেকেও এগুলো বদলানো যায়।

| ফ্ল্যাগ / সেটিং | ডিফল্ট | কাজ |
|---|---|---|
| `ENABLE_SOM_VLM` | `False` | SoM VLM কনটেক্সট (আবেগ/স্টাইল/স্পিকার ট্যাগ) চালু/বন্ধ |
| `SOM_SINGLE_PASS` | `False` | 1-Pass মোড: লোকাল OCR skip করে Detect + SoM এক ধাপে |
| `SOM_MODEL_NAME` | `qwen3-vl:8b-instruct` | Colab #2-এর সাথে হুবহু মেলাতে হবে |
| `NEW_SESSION` | নতুন সেশন (physical Cell 1) | প্রতিটি রানে fresh সেশন; আগের সেশন ডিস্কে থাকে, `RESUME LAST` দিয়ে ফেরা যায় |
| `SINGLE_COLAB_LOCAL_VLM` | `False` | একই Colab-এ VLM চালালে SoM/LaMa-র আগে GPU মেমরি ফ্রি করে |
| `LIPI_CLEAN_LAYER_MODE` | `"per_region"` | `.lipi` clean লেয়ার: পেজ-প্রতি রিজিয়ন-ক্রপ (`per_region`) অথবা লিগ্যাসি ফুল-পেজ (`single`) |
| `ENABLE_SMART_COLOR_MASK` | `True` | নন-বাবল অঞ্চলে LAB কালার মাস্ক |
| `ENABLE_BUBBLE_BORDER_GUARD` | `True` | বাবল/থটের ডার্ক আউটলাইন সুরক্ষা |
| `ENABLE_INPAINT_FEATHER` | `True` | ইনপেইন্টের নরম feathered কম্পোজিট (`INPAINT_FEATHER_SIGMA=2.5`) |
| `ENABLE_BOX_RESTORE` | `False` | পুরনো বক্স-বর্ডার রিস্টোর (ডিফল্টে বন্ধ — স্কাই/ক্রেডিটে ভুয়া রেক্ট্যাঙ্গল এড়াতে) |
| `export_format` | `webp` | চ্যাপ্টার ZIP ফরম্যাট: `webp` (q88) / `jpeg` (q90) / `png` |
| `watermark_enabled` | `False` | এক্সপোর্ট-টাইম টেলিগ্রাম ওয়াটারমার্ক চালু/বন্ধ |
| `watermark_text` | `""` | যেমন `@your_channel` |
| `watermark_position` | `bottom-right` | `bottom-right` / `bottom-left` / `top-right` / `top-left` / `bottom-center` |
| `watermark_opacity` | `0.45` | `0.1`–`1.0` ক্ল্যাম্প |

---

## বিস্তারিত ট্রাবলশুটিং গাইড

| সমস্যা | সমাধান (১ লাইনে) |
|---|---|
| `web_ui/app.py not found` | রিপোটি নোটবুকের পাশে ক্লোন করুন অথবা Cell 28-এর অটো-ক্লোন চলতে দিন (`git clone` করে পুনরায় Cell 28 চালান)। |
| `uvicorn` `loop_factory` ক্র্যাশ (Python 3.13) | Cell 28 এখন ম্যানুয়াল `asyncio` লুপ ব্যবহার করে — পুরনো সেল থাকলে আপডেট করে পুনরায় চালান (`nest_asyncio` ওয়ার্কঅ্যারাউন্ড)। |
| ওয়েব আপলোডের পর `manifest-এ page নেই` | আপলোডের পর `_web_sync_manifest` অটো-রান হয়; একই নামে নতুন ছবি আপলোড করলে পেজটি রিপ্লেস হয়ে যায় — তবু না হলে যেকোনো Step 1 বোতাম চাপলেই pre-run sync হয়। |
| টগল ON করার পর নিজে থেকে OFF হয়ে যায় | পোলিং এখন save-in-flight/dirty এডিটের সময় ওভাররাইট করে না এবং টগলেই অটো-সেভ হয় — তবু হলে হার্ড-রিফ্রেশ করে আবার চেষ্টা করুন। |
| `NEEDS_CONFIG` সতর্কবার্তা | প্রি-রিকুইজিট মিসিং: SoM VLM ON করে `Save & Test` করুন (1-Pass-এর জন্য 1-Pass Mode-ও ON), অটো-ট্রান্সলেটের জন্য OpenRouter key দিন, নাহলে Manual ফ্লো (`ai_text_export.txt`) ব্যবহার করুন। |
| ~69 MB-এর বিশাল চ্যাপ্টার এক্সপোর্ট | Export ফরম্যাট `WebP q88`/`JPEG q90`-এ বদলান (সংরক্ষণের জন্য `.lipi`-তে `per_region` রাখুন)। |
| লম্বা ম্যানহোয়া স্ট্রিপে একই টেক্সট বারবার (repetition collapse) | vertical overlapping chunking + collapse guard চালু আছে — `Retry Failed` দিয়ে ব্যর্থ পেজ আবার চালান। |
| প্রথম পেজ ধীর (cold start) | স্বাভাবিক: মডেল একবার লোড হতে ~58s লাগে; ওয়ার্ম-আপের পর ইনপেইন্ট ~1.1s/page। |
| বাংলা ফন্ট পাওয়া যাচ্ছে না / tofu | প্রথম রেন্ডারে Google Fonts থেকে অটো-ডাউনলোড হয়; অফলাইনে `Noto Sans Bengali`-তে ফলব্যাক — ইন্টারনেট থাকলে একবার রেন্ডার করে ক্যাশ করুন। |

---

## নিরাপত্তা ও ডেভেলপার নোট

- **API key সুরক্ষিত:** SoM API key ও OpenRouter key ব্রাউজারের `localStorage`-এ কখনো সেভ হয় না (শুধু URL/মডেল/টগল প্রেফারেন্স ও ঐচ্ছিক ওয়েব অ্যাক্সেস টোকেন থাকে); `/api/settings` রেসপন্স থেকে OpenRouter key সবসময় বাদ দিয়ে পাঠানো হয় (write-only)।
- **ঐচ্ছিক অ্যাক্সেস টোকেন:** পরিবেশ ভেরিয়েবল `MANGABD_WEB_TOKEN` (অথবা নোটবুকে `WEB_UI_TOKEN`) সেট করলে সব `/api/*` রিকোয়েস্টে `X-Access-Token` হেডার অথবা `?token=` লাগবে — পাবলিক টানেলে চালালে ব্যবহার করুন।
- **API রুটস:** `/`, `/api/status`, `/api/images`, `/api/upload`, `/api/file/{name}`, `/api/run/{action}`, `/api/settings`, `/api/settings/test`, `/api/manual/export`, `/api/manual/payload`, `/api/manual/import`, `/api/export/{kind}`, `/api/export/single/{page_name}`, `/api/page-image/{page_id}/{kind}`।
- **টেস্ট চালানো:** `python3 tests/verify_notebook.py` (২-সেকেন্ড হেলথ চেক: JSON/AST/ইমোজি/ড্রিফট-স্ক্যান + `mangabd` stdlib-only ইমপোর্ট যাচাই) এবং `python3 -m unittest discover -s tests -p "test_*.py" -v` (`mangabd.text`/`dataset`/`zipio`-এর ইউনিট টেস্ট)।
- **মোবাইল এডিটিং নিয়ম:** Android/Termux-এ এডিটের সময় `pip install`, `apt-get`, মডেল ডাউনলোড বা ভারী runtime import (`torch`, `cv2` ইত্যাদি) চালাবেন না — শুধু হালকা চেক (`python3 -m json.tool`, `ast.parse`, `node --check`, `git`) ব্যবহার করুন; ভারী রানটাইম টেস্ট Colab/Kaggle-এ করুন।

---

Created and maintained by **iskultri-scans** strictly for **personal use and experimentation** — not intended as a commercial service.

> মাঙ্গা ভালোবাসি, তাই বাংলা করি।
