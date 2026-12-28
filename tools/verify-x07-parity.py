#!/usr/bin/env python3
"""Black-box regression for PRD X-07 / D-01 / B-04 (gliding selection frame + Esc focus return + click).

Drives dist/tidebar.exe against four throwaway Win32 dummy windows (tools/dummy_window.cpp) with
TIDEBAR_TEST_KEYS=1 and an indigo accent so the selection ring is easy to locate by pixels:
  1. Opening snaps the selection ring onto card #2 on the first frame (no slide-in).
  2. Shift+Alt+Tab moves the selection to card #1: sampled mid-transition ring centres lie strictly
     between the two card centres (spring gliding frame) and then settle on card #1's rect.
  3. Esc cancel returns GetForegroundWindow() to the window that owned focus before opening, even
     after another window stole focus while the switcher was open.
  4. A mouse click on a card immediately activates that window and closes the switcher.
  5. Clicking a card's × closes only that window and keeps the switcher open.
  6. --no-anim snaps the ring immediately onto the target card (reduced motion, no glide).
The Orca main window is minimized for the run and restored afterwards; the user's
%APPDATA%\\Tidebar state is backed up and restored; new screenshots land in docs/verify/m1/.
Exit code 0 iff every check passes.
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

# Reuse the switcher suite helpers (module import is safe: main() is guarded).
spec = importlib.util.spec_from_file_location("verify_switcher_mod", os.path.join(ROOT, "tools", "verify-switcher.py"))
SW = importlib.util.module_from_spec(spec)
spec.loader.exec_module(SW)
Q = SW.Q
X = SW.X
V = sw_v = SW.V
u = SW.u

from PIL import ImageGrab  # noqa: E402

u.GetForegroundWindow.restype = wintypes.HWND
u.GetForegroundWindow.argtypes = []
u.SetForegroundWindow.argtypes = [wintypes.HWND]
u.SetForegroundWindow.restype = wintypes.BOOL
u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
u.ShowWindow.restype = wintypes.BOOL
u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u.PostMessageW.restype = wintypes.BOOL
u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
k32 = ctypes.windll.kernel32
k32.GetCurrentThreadId.restype = wintypes.DWORD
u.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]

WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
MK_LBUTTON = 0x0001
VK_TAB = 0x09
VK_SHIFT = 0x10
VK_MENU = 0x12
VK_ESCAPE = 0x1B

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


def win_txt(h):
    b = ctypes.create_unicode_buffer(260)
    u.GetWindowTextW(h, b, 260)
    return b.value


def win_cls(h):
    b = ctypes.create_unicode_buffer(96)
    u.GetClassNameW(h, b, 96)
    return b.value


def find_orca_windows():
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _lp):
        if u.IsWindowVisible(h) and win_cls(h) == "Chrome_WidgetWin_1" and win_txt(h) == "Orca":
            out.append(int(h))
        return True

    u.EnumWindows(cb, 0)
    return out


def start_tb(extra_args):
    env = dict(os.environ)
    env["TIDEBAR_NO_IMPORT"] = "1"
    env["TIDEBAR_TEST_CLASS"] = "DockProbeWindowClass"
    env["TIDEBAR_TEST_KEYS"] = "1"
    tb = subprocess.Popen([EXE, "--reset", "--accent=indigo", "--dark"] + extra_args,
                          cwd=ROOT, env=env)
    hwnd = 0
    for _ in range(80):
        hwnd = u.FindWindowW("TidebarGlassWnd", "Tidebar")
        if hwnd and u.IsWindow(hwnd):
            break
        time.sleep(0.05)
        X.pump()
    assert hwnd and u.IsWindow(hwnd), "Tidebar window not found"
    time.sleep(0.9)
    SW.g_hwnd = hwnd
    return tb, hwnd


def stop_tb(tb, hwnd):
    if tb is not None and tb.poll() is None:
        try:
            rc = V.close_tidebar(tb, hwnd)
            if rc != 0:
                tb.kill()
        except Exception:
            tb.kill()
    time.sleep(0.4)


def grab_overlay(im_name=None):
    rc = X.wrect(SW.g_hwnd)
    im = ImageGrab.grab(bbox=(rc.left, rc.top, rc.right, rc.bottom), all_screens=True).convert("RGB")
    if im_name:
        os.makedirs(OUT_DIR, exist_ok=True)
        im.save(os.path.join(OUT_DIR, im_name))
    return im


def ring_cx(im, ascale, band_top, band_bot):
    """Centre x (DIP) of the indigo selection ring within a horizontal band (thumbnail band)."""
    w, h = im.size
    px = im.load()
    y0 = max(0, int(band_top * ascale))
    y1 = min(h - 1, int(band_bot * ascale))
    xs = []
    for yy in range(y0, y1 + 1, 2):
        for xx in range(0, w, 2):
            r, g, b = px[xx, yy]
            if b >= 110 and (b - r) >= 45 and (b - g) >= 40:
                xs.append(xx)
    if len(xs) < 10:
        return None, len(xs)
    return (min(xs) + max(xs)) * 0.5 / ascale, len(xs)


def post_click(hwnd, dip_x, dip_y):
    s = X.scale_of(hwnd)
    px = int(round(dip_x * s))
    py = int(round(dip_y * s))
    lp = ((py & 0xFFFF) << 16) | (px & 0xFFFF)
    u.PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lp)
    time.sleep(0.05)
    u.PostMessageW(hwnd, WM_LBUTTONUP, 0, lp)


def steal_focus(h):
    """Move the foreground to dummy h even while the hook holds Alt."""
    u.SetForegroundWindow(h)
    X.pump()
    time.sleep(0.2)
    if u.GetForegroundWindow() == h:
        return True
    fg = u.GetForegroundWindow()
    cur_tid = k32.GetCurrentThreadId()
    fg_tid = u.GetWindowThreadProcessId(fg, None) if fg else 0
    tgt_tid = u.GetWindowThreadProcessId(h, None)
    a1 = bool(fg_tid and u.AttachThreadInput(cur_tid, fg_tid, True))
    a2 = bool(tgt_tid and u.AttachThreadInput(cur_tid, tgt_tid, True))
    u.SetForegroundWindow(h)
    X.pump()
    time.sleep(0.25)
    if a2:
        u.AttachThreadInput(cur_tid, tgt_tid, False)
    if a1:
        u.AttachThreadInput(cur_tid, fg_tid, False)
    return u.GetForegroundWindow() == h


def main():
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="tidebar-x07-")
    dummy_exe = SW.compile_dummy(tmp)
    if not dummy_exe:
        print("FAIL: cannot build dummy windows")
        return 1
    backup_dir = None
    if os.path.isdir(CFG_DIR):
        backup_dir = os.path.join(tmp, "cfg_backup")
        shutil.copytree(CFG_DIR, backup_dir)
    orca_wins = find_orca_windows()
    for h in orca_wins:
        u.ShowWindow(h, 6)  # SW_MINIMIZE
    tb = None
    dummies = []
    g_hwnd = 0
    try:
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        tb, g_hwnd = start_tb([])
        ok, w = Q.wait_width(g_hwnd, 456.0, timeout=4.0)
        check("bar starts at 456 DIP", ok, round(w, 1))

        rc = X.wrect(g_hwnd)
        s = X.scale_of(g_hwnd)
        work_w, work_h, _wr = SW.work_area(s)
        names = ["TBX07Alpha", "TBX07Bravo", "TBX07Charlie", "TBX07Delta"]
        base_x = int((work_w - 1200) * 0.5 * s)
        base_y = int(80 * s)
        for i, nm in enumerate(names):
            px = base_x + (i % 2) * int(480 * s)
            py = base_y + (i // 2) * int(300 * s)
            dummies.append(subprocess.Popen([dummy_exe, nm, str(13 + i), str(px), str(py)]))
        time.sleep(1.0)
        X.pump()
        lst = SW.sw_list()
        check("four dummy windows enumerated in z-order", len(lst) == 4, len(lst))
        hA = lst[0]
        SW.focus(hA)
        lst = SW.sw_list()
        check("focus top dummy window", u.GetForegroundWindow() == hA and lst[0] == hA, u.GetForegroundWindow())
        exp = SW.layout_for(len(lst), work_w, work_h)
        ascale = s
        c0 = SW.card_rect(exp, 0)
        c1 = SW.card_rect(exp, 1)
        cx0 = c0[0] + c0[2] * 0.5
        cx1 = c1[0] + c1[2] * 0.5
        cpad = exp["card_pad"]
        band_top = c0[1] + cpad + exp["thumb_h"] * 0.28
        band_bot = c0[1] + cpad + exp["thumb_h"] * 0.58

        # ---- 1. open + initial selection snaps to card #2 (index 1) ----
        SW.key_down(VK_MENU)
        time.sleep(0.12)
        SW.key_tap(VK_TAB)
        ok_open, _ = SW.wait_overlay(exp["w"], exp["h"], 4.0)
        time.sleep(0.30)
        im0 = grab_overlay("x07-open.png")
        cx_init, npx0 = ring_cx(im0, ascale, band_top, band_bot)
        check("opening snaps the selection ring onto card #2 (no slide-in)",
              ok_open and cx_init is not None and abs(cx_init - cx1) <= 8.0,
              f"ring_cx={cx_init} card1={cx1:.1f} px={npx0}")

        # ---- 2. Shift+Alt+Tab to card #1: sample the gliding frame mid-flight ----
        # Warm up the screen grabber so captures right after the keypress are fast.
        ImageGrab.grab(bbox=(0, 0, 24, 24), all_screens=True)
        SW.key_down(VK_SHIFT)
        time.sleep(0.03)
        SW.key_tap(VK_TAB, hold=0.035, gap=0.02)
        SW.key_up(VK_SHIFT)
        samples = []
        t0 = time.time()
        mid_saved = False
        while time.time() - t0 < 0.95:
            im = grab_overlay()
            cxv, npx = ring_cx(im, ascale, band_top, band_bot)
            if cxv is not None:
                samples.append((time.time() - t0, cxv, npx))
                frac = (cxv - cx0) / (cx1 - cx0)
                if 0.18 < frac < 0.82 and not mid_saved:
                    os.makedirs(OUT_DIR, exist_ok=True)
                    im.save(os.path.join(OUT_DIR, "x07-gliding-mid.png"))
                    mid_saved = True
        time.sleep(0.25)
        im_end = grab_overlay("x07-settled.png")
        cx_end, npx_end = ring_cx(im_end, ascale, band_top, band_bot)
        mid = [(t, cx) for (t, cx, _n) in samples if 0.18 < (cx - cx0) / (cx1 - cx0) < 0.82]
        check("gliding frame is sampled strictly between the two card centres mid-flight",
              len(samples) >= 1 and len(mid) >= 1,
              f"card0={cx0:.1f} card1={cx1:.1f} samples={[(round(s[0],2), round(s[1],1)) for s in samples[:8]]}")
        check("gliding frame settles on the target card #1",
              cx_end is not None and abs(cx_end - cx0) <= 7.0,
              f"ring_cx={cx_end} card0={cx0:.1f} px={npx_end}")

        # ---- 3. Esc cancel returns focus to the pre-switcher window ----
        SW.key_tap(VK_ESCAPE)
        ok_bar, _ = SW.wait_bar(3.5)
        SW.key_up(VK_MENU)
        time.sleep(0.25)
        ok_fg = SW.wait_until(lambda: u.GetForegroundWindow() == hA, 1.5)
        check("Esc cancel returns the foreground to the pre-switcher window",
              ok_bar and ok_fg, f"fg={u.GetForegroundWindow()} want={hA}")

        # ---- 3b. Esc restores the recorded window even if focus was stolen while open ----
        lst = SW.sw_list()
        hA = lst[0]
        SW.focus(hA)
        lst = SW.sw_list()
        exp = SW.layout_for(len(lst), work_w, work_h)
        SW.key_down(VK_MENU)
        time.sleep(0.12)
        SW.key_tap(VK_TAB)
        ok_open2, _ = SW.wait_overlay(exp["w"], exp["h"], 3.5)
        stole = False
        try:
            stole = steal_focus(lst[2] if len(lst) > 2 else lst[1])
        except Exception:
            stole = False
        before_fg = u.GetForegroundWindow()
        SW.key_tap(VK_ESCAPE)
        ok_bar2, _ = SW.wait_bar(3.5)
        SW.key_up(VK_MENU)
        time.sleep(0.3)
        ok_fg2 = SW.wait_until(lambda: u.GetForegroundWindow() == hA, 1.5)
        check("Esc restores the recorded pre-switcher window after focus theft",
              ok_open2 and ok_bar2 and stole and before_fg != hA and ok_fg2,
              f"stole={stole} before={before_fg} after={u.GetForegroundWindow()} want={hA}")

        # ---- 4. click card #3 activates it and closes the switcher ----
        lst = SW.sw_list()
        hA = lst[0]
        SW.focus(hA)
        lst = SW.sw_list()
        exp = SW.layout_for(len(lst), work_w, work_h)
        SW.key_down(VK_MENU)
        time.sleep(0.12)
        SW.key_tap(VK_TAB)
        ok_open3, _ = SW.wait_overlay(exp["w"], exp["h"], 3.5)
        time.sleep(0.25)
        c2 = SW.card_rect(exp, 2)
        post_click(g_hwnd, c2[0] + c2[2] * 0.5, c2[1] + c2[3] * 0.5)
        ok_bar3, _ = SW.wait_bar(3.5)
        SW.key_up(VK_MENU)
        target_click = lst[2]
        ok_click = SW.wait_until(lambda: u.GetForegroundWindow() == target_click, 2.0)
        check("clicking a card immediately activates that window and closes the switcher",
              ok_open3 and ok_bar3 and ok_click,
              f"fg={u.GetForegroundWindow()} want={target_click}")

        # ---- 5. click × closes only that window and keeps the switcher open ----
        lst = SW.sw_list()
        hA = lst[0]
        SW.focus(hA)
        lst = SW.sw_list()
        n_before = len(lst)
        exp = SW.layout_for(n_before, work_w, work_h)
        SW.key_down(VK_MENU)
        time.sleep(0.12)
        SW.key_tap(VK_TAB)
        ok_open4, _ = SW.wait_overlay(exp["w"], exp["h"], 3.5)
        time.sleep(0.3)
        # close target: last card
        ci = n_before - 1
        title = (SW.card_rect(exp, ci))
        cp = exp["card_pad"]
        tit_x = title[0] + cp
        tit_y = title[1] + cp + exp["thumb_h"]
        tit_w = title[2] - 2 * cp
        tit_h = exp["title_h"]
        xcx = tit_x + tit_w - 11.0
        xcy = tit_y + tit_h * 0.5
        gone_h = lst[ci]
        post_click(g_hwnd, xcx, xcy)
        closed = SW.wait_until(lambda: (not u.IsWindow(gone_h)) and len(SW.sw_list()) == n_before - 1, 2.5)
        time.sleep(0.35)
        still_ov = SW.wdip(g_hwnd)[1] > 220.0
        check("clicking a card × closes that window and keeps the switcher open",
              ok_open4 and closed and still_ov,
              f"closed={closed} remain={len(SW.sw_list())} overlay_h={SW.wdip(g_hwnd)[1]:.1f}")
        SW.key_tap(VK_ESCAPE)
        ok_bar4, _ = SW.wait_bar(3.5)
        SW.key_up(VK_MENU)
        time.sleep(0.25)
        check("Esc closes the switcher after a close-window action", ok_bar4, SW.wdip(g_hwnd)[:2])

        # ---- 6. --no-anim snaps the ring immediately ----
        stop_tb(tb, g_hwnd)
        tb = None
        tb, g_hwnd = start_tb(["--no-anim"])
        time.sleep(0.6)
        lst = SW.sw_list()
        if lst:
            hA = lst[0]
            SW.focus(hA)
        lst = SW.sw_list()
        exp = SW.layout_for(len(lst), work_w, work_h)
        c0 = SW.card_rect(exp, 0)
        c1 = SW.card_rect(exp, 1)
        cx0 = c0[0] + c0[2] * 0.5
        band_top = c0[1] + cpad + exp["thumb_h"] * 0.28
        band_bot = c0[1] + cpad + exp["thumb_h"] * 0.58
        SW.key_down(VK_MENU)
        time.sleep(0.12)
        SW.key_tap(VK_TAB)
        ok_open6, _ = SW.wait_overlay(exp["w"], exp["h"], 3.5)
        SW.key_down(VK_SHIFT)
        time.sleep(0.02)
        SW.key_tap(VK_TAB, hold=0.03, gap=0.01)
        SW.key_up(VK_SHIFT)
        snap_samples = []
        t1 = time.time()
        while time.time() - t1 < 0.22:
            im = grab_overlay()
            cxv, npx = ring_cx(im, ascale, band_top, band_bot)
            if cxv is not None:
                snap_samples.append(cxv)
        ok_snap = len(snap_samples) >= 1 and all(abs(x - cx0) <= 8.0 for x in snap_samples)
        check("--no-anim snaps the selection ring directly onto the target card",
              ok_open6 and ok_snap,
              f"card0={cx0:.1f} samples={[round(x, 1) for x in snap_samples]}")
        SW.key_tap(VK_ESCAPE)
        SW.wait_bar(3.5)
        SW.key_up(VK_MENU)
        time.sleep(0.2)

        alive = sum(1 for p in dummies if p.poll() is None)
        check("three dummy windows remain alive after the × close", alive == 3, f"alive={alive}")
    except Exception as e:
        import traceback
        traceback.print_exc()
        check("suite_exception", False, repr(e))
    finally:
        try:
            X.V.park_mouse()
        except Exception:
            pass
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
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        if backup_dir and os.path.isdir(backup_dir):
            shutil.copytree(backup_dir, CFG_DIR)
        shutil.rmtree(tmp, ignore_errors=True)
        for h in orca_wins:
            try:
                u.ShowWindow(h, 9)  # SW_RESTORE
            except Exception:
                pass

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"SUMMARY {passed}/{len(RESULTS)} passed")
    return 0 if passed == len(RESULTS) and RESULTS else 1


if __name__ == "__main__":
    sys.exit(main())
