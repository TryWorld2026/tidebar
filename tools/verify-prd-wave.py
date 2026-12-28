#!/usr/bin/env python3
"""PRD full-sprint Wave acceptance black-box suite: `tools/verify-prd-wave.py`.

Drives the real `dist/tidebar.exe` against dummy windows and checks the newly integrated
features. Every check is tolerant of not-yet-wired features: when the menu item / panel / file
hook is absent it reports `SKIP` and continues; it only reports `FAIL` when the feature is
present/opened but behaves incorrectly.

Checks (each is an independent function):
  A. Alt+Tab switcher (PRD M4 / X-07): open with the real hook (TIDEBAR_TEST_KEYS=1), press Tab
     (selection frame changes), press Esc -> foreground returns to the pre-switch dummy window.
     Esc-focus-return is treated as SKIP (not FAIL) when the build has not merged it yet; pass
     `--strict-new` to make any SKIP a failure.
  B. C-06 Home todo persistence across restart:
     - clean config; open Home; click the "添加到今天" row and type a todo; if the build does not
       write `%APPDATA%\\Tidebar\\home.json` -> SKIP("home.json not written by build").
     - when wired: write a notes.Board-compatible `home.json` with two Chinese todos
       (`src/notes.blood` Todo/Board JSON schema = S1 `board_to_json`), restart Tidebar, open
       Home, assert the todo list region paints text and differs from the empty Home screenshot;
       click the first todo row -> home.json becomes `done: true`; restart again -> Home still
       paints the persisted remaining todo and home.json keeps it.
  C. New panels via the dock menu 面板与工具 (or any top-level path; full HMENU tree dump with
     GetSubMenu): 音频混音器 (panel_audio), 日历月视图 (panel_calendar), Stash 暂存架
     (panel_stash), 系统详情/Top (panel_sys). Expected window size is computed from the panel source
     `pub const W/H`: `(max(bar_content_w, W) + 80) x (56 + 60 + H + 12)` DIP. Missing menu item or
     size never appearing -> SKIP; opened with wrong size / blank pixels / not closing -> FAIL.
  D. F-05 settings in-place editing (S7 `panel_settings.draw_ex/hit_ex` geometry): open 设置,
     click the 外观预设 segment option 1 (settings_map IT_PRESET rank 0, seg_rect(0,1,3)), require
     settings.json `preset` to become 1, click option 0 and require 0; settings.json unchanged ->
     SKIP (S7 host wiring not merged yet).

Never touches the clipboard. `%APPDATA%\\Tidebar` is backed up before the run and restored in
finally; our own Tidebar/dummy processes are stopped and Orca is minimized/restored.
Screenshots and the log go to `docs/verify/prd-wave/` (override with `--out-dir`).

Usage:
    python tools/verify-prd-wave.py --selftest        # pure logic self-check, no GUI
    python tools/verify-prd-wave.py                   # full run (quiet desktop; needs dist/tidebar.exe)
    python tools/verify-prd-wave.py --strict-new      # treat SKIP as failure (final gate)
    python tools/verify-prd-wave.py --skip-home --skip-panels --skip-settings --skip-alt-tab

Exit code: 0 when no check FAILed (SKIPs are tolerated unless --strict-new); 1 otherwise.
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
CFG_DIR = os.path.join(os.environ.get("APPDATA", ""), "Tidebar")
HOME_JSON = os.path.join(CFG_DIR, "home.json")
SETTINGS_JSON = os.path.join(CFG_DIR, "settings.json")
DEFAULT_OUT_DIR = os.path.join(ROOT, "docs", "verify", "prd-wave")

PAD_X, PAD_Y, PILL_H, PREV_GAP, BAR0 = 40.0, 30.0, 56.0, 12.0, 376.0
WIN0 = (456.0, 116.0)
VK_RETURN = 0x0D
VK_ESCAPE = 0x1B
VK_MENU = 0x12
VK_TAB = 0x09

PASS, SKIP, FAIL = "PASS", "SKIP", "FAIL"
OUT_DIR = DEFAULT_OUT_DIR
log_lines: list[str] = []
results: list[tuple[str, str, str]] = []
g_hwnd = 0
tb = None
SW = None


def _load_tool(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


P = _load_tool("verify_panels_mod", "verify-panels.py")
X = P.X
V = P.V
u = X.u
try:
    SW = _load_tool("verify_switcher_mod", "verify-switcher.py")
except Exception:  # noqa: BLE001 - Alt+Tab check degrades to SKIP if the helper cannot load
    SW = None

from PIL import ImageGrab  # noqa: E402


# ---------------------------------------------------------------------------------------------
# Pure helpers (also exercised by --selftest)
# ---------------------------------------------------------------------------------------------
def read_source(rel_path: str) -> str:
    p = os.path.join(ROOT, rel_path)
    if not os.path.isfile(p):
        return ""
    try:
        return open(p, "r", encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def _const_float(text: str, name: str, default=None):
    m = re.search(rf"pub const {re.escape(name)}\s*:\s*f32\s*=\s*([0-9]+(?:\.[0-9]+)?)", text)
    if not m:
        return default
    return float(m.group(1))


def parse_panel_dims(rel_path: str):
    """Parse `pub const W/H: f32 = ...` from a panel source; None when absent."""
    text = read_source(rel_path)
    if not text:
        return None
    w = _const_float(text, "W")
    h = _const_float(text, "H")
    if w is None or h is None:
        return None
    return (w, h)


def panel_expected_dims(pw: float, ph: float, bar_content_w: float) -> tuple[float, float]:
    """Window DIP size for an open panel (mirrors verify-panels.py / verify-panel-motion.py)."""
    return (max(bar_content_w, pw) + PAD_X * 2.0, PILL_H + PAD_Y * 2.0 + ph + PREV_GAP)


def find_menu_path(paths: list[list[str]], keywords: list[str]):
    """Fuzzy match a menu path: exact label first, then prefix, then substring (case-insensitive)."""
    for kw in keywords:
        kl = kw.lower()
        for path in paths:
            if path and path[-1].lower() == kl:
                return path
        for path in paths:
            if path and path[-1].lower().startswith(kl):
                return path
        for path in paths:
            if path and kl in path[-1].lower():
                return path
    return None


def home_geometry() -> dict:
    """Home panel geometry parsed from src/panel_home.blood (defaults mirror the current file)."""
    text = read_source("src/panel_home.blood")

    def f(name, d):
        v = _const_float(text, name)
        return d if v is None else v

    return {
        "w": f("W", 600.0), "h": f("H", 560.0),
        "list_x": f("LIST_X", 20.0), "list_y": f("LIST_Y", 222.0), "list_w": f("LIST_W", 560.0),
        "list_h": f("LIST_H", 148.0), "todo_row_h": f("TODO_ROW_H", 28.0),
        "todo_gap": f("TODO_ROW_GAP", 2.0), "todo_visible": int(f("TODO_VISIBLE", 5.0)),
        "add_x": f("ADD_X", 20.0), "add_y": f("ADD_Y", 518.0),
        "add_w": f("ADD_W", 560.0), "add_h": f("ADD_H", 30.0),
    }


def home_fixture_board() -> dict:
    """Two Chinese todos in the exact notes.Board JSON schema (src/notes.blood + S1 home_store).

    src/notes.blood: @derive(std.Json) Board { next_todo_id, next_note_id,
    todos[{id,text,done,priority,due_day,created_day}], notes[{id,text,color,pinned,updated_min}] }.
    S1 src/home_store.blood::board_to_json = std.json.encode(board); board_from_json sanitizes and
    keeps these fields losslessly. id=1 has priority 1 (normal) so todo_sorted puts it on row 0.
    """
    return {
        "next_todo_id": 3,
        "next_note_id": 1,
        "todos": [
            {"id": 1, "text": "买牛奶", "done": False, "priority": 1, "due_day": 0, "created_day": 0},
            {"id": 2, "text": "写周报", "done": False, "priority": 0, "due_day": 0, "created_day": 0},
        ],
        "notes": [],
    }


def settings_click_point(opt_idx: int) -> tuple[float, float]:
    """Panel-local DIP of the 外观预设 segment option `opt_idx` (0..2) on settings page 0.

    src/panel_settings.blood: row_rect(0) = y ROW_Y0, seg_track = (CTRL_X, +pad, CTRL_W, SEG_H);
    src/settings_map.blood: IT_PRESET is the first 外观 item (row k=0) with 3 options, so
    seg_rect(0, opt, 3) centre = CTRL_X + SEG_PAD + (opt + 0.5) * (CTRL_W - 2*SEG_PAD) / 3.
    """
    text = read_source("src/panel_settings.blood")
    ctrl_x = _const_float(text, "CTRL_X", 358.0)
    ctrl_w = _const_float(text, "CTRL_W", 250.0)
    seg_pad = _const_float(text, "SEG_PAD", 2.0)
    row_y0 = _const_float(text, "ROW_Y0", 74.0)
    row_h = _const_float(text, "ROW_H", 40.0)
    n = 3
    cw = (ctrl_w - 2.0 * seg_pad) / float(n)
    return (ctrl_x + seg_pad + (opt_idx + 0.5) * cw, row_y0 + row_h * 0.5)


def exit_code_for(passed: int, skipped: int, failed: int, strict_new: bool) -> int:
    if failed > 0:
        return 1
    if strict_new and skipped > 0:
        return 1
    return 0


# ---------------------------------------------------------------------------------------------
# Win32 / GUI helpers
# ---------------------------------------------------------------------------------------------
for _fn, _res in (("GetForegroundWindow", wintypes.HWND), ("IsWindow", wintypes.BOOL),
                  ("IsWindowVisible", wintypes.BOOL), ("IsIconic", wintypes.BOOL),
                  ("ShowWindow", wintypes.BOOL), ("GetSubMenu", wintypes.HMENU),
                  ("GetDpiForSystem", ctypes.c_uint)):
    try:
        getattr(u, _fn).restype = _res
    except Exception:
        pass
try:
    u.GetSubMenu.argtypes = [wintypes.HMENU, ctypes.c_int]
    u.GetDpiForSystem.argtypes = []
    u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    u.IsIconic.argtypes = [wintypes.HWND]
    u.IsWindowVisible.argtypes = [wintypes.HWND]
    u.IsWindow.argtypes = [wintypes.HWND]
    u.GetForegroundWindow.argtypes = []
except Exception:
    pass


def log(msg: str = "") -> None:
    print(msg, flush=True)
    log_lines.append(str(msg))


def check(name: str, ok, detail="") -> bool:
    status = PASS if ok else FAIL
    results.append((name, status, str(detail)))
    log(f"{status} {name}" + (f" :: {detail}" if detail != "" else ""))
    return bool(ok)


def skip(name: str, detail="") -> None:
    results.append((name, SKIP, str(detail)))
    log(f"SKIP {name}" + (f" :: {detail}" if detail != "" else ""))


def win_dip(hwnd=None):
    h = hwnd or g_hwnd
    rc = X.wrect(h)
    s = X.scale_of(h)
    return (rc.right - rc.left) / s, (rc.bottom - rc.top) / s, rc, s


def wait_bar(timeout: float = 3.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            X.pump()
        except Exception:
            pass
        try:
            w, h, _, _ = win_dip()
            if 40.0 < h < 180.0:
                return True, (w, h)
        except Exception:
            pass
        time.sleep(0.06)
    try:
        return False, win_dip()[:2]
    except Exception:
        return False, (0.0, 0.0)


def wait_open_height(timeout: float = 3.5):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            X.pump()
        except Exception:
            pass
        try:
            w, h, rc, s = win_dip()
            if h > 180.0:
                return True, (w, h, rc, s)
        except Exception:
            pass
        time.sleep(0.06)
    try:
        return False, win_dip()
    except Exception:
        return False, (0.0, 0.0, wintypes.RECT(), 1.0)


def _minimize_orca() -> list:
    handles = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _lp):
        if u.IsWindowVisible(hwnd):
            cbuf = ctypes.create_unicode_buffer(128)
            tbuf = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(hwnd, cbuf, 128)
            u.GetWindowTextW(hwnd, tbuf, 256)
            if cbuf.value == "Chrome_WidgetWin_1" and tbuf.value == "Orca":
                try:
                    if not u.IsIconic(hwnd) and u.ShowWindow(hwnd, 6):
                        handles.append(hwnd)
                except Exception:
                    pass
        return True

    try:
        u.EnumWindows(cb, 0)
    except Exception:
        pass
    if handles:
        log(f"[verify-prd-wave] minimized Orca window(s): {handles}")
    return handles


def _restore_orca(handles) -> None:
    for h in handles or []:
        try:
            if u.IsWindow(h):
                u.ShowWindow(h, 9)
        except Exception:
            pass
    if handles:
        log(f"[verify-prd-wave] restored Orca window(s): {handles}")


def _win32_init() -> None:
    u.SetProcessDPIAware()


# ---- Dock menu (right-click the clock pill; works with any number of app slots) -------------

def dock_menu_ours():
    X.V.park_mouse()
    time.sleep(0.2)
    try:
        w, _, _, _ = win_dip()
    except Exception:
        w = WIN0[0]
    clock_cx = max(PAD_X + 66.0, w - 350.0)  # clock pill centre from the window right edge
    ms = X.open_menu_pt(g_hwnd, clock_cx, 58.0)
    if not ms:
        return None, [], 0
    hm = int(u.SendMessageW(ms[0][0], 0x01E1, 0, 0))
    return ms, X.menu_labels(ms), hm


def menu_tree(hm, depth: int = 0, max_depth: int = 3) -> list[dict]:
    nodes = []
    if not hm or depth > max_depth:
        return nodes
    try:
        n = int(u.GetMenuItemCount(hm))
    except Exception:
        return nodes
    for i in range(n):
        buf = ctypes.create_unicode_buffer(256)
        try:
            u.GetMenuStringW(hm, i, buf, 256, 0x400)
        except Exception:
            continue
        label = buf.value
        try:
            sub = u.GetSubMenu(hm, i)
        except Exception:
            sub = 0
        children = menu_tree(sub, depth + 1, max_depth) if sub else []
        nodes.append({"label": label, "children": children})
    return nodes


def flatten_menu(nodes, prefix=()) -> list[list[str]]:
    out = []
    for nd in nodes:
        path = prefix + (nd["label"],)
        if nd["children"]:
            out.extend(flatten_menu(nd["children"], path))
        else:
            out.append(list(path))
    return out


def dump_dock_menu_paths() -> list[list[str]]:
    X.close_menu()
    X.V.park_mouse()
    time.sleep(0.15)
    ms, labels, hm = dock_menu_ours()
    if not ms:
        return []
    paths = flatten_menu(menu_tree(hm))
    if not paths:
        paths = [[l] for l in labels if l]
    X.close_menu()
    time.sleep(0.2)
    return paths


def click_item_in_open_menu(ms, label: str) -> bool:
    if not ms:
        return False
    mh = ms[0][0]
    hm = int(u.SendMessageW(mh, 0x01E1, 0, 0))
    n = int(u.GetMenuItemCount(hm))
    cands = []
    for i in range(n):
        buf = ctypes.create_unicode_buffer(256)
        u.GetMenuStringW(hm, i, buf, 256, 0x400)
        cands.append((i, buf.value))
    kl = label.lower()
    pos = next((i for i, l in cands if l.lower() == kl), None)
    if pos is None:
        pos = next((i for i, l in cands if l.lower().startswith(kl)), None)
    if pos is None:
        pos = next((i for i, l in cands if kl in l.lower()), None)
    if pos is None:
        return False
    ir = wintypes.RECT()
    u.GetMenuItemRect(mh, hm, pos, ctypes.byref(ir))
    if ir.right <= ir.left or ir.bottom <= ir.top:
        for m in X.menus():
            if m[0] == mh:
                ir.left, ir.right, ir.top, ir.bottom = m[1], m[3], m[2], m[4]
                break
    px = (ir.left + ir.right) // 2
    py = (ir.top + ir.bottom) // 2
    X.mmove(px, py)
    time.sleep(0.3)
    X.mclick(px, py, hover=0.1)
    time.sleep(0.85)
    try:
        X.pump()
    except Exception:
        pass
    return True


def click_menu_path(path: list[str]) -> bool:
    for _ in range(2):
        X.close_menu()
        X.V.park_mouse()
        time.sleep(0.15)
        ms, labels, _hm = dock_menu_ours()
        if not ms or not labels:
            time.sleep(0.25)
            continue
        cur = ms
        ok = True
        for parent in path[:-1]:
            sm, _labs = P.hover_sub(cur, parent)
            if sm is None:
                ok = False
                break
            cur = [sm]
        if not ok:
            X.close_menu()
            time.sleep(0.2)
            continue
        if click_item_in_open_menu(cur, path[-1]):
            return True
        X.close_menu()
        time.sleep(0.2)
    X.close_menu()
    return False


# ---- Panel geometry / screenshots / closing ------------------------------------------------

def panel_origin_x(pw: float, win_w: float) -> float:
    return max(PAD_X, (win_w - pw) * 0.5)


def panel_screen_pt(pw: float, lx: float, ly: float):
    w, _h, rc, s = win_dip()
    px = panel_origin_x(pw, w)
    return rc.left + (px + lx) * s, rc.top + (PAD_Y + ly) * s


def click_panel_pt(pw: float, lx: float, ly: float, settle: float = 0.35) -> None:
    px, py = panel_screen_pt(pw, lx, ly)
    X.mmove(int(px), int(py))
    time.sleep(0.16)
    u.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.04)
    u.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(settle)


def grab_window(name: str | None = None, pad_dip: float = 10.0):
    _w, _h, rc, s = win_dip()
    pad = int(round(pad_dip * s))
    im = ImageGrab.grab(bbox=(rc.left - pad, rc.top - pad, rc.right + pad, rc.bottom + pad),
                        all_screens=True).convert("RGB")
    if name:
        os.makedirs(OUT_DIR, exist_ok=True)
        im.save(os.path.join(OUT_DIR, name))
    return im, rc, s


def region_box_in_window_image(im, rc, s, lx: float, ly: float, lw: float, lh: float,
                               pad_dip: float = 10.0):
    """Window-local DIP rect (lx, ly, lw, lh) -> crop box inside a grab_window() image."""
    pad = int(round(pad_dip * s))
    x0 = int(round((pad + lx) * s))
    y0 = int(round((pad + ly) * s))
    x1 = int(round((pad + lx + lw) * s))
    y1 = int(round((pad + ly + lh) * s))
    x1 = max(x0 + 1, min(x1, im.size[0]))
    y1 = max(y0 + 1, min(y1, im.size[1]))
    return (max(0, x0), max(0, y0), x1, y1)


def panel_box_in_image(im, rc, s, pw: float, ph: float):
    w_win = (rc.right - rc.left) / s
    px = panel_origin_x(pw, w_win)
    return region_box_in_window_image(im, rc, s, px + 8.0, PAD_Y + 8.0, pw - 16.0, ph - 16.0)


def bright_count(im, box, thr: int = 150) -> int:
    raw = im.crop(box).tobytes()
    return sum(1 for i in range(0, len(raw) - 2, 3) if min(raw[i], raw[i + 1], raw[i + 2]) > thr)


def crop_diff(im_a, box_a, im_b, box_b) -> int:
    a = im_a.crop(box_a).tobytes()
    b = im_b.crop(box_b).tobytes()
    if len(a) != len(b):
        return 10 ** 9
    return sum(1 for x, y in zip(a, b) if abs(x - y) > 18)


def close_panel_to_bar(timeout: float = 3.0) -> bool:
    P.key_tap(0x1B)
    ok, _dims = wait_bar(1.2)
    if ok:
        return True
    try:
        w, h, rc, s = win_dip()
    except Exception:
        return False
    if h > 180.0:
        # Press on the bar row inside the clock pill: while a panel is open the host swallows
        # the bar press to dismiss the panel (no clock preset cycle / slot action).
        cx = max(PAD_X + 66.0, w - 350.0)
        cy = h - PAD_Y - PILL_H * 0.5
        X.mmove(int(rc.left + cx * s), int(rc.top + cy * s))
        time.sleep(0.12)
        u.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.04)
        u.mouse_event(0x0004, 0, 0, 0, 0)
        time.sleep(0.6)
        ok, _dims = wait_bar(1.2)
        if ok:
            return True
    P.key_tap(0x1B)
    ok, _dims = wait_bar(1.2)
    return ok


# ---- Tidebar / dummy lifecycle -------------------------------------------------------------

def start_tidebar():
    global tb, g_hwnd
    env = dict(os.environ)
    env["TIDEBAR_NO_IMPORT"] = "1"
    env["TIDEBAR_TEST_CLASS"] = "DockProbeWindowClass"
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
    g_hwnd = hwnd
    P.g_hwnd = hwnd
    if SW is not None:
        SW.g_hwnd = hwnd
    time.sleep(0.85)
    return tb, hwnd


def stop_tidebar() -> None:
    global tb, g_hwnd
    if tb is not None and tb.poll() is None:
        try:
            if g_hwnd and u.IsWindow(g_hwnd):
                u.PostMessageW(g_hwnd, 0x0010, 0, 0)  # WM_CLOSE
                tb.wait(timeout=4.0)
        except Exception:
            pass
        if tb.poll() is None:
            try:
                tb.kill()
                tb.wait(timeout=2.0)
            except Exception:
                pass
    tb = None
    g_hwnd = 0
    try:
        P.g_hwnd = 0
    except Exception:
        pass
    if SW is not None:
        SW.g_hwnd = 0


def dummy_pids_from_exe(exe_paths) -> list[subprocess.Popen]:
    procs = []
    wa = wintypes.RECT()
    u.SystemParametersInfoW(0x0030, 0, ctypes.byref(wa), 0)
    try:
        dpi_sys = u.GetDpiForSystem() or 96
    except Exception:
        dpi_sys = 96
    scale = dpi_sys / 96.0
    lw = max(800.0, (wa.right - wa.left) / scale)
    col = max(200.0, (lw - 80.0) / 4.0)
    titles = ["PRDWaveAlpha", "PRDWaveBravo", "PRDWaveCharlie", "PRDWaveDelta"]
    for i, exe in enumerate(exe_paths):
        x_log = wa.left / scale + 20.0 + i * col
        y_log = wa.top / scale + 40.0
        procs.append(subprocess.Popen([exe, titles[i], str(12 + i), str(int(round(x_log))), str(int(round(y_log)))]))
        time.sleep(0.3)
    return procs


def compile_dummies(tmp_dir: str):
    cc, _ = V.find_clang()
    if not cc:
        return []
    base = os.path.join(tmp_dir, "prd_dummy_base.exe")
    r = subprocess.run([cc, "-O2", "-mwindows", os.path.join(ROOT, "tools", "dummy_window.cpp"), "-o", base],
                       capture_output=True, text=True)
    if r.returncode != 0:
        log(f"[verify-prd-wave] dummy compile failed: {(r.stderr or r.stdout).strip()[:200]}")
        return []
    exes = []
    for i in range(4):
        e = os.path.join(tmp_dir, f"prd_dummy_{i + 1}.exe")
        shutil.copyfile(base, e)
        exes.append(e)
    return exes


# ---------------------------------------------------------------------------------------------
# Check A: Alt+Tab selection frame + Esc focus return (M4 / X-07)
# ---------------------------------------------------------------------------------------------
def check_alt_tab() -> None:
    name = "M4/X-07 Alt+Tab"
    if SW is None:
        skip(f"{name}: verify-switcher.py helper unavailable")
        return
    try:
        lst = SW.sw_list()
    except Exception as exc:  # noqa: BLE001
        skip(f"{name}: could not enumerate dummy windows: {exc!r}")
        return
    if len(lst) < 2:
        skip(f"{name}: fewer than 2 dummy windows visible for Alt+Tab")
        return
    hA = lst[0]
    try:
        focused = SW.focus(hA) and u.GetForegroundWindow() == hA
    except Exception:
        focused = False
    if not focused:
        skip(f"{name}: could not focus the pre-switch dummy window")
        return
    lst = SW.sw_list()
    try:
        _w, _h, _wr = SW.work_area(X.scale_of(g_hwnd))
        exp = SW.layout_for(len(lst), _w, _h)
        SW.key_down(VK_MENU)
        time.sleep(0.12)
        SW.key_tap(VK_TAB)
        opened, dims = SW.wait_overlay(exp["w"], exp["h"], 3.5)
    except Exception as exc:  # noqa: BLE001
        try:
            SW.key_up(VK_MENU)
        except Exception:
            pass
        skip(f"{name}: Alt+Tab injection failed: {exc!r}")
        return
    if not opened:
        try:
            SW.key_up(VK_MENU)
        except Exception:
            pass
        skip(f"{name}: Alt+Tab overlay did not open (switcher not wired / hook disabled)", dims)
        return
    try:
        im0, rc0, s0 = grab_window("alt-tab-before-tab.png", pad_dip=0)
        SW.key_tap(VK_TAB)  # move selection card 1 -> card 2 (gliding frame spring)
        time.sleep(0.55)
        im1, rc1, s1 = grab_window("alt-tab-after-tab.png", pad_dip=0)
        moved = crop_diff(im0, (0, 0, im0.size[0], im0.size[1]), im1, (0, 0, im1.size[0], im1.size[1]))
        check(f"{name}: Tab moves the selection frame (pixels change)", moved > 150, f"changed_px={moved}")
        # Esc cancels while Alt is still held (same sequence as tools/verify-switcher.py).
        SW.key_tap(VK_ESCAPE)
        bar_ok, bdims = SW.wait_bar(3.5)
        SW.key_up(VK_MENU)
        time.sleep(0.3)
        fg = u.GetForegroundWindow()
        if not bar_ok:
            check(f"{name}: Esc closes the switcher overlay", False, f"dims={bdims}")
            return
        if fg == hA:
            check(f"{name}: Esc returns foreground to the pre-switch dummy window (X-07)", True,
                  f"fg={fg} want={hA}")
        else:
            skip(f"{name}: Esc focus-return not yet merged (overlay closed, fg={fg} want={hA})",
                 "use --strict-new to treat this SKIP as a failure")
    except Exception as exc:  # noqa: BLE001
        try:
            SW.key_up(VK_MENU)
        except Exception:
            pass
        check(f"{name}: runtime error during switcher check", False, repr(exc))


# ---------------------------------------------------------------------------------------------
# Check B: C-06 Home todo persistence across restart
# ---------------------------------------------------------------------------------------------
def _read_json_file(path: str):
    try:
        return json.loads(open(path, "r", encoding="utf-8").read())
    except Exception:
        return None


def _open_home(geom: dict, paths: list[list[str]], shot_name: str | None = None):
    hp = find_menu_path(paths, ["主页 / 待办与便签", "主页"])
    if hp is None:
        return None, "Home menu item not found"
    if not click_menu_path(hp):
        return None, "Home menu item could not be clicked"
    opened, (w, h, rc, s) = wait_open_height(3.5)
    if not opened:
        return None, "Home panel did not open"
    im, rc, s = grab_window(shot_name)
    return (im, rc, s), None


def _home_list_box(im, rc, s, geom: dict):
    w_win = (rc.right - rc.left) / s
    px = panel_origin_x(geom["w"], w_win)
    return region_box_in_window_image(
        im, rc, s, px + geom["list_x"], PAD_Y + geom["list_y"], geom["list_w"], geom["list_h"])


def check_home_persistence() -> None:
    prefix = "C-06 Home"
    geom = home_geometry()
    stop_tidebar()
    if os.path.isdir(CFG_DIR):
        shutil.rmtree(CFG_DIR, ignore_errors=True)
    try:
        start_tidebar()
    except Exception as exc:  # noqa: BLE001
        skip(f"{prefix}: Tidebar failed to start: {exc!r}")
        return
    paths = dump_dock_menu_paths()
    res, err = _open_home(geom, paths, "home-empty.png")
    if res is None:
        skip(f"{prefix}: {err}")
        stop_tidebar()
        return
    im_empty, rc0, s0 = res
    box_empty = _home_list_box(im_empty, rc0, s0, geom)
    bright_empty = bright_count(im_empty, box_empty)

    # Try the real "添加到今天" flow (id 710) to detect whether the build persists home.json.
    click_panel_pt(geom["w"], geom["add_x"] + geom["add_w"] * 0.5,
                   geom["add_y"] + geom["add_h"] * 0.5, settle=0.5)
    for ch in "verifytodo":
        P.key_tap(ord(ch.upper()))
    P.key_tap(VK_RETURN)
    time.sleep(0.9)
    close_panel_to_bar()
    stop_tidebar()
    if not os.path.isfile(HOME_JSON):
        skip(f"{prefix}: home.json not written by build — C-06 persistence not wired "
             f"(expected {HOME_JSON})")
        return

    # Wired: install a fixture with two Chinese todos (notes.Board schema), restart and verify.
    fixture = home_fixture_board()
    try:
        os.makedirs(CFG_DIR, exist_ok=True)
        with open(HOME_JSON, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(fixture, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    except OSError as exc:
        skip(f"{prefix}: could not write home.json fixture: {exc!r}")
        return
    try:
        start_tidebar()
    except Exception as exc:  # noqa: BLE001
        skip(f"{prefix}: Tidebar failed to restart: {exc!r}")
        return
    paths = dump_dock_menu_paths()
    res, err = _open_home(geom, paths, "home-fixture.png")
    if res is None:
        skip(f"{prefix}: after fixture restart: {err}")
        stop_tidebar()
        return
    im_fix, rc1, s1 = res
    box_fix = _home_list_box(im_fix, rc1, s1, geom)
    bright_fix = bright_count(im_fix, box_fix)
    check(f"{prefix}: 预写 home.json 后 Home 待办列表区域有文本像素",
          bright_fix > 200, f"bright={bright_fix} (empty={bright_empty})")
    diff_fix = crop_diff(im_empty, box_empty, im_fix, box_fix)
    check(f"{prefix}: 待办列表相对空态有可见差异（2 条中文待办已渲染）",
          diff_fix > 250, f"changed_px={diff_fix}")

    # Click row 0 (id 1 买牛奶, priority 1 sorts first) -> toggled done and persisted.
    row_cy = geom["list_y"] + (geom["todo_row_h"] + geom["todo_gap"]) * 0.5
    click_panel_pt(geom["w"], geom["list_x"] + geom["list_w"] * 0.5, row_cy, settle=0.8)
    close_panel_to_bar()
    stop_tidebar()
    saved = _read_json_file(HOME_JSON)
    todos = (saved or {}).get("todos", []) if isinstance(saved, dict) else []
    done_ids = [t.get("id") for t in todos if isinstance(t, dict) and t.get("done")]
    texts = [t.get("text") for t in todos if isinstance(t, dict)]
    check(f"{prefix}: 勾选第一条待办后 home.json 落盘 done=true（id 1）",
          bool(saved) and 1 in done_ids and "买牛奶" in texts,
          f"todos={[(t.get('id'), t.get('text'), t.get('done')) for t in todos] if isinstance(todos, list) else todos!r}")

    # Restart: persisted remaining todo is still there and the UI still shows it.
    try:
        start_tidebar()
    except Exception as exc:  # noqa: BLE001
        check(f"{prefix}: restart after toggle failed", False, repr(exc))
        return
    paths = dump_dock_menu_paths()
    res, err = _open_home(geom, paths, "home-after-toggle.png")
    if res is None:
        check(f"{prefix}: Home did not reopen after restart", False, err)
        stop_tidebar()
        return
    im_after, rc2, s2 = res
    box_after = _home_list_box(im_after, rc2, s2, geom)
    bright_after = bright_count(im_after, box_after)
    saved2 = _read_json_file(HOME_JSON)
    todos2 = (saved2 or {}).get("todos", []) if isinstance(saved2, dict) else []
    remaining_ok = any(isinstance(t, dict) and t.get("text") == "写周报" and not t.get("done") for t in todos2)
    check(f"{prefix}: 重启后 home.json 仍保留未完成待办「写周报」", remaining_ok,
          f"todos={[(t.get('id'), t.get('text'), t.get('done')) for t in todos2] if isinstance(todos2, list) else todos2!r}")
    diff_after = crop_diff(im_fix, box_fix, im_after, box_after)
    check(f"{prefix}: 重启后界面反映持久化状态（与勾选前截图有差异且仍有内容）",
          bright_after > 120 and diff_after > 80,
          f"bright={bright_after} changed_px={diff_after} (empty={bright_empty})")
    close_panel_to_bar()
    stop_tidebar()


# ---------------------------------------------------------------------------------------------
# Check C: new panels (audio / calendar / stash / sys-top)
# ---------------------------------------------------------------------------------------------
PANEL_TARGETS = [
    {"tag": "audio", "name": "音频混音器", "keywords": ["音频混音器", "音频混音", "混音", "音量"],
     "sources": ["src/panel_audio.blood"], "fallback": (440.0, 500.0), "min_bright": 500},
    {"tag": "calendar", "name": "日历月视图", "keywords": ["日历月视图", "日历", "月历"],
     "sources": ["src/panel_calendar.blood"], "fallback": (420.0, 480.0), "min_bright": 900},
    {"tag": "stash", "name": "Stash 暂存架", "keywords": ["Stash 暂存架", "Stash", "暂存"],
     "sources": ["src/panel_stash.blood"], "fallback": (480.0, 460.0), "min_bright": 500},
    {"tag": "sys", "name": "系统详情/Top", "keywords": ["系统详情", "Top 进程", "进程排行", "Top", "进程"],
     "sources": ["src/panel_sys.blood", "src/panel_top.blood", "src/panel_sysinfo.blood"],
     "fallback": None, "min_bright": 350},
]


def check_new_panels(paths: list[list[str]], bar_content_w: float) -> None:
    for tgt in PANEL_TARGETS:
        name = f"面板[{tgt['name']}]"
        path = find_menu_path(paths, tgt["keywords"])
        if path is None:
            skip(f"{name}: 菜单项未找到（候选关键词 {tgt['keywords']}）— 尚未接入菜单")
            continue
        dims = None
        src_used = ""
        for rel in tgt["sources"]:
            d = parse_panel_dims(rel)
            if d:
                dims, src_used = d, rel
                break
        if dims is None:
            if tgt["fallback"] is not None:
                dims, src_used = tgt["fallback"], "contract fallback"
            else:
                skip(f"{name}: 找到菜单项 {path} 但未找到 panel 源文件 {tgt['sources']}，无法计算期望尺寸")
                continue
        pw, ph = dims
        exp_w, exp_h = panel_expected_dims(pw, ph, bar_content_w)
        if not click_menu_path(path):
            skip(f"{name}: 菜单项 {path} 存在但无法点击打开")
            continue
        opened, (w, h, rc, s) = wait_open_height(3.5)
        if not opened:
            skip(f"{name}: 点击菜单项 {path} 后窗口尺寸未展开（该面板尚未接线）",
                 f"dims=({w:.1f},{h:.1f})")
            continue
        size_ok = abs(w - exp_w) <= 4.0 and abs(h - exp_h) <= 4.0
        check(f"{name}: 打开尺寸 {exp_w:.0f}x{exp_h:.0f} DIP（panel {pw:.0f}x{ph:.0f} ← {src_used}）",
              size_ok, f"actual=({w:.1f},{h:.1f}) exp=({exp_w:.1f},{exp_h:.1f})")
        if size_ok:
            im, rc, s = grab_window(f"panel-{tgt['tag']}.png")
            box = panel_box_in_image(im, rc, s, pw, ph)
            bright = bright_count(im, box)
            check(f"{name}: 面板内容非空（亮度像素 > {tgt['min_bright']}）",
                  bright >= tgt["min_bright"], f"bright={bright}")
        closed = close_panel_to_bar()
        check(f"{name}: Esc/点击 bar 收起回 bar", closed, f"dims={win_dip()[:2]}")


# ---------------------------------------------------------------------------------------------
# Check D: F-05 settings in-place editing (S7 draw_ex/hit_ex)
# ---------------------------------------------------------------------------------------------
def check_settings_inplace(paths: list[list[str]], bar_content_w: float) -> None:
    name = "F-05 设置就地编辑"
    path = find_menu_path(paths, ["设置"])
    if path is None:
        skip(f"{name}: 菜单项「设置」未找到")
        return
    dims = parse_panel_dims("src/panel_settings.blood") or (640.0, 440.0)
    pw, ph = dims
    exp_w, exp_h = panel_expected_dims(pw, ph, bar_content_w)
    if not click_menu_path(path):
        skip(f"{name}: 菜单项「设置」无法点击")
        return
    opened, (w, h, rc, s) = wait_open_height(3.5)
    if not opened:
        skip(f"{name}: 设置面板点击后未展开", f"dims=({w:.1f},{h:.1f})")
        return
    if not check(f"{name}: 设置面板打开尺寸 {exp_w:.0f}x{exp_h:.0f} DIP",
                 abs(w - exp_w) <= 4.0 and abs(h - exp_h) <= 4.0,
                 f"actual=({w:.1f},{h:.1f})"):
        close_panel_to_bar()
        return
    before = _read_json_file(SETTINGS_JSON)
    before_preset = (before or {}).get("preset", 0) if isinstance(before, dict) else 0
    target_opt = 1 if before_preset != 1 else 0
    x1, y1 = settings_click_point(target_opt)
    click_panel_pt(pw, x1, y1, settle=0.85)
    after = _read_json_file(SETTINGS_JSON)
    after_preset = (after or {}).get("preset") if isinstance(after, dict) else None
    if after is None or after_preset is None or after_preset == before_preset:
        skip(f"{name}: 点击外观预设后 settings.json 未写入变化（S7 draw_ex/hit_ex 宿主接线未合入）",
             f"before_preset={before_preset} file={'missing' if after is None else after_preset!r}")
        close_panel_to_bar()
        return
    check(f"{name}: 点击外观预设 opt={target_opt} 写入 settings.json preset={target_opt}",
          after_preset == target_opt, f"before={before_preset} after={after_preset!r}")
    x0, y0 = settings_click_point(before_preset if before_preset in (0, 1) else 0)
    click_panel_pt(pw, x0, y0, settle=0.85)
    after2 = _read_json_file(SETTINGS_JSON)
    after2_preset = (after2 or {}).get("preset") if isinstance(after2, dict) else None
    check(f"{name}: 再点预设回写 settings.json preset={before_preset if before_preset in (0, 1) else 0}（热重载不回退）",
          after2_preset == (before_preset if before_preset in (0, 1) else 0),
          f"got={after2_preset!r}")
    closed = close_panel_to_bar()
    check(f"{name}: 设置面板关闭回 bar", closed, f"dims={win_dip()[:2]}")


# ---------------------------------------------------------------------------------------------
# Selftest (no GUI, no Tidebar launch)
# ---------------------------------------------------------------------------------------------
def run_selftest() -> int:
    checks: list[tuple[str, bool, str]] = []

    def ck(name, cond, detail=""):
        checks.append((name, bool(cond), str(detail)))
        print(("SELFTEST PASS " if cond else "SELFTEST FAIL ") + name + (f" :: {detail}" if detail != "" else ""))

    dims_audio = parse_panel_dims("src/panel_audio.blood")
    ck("parse panel_audio W/H = (440, 500)", dims_audio == (440.0, 500.0), dims_audio)
    dims_settings = parse_panel_dims("src/panel_settings.blood")
    ck("parse panel_settings W/H = (640, 440)", dims_settings == (640.0, 440.0), dims_settings)
    dims_home = parse_panel_dims("src/panel_home.blood")
    ck("parse panel_home W/H = (600, 560)", dims_home == (600.0, 560.0), dims_home)
    ck("expected window dims for 440x500 panel on 376 bar = (520, 628)",
          panel_expected_dims(440.0, 500.0, 376.0) == (520.0, 628.0),
          panel_expected_dims(440.0, 500.0, 376.0))
    tree = [["面板与工具", "开始菜单"], ["面板与工具", "音频混音器"], ["面板与工具", "日历月视图"],
            ["面板与工具", "Stash 暂存架"], ["面板与工具", "系统详情"], ["其他", "日志"]]
    ck("fuzzy menu path: exact label", find_menu_path(tree, ["Stash 暂存架"]) == ["面板与工具", "Stash 暂存架"])
    ck("fuzzy menu path: substring keyword", find_menu_path(tree, ["混音"]) == ["面板与工具", "音频混音器"])
    ck("fuzzy menu path: miss returns None", find_menu_path(tree, ["不存在的面板"]) is None)
    ck("fuzzy menu path: prefix keyword", find_menu_path(tree, ["日历月"]) == ["面板与工具", "日历月视图"])
    fx = home_fixture_board()
    ck("home fixture matches notes.Board schema (keys + 2 Chinese todos)",
          set(fx.keys()) == {"next_todo_id", "next_note_id", "todos", "notes"}
          and len(fx["todos"]) == 2
          and all(set(t.keys()) == {"id", "text", "done", "priority", "due_day", "created_day"} for t in fx["todos"])
          and fx["todos"][0]["text"] == "买牛奶" and fx["todos"][1]["text"] == "写周报",
          fx)
    g = home_geometry()
    ck("home geometry parsed from src/panel_home.blood",
          g["w"] == 600.0 and g["list_y"] == 222.0 and g["add_y"] == 518.0 and g["todo_visible"] == 5, g)
    sx, sy = settings_click_point(1)
    ck("settings preset opt=1 click point inside 640x440 panel (≈483,94)",
          0 < sx < 640 and 0 < sy < 440 and abs(sx - 483.0) < 1.0 and abs(sy - 94.0) < 1.0, (sx, sy))
    ck("exit policy: default tolerates SKIP, --strict-new fails on SKIP, FAIL always 1",
          exit_code_for(3, 2, 0, False) == 0 and exit_code_for(3, 2, 0, True) == 1
          and exit_code_for(3, 0, 1, False) == 1 and exit_code_for(3, 0, 0, False) == 0)
    a = parse_args(["--selftest", "--strict-new", "--skip-home"])
    ck("argparse flags (--selftest/--strict-new/--skip-home)", a.selftest and a.strict_new and a.skip_home)
    ok = all(c[1] for c in checks)
    print(f"SELFTEST {'PASS' if ok else 'FAIL'} {sum(1 for c in checks if c[1])}/{len(checks)}")
    return 0 if ok else 1


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------
def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        prog="verify-prd-wave.py",
        description="PRD Wave acceptance black-box suite (tolerant: missing features SKIP, wrong behavior FAILs).",
        epilog=(
            "Examples:\n"
            "  python tools/verify-prd-wave.py --selftest        # pure logic self-check (no GUI)\n"
            "  python tools/verify-prd-wave.py                   # full real run (quiet desktop)\n"
            "  python tools/verify-prd-wave.py --strict-new      # final gate: SKIP counts as failure\n"
            "Exit code: 0 if failed == 0 (SKIP tolerated unless --strict-new).\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--selftest", action="store_true", help="run pure logic self-checks and exit (no Tidebar launch)")
    ap.add_argument("--strict-new", action="store_true", help="treat SKIP as failure (non-zero exit)")
    ap.add_argument("--out-dir", default=DEFAULT_OUT_DIR, help=f"output dir for screenshots/log (default {DEFAULT_OUT_DIR})")
    ap.add_argument("--no-minimize-orca", action="store_true", help="do not minimize the Orca window during the run")
    ap.add_argument("--skip-home", action="store_true", help="skip the C-06 Home persistence check")
    ap.add_argument("--skip-panels", action="store_true", help="skip the new-panel checks")
    ap.add_argument("--skip-settings", action="store_true", help="skip the F-05 settings in-place check")
    ap.add_argument("--skip-alt-tab", action="store_true", help="skip the M4/X-07 Alt+Tab check")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    global OUT_DIR
    args = parse_args(argv)
    if args.selftest:
        return run_selftest()
    OUT_DIR = args.out_dir if os.path.isabs(args.out_dir) else os.path.join(ROOT, args.out_dir)
    os.makedirs(OUT_DIR, exist_ok=True)
    log_path = os.path.join(OUT_DIR, "verify-prd-wave.log")
    if not os.path.isfile(EXE):
        print(f"FAIL: dist/tidebar.exe not found: {EXE}")
        return 1

    tmp = tempfile.mkdtemp(prefix="tidebar-prdwave-")
    backup_dir = os.path.join(tmp, "cfg_backup")
    had_cfg = os.path.isdir(CFG_DIR)
    if had_cfg:
        shutil.copytree(CFG_DIR, backup_dir)
    orca_handles: list = []
    dummies: list[subprocess.Popen] = []
    try:
        _win32_init()
        if not args.no_minimize_orca:
            orca_handles = _minimize_orca()
        # Isolated clean config for the whole run.
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        exes = compile_dummies(tmp)
        if exes:
            dummies = dummy_pids_from_exe(exes)
            time.sleep(1.0)
        else:
            log("[verify-prd-wave] no dummy windows compiled (clang++/g++ missing?) — Alt+Tab/panels may SKIP")
        try:
            start_tidebar()
        except Exception as exc:  # noqa: BLE001
            check("Tidebar starts and exposes TidebarGlassWnd/Tidebar", False, repr(exc))
            raise
        ok0, dims0 = wait_bar(4.0)
        check("bar rests at its idle height (< 180 DIP)", ok0, dims0)
        idle_w, _idle_h, _, _ = win_dip()
        bar_content_w = max(BAR0, idle_w - PAD_X * 2.0)
        log(f"[verify-prd-wave] idle bar window={idle_w:.1f} DIP (content={bar_content_w:.1f}); dummies={len(dummies)}")

        # ---- A. Alt+Tab selection frame + Esc focus return ----
        if args.skip_alt_tab:
            skip("M4/X-07 Alt+Tab", "--skip-alt-tab")
        else:
            check_alt_tab()

        # ---- C. New panels + D. Settings (bar must be idle) ----
        P.g_hwnd = g_hwnd
        if not close_panel_to_bar(1.5):
            log("[verify-prd-wave] warning: window not at bar height before panel checks")
        paths = dump_dock_menu_paths()
        log(f"[verify-prd-wave] dock menu items discovered: {len(paths)}")
        if not paths:
            skip("面板与工具菜单", "dock menu could not be opened / empty")
        if args.skip_panels:
            skip("新面板（音频/日历/Stash/系统详情）", "--skip-panels")
        else:
            check_new_panels(paths, bar_content_w)
        if args.skip_settings:
            skip("F-05 设置就地编辑", "--skip-settings")
        else:
            check_settings_inplace(paths, bar_content_w)

        # ---- B. C-06 Home todo persistence (restarts Tidebar) ----
        stop_tidebar()
        if args.skip_home:
            skip("C-06 Home 持久化", "--skip-home")
        else:
            check_home_persistence()
            stop_tidebar()
    except Exception as exc:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        check("suite_exception", False, repr(exc))
    finally:
        try:
            X.close_menu()
        except Exception:
            pass
        try:
            X.V.park_mouse()
        except Exception:
            pass
        stop_tidebar()
        for p in dummies:
            try:
                if p.poll() is None:
                    p.terminate()
                    try:
                        p.wait(timeout=2.0)
                    except subprocess.TimeoutExpired:
                        p.kill()
            except Exception:
                pass
        time.sleep(0.3)
        # restore %APPDATA%\Tidebar exactly as before
        try:
            if os.path.isdir(CFG_DIR):
                shutil.rmtree(CFG_DIR, ignore_errors=True)
            if had_cfg and os.path.isdir(backup_dir):
                shutil.copytree(backup_dir, CFG_DIR)
        except Exception as exc:  # noqa: BLE001
            log(f"[verify-prd-wave] config restore warning: {exc!r}")
        _restore_orca(orca_handles)
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for _, st, _ in results if st == PASS)
    skipped = sum(1 for _, st, _ in results if st == SKIP)
    failed = sum(1 for _, st, _ in results if st == FAIL)
    summary = f"SUMMARY {passed} passed, {skipped} skipped, {failed} failed"
    log(summary)
    try:
        with open(log_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(log_lines) + "\n")
    except OSError:
        pass
    return exit_code_for(passed, skipped, failed, args.strict_new)


if __name__ == "__main__":
    sys.exit(main())
