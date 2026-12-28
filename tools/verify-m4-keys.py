#!/usr/bin/env python3
"""PRD M4 hard-gate automation: Win-key / Win+combo 50-press stress + B-03 elevation guard.

SAFETY FIRST (this script injects real keyboard input only with explicit `--run`):
  * DEFAULT MODE IS `--selftest`: pure logic tests only. It never starts Tidebar and never
    injects a single key. Real stress input only runs with `--run` on a quiet desktop.
  * `Win+L` is NEVER sent by default: it would lock the workstation immediately. It is reported
    as `SKIPPED_BY_SAFETY` ("Win+L 自动连击因防锁屏默认跳过"). Only an explicit `--allow-win-l`
    enables it, and then only ONE press is sent (after locking, further synthetic keys would
    land on the lock screen).
  * No UAC / `ShellExecute runas` is ever used. The "administrator foreground" boundary (PRD
    B-03 / §7.4) is verified by a static check of win/hotkeys.cpp (TokenElevation guard,
    pass-through branch, DEAD-code free) and recorded as `admin_foreground_test =
    "STATIC_CODE_CHECK"`. Optional `--run-elevated-self` only runs a smoke pass when the user
    manually starts this script from an elevated terminal (both script + Tidebar elevated; it
    does NOT exercise the non-elevated guard and is labelled as such).
  * Window cleanup only closes NEW Run dialogs (class `#32770`, title 运行/Run) and NEW
    Explorer windows (CabinetWClass/ExploreWClass) created during the run. Pre-existing
    Explorer windows are snapshotted before the test and NEVER closed. No process is killed by
    name; only the Tidebar instance and anchor dummy this script started are stopped.
  * Pacing matches human fast typing: key hold 25 ms, gap 45 ms, round gap 150 ms;
    5 rounds x 10 presses = 50 presses per combo (validated bounds, `--rounds/--per-round`).
  * Before running: Orca is minimized (restored in finally); after running: Tidebar is closed
    cleanly, anchor/dummy windows stopped, desktop un-minimized (Win+D if needed), Orca
    restored, and `%APPDATA%\\Tidebar` restored from a backup.

Checks recorded under `--run` (JSON: docs/verify/m4-keys-report.json):
  * Win single tap x50: each press opens Tidebar's start panel (height grows within 300 ms),
    then Esc closes it; every press counted.
  * Win+E x50: opens new File Explorer window(s) (system behavior preserved), NEVER opens the
    Tidebar start panel; new Explorer windows closed after each round.
  * Win+R x50: opens the Run dialog (#32770 运行/Run), NEVER opens Tidebar start; new Run
    dialogs closed (WM_CLOSE/Esc) after each round.
  * Win+D x50: toggles desktop on/off (anchor dummy IsIconic matches press parity), never
    opens Tidebar start; desktop restored after each round.
  * Win+1 x50: never opens Tidebar start; system/Tidebar slot action recorded; new Explorer
    windows cleaned; any other new window is reported (not force-closed).
  * Win+L: `SKIPPED_BY_SAFETY` unless `--allow-win-l` (single press, explicit).
  * After all rounds: keyboard remains responsive (Win tap still opens start panel), Win key
    is not stuck, desktop not left minimized.

Usage:
    python tools/verify-m4-keys.py                     # == --selftest (safe, no input)
    python tools/verify-m4-keys.py --selftest
    python tools/verify-m4-keys.py --run               # real GUI stress (quiet desktop)
    python tools/verify-m4-keys.py --run --rounds 5 --per-round 10
    python tools/verify-m4-keys.py --run --allow-win-l # DANGER: locks the workstation once

Exit code: 0 when no FAIL (SKIPPED_BY_SAFETY is tolerated), 1 otherwise.
"""

from __future__ import annotations

import argparse
import ctypes
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "dist", "tidebar.exe")
DUMMY_SRC = os.path.join(ROOT, "tools", "dummy_window.cpp")
HOTKEYS_SRC = os.path.join(ROOT, "win", "hotkeys.cpp")
CFG_DIR = os.path.join(os.environ.get("APPDATA", ""), "Tidebar")
DEFAULT_REPORT = os.path.join(ROOT, "docs", "verify", "m4-keys-report.json")
IS_WIN = os.name == "nt"

# ---- key / pacing constants -----------------------------------------------------------------
VK_LWIN = 0x5B
VK_ESCAPE = 0x1B
VK_E = 0x45
VK_R = 0x52
VK_D = 0x44
VK_L = 0x4C
VK_1 = 0x31

HOLD_MS = 25
GAP_MS = 45
ROUND_GAP_MS = 150
DEFAULT_ROUNDS = 5
DEFAULT_PER_ROUND = 10
PANEL_OBSERVE_MS = 300

PASS, FAIL, SKIPPED = "PASS", "FAIL", "SKIPPED_BY_SAFETY"

SAFE_COMBOS = [
    ("win_tap", "Win 单按"),
    ("win+e", "Win+E（文件资源管理器）"),
    ("win+r", "Win+R（运行对话框）"),
    ("win+d", "Win+D（显示桌面切换）"),
    ("win+1", "Win+1（任务栏数字切换）"),
]
WIN_L_COMBO = ("win+l", "Win+L（锁屏）")
COMBO_VK = {"e": VK_E, "r": VK_R, "d": VK_D, "l": VK_L, "1": VK_1}

log_lines: list[str] = []
results: list[dict] = []
g_hwnd = 0
tb = None
anchor_proc = None
anchor_hwnd = 0
P = X = V = u = None
IS_USER_ADMIN_HINT = ""


def _load_helpers():
    global P, X, V, u
    spec = importlib.util.spec_from_file_location("verify_panels_mod", os.path.join(ROOT, "tools", "verify-panels.py"))
    P = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(P)
    X = P.X
    V = P.V
    u = X.u


_load_helpers()

from PIL import ImageGrab  # noqa: E402,F401  (imported by the shared verify helpers; not used here)


# ---------------------------------------------------------------------------------------------
# Pure logic helpers (exercised by --selftest; no Win32 calls)
# ---------------------------------------------------------------------------------------------
def validate_pacing(rounds: int, per_round: int, hold_ms: int, gap_ms: int, round_gap_ms: int) -> list[str]:
    errs: list[str] = []
    if not (1 <= rounds <= 20):
        errs.append(f"rounds={rounds} out of bounds 1..20")
    if not (1 <= per_round <= 50):
        errs.append(f"per-round={per_round} out of bounds 1..50")
    if not (10 <= hold_ms <= 200):
        errs.append(f"hold-ms={hold_ms} out of bounds 10..200")
    if not (20 <= gap_ms <= 500):
        errs.append(f"gap-ms={gap_ms} out of bounds 20..500")
    if not (50 <= round_gap_ms <= 2000):
        errs.append(f"round-gap-ms={round_gap_ms} out of bounds 50..2000")
    return errs


def build_combo_plan(allow_win_l: bool) -> list[dict]:
    plan = [{"key": k, "label": lab, "dangerous": False} for k, lab in SAFE_COMBOS]
    if allow_win_l:
        plan.append({"key": WIN_L_COMBO[0], "label": WIN_L_COMBO[1], "dangerous": True})
    return plan


def combo_keys(combo_key: str) -> list[int]:
    """Virtual-key sequence pressed for a combo (Win first, then the other key)."""
    if combo_key == "win_tap":
        return [VK_LWIN]
    parts = combo_key.lower().split("+")
    if len(parts) != 2 or parts[0] != "win" or parts[1] not in COMBO_VK:
        raise ValueError(f"unknown combo: {combo_key!r}")
    return [VK_LWIN, COMBO_VK[parts[1]]]


def is_run_dialog(cls: str, title: str) -> bool:
    if cls != "#32770":
        return False
    t = (title or "").strip()
    tl = t.lower()
    return ("运行" in t) or tl in ("run", "run...", "run…")


def is_explorer_window(cls: str) -> bool:
    return cls in ("CabinetWClass", "ExploreWClass")


def select_windows_to_clean(preexisting: set, windows: list[dict], protected: set) -> list[dict]:
    """New Run dialogs + new Explorer windows only; pre-existing/protected windows are never selected."""
    out = []
    for w in windows:
        hwnd = int(w.get("hwnd", 0))
        if not hwnd or hwnd in preexisting or hwnd in protected:
            continue
        cls = w.get("cls", "")
        title = w.get("title", "")
        if is_run_dialog(cls, title):
            out.append({"hwnd": hwnd, "cls": cls, "title": title, "kind": "run"})
        elif is_explorer_window(cls):
            out.append({"hwnd": hwnd, "cls": cls, "title": title, "kind": "explorer"})
    return out


def unexpected_new_windows(preexisting: set, windows: list[dict], protected: set) -> list[dict]:
    """Visible windows that are new, not ours and not cleanup candidates (reported, not closed)."""
    out = []
    for w in windows:
        hwnd = int(w.get("hwnd", 0))
        if not hwnd or hwnd in preexisting or hwnd in protected:
            continue
        cls = w.get("cls", "")
        title = w.get("title", "")
        if is_run_dialog(cls, title) or is_explorer_window(cls):
            continue
        out.append({"hwnd": hwnd, "cls": cls, "title": title})
    return out


def win_l_safety_entry(allow_win_l: bool) -> dict:
    if allow_win_l:
        return {
            "name": "Win+L 组合连击（显式 --allow-win-l）",
            "status": "PENDING",
            "detail": "explicit --allow-win-l: 仅发送一次 Win+L（发送后工作站会立即锁屏；"
                      "为避免在锁屏界面继续打字，不再重复；PRD 的 50 连击不适用于锁屏键）。",
        }
    return {
        "name": "Win+L 组合 50 连击",
        "status": SKIPPED,
        "detail": "Win+L 自动连击因防锁屏默认跳过（避免把用户锁在屏幕外）。"
                  "如需人工验证请显式传 --allow-win-l（不推荐无人值守/远程桌面）；"
                  "报告如实记录为 SKIPPED_BY_SAFETY。",
    }


def check_admin_guard_source(text: str) -> dict:
    """Static verification that win/hotkeys.cpp contains the B-03 elevation pass-through guard."""
    checks = {
        "has_token_elevation": "TokenElevation" in text,
        "has_query_pid_elevated": "query_pid_elevated" in text,
        "has_self_elevated": "self_elevated" in text,
        "has_foreground_blocks_us": "foreground_blocks_us" in text,
        "hook_calls_foreground_guard": bool(re.search(r"if\s*\(\s*foreground_blocks_us\(\)\s*\)", text)),
        "guard_branch_passes_through": bool(
            re.search(r"if\s*\(\s*foreground_blocks_us\(\)\s*\)\s*\{[\s\S]{0,1400}?CallNextHookEx", text)),
        "test_keys_injection_switch": ("TIDEBAR_TEST_KEYS" in text and "injected_ok" in text
                                       and "LLKHF_INJECTED" in text),
        "system_combos_not_owned": ("owns_win_combo" in text and "default:" in text
                                   and "return CallNextHookEx(nullptr, code, wp, lp); // system combo" in text),
    }
    checks["all_ok"] = all(checks.values())
    return checks


def assemble_report(results_list: list[dict], extra: dict) -> dict:
    passed = sum(1 for r in results_list if r.get("status") == PASS)
    failed = sum(1 for r in results_list if r.get("status") == FAIL)
    skipped = sum(1 for r in results_list if r.get("status") == SKIPPED)
    report = {
        "script": "tools/verify-m4-keys.py",
        "mode": extra.get("mode", "selftest"),
        "pacing": extra.get("pacing", {}),
        "safety": extra.get("safety", {}),
        "results": results_list,
        "admin_foreground_test": extra.get("admin_foreground_test", {}),
        "system_windows": extra.get("system_windows", {}),
        "keyboard_not_wedged": extra.get("keyboard_not_wedged"),
        "desktop_restored": extra.get("desktop_restored"),
        "summary": {"passed": passed, "failed": failed, "skipped_by_safety": skipped},
        "result": "PASS" if failed == 0 else "FAIL",
    }
    return report


def effective_mode(args) -> tuple[str, str]:
    if args.run and args.selftest:
        return "", "--run and --selftest are mutually exclusive"
    if args.run:
        return "run", ""
    return "selftest", ""


# ---------------------------------------------------------------------------------------------
# Selftest (no Tidebar, no key injection)
# ---------------------------------------------------------------------------------------------
def run_selftest() -> int:
    checks: list[tuple[str, bool, str]] = []

    def ck(name, cond, detail=""):
        checks.append((name, bool(cond), str(detail)))
        print(("SELFTEST PASS " if cond else "SELFTEST FAIL ") + name + (f" :: {detail}" if detail != "" else ""))

    plan = build_combo_plan(False)
    keys = [p["key"] for p in plan]
    ck("default combo plan has the 5 safe combos and excludes win+l",
          keys == ["win_tap", "win+e", "win+r", "win+d", "win+1"] and "win+l" not in keys, keys)
    entry = win_l_safety_entry(False)
    ck("win+l default entry is SKIPPED_BY_SAFETY with anti-lock-screen explanation",
          entry["status"] == SKIPPED and "防锁屏" in entry["detail"] and "Win+L" in entry["detail"], entry)
    plan_l = build_combo_plan(True)
    ck("--allow-win-l adds win+l as the last, dangerous entry",
          [p["key"] for p in plan_l][-1] == "win+l" and plan_l[-1]["dangerous"] is True, plan_l[-1])
    ck("combo virtual-key sequences: win_tap=[WIN], win+e=[WIN,E], win+l=[WIN,L]",
          combo_keys("win_tap") == [VK_LWIN] and combo_keys("win+e") == [VK_LWIN, VK_E]
          and combo_keys("win+l") == [VK_LWIN, VK_L])
    try:
        combo_keys("win+l+alt")
        bad_combo_rejected = False
    except ValueError:
        bad_combo_rejected = True
    ck("unknown combo rejected", bad_combo_rejected)

    errs_default = validate_pacing(DEFAULT_ROUNDS, DEFAULT_PER_ROUND, HOLD_MS, GAP_MS, ROUND_GAP_MS)
    ck("default pacing valid: 5 rounds x 10 = 50 presses, 25/45/150 ms",
          errs_default == [] and DEFAULT_ROUNDS * DEFAULT_PER_ROUND == 50
          and (HOLD_MS, GAP_MS, ROUND_GAP_MS) == (25, 45, 150), errs_default)
    bad_cases = [
        (0, 10, 25, 45, 150), (5, 0, 25, 45, 150), (5, 10, 1, 45, 150),
        (5, 10, 25, 5, 150), (5, 10, 25, 45, 10), (99, 10, 25, 45, 150),
    ]
    ck("pacing bounds reject invalid values", all(validate_pacing(*c) for c in bad_cases),
          [len(validate_pacing(*c)) for c in bad_cases])

    ck("run-dialog recognizer matches #32770 运行/Run only",
          is_run_dialog("#32770", "运行") and is_run_dialog("#32770", "Run")
          and is_run_dialog("#32770", "Run...") and not is_run_dialog("#32770", "记事本")
          and not is_run_dialog("CabinetWClass", "Run"))
    ck("explorer recognizer matches CabinetWClass/ExploreWClass",
          is_explorer_window("CabinetWClass") and is_explorer_window("ExploreWClass")
          and not is_explorer_window("#32770") and not is_explorer_window("Notepad"))

    pre = {100, 101, 200, 201}
    windows = [
        {"hwnd": 100, "cls": "CabinetWClass", "title": "SYSTEM (old explorer)"},
        {"hwnd": 101, "cls": "#32770", "title": "运行"},
        {"hwnd": 102, "cls": "CabinetWClass", "title": "新资源管理器窗口"},
        {"hwnd": 103, "cls": "ExploreWClass", "title": "New Explore"},
        {"hwnd": 104, "cls": "#32770", "title": "运行"},
        {"hwnd": 105, "cls": "#32770", "title": "属性"},
        {"hwnd": 106, "cls": "Notepad", "title": "文档"},
        {"hwnd": 107, "cls": "CabinetWClass", "title": "protected"},
        {"hwnd": 200, "cls": "Notepad", "title": "old notepad"},
    ]
    to_clean = select_windows_to_clean(pre, windows, protected={107})
    cleaned_ids = sorted(w["hwnd"] for w in to_clean)
    ck("cleanup set = only NEW run dialogs + NEW explorer windows (never pre-existing/protected)",
          cleaned_ids == [102, 103, 104] and all(w["hwnd"] not in pre for w in to_clean),
          [(w["hwnd"], w["kind"]) for w in to_clean])
    unexpected = unexpected_new_windows(pre, windows, protected={107})
    ck("unexpected new windows set excludes pre-existing, ours and cleanup candidates",
          sorted(w["hwnd"] for w in unexpected) == [105, 106],
          [(w["hwnd"], w["cls"]) for w in unexpected])

    hotkeys_text = ""
    if os.path.isfile(HOTKEYS_SRC):
        hotkeys_text = open(HOTKEYS_SRC, "r", encoding="utf-8", errors="replace").read()
    admin = check_admin_guard_source(hotkeys_text)
    ck("static admin-foreground guard in win/hotkeys.cpp: TokenElevation + pass-through branch",
          admin["all_ok"] is True, admin)
    dead = check_admin_guard_source("TokenElevation query_pid_elevated self_elevated foreground_blocks_us")
    ck("static admin check fails when the hook guard branch is missing (not fooled by names only)",
          dead["all_ok"] is False and dead["hook_calls_foreground_guard"] is False, dead)

    rep = assemble_report(
        [{"name": "a", "status": PASS}, {"name": "b", "status": SKIPPED}, win_l_safety_entry(False)],
        {"mode": "selftest", "pacing": {"total_per_combo": 50}})
    ck("report assembly counts PASS/SKIPPED separately and passes with only skips",
          rep["result"] == "PASS" and rep["summary"] == {"passed": 1, "failed": 0, "skipped_by_safety": 2},
          rep["summary"])
    rep_fail = assemble_report([{"name": "x", "status": FAIL}, {"name": "y", "status": PASS}], {})
    ck("report assembly fails when any check FAILs", rep_fail["result"] == "FAIL"
       and rep_fail["summary"]["failed"] == 1, rep_fail["summary"])

    a_default = parse_args([])
    a_run = parse_args(["--run"])
    a_both = parse_args(["--run", "--selftest"])
    a_l = parse_args(["--run", "--allow-win-l"])
    ck("mode: default is selftest, --run enables input, --run+--selftest rejected",
          effective_mode(a_default) == ("selftest", "") and effective_mode(a_run) == ("run", "")
          and effective_mode(a_both)[0] == "" and a_l.allow_win_l is True,
          (effective_mode(a_default), effective_mode(a_both)))
    ok = all(c[1] for c in checks)
    print(f"SELFTEST {'PASS' if ok else 'FAIL'} {sum(1 for c in checks if c[1])}/{len(checks)}")
    return 0 if ok else 1


# ---------------------------------------------------------------------------------------------
# Win32 helpers for the real (`--run`) path
# ---------------------------------------------------------------------------------------------

def _setup_win32():
    for fn, args, res in [
        ("GetForegroundWindow", [], wintypes.HWND),
        ("SetForegroundWindow", [wintypes.HWND], wintypes.BOOL),
        ("FindWindowW", [wintypes.LPCWSTR, wintypes.LPCWSTR], wintypes.HWND),
        ("IsWindow", [wintypes.HWND], wintypes.BOOL),
        ("IsWindowVisible", [wintypes.HWND], wintypes.BOOL),
        ("IsIconic", [wintypes.HWND], wintypes.BOOL),
        ("ShowWindow", [wintypes.HWND, ctypes.c_int], wintypes.BOOL),
        ("GetWindowRect", [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
        ("GetClassNameW", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
        ("GetWindowTextW", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
        ("GetWindowThreadProcessId", [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
        ("PostMessageW", [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t], wintypes.BOOL),
        ("MapVirtualKeyW", [ctypes.c_uint, ctypes.c_uint], ctypes.c_uint),
        ("GetAsyncKeyState", [ctypes.c_int], ctypes.c_short),
        ("GetDpiForSystem", [], ctypes.c_uint),
        ("SystemParametersInfoW", [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT], wintypes.BOOL),
    ]:
        try:
            getattr(u, fn).argtypes = args
        except Exception:
            pass
        try:
            getattr(u, fn).restype = res
        except Exception:
            pass
    try:
        u.SetProcessDPIAware()
    except Exception:
        pass


def _key_down(vk: int) -> None:
    scan = u.MapVirtualKeyW(vk, 0) & 0xFF
    u.keybd_event(vk, scan, 0, 0)


def _key_up(vk: int) -> None:
    scan = u.MapVirtualKeyW(vk, 0) & 0xFF
    u.keybd_event(vk, scan, 2, 0)


def _key_tap(vk: int, hold_ms: int = 30, gap_ms: int = 50) -> None:
    _key_down(vk)
    time.sleep(max(0.005, hold_ms / 1000.0))
    _key_up(vk)
    time.sleep(max(0.005, gap_ms / 1000.0))


def _press_combo(combo_key: str, hold_ms: int, gap_ms: int) -> None:
    keys = combo_keys(combo_key)
    if combo_key == "win_tap":
        _key_down(VK_LWIN)
        time.sleep(hold_ms / 1000.0)
        _key_up(VK_LWIN)
        return
    _key_down(VK_LWIN)
    time.sleep(hold_ms / 1000.0)
    for vk in keys[1:]:
        _key_down(vk)
        time.sleep(hold_ms / 1000.0)
        _key_up(vk)
    _key_up(VK_LWIN)
    time.sleep(gap_ms / 1000.0)


def _win_dip():
    rc = X.wrect(g_hwnd)
    s = X.scale_of(g_hwnd) or 1.0
    return (rc.right - rc.left) / s, (rc.bottom - rc.top) / s


def _wait_tidebar_open(timeout_s: float):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout_s:
        try:
            X.pump()
            w, h = _win_dip()
            if h > 180.0:
                return True, (w, h)
        except Exception:
            pass
        time.sleep(0.025)
    try:
        return False, _win_dip()
    except Exception:
        return False, (0.0, 0.0)


def _wait_bar(timeout_s: float = 1.6) -> bool:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout_s:
        try:
            X.pump()
            _, h = _win_dip()
            if 40.0 < h < 180.0:
                return True
        except Exception:
            pass
        time.sleep(0.05)
    return False


def _close_tidebar_panel(timeout_s: float = 2.0) -> bool:
    if _wait_bar(0.15):
        return True
    _key_tap(VK_ESCAPE, hold_ms=25, gap_ms=80)
    return _wait_bar(timeout_s)


def _cls_title(hwnd):
    cb = ctypes.create_unicode_buffer(128)
    tb_ = ctypes.create_unicode_buffer(256)
    u.GetClassNameW(hwnd, cb, 128)
    u.GetWindowTextW(hwnd, tb_, 256)
    return cb.value, tb_.value


def enum_visible_windows() -> list[dict]:
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _lp):
        try:
            if u.IsWindowVisible(hwnd):
                cls, title = _cls_title(hwnd)
                pid = wintypes.DWORD(0)
                u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if cls:
                    out.append({"hwnd": int(hwnd), "cls": cls, "title": title, "pid": int(pid.value)})
        except Exception:
            pass
        return True

    u.EnumWindows(cb, 0)
    return out


def close_hwnd_soft(hwnd: int, wait_s: float = 1.6) -> bool:
    if not hwnd or not u.IsWindow(hwnd):
        return True
    try:
        u.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    except Exception:
        return False
    t0 = time.monotonic()
    while time.monotonic() - t0 < wait_s:
        X.pump()
        if not u.IsWindow(hwnd):
            return True
        time.sleep(0.06)
    # Run dialog may ignore WM_CLOSE in some states: try Esc only if it is the foreground window.
    try:
        if u.GetForegroundWindow() == hwnd:
            _key_tap(VK_ESCAPE, hold_ms=25, gap_ms=80)
            t1 = time.monotonic()
            while time.monotonic() - t1 < 1.0:
                X.pump()
                if not u.IsWindow(hwnd):
                    return True
                time.sleep(0.06)
    except Exception:
        pass
    return not u.IsWindow(hwnd)


def _minimize_orca() -> list:
    handles = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _lp):
        try:
            if u.IsWindowVisible(hwnd):
                cls, title = _cls_title(hwnd)
                if cls == "Chrome_WidgetWin_1" and title == "Orca" and not u.IsIconic(hwnd):
                    if u.ShowWindow(hwnd, 6):
                        handles.append(hwnd)
        except Exception:
            pass
        return True

    try:
        u.EnumWindows(cb, 0)
    except Exception:
        pass
    return handles


def _restore_orca(handles) -> None:
    for h in handles or []:
        try:
            if u.IsWindow(h):
                u.ShowWindow(h, 9)
        except Exception:
            pass


def running_tidebar_pids() -> list[int]:
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq tidebar.exe", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True, timeout=15)
    except Exception:
        return []
    pids = []
    for line in (out.stdout or "").splitlines():
        if "tidebar.exe" not in line.lower():
            continue
        parts = [p.strip().strip('"') for p in line.split(",")]
        if len(parts) >= 2 and parts[1].isdigit():
            pids.append(int(parts[1]))
    return pids


def is_self_elevated() -> bool:
    if not IS_WIN:
        return False
    try:
        adv = ctypes.WinDLL("advapi32")
        k32 = ctypes.WinDLL("kernel32")

        class TOKEN_ELEVATION(ctypes.Structure):
            _fields_ = [("TokenIsElevated", wintypes.DWORD)]

        h = wintypes.HANDLE(0)
        adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        adv.OpenProcessToken.restype = wintypes.BOOL
        adv.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                            ctypes.POINTER(wintypes.DWORD)]
        adv.GetTokenInformation.restype = wintypes.BOOL
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        if not adv.OpenProcessToken(k32.GetCurrentProcess(), 0x0008, ctypes.byref(h)):
            return False
        te = TOKEN_ELEVATION()
        sz = wintypes.DWORD(0)
        ok = adv.GetTokenInformation(h, 20, ctypes.byref(te), ctypes.sizeof(te), ctypes.byref(sz))
        k32.CloseHandle(h)
        return bool(ok and te.TokenIsElevated)
    except Exception:
        return False


def _compile_anchor(tmp_dir: str) -> str | None:
    cc, _ = V.find_clang()
    if not cc:
        return None
    out = os.path.join(tmp_dir, "m4_keys_anchor.exe")
    r = subprocess.run([cc, "-O2", "-mwindows", DUMMY_SRC, "-o", out], capture_output=True, text=True)
    if r.returncode != 0:
        log(f"[m4-keys] anchor compile failed: {(r.stderr or r.stdout).strip()[:200]}")
        return None
    return out


def _start_anchor(exe_path: str):
    global anchor_proc, anchor_hwnd
    rc = wintypes.RECT()
    u.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc), 0)
    try:
        dpi = u.GetDpiForSystem() or 96
    except Exception:
        dpi = 96
    scale = dpi / 96.0
    x_log = int(round((rc.left / scale) + 80))
    y_log = int(round((rc.top / scale) + 120))
    anchor_proc = subprocess.Popen([exe_path, "M4KeysAnchor", "12", str(x_log), str(y_log)])
    hwnd = 0
    for _ in range(80):
        hwnd = u.FindWindowW("DockProbeWindowClass", "M4KeysAnchor")
        if hwnd and u.IsWindow(hwnd):
            break
        time.sleep(0.05)
    anchor_hwnd = int(hwnd or 0)
    if not anchor_hwnd:
        raise RuntimeError("anchor dummy window did not appear")
    time.sleep(0.3)
    return anchor_hwnd


def _focus_anchor() -> bool:
    if not anchor_hwnd or not u.IsWindow(anchor_hwnd):
        return False
    try:
        X.ensure_focus(anchor_hwnd)
    except Exception:
        pass
    time.sleep(0.15)
    if u.GetForegroundWindow() == anchor_hwnd:
        return True
    try:
        u.ShowWindow(anchor_hwnd, 9)  # SW_RESTORE
        u.SetForegroundWindow(anchor_hwnd)
    except Exception:
        pass
    time.sleep(0.15)
    if u.GetForegroundWindow() == anchor_hwnd:
        return True
    # Click inside our own anchor window (never another app) as a last resort.
    try:
        r = wintypes.RECT()
        u.GetWindowRect(anchor_hwnd, ctypes.byref(r))
        cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
        X.mmove(cx, cy)
        time.sleep(0.1)
        u.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.04)
        u.mouse_event(0x0004, 0, 0, 0, 0)
        time.sleep(0.2)
    except Exception:
        pass
    return u.GetForegroundWindow() == anchor_hwnd


def _start_tidebar():
    global tb, g_hwnd
    env = dict(os.environ)
    env["TIDEBAR_NO_IMPORT"] = "1"
    env["TIDEBAR_TEST_KEYS"] = "1"
    tb = subprocess.Popen([EXE, "--reset"], cwd=ROOT, env=env)
    hwnd = 0
    for _ in range(200):
        if tb.poll() is not None:
            break
        hwnd = u.FindWindowW("TidebarGlassWnd", "Tidebar")
        if hwnd and u.IsWindow(hwnd):
            break
        time.sleep(0.05)
        try:
            X.pump()
        except Exception:
            pass
    if not (hwnd and u.IsWindow(hwnd)):
        raise RuntimeError(f"Tidebar main window not found (exit={tb.poll()})")
    g_hwnd = int(hwnd)
    P.g_hwnd = g_hwnd
    time.sleep(0.85)
    return g_hwnd


def _stop_tidebar() -> int | None:
    global tb, g_hwnd
    rc = None
    if tb is not None:
        if tb.poll() is None and g_hwnd and u.IsWindow(g_hwnd):
            try:
                u.PostMessageW(g_hwnd, 0x0010, 0, 0)  # WM_CLOSE
                rc = tb.wait(timeout=4.0)
            except Exception:
                pass
        if tb.poll() is None:
            try:
                tb.kill()
                tb.wait(timeout=2.0)
            except Exception:
                pass
        rc = tb.returncode if rc is None else rc
    tb = None
    g_hwnd = 0
    try:
        P.g_hwnd = 0
    except Exception:
        pass
    return rc


# ---------------------------------------------------------------------------------------------
# Real run helpers
# ---------------------------------------------------------------------------------------------
def _add_result(name: str, status: str, detail: str = "", metrics: dict | None = None) -> dict:
    r = {"name": name, "status": status, "detail": detail}
    if metrics:
        r["metrics"] = metrics
    results.append(r)
    log(f"{status} {name}" + (f" :: {detail}" if detail else ""))
    return r


def _cleanup_new_windows(preexisting: set, protected: set, stats: dict, settle_s: float = 0.5) -> int:
    """Close only new Run dialogs / new Explorer windows. Returns number closed."""
    X.pump()
    if settle_s:
        time.sleep(settle_s)
    wins = enum_visible_windows()
    candidates = select_windows_to_clean(preexisting, wins, protected)
    closed = 0
    for c in candidates:
        ok = close_hwnd_soft(c["hwnd"], wait_s=1.5)
        if ok:
            closed += 1
            if c["kind"] == "run":
                stats["closed_new_run"] += 1
            elif c["kind"] == "explorer":
                stats["closed_new_explorer"] += 1
        else:
            stats.setdefault("remaining_new", []).append(c)
    if candidates:
        time.sleep(0.35)
    return closed


def _round_check_tidebar_no_panel(observe_ms: int) -> bool:
    """True when the Tidebar window stays at bar height throughout `observe_ms`."""
    t0 = time.monotonic()
    while time.monotonic() - t0 < observe_ms / 1000.0:
        try:
            X.pump()
            _, h = _win_dip()
            if h > 180.0:
                return False
        except Exception:
            pass
        time.sleep(0.02)
    return True


def _stress_win_tap(rounds: int, per_round: int, hold_ms: int, gap_ms: int, round_gap_ms: int,
                    preexisting: set, protected: set, stats: dict) -> dict:
    total = rounds * per_round
    opened = 0
    close_fail = 0
    for rnd in range(rounds):
        for i in range(per_round):
            _focus_anchor()  # keep the foreground on our own normal window
            _press_combo("win_tap", hold_ms, gap_ms)
            ok_open, dims = _wait_tidebar_open(PANEL_OBSERVE_MS / 1000.0)
            if ok_open:
                opened += 1
                time.sleep(0.05)
                if not _close_tidebar_panel(2.0):
                    close_fail += 1
            time.sleep(gap_ms / 1000.0)
        _cleanup_new_windows(preexisting, protected, stats, settle_s=0.2)
        time.sleep(round_gap_ms / 1000.0)
    passed = opened == total and close_fail == 0
    return _add_result(
        f"Win 单按 x{total}：每次打开开始菜单且可关闭",
        PASS if passed else FAIL,
        f"opened={opened}/{total} close_fail={close_fail}",
        {"presses": total, "opened": opened, "close_fail": close_fail},
    )


def _stress_explorer_combo(rounds: int, per_round: int, hold_ms: int, gap_ms: int, round_gap_ms: int,
                           preexisting: set, protected: set, stats: dict) -> dict:
    total = rounds * per_round
    misfires = 0
    per_round_ok = 0
    for rnd in range(rounds):
        for i in range(per_round):
            _focus_anchor()
            _press_combo("win+e", hold_ms, gap_ms)
            if not _round_check_tidebar_no_panel(PANEL_OBSERVE_MS):
                misfires += 1
                _close_tidebar_panel(1.5)
            time.sleep(gap_ms / 1000.0)
        time.sleep(0.6)
        wins = enum_visible_windows()
        new_explorers = [w for w in wins if is_explorer_window(w["cls"])
                         and w["hwnd"] not in preexisting and w["hwnd"] not in protected]
        if new_explorers:
            per_round_ok += 1
        _cleanup_new_windows(preexisting, protected, stats, settle_s=0.25)
        time.sleep(round_gap_ms / 1000.0)
    passed = misfires == 0 and per_round_ok == rounds
    return _add_result(
        f"Win+E x{total}：资源管理器正常打开，不误弹 Tidebar 开始菜单",
        PASS if passed else FAIL,
        f"rounds_with_new_explorer={per_round_ok}/{rounds} tidebar_misfires={misfires} "
        f"closed_new_explorer={stats['closed_new_explorer']}",
        {"presses": total, "rounds_with_explorer": per_round_ok, "tidebar_misfires": misfires},
    )


def _stress_run_combo(rounds: int, per_round: int, hold_ms: int, gap_ms: int, round_gap_ms: int,
                      preexisting: set, protected: set, stats: dict) -> dict:
    total = rounds * per_round
    misfires = 0
    per_round_ok = 0
    for rnd in range(rounds):
        for i in range(per_round):
            _focus_anchor()
            _press_combo("win+r", hold_ms, gap_ms)
            if not _round_check_tidebar_no_panel(PANEL_OBSERVE_MS):
                misfires += 1
                _close_tidebar_panel(1.5)
            time.sleep(gap_ms / 1000.0)
        time.sleep(0.5)
        wins = enum_visible_windows()
        runs = [w for w in wins if is_run_dialog(w["cls"], w["title"])
                and w["hwnd"] not in preexisting and w["hwnd"] not in protected]
        if runs:
            per_round_ok += 1
        _cleanup_new_windows(preexisting, protected, stats, settle_s=0.25)
        time.sleep(round_gap_ms / 1000.0)
    passed = misfires == 0 and per_round_ok == rounds
    return _add_result(
        f"Win+R x{total}：运行对话框正常打开并清理，不误弹 Tidebar 开始菜单",
        PASS if passed else FAIL,
        f"rounds_with_run_dialog={per_round_ok}/{rounds} tidebar_misfires={misfires} "
        f"closed_new_run={stats['closed_new_run']}",
        {"presses": total, "rounds_with_run": per_round_ok, "tidebar_misfires": misfires},
    )


def _stress_show_desktop(rounds: int, per_round: int, hold_ms: int, gap_ms: int, round_gap_ms: int,
                         preexisting: set, protected: set, stats: dict) -> dict:
    total = rounds * per_round
    misfires = 0
    parity_ok = 0
    parity_checked = 0
    for rnd in range(rounds):
        _focus_anchor()
        for i in range(per_round):
            expect_iconic = (i % 2 == 0)
            _press_combo("win+d", hold_ms, gap_ms)
            if not _round_check_tidebar_no_panel(PANEL_OBSERVE_MS):
                misfires += 1
                _close_tidebar_panel(1.5)
            # Observe the anchor window's minimized state within ~450 ms.
            matched = False
            t0 = time.monotonic()
            while time.monotonic() - t0 < 0.45:
                X.pump()
                if bool(u.IsIconic(anchor_hwnd)) == expect_iconic:
                    matched = True
                    break
                time.sleep(0.025)
            parity_checked += 1
            if matched:
                parity_ok += 1
            time.sleep(gap_ms / 1000.0)
        # Make sure the desktop is left in the normal (not all-minimized) state.
        if u.IsIconic(anchor_hwnd):
            _focus_anchor()
            _press_combo("win+d", hold_ms, gap_ms)
            time.sleep(0.25)
            if u.IsIconic(anchor_hwnd):
                try:
                    u.ShowWindow(anchor_hwnd, 9)
                except Exception:
                    pass
        _cleanup_new_windows(preexisting, protected, stats, settle_s=0.2)
        time.sleep(round_gap_ms / 1000.0)
    passed = misfires == 0 and parity_ok == parity_checked
    return _add_result(
        f"Win+D x{total}：桌面切换正常（锚点窗口最小化/还原交替），不误弹 Tidebar 开始菜单",
        PASS if passed else FAIL,
        f"toggle_parity={parity_ok}/{parity_checked} tidebar_misfires={misfires}",
        {"presses": total, "parity_ok": parity_ok, "parity_checked": parity_checked, "tidebar_misfires": misfires},
    )


def _stress_win_digit(rounds: int, per_round: int, hold_ms: int, gap_ms: int, round_gap_ms: int,
                      preexisting: set, protected: set, stats: dict) -> dict:
    total = rounds * per_round
    misfires = 0
    for rnd in range(rounds):
        for i in range(per_round):
            # Do not force focus every press here: Win+1 itself is a system taskbar switch; we
            # only ensure Tidebar never opens its own start panel.
            _press_combo("win+1", hold_ms, gap_ms)
            if not _round_check_tidebar_no_panel(PANEL_OBSERVE_MS):
                misfires += 1
                _close_tidebar_panel(1.5)
            time.sleep(gap_ms / 1000.0)
        time.sleep(0.25)
        _cleanup_new_windows(preexisting, protected, stats, settle_s=0.25)
        time.sleep(round_gap_ms / 1000.0)
    # Other new windows (e.g. a pinned app launched by Win+1) are reported, not force-closed.
    wins = enum_visible_windows()
    untracked = unexpected_new_windows(preexisting, wins, protected)
    stats.setdefault("untracked_new_windows", []).extend(untracked[:12])
    passed = misfires == 0
    return _add_result(
        f"Win+1 x{total}：不误弹 Tidebar 开始菜单（系统/槽位行为放行，未强关其它新窗口）",
        PASS if passed else FAIL,
        f"tidebar_misfires={misfires} untracked_new_windows={len(untracked)} "
        f"(closed_new_explorer={stats['closed_new_explorer']})",
        {"presses": total, "tidebar_misfires": misfires, "untracked_new_windows": len(untracked)},
    )


def _run_win_l_once(pre_hwnd: int, hold_ms: int) -> dict:
    """Explicit --allow-win-l path: send ONE Win+L (locks the workstation)."""
    log("[m4-keys] WARNING: --allow-win-l set -> sending one Win+L; the workstation will lock now")
    _key_down(VK_LWIN)
    time.sleep(hold_ms / 1000.0)
    _key_down(VK_L)
    time.sleep(hold_ms / 1000.0)
    _key_up(VK_L)
    _key_up(VK_LWIN)
    time.sleep(1.5)  # workstation is locked; do not inject further keys on the lock screen
    return _add_result(
        "Win+L（显式 --allow-win-l，单次锁屏）",
        PASS,
        "sent one Win+L as explicitly requested; further automated presses skipped because the "
        "workstation is now locked (avoid typing on the lock screen)",
        {"presses": 1, "explicit_allow_win_l": True},
    )


def run_gui(args) -> int:
    global anchor_hwnd
    pacing_errs = validate_pacing(args.rounds, args.per_round, args.hold_ms, args.gap_ms, args.round_gap_ms)
    if pacing_errs:
        print("FAIL: invalid pacing arguments: " + "; ".join(pacing_errs))
        return 2
    if not IS_WIN:
        print("FAIL: --run requires Windows")
        return 1
    if not os.path.isfile(EXE):
        print(f"FAIL: dist/tidebar.exe not found: {EXE}")
        return 1
    existing = running_tidebar_pids()
    if existing:
        print(f"FAIL: another tidebar.exe is already running (pid {existing}); close it first "
              f"(this script never kills someone else's process)")
        return 1

    print("=" * 78)
    print("M4 KEY STRESS — SAFETY NOTICE")
    print("  * Win+L is SKIPPED_BY_SAFETY by default (防锁屏); only --allow-win-l sends ONE press.")
    print("  * Only NEW Run dialogs and NEW Explorer windows are closed; pre-existing windows are kept.")
    print("  * No UAC / runas is used; administrator-foreground guard is statically checked.")
    print(f"  * Pacing: hold={args.hold_ms}ms gap={args.gap_ms}ms round_gap={args.round_gap_ms}ms; "
          f"{args.rounds} rounds x {args.per_round} = {args.rounds * args.per_round} presses/combo")
    print("=" * 78)
    log_lines.append("M4 KEY STRESS --run started")

    _setup_win32()
    tmp = tempfile.mkdtemp(prefix="tidebar-m4keys-")
    backup_dir = os.path.join(tmp, "cfg_backup")
    had_cfg = os.path.isdir(CFG_DIR)
    if had_cfg:
        shutil.copytree(CFG_DIR, backup_dir)
    orca_handles: list = []
    stats = {"closed_new_run": 0, "closed_new_explorer": 0, "remaining_new": [], "untracked_new_windows": []}
    preexisting: set = set()
    protected: set = set()
    admin_info: dict = {}
    desktop_restored = False
    keyboard_ok = False
    exit_rc = 0

    hotkeys_text = open(HOTKEYS_SRC, "r", encoding="utf-8", errors="replace").read() if os.path.isfile(HOTKEYS_SRC) else ""
    admin_checks = check_admin_guard_source(hotkeys_text)
    admin_info = {
        "mode": "STATIC_CODE_CHECK",
        "source": "win/hotkeys.cpp",
        "checks": admin_checks,
        "elevated_self_requested": bool(args.run_elevated_self),
        "self_elevated": is_self_elevated(),
        "note": "未执行真实‘管理员权限记事本前台’提权测试以避免 UAC 弹窗；"
                "静态检查确认 win/hotkeys.cpp 含 TokenElevation 查询与 foreground_blocks_us() 放行分支"
                "（前台为提升进程且自身非管理员时不吞键）。可选 --run-elevated-self 仅在本脚本由管理员终端"
                "手动启动时执行额外冒烟（脚本与 Tidebar 同为提权，不触发非管理员放行分支，仅作环境记录）。",
    }
    _add_result(
        "B-03 管理员前台放行（静态代码检查，避免 UAC）",
        PASS if admin_checks.get("all_ok") else FAIL,
        f"TokenElevation={admin_checks.get('has_token_elevation')} "
        f"guard_branch={admin_checks.get('hook_calls_foreground_guard')}/"
        f"{admin_checks.get('guard_branch_passes_through')} "
        f"test_keys_switch={admin_checks.get('test_keys_injection_switch')}",
        admin_checks,
    )
    _add_result("管理员前台真实提权测试", SKIPPED,
                "未执行真实提权前台测试（绝不弹 UAC）；结果以 STATIC_CODE_CHECK 为准",
                {"mode": "STATIC_CODE_CHECK"})

    try:
        if not args.no_minimize_orca:
            orca_handles = _minimize_orca()
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)

        # Snapshot pre-existing visible top-level windows BEFORE starting anything of ours.
        preexisting = {w["hwnd"] for w in enum_visible_windows()}

        anchor_exe = _compile_anchor(tmp)
        if not anchor_exe:
            _add_result("anchor dummy window", FAIL, "clang++/g++ unavailable; cannot run Win+D/foreground checks")
            exit_rc = 1
            raise RuntimeError("anchor compile failed")
        _start_anchor(anchor_exe)
        protected.add(anchor_hwnd)

        _start_tidebar()
        protected.add(g_hwnd)
        if not _wait_bar(2.5):
            log("[m4-keys] warning: Tidebar did not settle at bar height")
        if not _focus_anchor():
            log("[m4-keys] warning: could not focus anchor dummy window; some system checks may fail")
        time.sleep(0.35)

        locked = False
        plan = build_combo_plan(args.allow_win_l)
        for item in plan:
            key = item["key"]
            if key == "win_tap":
                _stress_win_tap(args.rounds, args.per_round, args.hold_ms, args.gap_ms,
                                args.round_gap_ms, preexisting, protected, stats)
            elif key == "win+e":
                _stress_explorer_combo(args.rounds, args.per_round, args.hold_ms, args.gap_ms,
                                       args.round_gap_ms, preexisting, protected, stats)
            elif key == "win+r":
                _stress_run_combo(args.rounds, args.per_round, args.hold_ms, args.gap_ms,
                                  args.round_gap_ms, preexisting, protected, stats)
            elif key == "win+d":
                _stress_show_desktop(args.rounds, args.per_round, args.hold_ms, args.gap_ms,
                                     args.round_gap_ms, preexisting, protected, stats)
            elif key == "win+1":
                _stress_win_digit(args.rounds, args.per_round, args.hold_ms, args.gap_ms,
                                  args.round_gap_ms, preexisting, protected, stats)
            elif key == "win+l":
                entry = win_l_safety_entry(True)
                log("WARNING: --allow-win-l: " + entry["detail"])
                _run_win_l_once(g_hwnd, args.hold_ms)
                locked = True
                break  # workstation locked: stop injecting keys
            time.sleep(args.round_gap_ms / 1000.0)

        # Win+L safety record (always present; SKIPPED_BY_SAFETY by default).
        if not args.allow_win_l:
            safety = win_l_safety_entry(False)
            _add_result(safety["name"], safety["status"], safety["detail"], {"skipped_by_safety": True})

        # Keyboard responsiveness after the stress: a final Win tap must still open Tidebar start.
        if locked:
            _add_result("压力后键盘未锁死", SKIPPED,
                        "workstation locked by explicit --allow-win-l; no further keys injected on the lock screen")
            _add_result("测试后桌面状态已恢复", SKIPPED, "workstation locked by explicit --allow-win-l")
        else:
            _focus_anchor()
            stuck_lwin = bool(u.GetAsyncKeyState(VK_LWIN) & 0x8000)
            _press_combo("win_tap", args.hold_ms, args.gap_ms)
            opened, _d = _wait_tidebar_open(0.5)
            if opened:
                _close_tidebar_panel(2.0)
            keyboard_ok = (not stuck_lwin) and opened
            _add_result("压力后键盘未锁死：Win 键未卡住且再次 Win 单按仍能打开开始菜单",
                        PASS if keyboard_ok else FAIL,
                        f"lwin_stuck={stuck_lwin} win_tap_reopened={opened}")

        # Elevated-terminal optional smoke (honest boundary: both processes elevated).
        if args.run_elevated_self and not locked:
            if admin_info.get("self_elevated"):
                _focus_anchor()
                _press_combo("win_tap", args.hold_ms, args.gap_ms)
                opened_e, _d2 = _wait_tidebar_open(0.5)
                if opened_e:
                    _close_tidebar_panel(2.0)
                _add_result("--run-elevated-self 冒烟（脚本+Tidebar 同为管理员）",
                            PASS if opened_e else FAIL,
                            "elevated context smoke: both script and Tidebar are elevated so the "
                            "non-elevated foreground guard is NOT exercised; see STATIC_CODE_CHECK",
                            {"self_elevated": True, "win_tap_reopened": opened_e})
            else:
                _add_result("--run-elevated-self 冒烟", SKIPPED,
                            "当前终端不是管理员权限；不会申请 UAC。请在管理员终端手动重跑以启用该冒烟。")

        # Final cleanup of any test-created Run/Explorer windows; restore desktop state.
        _cleanup_new_windows(preexisting, protected, stats, settle_s=0.3)
        if not locked:
            try:
                if anchor_hwnd and u.IsWindow(anchor_hwnd) and u.IsIconic(anchor_hwnd):
                    _focus_anchor()
                    _press_combo("win+d", args.hold_ms, args.gap_ms)
                    time.sleep(0.35)
                if anchor_hwnd and u.IsWindow(anchor_hwnd) and u.IsIconic(anchor_hwnd):
                    u.ShowWindow(anchor_hwnd, 9)
                    time.sleep(0.2)
                desktop_restored = (not anchor_hwnd) or (not u.IsIconic(anchor_hwnd))
            except Exception:
                desktop_restored = False
            _add_result("测试后桌面状态已恢复（锚点窗口非最小化，未留桌面全最小化）",
                        PASS if desktop_restored else FAIL,
                        f"anchor_iconic={bool(anchor_hwnd and u.IsIconic(anchor_hwnd)) if anchor_hwnd else None}")

        remaining = [w for w in enum_visible_windows()
                     if w["hwnd"] in {c.get("hwnd") for c in stats.get("remaining_new", [])}]
        stats["remaining_new"] = [{"hwnd": w["hwnd"], "cls": w["cls"], "title": w["title"]} for w in remaining]
        _add_result("系统窗口清理（仅关闭测试新开的运行对话框与资源管理器窗口）",
                    PASS if not stats["remaining_new"] else FAIL,
                    f"closed_new_run={stats['closed_new_run']} closed_new_explorer={stats['closed_new_explorer']} "
                    f"remaining_new={len(stats['remaining_new'])} "
                    f"untracked_new_windows={len(stats.get('untracked_new_windows', []))}")

        tb_rc = _stop_tidebar()
        _add_result("Tidebar 干净关闭（WM_CLOSE 退出码 0）", PASS if tb_rc == 0 else FAIL, f"exit_code={tb_rc}")
    except Exception as exc:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        _add_result("suite_exception", FAIL, repr(exc))
        exit_rc = 1
    finally:
        # Stop only the processes this script started.
        _stop_tidebar()
        for p in ([anchor_proc] if anchor_proc else []):
            try:
                if p.poll() is None:
                    p.terminate()
                    try:
                        p.wait(timeout=2.0)
                    except subprocess.TimeoutExpired:
                        p.kill()
            except Exception:
                pass
        anchor_proc = None
        anchor_hwnd = 0
        # Restore foreground/desktop: restore Orca windows and bring one back to the foreground.
        try:
            _restore_orca(orca_handles)
            if orca_handles:
                for h in orca_handles:
                    if u.IsWindow(h):
                        u.SetForegroundWindow(h)
                        break
        except Exception:
            pass
        # Restore %APPDATA%\Tidebar exactly as before.
        try:
            if os.path.isdir(CFG_DIR):
                shutil.rmtree(CFG_DIR, ignore_errors=True)
            if had_cfg and os.path.isdir(backup_dir):
                shutil.copytree(backup_dir, CFG_DIR)
        except Exception as exc:  # noqa: BLE001
            log(f"[m4-keys] config restore warning: {exc!r}")
        shutil.rmtree(tmp, ignore_errors=True)

    pacing = {
        "key_hold_ms": args.hold_ms, "key_gap_ms": args.gap_ms, "round_gap_ms": args.round_gap_ms,
        "rounds": args.rounds, "per_round": args.per_round,
        "total_per_combo": args.rounds * args.per_round,
    }
    safety = {
        "win_l_default": "SKIPPED_BY_SAFETY",
        "allow_win_l": bool(args.allow_win_l),
        "uac_never_used": True,
        "only_closes_new_run_and_explorer": True,
        "explicit_run_flag_required": True,
    }
    report = assemble_report(results, {
        "mode": "run",
        "pacing": pacing,
        "safety": safety,
        "admin_foreground_test": admin_info,
        "system_windows": stats,
        "keyboard_not_wedged": keyboard_ok,
        "desktop_restored": desktop_restored,
    })
    out = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    sm = report["summary"]
    log(f"SUMMARY {sm['passed']} passed, {sm['failed']} failed, {sm['skipped_by_safety']} skipped_by_safety "
        f"(result={report['result']})")
    log(f"[m4-keys] report written: {out}")
    if sm["failed"] > 0:
        exit_rc = 1
    return exit_rc


# ---------------------------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------------------------
def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        prog="verify-m4-keys.py",
        description="PRD M4 Win-key / Win+combo 50-press stress + B-03 elevation guard. "
                    "SAFE BY DEFAULT: runs --selftest only; real key injection requires --run.",
        epilog=(
            "Examples:\n"
            "  python tools/verify-m4-keys.py                 # selftest only (no Tidebar, no keys)\n"
            "  python tools/verify-m4-keys.py --selftest\n"
            "  python tools/verify-m4-keys.py --run           # real stress on a quiet desktop (Win+L skipped)\n"
            "  python tools/verify-m4-keys.py --run --allow-win-l  # DANGER: locks the workstation once\n"
            "Safety: Win+L is SKIPPED_BY_SAFETY by default; only NEW Run/Explorer windows are closed;\n"
            "        no UAC/runas is ever used; pre-existing Explorer windows are never touched.\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--selftest", action="store_true", help="pure logic tests only (default when --run is absent)")
    ap.add_argument("--run", action="store_true", help="explicitly run the real GUI stress test (injects keys)")
    ap.add_argument("--allow-win-l", action="store_true", default=False,
                    help="DANGER: allow one Win+L press (locks the workstation); default false")
    ap.add_argument("--run-elevated-self", action="store_true", default=False,
                    help="optional smoke when this script is started manually from an elevated terminal "
                         "(never requests UAC); does not exercise the non-elevated guard")
    ap.add_argument("--rounds", type=int, default=DEFAULT_ROUNDS, help="stress rounds per combo (default 5)")
    ap.add_argument("--per-round", type=int, default=DEFAULT_PER_ROUND, help="presses per round (default 10)")
    ap.add_argument("--hold-ms", type=int, default=HOLD_MS, help="key hold time ms (default 25)")
    ap.add_argument("--gap-ms", type=int, default=GAP_MS, help="gap between presses ms (default 45)")
    ap.add_argument("--round-gap-ms", type=int, default=ROUND_GAP_MS, help="gap between rounds ms (default 150)")
    ap.add_argument("--out", default=DEFAULT_REPORT, help="JSON report path (default docs/verify/m4-keys-report.json)")
    ap.add_argument("--no-minimize-orca", action="store_true", help="do not minimize Orca during --run")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    mode, err = effective_mode(args)
    if err:
        print(f"FAIL: {err}")
        return 2
    if mode == "selftest":
        return run_selftest()
    return run_gui(args)


if __name__ == "__main__":
    sys.exit(main())
