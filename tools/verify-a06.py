#!/usr/bin/env python3
"""Black-box regression suite for PRD A-06: preview quick-arrange toolbar and drag-out of windows.

Drives the real dist/tidebar.exe against five throwaway Win32 dummy windows of one executable
(tools/dummy_window.cpp -> a06_app.exe, titles A06W1..A06W5, one five-window group on the bar):
  1. Hovering the slot for 320 ms opens the multi-window preview (4 cards + overflow, window grows
     to the 536x442 DIP preview frame).
  2. The card title row carries four arrange buttons left of the close button. Clicking them on
     card 0 lays the five windows out on the work area:
       cascade  -> 75% work area, 28 px stepped, clamped inside the work area
       side     -> five equal full-height columns left to right
       grid     -> 3 columns x 2 rows (ceil(sqrt(5)))
       quadrant -> 2 columns x 3 rows filled TL, TR, BL, BR, ...
     Every click keeps the preview open and all five windows alive.
  3. Pressing a preview card and moving the pointer > 8 DIP pulls that window: it follows the
     cursor and stays where it is dropped (SWP_NOACTIVATE, no accidental activation).
  4. Pressing Esc mid-drag restores the pulled window to the rectangle it had before the drag.

The user's %APPDATA%\\Tidebar state is backed up before the run and restored afterwards; screenshots
are written under docs/verify/m1/. Exit code 0 iff every check passes.
"""

import ctypes
import importlib.util
import math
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

_spec = importlib.util.spec_from_file_location("verify_taskbar_mod", os.path.join(ROOT, "tools", "verify-taskbar.py"))
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)
group_n_from_width = V.group_n_from_width

u = ctypes.windll.user32
k32 = ctypes.windll.kernel32
u.SetProcessDPIAware()
u.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

# ---- layout.blood defaults mirrored for the preview frame (tier 1, one visible slot) ----
WIN_PAD_X = 40.0
WIN_PAD_Y = 30.0
PILL_H = 56.0
BAR_W = 543.0           # apps 151 + gap 16 + clock 132 + gap 16 + desk 56 + gap 16 + sys 156
SLOT_RX = 75.5          # apps_pad 49.5 + pitch/2 26
PREV_MAX = 4
CARD_W, CARD_PAD, THUMB_W, THUMB_H, TITLE_H, CARD_H, CARD_GAP = 224.0, 8.0, 208.0, 117.0, 24.0, 153.0, 8.0
GRID_W = CARD_W * 2 + CARD_GAP      # 456
GRID_H = CARD_H * 2 + CARD_GAP      # 314
PREV_GAP = 12.0
EXTRA_H = GRID_H + PREV_GAP         # 326
WIN_W = BAR_W + WIN_PAD_X * 2       # 623 (bar wider than the 456 DIP card grid)
WIN_H = EXTRA_H + PILL_H + WIN_PAD_Y * 2  # 442
GRID_Y = WIN_PAD_Y                  # pos 0 (bottom): cards above the pill
GRID_X = 40.0                       # clamp(ox + slot_rx - GRID_W/2, padx, win_w - padx - grid_w)
CARD0_X, CARD0_Y = GRID_X, GRID_Y


def card_rect(i):
    return CARD0_X + (CARD_W + CARD_GAP) * (i % 2), CARD0_Y + (CARD_H + CARD_GAP) * (i // 2), CARD_W, CARD_H


def close_cy(i):
    return card_rect(i)[1] + CARD_H - 4.0 - TITLE_H * 0.5


def tool_cx(i, k):
    cx = card_rect(i)[0] + CARD_W - 15.0
    return cx - 18.0 - (3 - k) * 18.0


results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


def pump():
    msg = wintypes.MSG()
    while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
        u.TranslateMessage(ctypes.byref(msg))
        u.DispatchMessageW(ctypes.byref(msg))


def mmove(x, y):
    u.SetCursorPos(int(round(x)), int(round(y)))


def wait_for(fn, timeout=4.0, step=0.08):
    t0 = time.time()
    while time.time() - t0 < timeout:
        pump()
        try:
            if fn():
                return True
        except Exception:
            pass
        time.sleep(step)
    return False


def wrect(hwnd):
    rc = wintypes.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(rc))
    return rc.left, rc.top, rc.right, rc.bottom


def scale_of(hwnd):
    dpi = u.GetDpiForWindow(hwnd)
    return (dpi if dpi else 96) / 96.0


def wdip(hwnd):
    l, t, r, b = wrect(hwnd)
    s = scale_of(hwnd)
    return (r - l) / s, (b - t) / s, l, t, s


def txt(h):
    b = ctypes.create_unicode_buffer(260)
    u.GetWindowTextW(h, b, 260)
    return b.value


def find_title(sub):
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _lp):
        if u.IsWindowVisible(h) and sub in txt(h):
            found.append(h)
        return True

    u.EnumWindows(cb, 0)
    return found


def work_area():
    rc = wintypes.RECT()
    u.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc), 0)
    return rc.left, rc.top, rc.right, rc.bottom


def click_win(g, dipx, dipy):
    l, t, _, _ = wrect(g)
    s = scale_of(g)
    mmove(l + dipx * s, t + dipy * s)
    time.sleep(0.12)
    u.mouse_event(2, 0, 0, 0, 0)
    time.sleep(0.05)
    u.mouse_event(4, 0, 0, 0, 0)


def shot(wa, fname):
    ImageGrab.grab(bbox=(wa[0], wa[1], wa[2], wa[3]), all_screens=True).save(os.path.join(OUT_DIR, fname))


def expected_cells(mode, n, wa):
    wl, wt, wr, wb = wa
    W, H = wr - wl, wb - wt
    cells = []
    for i in range(n):
        if mode == 0:
            cw, ch = (W * 3) // 4, (H * 3) // 4
            x = wl + (W - cw) // 2 + (i % 8) * 28
            y = wt + (H - ch) // 2 + (i % 8) * 28
            x = min(x, wr - cw)
            y = min(y, wb - ch)
            cells.append((x, y, cw, ch))
        elif mode == 1:
            colw = W // n
            x = wl + i * colw
            cells.append((x, wt, (wr - x) if i == n - 1 else colw, H))
        elif mode == 2:
            cols = 1
            while cols * cols < n:
                cols += 1
            rows = (n + cols - 1) // cols
            colw, rowh = W // cols, H // rows
            cx, cy = i % cols, i // cols
            x, y = wl + cx * colw, wt + cy * rowh
            cells.append((x, y, (wr - x) if cx == cols - 1 else colw, (wb - y) if cy == rows - 1 else rowh))
        else:
            rows = (n + 1) // 2
            colw, rowh = W // 2, H // rows
            cx, cy = i % 2, i // 2
            x, y = wl + cx * colw, wt + cy * rowh
            cells.append((x, y, (wr - x) if cx == 1 else colw, (wb - y) if cy == rows - 1 else rowh))
    return cells


def match_cells(rects, cells, tol_each=16):
    """Order-insensitive match: every expected cell pairs with a distinct actual window rect."""
    used = set()
    worst = 0
    for ex, ey, ew, eh in cells:
        best_j, best_e = None, None
        for j, (l, t, r, b) in enumerate(rects):
            if j in used:
                continue
            e = max(abs(l - ex), abs(t - ey), abs((r - l) - ew), abs((b - t) - eh))
            if best_e is None or e < best_e:
                best_j, best_e = j, e
        if best_j is None or best_e > tol_each:
            return False, (ex, ey, ew, eh), best_e
        used.add(best_j)
        worst = max(worst, best_e)
    return True, len(used), worst


def open_preview(g):
    """Park the pointer so any preview closes, then dwell on slot 0 until the preview opens."""
    palette = (30, 30)
    mmove(*palette)
    time.sleep(0.55)
    pump()
    w0, h0, l, t, s = wdip(g)
    mmove(l + 115.5 * s, t + 58.0 * s)
    ok = wait_for(lambda: wdip(g)[1] > 300.0, 2.2, 0.05)
    time.sleep(0.2)
    pump()
    return ok


def main():
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    cc = shutil.which("clang++") or shutil.which("g++")
    if not cc:
        print("FAIL: no clang++/g++ to build dummy apps")
        return 1

    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="tidebar-a06-")
    exe_a = os.path.join(tmp, "a06_app.exe")
    src = os.path.join(ROOT, "tools", "dummy_window.cpp")
    r = subprocess.run([cc, "-O2", "-mwindows", src, "-o", exe_a], capture_output=True, text=True)
    if r.returncode != 0:
        print("FAIL: dummy compile failed:", r.stderr)
        shutil.rmtree(tmp, ignore_errors=True)
        return 1
    titles = [f"A06W{i + 1}" for i in range(5)]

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

    dummies = []
    tb = None
    try:
        for name in ("tidebar.exe", "a06_app.exe"):
            subprocess.run(["taskkill", "/F", "/IM", name], capture_output=True)
        for f in (CFG_FILE, PINS_FILE, HIDDEN_FILE):
            if os.path.exists(f):
                os.remove(f)
        if os.path.isdir(ICONS_DIR):
            for fn in os.listdir(ICONS_DIR):
                os.remove(os.path.join(ICONS_DIR, fn))

        wa = work_area()
        for i, title in enumerate(titles):
            px = wa[0] + 110 + (i % 3) * 420
            py = wa[1] + 70 + (i // 3) * 300
            dummies.append(subprocess.Popen([exe_a, title, str(13 + i), str(px), str(py)]))
        time.sleep(1.2)
        pump()
        hwnds = []
        for title in titles:
            hits = find_title(title)
            hwnds.append(hits[0] if hits else 0)
        check("five dummy windows launched", all(hwnds) and len(set(hwnds)) == 5, hwnds)

        tb, g_hwnd = V.start_tidebar(ROOT, ["--reset"])
        time.sleep(1.8)
        pump()
        w0, h0, _, _, s = wdip(g_hwnd)
        l0, t0, r0, b0 = wrect(g_hwnd)
        n_total = group_n_from_width(r0 - l0, s)
        check("one group holds the five dummy windows", n_total == 1, f"n_total={n_total}, barW={w0:.1f} DIP")
        check("bar rests at the single-slot width", abs(w0 - 623.0) < 2.0, round(w0, 2))

        # ---- 1. Hover preview for the 5-window group ----
        ok = open_preview(g_hwnd)
        pw, ph, pl, pt, ps = wdip(g_hwnd)
        check("hovering the slot opens the preview frame", ok and pw > 520.0 and ph > 420.0,
              f"w={pw:.1f} h={ph:.1f} (expected {WIN_W}x{WIN_H})")
        check("preview frame matches the 2x2 card grid size", abs(pw - WIN_W) < 3.0 and abs(ph - WIN_H) < 3.0,
              (round(pw, 1), round(ph, 1)))
        shot(wa, "a06-preview.png")

        n = 5
        mode_names = ["cascade", "side", "grid", "quadrant"]
        mode_files = ["a06-arrange-cascade.png", "a06-arrange-side.png", "a06-arrange-grid.png", "a06-arrange-quadrant.png"]
        sigs = []
        for mode in range(4):
            grid_x_expected = GRID_X
            # card 0 arrange toolbar button k = mode.
            click_win(g_hwnd, tool_cx(0, mode), close_cy(0))
            time.sleep(0.55)
            pump()
            rects = [wrect(h) for h in hwnds]
            sigs.append(tuple(sorted((r[0], r[1], r[2] - r[0], r[3] - r[1]) for r in rects)))
            cells = expected_cells(mode, n, wa)
            ok, matched, worst = match_cells(rects, cells)
            check(f"arrange {mode_names[mode]}: five windows fill the work area as expected", ok,
                  f"matched={matched} worst={worst} grid_x={grid_x_expected}")
            alive = all(u.IsWindow(h) for h in hwnds)
            pw2, ph2, _, _, _ = wdip(g_hwnd)
            check(f"arrange {mode_names[mode]}: preview stays open and windows survive", alive and pw2 > 520.0,
                  f"alive={alive} w={pw2:.1f}")
            shot(wa, mode_files[mode])
        distinct = len(set(sigs))
        check("each arrange button produced its own layout", distinct >= 3, f"distinct={distinct}")

        # ---- 2. Drag a preview card out: the window follows the pointer and drops in place ----
        check("preview still open before drag-out", open_preview(g_hwnd), round(wdip(g_hwnd)[0], 1))
        before = [wrect(h) for h in hwnds]
        pl, pt, _, _ = wrect(g_hwnd)
        sx, sy = pl + int(round((CARD0_X + 0 + (CARD_W + CARD_GAP) + CARD_PAD + THUMB_W * 0.5) * ps)), \
            pt + int(round((CARD0_Y + CARD_PAD + THUMB_H * 0.5) * ps))
        mmove(sx, sy)
        time.sleep(0.15)
        u.mouse_event(2, 0, 0, 0, 0)
        time.sleep(0.08)
        step1 = (int(round(22 * ps)), int(round(18 * ps)))
        mmove(sx + step1[0], sy + step1[1])
        time.sleep(0.18)
        pump()
        mid = [wrect(h) for h in hwnds]
        check("small pointer jitter does not start a drag-out", mid == before, (before, mid))
        step2 = (int(round(120 * ps)), int(round(92 * ps)))
        mmove(sx + step2[0], sy + step2[1])
        time.sleep(0.25)
        pump()
        during = [wrect(h) for h in hwnds]
        exp_dx = step2[0] - step1[0]
        exp_dy = step2[1] - step1[1]
        moved = [(i, during[i][0] - before[i][0], during[i][1] - before[i][1])
                 for i in range(5) if abs(during[i][0] - before[i][0]) > 2 or abs(during[i][1] - before[i][1]) > 2]
        check("dragging past the threshold moves exactly one window with the pointer",
              len(moved) == 1 and abs(moved[0][1] - exp_dx) <= 3 and abs(moved[0][2] - exp_dy) <= 3,
              (moved, exp_dx, exp_dy))
        u.mouse_event(4, 0, 0, 0, 0)
        time.sleep(0.45)
        pump()
        dropped = [wrect(h) for h in hwnds]
        keep = [dropped[i][0] - during[i][0] for i in range(5)] + [dropped[i][1] - during[i][1] for i in range(5)]
        check("dropping keeps the window at the dropped position", all(abs(v) <= 2 for v in keep),
              (dropped, during))
        moved_i = moved[0][0] if len(moved) == 1 else 0
        check("no window was accidentally closed or activated by the drag-out",
              all(u.IsWindow(h) for h in hwnds) and u.GetForegroundWindow() != hwnds[moved_i],
              u.GetForegroundWindow())
        shot(wa, "a06-dragout.png")

        # ---- 3. Esc during a second drag restores the window's rectangle ----
        check("preview reopens for the Esc drag", open_preview(g_hwnd), round(wdip(g_hwnd)[0], 1))
        base = [wrect(h) for h in hwnds]
        pl, pt, _, _ = wrect(g_hwnd)
        sx, sy = pl + int(round((CARD0_X + (CARD_W + CARD_GAP) + CARD_PAD + THUMB_W * 0.5) * ps)), \
            pt + int(round((CARD0_Y + CARD_PAD + THUMB_H * 0.5) * ps))
        mmove(sx, sy)
        time.sleep(0.15)
        u.mouse_event(2, 0, 0, 0, 0)
        time.sleep(0.08)
        mmove(sx + step1[0], sy + step1[1])
        time.sleep(0.18)
        mmove(sx + step2[0], sy + step2[1])
        time.sleep(0.25)
        pump()
        esc_mid = [wrect(h) for h in hwnds]
        moved2 = [i for i in range(5) if abs(esc_mid[i][0] - base[i][0]) > 2 or abs(esc_mid[i][1] - base[i][1]) > 2]
        check("second drag moves a window before Esc", len(moved2) == 1, moved2)
        u.keybd_event(0x1B, 0, 0, 0)
        time.sleep(0.18)
        u.keybd_event(0x1B, 0, 2, 0)
        time.sleep(0.35)
        u.mouse_event(4, 0, 0, 0, 0)
        time.sleep(0.2)
        pump()
        after = [wrect(h) for h in hwnds]
        delta = max(max(abs(after[i][j] - base[i][j]) for j in range(4)) for i in range(5))
        check("Esc restores the dragged window to its pre-drag rectangle", all(delta_i <= 3 for delta_i in [delta]),
              f"max_delta={delta}")
        shot(wa, "a06-escape-restore.png")
    except Exception as exc:
        check("verify_a06_exception", False, repr(exc))
    finally:
        try:
            u.mouse_event(4, 0, 0, 0, 0)
        except Exception:
            pass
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
        for name in ("tidebar.exe", "a06_app.exe"):
            subprocess.run(["taskkill", "/F", "/IM", name], capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)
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
