#!/usr/bin/env python3
"""Serial PRD compliance-evidence runner & M0 gate-run recorder.

Runs an explicit whitelist of existing repository test scripts (tools/verify-*.py or
tools/tests/*.py) one at a time on a quiet desktop, writes each run's stdout/stderr to a log
file, and records the result in docs/verify/gate-runs.json using the exact native format of
tools/tests/m0_gate.py (via tools/tests/_gate_util.py: record_run):

    {"runs": {"<script rel path>": {"exit_code": int, "suite": "M0",
                                    "timestamp": "<UTC ISO-8601>", "log": "<log rel path>"}}}

Safe by default:
  * No `--only` -> no real subprocess is ever executed (only `--list` / `--dry-run` allowed).
  * m0_gate.py is rejected from `--only` so this runner can never recurse into the full M0 gate.
  * If any tidebar.exe is already running, the tool refuses to start (exit 3) unless
    `--kill-existing` is passed explicitly (then `taskkill /F /IM tidebar.exe` runs first).
  * Only `tools/verify-*.py` / `tools/tests/*.py` files that exist inside the repo are allowed.
  * Existing gate-runs.json records for other scripts (and any other top-level keys) are
    preserved; the file is rewritten atomically (temp file + os.replace). A corrupt/invalid
    gate-runs.json is never silently overwritten.
  * Orca's main window (class "Chrome_WidgetWin_1", title "Orca") and large obstructing
    windows are minimized before the run and restored in `finally`.

CLI:
    python tools/run_prd_evidence.py --list
        Read-only: list PRD-STATUS rows whose .py test scripts lack a passing M0 gate run.
    python tools/run_prd_evidence.py --dry-run [--only script1.py,script2.py]
        Read-only simulation: uses a fake runner (exit 0), prints the records that would be
        written; never writes logs or gate-runs.json, never touches processes/windows.
    python tools/run_prd_evidence.py --only verify-a04-badge.py,verify-panels.py [--out PATH]
        REAL run (only when the GUI is idle and owned by nobody else): serially executes the
        whitelisted scripts, writes logs, and atomically merges M0 gate-run records.
        Optional: --timeout-s (default 900), --kill-existing, --root PATH, --out PATH.

Exit codes: 0 success / list / dry-run; 1 a script failed, timed out, or a write/IO error
occurred; 2 usage/validation error (no --only, rejected script, bad path, bad timeout);
3 refused because another tidebar.exe is already running (without --kill-existing).
"""

from __future__ import annotations

import argparse
import copy
import csv
import ctypes
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import check_prd_gates as gate_audit  # noqa: E402  (reuses PRD-STATUS parsing + M0 record rule)

ROOT = TOOLS_DIR.parent
STATUS_REL = "docs/PRD-STATUS.md"
GATE_RUNS_REL = "docs/verify/gate-runs.json"
DEFAULT_LOG_DIR = "docs/verify/m0"
DEFAULT_TIMEOUT_S = 900.0
SUITE = "M0"

VERIFY_SCRIPT_RE = re.compile(r"^tools/verify-[A-Za-z0-9_.-]+\.py$")
M0_GATE_BASENAME = "m0_gate.py"


# ---------------------------------------------------------------------------------------------
# Script whitelist / validation
# ---------------------------------------------------------------------------------------------
def split_only(raw: str | None) -> list[str]:
    if raw is None:
        return []
    return [t for t in re.split(r"[,\s]+", raw.strip()) if t]


def script_scope_error(rel: str) -> str | None:
    """Static whitelist check (no filesystem access). Returns error text or None."""
    norm = rel.replace("\\", "/")
    if norm.startswith("./"):
        norm = norm[2:]
    if not norm or norm != norm.strip():
        return "empty or whitespace script path"
    if re.match(r"^[A-Za-z]:", norm) or norm.startswith("/"):
        return "absolute paths are not allowed"
    parts = [p for p in norm.split("/") if p != ""]
    if any(p in (".", "..") for p in parts):
        return "path traversal is not allowed"
    clean = "/".join(parts)
    if Path(clean).name.lower() == M0_GATE_BASENAME:
        return "refusing to run m0_gate.py (infinite recursion guard)"
    if not clean.startswith("tools/"):
        return "script must live under tools/"
    if not clean.endswith(".py"):
        return "script must be a .py file"
    if not (VERIFY_SCRIPT_RE.match(clean) or clean.startswith("tools/tests/")):
        return "only tools/verify-*.py or tools/tests/*.py scripts are allowed"
    return None


def resolve_script(root: Path, token: str) -> tuple[str | None, str | None]:
    """Resolve a --only token (bare name or repo-relative path) to a safe existing path."""
    raw = token.strip().replace("\\", "/")
    if raw.startswith("./"):
        raw = raw[2:]
    if not raw:
        return None, "empty script name"
    if re.match(r"^[A-Za-z]:", raw) or raw.startswith("/"):
        return None, "absolute paths are not allowed"
    if "/" in raw:
        rel = raw
    else:
        candidates = [c for c in (f"tools/{raw}", f"tools/tests/{raw}") if (root / c).is_file()]
        if len(candidates) > 1:
            return None, "ambiguous script name (exists in both tools/ and tools/tests/)"
        if not candidates:
            return None, "script not found under tools/ or tools/tests/"
        rel = candidates[0]
    norm = "/".join(p for p in rel.split("/") if p != "")
    err = script_scope_error(norm)
    if err:
        return None, err
    target = root / norm
    if not target.is_file():
        return None, "file does not exist"
    try:
        target.resolve().relative_to(root.resolve())
    except ValueError:
        return None, "resolves outside repository root"
    return norm, None


def validate_scripts(root: Path, tokens: list[str]) -> tuple[list[str], list[str]]:
    scripts: list[str] = []
    errors: list[str] = []
    for tok in tokens:
        rel, err = resolve_script(root, tok)
        if err:
            errors.append(f"{tok!r}: {err}")
            continue
        if rel not in scripts:
            scripts.append(rel)
    if not scripts and not errors:
        errors.append("no scripts given")
    return scripts, errors


# ---------------------------------------------------------------------------------------------
# gate-runs.json read / merge / atomic write (native m0_gate / _gate_util schema)
# ---------------------------------------------------------------------------------------------
def resolve_out(root: Path, out_arg: str | Path | None) -> Path:
    raw = str(out_arg) if out_arg else GATE_RUNS_REL
    p = Path(raw)
    return p if p.is_absolute() else (root / p)


def read_gate_runs_strict(path: Path) -> tuple[dict | None, list[str]]:
    """Read gate-runs.json for updating. Never hides corruption (would risk losing history)."""
    path = Path(path)
    if not path.exists():
        return {"runs": {}}, []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return None, [f"cannot parse {path}: {exc}"]
    if not isinstance(data, dict):
        return None, [f"{path}: top-level JSON is not an object"]
    if "runs" in data and not isinstance(data["runs"], dict):
        return None, [f"{path}: 'runs' is not an object"]
    data.setdefault("runs", {})
    return data, []


def make_record(exit_code: int, log_rel: str, suite: str = SUITE, timestamp: str | None = None) -> dict:
    """Exact field set/order written by tools/tests/_gate_util.py:record_run."""
    return {
        "exit_code": int(exit_code),
        "suite": suite,
        "timestamp": timestamp if timestamp is not None else datetime.now(timezone.utc).isoformat(),
        "log": log_rel,
    }


def write_gate_runs_atomic(path: Path, data: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    try:
        tmp.write_text(text, encoding="utf-8", newline="\n")
        os.replace(tmp, path)
    except Exception:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise


def update_gate_runs(path: Path, script_rel: str, record: dict) -> dict:
    """Re-read existing records, merge one record, atomic write; returns merged data."""
    data, errors = read_gate_runs_strict(path)
    if errors or data is None:
        raise RuntimeError("; ".join(errors) or "unable to read gate-runs.json")
    data.setdefault("runs", {})[script_rel] = record
    write_gate_runs_atomic(path, data)
    return data


# ---------------------------------------------------------------------------------------------
# PRD-STATUS candidate discovery (reuses tools/check_prd_gates.py parsing + M0 rule)
# ---------------------------------------------------------------------------------------------
def _latest_record(value):
    fn = getattr(gate_audit, "_latest_record", None)
    if fn is not None:
        return fn(value)
    if isinstance(value, dict):
        return value
    if isinstance(value, list):
        dicts = [v for v in value if isinstance(v, dict)]
        return max(dicts, key=lambda r: str(r.get("timestamp", ""))) if dicts else None
    return None


def collect_candidates(root: Path | str, gate_runs_path: Path | str | None = None) -> dict:
    """Rows whose test column lists .py scripts lacking a passing M0 gate run (read-only)."""
    root = Path(root).resolve()
    gpath = Path(gate_runs_path) if gate_runs_path is not None else (root / GATE_RUNS_REL)
    info: dict = {
        "root": str(root),
        "status_path": str(root / STATUS_REL),
        "gate_runs_path": str(gpath),
        "rows": [],
        "candidates": [],
        "parse_errors": [],
        "gate_errors": [],
        "status_missing": False,
    }
    status_path = root / STATUS_REL
    if not status_path.is_file():
        info["status_missing"] = True
        info["parse_errors"].append(f"{STATUS_REL} missing")
        return info
    rows, parse_errors = gate_audit.parse_status_rows(status_path)
    info["rows"] = rows
    info["parse_errors"] = parse_errors
    data, gate_errors = read_gate_runs_strict(gpath)
    info["gate_errors"] = gate_errors
    runs: dict[str, dict] = {}
    if data is not None:
        for script, value in (data.get("runs") or {}).items():
            rec = _latest_record(value)
            if isinstance(rec, dict):
                runs[str(script)] = rec

    by_script: dict[str, dict] = {}
    for row in rows:
        scripts = [p for p in gate_audit.extract_paths(row["test_cell"]) if p.endswith(".py")]
        for script in scripts:
            rec = runs.get(script)
            if rec is not None and gate_audit.gate_record_ok(rec):
                continue
            reason = "missing_in_gate_runs" if rec is None else "gate_run_not_passed"
            ent = by_script.get(script)
            if ent is None:
                norm = script.replace("\\", "/")
                if norm.startswith("./"):
                    norm = norm[2:]
                scope_err = script_scope_error(norm)
                exists = (root / norm).is_file()
                ent = {
                    "script": norm,
                    "ids": [],
                    "reason": reason,
                    "exists": exists,
                    "allowed": scope_err is None,
                    "runnable": exists and scope_err is None,
                    "scope_error": scope_err,
                }
                by_script[script] = ent
                info["candidates"].append(ent)
            elif reason == "missing_in_gate_runs":
                ent["reason"] = reason
            if row["id"] not in ent["ids"]:
                ent["ids"].append(row["id"])
    return info


def resolve_log_path(script_rel: str, rows: list[dict] | None) -> str:
    """PRD-STATUS registered *.log for this script, else docs/verify/m0/<script-stem>.log."""
    stem = Path(script_rel).stem
    for row in rows or []:
        for art in gate_audit.extract_paths(row.get("art_cell", "")):
            if art.lower().endswith(".log") and Path(art).stem == stem:
                return art.replace("\\", "/")
    return f"{DEFAULT_LOG_DIR}/{stem}.log"


def list_candidates(root: Path, gate_runs_path: Path, out_stream=None) -> int:
    out = out_stream or sys.stdout
    root = Path(root).resolve()
    if not root.is_dir():
        print(f"FAIL: root not found: {root}", file=out)
        return 1
    info = collect_candidates(root, gate_runs_path)
    if info["status_missing"]:
        for e in info["parse_errors"]:
            print(f"FAIL: {e}", file=out)
        return 1
    for e in info["parse_errors"]:
        print(f"WARN: PRD-STATUS parse: {e}", file=out)
    if info["gate_errors"]:
        for e in info["gate_errors"]:
            print(f"FAIL: {e}", file=out)
        return 1
    cands = info["candidates"]
    runnable = [c for c in cands if c["runnable"]]
    print(f"[list] scripts missing a passing M0 gate run: {len(cands)} (runnable: {len(runnable)})", file=out)
    for c in cands:
        log_rel = resolve_log_path(c["script"], info["rows"])
        if c["runnable"]:
            state = "runnable"
        elif not c["exists"]:
            state = "file_missing"
        else:
            state = f"not_allowed: {c['scope_error']}"
        print(
            f"  - {c['script']}  ids={','.join(c['ids'])}  reason={c['reason']}  "
            f"log={log_rel}  [{state}]",
            file=out,
        )
    if not cands:
        print("  (none)", file=out)
    return 0


# ---------------------------------------------------------------------------------------------
# Process / window helpers (real defaults; injectable for pure tests)
# ---------------------------------------------------------------------------------------------
def detect_tidebar() -> list[str]:
    """Return PIDs of running tidebar.exe processes (Windows tasklist; empty elsewhere)."""
    if sys.platform != "win32":
        return []
    try:
        proc = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq tidebar.exe", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
        )
    except Exception:  # noqa: BLE001
        return []
    pids: list[str] = []
    for row in csv.reader((proc.stdout or "").splitlines()):
        if len(row) >= 2 and row[0].strip().lower() == "tidebar.exe":
            pids.append(row[1].strip())
    return pids


def kill_tidebar() -> None:
    """taskkill /F /IM tidebar.exe (only called by --kill-existing or post-run cleanup)."""
    if sys.platform != "win32":
        return
    subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True, text=True,
                   encoding="utf-8", errors="replace", timeout=30)


SHELL_WINDOW_CLASSES = {
    "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
    "Windows.UI.Core.CoreWindow", "MultitaskingViewFrame", "ForegroundStaging",
}
WS_EX_TOOLWINDOW = 0x00000080
SW_MINIMIZE = 6
SW_RESTORE = 9
LARGE_WINDOW_AREA_RATIO = 0.5


def _win32_user32():
    if sys.platform != "win32":
        return None
    try:
        from ctypes import wintypes

        u = ctypes.WinDLL("user32")
        u.FindWindowW.restype = wintypes.HWND
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.IsWindowVisible.restype = wintypes.BOOL
        u.IsIconic.argtypes = [wintypes.HWND]
        u.IsIconic.restype = wintypes.BOOL
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u.ShowWindow.restype = wintypes.BOOL
        u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        u.GetWindowRect.restype = wintypes.BOOL
        u.GetSystemMetrics.argtypes = [ctypes.c_int]
        u.GetSystemMetrics.restype = ctypes.c_int
        u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        u.GetWindowLongW.restype = ctypes.c_long
        u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u.GetWindowThreadProcessId.restype = wintypes.DWORD
        return u
    except Exception:  # noqa: BLE001
        return None


def minimize_orca_and_large() -> list:
    """Minimize visible Orca main windows and large obstructing windows; restored in finally."""
    u = _win32_user32()
    if u is None:
        return []
    from ctypes import wintypes

    screen_w = max(1, int(u.GetSystemMetrics(78)))  # SM_CXVIRTUALSCREEN
    screen_h = max(1, int(u.GetSystemMetrics(79)))  # SM_CYVIRTUALSCREEN
    screen_area = screen_w * screen_h
    own_pid = os.getpid()
    handles: list = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _lp):
        try:
            if not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
                return True
            pid = wintypes.DWORD(0)
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if int(pid.value) == own_pid:
                return True
            cls_buf = ctypes.create_unicode_buffer(128)
            title_buf = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(hwnd, cls_buf, 128)
            u.GetWindowTextW(hwnd, title_buf, 256)
            cls_name, title = cls_buf.value, title_buf.value
            if cls_name in SHELL_WINDOW_CLASSES:
                return True
            ex_style = int(u.GetWindowLongW(hwnd, -20))  # GWL_EXSTYLE
            is_orca = (cls_name == "Chrome_WidgetWin_1" and title == "Orca")
            if ex_style & WS_EX_TOOLWINDOW and not is_orca:
                return True
            large = False
            if not is_orca and screen_area > 0:
                rect = wintypes.RECT()
                if u.GetWindowRect(hwnd, ctypes.byref(rect)):
                    w = max(0, rect.right - rect.left)
                    h = max(0, rect.bottom - rect.top)
                    large = (w * h) >= (LARGE_WINDOW_AREA_RATIO * screen_area)
            if is_orca or large:
                if u.ShowWindow(hwnd, SW_MINIMIZE):
                    handles.append(hwnd)
        except Exception:  # noqa: BLE001
            pass
        return True

    try:
        u.EnumWindows(cb, 0)
    except Exception:  # noqa: BLE001
        pass
    return handles


def restore_windows(handles) -> None:
    u = _win32_user32()
    if u is None:
        return
    for h in reversed(list(handles or [])):
        try:
            u.ShowWindow(h, SW_RESTORE)
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------------------------------------
# Runner core
# ---------------------------------------------------------------------------------------------
def _default_runner(cmd: list, cwd: Path, timeout_s: float):
    return subprocess.run(
        [str(c) for c in cmd], cwd=str(cwd), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout_s,
    )


def _timeout_output(exc: subprocess.TimeoutExpired, timeout_s: float) -> str:
    parts: list[str] = []
    for attr in ("stdout", "stderr"):
        val = getattr(exc, attr, None)
        if val:
            if isinstance(val, bytes):
                val = val.decode("utf-8", errors="replace")
            parts.append(str(val))
    text = "".join(parts)
    if text and not text.endswith("\n"):
        text += "\n"
    return text + f"[run_prd_evidence] TIMEOUT after {timeout_s:g}s\n"


def _read_status_rows(root: Path) -> list[dict]:
    status_path = root / STATUS_REL
    if not status_path.is_file():
        print(f"[evidence] warning: {STATUS_REL} missing; log paths fall back to {DEFAULT_LOG_DIR}/<stem>.log")
        return []
    try:
        rows, _errors = gate_audit.parse_status_rows(status_path)
        return rows
    except Exception as exc:  # noqa: BLE001
        print(f"[evidence] warning: cannot parse {STATUS_REL}: {exc!r}; using fallback log paths")
        return []


def run_evidence(
    root: Path | str = ROOT,
    only: str | None = None,
    out: Path | str | None = None,
    dry_run: bool = False,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    kill_existing: bool = False,
    runner=None,
    detect_fn=None,
    kill_fn=None,
    minimize_fn=None,
    restore_fn=None,
    sleeper=time.sleep,
) -> tuple[int, dict]:
    """Run whitelisted evidence scripts serially and record M0 gate runs.

    `runner(cmd, cwd, timeout_s)`, `detect_fn()`, `kill_fn()`, `minimize_fn()`,
    `restore_fn(handles)` and `sleeper(seconds)` are injectable for pure-Python tests so no
    external program or window operation is ever touched during tests.
    """
    root = Path(root).resolve()
    out_path = resolve_out(root, out)
    mode = "dry_run" if dry_run else "run"
    base_result: dict = {
        "mode": mode,
        "ok": False,
        "root": str(root),
        "out": str(out_path),
        "timeout_s": timeout_s,
        "executed": [],
        "planned": [],
        "killed_existing": False,
    }

    if not root.is_dir():
        print(f"FAIL: root not found: {root}")
        return 1, {**base_result, "error": "root_missing"}
    if timeout_s <= 0:
        print("FAIL: --timeout-s must be > 0")
        return 2, {**base_result, "error": "invalid_timeout"}

    # 1. Resolve the whitelist. No --only -> real execution is forbidden.
    if only is not None:
        tokens = split_only(only)
        if not tokens:
            print("FAIL: --only is empty")
            return 2, {**base_result, "error": "empty_only"}
        scripts, errors = validate_scripts(root, tokens)
        if errors:
            for e in errors:
                print(f"FAIL: {e}")
            return 2, {**base_result, "error": "invalid_scripts", "errors": errors}
    else:
        if not dry_run:
            print("FAIL: refusing to run without --only (use --list or --dry-run without a whitelist)")
            return 2, {**base_result, "error": "only_required"}
        info = collect_candidates(root, out_path)
        if info["status_missing"]:
            for e in info["parse_errors"]:
                print(f"FAIL: {e}")
            return 1, {**base_result, "error": "status_missing"}
        if info["gate_errors"]:
            for e in info["gate_errors"]:
                print(f"FAIL: {e}")
            return 1, {**base_result, "error": "gate_runs_unreadable"}
        scripts = [c["script"] for c in info["candidates"] if c["runnable"]]
        if not scripts:
            print("[dry-run] no missing-record candidate scripts to plan")

    # 2. Validate existing gate-runs.json before doing anything destructive.
    data, gate_errors = read_gate_runs_strict(out_path)
    if gate_errors or data is None:
        for e in gate_errors:
            print(f"FAIL: {e}")
        return 1, {**base_result, "error": "gate_runs_unreadable", "errors": gate_errors}

    rows = _read_status_rows(root)
    plan = [{"script": s, "log": resolve_log_path(s, rows)} for s in scripts]
    base_result["planned"] = plan

    # 3. Dry-run: fake runner, preview only; no logs, no JSON write, no processes/windows.
    if dry_run:
        preview = copy.deepcopy(data)
        preview.setdefault("runs", {})
        records = []
        print(f"[dry-run] simulating {len(plan)} script(s) with a fake runner; "
              f"gate-runs.json NOT written, log files NOT written, no process launched")
        for ent in plan:
            rec = make_record(0, ent["log"])
            preview["runs"][ent["script"]] = rec
            records.append({"script": ent["script"], "log": ent["log"], "record": rec})
            print(f"[dry-run] would record {ent['script']} -> log {ent['log']}")
            print("  " + json.dumps(rec, ensure_ascii=False))
        print(f"[dry-run] target: {out_path} (planned {len(records)} record(s), file unchanged)")
        return 0, {
            **base_result,
            "ok": True,
            "planned": records,
            "summary": {"planned": len(plan), "ran": 0, "passed": 0, "failed": 0},
            "gate_runs_written": False,
        }

    # 4. Real run: injectable hooks (defaults touch the real desktop).
    run = runner if runner is not None else _default_runner
    detect = detect_fn if detect_fn is not None else detect_tidebar
    kill = kill_fn if kill_fn is not None else kill_tidebar
    minimize = minimize_fn if minimize_fn is not None else minimize_orca_and_large
    restore = restore_fn if restore_fn is not None else restore_windows

    def _safe_detect(tag: str) -> list:
        try:
            return list(detect() or [])
        except Exception as exc:  # noqa: BLE001
            print(f"[evidence] warning: tidebar detection failed ({tag}): {exc!r}")
            return []

    def _cleanup(tag: str) -> None:
        running = _safe_detect(tag)
        if not running:
            return
        print(f"[cleanup] {tag}: 结束残留 tidebar.exe 测试进程: {', '.join(map(str, running))}")
        try:
            kill()
        except Exception as exc:  # noqa: BLE001
            print(f"[cleanup] warning: kill failed ({tag}): {exc!r}")
            return
        try:
            sleeper(0.2)
        except Exception:  # noqa: BLE001
            pass

    # 4a. Default safety: refuse if another Tidebar process is already running.
    running = _safe_detect("precheck")
    if running:
        if not kill_existing:
            print("有别的 Tidebar 进程在跑，为避免互斥冲突退出")
            print(f"[precheck] 检测到 tidebar.exe PID: {', '.join(map(str, running))} "
                  f"(如确需结束，显式传 --kill-existing)")
            return 3, {**base_result, "error": "tidebar_running", "tidebar_pids": running}
        print(f"[precheck] --kill-existing: 结束已有 tidebar.exe: {', '.join(map(str, running))}")
        try:
            kill()
            sleeper(0.3)
        except Exception as exc:  # noqa: BLE001
            print(f"FAIL: --kill-existing failed: {exc!r}")
            return 3, {**base_result, "error": "kill_existing_failed"}
        still = _safe_detect("post-kill")
        if still:
            print("有别的 Tidebar 进程在跑，为避免互斥冲突退出")
            print(f"[precheck] taskkill 后 tidebar.exe 仍在运行: {', '.join(map(str, still))}")
            return 3, {**base_result, "error": "tidebar_still_running", "tidebar_pids": still}
        base_result["killed_existing"] = True

    handles: list = []
    results: list[dict] = []
    aborted: str | None = None
    written = 0

    try:
        try:
            handles = minimize() or []
        except Exception as exc:  # noqa: BLE001
            print(f"[evidence] warning: window minimize failed: {exc!r}")
            handles = []

        for ent in plan:
            script = ent["script"]
            log_rel = ent["log"]
            _cleanup("pre-run")
            cmd = [sys.executable, str(root / script)]
            print(f"[evidence] RUN {script} (timeout {timeout_s:g}s)")
            rc = 1
            out_text = ""
            try:
                proc = run(cmd, root, timeout_s)
                rc_raw = getattr(proc, "returncode", 1)
                out_text = (getattr(proc, "stdout", "") or "") + (getattr(proc, "stderr", "") or "")
                rc = int(rc_raw) if rc_raw is not None else 1
            except subprocess.TimeoutExpired as exc:
                rc = 1
                out_text = _timeout_output(exc, timeout_s)
            except Exception as exc:  # noqa: BLE001
                rc = 1
                out_text = f"[run_prd_evidence] runner exception: {exc!r}\n"

            _cleanup("post-run")

            log_path = root / log_rel
            log_error: str | None = None
            try:
                log_path.parent.mkdir(parents=True, exist_ok=True)
                log_path.write_text(out_text, encoding="utf-8", newline="\n")
            except Exception as exc:  # noqa: BLE001
                log_error = repr(exc)
                print(f"[evidence] warning: cannot write log {log_rel}: {log_error}")

            record = make_record(rc, log_rel)
            try:
                update_gate_runs(out_path, script, record)
            except Exception as exc:  # noqa: BLE001
                print(f"FAIL: cannot update {out_path}: {exc}")
                results.append({
                    "script": script, "log": log_rel, "exit_code": rc, "status": "FAIL",
                    "error": f"gate_runs_write_failed: {exc!r}", "log_error": log_error,
                })
                aborted = str(exc)
                break
            written += 1

            status = "PASS" if (rc == 0 and log_error is None) else "FAIL"
            entry = {"script": script, "log": log_rel, "exit_code": rc, "status": status}
            if log_error:
                entry["log_error"] = log_error
            results.append(entry)
            print(f"[evidence] {status} {script} exit={rc} log={log_rel}")
    finally:
        _cleanup("final")
        try:
            restore(handles)
        except Exception as exc:  # noqa: BLE001
            print(f"[evidence] warning: window restore failed: {exc!r}")

    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = len(results) - passed
    ok = (failed == 0 and aborted is None and len(results) == len(plan))
    summary = {"planned": len(plan), "ran": len(results), "passed": passed, "failed": failed}
    print(f"[evidence] SUMMARY: {passed} passed, {failed} failed, "
          f"{len(plan) - len(results)} not run (planned={len(plan)}) -> {out_path}")
    return (0 if ok else 1), {
        **base_result,
        "ok": ok,
        "executed": results,
        "summary": summary,
        "gate_runs_written": written > 0,
        "records_written": written,
        **({"error": "gate_runs_write_failed", "errors": [aborted]} if aborted else {}),
    }


# ---------------------------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="run_prd_evidence.py",
        description="Serial PRD evidence runner + M0 gate-run recorder (m0_gate.py schema).",
        epilog=(
            "Examples:\n"
            "  python tools/run_prd_evidence.py --list\n"
            "  python tools/run_prd_evidence.py --dry-run\n"
            "  python tools/run_prd_evidence.py --dry-run --only verify-panels.py,verify-tray.py\n"
            "  python tools/run_prd_evidence.py --only verify-a04-badge.py,verify-panels.py\n"
            "\nSafety: without --only only --list/--dry-run are allowed. m0_gate.py is rejected.\n"
            "Refuses to run (exit 3) while another tidebar.exe is running unless --kill-existing.\n"
            "Exit codes: 0 ok/list/dry-run; 1 script or IO failure; 2 usage/validation; "
            "3 tidebar.exe already running."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--list", action="store_true",
                    help="read-only: list PRD-STATUS .py test scripts missing a passing M0 gate run")
    ap.add_argument("--only", default=None, metavar="SCRIPTS",
                    help="explicit comma/space-separated whitelist (e.g. verify-a04-badge.py,tools/verify-tray.py)")
    ap.add_argument("--dry-run", action="store_true",
                    help="simulate with a fake runner and print planned records; writes nothing, runs nothing")
    ap.add_argument("--out", default=None, help=f"gate-runs.json path (default {GATE_RUNS_REL}; relative to --root)")
    ap.add_argument("--root", default=None, help="repository root override (default: repo containing this script)")
    ap.add_argument("--timeout-s", type=float, default=DEFAULT_TIMEOUT_S,
                    help=f"per-script timeout seconds (default {DEFAULT_TIMEOUT_S:g})")
    ap.add_argument("--kill-existing", action="store_true",
                    help="if tidebar.exe is already running, run taskkill /F /IM tidebar.exe before starting")
    return ap


def main(
    argv=None,
    *,
    runner=None,
    detect_fn=None,
    kill_fn=None,
    minimize_fn=None,
    restore_fn=None,
    sleeper=time.sleep,
) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.root).resolve() if args.root else ROOT
    if args.list:
        out_path = resolve_out(root, args.out)
        return list_candidates(root, out_path)
    code, _result = run_evidence(
        root,
        only=args.only,
        out=args.out,
        dry_run=args.dry_run,
        timeout_s=args.timeout_s,
        kill_existing=args.kill_existing,
        runner=runner,
        detect_fn=detect_fn,
        kill_fn=kill_fn,
        minimize_fn=minimize_fn,
        restore_fn=restore_fn,
        sleeper=sleeper,
    )
    return code


if __name__ == "__main__":
    sys.exit(main())
