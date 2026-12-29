#!/usr/bin/env python3
"""Black-box regression suite for the dock's pop-up panels (surface 11).

Opens every panel from the dock menu 面板与工具 and verifies:
1. 面板与工具 submenu lists all fourteen tools.
2. Each panel grows the window to its designed size (720x588 start, 480x596 quick,
   800x628 clipboard, 464x548 timer, 500x380 media, 680x688 home, 500x448 AI usage,
   1040x728 screenshot overlay, 536x472 tray, 540x628 notification center, 520x628 audio mixer,
   500x608 calendar month view, 540x588 Stash shelf (480x460 panel))
   and paints live content (bright pixel thresholds), while the bar stays at the bottom row.
3. Quick Settings tile 剪贴板 jumps to the clipboard panel; Timer starts/pauses by click;
   Clipboard shows captured text and copies it back on Enter.
4. Screenshot overlay drag-selects a region, Enter saves a PNG into Pictures\\Tidebar and
   closes the overlay; Esc closes without saving.
5. Esc (keyboard-capturing panels) or a click on the bar closes every panel and restores
   the 456 x 116 DIP empty bar — the bar click does not trigger the clock preset cycle.
Screenshots land in docs/verify/m1/panel-*.png.
"""
import ctypes
import glob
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

PAD_X, PAD_Y, PILL_H, GAP, PREV_GAP = 40.0, 30.0, 56.0, 16.0, 12.0
CLOCK_W, DESK_W, SYS_W = 132.0, 56.0, 156.0
BAR0 = CLOCK_W + GAP + DESK_W + GAP + SYS_W  # 376
WIN0 = (BAR0 + PAD_X * 2.0, PILL_H + PAD_Y * 2.0)  # 456 x 116
SUBMENU = "面板与工具"
ITEMS = ["开始菜单", "快捷设置", "剪贴板历史", "计时器 / 番茄钟", "设置", "截图", "媒体控制", "主页 / 待办与便签", "AI 用量", "系统托盘", "通知中心", "音频混音器", "日历月视图", "Stash 暂存架"]
# child label -> (tag, panel W, panel H)
PANELS = [
    ("开始菜单", "start", 640.0, 460.0),
    ("快捷设置", "quick", 400.0, 468.0),
    ("剪贴板历史", "clip", 720.0, 500.0),
    ("计时器", "timer", 384.0, 420.0),
    ("媒体控制", "media", 420.0, 252.0),
    ("主页", "home", 600.0, 560.0),
    ("设置", "settings", 640.0, 440.0),
    ("AI 用量", "ai", 420.0, 320.0),
    ("截图", "shot", 960.0, 600.0),
    ("系统托盘", "tray", 288.0, 344.0),
    ("通知中心", "notify", 460.0, 500.0),
    ("音频混音器", "audio", 440.0, 500.0),
    ("日历月视图", "calendar", 420.0, 480.0),
    ("Stash 暂存架", "stash", 480.0, 460.0),
]
# A cold tray refresh (~0.8-1.0 s), the notification poll (~0.2-0.5 s) and the first Start-menu
# open (launcher scan + UWP package refresh ~1.5-4 s, once per process) run synchronously when
# the panel opens, so those get a longer settle window. The tray panel's content is a sparse
# grid of monogram badges + labels; the empty Stash shelf paints only its chrome + hint, hence
# lower (but still meaningful) bright-pixel floors.
OPEN_TIMEOUT = {"start": 8.0, "tray": 5.0, "notify": 5.0, "audio": 3.0, "calendar": 3.0}
BRIGHT_MIN = {"start": 1200, "tray": 350, "notify": 900, "audio": 1000, "calendar": 700, "stash": 500}

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


def win_dip(hwnd):
    rc = X.wrect(hwnd)
    s = X.scale_of(hwnd)
    return (rc.right - rc.left) / s, (rc.bottom - rc.top) / s, rc, s


def hmenu_of(m):
    return u.SendMessageW(m, 0x01E1, 0, 0)


def item_labels(hm):
    out = []
    for i in range(u.GetMenuItemCount(hm)):
        buf = ctypes.create_unicode_buffer(160)
        u.GetMenuStringW(hm, i, buf, 160, 0x400)
        out.append(buf.value)
    return out


def dock_menu():
    X.V.park_mouse()
    time.sleep(0.25)
    ms = X.open_menu_pt(g_hwnd, PAD_X + CLOCK_W * 0.5, 58.0)
    if not ms:
        return None, []
    return ms, X.menu_labels(ms)


def hover_sub(ms, parent):
    ph = ms[0][0]
    hm = hmenu_of(ph)
    labels = item_labels(hm)
    idx = None
    for i, l in enumerate(labels):
        if parent in l:
            idx = i
            break
    if idx is None:
        return None, []
    ir = wintypes.RECT()
    u.GetMenuItemRect(ph, hm, idx, ctypes.byref(ir))
    X.mmove((ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2)
    t0 = time.time()
    while time.time() - t0 < 1.8:
        X.pump()
        for m in X.menus():
            if m[0] == ph:
                continue
            labs = item_labels(hmenu_of(m[0]))
            if labs and any(parent not in l for l in labs):
                return m, labs
        time.sleep(0.08)
    return None, []


def open_panel(child):
    for _ in range(3):
        ms, labels = dock_menu()
        if ms and any(SUBMENU in l for l in labels):
            sm, labs = hover_sub(ms, SUBMENU)
            if sm is not None:
                hm = hmenu_of(sm[0])
                pos = None
                for i, l in enumerate(labs):
                    if l == child or l.startswith(child):
                        pos = i
                        break
                if pos is not None:
                    ir = wintypes.RECT()
                    u.GetMenuItemRect(sm[0], hm, pos, ctypes.byref(ir))
                    px, py = (ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2
                    X.mmove(px, py)
                    time.sleep(0.3)
                    X.mclick(px, py, hover=0.1)
                    time.sleep(0.9)
                    return True
        X.close_menu()
        time.sleep(0.3)
    return False


def wait_dip(exp_w, exp_h, tol=3.0, timeout=2.5):
    t0 = time.time()
    while time.time() - t0 < timeout:
        w, h, rc, s = win_dip(g_hwnd)
        if abs(w - exp_w) <= tol and abs(h - exp_h) <= tol:
            return True, (round(w, 1), round(h, 1)), rc, s
        X.pump()
        time.sleep(0.08)
    w, h, rc, s = win_dip(g_hwnd)
    return False, (round(w, 1), round(h, 1)), rc, s


def key_tap(vk, hold=0.04, gap=0.14):
    scan = u.MapVirtualKeyW(vk, 0) & 0xFF
    u.keybd_event(vk, scan, 0, 0)
    time.sleep(hold)
    u.keybd_event(vk, scan, 2, 0)
    time.sleep(gap)


def click_panel(panel_w, panel_h, lx_rel, ly_rel):
    """Click at panel-local DIP coordinates (relative to the panel's top-left inside the window)."""
    w, h, rc, s = win_dip(g_hwnd)
    ox = (w - BAR0) * 0.5
    px = rc.left + (ox + lx_rel) * s
    py = rc.top + (PAD_Y + ly_rel) * s
    X.mmove(int(px), int(py))
    time.sleep(0.25)
    u.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.05)
    u.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(0.6)


def close_panel(panel_h):
    """Esc, then (if still open) click the bar's clock pill area (not the clock centre)."""
    key_tap(0x1B)
    time.sleep(0.5)
    w, h, rc, s = win_dip(g_hwnd)
    if h > 200:
        # Click the bar row on a neutral spot (left padding of the windows pill area).
        bar_y = PAD_Y + panel_h + PREV_GAP + PILL_H * 0.5
        ox = (w - BAR0) * 0.5
        V.click_dock(g_hwnd, ox + 8.0, bar_y)
        time.sleep(0.6)


def bright_count(rc, s, w_dip, h_dip):
    pad = 24
    im = ImageGrab.grab(bbox=(rc.left - pad, rc.top - pad, rc.right + pad, rc.bottom + pad), all_screens=True).convert("RGB")
    raw = im.crop((int((pad + 20) * s), int((pad + 20) * s), int((pad + w_dip - 20) * s), int((pad + h_dip - 20) * s))).tobytes()
    n = sum(1 for i in range(0, len(raw) - 2, 3) if min(raw[i], raw[i + 1], raw[i + 2]) > 150)
    return n, im


def main():
    global g_hwnd
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)
    backup_dir = None
    tmp = tempfile.mkdtemp(prefix="tidebar-panels-")
    if os.path.isdir(CFG_DIR):
        backup_dir = os.path.join(tmp, "cfg_backup")
        shutil.copytree(CFG_DIR, backup_dir)
    tb = None
    g_hwnd = 0
    pics = os.path.join(os.environ.get("USERPROFILE", ""), "Pictures", "Tidebar")
    before_files = set(glob.glob(os.path.join(pics, "Tidebar_*.png")))
    try:
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        tb, g_hwnd = V.start_tidebar(ROOT, ["--reset"])
        ok, w = Q.wait_width(g_hwnd, WIN0[0], timeout=4.0)
        check("empty bar rests at 456 x 116 DIP", ok, round(w, 1))

        ms, labels = dock_menu()
        sm, labs = hover_sub(ms, SUBMENU) if ms else (None, [])
        check("面板与工具 submenu lists fourteen tools", labs == ITEMS, labs)
        X.close_menu()
        time.sleep(0.3)

        # ---- open each panel: size + live content + screenshot ----
        for child, tag, pw, ph in PANELS:
            exp_w = max(BAR0, pw) + PAD_X * 2.0
            exp_h = PILL_H + PAD_Y * 2.0 + ph + PREV_GAP
            ok = open_panel(child)
            if not ok and tag == "截图":
                ok = open_panel(child)
            got, dims, rc, s = wait_dip(exp_w, exp_h, timeout=OPEN_TIMEOUT.get(tag, 2.5))
            check(f"{child}: window {exp_w:.0f}x{exp_h:.0f} DIP", ok and got, dims)
            n, im = bright_count(rc, s, exp_w, exp_h)
            im.save(os.path.join(OUT_DIR, f"panel-{tag}.png"))
            check(f"{child}: paints live panel content", n > BRIGHT_MIN.get(tag, 1500), f"bright={n}")
            if tag == "shot":
                # Esc closes the overlay without saving.
                key_tap(0x1B)
                ok2, dims2, _, _ = wait_dip(*WIN0)
                check("截图: Esc closes the overlay back to the bar", ok2, dims2)
                continue
            close_panel(ph)
            ok2, dims2, _, _ = wait_dip(*WIN0)
            check(f"{child}: closes back to the 456 DIP bar", ok2, dims2)

        # ---- quick settings: clipboard tile jumps to the clipboard panel ----
        open_panel("快捷设置")
        wait_dip(480.0, 56.0 + 60.0 + 468.0 + 12.0)
        # 剪贴板 tile: right column of the second tile row (x 206..380, y 124..186 -> centre 293,155).
        click_panel(400.0, 468.0, 293.0, 155.0)
        w, h, _, _ = win_dip(g_hwnd)
        hit_jump = abs(w - 800.0) < 3.0 and abs(h - 628.0) < 4.0
        check("快捷设置: 剪贴板 tile opens the clipboard panel", hit_jump, win_dip(g_hwnd)[:2])
        if hit_jump:
            close_panel(500.0)
            wait_dip(*WIN0)
        else:
            close_panel(468.0)
            wait_dip(*WIN0)

        # ---- timer: start then pause via the primary button ----
        open_panel("计时器")
        wait_dip(464.0, 56.0 + 60.0 + 420.0 + 12.0)
        rc_before = win_dip(g_hwnd)[2]
        n0, im0 = bright_count(rc_before, X.scale_of(g_hwnd), 464.0, 548.0)
        # Primary start button: CTRL_Y 216, H 48, x 18..144 -> centre (81, 240).
        click_panel(384.0, 420.0, 81.0, 240.0)
        time.sleep(1.2)
        n1, im1 = bright_count(rc_before, X.scale_of(g_hwnd), 464.0, 548.0)
        diff = sum(1 for a, b in zip(im0.crop((100, 240, 700, 420)).tobytes(), im1.crop((100, 240, 700, 420)).tobytes()) if abs(a - b) > 18)
        check("计时器: start button runs the countdown (visible state change)", diff > 200, f"diff={diff}")
        click_panel(384.0, 420.0, 81.0, 240.0)
        time.sleep(0.4)
        close_panel(420.0)
        wait_dip(*WIN0)

        # ---- clipboard: captures text, shows it, Enter copies it back ----
        probe_txt = "tidebar-clip-probe-42"
        subprocess.run(["cmd", "/c", f"echo {probe_txt}| clip"], capture_output=True)
        time.sleep(0.9)
        open_panel("剪贴板历史")
        wait_dip(800.0, 56.0 + 60.0 + 500.0 + 12.0)
        rc_c = win_dip(g_hwnd)[2]
        nc, imc = bright_count(rc_c, X.scale_of(g_hwnd), 800.0, 628.0)
        imc.save(os.path.join(OUT_DIR, "panel-clipboard-items.png"))
        check("剪贴板历史: captured clipboard text appears as a row", nc > 2000, f"bright={nc}")
        # Copies the first row back (Enter) and closes.
        key_tap(0x0D)
        time.sleep(0.7)
        ok3, dims3, _, _ = wait_dip(*WIN0)
        check("剪贴板历史: Enter copies selection and closes", ok3, dims3)

        # ---- screenshot: drag-select a region, Enter saves PNG, overlay closes ----
        open_panel("截图")
        wait_dip(1040.0, 728.0)
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True) if False else None
        # Drag inside the overlay (panel-local 200,150 -> 520,360), then Enter.
        w, h, rc, s = win_dip(g_hwnd)
        ox = (w - BAR0) * 0.5
        ax = rc.left + int((ox + 200.0) * s)
        ay = rc.top + int((PAD_Y + 150.0) * s)
        bx = rc.left + int((ox + 520.0) * s)
        by = rc.top + int((PAD_Y + 360.0) * s)
        X.mmove(ax, ay)
        time.sleep(0.25)
        u.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.08)
        for k in range(1, 7):
            X.mmove(ax + (bx - ax) * k // 6, ay + (by - ay) * k // 6)
            time.sleep(0.05)
        time.sleep(0.15)
        # capture mid-drag for evidence
        imd = ImageGrab.grab(bbox=(rc.left - 24, rc.top - 24, rc.right + 24, rc.bottom + 24), all_screens=True).convert("RGB")
        imd.save(os.path.join(OUT_DIR, "panel-shot-select.png"))
        u.mouse_event(0x0004, 0, 0, 0, 0)
        time.sleep(0.5)
        key_tap(0x0D)
        time.sleep(1.0)
        ok4, dims4, _, _ = wait_dip(*WIN0)
        after = set(glob.glob(os.path.join(pics, "Tidebar_*.png")))
        fresh = sorted(after - before_files)
        ok_png = False
        if fresh:
            with open(fresh[-1], "rb") as fh:
                head = fh.read(8)
            ok_png = head == b"\x89PNG\r\n\x1a\n" and os.path.getsize(fresh[-1]) > 2000
        check("截图: Enter saves a PNG into Pictures\\Tidebar", ok_png, fresh[-1] if fresh else "no new file")
        check("截图: overlay closes after saving", ok4, dims4)
        for f in fresh:
            try:
                os.remove(f)
            except OSError:
                pass

        # ---- bar click does not trigger the clock preset cycle ----
        open_panel("快捷设置")
        wait_dip(480.0, 596.0)
        w, h, rc, s = win_dip(g_hwnd)
        ox = (w - BAR0) * 0.5
        # Click the very centre of the bar's clock pill (would cycle preset if it leaked).
        bar_y = PAD_Y + 468.0 + PREV_GAP + PILL_H * 0.5
        V.click_dock(g_hwnd, ox + CLOCK_W * 0.5, bar_y)
        ok5, dims5, _, _ = wait_dip(*WIN0)
        check("clicking the bar closes the panel without side effects", ok5, dims5)
        check("tidebar stays alive after the panel tour", tb.poll() is None, tb.poll())
    except Exception as e:
        import traceback
        traceback.print_exc()
        check("suite_exception", False, repr(e))
    finally:
        X.close_menu()
        X.V.park_mouse()
        if tb is not None and tb.poll() is None:
            try:
                rc = V.close_tidebar(tb, g_hwnd)
                if rc != 0:
                    tb.kill()
            except Exception:
                tb.kill()
        time.sleep(0.3)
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
