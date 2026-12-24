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
  run_detect_som(progress_cb) -> int      # 1-pass detection + SoM OCR
  run_full_pipeline(progress_cb) -> int   # full notebook pipeline
  run_inpaint_render(progress_cb) -> int  # canonical inpaint+render wrapper
  export_lipi() -> path                   # chapter .lipi
  export_png_zip() -> path                # lossless PNG ZIP
  export_sidecars() -> path               # .lipi.json sidecar ZIP
  export_single_lipi(page_name) -> path   # one-page .lipi
  page_image_path(page_id, kind) -> path  # kind: original|final|clean
  list_pages() -> [{id,name,status,original_url?,final_url?}]
  get_settings() -> {url,model,key,enable_som,single_pass,new_session}
  apply_settings(settings: dict) -> None
"""

import json
import os
import threading
import urllib.request
from collections import deque
from pathlib import Path

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
_ACTION_KEYS = {
    "detect_som": "run_detect_som",
    "inpaint_render": "run_inpaint_render",
    "full": "run_full_pipeline",
}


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
        "log": deque(maxlen=200),
        "last_error": "",
        "settings": {"url": "", "model": "qwen3-vl:8b-instruct", "key": "ollama",
                     "enable_som": False, "single_pass": False, "new_session": False},
    }
    try:
        if callable(callbacks.get("get_settings")):
            state["settings"].update(callbacks["get_settings"]() or {})
    except Exception:
        pass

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
                 "original_url": f"/api/file/{im['name']}"} for im in list_input_images(input_dir)]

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
            return len(s)

        def flush(self):
            try:
                self._real.flush()
            except Exception:
                pass

    def _run_job(action):
        import sys

        cb_key = _ACTION_KEYS.get(action, "")
        fn = callbacks.get(cb_key)
        state["running"] = True
        state["action"] = action
        state["last_error"] = ""
        state["progress"] = {"current": 0, "total": 1, "page": "", "stage": "start", "detail": "starting…"}

        def _cb(cur, total, pid, stage, detail=""):
            state["progress"] = {"current": int(cur or 0), "total": int(total or 1),
                                 "page": str(pid or ""), "stage": str(stage or ""), "detail": str(detail or "")}
            _log(f"[{stage}] {detail} ({cur}/{total}) {pid}".strip())

        old_out, old_err = sys.stdout, sys.stderr
        sys.stdout = _Tee(old_out)
        try:
            if fn is None:
                raise RuntimeError(f"action '{action}' is not wired in this host (missing callback {cb_key})")
            try:
                fn(_cb)
            except TypeError:
                fn()
            _log(f"✅ {action} finished")
        except Exception as exc:  # never kill the server thread loudly
            state["last_error"] = str(exc)[:300]
            _log(f"ERROR ({action}): {exc}")
        finally:
            sys.stdout, sys.stderr = old_out, old_err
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

    @app.get("/api/status")
    def api_status(request: Request):
        _require(request)
        return {"running": state["running"], "action": state["action"],
                "progress": state["progress"], "log": list(state["log"]),
                "last_error": state["last_error"], "pages": _pages_payload(),
                "input_images": list_input_images(input_dir), "settings": dict(state["settings"])}

    @app.get("/api/images")
    def api_images(request: Request):
        _require(request)
        return {"images": list_input_images(input_dir)}

    @app.post("/api/upload")
    async def api_upload(request: Request, files: list[UploadFile] = File(...)):
        _require(request)
        saved = []
        for f in files or []:
            name = _safe_basename(getattr(f, "filename", ""))
            if not name:
                continue
            data = await f.read()
            (input_dir / name).write_bytes(data)
            saved.append(name)
            _log(f"uploaded {name} ({len(data)} bytes)")
        return {"saved": saved, "count": len(saved), "total": len(list_input_images(input_dir))}

    @app.get("/api/file/{name}")
    def api_file(request: Request, name: str):
        _require(request)
        p = input_dir / _safe_basename(name)
        if not p.is_file():
            raise HTTPException(status_code=404, detail="file not found")
        return FileResponse(str(p), filename=p.name)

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
        for k in ("url", "model", "key", "enable_som", "single_pass", "new_session"):
            if k in (payload or {}):
                state["settings"][k] = payload[k]
        try:
            if callable(callbacks.get("apply_settings")):
                callbacks["apply_settings"](dict(state["settings"]))
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)[:200], "settings": dict(state["settings"])}, status_code=500)
        _log("settings updated")
        return {"ok": True, "settings": dict(state["settings"])}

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

    @app.get("/api/export/{kind}")
    def api_export(request: Request, kind: str):
        _require(request)
        _map = {"lipi": "export_lipi", "png": "export_png_zip", "sidecars": "export_sidecars"}
        fn = callbacks.get(_map.get(kind, ""))
        if fn is None:
            raise HTTPException(status_code=501, detail=f"export '{kind}' is not wired in this host")
        try:
            _p = fn()
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:240])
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
        return FileResponse(str(_p), filename=Path(str(_p)).name)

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
