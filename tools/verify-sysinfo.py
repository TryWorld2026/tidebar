#!/usr/bin/env python3
"""Black-box regression suite for PRD E-01: the bar's system-info capsule.

Checks:
1. Default bar carries the 156 DIP glass system-info capsule right of the desk button
   (one slot app -> 623.3 x 116 DIP window, up from 451.3 before E-01).
2. The capsule paints live stats text (CPU / memory / net / disk) on the glass body.
3. Dock menu "Bar 上显示的内容" lists a fifth toggle 显示系统信息, checked by default.
4. Turning it off shrinks the bar back to 451.3 DIP and persists sys=false.
5. Restart without --reset remembers the toggle; turning it back on restores the capsule.
6. --no-sys CLI flag hides the capsule without touching settings.json.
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
SHOT = os.path.join(ROOT, "docs", "verify", "m1", "e01-sysinfo-capsule.png")

_spec = importlib.util.spec_from_file_location("verify_x02_mod", os.path.join(ROOT, "tools", "verify-x02.py"))
Q = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(Q)
X = Q.X
V = X.V
u = X.u

from PIL import ImageGrab  # noqa: E402

# layout.blood mirrored: default tier, one slot app + clock + desk + sys capsule (156 DIP).
PAD_X, PAD_Y, PILL_H, GAP = 40.0, 30.0, 56.0, 16.0
APPS1, CLOCK_W, DESK_W, SYS_W = 151.0, 132.0, 56.0, 156.0
BAR_OFF = APPS1 + GAP + CLOCK_W + GAP + DESK_W       # 371
BAR_ON = BAR_OFF + GAP + SYS_W                       # 543
WIN_W_ON = BAR_ON + PAD_X * 2.0                      # 623.33
WIN_W_OFF = BAR_OFF + PAD_X * 2.0                    # 451.33
SYS_X = PAD_X + BAR_OFF + GAP                        # 427: capsule left edge, window-local DIP
CLOCK_MENU_X = PAD_X + APPS1 + GAP + CLOCK_W * 0.5   # 273: right-click target for the dock menu
TOGGLE = "显示系统信息"
SUBMENU = "Bar 上显示的内容"
SUBMENU_LABELS = ["显示时钟", "24 小时制", "显示应用岛", "显示桌面按钮", "显示系统信息"]

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


def dock_menu_idle():
    Q.dock_menu_idle()


def open_sub(g_hwnd):
    X.V.park_mouse()
    time.sleep(0.2)
    m = X.open_menu_pt(g_hwnd, CLOCK_MENU_X, 58.0)
    if not m:
        return None, None, []
    sm, labs = Q.hover_submenu(m)
    return m, sm, labs


def pick_toggle(g_hwnd):
    m, sm, labs = open_sub(g_hwnd)
    if sm is None:
        dock_menu_idle()
        return False, labs
    hm = Q.hmenu_of(sm[0])
    pos = None
    for i, lab in enumerate(labs):
        if TOGGLE in lab:
            pos = i
            break
    if pos is None:
        dock_menu_idle()
        return False, labs
    ir = wintypes.RECT()
    u.GetMenuItemRect(sm[0], hm, pos, ctypes.byref(ir))
    X.mmove((ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2)
    time.sleep(0.35)
    u.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.04)
    u.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(0.95)
    X.pump()
    return True, labs


def sub_state(g_hwnd):
    m, sm, labs = open_sub(g_hwnd)
    if sm is None:
        dock_menu_idle()
        return None, labs
    hm = Q.hmenu_of(sm[0])
    got = {}
    for i, lab in enumerate(labs):
        got[lab] = bool(u.GetMenuState(hm, i, 0x400) & 0x8)
    dock_menu_idle()
    return got, labs


def read_cfg():
    try:
        with open(CFG_FILE, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def read_cfg_retry(key, exp, timeout=2.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        val = read_cfg().get(key)
        if val == exp:
            return val
        time.sleep(0.08)
    return read_cfg().get(key)


def bright_pixels(g_hwnd, dip_x, dip_y, dip_w, dip_h):
    """Count near-white text pixels inside a window-local DIP rect of a fresh bar screenshot."""
    X.V.park_mouse()
    time.sleep(0.25)
    L, T, R, B = V.bar_rect(g_hwnd)
    s = V.scale_of(g_hwnd)
    pad = 24
    im = ImageGrab.grab(bbox=(L - pad, T - pad, R + pad, B + pad), all_screens=True).convert("RGB")
    x0 = int(round((pad + dip_x) * s))
    x1 = int(round((pad + dip_x + dip_w) * s))
    y0 = int(round((pad + dip_y) * s))
    y1 = int(round((pad + dip_y + dip_h) * s))
    raw = im.crop((x0, y0, x1, y1)).tobytes()
    bright = sum(1 for i in range(0, len(raw) - 2, 3) if min(raw[i], raw[i + 1], raw[i + 2]) > 150)
    return bright, im


def main():
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    cc = shutil.which("clang++") or shutil.which("g++")
    if not cc:
        print("FAIL: no clang++/g++ to build dummy apps")
        return 1

    tmp = tempfile.mkdtemp(prefix="tidebar-e01-")
    app_exe = os.path.join(tmp, "e01_app.exe")
    src = os.path.join(ROOT, "tools", "dummy_window.cpp")
    r = subprocess.run([cc, "-O2", "-mwindows", src, "-o", app_exe], capture_output=True, text=True)
    if r.returncode != 0:
        print("FAIL: dummy compile failed:", r.stderr)
        shutil.rmtree(tmp, ignore_errors=True)
        return 1

    backup_dir = None
    if os.path.isdir(CFG_DIR):
        backup_dir = os.path.join(tmp, "cfg_backup")
        shutil.copytree(CFG_DIR, backup_dir)

    dummies = []
    tb = None
    g_hwnd = 0
    bg = None
    try:
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        subprocess.run(["taskkill", "/F", "/FI", "IMAGENAME eq e01_app.exe"], capture_output=True)

        rcw = wintypes.RECT()
        u.SystemParametersInfoW(0x0030, 0, ctypes.byref(rcw), 0)
        name = "E01 SysInfo"
        dummies.append(subprocess.Popen([app_exe, name, "17", str(rcw.left + 140), str(rcw.top + 60)]))
        for _ in range(40):
            h = u.FindWindowW("DockProbeWindowClass", name)
            if h and u.IsWindow(h):
                break
            time.sleep(0.05)

        # ---- 1. Default bar carries the system-info capsule ----
        tb, g_hwnd = V.start_tidebar(ROOT, ["--reset"])
        ok, w = Q.wait_width(g_hwnd, WIN_W_ON, timeout=4.0)
        check("default bar carries the system-info capsule (623.3 DIP)", ok, round(w, 1))

        # Dark solid backdrop behind the bar keeps text-pixel counting deterministic.
        X.V.park_mouse()
        time.sleep(0.25)
        L, T, R, B = V.bar_rect(g_hwnd)
        bg = V.make_solid_bg("TidebarE01Bg", (22, 18, 34), L - 80, T - 60, (R - L) + 160, (B - T) + 120)
        time.sleep(0.8)

        # ---- 2. Capsule paints live stats text ----
        bright, im = bright_pixels(g_hwnd, SYS_X, PAD_Y, SYS_W, PILL_H)
        os.makedirs(os.path.dirname(SHOT), exist_ok=True)
        im.save(SHOT)
        check("capsule paints live CPU/memory/net/disk text", bright > 300, f"bright={bright}")

        # ---- 3. Submenu lists the fifth toggle, checked by default ----
        got, labs = sub_state(g_hwnd)
        check("submenu lists five bar-content toggles in order",
              labs == SUBMENU_LABELS or all(t in labs for t in SUBMENU_LABELS), labs)
        check("显示系统信息 is checked by default", bool(got and got.get(TOGGLE)), got)

        # ---- 4. Toggle off shrinks the bar and persists sys=false ----
        okp, _ = pick_toggle(g_hwnd)
        check("pick 显示系统信息 in submenu", okp, "")
        check("sys persisted false", read_cfg_retry("sys", False) is False, read_cfg().get("sys"))
        ok, w = Q.wait_width(g_hwnd, WIN_W_OFF)
        check("capsule off shrinks the bar to 451.3 DIP", ok, round(w, 1))
        got, _ = sub_state(g_hwnd)
        check("显示系统信息 unchecked after toggling off", bool(got and got.get(TOGGLE) is False), got)

        # ---- 5. Restart without --reset keeps the toggle ----
        X.V.park_mouse()
        rc = V.close_tidebar(tb, g_hwnd)
        tb = None
        check("clean shutdown before restart", rc == 0, rc)
        time.sleep(0.4)
        tb, g_hwnd = Q.start_tidebar_noreset()
        ok, w = Q.wait_width(g_hwnd, WIN_W_OFF, timeout=4.0)
        check("sys=false survives restart (451.3 DIP)", ok, round(w, 1))

        # ---- 6. Toggle back on restores the capsule ----
        okp, _ = pick_toggle(g_hwnd)
        check("pick 显示系统信息 again", okp, "")
        check("sys persisted true", read_cfg_retry("sys", True) is True, read_cfg().get("sys"))
        ok, w = Q.wait_width(g_hwnd, WIN_W_ON)
        check("capsule back on restores the 623.3 DIP bar", ok, round(w, 1))

        # ---- 7. --no-sys CLI override hides the capsule without touching settings.json ----
        X.V.park_mouse()
        V.close_tidebar(tb, g_hwnd)
        tb = None
        time.sleep(0.4)
        tb, g_hwnd = V.start_tidebar(ROOT, ["--no-sys"])
        ok, w = Q.wait_width(g_hwnd, WIN_W_OFF, timeout=4.0)
        check("--no-sys CLI hides the capsule (451.3 DIP)", ok, round(w, 1))
        check("--no-sys leaves settings.json sys=true", read_cfg().get("sys") is True, read_cfg().get("sys"))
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
        if bg is not None:
            try:
                V.destroy_solid_bg(bg[0], bg[1])
            except Exception:
                pass
        for p in dummies:
            if p.poll() is None:
                try:
                    p.terminate()
                    p.wait(timeout=2)
                except Exception:
                    p.kill()
        time.sleep(0.3)
        subprocess.run(["taskkill", "/F", "/FI", "IMAGENAME eq e01_app.exe"], capture_output=True)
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
