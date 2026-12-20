# MangaBD V12

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square)
![Google Colab](https://img.shields.io/badge/Google_Colab-compatible-F9AB00?style=flat-square)
![Kaggle](https://img.shields.io/badge/Kaggle-compatible-20BEFF?style=flat-square)
![Bengali](https://img.shields.io/badge/Bengali-%E0%A6%AC%E0%A6%BE%E0%A6%82%E0%A6%B2%E0%A6%BE-006A4E?style=flat-square)
![Personal Project](https://img.shields.io/badge/Personal_Project-111827?style=flat-square)

**বাংলা মাঙ্গা অনুবাদ, এখন সবার হাতের মুঠোয়।**
*Beautiful Bengali manga translation, typesetting and export — right from your phone.*

---

## Overview

MangaBD V12 is an AI-assisted manga translation and typesetting pipeline built for natural **Bengali (বাংলা)** output. It runs entirely inside a single Jupyter notebook on **Google Colab** and **Kaggle**, with a mobile-friendly Control Studio UI designed for phone-first use — upload pages, translate, clean, typeset, and export without leaving the notebook.

## Key Features

- **Colab & Kaggle dual-compatible** — one notebook, auto-detected platform, mobile-friendly Control Studio with live progress
- **Manga-tuned image pipeline** — smart detection, border-aware color masks, soft inpaint feathering, and containment dedupe for clean pages
- **Professional Bengali typesetting** — proper conjunct shaping, bubble-aware layout, vertical/rotated text, and multi-style font mapping
- **Zero-API copy-paste translation** — paste dialogue into any AI chat and bring the Bengali back; optional OpenRouter auto-translate when you want it hands-free
- **Seamless `.lipi` export** — layered files for **LipiManga Studio** (original page + transparent clean layer + editable text layers), plus lightweight `.lipi.json` sidecars and a lossless PNG ZIP
- **Optional free dual-Colab VLM** — a second Colab T4 serving Qwen3.5-9B for Set-of-Mark context & emotion analysis (`feat/som-emotion-style` branch)

## Workflow

1. **Upload** — drop manga/webtoon pages into Control Studio
2. **Detect / OCR** — regions are detected and read automatically
3. **Translate** — copy-paste to your favourite AI, or auto-translate via API
4. **Clean, Render & Export** — inpaint, typeset, then export `.lipi`, PNG ZIP, or a regular ZIP

## Repository Structure

| Path | Contents |
|---|---|
| `MangaBD_V12.ipynb` | The complete pipeline notebook (Colab & Kaggle) |
| `models/` | Vendored OCR model weights (kellenok / baberu) |
| `assets/fonts/` | Vendored fallback font used by the renderer |
| `agents/` | Project context and development notes |

## About

Created and maintained by **iskultri-scans** strictly for **personal use and experimentation** — not intended as a commercial service.

> মাঙ্গা ভালোবাসি, তাই বাংলা করি। ❤️
