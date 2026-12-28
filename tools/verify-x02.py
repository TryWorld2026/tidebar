#!/usr/bin/env python3
"""Black-box regression suite for PRD X-02: the dock menu's "Bar 上显示的内容" submenu.

Drives the real dist/tidebar.exe against two throwaway Win32 dummy apps:
  1. The dock context menu groups the four bar-content toggles under one submenu
     (显示时钟 / 24 小时制 / 显示应用岛 / 显示桌面按钮) instead of four top-level entries.
  2. Each toggle flips its checked state, rewrites settings.json, and the bar width follows the
     layout: clock off -> -148 DIP, apps off (clock forced back on) -> 284 DIP, desk off -> 212 DIP.
  3. Turning the last visible island off is refused by forcing the counterpart back on.
  4. All four settings survive a Tidebar restart (launched without --reset) and the menu still
     reflects them; re-enabling apps/desk restores the 503 DIP default width.
  5. The desktop button still minimizes and restores the two dummy windows.

The user's %APPDATA%\\Tidebar state is backed up before the run and restored afterwards.
Exit code 0 iff every check passes.
"""

import ctypes
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "dist", "tidebar.exe")
CFG_DIR = os.path.join(os.environ["APPDATA"], "Tidebar")
CFG_FILE = os.path.join(CFG_DIR, "settings.json")

_spec = importlib.util.spec_from_file_location("verify_x01_mod", os.path.join(ROOT, "tools", "verify-x01.py"))
X = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(X)
V = X.V

u = X.u
for _lib in (u, X.u):
    _lib.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    _lib.FindWindowW.restype = wintypes.HWND
    _lib.IsWindow.argtypes = [wintypes.HWND]
    _lib.IsWindow.restype = wintypes.BOOL
    _lib.GetDpiForWindow.argtypes = [wintypes.HWND]
    _lib.GetDpiForWindow.restype = ctypes.c_uint
    _lib.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _lib.GetWindowRect.restype = wintypes.BOOL
    _lib.GetForegroundWindow.restype = wintypes.HWND
u.SetProcessDPIAware()
u.GetMenuItemCount.argtypes = [wintypes.HMENU]
u.GetMenuStringW.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.LPWSTR, ctypes.c_int, wintypes.UINT]
u.GetMenuItemRect.argtypes = [wintypes.HWND, wintypes.HMENU, wintypes.UINT, ctypes.POINTER(wintypes.RECT)]
u.GetMenuState.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.UINT]
u.GetMenuState.restype = wintypes.UINT

# ---- layout.blood geometry mirrored for 2 groups, default tier (standard), bottom position ----
PAD_X, PAD_Y, PILL_H = 40.0, 30.0, 56.0
PITCH, GAP, CLOCK_W, SYS_W = 52.0, 16.0, 132.0, 156.0
APPS2 = 99.0 + PITCH * 2.0   # 203
APPS1 = 99.0 + PITCH * 1.0   # 151


def win_w(apps_n, clock, desk):
    bar = 0.0
    if apps_n > 0:
        bar += 99.0 + PITCH * apps_n
    if clock:
        bar += (GAP if bar > 0.0 else 0.0) + CLOCK_W
    if desk:
        bar += (GAP if bar > 0.0 else 0.0) + PILL_H
    if bar > 0.0:
        bar += GAP + SYS_W
    return bar + PAD_X * 2.0


W_ALL = win_w(2, True, True)        # 503.33
W_NO_CLOCK = win_w(2, False, True)  # 355.33
W_CLOCK_DESK = win_w(0, True, True)  # 284.33
W_CLOCK_ONLY = win_w(0, True, False)  # 212.33
W_APPS_CLOCK = win_w(2, True, False)  # 431.33

TOGGLES = ["显示时钟", "24 小时制", "显示应用岛", "显示桌面按钮", "显示系统信息"]
SUBMENU = "Bar 上显示的内容"

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


def wdip(hwnd):
    rc = X.wrect(hwnd)
    s = X.scale_of(hwnd)
    return (rc.right - rc.left) / s, (rc.bottom - rc.top) / s


def wait_width(hwnd, exp, tol=2.5, timeout=3.0):
    t0 = time.time()
    w = 0.0
    while time.time() - t0 < timeout:
        X.pump()
        w = wdip(hwnd)[0]
        if abs(w - exp) <= tol:
            return True, round(w, 1)
        time.sleep(0.08)
    return False, round(wdip(hwnd)[0], 1)


def hmenu_of(m):
    return u.SendMessageW(m, 0x01E1, 0, 0)


def item_labels(hm):
    labels = []
    for i in range(u.GetMenuItemCount(hm)):
        buf = ctypes.create_unicode_buffer(160)
        u.GetMenuStringW(hm, i, buf, 160, 0x400)
        labels.append(buf.value)
    return labels


def menu_items(ms):
    hm = hmenu_of(ms[0][0])
    labels = item_labels(hm)
    states = {}
    for i, lab in enumerate(labels):
        states[lab] = bool(u.GetMenuState(hm, i, 0x400) & 0x8)
    return labels, states


def hover_submenu(ms):
    """Hover the submenu parent item and return the submenu's window tuple + its labels."""
    if not ms:
        return None, []
    ph = ms[0][0]
    hm = hmenu_of(ph)
    labels = item_labels(hm)
    idx = None
    for i, lab in enumerate(labels):
        if SUBMENU in lab:
            idx = i
            break
    if idx is None:
        return None, []
    ir = wintypes.RECT()
    u.GetMenuItemRect(ph, hm, idx, ctypes.byref(ir))
    cx, cy = (ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2
    X.mmove(cx, cy)
    t0 = time.time()
    while time.time() - t0 < 1.8:
        X.pump()
        for m in X.menus():
            if m[0] == ph:
                continue
            labs = item_labels(hmenu_of(m[0]))
            if any("显示时钟" in l for l in labs):
                return m, labs
        time.sleep(0.08)
    return None, []


def read_cfg():
    try:
        with open(CFG_FILE, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def read_cfg_retry(key, exp, timeout=2.0):
    t0 = time.time()
    val = None
    while time.time() - t0 < timeout:
        val = read_cfg().get(key)
        if val == exp:
            return val
        time.sleep(0.08)
    return read_cfg().get(key)


def close_menu_safe():
    for _ in range(4):
        if not X.menus():
            return
        could = False
        for m in X.menus():
            try:
                u.SendMessageW(m[0], 0x001F, 0, 0)  # WM_CANCELMODE
                could = True
            except Exception:
                pass
        if not could:
            break
        time.sleep(0.15)


def dock_menu_idle():
    """Close any popup and return to the idle bar."""
    for _ in range(3):
        if not X.menus():
            break
        u.keybd_event(0x1B, 0, 0, 0)
        time.sleep(0.06)
        u.keybd_event(0x1B, 0, 2, 0)
        time.sleep(0.2)


def start_tidebar_noreset():
    env = dict(os.environ)
    env["TIDEBAR_NO_IMPORT"] = "1"
    env["TIDEBAR_TEST_CLASS"] = "DockProbeWindowClass"
    tb = subprocess.Popen([EXE], cwd=ROOT, env=env)
    g_hwnd = 0
    for _ in range(120):
        g_hwnd = u.FindWindowW("TidebarGlassWnd", "Tidebar")
        if g_hwnd and u.IsWindow(g_hwnd):
            break
        time.sleep(0.05)
    if not g_hwnd or not u.IsWindow(g_hwnd):
        raise RuntimeError("Tidebar window not found")
    time.sleep(0.9)
    return tb, g_hwnd


def main():
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    cc = shutil.which("clang++") or shutil.which("g++")
    if not cc:
        print("FAIL: no clang++/g++ to build dummy apps")
        return 1

    tmp = tempfile.mkdtemp(prefix="tidebar-x02-")
    base_exe = os.path.join(tmp, "x02_base.exe")
    src = os.path.join(ROOT, "tools", "dummy_window.cpp")
    r = subprocess.run([cc, "-O2", "-mwindows", src, "-o", base_exe], capture_output=True, text=True)
    if r.returncode != 0:
        print("FAIL: dummy compile failed:", r.stderr)
        shutil.rmtree(tmp, ignore_errors=True)
        return 1
    exes = []
    for i in range(2):
        e = os.path.join(tmp, f"x02_app{i}.exe")
        shutil.copyfile(base_exe, e)
        exes.append(e)

    backup_dir = None
    if os.path.isdir(CFG_DIR):
        backup_dir = os.path.join(tmp, "cfg_backup")
        shutil.copytree(CFG_DIR, backup_dir)

    dummies = []
    tb = None
    g_hwnd = 0
    try:
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        subprocess.run(["taskkill", "/F", "/FI", "IMAGENAME eq x02_app*.exe"], capture_output=True)

        rcw = wintypes.RECT()
        u.SystemParametersInfoW(0x0030, 0, ctypes.byref(rcw), 0)
        sw = (u.GetDpiForSystem() or 96) / 96.0
        dock_top = int(rcw.bottom - 104 * sw - 16 * sw)
        dock_bot = int(rcw.bottom - 16 * sw)
        bgw = 1100
        bgx = int((rcw.left + rcw.right - bgw) // 2)
        bgy = int(dock_top - 140)
        X.make_stripes(bgx, bgy, bgw, int(dock_bot + 50 - bgy))

        names = ["X02 Alpha", "X02 Beta"]
        for i in range(2):
            dummies.append(subprocess.Popen([exes[i], names[i], str(12 + i), str(rcw.left + 60 + i * 300), str(rcw.top + 40)]))
        for _ in range(25):
            X.pump()
            time.sleep(0.04)
        for _ in range(40):
            h = u.FindWindowW("DockProbeWindowClass", names[0])
            if h and u.IsWindow(h):
                break
            time.sleep(0.05)

        # ---- 1. Default two-slot bar; dock menu now nests the four toggles ----
        tb, g_hwnd = V.start_tidebar(ROOT, ["--reset"])
        ok, w = wait_width(g_hwnd, W_ALL, timeout=4.0)
        check("default bar with two slot apps is 503 DIP", ok, w)

        X.V.park_mouse()
        time.sleep(0.25)
        ms = X.open_menu_pt(g_hwnd, PAD_X + APPS2 - 18.0, 58.0)
        labels, states = menu_items(ms)
        check("dock menu opens", bool(ms), labels[:6])
        check("dock menu has the 显示内容 submenu", SUBMENU in labels, labels)
        top_toggles = [t for t in TOGGLES if t in labels]
        check("no toggle remains a top-level dock entry", len(top_toggles) == 0, top_toggles)
        sub, sub_labels = hover_submenu(ms)
        check("submenu opens on hover", sub is not None, sub_labels)
        check("submenu lists the four toggles in order", sub_labels == TOGGLES, sub_labels)

        def pick(toggle):
            """Open the dock menu and click a submenu toggle by label."""
            X.V.park_mouse()
            time.sleep(0.2)
            m = X.open_menu_pt(g_hwnd, sub_menu_x(), 58.0)
            if not m:
                return False, []
            sm, labs = hover_submenu(m)
            if sm is None:
                dock_menu_idle()
                return False, labs
            hm = hmenu_of(sm[0])
            pos = None
            for i, lab in enumerate(labs):
                if toggle in lab:
                    pos = i
                    break
            if pos is None:
                dock_menu_idle()
                return False, labs
            ir = wintypes.RECT()
            u.GetMenuItemRect(sm[0], hm, pos, ctypes.byref(ir))
            px, py = (ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2
            X.mmove(px, py)
            time.sleep(0.35)
            u.mouse_event(0x0002, 0, 0, 0, 0)
            time.sleep(0.04)
            u.mouse_event(0x0004, 0, 0, 0, 0)
            time.sleep(0.9)
            X.pump()
            return True, labs

        vis = {"apps2": True, "clock": True, "desk": True}

        def sub_menu_x():
            if vis["apps2"]:
                return PAD_X + (APPS2 + PITCH) - 18.0  # whole pill spans 251 for 2 slots
            return PAD_X + CLOCK_W * 0.5

        def check_sub_state(expect, tag):
            X.V.park_mouse()
            time.sleep(0.2)
            m = X.open_menu_pt(g_hwnd, sub_menu_x(), 58.0)
            sm, labs = hover_submenu(m)
            if sm is None:
                dock_menu_idle()
                return False, {}
            hm = hmenu_of(sm[0])
            got = {}
            for i, lab in enumerate(labs):
                got[lab] = bool(u.GetMenuState(hm, i, 0x400) & 0x8)
            dock_menu_idle()
            norm = {k: got.get(k) for k in TOGGLES}
            return norm == expect, norm

        all_on = {t: True for t in TOGGLES}
        ok1, st = check_sub_state(all_on, "initial")
        check("submenu toggles all start checked", ok1, st)

        # ---- 2. 24h toggle flips state + persists, no width impact ----
        okp, _ = pick("24 小时制")
        check("pick 24 小时制 in submenu", okp, "")
        check("h24 persisted false", read_cfg_retry("h24", False) is False, read_cfg().get("h24"))
        oks, st = check_sub_state({**all_on, "24 小时制": False}, "24h")
        check("24 小时制 unchecked in reopened menu", oks and st.get("24 小时制") is False, st)
        ok, w = wait_width(g_hwnd, W_ALL, timeout=1.2, tol=2.5)
        check("clock format toggle leaves bar width unchanged", ok, w)

        # ---- 3. clock off narrows by one clock island (132 + 16 gap) ----
        okp, _ = pick("显示时钟")
        vis["clock"] = False
        check("pick 显示时钟 in submenu", okp, "")
        check("clock persisted false", read_cfg_retry("clock", False) is False, read_cfg().get("clock"))
        ok, w = wait_width(g_hwnd, W_NO_CLOCK)
        check("clock off shrinks bar to apps + desk (355 DIP)", ok, w)
        oks, st = check_sub_state({**all_on, "24 小时制": False, "显示时钟": False}, "clock")
        check("submenu reflects clock unchecked", oks and st.get("显示时钟") is False and st.get("显示应用岛") is True, st)

        # ---- 4. apps off while clock off -> clock forced back on ----
        okp, _ = pick("显示应用岛")
        vis["apps2"] = False
        vis["clock"] = True
        check("pick 显示应用岛 in submenu", okp, "")
        check("apps persisted false", read_cfg_retry("apps", False) is False, read_cfg().get("apps"))
        check("clock persisted true (forced back on)", read_cfg_retry("clock", True) is True, read_cfg().get("clock"))
        ok, w = wait_width(g_hwnd, W_CLOCK_DESK)
        check("apps off re-shows clock and yields 284 DIP", ok, w)
        oks, st = check_sub_state({**all_on, "24 小时制": False, "显示应用岛": False}, "apps")
        check("submenu shows clock on / apps off", oks and st.get("显示时钟") is True and st.get("显示应用岛") is False, st)

        # ---- 5. desk off leaves the clock only ----
        okp, _ = pick("显示桌面按钮")
        vis["desk"] = False
        check("pick 显示桌面按钮 in submenu", okp, "")
        check("show_desk persisted false", read_cfg_retry("show_desk", False) is False, read_cfg().get("show_desk"))
        ok, w = wait_width(g_hwnd, W_CLOCK_ONLY)
        check("desk off leaves clock only (212 DIP)", ok, w)
        oks, st = check_sub_state({**all_on, "24 小时制": False, "显示应用岛": False, "显示桌面按钮": False}, "desk")
        check("submenu reflects desk unchecked", oks and st.get("显示桌面按钮") is False, st)

        # ---- 6. Restart without --reset: all four settings + menu states survive ----
        X.V.park_mouse()
        rc = V.close_tidebar(tb, g_hwnd)
        tb = None
        check("clean shutdown before restart", rc == 0, rc)
        time.sleep(0.4)
        tb, g_hwnd = start_tidebar_noreset()
        ok, w = wait_width(g_hwnd, W_CLOCK_ONLY, timeout=4.0)
        check("settings survive restart (212 DIP, clock only)", ok, w)
        oks, st = check_sub_state({**all_on, "24 小时制": False, "显示应用岛": False, "显示桌面按钮": False}, "restart")
        check("submenu states survive restart", oks, st)

        # ---- 7. Re-enable apps and desk; default bar returns ----
        okp, _ = pick("显示应用岛")
        vis["apps2"] = True
        check("pick 显示应用岛 again", okp, "")
        check("apps persisted true", read_cfg_retry("apps", True) is True, read_cfg().get("apps"))
        ok, w = wait_width(g_hwnd, W_APPS_CLOCK)
        check("apps on with clock but desk off is 431 DIP", ok, w)
        okp, _ = pick("显示桌面按钮")
        vis["desk"] = True
        check("pick 显示桌面按钮 again", okp, "")
        check("show_desk persisted true", read_cfg_retry("show_desk", True) is True, read_cfg().get("show_desk"))
        ok, w = wait_width(g_hwnd, W_ALL)
        check("desk on restores the 503 DIP bar", ok, w)
        okp, _ = pick("24 小时制")
        check("24 小时制 back to true", read_cfg_retry("h24", True) is True, read_cfg().get("h24"))

        # ---- 8. Desktop button still minimizes and restores both dummy windows ----
        X.V.park_mouse()
        time.sleep(0.2)
        d_hwnds = [u.FindWindowW("DockProbeWindowClass", nm) for nm in names]
        d_hwnds = [h for h in d_hwnds if h]
        desk_cx = PAD_X + APPS2 + GAP + CLOCK_W + GAP + PILL_H * 0.5  # 435
        V.click_dock(g_hwnd, desk_cx, 58.0)
        t0 = time.time()
        while time.time() - t0 < 2.5 and not all(u.IsIconic(h) for h in d_hwnds):
            X.pump()
            time.sleep(0.08)
        check("desktop button minimizes both app windows", len(d_hwnds) == 2 and all(u.IsIconic(h) for h in d_hwnds),
              [bool(u.IsIconic(h)) for h in d_hwnds])
        V.click_dock(g_hwnd, desk_cx, 58.0)
        t0 = time.time()
        while time.time() - t0 < 2.5 and any(u.IsIconic(h) for h in d_hwnds):
            X.pump()
            time.sleep(0.08)
        check("second desktop click restores both windows", len(d_hwnds) == 2 and not any(u.IsIconic(h) for h in d_hwnds),
              [bool(u.IsIconic(h)) for h in d_hwnds])
    except Exception as e:
        check("suite_exception", False, repr(e))
    finally:
        dock_menu_idle()
        X.V.park_mouse()
        if tb is not None and tb.poll() is None:
            try:
                rc = V.close_tidebar(tb, g_hwnd)
                if rc != 0:
                    tb.kill()
            except Exception:
                tb.kill()
        for p in dummies:
            if p.poll() is None:
                try:
                    p.terminate()
                    p.wait(timeout=2)
                except Exception:
                    p.kill()
        time.sleep(0.3)
        subprocess.run(["taskkill", "/F", "/FI", "IMAGENAME eq x02_app*.exe"], capture_output=True)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        if backup_dir and os.path.isdir(backup_dir):
            shutil.copytree(backup_dir, CFG_DIR)
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"SUMMARY {passed}/{len(results)} passed")
    return 0 if passed == len(results) and results else 1


if __name__ == "__main__":
    sys.exit(main())
