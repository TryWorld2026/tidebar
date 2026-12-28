#!/usr/bin/env python3
"""Black-box regression suite for PRD A-01 (live glass strength / opacity presets).

Drives the real dist/tidebar.exe against a Win32 dummy app and a bright striped backdrop so the
island tint opacity change is visible in screen captures. Verifies:

  1. Dock menu -> 玻璃强度 submenu lists the five presets; 标准 64% is checked on a clean start.
  2. Clicking 浓墨 92% writes strength=92, moves the menu checkmark, and visibly deepens the glass.
  3. Clicking 轻薄 35% writes strength=35, moves the checkmark, and visibly lightens the glass.
  4. Restart without --reset keeps strength=35 and the 轻薄 checkmark.
  5. settings.json hot-reload (strength=80) updates the checkmark and the rendered glass live.
  6. CLI --strength=mid overrides the displayed preset (标准 64% checked) without touching the file.

User %APPDATA%\\Tidebar state is backed up before the run and restored afterwards; final capture
goes to docs/verify/m1/a01-strength.png. Exit code 0 iff every check passes.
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

_spec = importlib.util.spec_from_file_location("verify_accent_mod", os.path.join(ROOT, "tools", "verify-accent.py"))
A = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(A)
X = A.X

u = ctypes.windll.user32
u.SetProcessDPIAware()

# ---- layout.blood mirrored: 1 group / 1 slot, default tier, bottom position ----
WIN_W = 623.33
WIN_H = 116.0
SUB = "玻璃强度"
NEEDLE = "轻薄"

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


def strength_submenu():
    """Open dock menu -> 玻璃强度; returns items [(label, checked, grayed)]."""
    ms = A.open_dock_menu()
    if not ms:
        return []
    sm, labs = A.hover_submenu(ms, SUB, NEEDLE)
    if sm is None:
        A.dock_menu_idle()
        return []
    hm = A.hmenu_of(sm[0])
    items = []
    for i in range(u.GetMenuItemCount(hm)):
        lab = labs[i] if i < len(labs) else ""
        st = u.GetMenuState(hm, i, 0x400)
        items.append((lab, bool(st & 0x8), bool(st & 0x1)))
    A.dock_menu_idle()
    return items


def checked_labels(items):
    return [lab for lab, chk, _g in items if chk]


def pick_strength(needle, wait=0.9):
    """Open dock menu -> 玻璃强度 -> click the item containing needle."""
    X.V.park_mouse()
    time.sleep(0.2)
    ms = A.open_dock_menu()
    if not ms:
        return False, []
    sm, labs = A.hover_submenu(ms, SUB, NEEDLE)
    if sm is None:
        A.dock_menu_idle()
        return False, []
    hm = A.hmenu_of(sm[0])
    pos = None
    for i, lab in enumerate(labs):
        if needle in lab and pos is None:
            pos = i
    if pos is None:
        A.dock_menu_idle()
        return False, labs
    ir = wintypes.RECT()
    u.GetMenuItemRect(sm[0], hm, pos, ctypes.byref(ir))
    px, py = (ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2
    X.mmove(px, py)
    time.sleep(0.35)
    u.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.04)
    u.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(wait)
    X.pump()
    return True, labs


def nudge_stripes(stripes):
    """Re-raise the striped backdrop (top of the normal z-order, under the topmost dock) and
    nudge it 3 px and back so DWM recomposites the Acrylic blur over it (a foreground window
    that rose above the stripes, or a stale blurred frame, would otherwise skew the sample)."""
    for off in (3, -3):
        for hw, _br in stripes:
            if u.IsWindow(hw):
                rc = wintypes.RECT()
                u.GetWindowRect(hw, ctypes.byref(rc))
                u.SetWindowPos(hw, 0, rc.left + off, rc.top, 0, 0, 0x0001 | 0x0010)
        time.sleep(0.22)
    time.sleep(0.45)


def glass_mean(g_hwnd):
    """Mean RGB of a clean glass background patch inside the apps island (DIP 46..58 x 44..72)."""
    l, t, _r, _b = A.wrect(g_hwnd)
    s = A.scale_of(g_hwnd)
    box = (
        l + int(round(46.0 * s)),
        t + int(round(44.0 * s)),
        l + int(round(58.0 * s)),
        t + int(round(72.0 * s)),
    )
    img = ImageGrab.grab(bbox=box, all_screens=True).convert("RGB")
    raw = img.tobytes()
    n = len(raw) // 3
    rs = sum(raw[0::3]) / n
    gs = sum(raw[1::3]) / n
    bs = sum(raw[2::3]) / n
    return (round(rs, 2), round(gs, 2), round(bs, 2))


def mdiff(a, b):
    return round((abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])) / 3.0, 2)


def sample_differs(g_hwnd, base, min_diff=1.5, timeout=3.0):
    last = [None]

    def ok():
        last[0] = glass_mean(g_hwnd)
        return mdiff(last[0], base) >= min_diff

    A.wait_until(ok, timeout, step=0.15)
    return mdiff(last[0], base), last[0]


def wait_checked(g_hwnd, needle, timeout=3.0):
    got = []

    def ok():
        items = strength_submenu()
        got.clear()
        got.append((items, checked_labels(items)))
        return any(needle in lab for lab in got[0][1])

    A.wait_until(ok, timeout, step=0.25)
    return got[0] if got else ([], [])


def find_dummy(title, timeout=4.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        h = u.FindWindowW("DockProbeWindowClass", title)
        if h and u.IsWindow(h):
            return h
        time.sleep(0.06)
    return 0


def main():
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    cc = shutil.which("clang++") or shutil.which("g++")
    if not cc:
        print("FAIL: no clang++/g++ to build dummy apps")
        return 1

    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="tidebar-strength-")
    base_exe = os.path.join(tmp, "str_base.exe")
    src = os.path.join(ROOT, "tools", "dummy_window.cpp")
    r = subprocess.run([cc, "-O2", "-mwindows", src, "-o", base_exe], capture_output=True, text=True)
    if r.returncode != 0:
        print("FAIL: dummy compile failed:", r.stderr)
        shutil.rmtree(tmp, ignore_errors=True)
        return 1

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
        subprocess.run(["taskkill", "/F", "/FI", "IMAGENAME eq str_*.exe"], capture_output=True)

        rcw = wintypes.RECT()
        u.SystemParametersInfoW(0x0030, 0, ctypes.byref(rcw), 0)
        sw = (u.GetDpiForSystem() or 96) / 96.0
        dock_top = int(rcw.bottom - 104 * sw - 16 * sw)
        dock_bot = int(rcw.bottom - 16 * sw)
        bgw = 1400
        bgx = int((rcw.left + rcw.right - bgw) // 2)
        bgy = int(dock_top - 150)
        stripe_h = int(dock_bot + 50 - bgy)
        stripes = X.make_stripes(bgx, bgy, bgw, stripe_h)

        dummies.append(subprocess.Popen([base_exe, "StrA", "13", str(rcw.left + 120), str(rcw.top + 80)]))
        h_a = find_dummy("StrA")
        check("dummy window is visible", bool(h_a), h_a)

        tb, g_hwnd = A.start_tidebar([])
        A.g_hwnd = g_hwnd
        ok, dims = A.wait_size(g_hwnd, WIN_W, WIN_H, timeout=4.0)
        A.wait_until(lambda: abs(dims[0] - WIN_W) <= 2.5, 2.0)
        check("one group: bar is 1 slot wide (451.3 x 116 DIP)", ok, dims)
        A.X.V.park_mouse()
        time.sleep(0.5)
        nudge_stripes(stripes)
        base = glass_mean(g_hwnd)
        A.grab_window(g_hwnd, "a01-strength-default.png")

        # ---- 1. Clean start: submenu shape + default check ----
        items = strength_submenu()
        labs = [lab for lab, _c, _g in items]
        check("dock menu has a 玻璃强度 submenu with five presets", len(labs) == 5, labs)
        for want in ("轻薄 35%", "清透 48%", "标准 64%", "醇厚 80%", "浓墨 92%"):
            check("玻璃强度 lists " + want, any(want in lab for lab in labs), labs)
        ck = checked_labels(items)
        check("default clean start checks 标准 64% only", len(ck) == 1 and "标准 64%" in ck[0], items)

        # ---- 2. Deepest preset: 浓墨 92% ----
        okp, _labs = pick_strength("浓墨")
        check("click 浓墨 92%", okp)
        check("浓墨 writes strength=92 to settings.json", A.read_cfg_retry("strength", 92) == 92, A.read_cfg().get("strength"))
        items, ck = wait_checked(g_hwnd, "浓墨")
        check("浓墨 checkmark moves to 浓墨 92%", ck == ["浓墨 92%"], (ck, [l for l, _c, _g in items]))
        d92, m92 = sample_differs(g_hwnd, base, 1.5)
        check("92% visibly darkens the glass vs 64%", d92 >= 1.5, (base, m92, d92))
        A.grab_window(g_hwnd, "a01-strength.png")

        # ---- 3. Lightest preset: 轻薄 35% ----
        okp, _labs = pick_strength("轻薄")
        check("click 轻薄 35%", okp)
        check("轻薄 writes strength=35 to settings.json", A.read_cfg_retry("strength", 35) == 35, A.read_cfg().get("strength"))
        items, ck = wait_checked(g_hwnd, "轻薄")
        check("轻薄 checkmark moves to 轻薄 35%", ck == ["轻薄 35%"], (ck, [l for l, _c, _g in items]))
        # Compare against the 92% capture: the 35% glass must visibly differ from the 92% glass.
        nudge_stripes(stripes)
        m35 = None

        def sample35():
            nonlocal m35
            m35 = glass_mean(g_hwnd)
            return mdiff(m35, m92) >= 3.0

        A.wait_until(sample35, 3.0, step=0.15)
        d3592 = mdiff(m35, m92) if m35 else 0.0
        d3564 = mdiff(m35, base) if m35 else 0.0
        check("35% visibly lightens the glass vs 92%", d3592 >= 3.0, (m35, m92, d3592))
        check("35% differs from the 64% baseline too", d3564 >= 0.5, (m35, base, d3564))
        A.grab_window(g_hwnd, "a01-strength-light.png")
        A.X.V.park_mouse()

        # ---- 4. Restart persistence (no --reset) ----
        A.stop_tb(tb)
        tb = None
        tb, g_hwnd = A.start_tidebar([])
        A.g_hwnd = g_hwnd
        ok, dims = A.wait_size(g_hwnd, WIN_W, WIN_H, timeout=4.0)
        time.sleep(0.7)
        A.X.V.park_mouse()
        time.sleep(0.3)
        check("restart keeps strength=35 in settings.json", A.read_cfg().get("strength") == 35, A.read_cfg().get("strength"))
        items, ck = wait_checked(g_hwnd, "轻薄")
        check("restart keeps 轻薄 35% checked", ck == ["轻薄 35%"], (ck, [l for l, _c, _g in items]))
        nudge_stripes(stripes)
        mr = glass_mean(g_hwnd)
        check("restart renders the light glass again", mdiff(mr, m35) <= 2.0 and mdiff(mr, m92) >= 3.0, (mr, m35, m92))

        # ---- 5. Hot reload: strength=80 -> 醇厚 80% ----
        A.write_cfg_patch(strength=80)
        items, ck = wait_checked(g_hwnd, "醇厚", timeout=4.0)
        check("hot reload strength=80 checks 醇厚 80%", ck == ["醇厚 80%"], (ck, [l for l, _c, _g in items]))
        nudge_stripes(stripes)
        d80, m80 = sample_differs(g_hwnd, m35, 2.0, timeout=4.0)
        check("hot reload visibly deepens the glass vs 35%", d80 >= 2.0, (m35, m80, d80))

        # ---- 6. CLI override --strength=mid shows 标准 64% but keeps saved file ----
        A.stop_tb(tb)
        tb = None
        tb, g_hwnd = A.start_tidebar(["--strength=mid"])
        A.g_hwnd = g_hwnd
        ok, dims = A.wait_size(g_hwnd, WIN_W, WIN_H, timeout=4.0)
        time.sleep(0.6)
        A.X.V.park_mouse()
        time.sleep(0.3)
        items, ck = wait_checked(g_hwnd, "标准")
        check("CLI --strength=mid checks 标准 64%", ck == ["标准 64%"], (ck, [l for l, _c, _g in items]))
        check("CLI override leaves settings.json strength=80 untouched", A.read_cfg().get("strength") == 80, A.read_cfg().get("strength"))
        nudge_stripes(stripes)
        mm = glass_mean(g_hwnd)
        check("CLI --strength=mid renders the 64% glass (not the saved 80%)",
              mdiff(mm, base) <= 2.0 and mdiff(mm, base) < mdiff(mm, m80), (mm, base, m80))

        A.stop_tb(tb)
        tb = None
    finally:
        if tb is not None:
            A.stop_tb(tb)
        for p in dummies:
            try:
                p.terminate()
            except Exception:
                pass
        for hw, br in stripes:
            if u.IsWindow(hw):
                u.DestroyWindow(hw)
            if br:
                ctypes.windll.gdi32.DeleteObject(br)
        subprocess.run(["taskkill", "/F", "/FI", "IMAGENAME eq str_*.exe"], capture_output=True)
        time.sleep(0.3)
        # Restore user state.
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
        pycache = os.path.join(ROOT, "tools", "__pycache__")
        shutil.rmtree(pycache, ignore_errors=True)

    passed = sum(1 for _n, ok, _d in results if ok)
    print("SUMMARY %d/%d passed" % (passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
