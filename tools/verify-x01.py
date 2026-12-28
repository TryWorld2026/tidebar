#!/usr/bin/env python3
"""Black-box regression suite for PRD X-01 (app context menu follow-ups, attention feedback).

Drives the real dist/tidebar.exe against two throwaway Win32 dummy apps (tools/dummy_window.cpp):
  1. App menu lists 更改图标… / 重置图标 (grayed) / 在 Bar 上隐藏此应用 / 结束任务… / 属性.
  2. 属性 opens the shell property sheet for the slot's executable and closes on Cancel.
  3. 结束任务… asks for confirmation (title Tidebar, warns about unsaved data); 否 keeps both apps
     alive and the bar width unchanged.
  4. 更改图标… accepts a .png through the system file dialog, stores icons/<hash>.src and renders
     the custom icon (magenta pixels in the slot); 重置图标 turns enabled.
  5. Clicking an unfocused app slot bounces its icon (magenta top edge lifts >= 6 px, settles back).
  6. FlashWindowEx (HSHELL_FLASH) paints an amber highlight on the slot; focusing the window clears it.
  7. 在 Bar 上隐藏此应用 hides the slot (hidden.txt, bar narrows 52 DIP, process stays alive), the
     hidden state survives a Tidebar restart, and the dock menu's 恢复隐藏的应用 (N) restores it.
  8. 重置图标 deletes the sidecar (custom icon survives the restart until reset, then grays out).
  9. 结束任务… → 是 terminates the target process, drops its slot and leaves the other app alive.

The user's %APPDATA%\\Tidebar state is backed up before the run and restored afterwards; screenshots
are written under docs/verify/m1/. Exit code 0 iff every check passes.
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

from PIL import Image, ImageDraw, ImageGrab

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
slot_cx = V.slot_cx
group_n_from_width = V.group_n_from_width

u = ctypes.windll.user32
k32 = ctypes.windll.kernel32
g32 = ctypes.windll.gdi32
u.SetProcessDPIAware()
u.SendMessageW.restype = ctypes.c_ssize_t
u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
u.GetMenuItemCount.argtypes = [wintypes.HMENU]
u.GetMenuStringW.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.LPWSTR, ctypes.c_int, wintypes.UINT]
u.GetMenuItemRect.argtypes = [wintypes.HWND, wintypes.HMENU, wintypes.UINT, ctypes.POINTER(wintypes.RECT)]
u.GetMenuState.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.UINT]
u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
u.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
u.CreateWindowExW.restype = wintypes.HWND
u.DestroyWindow.argtypes = [wintypes.HWND]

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


def mclick(x, y, hover=0.15):
    mmove(x, y)
    time.sleep(hover)
    u.mouse_event(2, 0, 0, 0, 0)
    time.sleep(0.04)
    u.mouse_event(4, 0, 0, 0, 0)


def wait_for(fn, timeout=4.0, step=0.1):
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
    return rc


def scale_of(hwnd):
    return u.GetDpiForWindow(hwnd) / 96.0


def wdip(hwnd):
    rc = wrect(hwnd)
    s = scale_of(hwnd)
    return (rc.right - rc.left) / s, (rc.bottom - rc.top) / s, rc.left, rc.top, s


def cls(h):
    b = ctypes.create_unicode_buffer(80)
    u.GetClassNameW(h, b, 80)
    return b.value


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


def menus():
    res = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _lp):
        if cls(h) == "#32768":
            rc = wrect(h)
            res.append((h, rc.left, rc.top, rc.right, rc.bottom))
        return True

    u.EnumWindows(cb, 0)
    return res


def close_menu():
    for _ in range(3):
        if not menus():
            return
        u.keybd_event(0x1B, 0, 0, 0)
        time.sleep(0.08)
        u.keybd_event(0x1B, 0, 2, 0)
        time.sleep(0.25)


def settle_bar(hwnd):
    mmove(200, 200)
    t0 = time.time()
    prev = None
    while time.time() - t0 < 1.4:
        pump()
        rc = wrect(hwnd)
        h = rc.bottom - rc.top
        if prev is not None and h == prev and h < 450:
            return rc
        prev = h
        time.sleep(0.12)
    return wrect(hwnd)


def real_rclick(hwnd, cx_dip, cy_dip, jx=0, jy=0):
    rc = settle_bar(hwnd)
    s = scale_of(hwnd)
    x = int(round(rc.left + cx_dip * s)) + jx
    y = int(round(rc.top + cy_dip * s)) + jy
    mmove(x - 25, y - 8)
    time.sleep(0.1)
    mmove(x, y)
    time.sleep(0.16)
    u.mouse_event(8, 0, 0, 0, 0)
    time.sleep(0.06)
    u.mouse_event(16, 0, 0, 0, 0)
    time.sleep(1.0)


def open_menu_pt(hwnd, cx_dip, cy_dip=58.0):
    ms = []
    for k in range(6):
        for _ in range(3):
            if not menus():
                break
            u.keybd_event(0x1B, 0, 0, 0)
            time.sleep(0.08)
            u.keybd_event(0x1B, 0, 2, 0)
            time.sleep(0.3)
        real_rclick(hwnd, cx_dip, cy_dip, (k % 3) * 4 - 4, (k % 2) * 3 - 1)
        ms = sorted(menus(), key=lambda m: m[1])
        if ms:
            return ms
        mmove(200, 200)
        time.sleep(0.35)
    return ms


def menu_labels(ms):
    labels = []
    if not ms:
        return labels
    hm = u.SendMessageW(ms[0][0], 0x01E1, 0, 0)
    for i in range(u.GetMenuItemCount(hm)):
        buf = ctypes.create_unicode_buffer(160)
        u.GetMenuStringW(hm, i, buf, 160, 0x400)
        labels.append(buf.value)
    return labels


def menu_grayed(ms, needle):
    if not ms:
        return None
    hm = u.SendMessageW(ms[0][0], 0x01E1, 0, 0)
    for i in range(u.GetMenuItemCount(hm)):
        buf = ctypes.create_unicode_buffer(160)
        u.GetMenuStringW(hm, i, buf, 160, 0x400)
        if needle in buf.value:
            return bool(u.GetMenuState(hm, i, 0x400) & 1)
    return None


def menu_pick(ms, needles):
    if not ms:
        return False, None
    mh = ms[0][0]
    hm = u.SendMessageW(mh, 0x01E1, 0, 0)
    pos = None
    label = None
    for i in range(u.GetMenuItemCount(hm)):
        buf = ctypes.create_unicode_buffer(160)
        u.GetMenuStringW(hm, i, buf, 160, 0x400)
        for nd in needles:
            if nd in buf.value:
                pos, label = i, buf.value
                break
        if pos is not None:
            break
    if pos is None:
        print("DEBUG pick miss needle=", needles, "labels=", menu_labels(ms))
        return False, None
    ir = wintypes.RECT()
    u.GetMenuItemRect(mh, hm, pos, ctypes.byref(ir))
    px, py = (ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2
    mmove(px, py)
    time.sleep(0.35)
    mclick(px, py, hover=0.1)
    time.sleep(0.9)
    pump()
    return True, label


def descendants(h):
    ch = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(c, _lp):
        ch.append(c)
        return True

    u.EnumChildWindows(h, cb, 0)
    return ch


def find_dialog(pid, timeout=4.0, title=None):
    t0 = time.time()
    while time.time() - t0 < timeout:
        pump()
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(h, _lp):
            if u.IsWindowVisible(h) and cls(h) == "#32770":
                p = wintypes.DWORD()
                u.GetWindowThreadProcessId(h, ctypes.byref(p))
                if p.value == pid and (title is None or title in txt(h) or (title == "属性" and "Properties" in txt(h))):
                    found.append(h)
            return True

        u.EnumWindows(cb, 0)
        if found:
            return found[0]
        time.sleep(0.1)
    return None


def dialog_text(dlg):
    out = []
    for c in descendants(dlg):
        if cls(c) == "Static":
            t = txt(c)
            if t:
                out.append(t)
    return " | ".join(out)


def press(dlg, btn_id, timeout=4.0):
    u.PostMessageW(dlg, 0x0111, btn_id, 0)
    t0 = time.time()
    while time.time() - t0 < timeout:
        pump()
        if not u.IsWindow(dlg):
            return True
        time.sleep(0.1)
    return not u.IsWindow(dlg)


def proc_alive(name):
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/FO", "CSV", "/NH"],
                         capture_output=True, encoding="mbcs", errors="ignore").stdout
    return out.lower().count(name.lower()) > 0


def read_lines(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return [ln.strip() for ln in fh if ln.strip()]
    except FileNotFoundError:
        return None


def fnv32(s):
    h = 2166136261
    for ch in s:
        c = ord(ch)
        h ^= c & 0xFF
        h = (h * 16777619) & 0xFFFFFFFF
        h ^= (c >> 8) & 0xFF
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def ensure_focus(hwnd):
    for _ in range(3):
        u.SetForegroundWindow(hwnd)
        time.sleep(0.35)
        pump()
        if u.GetForegroundWindow() == hwnd:
            return True
        rc = wrect(hwnd)
        mmove((rc.left + rc.right) // 2, rc.top + 12)
        time.sleep(0.12)
        u.mouse_event(2, 0, 0, 0, 0)
        time.sleep(0.04)
        u.mouse_event(4, 0, 0, 0, 0)
        time.sleep(0.45)
    return u.GetForegroundWindow() == hwnd


def grab_box(box):
    return ImageGrab.grab(bbox=box, all_screens=True).convert("RGB")


def grab_bar(hwnd, fname):
    rc = wrect(hwnd)
    ImageGrab.grab(bbox=(rc.left - 20, rc.top - 26, rc.right + 20, rc.bottom + 16), all_screens=True).save(os.path.join(OUT_DIR, fname))


def magenta_count(img):
    px = img.load()
    w, h = img.size
    n = 0
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if r > 185 and b > 120 and g < 95 and r - g > 110:
                n += 1
    return n


def magenta_top(img, oy):
    px = img.load()
    w, h = img.size
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if r > 185 and b > 120 and g < 95 and r - g > 110:
                return y + oy
    return None


def amber_shift(base_img, img):
    a = base_img.load()
    b = img.load()
    w, h = base_img.size
    n = 0
    for y in range(h):
        for x in range(w):
            r0, g0, b0 = a[x, y]
            r, g, bb = b[x, y]
            if (r - bb) - (r0 - b0) >= 25 and r > 150 and bb < 100 and r - g >= 30:
                n += 1
    return n


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", ctypes.c_void_p),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HANDLE), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HANDLE),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HANDLE)]


def make_stripes(x, y, w, h):
    palette = [(236, 64, 122), (255, 112, 67), (255, 193, 7), (0, 200, 150),
               (0, 172, 230), (66, 133, 244), (156, 39, 176), (213, 0, 249)]
    hinst = k32.GetModuleHandleW(None)
    made = []
    sw = w // len(palette)
    for i, (r, g, b) in enumerate(palette):
        br = g32.CreateSolidBrush(r | (g << 8) | (b << 16))
        cn = f"TbX01Stripe{i}Class"
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = ctypes.cast(u.DefWindowProcW, ctypes.c_void_p).value
        wc.hInstance = hinst
        wc.hbrBackground = br
        wc.lpszClassName = cn
        u.RegisterClassExW(ctypes.byref(wc))
        sx = x + i * sw
        ew = sw if i < len(palette) - 1 else (x + w - sx)
        hw = u.CreateWindowExW(0x80 | 0x08000000, cn, f"TbX01Stripe{i}", 0x80000000 | 0x10000000, sx, y, ew, h, None, None, hinst, None)
        made.append((hw, br))
    return made


class FLASHWINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND), ("dwFlags", wintypes.DWORD),
                ("uCount", wintypes.UINT), ("dwTimeout", wintypes.DWORD)]


def flash_window(hwnd):
    fwi = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 0xF, 3, 0)
    return bool(u.FlashWindowEx(ctypes.byref(fwi)))


def main():
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    cc = shutil.which("clang++") or shutil.which("g++")
    if not cc:
        print("FAIL: no clang++/g++ to build dummy apps")
        return 1

    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="tidebar-x01-")
    exe_a = os.path.join(tmp, "x01_alpha.exe")
    exe_b = os.path.join(tmp, "x01_beta.exe")
    src = os.path.join(ROOT, "tools", "dummy_window.cpp")
    for out in (exe_a, exe_b):
        r = subprocess.run([cc, "-O2", "-mwindows", src, "-o", out], capture_output=True, text=True)
        if r.returncode != 0:
            print("FAIL: dummy compile failed:", r.stderr)
            shutil.rmtree(tmp, ignore_errors=True)
            return 1
    fixture_png = os.path.join(tmp, "fixture.png")
    im = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    dr.ellipse((1, 1, 30, 30), fill=(255, 0, 180, 255))
    dr.rectangle((10, 10, 21, 21), fill=(255, 255, 0, 255))
    im.save(fixture_png)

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
        for name in ("tidebar.exe", "x01_alpha.exe", "x01_beta.exe"):
            subprocess.run(["taskkill", "/F", "/IM", name], capture_output=True)
        for f in (CFG_FILE, PINS_FILE, HIDDEN_FILE):
            if os.path.exists(f):
                os.remove(f)
        if os.path.isdir(ICONS_DIR):
            for fn in os.listdir(ICONS_DIR):
                os.remove(os.path.join(ICONS_DIR, fn))

        rcw = wintypes.RECT()
        u.SystemParametersInfoW(0x0030, 0, ctypes.byref(rcw), 0)
        sw = (u.GetDpiForSystem() or 96) / 96.0
        dock_top = int(rcw.bottom - 104 * sw - 16 * sw)
        dock_bot = int(rcw.bottom - 16 * sw)
        bgw = 1400
        bgx = int((rcw.left + rcw.right - bgw) // 2)
        bgy = int(dock_top - 150)
        stripes = make_stripes(bgx, bgy, bgw, int(dock_bot + 50 - bgy))

        dx1 = int((bgx + 60) / sw)
        dy1 = int((dock_top - 240) / sw)
        dx2 = int((bgx + 760) / sw)
        dy2 = int((dock_top - 230) / sw)
        pa = subprocess.Popen([exe_a, "X01AlphaDemo", "3", str(dx1), str(dy1)])
        pb = subprocess.Popen([exe_b, "X01BetaDemo", "13", str(dx2), str(dy2)])
        dummies = [pa, pb]
        for _ in range(30):
            pump()
            time.sleep(0.04)
        time.sleep(0.8)

        tb, g_hwnd = V.start_tidebar(ROOT, ["--reset"])
        time.sleep(2.0)
        pump()
        w0, _, _, _, s = wdip(g_hwnd)
        rc = wrect(g_hwnd)
        n_total = group_n_from_width(rc.right - rc.left, s)
        check("start: both dummy apps visible on the bar", n_total >= 2, f"n_total={n_total}, barW={w0:.1f} DIP")
        idx_o = n_total - 2
        idx_x = n_total - 1
        cx_o = slot_cx(idx_o)
        cx_x = slot_cx(idx_x)
        tb_pid = tb.pid

        # ---- 1. App menu entries on slot X + 属性 sheet (identifies the slot's executable) ----
        ms = open_menu_pt(g_hwnd, cx_x)
        labels = menu_labels(ms)
        check("app menu has 更改图标…", any("更改图标" in x for x in labels), labels[:6])
        check("app menu has 重置图标 (grayed initially)", any("重置图标" in x for x in labels) and menu_grayed(ms, "重置图标") is True, labels[:6])
        check("app menu has 在 Bar 上隐藏此应用", any("隐藏此应用" in x for x in labels))
        check("app menu has 结束任务…", any("结束任务" in x for x in labels))
        check("app menu has 属性", any("属性" in x for x in labels))
        picked, label = menu_pick(ms, ["属性"])
        check("pick 属性", picked, label)
        props = find_dialog(tb_pid, 5.0, "属性")
        ptitle = txt(props) if props else ""
        check("properties sheet opens for the slot's exe", props is not None and ("alpha" in ptitle.lower() or "beta" in ptitle.lower()), ptitle)
        if props:
            time.sleep(0.3)
            grab_bar(props, "x01-properties.png")
            check("properties sheet closes on Cancel", press(props, 2), props)
        if "alpha" in ptitle.lower():
            exe_x_name, exe_o_name = "alpha", "beta"
        elif "beta" in ptitle.lower():
            exe_x_name, exe_o_name = "beta", "alpha"
        else:
            exe_x_name, exe_o_name = "alpha", "beta"
        exe_paths = {"alpha": exe_a, "beta": exe_b}
        title_of = {"alpha": "X01AlphaDemo", "beta": "X01BetaDemo"}
        path_x = exe_paths[exe_x_name]
        path_o = exe_paths[exe_o_name]

        # ---- 2. 结束任务… → 否 keeps both apps alive and the bar width unchanged ----
        ms = open_menu_pt(g_hwnd, cx_o)
        picked, label = menu_pick(ms, ["结束任务"])
        check("pick 结束任务… on slot O", picked, label)
        dlg = find_dialog(tb_pid, 4.0)
        dtext = dialog_text(dlg) if dlg else ""
        check("confirmation dialog appears", dlg is not None, dlg)
        check("dialog title is Tidebar", dlg is not None and txt(dlg) == "Tidebar", txt(dlg) if dlg else "")
        check("dialog warns about forced termination", ("结束任务" in dtext) and ("未保存" in dtext), dtext)
        if dlg:
            time.sleep(0.2)
            rc_d = wrect(dlg)
            ImageGrab.grab(bbox=(rc_d.left - 8, rc_d.top - 8, rc_d.right + 8, rc_d.bottom + 8), all_screens=True).save(os.path.join(OUT_DIR, "x01-endtask-confirm.png"))
        check("press 否 closes dialog", dlg is not None and press(dlg, 7), dlg)
        time.sleep(0.6)
        pump()
        check("否 leaves both apps alive", bool(find_title(title_of[exe_x_name])) and bool(find_title(title_of[exe_o_name])),
              (find_title(title_of[exe_x_name]), find_title(title_of[exe_o_name])))
        check("否 leaves bar width unchanged", abs(wdip(g_hwnd)[0] - w0) < 1.5, (w0, wdip(g_hwnd)[0]))

        # ---- 3. Custom .png icon via the system file dialog ----
        ms = open_menu_pt(g_hwnd, cx_x)
        picked, label = menu_pick(ms, ["更改图标"])
        check("pick 更改图标…", picked, label)
        dlg = find_dialog(tb_pid, 4.0)
        check("更改图标… opens file dialog", dlg is not None, dlg)
        if dlg is not None:
            kids = descendants(dlg)
            edits = [c for c in kids if cls(c) == "Edit" and u.IsWindowVisible(c)]
            target = None
            for c in edits:
                if u.GetDlgCtrlID(c) in (1152, 1148):
                    target = c
                    break
            if target is None and edits:
                target = edits[-1]
            if target is not None:
                tbuf = ctypes.create_unicode_buffer(fixture_png)
                u.SendMessageW(target, 0x000C, 0, ctypes.cast(tbuf, ctypes.c_void_p).value)
                time.sleep(0.2)
                btn = None
                for c in kids:
                    if cls(c) == "Button" and u.GetDlgCtrlID(c) == 1 and u.IsWindowVisible(c):
                        btn = c
                        break
                if btn is not None:
                    u.PostMessageW(btn, 0x00F5, 0, 0)
                else:
                    u.PostMessageW(dlg, 0x0111, 1, 0)
                gone = False
                t1 = time.time()
                while time.time() - t1 < 3.0:
                    if not u.IsWindow(dlg) or not u.IsWindowVisible(dlg):
                        gone = True
                        break
                    time.sleep(0.1)
                check("file dialog accepted fixture.png", gone, "edit=%s" % (target is not None))
        time.sleep(0.8)
        pump()
        srcs = []
        if os.path.isdir(ICONS_DIR):
            for fn in os.listdir(ICONS_DIR):
                if fn.endswith(".src"):
                    with open(os.path.join(ICONS_DIR, fn), "r", encoding="utf-8") as fh:
                        srcs.append((fn, fh.read().strip()))
        check("icons/<hash>.src stores fixture.png", any(os.path.normcase(v) == os.path.normcase(fixture_png) for _, v in srcs), srcs)
        ms = open_menu_pt(g_hwnd, cx_x)
        check("重置图标 enabled after custom icon", menu_grayed(ms, "重置图标") is False)
        close_menu()
        mmove(200, 200)
        time.sleep(0.9)
        pump()
        rc = settle_bar(g_hwnd)
        s = scale_of(g_hwnd)
        abs_x = rc.left + cx_x * s
        probe = (int(abs_x - 60), int(rc.top - 30), int(abs_x + 60), int(rc.bottom + 4))
        base_icon = grab_box(probe)
        mcount = magenta_count(base_icon)
        check("PNG custom icon decodes and renders (magenta pixels in slot X)", mcount > 200, mcount)
        grab_bar(g_hwnd, "x01-png-icon.png")

        # ---- 4. Launch/activation bounce on an unfocused slot ----
        hwnd_x = find_title(title_of[exe_x_name])[0] if find_title(title_of[exe_x_name]) else 0
        hwnd_o = find_title(title_of[exe_o_name])[0] if find_title(title_of[exe_o_name]) else 0
        check("dummy window handles resolved", bool(hwnd_x) and bool(hwnd_o), (hwnd_x, hwnd_o))
        check("slot O takes foreground before bounce", ensure_focus(hwnd_o) and u.GetForegroundWindow() != hwnd_x, u.GetForegroundWindow())
        x_click = abs_x
        y_click = rc.top + 58 * s
        mmove(x_click, y_click)
        time.sleep(1.1)
        pump()
        rest_img = grab_box(probe)
        rest_top = magenta_top(rest_img, probe[1])
        check("resting custom icon found for bounce baseline", rest_top is not None, rest_top)
        u.mouse_event(2, 0, 0, 0, 0)
        time.sleep(0.03)
        u.mouse_event(4, 0, 0, 0, 0)
        tops = []
        best = None
        t_click = time.time()
        while time.time() - t_click < 1.3:
            pump()
            img = grab_box(probe)
            tt = magenta_top(img, probe[1])
            if tt is not None:
                tops.append(tt)
                if best is None or tt < best[0]:
                    best = (tt, img.copy())
        activated = wait_for(lambda: u.GetForegroundWindow() == hwnd_x, 3.0)
        check("clicking the unfocused slot activates its window", activated, u.GetForegroundWindow())
        min_top = min(tops) if tops else None
        lift = (rest_top - min_top) if (rest_top is not None and min_top is not None) else 0
        check("launch bounce lifts the icon (>= 6 px)", lift >= 6, dict(rest=rest_top, min=min_top, lift=lift, frames=tops[:12]))
        if best is not None:
            best[1].save(os.path.join(OUT_DIR, "x01-bounce.png"))
        time.sleep(0.6)
        pump()
        after_img = grab_box(probe)
        after_top = magenta_top(after_img, probe[1])
        check("icon settles back after bounce", after_top is not None and rest_top is not None and abs(after_top - rest_top) <= 4, (rest_top, after_top))

        # ---- 5. HSHELL_FLASH amber attention highlight ----
        mmove(200, 200)
        time.sleep(0.9)
        pump()
        check("slot O back in foreground before flash", ensure_focus(hwnd_o) and u.GetForegroundWindow() != hwnd_x, u.GetForegroundWindow())
        mmove(200, 200)
        time.sleep(0.5)
        rc = settle_bar(g_hwnd)
        s = scale_of(g_hwnd)
        flash_box = (int(rc.left + (cx_x - 47.5) * s), rc.top, int(rc.left + (cx_x + 47.5) * s), rc.bottom)
        base_flash = grab_box(flash_box)
        ok_flash = flash_window(hwnd_x)
        time.sleep(0.6)
        pump()
        pump()
        time.sleep(0.5)
        flash_img = grab_box(flash_box)
        delta = amber_shift(base_flash, flash_img)
        check("HSHELL_FLASH lights amber on the flashing app slot", ok_flash and delta >= 120, dict(delta=delta, call=ok_flash))
        grab_bar(g_hwnd, "x01-flash.png")
        check("flashing window can take focus via SetForegroundWindow", ensure_focus(hwnd_x), u.GetForegroundWindow())
        time.sleep(0.4)
        pump()
        clear_delta = amber_shift(base_flash, grab_box(flash_box))
        check("amber highlight clears when the window gains focus (<= 30 px)", clear_delta <= 30, clear_delta)

        # ---- 6. Hide app O from the bar; survives restart; reset icon persists across restart ----
        mmove(200, 200)
        time.sleep(0.6)
        ms = open_menu_pt(g_hwnd, cx_o)
        picked, label = menu_pick(ms, ["隐藏此应用"])
        check("click 在 Bar 上隐藏此应用 on slot O", picked, label)
        ok = wait_for(lambda: abs(wdip(g_hwnd)[0] - (w0 - 52.0)) < 2.5, 3.0)
        w1 = round(wdip(g_hwnd)[0], 1)
        hid = read_lines(HIDDEN_FILE) or []
        check("bar narrows by one slot after hide (52 DIP)", ok, (round(w0, 1), w1))
        # Group keys (and so hidden.txt / icons sidecars) hash the lowercased exe path (win/win_enum.cpp group_key_for).
        key_o = path_o.lower()
        check("hidden.txt records slot O's key hash", len(hid) == 1 and int(hid[0]) == fnv32(key_o), (hid, fnv32(key_o)))
        check("hidden app process stays alive", bool(find_title(title_of[exe_o_name])), exe_o_name)

        V.close_tidebar(tb, g_hwnd)
        tb = None
        time.sleep(0.5)
        tb, g_hwnd = V.start_tidebar(ROOT, ["--reset"])
        time.sleep(2.0)
        pump()
        w1b = round(wdip(g_hwnd)[0], 1)
        check("hidden app stays hidden after restart", abs(w1b - w1) < 2.5, (w1, w1b))
        ms = open_menu_pt(g_hwnd, slot_cx(0))
        check("custom icon survived restart (重置图标 enabled)", menu_grayed(ms, "重置图标") is False, menu_labels(ms)[:6])
        picked, label = menu_pick(ms, ["重置图标"])
        check("click 重置图标", picked, label)
        ok = wait_for(lambda: not (os.path.isdir(ICONS_DIR) and any(f.endswith(".src") for f in os.listdir(ICONS_DIR))), 2.5)
        check("reset icon deletes icons/<hash>.src", ok, os.listdir(ICONS_DIR) if os.path.isdir(ICONS_DIR) else None)
        time.sleep(0.5)
        pump()
        ms = open_menu_pt(g_hwnd, slot_cx(0))
        check("重置图标 grayed again after reset", menu_grayed(ms, "重置图标") is True)
        close_menu()

        # ---- 7. Dock menu restores the hidden app ----
        wcur, _, _, _, s = wdip(g_hwnd)
        # E-01: the system-info capsule (156 DIP + 16 gap) now trails the desk button.
        desk_cx = wcur - 40.0 - 28.0 - 16.0 - 156.0
        ms = []
        for _ in range(4):
            ms = open_menu_pt(g_hwnd, desk_cx)
            if ms:
                break
        labels = menu_labels(ms)
        check("dock menu lists 恢复隐藏的应用 (1)", any("恢复隐藏的应用 (1)" in x for x in labels), labels[:8])
        picked, label = menu_pick(ms, ["恢复隐藏的应用"])
        check("click 恢复隐藏的应用", picked, label)
        ok = wait_for(lambda: abs(wdip(g_hwnd)[0] - w0) < 2.5, 3.0)
        check("bar returns to two slots after restore", ok, round(wdip(g_hwnd)[0], 1))
        check("hidden.txt cleared", len(read_lines(HIDDEN_FILE) or []) == 0, read_lines(HIDDEN_FILE))

        # ---- 8. 结束任务… → 是 terminates the target process and drops its slot ----
        mmove(200, 200)
        time.sleep(0.8)
        pump()
        ms = open_menu_pt(g_hwnd, slot_cx(1))
        picked, label = menu_pick(ms, ["结束任务"])
        check("pick 结束任务… (second time)", picked, label)
        dlg = find_dialog(tb.pid, 4.0)
        dtext = dialog_text(dlg) if dlg else ""
        check("second confirmation dialog appears", dlg is not None, dlg)
        target = "x01_alpha.exe" if "x01_alpha.exe" in dtext else ("x01_beta.exe" if "x01_beta.exe" in dtext else "")
        check("dialog names the target exe", target != "", dtext)
        check("press 是 closes dialog", dlg is not None and press(dlg, 6), dlg)
        gone_proc = wait_for(lambda: target != "" and not proc_alive(target), 3.5)
        check("target process terminated after 是", gone_proc, target)
        time.sleep(0.8)
        pump()
        w2 = wdip(g_hwnd)[0]
        check("bar loses the killed app's slot (>= 20 DIP narrower)", w2 < w0 - 20.0, (round(w0, 1), round(w2, 1)))
        other = "x01_beta.exe" if target == "x01_alpha.exe" else "x01_alpha.exe"
        check("other app untouched", other != "" and proc_alive(other), other)
    except Exception as exc:
        check("verify_x01_exception", False, repr(exc))
    finally:
        close_menu()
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
        for name in ("tidebar.exe", "x01_alpha.exe", "x01_beta.exe"):
            subprocess.run(["taskkill", "/F", "/IM", name], capture_output=True)
        for hw, br in stripes:
            if u.IsWindow(hw):
                u.DestroyWindow(hw)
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
