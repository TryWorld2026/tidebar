#!/usr/bin/env python3
"""Black-box regression suite for PRD B-01/B-02: start menu panel + omni search.

Checks:
1. Dock menu 面板与工具 submenu lists 开始菜单/快捷设置/剪贴板历史/计时器 / 番茄钟/设置/截图.
2. Picking 开始菜单 opens a 640x460 DIP glass panel above the bar (window grows to 720x588 DIP)
   listing the installed Start Menu apps (≥ 50 rows, footer 共 N 项), bar stays put.
3. The panel takes keyboard focus: typing "cal" filters the list (row count text + pixels change),
   the search box shows the query, and Backspace restores the full list.
4. Esc closes the panel and restores the bar-only window size (456 x 116 DIP with no apps);
   clicking the dock button opens it again and a click outside the panel closes it.
5. Screenshots saved to docs/verify/m1/startmenu-apps.png and startmenu-search.png.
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

PAD_X, PAD_Y, PILL_H, GAP = 40.0, 30.0, 56.0, 16.0
CLOCK_W, DESK_W, SYS_W = 132.0, 56.0, 156.0
BAR0 = CLOCK_W + GAP + DESK_W + GAP + SYS_W          # 376 (no app slots)
WIN0_W = BAR0 + PAD_X * 2.0                          # 456
WIN0_H = PILL_H + PAD_Y * 2.0                        # 116
PANEL_W, PANEL_H, PREV_GAP = 640.0, 460.0, 12.0
WIN_PANEL_W = max(BAR0, PANEL_W) + PAD_X * 2.0       # 720
WIN_PANEL_H = PILL_H + PAD_Y * 2.0 + PANEL_H + PREV_GAP  # 588
SUBMENU = "面板与工具"
PANEL_ITEMS = ["开始菜单", "快捷设置", "剪贴板历史", "计时器 / 番茄钟", "设置", "截图", "媒体控制", "主页 / 待办与便签", "AI 用量", "系统托盘", "通知中心", "音频混音器", "日历月视图", "Stash 暂存架"]

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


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
            if any(parent not in l for l in labs) and labs:
                return m, labs
        time.sleep(0.08)
    return None, []


def pick_in_sub(ms, child):
    sm, labs = hover_sub(ms, SUBMENU)
    if sm is None:
        return False, []
    hm = hmenu_of(sm[0])
    pos = None
    for i, l in enumerate(labs):
        if child in l:
            pos = i
            break
    if pos is None:
        X.close_menu()
        return False, labs
    ir = wintypes.RECT()
    u.GetMenuItemRect(sm[0], hm, pos, ctypes.byref(ir))
    px, py = (ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2
    X.mmove(px, py)
    time.sleep(0.3)
    X.mclick(px, py, hover=0.1)
    time.sleep(0.9)
    return True, labs


def open_start_menu():
    for _ in range(3):
        ms, labels = dock_menu()
        if ms and any(SUBMENU in l for l in labels):
            ok, _labs = pick_in_sub(ms, "开始菜单")
            if ok:
                return True
        X.close_menu()
        time.sleep(0.3)
    return False


def screen_shot(path):
    X.V.park_mouse()
    time.sleep(0.2)
    rc = X.wrect(g_hwnd)
    pad = 24
    im = ImageGrab.grab(bbox=(rc.left - pad, rc.top - pad, rc.right + pad, rc.bottom + pad), all_screens=True).convert("RGB")
    im.save(path)
    return im, rc


def bright_count(im, s, dip_x, dip_y, dip_w, dip_h, pad=24):
    x0 = int(round((pad + dip_x) * s))
    x1 = int(round((pad + dip_x + dip_w) * s))
    y0 = int(round((pad + dip_y) * s))
    y1 = int(round((pad + dip_y + dip_h) * s))
    raw = im.crop((x0, y0, x1, y1)).tobytes()
    return sum(1 for i in range(0, len(raw) - 2, 3) if min(raw[i], raw[i + 1], raw[i + 2]) > 150)


def key_tap(vk, hold=0.03, gap=0.12):
    # Real scan codes: TranslateMessage only produces WM_CHAR when the keydown carries one.
    scan = u.MapVirtualKeyW(vk, 0) & 0xFF
    u.keybd_event(vk, scan, 0, 0)
    time.sleep(hold)
    u.keybd_event(vk, scan, 2, 0)
    time.sleep(gap)


def main():
    global g_hwnd
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)
    backup_dir = None
    tmp = tempfile.mkdtemp(prefix="tidebar-startmenu-")
    if os.path.isdir(CFG_DIR):
        backup_dir = os.path.join(tmp, "cfg_backup")
        shutil.copytree(CFG_DIR, backup_dir)
    tb = None
    g_hwnd = 0
    try:
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        tb, g_hwnd = V.start_tidebar(ROOT, ["--reset"])
        ok, w = Q.wait_width(g_hwnd, WIN0_W, timeout=4.0)
        check("bar rests at the empty 456 DIP window", ok, round(w, 1))

        # ---- 1. Dock submenu lists the panel entries ----
        ms, labels = dock_menu()
        check("dock menu has the 面板与工具 submenu", bool(ms) and any(SUBMENU in l for l in labels), labels[:12])
        sm, sub_labs = hover_sub(ms, SUBMENU) if ms else (None, [])
        check("panel submenu lists fourteen tools in order", sub_labs == PANEL_ITEMS, sub_labs)
        X.close_menu()
        time.sleep(0.3)

        # ---- 2. Opening the start menu grows the window and lists apps ----
        check("open start menu from the dock menu", open_start_menu(), "")
        ok, w = Q.wait_width(g_hwnd, WIN_PANEL_W, timeout=8.0)
        rc = X.wrect(g_hwnd)
        h_dip = (rc.bottom - rc.top) / X.scale_of(g_hwnd)
        check("panel window grows to 720 x 588 DIP", ok and abs(h_dip - WIN_PANEL_H) < 3.0, (round(w, 1), round(h_dip, 1)))
        check("panel takes keyboard focus", u.GetForegroundWindow() == g_hwnd, u.GetForegroundWindow())
        time.sleep(0.5)
        im1, _ = screen_shot(os.path.join(OUT_DIR, "startmenu-apps.png"))
        s = X.scale_of(g_hwnd)
        # Panel top-left in window DIPs (bottom dock): x = 40, y = 30.
        rows_bright = bright_count(im1, s, PAD_X + 40.0, PAD_Y + 70.0, 500.0, 40.0 * 8.0)
        foot_bright = bright_count(im1, s, PAD_X + PANEL_W - 200.0, PAD_Y + 420.0, 180.0, 30.0)
        check("panel paints search box + app list + footer", rows_bright > 2500 and foot_bright > 40,
              f"rows={rows_bright} footer={foot_bright}")

        # ---- 3. Typing filters the list ----
        for vk in (0x43, 0x41, 0x4C):  # C A L
            key_tap(vk)
        time.sleep(0.6)
        im2, _ = screen_shot(os.path.join(OUT_DIR, "startmenu-search.png"))
        rows2 = bright_count(im2, s, PAD_X + 40.0, PAD_Y + 70.0, 500.0, 40.0 * 8.0)
        check("typing cal filters the app list", rows2 < rows_bright * 0.5, f"before={rows_bright} after={rows2}")
        q_bright = bright_count(im2, s, PAD_X + 14.0, PAD_Y + 14.0, 240.0, 46.0)
        check("search box shows the typed query", q_bright > 30, q_bright)

        # Backspace x3 restores the full list.
        for _ in range(3):
            key_tap(0x08)
        time.sleep(0.6)
        im3, _ = screen_shot(os.path.join(tmp, "after-backspace.png"))
        rows3 = bright_count(im3, s, PAD_X + 40.0, PAD_Y + 70.0, 500.0, 40.0 * 8.0)
        check("backspace clears the query and restores the list", rows3 > rows_bright * 0.75, f"restored={rows3}")

        # ---- 4. Esc closes; reopen; click outside closes ----
        key_tap(0x1B)
        ok, w = Q.wait_width(g_hwnd, WIN0_W, timeout=3.0)
        check("Esc closes the panel (456 DIP bar window)", ok, round(w, 1))
        check("open start menu again", open_start_menu(), "")
        ok, w = Q.wait_width(g_hwnd, WIN_PANEL_W, timeout=8.0)
        check("panel reopens to 720 DIP", ok, round(w, 1))
        # Click the clock pill (bar row below the panel) to dismiss.
        ox = (WIN_PANEL_W - BAR0) * 0.5
        click_y = PAD_Y + PANEL_H + PREV_GAP + PILL_H * 0.5
        V.click_dock(g_hwnd, ox + CLOCK_W * 0.5, click_y)
        ok, w = Q.wait_width(g_hwnd, WIN0_W, timeout=3.0)
        check("clicking the bar outside the panel closes it", ok, round(w, 1))
        check("tidebar stays alive", tb.poll() is None, tb.poll())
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
