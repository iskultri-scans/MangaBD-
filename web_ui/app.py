"""
MangaBD Advanced Web UI (System 2) — thin FastAPI wrapper over the notebook.

Design contract:
- This module is a THIN wrapper: it never re-implements pipeline logic.
  All heavy work is delegated to a `callbacks` dict supplied by the host
  (the launcher cell in MangaBD_V12.ipynb wires the existing notebook
  functions). With no callbacks it degrades gracefully to upload/preview
  of raw input files only.
- stdlib-only at import time; fastapi/uvicorn are imported lazily inside
  create_app()/run_server() so the module can be inspected/tested without
  the web stack installed.
- Optional access token: when a token is configured (create_app(token=...)
  or env MANGABD_WEB_TOKEN), /api/* requires header X-Access-Token or
  Authorization: Bearer <token> (or ?token= for direct download links).

callbacks keys (all optional):
  run_detect_som(progress_cb) -> int|dict # 1-pass detection + SoM OCR (dict may carry {status,message,count})
  run_full_pipeline(progress_cb) -> int|dict|str
  run_inpaint_render(progress_cb) -> int|dict
  run_detect(progress_cb)                 # detect only
  run_detect_ocr(progress_cb)             # detect + local OCR (Studio btn_ocr)
  run_som(progress_cb)                    # SoM VLM context only (Studio btn_som)
  run_retry_failed(progress_cb)           # analyze_failed_pages()
  run_translate(progress_cb)              # OpenRouter auto-translate (Studio btn_or)
  run_new_session / run_resume_last / run_reset  # Studio session controls
  export_ai_text() -> path                # ai_text_export.txt (manual flow)
  export_ai_payload() -> path             # external-AI copy payload .txt
  import_manual_text(text) -> int         # apply_translations_from_text()
  after_upload(saved_names) -> {synced, replaced} | list  # sync staged uploads into manifest (optional)
  export_lipi() -> path                   # chapter .lipi
  export_png_zip(format=None) -> path     # chapter ZIP: jpeg|webp|png (None = host setting)
  export_sidecars() -> path               # .lipi.json sidecar ZIP
  export_single_lipi(page_name) -> path   # one-page .lipi
  page_image_path(page_id, kind) -> path  # kind: original|final|clean
  list_pages() -> [{id,name,status,original_url?,final_url?}]
  get_settings() -> {url,model,key,enable_som,single_pass,new_session}
  apply_settings(settings: dict) -> None
"""

import json
import os
import re
import sys
import threading
import time
import urllib.request
from collections import deque
from pathlib import Path

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
_ACTION_KEYS = {
    "detect_som": "run_detect_som",
    "detect": "run_detect",
    "detect_ocr": "run_detect_ocr",
    "som": "run_som",
    "retry_failed": "run_retry_failed",
    "translate": "run_translate",
    "inpaint_render": "run_inpaint_render",
    "full": "run_full_pipeline",
    "new_session": "run_new_session",
    "resume_last": "run_resume_last",
    "reset": "run_reset",
}
_SETTINGS_ALIASES = {"som_single_pass": "single_pass", "som_one_pass_mode": "single_pass",
                     "SOM_SINGLE_PASS": "single_pass", "SOM_ONE_PASS_MODE": "single_pass",
                     "ENABLE_SOM_VLM": "enable_som", "NEW_SESSION": "new_session"}


def _canonical_from_payload(payload):
    """Canonical settings dict from any client/host payload.

    Canonical lowercase keys win over aliases (som_single_pass /
    som_one_pass_mode / SOM_SINGLE_PASS / SOM_ONE_PASS_MODE /
    ENABLE_SOM_VLM / NEW_SESSION); alias mirrors are then synced to the
    canonical value so a stale alias can never clobber a fresh toggle.
    """
    payload = payload or {}
    out = {}
    for k in _SETTINGS_KEYS:
        if k in _SETTINGS_ALIASES:
            continue
        if k in payload:
            out[k] = payload[k]
    for alias, canon in _SETTINGS_ALIASES.items():
        if canon not in out and alias in payload:
            out[canon] = payload[alias]
    if "single_pass" in out:
        out["som_single_pass"] = out["single_pass"]
        out["som_one_pass_mode"] = out["single_pass"]
    if "export_format" in out:
        _ef = str(out.get("export_format") or "").strip().lower()
        if _ef == "jpg":
            _ef = "jpeg"
        if _ef in ("jpeg", "webp", "png"):
            out["export_format"] = _ef
        else:
            del out["export_format"]
    return out


def _sanitize_slug(value, default):
    """Safe folder slug: strips path separators/traversal, caps length."""
    _s = str(value or "").strip().replace("\\", "-").replace("/", "-")
    _s = re.sub(r"[^A-Za-z0-9._-]+", "-", _s)
    while ".." in _s:
        _s = _s.replace("..", "-")
    _s = _s.strip("-._")[:64].strip("-._")
    return _s or default


def _sanitize_workspace(payload):
    payload = payload or {}
    return {"series": _sanitize_slug(payload.get("series"), "default"),
            "season": _sanitize_slug(payload.get("season"), "S1"),
            "chapter": _sanitize_slug(payload.get("chapter"), "Ch01")}


_SETTINGS_KEYS = ("url", "model", "key", "enable_som", "single_pass", "som_single_pass",
                  "som_one_pass_mode", "new_session",
                  "lipi_clean_layer_mode", "enable_smart_color_mask", "enable_glyph_mask",
                  "enable_inpaint_feather", "feather_sigma", "enable_box_restore",
                  "translation_engine", "ocr_engine", "reading_order", "openrouter_key",
                  "openrouter_model", "copy_scope", "copy_page",
                  "watermark_enabled", "watermark_text", "watermark_position", "watermark_opacity",
                  "export_format")


def _check_token(headers, token):
    """True when no token configured, or the request carries the token."""
    if not token:
        return True
    try:
        h = {str(k).lower(): str(v) for k, v in dict(headers or {}).items()}
    except Exception:
        return False
    if h.get("x-access-token") == token:
        return True
    auth = h.get("authorization", "")
    return auth == f"Bearer {token}" or auth == token


def list_input_images(input_dir):
    """[{name, size}] for image files directly inside input_dir (sorted)."""
    try:
        p = Path(input_dir)
        if not p.is_dir():
            return []
        out = []
        for f in sorted(p.iterdir(), key=lambda x: x.name.lower()):
            if f.is_file() and f.suffix.lower() in _IMAGE_EXTS:
                try:
                    out.append({"name": f.name, "size": int(f.stat().st_size)})
                except Exception:
                    out.append({"name": f.name, "size": 0})
        return out
    except Exception:
        return []


def _safe_basename(name):
    return Path(str(name or "")).name


def create_app(callbacks=None, input_dir="manga_input", token=None):
    """Build the FastAPI app. callbacks: dict described in module docstring."""
    from fastapi import FastAPI, File, HTTPException, Request, UploadFile
    from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

    callbacks = dict(callbacks or {})
    input_dir = Path(input_dir)
    input_dir.mkdir(parents=True, exist_ok=True)
    token = token or os.environ.get("MANGABD_WEB_TOKEN", "") or None

    app = FastAPI(title="MangaBD Advanced Web UI")
    lock = threading.Lock()
    state = {
        "running": False,
        "action": "",
        "progress": None,
        "log": deque(maxlen=400),  # rolling tail: newest 400 lines kept, oldest dropped
        "media_rev": 0,
        "last_error": "",
        "settings": {"url": "", "model": "qwen3-vl:8b-instruct", "key": "ollama",
                     "enable_som": False, "single_pass": False, "new_session": False,
                     "lipi_clean_layer_mode": "per_region", "enable_smart_color_mask": True,
                     "enable_glyph_mask": False, "enable_inpaint_feather": True, "feather_sigma": 2.5,
                     "enable_box_restore": False, "translation_engine": "manual",
                     "ocr_engine": "auto", "reading_order": "reading_order", "openrouter_key": "",
                     "watermark_enabled": False, "watermark_text": "",
                     "watermark_position": "bottom-right", "watermark_opacity": 0.45,
                     "export_format": "webp"},
        "workspace": {"series": "default", "season": "S1", "chapter": "Ch01"},
        "input_dir": str(input_dir),
        "started_at": 0.0, "last_elapsed_s": 0.0,
        "last_result": {"action": "", "status": "idle", "message": "", "count": 0},
    }
    def _refresh_settings_from_host():
        """Sync app state from the host notebook via get_settings().

        The notebook globals are the single source of truth: status polls
        and post-save responses must report what apply_settings actually
        mutated, never a stale app-side copy. The OpenRouter key is
        write-only and is never pulled back from the host getter.
        """
        fn = callbacks.get("get_settings")
        if not callable(fn):
            return
        try:
            fresh = fn() or {}
        except Exception:
            return
        if not isinstance(fresh, dict):
            return
        for k, v in _canonical_from_payload(fresh).items():
            if k == "openrouter_key":
                continue
            state["settings"][k] = v

    def _input_dir_now():
        try:
            return Path(state.get("input_dir") or input_dir)
        except Exception:
            return input_dir

    _refresh_settings_from_host()

    def _log(line):
        try:
            state["log"].append(str(line).rstrip())
        except Exception:
            pass

    def _require(request):
        if token and not _check_token(getattr(request, "headers", {}), token):
            try:
                q = dict(getattr(request, "query_params", {}) or {})
            except Exception:
                q = {}
            if q.get("token") != token:
                raise HTTPException(status_code=401, detail="invalid access token")

    def _pages_payload():
        try:
            if callable(callbacks.get("list_pages")):
                return list(callbacks["list_pages"]() or [])
        except Exception:
            pass
        return [{"id": im["name"], "name": im["name"], "status": "uploaded",
                 "original_url": f"/api/file/{im['name']}"} for im in list_input_images(_input_dir_now())]

    class _Tee:
        """Tee job-thread stdout into the in-memory log (and real stdout)."""

        def __init__(self, real):
            self._real = real

        def write(self, s):
            try:
                self._real.write(s)
            except Exception:
                pass
            for line in str(s).splitlines():
                if line.strip():
                    _log(line)
                    _upd = _parse_stdout_line(line, state.get("progress"))
                    if _upd:
                        state["progress"] = _upd
            return len(s)

        def flush(self):
            try:
                self._real.flush()
            except Exception:
                pass

    def _parse_stdout_line(line, prev):
        """Fallback progress from legacy prints: [i/N], page X/Y, stage keywords."""
        try:
            low = str(line).lower()
            m = re.search(r"\[(\d+)\s*/\s*(\d+)\]", line) or re.search(r"page\s+(\d+)\s*/\s*(\d+)", low)
            stage = ""
            for kw in ("detect", "som", "vlm", "ocr", "translate", "inpaint", "render", "sync"):
                if re.search(r"\b" + kw + r"\b", low):
                    stage = kw
                    break
            if not m and not stage:
                return None
            cur = int(m.group(1)) if m else int((prev or {}).get("current", 0) or 0)
            tot = int(m.group(2)) if m else int((prev or {}).get("total", 1) or 1)
            return {"current": cur, "total": max(tot, 1), "page": str((prev or {}).get("page", "") or ""),
                    "stage": stage or str((prev or {}).get("stage", "") or ""), "detail": str(line).strip()[:120]}
        except Exception:
            return None

    def _run_job(action):
        import sys

        cb_key = _ACTION_KEYS.get(action, "")
        fn = callbacks.get(cb_key)
        state["running"] = True
        state["action"] = action
        state["last_error"] = ""
        state["progress"] = {"current": 0, "total": 1, "page": "", "stage": "start", "detail": "starting…"}
        try:
            state["log"].clear()
        except Exception:
            pass
        _log(f"[job] Started {action} at {time.strftime('%H:%M:%S')}")

        def _cb(cur, total, pid, stage, detail=""):
            state["progress"] = {"current": int(cur or 0), "total": int(total or 1),
                                 "page": str(pid or ""), "stage": str(stage or ""), "detail": str(detail or "")}
            _log(f"[{stage}] {detail} ({cur}/{total}) {pid}".strip())

        old_out, old_err = sys.stdout, sys.stderr
        sys.stdout = _Tee(old_out)
        state["started_at"] = time.time()
        try:
            if fn is None:
                raise RuntimeError(f"action '{action}' is not wired in this host (missing callback {cb_key})")
            import inspect as _insp
            try:
                _params = list(_insp.signature(fn).parameters.values())
                _takes_cb = any(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL) for p in _params)
            except (TypeError, ValueError):
                _takes_cb = True
            _result = fn(_cb) if _takes_cb else fn()
            # Structured result: dicts may carry {status,message,count};
            # guards surface as needs_config/error, NEVER false "finished".
            if isinstance(_result, dict):
                _st = str(_result.get("status", "done") or "done").lower()
                _msg = str(_result.get("message", "") or "")
                _cnt = int(_result.get("count", 0) or 0)
                if _st in ("error", "needs_config", "warning"):
                    state["last_result"] = {"action": action, "status": _st, "message": _msg or _st, "count": _cnt}
                    state["last_error"] = _msg or _st
                    _log(f"{_st.upper()} ({action}): {_msg}")
                else:
                    state["last_result"] = {"action": action, "status": "done", "message": _msg, "count": _cnt}
                    state["last_error"] = ""
                    _log(f"✅ {action} finished")
            elif isinstance(_result, str) and _result.strip():
                if "awaiting" in _result.lower():
                    _m = ("Manual translation required — download ai_text_export.txt, add Bengali, "
                          "upload it back, then run Inpaint + Render.")
                    state["last_result"] = {"action": action, "status": "needs_config", "message": _m, "count": 0}
                    state["last_error"] = _m
                    _log(f"NEEDS_CONFIG ({action}): {_m}")
                else:
                    state["last_result"] = {"action": action, "status": "done", "message": _result, "count": 0}
                    state["last_error"] = ""
                    _log(f"✅ {action} finished ({_result})")
            elif isinstance(_result, (int, float)) and int(_result) == 0:
                state["last_result"] = {"action": action, "status": "needs_config",
                                        "message": "returned 0 — a prerequisite is missing (check the log)", "count": 0}
                state["last_error"] = state["last_result"]["message"]
                _log(f"NEEDS_CONFIG ({action}): returned 0 — prerequisite missing? check log above")
            else:
                state["last_result"] = {"action": action, "status": "done", "message": "", "count": int(_result or 0)}
                state["last_error"] = ""
                _log(f"✅ {action} finished")
        except Exception as exc:  # never kill the server thread loudly
            state["last_error"] = str(exc)[:300]
            state["last_result"] = {"action": action, "status": "error", "message": str(exc)[:300], "count": 0}
            _log(f"ERROR ({action}): {exc}")
        finally:
            try:
                sys.stdout, sys.stderr = old_out, old_err
            except Exception:
                pass
            state["last_elapsed_s"] = round(time.time() - float(state.get("started_at") or time.time()), 1)
            if (state.get("last_result") or {}).get("status") == "done":
                state["media_rev"] = int(state.get("media_rev") or 0) + 1
            state["running"] = False
            state["progress"] = None
            try:
                lock.release()
            except Exception:
                pass

    @app.get("/")
    def index():
        p = Path(__file__).resolve().parent / "index.html"
        if p.exists():
            return HTMLResponse(p.read_text(encoding="utf-8"))
        return HTMLResponse("<html><body><h1>MangaBD Web UI</h1><p>index.html missing next to app.py</p></body></html>")

    def _public_settings():
        _s = dict(state["settings"])
        _s.pop("openrouter_key", None)  # never echo the automation key back
        return _s

    @app.get("/api/status")
    def api_status(request: Request):
        _require(request)
        _refresh_settings_from_host()
        _elapsed = round(time.time() - float(state.get("started_at") or time.time()), 1) if state["running"] else float(state.get("last_elapsed_s", 0) or 0)
        _prog = None
        if isinstance(state.get("progress"), dict):
            _prog = dict(state["progress"])
            _prog.setdefault("current_page", _prog.get("page", ""))
            _prog.setdefault("total_pages", _prog.get("total", 1))
            _prog.setdefault("message", _prog.get("detail", "") or _prog.get("stage", ""))
            _tot = int(_prog.get("total") or 1)
            _prog["pct"] = round(100.0 * int(_prog.get("current") or 0) / _tot, 1) if _tot > 0 else 0.0
        _pages = _pages_payload()
        return JSONResponse({"running": state["running"], "action": state["action"],
                             "progress": _prog, "log": list(state["log"]),
                             "last_error": state["last_error"], "pages": _pages, "pages_count": len(_pages),
                             "input_images": list_input_images(_input_dir_now()), "settings": _public_settings(),
                             "elapsed_s": _elapsed, "last_result": dict(state.get("last_result") or {}),
                             "result_status": (state.get("last_result") or {}).get("status", ""),
                             "result_message": (state.get("last_result") or {}).get("message", ""),
                             "media_rev": int(state.get("media_rev") or 0)},
                            headers={"Cache-Control": "no-store"})

    @app.post("/api/logs/clear")
    def api_logs_clear(request: Request):
        _require(request)
        try:
            state["log"].clear()
        except Exception:
            pass
        return {"ok": True}

    @app.get("/api/images")
    def api_images(request: Request):
        _require(request)
        return {"images": list_input_images(_input_dir_now())}

    @app.post("/api/upload")
    async def api_upload(request: Request, files: list[UploadFile] = File(...)):
        _require(request)
        try:
            _input_dir_now().mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        saved = []
        for f in files or []:
            name = _safe_basename(getattr(f, "filename", ""))
            if not name:
                continue
            data = await f.read()
            (_input_dir_now() / name).write_bytes(data)
            saved.append(name)
            _log(f"uploaded {name} ({len(data)} bytes)")
        _synced, _replaced = [], []
        _hook = callbacks.get("after_upload")
        if callable(_hook):
            try:
                import inspect as _insp_up
                try:
                    _params = list(_insp_up.signature(_hook).parameters.values())
                    _takes = any(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL) for p in _params)
                except (TypeError, ValueError):
                    _takes = True
                _res = _hook(saved) if _takes else _hook()
            except Exception as exc:  # staged files are saved either way
                _log(f"after_upload hook failed: {str(exc)[:200]}")
            else:
                if isinstance(_res, dict):
                    _synced = list(_res.get("synced") or [])
                    _replaced = list(_res.get("replaced") or [])
                elif _res is not None:
                    try:
                        _synced = list(_res)
                    except Exception:
                        _synced = []
                _log(f"after_upload synced {len(_synced)} page(s) into manifest"
                     + (f" (replaced: {', '.join(str(x) for x in _replaced)})" if _replaced else ""))
        if saved:
            state["media_rev"] = int(state.get("media_rev") or 0) + 1
        return {"saved": saved, "count": len(saved), "total": len(list_input_images(_input_dir_now())),
                "manifest_synced": [str(x) for x in _synced], "manifest_replaced": [str(x) for x in _replaced]}

    @app.get("/api/file/{name}")
    def api_file(request: Request, name: str):
        _require(request)
        p = _input_dir_now() / _safe_basename(name)
        if not p.is_file():
            raise HTTPException(status_code=404, detail="file not found")
        return FileResponse(str(p), filename=p.name,
                            headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache"})

    @app.post("/api/run/{action}")
    def api_run(request: Request, action: str):
        _require(request)
        if action not in _ACTION_KEYS:
            raise HTTPException(status_code=404, detail=f"unknown action {action}")
        if not lock.acquire(blocking=False):
            return JSONResponse({"ok": False, "error": "a job is already running"}, status_code=409)
        t = threading.Thread(target=_run_job, args=(action,), daemon=True)
        try:
            t.start()
        except Exception as exc:
            lock.release()
            return JSONResponse({"ok": False, "error": str(exc)[:200]}, status_code=500)
        return {"ok": True, "started": action}

    @app.post("/api/settings")
    def api_settings(request: Request, payload: dict):
        _require(request)
        for k, v in _canonical_from_payload(payload).items():
            state["settings"][k] = v
        try:
            if callable(callbacks.get("apply_settings")):
                callbacks["apply_settings"](dict(state["settings"]))
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)[:200], "settings": _public_settings()}, status_code=500)
        _refresh_settings_from_host()
        _log("settings updated")
        return {"ok": True, "settings": _public_settings()}

    @app.post("/api/settings/test")
    def api_settings_test(request: Request, payload: dict = None):
        _require(request)
        cfg = dict(state["settings"])
        if payload:
            for k in ("url", "model", "key"):
                if payload.get(k):
                    cfg[k] = payload[k]
        base = str(cfg.get("url", "") or "").strip().rstrip("/")
        if base and not base.endswith("/v1"):
            base = base + "/v1"
        if not base:
            return {"ok": False, "msg": "URL is empty — paste the Colab #2 tunnel URL"}
        try:
            req = urllib.request.Request(base + "/models", headers={"Authorization": f"Bearer {cfg.get('key') or 'ollama'}"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8", "ignore"))
            ids = [str(m.get("id", "")) for m in (data.get("data") or []) if isinstance(m, dict)]
            model = str(cfg.get("model", "") or "")
            if model in ids:
                return {"ok": True, "msg": "✅ Connected (model found)", "found": ids}
            return {"ok": False, "msg": f"⚠️ Connected, model ID mismatch (found: {', '.join(ids[:4]) or 'none'})", "found": ids}
        except Exception as exc:
            return {"ok": False, "msg": f"❌ Connection failed: {str(exc)[:160]}", "found": []}

    @app.get("/api/manual/export")
    def api_manual_export(request: Request):
        _require(request)
        fn = callbacks.get("export_ai_text")
        if fn is None:
            raise HTTPException(status_code=501, detail="manual ai.Text export is not wired in this host")
        try:
            _p = fn()
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:240])
        if not _p or not Path(str(_p)).is_file():
            raise HTTPException(status_code=404, detail="export produced no file")
        return FileResponse(str(_p), filename="ai_text_export.txt", media_type="text/plain; charset=utf-8")

    @app.get("/api/manual/payload")
    def api_manual_payload(request: Request):
        _require(request)
        fn = callbacks.get("export_ai_payload")
        if fn is None:
            raise HTTPException(status_code=501, detail="manual AI payload export is not wired in this host")
        try:
            _p = fn()
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:240])
        if not _p or not Path(str(_p)).is_file():
            raise HTTPException(status_code=404, detail="export produced no file")
        return FileResponse(str(_p), filename="ai_copy_payload.txt", media_type="text/plain; charset=utf-8")

    @app.post("/api/manual/import")
    async def api_manual_import(request: Request, file: UploadFile = File(None)):
        _require(request)
        _text = ""
        try:
            _ct = str(request.headers.get("content-type", "")).lower()
        except Exception:
            _ct = ""
        if "application/json" in _ct:
            try:
                _j = await request.json()
                _text = str((_j or {}).get("text", "") or "")
            except Exception:
                _text = ""
        elif file is not None:
            _text = (await file.read()).decode("utf-8", "ignore")
        if not _text.strip():
            return JSONResponse({"ok": False, "error": "empty text"}, status_code=400)
        fn = callbacks.get("import_manual_text")
        if fn is None:
            raise HTTPException(status_code=501, detail="manual import is not wired in this host")
        try:
            _n = fn(_text)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:240])
        _log(f"manual import applied: {_n} regions")
        return {"ok": True, "applied": int(_n or 0)}

    def _scan_projects_fallback():
        _active = dict(state.get("workspace") or {"series": "default", "season": "S1", "chapter": "Ch01"})
        _out = []
        _root = None
        try:
            _now = _input_dir_now()
            for _base in (_now.parent, _now.parent.parent):
                _cand = _base / "projects"
                if _cand.is_dir():
                    _root = _cand
                    break
        except Exception:
            _root = None
        if _root is not None:
            try:
                _sdirs = sorted([p for p in _root.iterdir() if p.is_dir()], key=lambda p: p.name.lower())
            except Exception:
                _sdirs = []
            for _sd in _sdirs:
                try:
                    _sedirs = sorted([p for p in _sd.iterdir() if p.is_dir()], key=lambda p: p.name.lower())
                except Exception:
                    _sedirs = []
                for _sed in _sedirs:
                    try:
                        _chdirs = sorted([p for p in _sed.iterdir() if p.is_dir()], key=lambda p: p.name.lower())
                    except Exception:
                        _chdirs = []
                    for _chd in _chdirs:
                        _cnt = 0
                        try:
                            _mf = _chd / "manifest.json"
                            if _mf.is_file():
                                _cnt = len(json.loads(_mf.read_text(encoding="utf-8")).get("pages") or {})
                        except Exception:
                            _cnt = 0
                        if not _cnt:
                            try:
                                _cnt = len(list_input_images(_chd / "webui_input"))
                            except Exception:
                                _cnt = 0
                        _out.append({"series": _sd.name, "season": _sed.name, "chapter": _chd.name, "pages_count": int(_cnt or 0)})
        return {"active": _active, "projects": _out}

    @app.get("/api/projects")
    def api_projects(request: Request):
        _require(request)
        fn = callbacks.get("list_projects")
        if callable(fn):
            try:
                _r = fn() or {}
            except Exception as exc:
                raise HTTPException(status_code=500, detail=str(exc)[:240])
            if isinstance(_r, dict):
                if isinstance(_r.get("active"), dict):
                    state["workspace"] = _sanitize_workspace(_r["active"])
                return _r
        return _scan_projects_fallback()

    @app.post("/api/projects/select")
    def api_projects_select(request: Request, payload: dict):
        _require(request)
        _triple = _sanitize_workspace(payload)
        _extra = {}
        fn = callbacks.get("select_workspace")
        if callable(fn):
            try:
                _r = fn(dict(_triple)) or {}
            except Exception as exc:
                return JSONResponse({"ok": False, "error": str(exc)[:240], "active": _triple}, status_code=500)
            if isinstance(_r, dict):
                _extra = _r
                if _r.get("input_dir"):
                    state["input_dir"] = str(_r["input_dir"])
                    try:
                        Path(state["input_dir"]).mkdir(parents=True, exist_ok=True)
                    except Exception:
                        pass
                for _k in ("series", "season", "chapter"):
                    if _r.get(_k):
                        _triple[_k] = _sanitize_slug(str(_r[_k]), _triple[_k])
        state["workspace"] = dict(_triple)
        _listing = {}
        _lfn = callbacks.get("list_projects")
        if callable(_lfn):
            try:
                _lr = _lfn() or {}
                if isinstance(_lr, dict):
                    _listing = _lr
            except Exception:
                _listing = {}
        if not _listing.get("projects"):
            _listing = _scan_projects_fallback()
        _pcount = _extra.get("pages_count")
        if _pcount is None:
            for _pr in (_listing.get("projects") or []):
                if (_pr.get("series"), _pr.get("season"), _pr.get("chapter")) == (_triple["series"], _triple["season"], _triple["chapter"]):
                    _pcount = _pr.get("pages_count", 0)
                    break
        state["media_rev"] = int(state.get("media_rev") or 0) + 1
        _log(f"workspace selected: {_triple['series']}/{_triple['season']}/{_triple['chapter']}")
        return {"ok": True, "active": _triple, "input_dir": str(state.get("input_dir") or ""),
                "pages_count": int(_pcount or 0), "projects": list(_listing.get("projects") or [])}

    @app.get("/api/export/{kind}")
    def api_export(request: Request, kind: str):
        _require(request)
        _map = {"lipi": "export_lipi", "png": "export_png_zip", "sidecars": "export_sidecars"}
        fn = callbacks.get(_map.get(kind, ""))
        if fn is None:
            raise HTTPException(status_code=501, detail=f"export '{kind}' is not wired in this host")
        _fmt = None
        if kind == "png":
            try:
                _q = dict(getattr(request, "query_params", {}) or {})
            except Exception:
                _q = {}
            _fmt = str(_q.get("format") or "").strip().lower() or None
            if _fmt == "jpg":
                _fmt = "jpeg"
            if _fmt is not None and _fmt not in ("jpeg", "webp", "png"):
                return JSONResponse({"ok": False, "error": f"unsupported export format '{_fmt}'"}, status_code=400)
        try:
            if kind == "png":
                import inspect as _insp_ex
                try:
                    _params = list(_insp_ex.signature(fn).parameters.values())
                    _takes = any(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL) for p in _params)
                except (TypeError, ValueError):
                    _takes = True
                _p = fn(_fmt) if _takes else fn()
            else:
                _p = fn()
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:240])
        if isinstance(_p, dict):
            return JSONResponse({"detail": str(_p.get("error") or _p.get("detail") or "export failed")}, status_code=400)
        if isinstance(_p, (tuple, list)):
            _p = next((str(x) for x in _p if isinstance(x, (str, Path))), None)
        if not _p or not Path(str(_p)).is_file():
            raise HTTPException(status_code=404, detail="export produced no file")
        return FileResponse(str(_p), filename=Path(str(_p)).name)

    @app.get("/api/export/single/{page_name}")
    def api_export_single(request: Request, page_name: str):
        _require(request)
        fn = callbacks.get("export_single_lipi")
        if fn is None:
            raise HTTPException(status_code=501, detail="single-page .lipi is not wired in this host")
        try:
            _p = fn(page_name)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:240])
        if isinstance(_p, dict):
            return JSONResponse({"detail": str(_p.get("error") or _p.get("detail") or "export failed")}, status_code=400)
        if isinstance(_p, (tuple, list)):
            _p = next((str(x) for x in _p if isinstance(x, (str, Path))), None)
        if not _p or not Path(str(_p)).is_file():
            raise HTTPException(status_code=404, detail="export produced no file")
        return FileResponse(str(_p), filename=Path(str(_p)).name)

    @app.get("/api/page-image/{page_id}/{kind}")
    def api_page_image(request: Request, page_id: str, kind: str):
        _require(request)
        fn = callbacks.get("page_image_path")
        if fn is None:
            raise HTTPException(status_code=501, detail="page images are not wired in this host")
        try:
            _p = fn(page_id, kind)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:240])
        if not _p or not Path(str(_p)).is_file():
            raise HTTPException(status_code=404, detail="image not found")
        return FileResponse(str(_p), filename=Path(str(_p)).name,
                            headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache"})

    return app


def run_server(callbacks=None, input_dir="manga_input", host="127.0.0.1", port=7860, token=None):
    """Serve the app (lazy uvicorn import — only needed on the host machine)."""
    import uvicorn

    app = create_app(callbacks=callbacks, input_dir=input_dir, token=token)
    uvicorn.run(app, host=host, port=int(port), log_level="warning")
    return app


if __name__ == "__main__":
    run_server(input_dir=os.environ.get("MANGABD_INPUT_DIR", "manga_input"),
               token=os.environ.get("MANGABD_WEB_TOKEN") or None)
