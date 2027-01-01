#!/usr/bin/env python3
"""MangaBD lightweight health check (stdlib only, runs in <2s on a phone).

Validates, without executing any notebook code:
  1. JSON syntax of both notebooks.
  2. ast.parse of every code cell in both notebooks + web_ui/app.py
     (IPython magics / shell escapes neutralised to `pass`).
  3. web_ui/index.html: zero pictograph emojis, balanced <script> tags.
  4. Cell-scope duplicate functions in MangaBD_V12.ipynb: monitored
     wrapper/base pairs must keep identical parameter names (drift = FAIL);
     other duplicates are reported as INFO for Phase-2 review.

Exit code: 0 = all checks passed, 1 = at least one failure.
"""
import ast
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAILURES = []

# Wrapper/base pairs audited in Phase 2: parameter drift here is a hard fail.
MONITORED = {
    "save_manifest",
    "run_command",
    "_sha256_of_file",
    "ctd_detect_boxes_and_mask",
    "rtdetr_detect",
    "render_bengali_text",
}


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)
    return ok


def neutralise(source):
    """Replace IPython magics/shell lines with `pass` (indentation kept)."""
    out = []
    for line in source.splitlines():
        stripped = line.lstrip()
        indent = line[: len(line) - len(stripped)]
        out.append(indent + "pass" if stripped.startswith(("!", "%")) else line)
    return "\n".join(out)


def cell_scope_defs(tree):
    """FunctionDefs not nested inside another function (cell-scope names).

    Walks statement bodies only (never descends into a function body or
    expressions), keeping the scan near-free next to the AST parse itself.
    Class bodies are entered so methods count as cell-scope defs.
    """
    found = []
    stack = list(tree.body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found.append(node)
            continue
        if isinstance(node, ast.ClassDef):
            stack.extend(node.body)
            continue
        for attr in ("body", "orelse", "finalbody"):
            child = getattr(node, attr, None)
            if isinstance(child, list):
                stack.extend(child)
        for handler in getattr(node, "handlers", None) or []:
            stack.extend(getattr(handler, "body", []))
    return found


def main():
    main_nb_path = ROOT / "MangaBD_V12.ipynb"
    vlm_nb_path = ROOT / "MangaBD_VLM_Server_Colab.ipynb"
    app_path = ROOT / "web_ui" / "app.py"
    index_path = ROOT / "web_ui" / "index.html"

    notebooks = {}
    for label, path in (("MangaBD_V12.ipynb", main_nb_path),
                        ("MangaBD_VLM_Server_Colab.ipynb", vlm_nb_path)):
        if not path.is_file():
            check(f"exists: {label}", False, str(path))
            continue
        try:
            notebooks[label] = json.loads(path.read_text(encoding="utf-8"))
            check(f"JSON valid: {label}", True, f"{len(notebooks[label].get('cells', []))} cells")
        except Exception as exc:
            check(f"JSON valid: {label}", False, str(exc)[:120])

    # ---- AST parse: every code cell in both notebooks + app.py ----
    total_cells = 0
    ast_ok = True
    main_trees = {}  # cell idx -> AST (reused by the duplicate scan below)
    for label, nb in notebooks.items():
        for idx, cell in enumerate(nb.get("cells", [])):
            if cell.get("cell_type") != "code":
                continue
            total_cells += 1
            source = "".join(cell.get("source", []))
            try:
                tree = ast.parse(neutralise(source))
                if label == "MangaBD_V12.ipynb":
                    main_trees[idx] = tree
            except SyntaxError as exc:
                ast_ok = False
                print(f"       syntax error in {label} cell {idx}: {exc}")
    try:
        ast.parse(app_path.read_text(encoding="utf-8"))
        app_ok = True
    except Exception as exc:
        app_ok = False
        print(f"       syntax error in web_ui/app.py: {exc}")
    check(f"AST parse: {total_cells} notebook code cells + web_ui/app.py", ast_ok and app_ok)

    # ---- index.html: zero emojis + balanced script tags ----
    if index_path.is_file():
        html = index_path.read_text(encoding="utf-8")
        emojis = re.findall(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", html)
        check("index.html zero emojis (pictograph ranges)", not emojis,
              f"{len(emojis)} found" if emojis else "clean")
        opens = html.count("<script")
        closes = html.count("</script>")
        check("index.html balanced <script> tags", opens == closes and opens > 0,
              f"{opens} open / {closes} close")
    else:
        check("exists: web_ui/index.html", False, str(index_path))

    # ---- duplicate / wrapper-drift scan on the main notebook ----
    nb = notebooks.get("MangaBD_V12.ipynb")
    if nb is not None:
        occ = defaultdict(list)  # name -> [(cell_idx, [param names])]
        for idx, tree in main_trees.items():
            for node in cell_scope_defs(tree):
                params = [a.arg for a in node.args.args]
                occ[node.name].append((idx, params))
        dups = {k: v for k, v in sorted(occ.items()) if len(v) > 1}
        print(f"[INFO] duplicate cell-scope defs: {len(dups)} name(s)")
        for name, defs in dups.items():
            cells = [c for c, _ in defs]
            tag = "MONITORED" if name in MONITORED else "info"
            print(f"       [{tag}] {name}: cells {cells} (winner = last = {cells[-1]})")
        drift = []
        for name in sorted(MONITORED):
            defs = occ.get(name, [])
            if len(defs) > 1:
                base_params = defs[0][1]
                for cell_idx, params in defs[1:]:
                    if params != base_params:
                        drift.append(f"{name}: cell {defs[0][0]} {base_params} != cell {cell_idx} {params}")
        check("monitored wrapper/base parameter drift", not drift,
              "; ".join(drift) if drift else "all monitored pairs in sync")

    # ---- mangabd package: stdlib-only import check ----
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        import mangabd
        import mangabd.dataset  # noqa: F401
        import mangabd.text  # noqa: F401
        import mangabd.zipio  # noqa: F401
        _heavy = [m for m in ("torch", "cv2", "easyocr", "transformers") if m in sys.modules]
        _missing = [n for n in mangabd.__all__ if not callable(getattr(mangabd, n, None))]
        check("mangabd package imports (stdlib only)", not _heavy and not _missing,
              f"heavy loaded: {_heavy}" if _heavy else (f"missing exports: {_missing}" if _missing else f"{len(mangabd.__all__)} exports"))
    except Exception as exc:
        check("mangabd package imports (stdlib only)", False, str(exc)[:140])

    print("-" * 64)
    if FAILURES:
        print(f"RESULT: FAIL ({len(FAILURES)} check(s) failed)")
        return 1
    print("RESULT: PASS - all checks green")
    return 0


if __name__ == "__main__":
    sys.exit(main())
