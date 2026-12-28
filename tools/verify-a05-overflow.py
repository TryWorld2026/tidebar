#!/usr/bin/env python3
"""Black-box regression suite for PRD A-05: the overflow island ("»" + count badge).

Drives the real dist/tidebar.exe against sixteen throwaway Win32 dummy apps (tools/dummy_window.cpp,
one distinct executable each so each is its own window group):
  1. With 16 groups the bar folds the last 2 slots behind the overflow island: window width matches
     the 14-slot layout plus the island (1199 DIP), height stays 116 DIP.
  2. Clicking the island opens the overflow popup (glass surface above/below the pill, height 188 DIP
     for a 2-cell row); the popup region visibly renders over the background (pixel diff).
  3. Clicking each popup cell activates a different folded window (two distinct foreground hwnds,
     both not the visible slot-0 window) and closes the popup.
  4. Right-clicking a popup cell shows the full app context menu; hiding that folded app keeps the
     process alive, writes hidden.txt, and re-flows the remaining folded app into the single cell.
  5. Clicking the remaining cell activates exactly the window that was the second folded entry.

The user's %APPDATA%\\Tidebar state is backed up before the run and restored afterwards; screenshots
are written under docs/verify/m1/. Exit code 0 iff every check passes.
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
u.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
u.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
u.FindWindowW.restype = wintypes.HWND
u.IsWindow.argtypes = [wintypes.HWND]
u.IsWindow.restype = wintypes.BOOL
u.GetDpiForWindow.argtypes = [wintypes.HWND]
u.GetDpiForWindow.restype = ctypes.c_uint
u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
u.GetWindowRect.restype = wintypes.BOOL
u.GetForegroundWindow.restype = wintypes.HWND

# ---- layout.blood / ov_frame geometry mirrored for 16 groups, default tier, bottom position ----
N_APP = 16
N_VIS = 14
OV_COUNT = 2
PAD_X, PAD_Y, PILL_H = 40.0, 30.0, 56.0
APPS_W = 99.0 + 52.0 * N_VIS          # 827
BAR_W = APPS_W + 16.0 + 56.0 + 16.0 + 132.0 + 16.0 + 56.0 + 16.0 + 156.0   # 1291 (incl. E-01 sys capsule)
WIN_W = BAR_W + PAD_X * 2.0           # 1199
CLOSED_H = PILL_H + PAD_Y * 2.0       # 116
OV_EXTRA = 40.0 + 10.0 * 2.0 + 12.0   # 1-row popup (60) + 12 gap = 72
OPEN_H = CLOSED_H + OV_EXTRA          # 188
ISLAND_CX = PAD_X + APPS_W + 16.0 + 28.0   # 911
ISLAND_CY_CLOSED = PAD_Y + 28.0            # 58
ISLAND_CY_OPEN = PAD_Y + OV_EXTRA + 28.0   # 130
# 2-cell popup: grid w = 156*2+6 = 318, popup w = 338; grid x = clamp(911-159, 50, 1199-40-10-318)
GRID_X2 = 752.0
CELL0_CX2, CELL1_CX2, CELL_CY2 = GRID_X2 + 78.0, GRID_X2 + 162.0 + 78.0, 40.0 + 20.0  # 830, 992, 60
# 1-cell popup after one folded app is hidden: grid x = 911-78 = 833
CELL0_CX1, CELL_CY1 = 833.0 + 78.0, 40.0 + 20.0  # 911, 60
POPUP_BOX2 = (GRID_X2 - 10.0, 30.0, 338.0, 60.0)  # window-local popup rect while open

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


def click_at_dip(hwnd, dx, dy, park=True):
    l, t, _, _ = wrect(hwnd)
    s = scale_of(hwnd)
    x = int(round(l + dx * s))
    y = int(round(t + dy * s))
    X.mmove(x, y)
    time.sleep(0.12)
    u.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.04)
    u.mouse_event(0x0004, 0, 0, 0, 0)
    if park:
        X.V.park_mouse()


def wait_until(fn, timeout=3.0, step=0.08):
    t0 = time.time()
    while time.time() - t0 < timeout:
        X.pump()
        if fn():
            return True
        time.sleep(step)
    return fn()


def wait_size(hwnd, w_exp, h_exp, timeout=3.0, tol=2.5):
    def ok():
        w, h, _, _, _ = wdip(hwnd)
        return abs(w - w_exp) <= tol and abs(h - h_exp) <= tol

    if not wait_until(ok, timeout):
        return False, wdip(hwnd)[:2]
    return True, wdip(hwnd)[:2]


def grab_window(hwnd, fname, pad=24):
    l, t, r, b = wrect(hwnd)
    box = (l - pad, t - pad, r + pad, b + pad)
    ImageGrab.grab(bbox=box, all_screens=True).save(os.path.join(OUT_DIR, fname))


def grab_box(box):
    return ImageGrab.grab(bbox=box, all_screens=True).convert("RGB")


def diff_count(a, b, thr=24):
    pa, pb = a.load(), b.load()
    w, h = min(a.size[0], b.size[0]), min(a.size[1], b.size[1])
    n = 0
    for y in range(h):
        for x in range(w):
            r0, g0, b0 = pa[x, y]
            r1, g1, b1 = pb[x, y]
            if abs(r1 - r0) + abs(g1 - g0) + abs(b1 - b0) > thr:
                n += 1
    return n


def read_lines(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return [ln.strip() for ln in fh if ln.strip()]
    except FileNotFoundError:
        return None


def main():
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    cc = shutil.which("clang++") or shutil.which("g++")
    if not cc:
        print("FAIL: no clang++/g++ to build dummy apps")
        return 1

    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="tidebar-a05-")
    base_exe = os.path.join(tmp, "a05_base.exe")
    src = os.path.join(ROOT, "tools", "dummy_window.cpp")
    r = subprocess.run([cc, "-O2", "-mwindows", src, "-o", base_exe], capture_output=True, text=True)
    if r.returncode != 0:
        print("FAIL: dummy compile failed:", r.stderr)
        shutil.rmtree(tmp, ignore_errors=True)
        return 1
    names = [f"A05App{i:02d}" for i in range(N_APP)]
    exes = []
    for i in range(N_APP):
        e = os.path.join(tmp, f"a05_ov{i:02d}.exe")
        shutil.copyfile(base_exe, e)
        exes.append(e)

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
        subprocess.run(["taskkill", "/F", "/FI", "IMAGENAME eq a05_ov*.exe"], capture_output=True)

        rcw = wintypes.RECT()
        u.SystemParametersInfoW(0x0030, 0, ctypes.byref(rcw), 0)
        sw = (u.GetDpiForSystem() or 96) / 96.0
        dock_top = int(rcw.bottom - 104 * sw - 16 * sw)
        dock_bot = int(rcw.bottom - 16 * sw)
        bgw = 1400
        bgx = int((rcw.left + rcw.right - bgw) // 2)
        bgy = int(dock_top - 150)
        stripes = X.make_stripes(bgx, bgy, bgw, int(dock_bot + 50 - bgy))

        for i in range(N_APP):
            col, row = i % 5, i // 5
            dx = rcw.left + 40 + col * 340
            dy = rcw.top + 30 + row * 190
            dummies.append(subprocess.Popen([exes[i], names[i], str(3 + i), str(dx), str(dy)]))
        for _ in range(40):
            X.pump()
            time.sleep(0.04)
        hwnds = []
        for nm in names:
            found = None
            t0 = time.time()
            while time.time() - t0 < 4.0 and not found:
                h = u.FindWindowW("DockProbeWindowClass", nm)
                if h and u.IsWindow(h):
                    found = h
                else:
                    time.sleep(0.06)
            hwnds.append(found)
        hwnd_set = {h for h in hwnds if h}
        check("all 16 dummy windows are visible", len(hwnd_set) == N_APP, len(hwnd_set))

        tb, g_hwnd = V.start_tidebar(ROOT, ["--reset"])
        ok, dims = wait_size(g_hwnd, WIN_W, CLOSED_H, timeout=4.0)
        time.sleep(0.8)
        ok, dims = wait_size(g_hwnd, WIN_W, CLOSED_H, timeout=1.5)
        check("16 groups: bar keeps 14 visible slots + overflow island (width 1199 DIP)",
              ok and abs(dims[0] - WIN_W) <= 2.5, dims)
        check("closed overflow bar height is 116 DIP", abs(dims[1] - CLOSED_H) <= 2.5, dims[1])
        X.V.park_mouse()
        time.sleep(0.3)
        grab_window(g_hwnd, "a05-overflow-closed.png")

        # Focus visible slot 0 (group 0), which is never one of the folded groups (14, 15).
        # Foreground hand-off to the target app can be refused transiently while the desktop is
        # busy, so retry the real click a couple of times before judging the slot dead.
        def slot0_fg(pred, tries=3):
            fg = 0
            for _ in range(tries):
                V.click_dock(g_hwnd, V.slot_cx(0), 58.0)
                if wait_until(lambda: pred(u.GetForegroundWindow()), 1.2):
                    return u.GetForegroundWindow()
                fg = u.GetForegroundWindow()
            return fg
        f0 = slot0_fg(lambda f: f in hwnd_set)
        check("visible slot 0 activates a dummy window", f0 in hwnd_set, f0)

        # Popup cell clicks: activating a folded window closes the popup, but foreground hand-off
        # can be refused transiently while another app is active, so reopen + retry a few times.
        def popup_open():
            okd, _dd = wait_size(g_hwnd, WIN_W, OPEN_H, 0.15)
            if okd:
                time.sleep(0.3)
                return True
            click_at_dip(g_hwnd, ISLAND_CX, ISLAND_CY_CLOSED)
            okd, _dd = wait_size(g_hwnd, WIN_W, OPEN_H, 2.5)
            if okd:
                time.sleep(0.35)
            return okd

        def cell_fg(cx, cy, pred, tries=3):
            fg = 0
            for _ in range(tries):
                if not popup_open():
                    break
                click_at_dip(g_hwnd, cx, cy)
                if wait_until(lambda: pred(u.GetForegroundWindow()), 1.8):
                    X.pump()
                    return u.GetForegroundWindow()
                fg = u.GetForegroundWindow()
                wait_size(g_hwnd, WIN_W, CLOSED_H, 1.2)
            return fg

        # Predict the screen box the popup will occupy when the window grows upward by OV_EXTRA.
        l, t, rr, b = wrect(g_hwnd)
        s = scale_of(g_hwnd)
        open_top_pred = t - int(round(OV_EXTRA * s))
        px0 = l + int(round(POPUP_BOX2[0] * s))
        py0 = open_top_pred + int(round(POPUP_BOX2[1] * s))
        popup_box = (px0, py0, px0 + int(round(POPUP_BOX2[2] * s)), py0 + int(round(POPUP_BOX2[3] * s)))
        before_img = grab_box(popup_box)

        # ---- 1. Clicking the island opens the 2-cell popup ----
        click_at_dip(g_hwnd, ISLAND_CX, ISLAND_CY_CLOSED)
        ok, dims = wait_size(g_hwnd, WIN_W, OPEN_H, timeout=2.5)
        check("clicking the overflow island opens the popup (height 188 DIP)", ok, dims)
        check("popup keeps the bar width (1199 DIP)", abs(dims[0] - WIN_W) <= 2.5, dims[0])
        time.sleep(0.4)
        grab_window(g_hwnd, "a05-overflow-popup.png")
        after_img = grab_box(popup_box)
        # The popup is rendered glass over the stripes; require a substantial visual change.
        d = diff_count(before_img, after_img)
        check("overflow popup renders visibly over the background", d > 300, f"changed_px={d}")

        # ---- 2. Each popup cell activates a distinct folded window ----
        fg_cell0 = cell_fg(CELL0_CX2, CELL_CY2, lambda f: f in hwnd_set and f != f0)
        ok, dims = wait_size(g_hwnd, WIN_W, CLOSED_H, 2.5)
        check("popup cell 0 activates a folded dummy window", fg_cell0 in hwnd_set and fg_cell0 != f0, fg_cell0)
        check("popup closes after activating folded cell 0", ok, dims)

        click_at_dip(g_hwnd, ISLAND_CX, ISLAND_CY_CLOSED)
        ok, dims = wait_size(g_hwnd, WIN_W, OPEN_H, 2.5)
        check("reopening the overflow popup works", ok, dims)
        fg_cell1 = cell_fg(CELL1_CX2, CELL_CY2, lambda f: f in hwnd_set and f not in (f0, fg_cell0))
        ok, dims = wait_size(g_hwnd, WIN_W, CLOSED_H, 2.5)
        check("popup cell 1 activates the other folded dummy window",
              fg_cell1 in hwnd_set and fg_cell1 not in (f0, fg_cell0), fg_cell1)
        check("popup closes after activating folded cell 1", ok, dims)

        # ---- 3. Right-click on a folded cell shows the full app context menu ----
        click_at_dip(g_hwnd, ISLAND_CX, ISLAND_CY_CLOSED)
        ok, dims = wait_size(g_hwnd, WIN_W, OPEN_H, 2.5)
        check("popup reopens for the context menu", ok, dims)
        ms = X.open_menu_pt(g_hwnd, CELL0_CX2, CELL_CY2)
        labels = X.menu_labels(ms)
        check("folded app menu opens from the popup cell", bool(ms), labels[:4])
        check("folded app menu has 在 Bar 上隐藏此应用", any("隐藏此应用" in x for x in labels), labels)
        check("folded app menu has 属性", any("属性" in x for x in labels), labels)
        check("folded app menu has 结束任务…", any("结束任务" in x for x in labels), labels)
        picked, label = X.menu_pick(ms, ["隐藏此应用"])
        check("pick 在 Bar 上隐藏此应用 on folded app", picked, label)
        time.sleep(0.9)
        X.pump()
        ok, dims = wait_size(g_hwnd, WIN_W, CLOSED_H, 2.5)
        check("hiding one folded app collapses the popup (height 116 DIP)", ok, dims)
        check("bar width stays 1199 DIP with one folded app left", abs(dims[0] - WIN_W) <= 2.5, dims[0])
        hid = read_lines(HIDDEN_FILE)
        check("hidden.txt records the hidden folded app", hid is not None and len(hid) == 1, hid)
        alive = sum(1 for p in dummies if p.poll() is None)
        check("hidden folded app process stays alive (all 16 dummies running)", alive == N_APP, alive)

        # ---- 4. Remaining folded app reflows into the single cell and still activates ----
        fg_slot0 = slot0_fg(lambda f: f in hwnd_set and f != fg_cell1)
        check("visible slot 0 refocused before the last check",
              fg_slot0 in hwnd_set and fg_slot0 != fg_cell1, fg_slot0)
        click_at_dip(g_hwnd, ISLAND_CX, ISLAND_CY_CLOSED)
        ok, dims = wait_size(g_hwnd, WIN_W, OPEN_H, 2.5)
        check("single-app overflow popup opens (height 188 DIP)", ok, dims)
        time.sleep(0.4)
        grab_window(g_hwnd, "a05-overflow-single.png")
        got = False
        for _ in range(3):
            if not popup_open():
                break
            click_at_dip(g_hwnd, CELL0_CX1, CELL_CY1)
            if wait_until(lambda: u.GetForegroundWindow() == fg_cell1, 1.8):
                got = True
                break
            wait_size(g_hwnd, WIN_W, CLOSED_H, 1.2)
        check("remaining folded cell activates the window that was folded second", got, u.GetForegroundWindow())
        ok, dims = wait_size(g_hwnd, WIN_W, CLOSED_H, 2.5)
        check("popup closes after activating the last folded app", ok, dims)

    except Exception as exc:
        import traceback
        traceback.print_exc()
        check("verify_a05_exception", False, repr(exc))
    finally:
        X.close_menu()
        if tb is not None and tb.poll() is None:
            try:
                V.close_tidebar(tb, u.FindWindowW("TidebarGlassWnd", "Tidebar"))
            except Exception:
                tb.kill()
        for p in dummies:
            if p.poll() is None:
                try:
                    p.terminate()
                    p.wait(timeout=2)
                except Exception:
                    p.kill()
        subprocess.run(["taskkill", "/F", "/FI", "IMAGENAME eq a05_ov*.exe"], capture_output=True)
        for hw, br in stripes:
            if u.IsWindow(hw):
                u.DestroyWindow(hw)
            try:
                ctypes.windll.gdi32.DeleteObject(br)
            except Exception:
                pass
        shutil.rmtree(tmp, ignore_errors=True)
        # Restore the user's Tidebar state.
        if os.path.isdir(CFG_DIR):
            for fn in os.listdir(CFG_DIR):
                fp = os.path.join(CFG_DIR, fn)
                if fn not in ("settings.json", "pins.txt", "hidden.txt") and not fn.startswith("icons"):
                    continue
                if os.path.isfile(fp):
                    os.remove(fp)
        for f, data in backup.items():
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "wb") as fh:
                fh.write(data)
        if os.path.isdir(ICONS_DIR):
            for fn in os.listdir(ICONS_DIR):
                os.remove(os.path.join(ICONS_DIR, fn))
        for fn, data in backup_icons.items():
            os.makedirs(ICONS_DIR, exist_ok=True)
            with open(os.path.join(ICONS_DIR, fn), "wb") as fh:
                fh.write(data)

    passed = sum(1 for _, ok, _ in results if ok)
    failed = len(results) - passed
    for name, ok, detail in results:
        if not ok:
            print(f"FAILED {name}: {detail}")
    print(f"SUMMARY {passed}/{len(results)} passed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
