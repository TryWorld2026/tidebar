#!/usr/bin/env python3
"""Black-box regression suite for PRD A-04: multi-window count badge on app slots.

Drives the real dist/tidebar.exe against two throwaway Win32 dummy apps (tools/dummy_window.cpp):
  - a04_dup.exe is launched twice -> one window group with 2 windows (one slot, count badge "2");
  - a04_one.exe is launched once -> its own group with 1 window (no badge).
Tidebar runs with --accent=indigo so the accent badge colour is deterministic.

Checks:
  1. Two slots at 503.3 DIP with the multi-window group's slot showing indigo badge pixels in the
     icon's top-right corner, while the single-window slot shows none.
  2. Closing one window of the pair removes the badge (group falls back to 1 window).
  3. Launching a second instance again restores the badge (group grows back to 2 windows).

The user's %APPDATA%\\Tidebar state is backed up before the run and restored afterwards; the capture
is written under docs/verify/m1/. Exit code 0 iff every check passes.
"""

import ctypes
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes

from PIL import ImageGrab

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "dist", "tidebar.exe")
OUT_DIR = os.path.join(ROOT, "docs", "verify", "m1")
CFG_DIR = os.path.join(os.environ["APPDATA"], "Tidebar")
CFG_FILE = os.path.join(CFG_DIR, "settings.json")
PINS_FILE = os.path.join(CFG_DIR, "pins.txt")
HIDDEN_FILE = os.path.join(CFG_DIR, "hidden.txt")
ICONS_DIR = os.path.join(CFG_DIR, "icons")

_spec = importlib.util.spec_from_file_location("verify_x01_mod", os.path.join(ROOT, "tools", "verify-x01.py"))
X = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(X)
V = X.V

u = ctypes.windll.user32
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

# ---- layout.blood mirrored: 2 slots, default tier, bottom position ----
N_SLOTS = 2
APP_PITCH = 52.0
PAD_Y, PILL_H = 30.0, 30.0 + 0.0
PILL_H = 56.0
APPS_W = 99.0 + APP_PITCH * N_SLOTS          # 203
BAR_W = APPS_W + 16.0 + 132.0 + 16.0 + 56.0 + 16.0 + 156.0  # 595 (incl. E-01 sys capsule)
WIN_W = BAR_W + 80.0                          # 503
WIN_H = PILL_H + 60.0                         # 116
SLOT_CX = [115.5, 167.5]
ICON_MID_Y = PAD_Y + PILL_H * 0.5             # 58
ICON_SIZE = 31.0
# Badge geometry in draw_frame: half badge 8x8 DIP centred at cx + isz/2 - 3, icy - isz/2 + 3.
BADGE_HALF = 8.0
BADGE_OFF = ICON_SIZE * 0.5 - 3.0             # 12.5
BADGE_INSET = ICON_SIZE * 0.5 - 3.0           # 12.5 (upwards)

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


def wrect(hwnd):
    rc = wintypes.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(rc))
    return rc.left, rc.top, rc.right, rc.bottom


def scale_of(hwnd):
    return (u.GetDpiForWindow(hwnd) or 96) / 96.0


def wdip(hwnd):
    l, t, r, b = wrect(hwnd)
    s = scale_of(hwnd)
    return (r - l) / s, (b - t) / s, l, t, s


def wait_until(fn, timeout=4.0, step=0.08):
    t0 = time.time()
    while time.time() - t0 < timeout:
        X.pump()
        if fn():
            return True
        time.sleep(step)
    return fn()


def wait_size(hwnd, w_exp, h_exp, timeout=4.0, tol=2.5):
    def ok():
        w, h, _, _, _ = wdip(hwnd)
        return abs(w - w_exp) <= tol and abs(h - h_exp) <= tol

    if not wait_until(ok, timeout):
        return False, wdip(hwnd)[:2]
    return True, wdip(hwnd)[:2]


def grab_box(box):
    return ImageGrab.grab(bbox=box, all_screens=True).convert("RGB")


def indigo_pixels(img):
    """Count vivid indigo badge pixels (#6366F1 pushed through vivid()): blue >> red/green."""
    px = img.load()
    w, h = img.size
    n = 0
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if b >= 150 and b - r >= 70 and b - g >= 60:
                n += 1
    return n


def badge_box(g_hwnd, slot_idx):
    l, t, _, _ = wrect(g_hwnd)
    s = scale_of(g_hwnd)
    cx = SLOT_CX[slot_idx] + BADGE_OFF
    cy = ICON_MID_Y - BADGE_INSET
    x0 = l + int(round((cx - BADGE_HALF) * s))
    y0 = t + int(round((cy - BADGE_HALF) * s))
    x1 = l + int(round((cx + BADGE_HALF) * s))
    y1 = t + int(round((cy + BADGE_HALF) * s))
    return (x0, y0, x1, y1)


def slot_counts(g_hwnd):
    return [indigo_pixels(grab_box(badge_box(g_hwnd, i))) for i in range(N_SLOTS)]


def find_dummy(title, timeout=4.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        h = u.FindWindowW("DockProbeWindowClass", title)
        if h and u.IsWindow(h):
            return h
        time.sleep(0.06)
    return 0


def grab_window(hwnd, fname, pad=24):
    l, t, r, b = wrect(hwnd)
    box = (l - pad, t - pad, r + pad, b + pad)
    ImageGrab.grab(bbox=box, all_screens=True).save(os.path.join(OUT_DIR, fname))


def main():
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    cc = shutil.which("clang++") or shutil.which("g++")
    if not cc:
        print("FAIL: no clang++/g++ to build dummy apps")
        return 1

    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="tidebar-a04-")
    base_exe = os.path.join(tmp, "a04_base.exe")
    src = os.path.join(ROOT, "tools", "dummy_window.cpp")
    r = subprocess.run([cc, "-O2", "-mwindows", src, "-o", base_exe], capture_output=True, text=True)
    if r.returncode != 0:
        print("FAIL: dummy compile failed:", r.stderr)
        shutil.rmtree(tmp, ignore_errors=True)
        return 1
    dup_exe = os.path.join(tmp, "a04_dup.exe")
    one_exe = os.path.join(tmp, "a04_one.exe")
    shutil.copyfile(base_exe, dup_exe)
    shutil.copyfile(base_exe, one_exe)

    # Backup existing Tidebar config/icons (restored in finally).
    backup = {}
    for f in (CFG_FILE, PINS_FILE, HIDDEN_FILE):
        if os.path.exists(f):
            with open(f, "rb") as fh:
                backup[f] = fh.read()
    backup_icons = {}
    if os.path.isdir(ICONS_DIR):
        for fn in os.listdir(ICONS_DIR):
            with open(os.path.join(ICONS_DIR, fn), "rb") as fh:
                backup_icons[fn] = fh.read()

    stripes = []
    dummies = []
    tb = None
    g_hwnd = 0
    try:
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        for f in (CFG_FILE, PINS_FILE, HIDDEN_FILE):
            if os.path.exists(f):
                os.remove(f)
        if os.path.isdir(ICONS_DIR):
            for fn in os.listdir(ICONS_DIR):
                os.remove(os.path.join(ICONS_DIR, fn))
        subprocess.run(["taskkill", "/F", "/FI", "IMAGENAME eq a04_*.exe"], capture_output=True)

        rcw = wintypes.RECT()
        u.SystemParametersInfoW(0x0030, 0, ctypes.byref(rcw), 0)
        sw = (u.GetDpiForSystem() or 96) / 96.0
        dock_top = int(rcw.bottom - 104 * sw - 16 * sw)
        dock_bot = int(rcw.bottom - 16 * sw)
        bgw = 1400
        bgx = int((rcw.left + rcw.right - bgw) // 2)
        bgy = int(dock_top - 150)
        stripes = X.make_stripes(bgx, bgy, bgw, int(dock_bot + 50 - bgy))

        # One group with two windows (same exe launched twice), plus one solo app.
        dummies.append(subprocess.Popen([dup_exe, "A04DupA", "13", str(rcw.left + 120), str(rcw.top + 80)]))
        dummies.append(subprocess.Popen([dup_exe, "A04DupB", "14", str(rcw.left + 540), str(rcw.top + 80)]))
        dummies.append(subprocess.Popen([one_exe, "A04Solo", "15", str(rcw.left + 960), str(rcw.top + 80)]))
        h_dup_a = find_dummy("A04DupA")
        h_dup_b = find_dummy("A04DupB")
        h_solo = find_dummy("A04Solo")
        check("three dummy windows are visible", all([h_dup_a, h_dup_b, h_solo]), (h_dup_a, h_dup_b, h_solo))

        tb, g_hwnd = V.start_tidebar(ROOT, ["--accent=indigo"])
        ok, dims = wait_size(g_hwnd, WIN_W, WIN_H, timeout=4.0)
        time.sleep(1.2)
        ok, dims = wait_size(g_hwnd, WIN_W, WIN_H, timeout=1.5)
        check("two groups: bar is 2 slots wide (503.3 x 116 DIP)",
              ok and abs(dims[0] - WIN_W) <= 2.5 and abs(dims[1] - WIN_H) <= 2.5, dims)
        V.park_mouse()
        time.sleep(0.4)

        # ---- 1. Badge on the 2-window group only ----
        def one_badge():
            c = slot_counts(g_hwnd)
            return max(c) >= 100 and min(c) <= 20

        wait_until(one_badge, 3.0)
        c0 = slot_counts(g_hwnd)
        multi_idx = 0 if c0[0] > c0[1] else 1
        solo_idx = 1 - multi_idx
        check("2-window group slot shows the indigo count badge", c0[multi_idx] >= 100, c0)
        check("1-window slot shows no badge", c0[solo_idx] <= 20, c0)
        grab_window(g_hwnd, "a04-badge-multi.png")

        # ---- 2. Closing one window of the pair removes the badge ----
        u.PostMessageW(h_dup_b, 0x0010, 0, 0)  # WM_CLOSE
        wait_until(lambda: not u.IsWindow(h_dup_b), 3.0)
        wait_until(lambda: max(slot_counts(g_hwnd)) <= 20, 4.0)

        def no_badge():
            c = slot_counts(g_hwnd)
            return max(c) <= 20

        wait_until(no_badge, 3.0)
        c1 = slot_counts(g_hwnd)
        check("closing one of the pair removes the badge", max(c1) <= 20, c1)
        w1, h1, _, _, _ = wdip(g_hwnd)
        check("bar keeps both slots after the pair drops to 1 window",
              abs(w1 - WIN_W) <= 2.5 and abs(h1 - WIN_H) <= 2.5, (w1, h1))

        # ---- 3. Launching a second instance restores the badge ----
        dummies.append(subprocess.Popen([dup_exe, "A04DupC", "13", str(rcw.left + 540), str(rcw.top + 80)]))
        h_dup_c = find_dummy("A04DupC")
        check("replacement second window opens", bool(h_dup_c), h_dup_c)
        wait_until(lambda: max(slot_counts(g_hwnd)) >= 100, 5.0)
        c2 = slot_counts(g_hwnd)
        check("badge returns when the group has two windows again", max(c2) >= 100, c2)
        check("only one slot carries the badge", min(c2) <= 20, c2)
        grab_window(g_hwnd, "a04-badge-restored.png")
    finally:
        for p in dummies:
            try:
                if p.poll() is None:
                    p.kill()
            except Exception:
                pass
        if tb is not None:
            try:
                tb.terminate()
            except Exception:
                pass
        for w in stripes:
            try:
                u.PostMessageW(w, 0x0010, 0, 0)
            except Exception:
                pass
        time.sleep(0.3)
        # Restore the user's Tidebar state.
        for f in (CFG_FILE, PINS_FILE, HIDDEN_FILE):
            if f in backup:
                with open(f, "wb") as fh:
                    fh.write(backup[f])
            elif os.path.exists(f):
                os.remove(f)
        if os.path.isdir(ICONS_DIR):
            for fn in os.listdir(ICONS_DIR):
                os.remove(os.path.join(ICONS_DIR, fn))
            for fn, data in backup_icons.items():
                with open(os.path.join(ICONS_DIR, fn), "wb") as fh:
                    fh.write(data)
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for _, ok, _ in results if ok)
    print("SUMMARY %d/%d passed" % (passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
