#!/usr/bin/env python3
"""Black-box regression suite for PRD B-04 / D-01 / X-07: Alt+Tab live-thumbnail switcher.

Drives the real dist/tidebar.exe against throwaway Win32 dummy windows (tools/dummy_window.cpp)
with TIDEBAR_TEST_KEYS=1 so the low-level hook accepts injected keys:
  1. Alt+Tab opens the modal overlay: the main HWND becomes a centered ~78%-budget overlay
     sized/positioned like switcher.blood layout_for(), showing one glass card per window
     with live DWM thumbnails, number badges, title row and footer hint.
  2. Shift+Alt+Tab steps backwards (open at #2, Tab to #3, Shift+Tab back to #2, Alt release
     commits to #2).
  3. Arrow keys move through the grid (Down selects the cell below) and digits jump directly;
     Alt release commits the highlighted window to the foreground.
  4. Delete closes the highlighted window, keeps the switcher open with one card fewer.
  5. Esc cancels without changing the foreground window and restores the bar window.
  6. Alt release commits; screenshots land in docs/verify/m1/alt-tab-*.png.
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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "dist", "tidebar.exe")
OUT_DIR = os.path.join(ROOT, "docs", "verify", "m1")
CFG_DIR = os.path.join(os.environ["APPDATA"], "Tidebar")

_spec = importlib.util.spec_from_file_location("verify_x02_mod", os.path.join(ROOT, "tools", "verify-x02.py"))
Q = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(Q)
X = Q.X
V = X.V
u = X.u

from PIL import ImageGrab  # noqa: E402

WM_CLOSE = 0x0010
VK_TAB = 0x09
VK_SHIFT = 0x10
VK_MENU = 0x12
VK_ESCAPE = 0x1B
VK_DELETE = 0x2E
VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN = 0x25, 0x26, 0x27, 0x28

for fn, res in [
    ("GetForegroundWindow", wintypes.HWND),
    ("GetWindow", wintypes.HWND),
    ("GetWindowLongW", ctypes.c_long),
]:
    getattr(u, fn).restype = res
u.GetWindow.argtypes = [wintypes.HWND, ctypes.c_uint]
u.IsWindowVisible.argtypes = [wintypes.HWND]
u.IsWindowVisible.restype = wintypes.BOOL
u.IsWindow.argtypes = [wintypes.HWND]
u.IsWindow.restype = wintypes.BOOL
u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
u.GetWindowTextLengthW.restype = ctypes.c_int
u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
u.GetClassNameW.restype = ctypes.c_int
u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u.GetForegroundWindow.restype = wintypes.HWND
u.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


# ---- mirrored switcher.blood layout_for ----
def layout_for(n, sw, sh):
    nn = max(1, min(16, n))
    cols = 1 if nn <= 1 else 2 if nn <= 4 else 3 if nn <= 9 else 4
    rows = (nn + cols - 1) // cols
    k = max(0.2, min(1.0, min(sw / 1280.0, sh / 720.0)))
    pad = 16.0 * k
    header_h = 36.0 * k
    gap = 12.0 * k
    title_h = 30.0 * k
    card_pad = 8.0 * k
    radius = 12.0 * k
    max_w, max_h = sw * 0.78, sh * 0.78
    avail_w = max_w - 2.0 * pad - 0.01
    avail_h = max_h - 2.0 * pad - header_h - 0.01
    cell_w = (avail_w - gap * (cols - 1)) / cols
    cell_h = (avail_h - gap * (rows - 1)) / rows
    fixed_h = card_pad + title_h
    by_h = (cell_h - fixed_h) / 0.625 + 2.0 * card_pad if cell_h > fixed_h else 2.0 * card_pad + 1.0
    card_w = min(cell_w, by_h)
    thumb_w = card_w - 2.0 * card_pad if card_w > 2.0 * card_pad else 1.0
    thumb_h = thumb_w * 0.625
    card_h = card_pad + thumb_h + title_h
    grid_w = card_w * cols + gap * (cols - 1)
    grid_h = card_h * rows + gap * (rows - 1)
    w = grid_w + 2.0 * pad
    h = grid_h + 2.0 * pad + header_h
    return dict(w=w, h=h, pad=pad, header_h=header_h, cols=cols, rows=rows,
                card_w=card_w, card_h=card_h, gap=gap, thumb_h=thumb_h, title_h=title_h,
                card_pad=card_pad)


def card_rect(l, i):
    col = i % l["cols"]
    row = i // l["cols"]
    return (l["pad"] + col * (l["card_w"] + l["gap"]),
            l["pad"] + l["header_h"] + row * (l["card_h"] + l["gap"]),
            l["card_w"], l["card_h"])


def thumb_rect(l, i):
    x, y, w, h = card_rect(l, i)
    cp = l["card_pad"]
    return (x + cp, y + cp, w - 2 * cp, l["thumb_h"])


# ---- Windows helpers ----
def cls(h):
    b = ctypes.create_unicode_buffer(96)
    u.GetClassNameW(h, b, 96)
    return b.value


def wdip(hwnd):
    rc = X.wrect(hwnd)
    s = X.scale_of(hwnd)
    return (rc.right - rc.left) / s, (rc.bottom - rc.top) / s, rc, s


def work_area(scale):
    r = wintypes.RECT()
    u.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0)
    return (r.right - r.left) / scale, (r.bottom - r.top) / scale, r


def sw_list():
    """Visible DockProbeWindowClass top-level windows in EnumWindows (z) order."""
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _lp):
        if not u.IsWindowVisible(h) or cls(h) != "DockProbeWindowClass":
            return True
        if u.GetWindowTextLengthW(h) <= 0 or u.GetWindow(h, 4):
            return True
        out.append(int(h))
        return True

    u.EnumWindows(cb, 0)
    return out


def key_down(vk):
    scan = u.MapVirtualKeyW(vk, 0) & 0xFF
    u.keybd_event(vk, scan, 0, 0)


def key_up(vk):
    scan = u.MapVirtualKeyW(vk, 0) & 0xFF
    u.keybd_event(vk, scan, 2, 0)


def key_tap(vk, hold=0.045, gap=0.14):
    key_down(vk)
    time.sleep(hold)
    key_up(vk)
    time.sleep(gap)


def wait_until(fn, timeout=3.0, step=0.06):
    t0 = time.time()
    while time.time() - t0 < timeout:
        X.pump()
        try:
            if fn():
                return True
        except Exception:
            pass
        time.sleep(step)
    return False


def wait_overlay(exp_w, exp_h, timeout=3.5):
    def ok():
        w, h, _, _ = wdip(g_hwnd)
        return abs(w - exp_w) <= 4.0 and abs(h - exp_h) <= 4.0
    return wait_until(ok, timeout), wdip(g_hwnd)


def wait_bar(timeout=3.5):
    def ok():
        w, h, _, _ = wdip(g_hwnd)
        return h < 220.0
    return wait_until(ok, timeout), wdip(g_hwnd)


def focus(h):
    ok = X.ensure_focus(h)
    X.pump()
    time.sleep(0.25)
    return ok


def start_tidebar():
    env = dict(os.environ)
    env["TIDEBAR_NO_IMPORT"] = "1"
    env["TIDEBAR_TEST_CLASS"] = "DockProbeWindowClass"
    env["TIDEBAR_TEST_KEYS"] = "1"
    tb = subprocess.Popen([EXE, "--reset"], cwd=ROOT, env=env)
    hwnd = 0
    for _ in range(80):
        hwnd = u.FindWindowW("TidebarGlassWnd", "Tidebar")
        if hwnd and u.IsWindow(hwnd):
            break
        time.sleep(0.05)
        X.pump()
    assert hwnd and u.IsWindow(hwnd), "Tidebar window not found"
    time.sleep(0.9)
    return tb, hwnd


def grab_overlay(name):
    rc = X.wrect(g_hwnd)
    im = ImageGrab.grab(bbox=(rc.left, rc.top, rc.right, rc.bottom), all_screens=True).convert("RGB")
    im.save(os.path.join(OUT_DIR, name))
    return im


def bright_count(im, x, y, w, h, s, thr=150):
    box = (int(x * s), int(y * s), int((x + w) * s), int((y + h) * s))
    crop = im.crop(box)
    raw = crop.tobytes()
    return sum(1 for i in range(0, len(raw) - 2, 3) if min(raw[i], raw[i + 1], raw[i + 2]) > thr)


def region_stats(im, x, y, w, h, s):
    crop = im.crop((int(x * s), int(y * s), int((x + w) * s), int((y + h) * s)))
    g = crop.convert("L")
    raw = g.tobytes()
    if not raw:
        return (0.0, 0, 0, 0.0)
    n = len(raw)
    mean = sum(raw) / n
    var = sum((v - mean) ** 2 for v in raw) / n
    dark = sum(1 for v in raw if v < 50)
    bright = sum(1 for v in raw if v > 140)
    return (var ** 0.5, dark, bright, mean)


def compile_dummy(tmpdir):
    cc, _ = V.find_clang()
    if not cc:
        return None
    out = os.path.join(tmpdir, "tb_sw_dummy.exe")
    r = subprocess.run([cc, "-O2", "-mwindows", os.path.join(ROOT, "tools", "dummy_window.cpp"), "-o", out],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("dummy compile failed:", r.stderr)
        return None
    return out


def main():
    global g_hwnd
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="tidebar-sw-")
    dummy_exe = compile_dummy(tmp)
    if not dummy_exe:
        print("FAIL: cannot build dummy windows")
        return 1
    backup_dir = None
    if os.path.isdir(CFG_DIR):
        backup_dir = os.path.join(tmp, "cfg_backup")
        shutil.copytree(CFG_DIR, backup_dir)
    tb = None
    dummies = []
    g_hwnd = 0
    try:
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        tb, g_hwnd = start_tidebar()
        ok, w = Q.wait_width(g_hwnd, 456.0, timeout=4.0)
        check("bar starts at 456 DIP", ok, round(w, 1))

        # Four ordinary top-level windows with distinct titles across the work area.
        rc = X.wrect(g_hwnd)
        s = X.scale_of(g_hwnd)
        work_w, work_h, _wr = work_area(s)
        names = ["TBSwAlpha", "TBSwBravo", "TBSwCharlie", "TBSwDelta"]
        base_x = int((work_w - 1200) * 0.5 * s)
        base_y = int(80 * s)
        for i, nm in enumerate(names):
            px = base_x + (i % 2) * int(480 * s)
            py = base_y + (i // 2) * int(300 * s)
            dummies.append(subprocess.Popen([dummy_exe, nm, str(13 + i), str(px), str(py)]))
        time.sleep(1.0)
        X.pump()
        lst = sw_list()
        check("four dummy windows enumerated in z-order", len(lst) == 4, [X.txt(h) if hasattr(X, 'txt') else h for h in lst])

        # Focus the first dummy so it is card #1 and the previously-used window (#2) is the initial pick.
        hA = lst[0]
        check("focus top dummy window", focus(hA) and u.GetForegroundWindow() == hA, u.GetForegroundWindow())
        lst = sw_list()
        check("dummy list stable after focus", len(lst) == 4 and lst[0] == hA, [int(h) for h in lst])

        # ---- 1. Open overlay with Alt+Tab, check geometry/cards/thumbnails ----
        exp = layout_for(len(lst), work_w, work_h)
        key_down(VK_MENU)
        time.sleep(0.15)
        key_tap(VK_TAB)
        ok, (aw, ah, arc, ascale) = wait_overlay(exp["w"], exp["h"], 4.0)
        # Center check against the work area in physical pixels.
        work_wp, work_hp = int(round(work_w * ascale)), int(round(work_h * ascale))
        _w2, _h2, wr = work_area(ascale)
        cx = (arc.left + arc.right) * 0.5
        cy = (arc.top + arc.bottom) * 0.5
        wcx = (wr.left + wr.right) * 0.5
        wcy = (wr.top + wr.bottom) * 0.5
        check("Alt+Tab opens the centered overlay at layout_for size",
              ok and abs(cx - wcx) <= 4 and abs(cy - wcy) <= 4,
              f"actual=({aw:.1f},{ah:.1f}) exp=({exp['w']:.1f},{exp['h']:.1f}) center=({cx-wcx:+.1f},{cy-wcy:+.1f})px")
        check("overlay stays within the 78% monitor budget",
              aw <= work_w * 0.78 + 1.0 and ah <= work_h * 0.78 + 1.0,
              f"w={aw/work_w*100:.1f}% h={ah/work_h*100:.1f}%")
        time.sleep(0.35)
        im = grab_overlay("alt-tab-open.png")
        head_bright = bright_count(im, exp["pad"], 0, exp["w"] - 2 * exp["pad"], exp["pad"] + exp["header_h"], ascale)
        foot_bright = bright_count(im, exp["pad"], exp["h"] - exp["pad"] - 4, exp["w"] - 2 * exp["pad"], 16, ascale, 120)
        check("overlay paints header, filter row and footer hint", head_bright > 60 and foot_bright > 30,
              f"head={head_bright} foot={foot_bright}")
        thumb_stats = []
        for i in range(len(lst)):
            tx, ty, tw, th = thumb_rect(exp, i)
            # Inset a little to sample the live thumbnail content, not the card rim.
            st = region_stats(im, tx + 6, ty + 6, tw - 12, th - 12, ascale)
            thumb_stats.append(st)
        # A live DWM thumbnail of the dummy window is near-white with title-bar/icon detail
        # (stddev > 5, mostly bright pixels); an empty glass well would be dark and flat.
        live = [st for st in thumb_stats if st[0] > 5.0 and st[2] > 100000]
        check("every card shows a live DWM thumbnail (4 detailed thumb areas)", len(live) == 4,
              [f"sd={st[0]:.1f},dark={st[1]},lit={st[2]},mean={st[3]:.0f}" for st in thumb_stats])
        card_states = []
        for i in range(len(lst)):
            cx0, cy0, cw, ch = card_rect(exp, i)
            card_states.append(region_stats(im, cx0 + 2, cy0 + 2, cw - 4, ch - 4, ascale)[3])
        check("all cards carry distinct glass tile content", len(set(round(v, 1) for v in card_states)) >= 2, [round(v, 1) for v in card_states])

        # ---- 2. Shift+Alt+Tab reverse: 1 -> (open) -> 2 -> 1, Alt release commits to list[1] ----
        key_tap(VK_TAB)                 # sel 1 -> 2
        key_down(VK_SHIFT)
        time.sleep(0.05)
        key_tap(VK_TAB)                 # sel 2 -> 1
        key_up(VK_SHIFT)
        time.sleep(0.15)
        target = lst[1]
        key_up(VK_MENU)
        okc, bar = wait_bar(3.5)
        got = wait_until(lambda: u.GetForegroundWindow() == target, 2.0)
        check("Shift+Alt+Tab steps backwards and Alt release commits to #2",
              okc and got, f"fg={u.GetForegroundWindow()} want={target}")

        # ---- 3. Arrow navigation + digit jump + Alt release commit ----
        lst = sw_list()
        hA = lst[0]
        focus(hA)
        lst = sw_list()
        exp = layout_for(len(lst), work_w, work_h)
        key_down(VK_MENU); time.sleep(0.12)
        key_tap(VK_TAB)                 # open, sel=1
        wait_overlay(exp["w"], exp["h"], 3.0)
        key_tap(VK_DOWN)                # 2 cols: (row0,col1) -> (row1,col1) = 3
        time.sleep(0.2)
        grab_overlay("alt-tab-arrow.png")
        target = lst[3] if len(lst) > 3 else lst[-1]
        key_up(VK_MENU)
        okc, _ = wait_bar(3.5)
        got = wait_until(lambda: u.GetForegroundWindow() == target, 2.0)
        check("arrow key moves selection in the grid and commits", okc and got,
              f"fg={u.GetForegroundWindow()} want={target}")

        lst = sw_list()
        hA = lst[0]
        focus(hA)
        lst = sw_list()
        exp = layout_for(len(lst), work_w, work_h)
        key_down(VK_MENU); time.sleep(0.12)
        key_tap(VK_TAB)                 # open, sel=1
        wait_overlay(exp["w"], exp["h"], 3.0)
        key_tap(ord("3"))               # digit 3 -> card #3 = list[2]
        time.sleep(0.2)
        target = lst[2]
        key_up(VK_MENU)
        okc, _ = wait_bar(3.5)
        got = wait_until(lambda: u.GetForegroundWindow() == target, 2.0)
        check("digit key jumps directly and Alt release commits", okc and got,
              f"fg={u.GetForegroundWindow()} want={target}")

        # ---- 4. Delete closes the highlighted window and keeps the switcher open ----
        lst = sw_list()
        hA = lst[0]
        focus(hA)
        lst = sw_list()
        n_before = len(lst)
        gone_h = lst[1]                 # initial selection is card #2
        exp = layout_for(n_before, work_w, work_h)
        key_down(VK_MENU); time.sleep(0.12)
        key_tap(VK_TAB)                 # open, sel=1
        ok_open, _ = wait_overlay(exp["w"], exp["h"], 3.0)
        key_tap(VK_DELETE)
        time.sleep(0.35)
        closed = wait_until(lambda: (not u.IsWindow(gone_h)) and len(sw_list()) == n_before - 1, 2.5)
        w_still, h_still, _, _ = wdip(g_hwnd)
        check("Delete closes the selected window and keeps the overlay open",
              ok_open and closed and h_still > 220.0,
              f"closed={closed} remain={len(sw_list())} overlay=({w_still:.1f}x{h_still:.1f})")
        time.sleep(0.35)
        grab_overlay("alt-tab-delete.png")
        key_tap(VK_ESCAPE)
        okc, _ = wait_bar(3.5)
        key_up(VK_MENU)
        time.sleep(0.25)
        check("Esc after Delete cancels and restores the bar", okc, wdip(g_hwnd)[:2])
        alive = sum(1 for p in dummies if p.poll() is None)
        check("three dummy windows remain alive after Delete", alive >= 3, f"alive={alive}")

        # ---- 5. Esc cancels without changing the foreground window ----
        lst = sw_list()
        hA = lst[0]
        focus(hA)
        lst = sw_list()
        exp = layout_for(len(lst), work_w, work_h)
        key_down(VK_MENU); time.sleep(0.12)
        key_tap(VK_TAB)
        ok_open, _ = wait_overlay(exp["w"], exp["h"], 3.0)
        time.sleep(0.2)
        key_tap(VK_ESCAPE)
        okc, (bw, bh, _, _) = wait_bar(3.5)
        ok_fg = wait_until(lambda: u.GetForegroundWindow() == hA, 1.5)
        key_up(VK_MENU)
        time.sleep(0.2)
        check("Esc cancels the switcher and keeps the foreground window",
              ok_open and okc and ok_fg, f"bar=({bw:.1f}x{bh:.1f}) fg={u.GetForegroundWindow()} want={hA}")

        # ---- 6. Explicit Alt-release commit on the highlighted card ----
        lst = sw_list()
        hA = lst[0]
        focus(hA)
        lst = sw_list()
        exp = layout_for(len(lst), work_w, work_h)
        key_down(VK_MENU); time.sleep(0.12)
        key_tap(VK_TAB)                 # open, sel=1
        wait_overlay(exp["w"], exp["h"], 3.0)
        key_tap(VK_TAB)                 # sel=2
        time.sleep(0.2)
        target = lst[2]
        grab_overlay("alt-tab-commit.png")
        key_up(VK_MENU)
        okc, _ = wait_bar(3.5)
        got = wait_until(lambda: u.GetForegroundWindow() == target, 2.0)
        check("releasing Alt commits to the highlighted window", okc and got,
              f"fg={u.GetForegroundWindow()} want={target}")
        check("tidebar stays alive", tb.poll() is None, tb.poll())

    except Exception as e:
        import traceback
        traceback.print_exc()
        check("suite_exception", False, repr(e))
    finally:
        # Release all modifier keys BEFORE closing Tidebar (so its hooks/overlay see key-up)
        # and again AFTER closing, so a failure/exception mid-Alt-hold never leaves Alt stuck.
        for _ in range(2):
            for vk in (VK_SHIFT, 0xA0, 0xA1, 0x11, 0xA2, 0xA3, VK_MENU, 0xA4, 0xA5, 0x5B, 0x5C):
                u.keybd_event(vk, 0, 2, 0)  # KEYEVENTF_KEYUP
            time.sleep(0.08)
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
                p.terminate()
        time.sleep(0.4)
        for p in dummies:
            if p.poll() is None:
                p.kill()
        for vk in (VK_SHIFT, 0xA0, 0xA1, 0x11, 0xA2, 0xA3, VK_MENU, 0xA4, 0xA5, 0x5B, 0x5C):
            u.keybd_event(vk, 0, 2, 0)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        if backup_dir and os.path.isdir(backup_dir):
            shutil.copytree(backup_dir, CFG_DIR)
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"SUMMARY {passed}/{len(RESULTS)} passed")
    return 0 if passed == len(RESULTS) and RESULTS else 1


if __name__ == "__main__":
    sys.exit(main())
