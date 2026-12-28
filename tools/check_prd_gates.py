#!/usr/bin/env python3
"""PRD 50-row formal evidence & gate audit (PRD §8.1 / §8.2 traceability rules).

Reads `docs/PRD-STATUS.md` + `docs/verify/gate-runs.json` (read-only) and classifies each of the
50 PRD rows by *formal evidence completeness* only — it never declares product features done.

For every row it records:
  * `code_missing`        backticked `.blood/.cpp/.h` paths from the code column that do not exist
                          on disk (`未建` / no code path is recorded as `["未建"]`);
  * `test_py_missing`     `.py` test-script paths from the test column missing on disk;
  * `test_script_note`    explanation when the test column lists no `.py` script (e.g. only the
                          `blood test` command, which is run by `tools/tests/run-blood-tests.py`);
  * `artifact_missing`    evidence paths that do not exist, are 0-byte files, or are empty dirs;
  * `formal_files_ready`  true when code + test registration + non-empty artifacts are all present
                          (a `blood test`-only row may be ready with a note);
  * `in_gate_runs_passed` true when every corresponding test script has a recorded gate run whose
                          latest record is `suite == "M0"` and `exit_code == 0`
                          (real schema: {"runs": {"<script path>": {"exit_code", "suite",
                          "timestamp", "log"}}}; list-valued records take the latest by timestamp);
  * `m0_compliant`        for rows marked `已完成`: mirrors tools/check-prd-coverage.py — code
                          exists, at least one `.py` test script listed & present, every `.py`
                          script has a passing M0 gate run, evidence artifacts listed & non-empty.
                          `null` for non-completed rows (use formal_files_ready for those).

Outputs (defaults):
    docs/verify/prd-gate-audit.json     full machine-readable audit (written by default; exit 0)
    docs/verify/prd-gate-missing-runs.json  only with --run-missing (not written by audit mode)

Usage:
    python tools/check_prd_gates.py                 # audit, write JSON, exit 0
    python tools/check_prd_gates.py --strict        # exit 2 if a 已完成 row fails the M0 evidence rule
    python tools/check_prd_gates.py --run-missing A-05,X-02
        # OPT-IN, never run automatically: serially executes the missing/non-passing .py gate
        # scripts registered for those IDs (minimizes Orca first and restores it in finally),
        # writes results to a separate JSON and NEVER edits docs/PRD-STATUS.md or gate-runs.json.
        # Do not use while another agent owns the GUI; audit/selftests never call it.

Exit codes: audit 0 (or 2 with --strict when a completed row is non-compliant, 1 on parse/IO
errors); --run-missing 0 when every executed script passed (or nothing to run), 1 if any script
failed, 2 on invalid IDs (nothing executed).
"""

from __future__ import annotations

import argparse
import ctypes
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRD_REL = "docs/PRD.md"
STATUS_REL = "docs/PRD-STATUS.md"
GATE_RUNS_REL = "docs/verify/gate-runs.json"
DEFAULT_OUT = "docs/verify/prd-gate-audit.json"
DEFAULT_MISSING_OUT = "docs/verify/prd-gate-missing-runs.json"

ID_RE = re.compile(r"^[A-GX]-\d{2}$")
STATUSES = ["未开始", "进行中", "Spike 待定", "已完成", "受限交付"]
BLOOD_TEST_RUNNER = "tools/tests/run-blood-tests.py"
CODE_EXTS = (".blood", ".cpp", ".h")


# ---------------------------------------------------------------------------------------------
# Table parsing (mirrors tools/check-prd-coverage.py so rows match 1:1)
# ---------------------------------------------------------------------------------------------
def split_row(line: str):
    if not line.lstrip().startswith("|"):
        return None
    parts = line.strip().split("|")
    if parts and parts[0].strip() == "":
        parts = parts[1:]
    if parts and parts[-1].strip() == "":
        parts = parts[:-1]
    return [p.strip() for p in parts]


def extract_paths(cell: str) -> list[str]:
    out = []
    for tok in re.findall(r"`([^`]+)`", cell):
        tok = tok.strip()
        if "/" in tok and re.match(r"^[A-Za-z0-9_.\-/]+$", tok) and not re.match(r"^[A-Za-z]:", tok):
            out.append(tok)
    return out


def parse_status_rows(status_path: Path) -> tuple[list[dict], list[str]]:
    rows: list[dict] = []
    errors: list[str] = []
    text = status_path.read_text(encoding="utf-8")
    for lineno, line in enumerate(text.splitlines(), 1):
        cells = split_row(line)
        if not cells:
            continue
        cid = cells[0].strip("`")
        if not ID_RE.match(cid):
            continue
        row = {
            "id": cid,
            "line": lineno,
            "cells": cells,
            "status": cells[1].strip() if len(cells) > 1 else "",
            "code_cell": cells[2] if len(cells) > 2 else "",
            "test_cell": cells[3] if len(cells) > 3 else "",
            "art_cell": cells[4] if len(cells) > 4 else "",
            "note_cell": cells[5] if len(cells) > 5 else "",
        }
        if len(cells) < 6:
            errors.append(f"{cid} (line {lineno}): row has fewer than 6 columns ({len(cells)})")
        if row["status"] not in STATUSES:
            errors.append(f"{cid} (line {lineno}): invalid status {row['status']!r}")
        rows.append(row)
    return rows, errors


def parse_prd_ids(prd_path: Path) -> list[str]:
    if not prd_path.is_file():
        return []
    defined: list[str] = []
    for line in prd_path.read_text(encoding="utf-8").splitlines():
        cells = split_row(line)
        if cells and ID_RE.match(cells[0].strip("`")):
            cid = cells[0].strip("`")
            if cid not in defined:
                defined.append(cid)
    return defined


# ---------------------------------------------------------------------------------------------
# gate-runs.json loading
# ---------------------------------------------------------------------------------------------
def _record_timestamp(rec: dict) -> str:
    ts = rec.get("timestamp")
    return str(ts) if isinstance(ts, str) else ""


def _latest_record(value):
    """Real schema is a single dict per script; accept a list too (latest timestamp wins)."""
    if isinstance(value, dict):
        return value
    if isinstance(value, list) and value:
        dicts = [v for v in value if isinstance(v, dict)]
        if not dicts:
            return None
        return max(dicts, key=_record_timestamp)
    return None


def load_gate_runs(root: Path) -> tuple[dict, list[str]]:
    path = root / GATE_RUNS_REL
    errors: list[str] = []
    if not path.is_file():
        return {}, [f"{GATE_RUNS_REL} missing"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return {}, [f"cannot parse {GATE_RUNS_REL}: {exc}"]
    raw = data.get("runs") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        return {}, [f"{GATE_RUNS_REL} has no 'runs' object"]
    runs: dict[str, dict] = {}
    for script, value in raw.items():
        rec = _latest_record(value)
        if rec is None:
            errors.append(f"{GATE_RUNS_REL}: run entry for {script} is not a record object")
            continue
        runs[str(script)] = rec
    return runs, errors


def gate_record_ok(rec: dict | None) -> bool:
    """M0 rule from check-prd-coverage.py: recorded record with suite M0 and exit_code 0."""
    if not isinstance(rec, dict):
        return False
    return rec.get("exit_code") == 0 and rec.get("suite") == "M0"


# ---------------------------------------------------------------------------------------------
# Row audit
# ---------------------------------------------------------------------------------------------
def _artifact_state(root: Path, rel: str) -> tuple[bool, str]:
    fp = root / rel
    if fp.is_file():
        if fp.stat().st_size > 0:
            return True, ""
        return False, "zero_bytes"
    if fp.is_dir():
        try:
            nonempty = any(True for _ in fp.iterdir())
        except OSError:
            nonempty = False
        return (True, "") if nonempty else (False, "empty_dir")
    return False, "missing"


def audit_row(root: Path, row: dict, runs: dict) -> dict:
    cid = row["id"]
    status = row["status"]
    code_cell = row["code_cell"]
    test_cell = row["test_cell"]
    art_cell = row["art_cell"]

    code_paths = [p for p in extract_paths(code_cell) if p.endswith(CODE_EXTS)]
    if not code_paths or "未建" in code_cell:
        code_missing = ["未建"]
    else:
        code_missing = [p for p in code_paths if not (root / p).is_file()]

    test_py_paths = [p for p in extract_paths(test_cell) if p.endswith(".py")]
    test_py_missing = [p for p in test_py_paths if not (root / p).is_file()]
    blood_test_cmd = "blood test" in test_cell
    test_script_note = None
    if not test_py_paths:
        if blood_test_cmd:
            test_script_note = "测试列为 blood test 命令，无独立黑盒脚本登记"
        elif test_cell.strip() in ("", "-"):
            test_script_note = "测试列未登记测试脚本"
        else:
            test_script_note = "测试列无 .py 黑盒脚本登记（见测试列原文）"

    art_paths = extract_paths(art_cell)
    artifact_missing: list[str] = []
    artifact_issues: dict[str, str] = {}
    for ap in art_paths:
        ok, why = _artifact_state(root, ap)
        if not ok:
            artifact_missing.append(ap)
            artifact_issues[ap] = why

    code_ok = bool(code_paths) and not code_missing
    test_ok = (bool(test_py_paths) and not test_py_missing) or (not test_py_paths and blood_test_cmd)
    artifact_ok = bool(art_paths) and not artifact_missing
    formal_files_ready = code_ok and test_ok and artifact_ok

    if test_py_paths:
        gate_scripts = list(test_py_paths)
    elif blood_test_cmd:
        gate_scripts = [BLOOD_TEST_RUNNER]
    else:
        gate_scripts = []
    gate_runs: dict[str, dict] = {}
    gate_ok = bool(gate_scripts)
    for s in gate_scripts:
        rec = runs.get(s)
        if rec is None:
            gate_runs[s] = {"recorded": False, "ok": False}
            gate_ok = False
        else:
            ok = gate_record_ok(rec)
            gate_runs[s] = {
                "recorded": True,
                "exit_code": rec.get("exit_code"),
                "suite": rec.get("suite"),
                "timestamp": rec.get("timestamp"),
                "log": rec.get("log"),
                "ok": ok,
            }
            if not ok:
                gate_ok = False
    in_gate_runs_passed = bool(gate_scripts) and gate_ok

    completed = status == "已完成"
    m0_compliant = None
    if completed:
        m0_compliant = bool(
            code_ok
            and test_py_paths
            and not test_py_missing
            and in_gate_runs_passed
            and artifact_ok
        )

    issues: list[str] = []
    if code_missing:
        issues.append("code_missing: " + ", ".join(code_missing))
    if test_py_missing:
        issues.append("test_py_missing: " + ", ".join(test_py_missing))
    if completed and not test_py_paths:
        issues.append("completed_without_py_test_script")
    if completed and not art_paths:
        issues.append("completed_without_artifacts")
    if artifact_missing:
        issues.append("artifact_missing: " + ", ".join(f"{p} ({artifact_issues.get(p, '')})" for p in artifact_missing))
    if gate_scripts and not in_gate_runs_passed:
        bad = []
        for s, d in gate_runs.items():
            if not d.get("ok"):
                if not d.get("recorded"):
                    bad.append(f"{s}=not_recorded")
                else:
                    bad.append(f"{s}=exit:{d.get('exit_code')}/suite:{d.get('suite')}")
        issues.append("gate_runs_not_passed: " + ", ".join(bad))

    return {
        "id": cid,
        "status": status,
        "code_paths": code_paths,
        "code_missing": code_missing,
        "test_py_paths": test_py_paths,
        "test_py_missing": test_py_missing,
        "blood_test_cmd": blood_test_cmd,
        "test_script_note": test_script_note,
        "artifact_paths": art_paths,
        "artifact_missing": artifact_missing,
        "artifact_issues": artifact_issues,
        "code_ok": code_ok,
        "test_ok": test_ok,
        "artifact_ok": artifact_ok,
        "formal_files_ready": formal_files_ready,
        "gate_scripts": gate_scripts,
        "gate_runs": gate_runs,
        "in_gate_runs_passed": in_gate_runs_passed,
        "m0_compliant": m0_compliant,
        "issues": issues,
    }


# ---------------------------------------------------------------------------------------------
# Full audit
# ---------------------------------------------------------------------------------------------
def audit(root: Path | str = ROOT) -> dict:
    root = Path(root).resolve()
    status_path = root / STATUS_REL
    if not status_path.is_file():
        raise FileNotFoundError(f"{STATUS_REL} not found under {root}")
    rows, parse_errors = parse_status_rows(status_path)
    runs, gate_errors = load_gate_runs(root)
    audit_rows = [audit_row(root, row, runs) for row in rows]

    ids = [r["id"] for r in rows]
    counts = Counter(ids)
    duplicates = sorted(k for k, v in counts.items() if v > 1)
    prd_ids = parse_prd_ids(root / PRD_REL)
    status_counts = {st: sum(1 for r in audit_rows if r["status"] == st) for st in STATUSES}

    ready = [r for r in audit_rows if r["formal_files_ready"]]
    ready_completed = [r["id"] for r in ready if r["status"] == "已完成"]
    ready_progress = [r["id"] for r in ready if r["status"] == "进行中"]
    ready_other = [r["id"] for r in ready if r["status"] not in ("已完成", "进行中")]

    completed_rows = [r for r in audit_rows if r["status"] == "已完成"]
    compliant_ids = [r["id"] for r in completed_rows if r["m0_compliant"]]
    non_compliant = [{"id": r["id"], "issues": r["issues"]} for r in completed_rows if not r["m0_compliant"]]

    summary = {
        "total_rows": len(audit_rows),
        "unique_ids": len(set(ids)),
        "status_counts": status_counts,
        "formal_files_ready": {
            "total": len(ready),
            "completed": len(ready_completed),
            "in_progress": len(ready_progress),
            "other": len(ready_other),
            "ids_completed": ready_completed,
            "ids_in_progress": ready_progress,
            "ids_other": ready_other,
        },
        "completed": {
            "count": len(completed_rows),
            "m0_compliant_count": len(compliant_ids),
            "all_m0_compliant": len(non_compliant) == 0,
            "compliant_ids": compliant_ids,
            "non_compliant": non_compliant,
        },
        "strict_ok": len(non_compliant) == 0,
        "missing_test_py_ids": [r["id"] for r in audit_rows if r["test_py_missing"]],
        "blood_test_only_ids": [r["id"] for r in audit_rows if r["test_script_note"] and r["blood_test_cmd"]],
        "not_ready_ids": [r["id"] for r in audit_rows if not r["formal_files_ready"]],
        "gate_runs_recorded_scripts": len(runs),
    }

    return {
        "tool": "tools/check_prd_gates.py",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "root": str(root),
        "rules": {
            "completed_requires": [
                "code files exist on disk",
                "at least one .py test script listed and present",
                "every .py test script has a gate-runs.json record with suite=='M0' and exit_code==0 (latest record)",
                "evidence artifacts listed and exist with non-zero size (non-empty dir accepted)",
            ],
            "blood_test_only": "rows whose test column only has `blood test` may have formal_files_ready=true "
                               "with test_script_note, but a 已完成 row still needs a .py script per check-prd-coverage.py",
            "note": "formal_files_ready is formal completeness only; it does not declare product features done",
        },
        "ids": {
            "row_count": len(rows),
            "unique_count": len(set(ids)),
            "duplicate_ids": duplicates,
            "prd_defined_count": len(prd_ids),
            "missing_vs_prd": sorted(set(prd_ids) - set(ids)),
            "extra_vs_prd": sorted(set(ids) - set(prd_ids)),
            "exactly_50_unique": len(set(ids)) == 50 and not duplicates,
        },
        "parse_errors": parse_errors,
        "gate_runs_file": GATE_RUNS_REL,
        "gate_runs_errors": gate_errors,
        "gate_runs_scripts": sorted(runs.keys()),
        "rows": audit_rows,
        "summary": summary,
    }


def resolve_out(root: Path, out_arg: str) -> Path:
    p = Path(out_arg)
    return p if p.is_absolute() else root / p


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(path)


def print_audit(report: dict) -> None:
    print("=" * 100)
    print("PRD formal evidence audit — 50 rows (docs/PRD-STATUS.md + docs/verify/gate-runs.json)")
    print("=" * 100)
    for r in report["rows"]:
        if r["formal_files_ready"]:
            mark = "READY"
        else:
            mark = "MISS "
        comp = ""
        if r["status"] == "已完成":
            comp = " m0=OK" if r["m0_compliant"] else " m0=BAD"
        print(f"{mark} {r['id']} [{r['status']}]{comp} code={'ok' if r['code_ok'] else 'missing'} "
              f"test={'ok' if r['test_ok'] else 'missing'} art={'ok' if r['artifact_ok'] else 'missing'} "
              f"gate={'ok' if r['in_gate_runs_passed'] else 'no'}")
        if r["test_script_note"]:
            print(f"        note: {r['test_script_note']}")
        if r["issues"]:
            print(f"        issues: {'; '.join(r['issues'])}")
    s = report["summary"]
    print("-" * 100)
    print(f"rows={s['total_rows']} unique_ids={s['unique_ids']} status={s['status_counts']}")
    fr = s["formal_files_ready"]
    print(f"formal_files_ready: total={fr['total']} (已完成={fr['completed']}, 进行中={fr['in_progress']}, 其它={fr['other']})")
    c = s["completed"]
    print(f"已完成 rows: {c['count']} — m0 compliant {c['m0_compliant_count']}/{c['count']}"
          f" (all_m0_compliant={c['all_m0_compliant']})")
    for nc in c["non_compliant"]:
        print(f"  NON-COMPLIANT {nc['id']}: {'; '.join(nc['issues'])}")
    if s["blood_test_only_ids"]:
        print(f"blood-test-only rows ({len(s['blood_test_only_ids'])}): {', '.join(s['blood_test_only_ids'][:20])}"
              + (" ..." if len(s["blood_test_only_ids"]) > 20 else ""))
    ids_info = report["ids"]
    print(f"IDs: {ids_info['unique_count']} unique of {ids_info['row_count']} rows; "
          f"vs PRD defined {ids_info['prd_defined_count']} (missing={ids_info['missing_vs_prd']}, extra={ids_info['extra_vs_prd']})")
    if report["parse_errors"]:
        print(f"PARSE ERRORS: {report['parse_errors']}")
    if report["gate_runs_errors"]:
        print(f"GATE RUNS ERRORS: {report['gate_runs_errors']}")
    print("NOTE: formal_files_ready / m0_compliant describe evidence completeness only, not product acceptance.")


# ---------------------------------------------------------------------------------------------
# --run-missing (opt-in; never called by audit/selftests)
# ---------------------------------------------------------------------------------------------
def parse_id_list(raw: str) -> tuple[list[str], list[str]]:
    parts = [p.strip() for p in re.split(r"[,\s]+", raw or "") if p.strip()]
    errors: list[str] = []
    ids: list[str] = []
    for p in parts:
        if not ID_RE.match(p):
            errors.append(f"invalid ID format: {p!r} (expected like A-01, X-11)")
            continue
        if p not in ids:
            ids.append(p)
    if not parts:
        errors.append("--run-missing needs at least one ID (e.g. --run-missing A-05,X-02)")
    return ids, errors


def plan_missing_runs(root: Path | str, ids_arg: str) -> tuple[dict, list[dict], list[dict], int]:
    """Pure planning (no execution): which .py scripts are missing/non-passing for the IDs."""
    root = Path(root).resolve()
    ids, errs = parse_id_list(ids_arg)
    report = audit(root)
    by_id = {r["id"]: r for r in report["rows"]}
    unknown = [i for i in ids if i not in by_id]
    if unknown:
        errs.append("unknown IDs not in PRD-STATUS.md: " + ", ".join(unknown))
    if errs:
        return report, [], [], 2
    runs_plan: list[dict] = []
    skips: list[dict] = []
    seen_scripts: set[str] = set()
    for cid in ids:
        row = by_id[cid]
        for s in row["test_py_paths"]:
            if not (root / s).is_file():
                skips.append({"id": cid, "script": s, "reason": "file_missing_on_disk"})
                continue
            gr = row["gate_runs"].get(s, {})
            if gr.get("ok"):
                skips.append({"id": cid, "script": s, "reason": "already_passed_in_gate_runs"})
                continue
            reason = "missing_in_gate_runs" if not gr.get("recorded") else "gate_run_not_passed"
            if s in seen_scripts:
                for ent in runs_plan:
                    if ent["script"] == s and cid not in ent["ids"]:
                        ent["ids"].append(cid)
                continue
            seen_scripts.add(s)
            runs_plan.append({"script": s, "ids": [cid], "reason": reason})
        if not row["test_py_paths"]:
            note = row["test_script_note"] or "no .py test script registered"
            skips.append({"id": cid, "script": "", "reason": note})
    return report, runs_plan, skips, 0


def _win32_user32():
    if sys.platform != "win32":
        return None
    try:
        from ctypes import wintypes

        u = ctypes.WinDLL("user32")
        u.FindWindowW.restype = wintypes.HWND
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.IsIconic.argtypes = [wintypes.HWND]
        u.IsIconic.restype = wintypes.BOOL
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u.ShowWindow.restype = wintypes.BOOL
        u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        return u
    except Exception:  # noqa: BLE001
        return None


def minimize_orca() -> list:
    """Minimize visible Orca main windows (Chrome_WidgetWin_1 title 'Orca'); restored in finally."""
    u = _win32_user32()
    if u is None:
        return []
    from ctypes import wintypes

    handles: list = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _lp):
        try:
            if u.IsWindowVisible(hwnd):
                cb_ = ctypes.create_unicode_buffer(128)
                tb_ = ctypes.create_unicode_buffer(256)
                u.GetClassNameW(hwnd, cb_, 128)
                u.GetWindowTextW(hwnd, tb_, 256)
                if cb_.value == "Chrome_WidgetWin_1" and tb_.value == "Orca" and not u.IsIconic(hwnd):
                    if u.ShowWindow(hwnd, 6):  # SW_MINIMIZE
                        handles.append(hwnd)
        except Exception:
            pass
        return True

    try:
        u.EnumWindows(cb, 0)
    except Exception:
        pass
    return handles


def restore_orca(handles) -> None:
    u = _win32_user32()
    if u is None:
        return
    for h in handles or []:
        try:
            u.ShowWindow(h, 9)  # SW_RESTORE
        except Exception:
            pass


def _default_runner(cmd: list[str], cwd: Path, timeout: float):
    return subprocess.run([str(c) for c in cmd], cwd=str(cwd), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def run_missing(root: Path | str, ids_arg: str, out_path: Path | str,
                timeout_s: float = 300.0, runner=None, minimize_fn=None, restore_fn=None
                ) -> tuple[int, dict]:
    """Serially execute missing/non-passing .py gate scripts for the given IDs.

    Never touches docs/PRD-STATUS.md or gate-runs.json; results go to `out_path` only.
    `runner`, `minimize_fn` and `restore_fn` are injectable for pure tests (no real programs).
    """
    root = Path(root).resolve()
    report, runs_plan, skips, code = plan_missing_runs(root, ids_arg)
    ids, errs = parse_id_list(ids_arg)
    out_path = resolve_out(root, str(out_path)) if not Path(out_path).is_absolute() else Path(out_path)
    if code != 0:
        result = {
            "mode": "run_missing", "ok": False, "error": "invalid_arguments", "errors": errs,
            "ids_requested": ids, "executed": [], "skipped": [], "prd_status_modified": False,
        }
        return 2, result

    minimize = minimize_fn if minimize_fn is not None else minimize_orca
    restore = restore_fn if restore_fn is not None else restore_orca
    run = runner if runner is not None else _default_runner
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    handles: list = []
    results: list[dict] = []
    try:
        try:
            handles = minimize() or []
        except Exception as exc:  # noqa: BLE001
            print(f"[run-missing] warning: Orca minimize failed: {exc!r}", flush=True)
            handles = []
        for ent in runs_plan:
            script_path = root / ent["script"]
            cmd = [sys.executable, str(script_path)]
            print(f"[run-missing] RUN {ent['script']} (ids={','.join(ent['ids'])}, reason={ent['reason']})", flush=True)
            rec = {"script": ent["script"], "ids": ent["ids"], "reason": ent["reason"],
                   "exit_code": None, "status": "FAIL", "log_tail": ""}
            try:
                proc = run(cmd, root, timeout_s)
                rc = getattr(proc, "returncode", None)
                out = (getattr(proc, "stdout", "") or "") + (getattr(proc, "stderr", "") or "")
                rec["exit_code"] = rc
                rec["status"] = "PASS" if rc == 0 else "FAIL"
                rec["log_tail"] = str(out)[-1200:]
            except subprocess.TimeoutExpired:
                rec["status"] = "FAIL"
                rec["error"] = f"timeout after {timeout_s:.0f}s"
            except Exception as exc:  # noqa: BLE001
                rec["status"] = "FAIL"
                rec["error"] = repr(exc)
            results.append(rec)
            print(f"[run-missing] {rec['status']} {ent['script']} exit={rec['exit_code']} {rec.get('error', '')}", flush=True)
    finally:
        try:
            restore(handles)
        except Exception:  # noqa: BLE001
            pass

    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = sum(1 for r in results if r["status"] != "PASS")
    result = {
        "mode": "run_missing",
        "ok": failed == 0,
        "root": str(root),
        "ids_requested": ids,
        "started_at": started,
        "finished_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "executed": results,
        "skipped": skips,
        "summary": {"planned": len(runs_plan), "ran": len(results), "passed": passed, "failed": failed},
        "prd_status_modified": False,
        "gate_runs_modified": False,
        "note": "Results are written to this JSON only; docs/PRD-STATUS.md and gate-runs.json are never edited. "
                "Integrator/lead assigns the verdict and records the gate run separately.",
    }
    write_json(out_path, result)
    print(f"SUMMARY {passed} passed, {failed} failed, {len(skips)} skipped (planned={len(runs_plan)}) -> {out_path}")
    return (0 if failed == 0 else 1), result


# ---------------------------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="check_prd_gates.py",
        description="Audit formal evidence completeness for the 50 PRD-STATUS rows (read-only).",
        epilog=(
            "Exit codes: audit 0 by default; with --strict 2 if any 已完成 row fails the M0 evidence rule; "
            "1 on parse/IO error. --run-missing: 0 all passed/nothing to run, 1 a script failed, 2 invalid IDs.\n"
            "Examples:\n"
            "  python tools/check_prd_gates.py\n"
            "  python tools/check_prd_gates.py --strict --out docs/verify/prd-gate-audit.json\n"
            "  python tools/check_prd_gates.py --run-missing A-05,X-02   # opt-in; minimizes Orca; no GUI other agents\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--root", default=None, help="repository root override (default: repo containing this script)")
    ap.add_argument("--out", default=DEFAULT_OUT, help=f"audit JSON output (default {DEFAULT_OUT}, relative to root)")
    ap.add_argument("--strict", action="store_true",
                    help="exit 2 when a 已完成 row is not M0-compliant (default: audit always exits 0)")
    ap.add_argument("--run-missing", default=None, metavar="IDS",
                    help="OPT-IN: serially run missing/non-passing .py gate scripts for comma-separated IDs; "
                         "writes --missing-out JSON only, never edits PRD-STATUS.md; minimizes/restores Orca")
    ap.add_argument("--missing-out", default=DEFAULT_MISSING_OUT,
                    help=f"result JSON for --run-missing (default {DEFAULT_MISSING_OUT})")
    ap.add_argument("--missing-timeout", type=float, default=300.0, help="per-script timeout seconds (default 300)")
    return ap


def main(argv=None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    root = Path(args.root).resolve() if args.root else ROOT

    if args.run_missing is not None:
        if args.missing_timeout <= 0:
            print("FAIL: --missing-timeout must be > 0", file=sys.stderr)
            return 2
        try:
            code, result = run_missing(root, args.run_missing, args.missing_out, args.missing_timeout)
        except FileNotFoundError as exc:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
        if code == 2:
            print(f"FAIL: {'; '.join(result.get('errors', []))}", file=sys.stderr)
        return code

    try:
        report = audit(root)
    except FileNotFoundError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    out_path = resolve_out(root, args.out)
    write_json(out_path, report)
    print_audit(report)
    print(f"[check_prd_gates] report written: {out_path}")
    if args.strict and not report["summary"]["completed"]["all_m0_compliant"]:
        print("[check_prd_gates] STRICT FAIL: at least one 已完成 row does not satisfy the M0 evidence rule")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
