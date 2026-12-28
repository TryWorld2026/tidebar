#!/usr/bin/env python3
"""Unattended showcase capture for Tidebar: polished PNG screenshots + motion GIFs.

Runs the real dist/tidebar.exe over a generated dark glass-friendly wallpaper with four
throwaway Win32 dummy apps (tools/dummy_window.cpp -> Notepad / Explorer / Music / Calendar),
then captures, waits for animations/drawing to settle and crops the window with a little
backdrop padding:

  bar-rest.png, bar-hover.png
  home-panel.png, quick-panel.png, start-panel.png, clipboard-panel.png, media-panel.png,
  ai-panel.png                     (menu item missing in the current build -> SKIP, not FAIL)
  alt-tab.png                      (TIDEBAR_TEST_KEYS=1 key injection; failure -> SKIP)
  panel-spring.gif                 (only when opening a panel shows spring intermediate frames)
  tidebar-showcase.gif             (bar hover magnification / live-preview tour, always produced)

Isolation: %APPDATA%\\Tidebar and %LOCALAPPDATA%\\Tidebar (notes/screentime) are backed up,
replaced by a clean --reset profile with TIDEBAR_NO_IMPORT=1,
TIDEBAR_TEST_CLASS=DockProbeWindowClass, TIDEBAR_TEST_KEYS=1, and restored in finally. Only this
worktree's own dist/tidebar.exe instances and our dummy processes are cleaned up; other Tidebar
instances (single-instance mutex) are never taskkilled. The script does not build Tidebar:
dist/tidebar.exe must already exist.

Examples:
  python tools/capture-showcase.py                     # full tour, ~35-60 s
  python tools/capture-showcase.py --fast              # shorter waits, fewer GIF frames
  python tools/capture-showcase.py --only home,quick,gif
  python tools/capture-showcase.py --out docs/verify/showcase --only bar,alt-tab
"""

import argparse
import ctypes
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from ctypes import wintypes

try:
    from PIL import Image, ImageGrab
except ImportError as _pil_err:  # pragma: no cover - environment guard
    print("FAIL: Pillow is required (pip install pillow):", _pil_err)
    sys.exit(1)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "dist", "tidebar.exe")
DEFAULT_OUT = os.path.join(ROOT, "docs", "verify", "showcase")
CFG_DIR = os.path.join(os.environ.get("APPDATA", ""), "Tidebar")
LOCAL_DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Tidebar")  # notes / screentime
DUMMY_SRC = os.path.join(ROOT, "tools", "mock_app.cpp")

# Reuse the tested automation helpers from the verify suites (no GUI is touched at import time).
_x02_spec = importlib.util.spec_from_file_location("tb_showcase_x02", os.path.join(ROOT, "tools", "verify-x02.py"))
Q = importlib.util.module_from_spec(_x02_spec)
_x02_spec.loader.exec_module(Q)
X = Q.X
V = X.V
u = X.u

_sw_spec = importlib.util.spec_from_file_location("tb_showcase_switcher", os.path.join(ROOT, "tools", "verify-switcher.py"))
S = importlib.util.module_from_spec(_sw_spec)
_sw_spec.loader.exec_module(S)

g32 = ctypes.windll.gdi32
k32 = ctypes.windll.kernel32
u.SetProcessDPIAware()

# ---- layout.blood defaults mirrored (DIP) ----
PAD_X, PAD_Y, PILL_H, GAP = 40.0, 30.0, 56.0, 16.0
CLOCK_W, DESK_W, SYS_W = 132.0, 56.0, 156.0
PITCH = 52.0
PANEL_SUBMENU = "面板与工具"

# Friendly dummy app windows (title, shell32 icon index); each runs from its own exe copy so the
# dock shows four separate app slots.
APPS = [
    ("Notepad", 3),
    ("Explorer", 13),
    ("Music", 12),
    ("Calendar", 44),
]

# scene key -> (output file, submenu label needles in preference order, human label)
PANEL_SCENES = {
    "home-panel": ("home-panel.png", ["主页"], "主页 / 待办与便签"),
    "quick-panel": ("quick-panel.png", ["快捷设置"], "快捷设置"),
    "start-panel": ("start-panel.png", ["开始菜单"], "开始菜单"),
    "clipboard-panel": ("clipboard-panel.png", ["剪贴板历史", "剪贴板"], "剪贴板历史"),
    "media-panel": ("media-panel.png", ["媒体控制"], "媒体控制"),
    "ai-panel": ("ai-panel.png", ["AI 用量"], "AI 用量"),
}
SCENE_KEYS = [
    "bar-rest", "bar-hover", "home-panel", "quick-panel", "start-panel",
    "clipboard-panel", "media-panel", "ai-panel", "alt-tab", "gif",
]
ALIASES = {
    "bar": ["bar-rest", "bar-hover"],
    "panels": list(PANEL_SCENES.keys()),
    "panel": list(PANEL_SCENES.keys()),
    "gif": ["gif"],
    "all": list(SCENE_KEYS),
}

RESULTS = []
g_hwnd = 0

# ---- ctypes prototypes ----
u.GetSystemMetrics.argtypes = [ctypes.c_int]
u.GetSystemMetrics.restype = ctypes.c_int
u.GetDpiForSystem.restype = ctypes.c_uint
u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
u.GetWindowThreadProcessId.restype = wintypes.DWORD
u.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
u.SystemParametersInfoW.restype = wintypes.BOOL
u.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
u.CreateWindowExW.restype = wintypes.HWND
u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
u.SetWindowPos.restype = wintypes.BOOL
u.DestroyWindow.argtypes = [wintypes.HWND]
u.DestroyWindow.restype = wintypes.BOOL
u.IsWindow.argtypes = [wintypes.HWND]
u.IsWindow.restype = wintypes.BOOL
u.IsWindowVisible.argtypes = [wintypes.HWND]
u.IsWindowVisible.restype = wintypes.BOOL
u.SetForegroundWindow.argtypes = [wintypes.HWND]
u.SetForegroundWindow.restype = wintypes.BOOL
u.GetDC.argtypes = [wintypes.HWND]
u.GetDC.restype = wintypes.HDC
u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
u.ReleaseDC.restype = ctypes.c_int
u.UpdateWindow.argtypes = [wintypes.HWND]
u.UpdateWindow.restype = wintypes.BOOL

g32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
g32.CreateDIBSection.restype = wintypes.HBITMAP
g32.DeleteObject.argtypes = [wintypes.HANDLE]
g32.DeleteObject.restype = wintypes.BOOL
k32.GetModuleHandleW.argtypes = [wintypes.HMODULE]
k32.GetModuleHandleW.restype = wintypes.HMODULE

SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x0001, 0x0002, 0x0004, 0x0010, 0x0040
WS_POPUP, WS_VISIBLE, SS_BITMAP, SS_CENTERIMAGE = 0x80000000, 0x10000000, 0x000E, 0x0200
WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x00000080, 0x08000000
STM_SETIMAGE = 0x0402  # WM_USER + 2


ADAPTIVE = getattr(getattr(Image, "Palette", Image), "ADAPTIVE", getattr(Image, "ADAPTIVE", 1))
RESAMPLE_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", getattr(Image, "LANCZOS", 1))
RESAMPLE_BICUBIC = getattr(getattr(Image, "Resampling", Image), "BICUBIC", getattr(Image, "BICUBIC", 3))


# ---------------------------------------------------------------------------------------------
# Small Win32 / timing helpers
# ---------------------------------------------------------------------------------------------
def wrect(hwnd):
    rc = X.wrect(hwnd)
    return (int(rc.left), int(rc.top), int(rc.right), int(rc.bottom))


def win_dip(hwnd):
    l, t, r, b = wrect(hwnd)
    s = X.scale_of(hwnd) or 1.0
    return (r - l) / s, (b - t) / s, l, t, r, b, s


def screen_bounds():
    sl, st = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
    return (sl, st, sl + u.GetSystemMetrics(78), st + u.GetSystemMetrics(79))


def work_area_rect():
    rc = wintypes.RECT()
    u.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc), 0)
    return int(rc.left), int(rc.top), int(rc.right), int(rc.bottom)


def clamp_box(box):
    sl, st, sr, sb = screen_bounds()
    x0 = max(sl, int(round(box[0])))
    y0 = max(st, int(round(box[1])))
    x1 = min(sr, int(round(box[2])))
    y1 = min(sb, int(round(box[3])))
    if x1 - x0 < 2 or y1 - y0 < 2:
        raise RuntimeError(f"invalid capture box {box} -> {(x0, y0, x1, y1)}")
    return (x0, y0, x1, y1)


def grab_box(box):
    return ImageGrab.grab(bbox=clamp_box(box), all_screens=True).convert("RGB")


def grab_window(pad=22, rect=None):
    l, t, r, b = rect if rect else wrect(g_hwnd)
    t = max(0, t)
    return grab_box((l - pad, max(0, t - pad), r + pad, b + pad))


def key_tap(vk, hold=0.04, gap=0.12):
    scan = u.MapVirtualKeyW(vk, 0) & 0xFF
    u.keybd_event(vk, scan, 0, 0)
    time.sleep(hold)
    u.keybd_event(vk, scan, 2, 0)
    time.sleep(gap)


def wait_rect_stable(hwnd, timeout=2.0, step=0.06, need=3):
    t0 = time.time()
    prev = None
    same = 0
    last = wrect(hwnd)
    while time.time() - t0 < timeout:
        X.pump()
        cur = wrect(hwnd)
        last = cur
        if cur == prev:
            same += 1
            if same >= need:
                return True, cur
        else:
            prev = cur
            same = 1
        time.sleep(step)
    return False, last


def wait_until_bar(timeout=2.0):
    if not g_hwnd or not u.IsWindow(g_hwnd):
        return False
    t0 = time.time()
    while time.time() - t0 < timeout:
        X.pump()
        if win_dip(g_hwnd)[1] < 180.0:
            left = max(0.08, min(0.5, timeout - (time.time() - t0)))
            ok, _ = wait_rect_stable(g_hwnd, timeout=left, step=0.05, need=2)
            if ok and win_dip(g_hwnd)[1] < 180.0:
                return True
        time.sleep(0.04)
    return False


def wait_panel_open(ctx, timeout=3.5):
    t0 = time.time()
    while time.time() - t0 < timeout:
        X.pump()
        if win_dip(g_hwnd)[1] > 190.0:
            break
        time.sleep(0.04)
    else:
        return False, win_dip(g_hwnd)[:2]
    ok, _ = wait_rect_stable(g_hwnd, timeout=3.0, step=ctx.step, need=ctx.need)
    w, h = win_dip(g_hwnd)[:2]
    return ok and h > 190.0, (w, h)


def slot_count_guess():
    """Approximate visible app slots from the bar width (default tier)."""
    w_dip = win_dip(g_hwnd)[0]
    bar_w = w_dip - 2.0 * PAD_X
    rest = 99.0 + GAP + CLOCK_W + GAP + DESK_W + GAP + SYS_W
    return max(0, min(14, int(round((bar_w - rest) / PITCH))))


def clock_center_x(win_w_dip):
    """Window-local DIP x of the clock island centre (right-click here opens the dock menu)."""
    return win_w_dip - (PAD_X + SYS_W + GAP + DESK_W + GAP + CLOCK_W * 0.5)


# ---------------------------------------------------------------------------------------------
# Wallpaper backdrop (generated dark abstract gradient shown behind the glass bar/panels)
# ---------------------------------------------------------------------------------------------
def build_wallpaper(w, h):
    """Soft dark indigo wallpaper with three low-key glows; rendered small, then upscaled."""
    lw, lh = max(2, w // 8), max(2, h // 8)
    im = Image.new("RGB", (lw, lh))
    px = im.load()
    tl, tr, bl, br = (16, 14, 44), (32, 18, 62), (18, 22, 52), (46, 22, 56)
    glows = [
        (0.24, 0.24, 0.42, 118, 62, 210, 0.95),
        (0.86, 0.20, 0.38, 214, 68, 150, 0.92),
        (0.88, 0.86, 0.40, 232, 132, 78, 0.88),
        (0.18, 0.88, 0.38, 52, 116, 196, 0.75),
    ]
    gm = float(max(lw, lh))
    glow_px = [(gx * lw, gy * lh, gr * gm, dr, dg, db, amt) for gx, gy, gr, dr, dg, db, amt in glows]
    for y in range(lh):
        fy = y / float(lh - 1)
        r0 = tl[0] + (bl[0] - tl[0]) * fy
        g0 = tl[1] + (bl[1] - tl[1]) * fy
        b0 = tl[2] + (bl[2] - tl[2]) * fy
        drx = (tr[0] - tl[0]) + (br[0] - tr[0] - bl[0] + tl[0]) * fy
        dgx = (tr[1] - tl[1]) + (br[1] - tr[1] - bl[1] + tl[1]) * fy
        dbx = (tr[2] - tl[2]) + (br[2] - tr[2] - bl[2] + tl[2]) * fy
        for x in range(lw):
            fx = x / float(lw - 1)
            r = r0 + drx * fx
            g = g0 + dgx * fx
            b = b0 + dbx * fx
            for gpx, gpy, grad, dr, dg, db, amt in glow_px:
                d = ((x - gpx) ** 2 + (y - gpy) ** 2) ** 0.5 / grad
                if d < 1.0:
                    f = (1.0 - d)
                    f = f * f * amt
                    r += dr * f
                    g += dg * f
                    b += db * f
            px[x, y] = (min(255, int(r)), min(255, int(g)), min(255, int(b)))
    return im.resize((w, h), RESAMPLE_BICUBIC)


class BitmapInfoHeader(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD),
    ]


class BitmapInfo(ctypes.Structure):
    _fields_ = [("bmiHeader", BitmapInfoHeader), ("bmiColors", wintypes.DWORD * 3)]


class Backdrop:
    """Full-screen wallpaper window placed under the topmost dock; restores itself if covered."""

    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h
        self.hwnd = 0
        self.hbmp = 0
        self.fallback = None

    def create(self):
        try:
            im = build_wallpaper(self.w, self.h)
            raw = im.tobytes("raw", "BGRX")
            bi = BitmapInfo()
            bi.bmiHeader.biSize = ctypes.sizeof(BitmapInfoHeader)
            bi.bmiHeader.biWidth = self.w
            bi.bmiHeader.biHeight = -self.h  # top-down DIB
            bi.bmiHeader.biPlanes = 1
            bi.bmiHeader.biBitCount = 32
            bi.bmiHeader.biCompression = 0  # BI_RGB
            bi.bmiHeader.biSizeImage = len(raw)
            hdc = u.GetDC(None)
            bits = ctypes.c_void_p()
            hbmp = g32.CreateDIBSection(hdc, ctypes.byref(bi), 0, ctypes.byref(bits), None, 0)
            u.ReleaseDC(None, hdc)
            if not hbmp or not bits.value:
                raise RuntimeError("CreateDIBSection failed")
            self.hbmp = hbmp
            ctypes.memmove(bits, raw, len(raw))
            hinst = k32.GetModuleHandleW(None)
            hwnd = u.CreateWindowExW(
                WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, "STATIC", "TidebarShowcaseWallpaper",
                WS_POPUP | WS_VISIBLE | SS_BITMAP | SS_CENTERIMAGE,
                self.x, self.y, self.w, self.h, None, None, hinst, None,
            )
            if not hwnd:
                raise RuntimeError("CreateWindowExW STATIC failed")
            u.SendMessageW(hwnd, STM_SETIMAGE, 0, hbmp)
            u.SetWindowPos(hwnd, None, self.x, self.y, self.w, self.h,
                           SWP_NOACTIVATE | SWP_SHOWWINDOW)
            u.UpdateWindow(hwnd)
            X.pump()
            self.hwnd = hwnd
            return True
        except Exception as exc:
            print(f"INFO wallpaper bitmap failed ({exc!r}); using a solid dark backdrop")
            try:
                self.fallback = V.make_solid_bg("TidebarShowcaseBgClass", (24, 20, 48), self.x, self.y, self.w, self.h)
                self.hwnd = self.fallback[0]
                return True
            except Exception as exc2:
                print(f"INFO backdrop unavailable ({exc2!r}); screenshots use the desktop behind")
                return False

    def raise_(self):
        if self.hwnd and u.IsWindow(self.hwnd):
            # Sit directly below Tidebar's HWND in Z-order (above every other topmost/normal window).
            anchor = g_hwnd if (g_hwnd and u.IsWindow(g_hwnd)) else None
            u.SetWindowPos(self.hwnd, anchor, self.x, self.y, self.w, self.h,
                           SWP_NOACTIVATE | SWP_SHOWWINDOW)

    def destroy(self):
        if self.fallback is not None:
            try:
                V.destroy_solid_bg(self.fallback[0], self.fallback[1])
            except Exception:
                pass
            self.fallback = None
            self.hwnd = 0
        if self.hwnd and u.IsWindow(self.hwnd):
            try:
                u.DestroyWindow(self.hwnd)
            except Exception:
                pass
        self.hwnd = 0
        if self.hbmp:
            try:
                g32.DeleteObject(self.hbmp)
            except Exception:
                pass
            self.hbmp = 0


# ---------------------------------------------------------------------------------------------
# Dock menu / panel automation
# ---------------------------------------------------------------------------------------------
def hmenu_of(m):
    return u.SendMessageW(m, 0x01E1, 0, 0)


def item_labels(hm):
    out = []
    for i in range(u.GetMenuItemCount(hm)):
        buf = ctypes.create_unicode_buffer(160)
        u.GetMenuStringW(hm, i, buf, 160, 0x400)
        out.append(buf.value)
    return out


def hover_submenu(ms, parent):
    if not ms:
        return None, []
    ph = ms[0][0]
    hm = hmenu_of(ph)
    labels = item_labels(hm)
    idx = None
    for i, lab in enumerate(labels):
        if parent in lab:
            idx = i
            break
    if idx is None:
        return None, []
    ir = wintypes.RECT()
    u.GetMenuItemRect(ph, hm, idx, ctypes.byref(ir))
    X.mmove((ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2)
    deadline = time.time() + 1.8
    while time.time() < deadline:
        X.pump()
        for m in X.menus():
            if m[0] == ph:
                continue
            labs = item_labels(hmenu_of(m[0]))
            if labs and any(parent not in l for l in labs):
                return m, labs
        time.sleep(0.06)
    return None, []


def match_label(labels, needles):
    for nd in needles:
        for i, lab in enumerate(labels):
            if lab == nd or lab.startswith(nd):
                return i
    for nd in needles:
        for i, lab in enumerate(labels):
            if nd in lab:
                return i
    return None


def prepare_panel_click(ctx, needles, attempts=2):
    """Open the dock menu on the clock island -> 面板与工具 -> hover the matching item.

    Returns {"ok": True, px, py, label} on success, {"ok": False, "skip": True} when the item is
    absent from the submenu, or {"ok": False, "skip": False} when the menu could not be opened.
    """
    for _ in range(attempts):
        X.close_menu()
        V.park_mouse()
        time.sleep(0.12 if ctx.fast else 0.2)
        w_dip = win_dip(g_hwnd)[0]
        ms = X.open_menu_pt(g_hwnd, clock_center_x(w_dip), 58.0)
        if not ms:
            X.close_menu()
            time.sleep(0.15)
            continue
        labels = X.menu_labels(ms)
        if not any(PANEL_SUBMENU in lab for lab in labels):
            X.close_menu()
            time.sleep(0.15)
            continue
        sm, labs = hover_submenu(ms, PANEL_SUBMENU)
        if sm is None:
            X.close_menu()
            time.sleep(0.15)
            continue
        pos = match_label(labs, needles)
        if pos is None:
            X.close_menu()
            return {"ok": False, "skip": True, "labels": labs}
        hm = hmenu_of(sm[0])
        ir = wintypes.RECT()
        u.GetMenuItemRect(sm[0], hm, pos, ctypes.byref(ir))
        px, py = (ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2
        if ir.right <= ir.left or ir.bottom <= ir.top:
            # Rare: item rect not ready. Estimate from the submenu window rect.
            for m in X.menus():
                if m[0] == sm[0]:
                    px = (m[1] + m[3]) // 2
                    py = int(m[2] + (pos + 1.5) * 24)
                    break
        X.mmove(px, py)
        time.sleep(0.18 if ctx.fast else 0.28)
        return {"ok": True, "px": px, "py": py, "label": labs[pos]}
    return {"ok": False, "skip": False, "labels": []}


def click_item(prep):
    X.mmove(prep["px"], prep["py"])
    time.sleep(0.05)
    u.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.04)
    u.mouse_event(0x0004, 0, 0, 0, 0)


def open_panel_for_capture(ctx, needles):
    prep = prepare_panel_click(ctx, needles)
    if not prep["ok"]:
        if prep.get("skip"):
            return "skip", f"menu item matching {needles[0]!r} not listed under {PANEL_SUBMENU}"
        return "fail", "dock menu / 面板与工具 submenu did not open"
    click_item(prep)
    return "ok", prep["label"]


def close_panel(ctx):
    """Esc, then click a neutral spot in the bar's left padding (mirrors verify-panels)."""
    key_tap(0x1B)
    time.sleep(0.5)
    if wait_until_bar(0.8):
        return True
    w, h = win_dip(g_hwnd)[:2]
    if h > 180.0:
        bar_y = h - PAD_Y - PILL_H * 0.5
        ox = max(12.0, (w - 376.0) * 0.5)
        V.click_dock(g_hwnd, ox + 8.0, bar_y)
        time.sleep(0.6)
        if wait_until_bar(1.2):
            return True
    key_tap(0x1B)
    return wait_until_bar(1.2)


def ensure_bar_idle(ctx):
    X.close_menu()
    V.park_mouse()
    if wait_until_bar(0.5):
        return True, win_dip(g_hwnd)[:2]
    key_tap(0x1B)
    if wait_until_bar(1.2):
        return True, win_dip(g_hwnd)[:2]
    w, h = win_dip(g_hwnd)[:2]
    if h > 180.0:
        V.click_dock(g_hwnd, 48.0, h - PAD_Y - PILL_H * 0.5)
        if wait_until_bar(1.2):
            return True, win_dip(g_hwnd)[:2]
    return False, win_dip(g_hwnd)[:2]


def recover_to_bar(ctx):
    try:
        X.close_menu()
    except Exception:
        pass
    try:
        S.key_up(S.VK_MENU)
        S.key_up(S.VK_SHIFT)
    except Exception:
        pass
    try:
        V.park_mouse()
    except Exception:
        pass
    if g_hwnd and u.IsWindow(g_hwnd):
        if win_dip(g_hwnd)[1] > 180.0:
            key_tap(0x1B)
            time.sleep(0.25)
        if not wait_until_bar(1.0):
            w, h = win_dip(g_hwnd)[:2]
            if h > 180.0:
                try:
                    V.click_dock(g_hwnd, 48.0, h - PAD_Y - PILL_H * 0.5)
                except Exception:
                    pass
            wait_until_bar(1.2)
    if ctx.backdrop is not None:
        try:
            ctx.backdrop.raise_()
        except Exception:
            pass


# ---------------------------------------------------------------------------------------------
# GIF helpers
# ---------------------------------------------------------------------------------------------
def fit_width(im, max_w):
    w, h = im.size
    if w <= max_w:
        return im
    nh = max(1, int(round(h * max_w / float(w))))
    return im.resize((max_w, nh), RESAMPLE_LANCZOS)


def save_gif(frames, path, duration=80, max_width=1100, max_frames=24):
    """Save RGB frames as a looping GIF; shrinks width/frames if the file is still > 9 MB."""
    if not frames:
        return 0, (0, 0)
    attempts = [(max_width, max_frames), (min(max_width, 960), 16), (min(max_width, 800), 14)]
    size = 0
    dims = frames[0].size
    for w_cap, f_cap in attempts:
        use = frames
        if len(use) > f_cap:
            if f_cap <= 1:
                idxs = [0]
            else:
                idxs = sorted({int(round(i * (len(frames) - 1) / float(f_cap - 1))) for i in range(f_cap)})
            use = [frames[i] for i in idxs]
        use = [fit_width(f, w_cap) for f in use]
        dims = use[0].size
        try:
            # Build one palette from a contact sheet of all frames so colours stay stable across
            # the loop (a palette taken from a single frame collapses moving detail to one colour).
            tw = 96
            thumbs = [fit_width(f, tw) for f in use]
            th = max(t.size[1] for t in thumbs)
            cols = min(6, len(thumbs))
            rows = (len(thumbs) + cols - 1) // cols
            sheet = Image.new("RGB", (tw * cols, th * rows), (0, 0, 0))
            for i, t in enumerate(thumbs):
                sheet.paste(t, ((i % cols) * tw, (i // cols) * th))
            ref = sheet.convert("P", palette=ADAPTIVE, colors=256)
            pal = [f.quantize(palette=ref) for f in use]
        except Exception:
            pal = [f.convert("P", palette=ADAPTIVE, colors=256) for f in use]
        pal[0].save(path, save_all=True, append_images=pal[1:], duration=duration, loop=0, optimize=True)
        size = os.path.getsize(path)
        if size <= 9 * 1024 * 1024:
            break
    return size, dims


# ---------------------------------------------------------------------------------------------
# Scenes
# ---------------------------------------------------------------------------------------------
def record(name, status, detail=""):
    RESULTS.append((name, status, detail))
    line = f"[{status}] {name}"
    if detail:
        line += f" :: {detail}"
    print(line)


def scene_bar_rest(ctx):
    ok, dims = ensure_bar_idle(ctx)
    if not ok:
        return "FAIL", f"bar not idle: {dims[0]:.1f}x{dims[1]:.1f} DIP"
    time.sleep(0.08)
    X.pump()
    im = grab_window(28)
    path = os.path.join(ctx.out_dir, "bar-rest.png")
    im.save(path)
    return "PASS", f"bar-rest.png {im.size[0]}x{im.size[1]} ({dims[0]:.0f}x{dims[1]:.0f} DIP)"


def scene_bar_hover(ctx):
    ok, dims = ensure_bar_idle(ctx)
    if not ok:
        return "FAIL", f"bar not idle before hover: {dims[0]:.1f}x{dims[1]:.1f} DIP"
    l, t, r, b = wrect(g_hwnd)
    s = X.scale_of(g_hwnd) or 1.0
    n = slot_count_guess()
    idx = 1 if n >= 2 else 0
    X.mmove(l + (115.5 + PITCH * idx) * s, t + 58.0 * s)
    time.sleep(0.18 if ctx.fast else 0.21)  # before the 320 ms hover-preview dwell
    X.pump()
    im = grab_window(32, rect=(l, t, r, b))
    V.park_mouse()
    path = os.path.join(ctx.out_dir, "bar-hover.png")
    im.save(path)
    time.sleep(0.12)
    return "PASS", f"bar-hover.png {im.size[0]}x{im.size[1]} hover=slot{idx} (detected {n} slots)"


def scene_panel(ctx, key):
    out_name, needles, label = PANEL_SCENES[key]
    ok_bar, dims = ensure_bar_idle(ctx)
    if not ok_bar:
        return "FAIL", f"bar not idle before {label}: {dims[0]:.1f}x{dims[1]:.1f} DIP"
    status, detail = open_panel_for_capture(ctx, needles)
    if status == "skip":
        return "SKIP", detail
    if status == "fail":
        recover_to_bar(ctx)
        return "FAIL", detail
    opened, pdims = wait_panel_open(ctx)
    if not opened:
        recover_to_bar(ctx)
        return "FAIL", f"{label} panel did not open (window {pdims[0]:.0f}x{pdims[1]:.0f} DIP)"
    time.sleep(0.06)
    X.pump()
    im = grab_window(28)
    path = os.path.join(ctx.out_dir, out_name)
    im.save(path)
    closed = close_panel(ctx)
    if not closed:
        recover_to_bar(ctx)
        if not wait_until_bar(1.0):
            return "FAIL", f"saved {out_name} but the panel did not close"
    return "PASS", f"{out_name} {im.size[0]}x{im.size[1]} panel={detail} window={pdims[0]:.0f}x{pdims[1]:.0f} DIP"


def sw_list_ours(ctx):
    ours = {p.pid for p in ctx.dummies if p.poll() is None}
    out = []
    for h in S.sw_list():
        pid = wintypes.DWORD(0)
        u.GetWindowThreadProcessId(int(h), ctypes.byref(pid))
        if pid.value in ours:
            out.append(int(h))
    return out


def scene_alt_tab(ctx):
    ok_bar, dims = ensure_bar_idle(ctx)
    if not ok_bar:
        return "FAIL", f"bar not idle before Alt+Tab: {dims[0]:.1f}x{dims[1]:.1f} DIP"
    ours = sw_list_ours(ctx)
    if len(ours) < 2:
        return "SKIP", f"need >= 2 visible dummy windows for Alt+Tab, found {len(ours)}"
    # Do not call SetForegroundWindow here: activating a covered dummy would lift its window
    # above the wallpaper backdrop. The global hotkey hook opens the overlay regardless.
    S.g_hwnd = g_hwnd
    S.key_down(S.VK_MENU)
    time.sleep(0.12)
    S.key_tap(S.VK_TAB)
    opened = False
    try:
        opened = S.wait_until(lambda: win_dip(g_hwnd)[1] > 300.0, 3.5, 0.05)
    except Exception:
        opened = False
    if not opened:
        S.key_tap(S.VK_ESCAPE)
        time.sleep(0.1)
        S.key_up(S.VK_MENU)
        wait_until_bar(1.5)
        recover_to_bar(ctx)
        return "SKIP", "Alt+Tab overlay did not open (TIDEBAR_TEST_KEYS hook unavailable?)"
    wait_rect_stable(g_hwnd, timeout=1.2, step=0.06, need=2)
    time.sleep(0.18 if ctx.fast else 0.32)
    X.pump()
    im = grab_window(22)
    path = os.path.join(ctx.out_dir, "alt-tab.png")
    im.save(path)
    ow, oh = win_dip(g_hwnd)[:2]
    # Cancel: Esc while Alt is still held, then release Alt.
    S.key_tap(S.VK_ESCAPE)
    time.sleep(0.12)
    S.key_up(S.VK_MENU)
    closed = wait_until_bar(2.0)
    if not closed:
        S.key_tap(S.VK_ESCAPE)
        time.sleep(0.15)
        closed = wait_until_bar(1.5)
    if not closed:
        recover_to_bar(ctx)
        if not wait_until_bar(1.0):
            return "FAIL", "saved alt-tab.png but the overlay did not close"
    if ctx.backdrop is not None:
        ctx.backdrop.raise_()
    return "PASS", f"alt-tab.png {im.size[0]}x{im.size[1]} cards={len(ours)} overlay={ow:.0f}x{oh:.0f} DIP"


_PM_MOD = None


def load_panel_motion_module():
    global _PM_MOD
    if _PM_MOD is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "verify_panel_motion_pm", os.path.join(ROOT, "tools", "verify-panel-motion.py")
        )
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _PM_MOD = m
    return _PM_MOD


def capture_spring_sequence(ctx):
    """Capture a real panel spring GIF by reopening the panel fresh per timestamp.

    ImageGrab takes 40-80 ms per frame, so sampling one run cannot hit 30/60/90 ms phases.
    Instead, for each target time offset we open (or close) a fresh panel, poll GetWindowRect
    until the target timestamp, then grab exactly that frame. Deterministic and accurate.
    """
    pm = load_panel_motion_module()
    ok_bar, dims = ensure_bar_idle(ctx)
    if not ok_bar:
        return "FAIL", f"bar not idle before spring capture: {dims[0]:.1f}x{dims[1]:.1f} DIP"

    bar_w_dip = dims[0]
    bar_h_dip = dims[1]
    bar_only_w = max(200.0, bar_w_dip - 2.0 * PAD_X)
    apps_w, clock_x, _ = V.layout_for(4)

    def close_clean():
        for _ in range(3):
            w, h = win_dip(g_hwnd)[:2]
            if h <= bar_h_dip + 8.0:
                if wait_until_bar(0.8):
                    return True
            ox = max(12.0, (w - 376.0) * 0.5)
            bar_y = h - PAD_Y - PILL_H * 0.5
            V.click_dock(g_hwnd, ox + 8.0, bar_y)
            time.sleep(0.5)
            if wait_until_bar(1.0):
                return True
        return False

    def grab_frame():
        l, t, r, b = wrect(g_hwnd)
        w, h = win_dip(g_hwnd)[:2]
        s = X.scale_of(g_hwnd) or 1.0
        # Fixed-size crop centred on dock so geometry change is visible in the GIF.
        cx = (l + r) * 0.5
        cw = (max(bar_w_dip, 640.0) + 44.0) * s
        ch = (bar_h_dip + 640.0) * s
        box = clamp_box((cx - cw * 0.5, b - ch, cx + cw * 0.5, b + 18 * s))
        im = ImageGrab.grab(bbox=box, all_screens=True).convert("RGB")
        return im, w / s, h / s

    open_ms = [0, 25, 50, 80, 110, 140, 175, 215, 260, 320, 400, 520] if not ctx.fast else [0, 40, 80, 130, 200, 320, 500]
    close_ms = [0, 25, 50, 80, 110, 140, 175, 215, 260, 320, 400, 520] if not ctx.fast else [0, 40, 80, 130, 200, 320, 500]

    close_clean()
    rest_frame, _, _ = grab_frame()
    open_frames = []
    close_frames = []
    inter_h = 0

    for t_ms in open_ms:
        if not close_clean():
            recover_to_bar(ctx)
            time.sleep(0.5)
        t0 = pm.trigger_open(g_hwnd, 4, "主页")
        if t0 is None:
            close_clean()
            return "FAIL", "trigger_open(主页) failed during multi-pass spring capture"
        target = t0 + t_ms / 1000.0
        while time.perf_counter() < target:
            time.sleep(0.001)
        im, w, h = grab_frame()
        if bar_h_dip + 8.0 < h < 650.0:
            inter_h += 1
        open_frames.append(im)

    # Let bar settle open after loop's last frame; ensure closed before close passes.
    if not close_clean():
        recover_to_bar(ctx)

    for t_ms in close_ms:
        t0 = pm.trigger_open(g_hwnd, 4, "主页")
        if t0 is None:
            return "FAIL", "trigger_open(主页) failed during close capture"
        ok, _ = wait_panel_open(ctx)
        if not ok:
            close_clean()
            continue
        tc = time.perf_counter()
        # Trigger close via neutral bar press (swallowed by panel close handler, never cycles preset).
        # Use verify-panel-motion's proven clock-pill press to dismiss (swallowed, does not cycle preset).
        pm.bar_click_clock(g_hwnd, bar_only_w, clock_x)
        tc = time.perf_counter()
        target = tc + t_ms / 1000.0
        while time.perf_counter() < target:
            time.sleep(0.001)
        im, w, h = grab_frame()
        if bar_h_dip + 8.0 < h < 650.0:
            inter_h += 1
        close_frames.append(im)

    close_clean()
    end_frame, _, _ = grab_frame()

    # Build a seamless loop: rest -> open -> brief hold -> close -> brief hold.
    frames = [rest_frame] + open_frames + [open_frames[-1]] * 3 + close_frames + [end_frame] * 3
    target = os.path.join(ctx.out_dir, "panel-spring.gif")
    if inter_h >= 3:
        size, gdims = save_gif(frames, target, duration=60, max_width=1000, max_frames=36)
        mb = size / 1048576.0
        return "PASS", (
            f"panel-spring.gif {gdims[0]}x{gdims[1]} {len(frames)}f {mb:.2f}MB "
            f"panel=主页 mid_inter_frames={inter_h} bar_h={bar_h_dip:.0f} DIP"
        )
    if os.path.isfile(target):
        try:
            os.remove(target)
        except OSError:
            pass
    return "SKIP", f"no intermediate panel frames captured (inter_h={inter_h}); skipped panel-spring.gif"


def capture_hover_sequence(ctx):
    """Record a bar hover tour (magnification + hover pill + live preview) as tidebar-showcase.gif."""
    ok_bar, dims = ensure_bar_idle(ctx)
    if not ok_bar:
        return "FAIL", f"bar not idle before hover GIF: {dims[0]:.1f}x{dims[1]:.1f} DIP"
    l, t, r, b = wrect(g_hwnd)
    s = X.scale_of(g_hwnd) or 1.0
    n_slots = max(1, slot_count_guess())
    # Single-window preview adds 210 DIP above the bar; keep 230 DIP of headroom.
    box = clamp_box((l - 30 * s, t - 230 * s, r + 30 * s, b + 24 * s))
    sy = t + 58.0 * s
    sx = lambda idx: l + (115.5 + PITCH * idx) * s
    frames = []

    def snap():
        X.pump()
        frames.append(ImageGrab.grab(bbox=box, all_screens=True).convert("RGB"))

    V.park_mouse()
    time.sleep(0.16 if ctx.fast else 0.25)
    snap()
    # Glide in from the left of the first slot so the hover spring animates into view.
    x0 = sx(0)
    x_start = x0 - 150.0 * s
    X.mmove(x_start, sy)
    time.sleep(0.04)
    glide_steps = 3 if ctx.fast else 4
    for k in range(1, glide_steps + 1):
        X.mmove(x_start + (x0 - x_start) * k / float(glide_steps), sy)
        time.sleep(0.055)
        snap()
    # Dwell on slot 0: hover pill settles, then the 320 ms preview dwell opens the live card.
    dwell_steps = 3 if ctx.fast else 5
    for _ in range(dwell_steps):
        time.sleep(0.11)
        snap()
    # Slide to slot 1 (preview follows / re-opens on the new slot).
    step_hold = 2 if ctx.fast else 3
    if n_slots >= 2:
        for k in range(1, step_hold + 1):
            X.mmove(x0 + (sx(1) - x0) * k / float(step_hold), sy)
            time.sleep(0.075)
            snap()
        for _ in range(2 if ctx.fast else 3):
            time.sleep(0.12)
            snap()
    # Slide to slot 2 when present.
    if n_slots >= 3:
        for k in range(1, 3):
            X.mmove(sx(1) + (sx(2) - sx(1)) * k / 2.0, sy)
            time.sleep(0.075)
            snap()
        for _ in range(1 if ctx.fast else 2):
            time.sleep(0.13)
            snap()
    # Leave the bar so the preview collapses back to the resting bar.
    V.park_mouse()
    time.sleep(0.2)
    snap()
    time.sleep(0.26)
    snap()
    target = os.path.join(ctx.out_dir, "tidebar-showcase.gif")
    size, gdims = save_gif(frames, target, duration=80, max_width=1100, max_frames=24)
    mb = size / 1048576.0
    return "PASS", f"tidebar-showcase.gif {gdims[0]}x{gdims[1]} {len(frames)}f {mb:.2f}MB slots={n_slots}"


def scene_gif(ctx):
    sub = []
    try:
        st_spring, d_spring = capture_spring_sequence(ctx)
    except Exception as exc:
        traceback.print_exc()
        st_spring, d_spring = "FAIL", repr(exc)
        try:
            recover_to_bar(ctx)
        except Exception:
            pass
    print(f"  panel-spring -> {st_spring}: {d_spring}")
    sub.append(f"panel-spring={st_spring} ({d_spring})")
    try:
        st_hover, d_hover = capture_hover_sequence(ctx)
    except Exception as exc:
        traceback.print_exc()
        st_hover, d_hover = "FAIL", repr(exc)
        try:
            recover_to_bar(ctx)
        except Exception:
            pass
    print(f"  tidebar-showcase -> {st_hover}: {d_hover}")
    sub.append(f"tidebar-showcase={st_hover} ({d_hover})")
    if st_hover == "FAIL" or st_spring == "FAIL":
        return "FAIL", "; ".join(sub)
    return "PASS", "; ".join(sub)


SCENES = {
    "bar-rest": scene_bar_rest,
    "bar-hover": scene_bar_hover,
    "home-panel": lambda ctx: scene_panel(ctx, "home-panel"),
    "quick-panel": lambda ctx: scene_panel(ctx, "quick-panel"),
    "start-panel": lambda ctx: scene_panel(ctx, "start-panel"),
    "clipboard-panel": lambda ctx: scene_panel(ctx, "clipboard-panel"),
    "media-panel": lambda ctx: scene_panel(ctx, "media-panel"),
    "ai-panel": lambda ctx: scene_panel(ctx, "ai-panel"),
    "alt-tab": scene_alt_tab,
    "gif": scene_gif,
}


# ---------------------------------------------------------------------------------------------
# Setup / teardown
# ---------------------------------------------------------------------------------------------
class Context:
    def __init__(self, out_dir, fast, tmp):
        self.out_dir = out_dir
        self.fast = fast
        self.tmp = tmp
        self.tb = None
        self.dummies = []
        self.exes = []
        self.backdrop = None
        self.overlappers = []
        self.saved_clip = None
        self.prev_wallpaper = ""
        self.icon_hwnds = []
        self.step = 0.05 if fast else 0.06
        self.need = 2 if fast else 3


def count_dummy_windows():
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _lp):
        if u.IsWindowVisible(h) and X.cls(h) == "DockProbeWindowClass":
            out.append(int(h))
        return True

    u.EnumWindows(cb, 0)
    return out


def any_tidebar_process():
    try:
        r = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq tidebar.exe", "/FO", "CSV", "/NH"],
            capture_output=True, encoding="mbcs", errors="ignore",
        )
        return "tidebar.exe" in (r.stdout or "").lower()
    except Exception:
        return False


def start_tidebar(ctx):
    env = dict(os.environ)
    env["TIDEBAR_NO_IMPORT"] = "1"
    env["TIDEBAR_TEST_CLASS"] = "DockProbeWindowClass"
    env["TIDEBAR_TEST_KEYS"] = "1"
    tb = subprocess.Popen([EXE, "--reset"], cwd=ROOT, env=env)
    ctx.tb = tb
    deadline = time.time() + 8.0
    hwnd = 0
    while time.time() < deadline:
        X.pump()
        if tb.poll() is not None:
            raise RuntimeError(
                f"tidebar exited early (code {tb.returncode}); another Tidebar instance may hold "
                "the single-instance mutex - close all tidebar.exe processes and retry"
            )
        h = u.FindWindowW("TidebarGlassWnd", "Tidebar")
        if h and u.IsWindow(h):
            pid = wintypes.DWORD(0)
            u.GetWindowThreadProcessId(h, ctypes.byref(pid))
            if pid.value == tb.pid:
                hwnd = int(h)
                break
        time.sleep(0.05)
    if not hwnd:
        raise RuntimeError("TidebarGlassWnd was not found within 8 s (another Tidebar instance?)")
    time.sleep(0.35 if ctx.fast else 0.55)
    return tb, hwnd


def wait_bar_loaded(ctx, timeout=7.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        X.pump()
        w, h = win_dip(g_hwnd)[:2]
        if h < 180.0 and w > 520.0:
            ok, _ = wait_rect_stable(g_hwnd, timeout=0.8, step=0.06, need=2)
            if ok:
                w2, h2 = win_dip(g_hwnd)[:2]
                if h2 < 180.0 and w2 > 520.0:
                    return True, (w2, h2)
        time.sleep(0.06)
    return False, win_dip(g_hwnd)[:2]


CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0042
u.OpenClipboard.argtypes = [wintypes.HWND]
u.CloseClipboard.argtypes = []
u.EmptyClipboard.argtypes = []
u.GetClipboardData.argtypes = [wintypes.UINT]
u.GetClipboardData.restype = wintypes.HANDLE
u.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
u.SetClipboardData.restype = wintypes.HANDLE
k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
k32.GlobalAlloc.restype = wintypes.HANDLE
k32.GlobalLock.argtypes = [wintypes.HANDLE]
k32.GlobalLock.restype = ctypes.c_void_p
k32.GlobalUnlock.argtypes = [wintypes.HANDLE]


def read_clip_text():
    try:
        if not u.OpenClipboard(None):
            return None
        try:
            h = u.GetClipboardData(CF_UNICODETEXT)
            if not h:
                return ""
            ptr = k32.GlobalLock(h)
            if not ptr:
                return ""
            try:
                return ctypes.wstring_at(ptr)
            finally:
                k32.GlobalUnlock(h)
        finally:
            u.CloseClipboard()
    except Exception:
        return None


def write_clip_text(text):
    raw = text.encode("utf-16-le") + b"\x00\x00"
    for _ in range(5):
        if u.OpenClipboard(None):
            try:
                u.EmptyClipboard()
                hg = k32.GlobalAlloc(GMEM_MOVEABLE, len(raw))
                if hg:
                    ptr = k32.GlobalLock(hg)
                    ctypes.memmove(ptr, raw, len(raw))
                    k32.GlobalUnlock(hg)
                    if u.SetClipboardData(CF_UNICODETEXT, hg):
                        return True
            finally:
                u.CloseClipboard()
        time.sleep(0.1)
    return False


def seed_clipboard_demo(ctx):
    items = [
        "下午 3 点在北门见，带上蓝色文件夹和报价单",
        "https://github.com/fursonek/smooth",
        "#2F7CF6",
    ]
    for it in items:
        write_clip_text(it)
        time.sleep(0.55)


def minimize_overlappers():
    """Minimize large desktop-covering host windows (e.g. a maximized Orca window or Settings)
    so the showcase wallpaper backdrop sits right behind the glass, then restore them later."""
    out = []
    screen_area = float(max(1, u.GetSystemMetrics(0)) * max(1, u.GetSystemMetrics(1)))

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _lp):
        try:
            if not u.IsWindowVisible(h) or u.IsIconic(h):
                return True
            title = ctypes.create_unicode_buffer(256)
            cls = ctypes.create_unicode_buffer(128)
            u.GetWindowTextW(h, title, 256)
            u.GetClassNameW(h, cls, 128)
            if title.value not in ("Orca", "设置", "Windows 安全中心", "Settings"):
                return True
            if title.value in ("设置", "Settings") and cls.value != "ApplicationFrameWindow":
                return True
            r = wintypes.RECT()
            u.GetWindowRect(h, ctypes.byref(r))
            area = float(max(0, r.right - r.left) * max(0, r.bottom - r.top))
            if area >= screen_area * 0.4:
                u.ShowWindow(h, 6)  # SW_MINIMIZE
                out.append(int(h))
        except Exception:
            pass
        return True

    u.EnumWindows(cb, 0)
    time.sleep(0.3)
    return out


def restore_overlappers(hwnds):
    for h in hwnds or []:
        try:
            if u.IsWindow(h):
                u.ShowWindow(h, 9)  # SW_RESTORE
        except Exception:
            pass
    if hwnds:
        time.sleep(0.2)


def setup(ctx):
    global g_hwnd
    cc, _ = V.find_clang()
    if not cc:
        raise RuntimeError("clang++ or g++ is required on PATH to build the dummy app windows")
    base = os.path.join(ctx.tmp, "showcase_base.exe")
    r = subprocess.run([cc, "-O2", "-mwindows", DUMMY_SRC, "-o", base], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("dummy compile failed: " + (r.stderr or "")[-400:])
    for i in range(len(APPS)):
        dst = os.path.join(ctx.tmp, f"showcase_app{i + 1}.exe")
        shutil.copyfile(base, dst)
        ctx.exes.append(dst)

    # Close only stale instances of THIS worktree's tidebar.exe (graceful WM_CLOSE, then PID kill).
    V.close_exe_windows([EXE], timeout=1.0)
    time.sleep(0.25)
    # Any other tidebar.exe (e.g. another worktree's integration run) holds the single-instance
    # mutex and shares %APPDATA%\\Tidebar: abort before touching configs or starting dummies.
    if any_tidebar_process():
        raise RuntimeError("another tidebar.exe process is already running (single-instance mutex); close it and retry")
    for d in (CFG_DIR, LOCAL_DATA_DIR):
        if os.path.isdir(d):
            shutil.rmtree(d, ignore_errors=True)

    wa = work_area_rect()
    sw = (u.GetDpiForSystem() or 96) / 96.0
    for i, (title, icon) in enumerate(APPS):
        lx = int((wa[0] + 90 + (i % 2) * 380) / sw)
        ly = int((wa[1] + 60 + (i // 2) * 270) / sw)
        ctx.dummies.append(subprocess.Popen([ctx.exes[i], title, str(icon), str(lx), str(ly)]))
    deadline = time.time() + 4.0
    while time.time() < deadline:
        X.pump()
        if len(count_dummy_windows()) >= len(APPS):
            break
        time.sleep(0.06)
    if len(count_dummy_windows()) < max(1, len(APPS) - 1):
        raise RuntimeError(f"dummy windows did not appear (visible={len(count_dummy_windows())})")
    time.sleep(0.25)

    # Real desktop wallpaper stage (no STATIC overlay window): shows through Acrylic blur authentically.
    ctx.backdrop = None
    try:
        sw_px, sh_px = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
        wp = os.path.join(ctx.tmp, "wallpaper.bmp")
        build_wallpaper(sw_px, sh_px).save(wp, "BMP")
        buf = ctypes.create_unicode_buffer(260)
        u.SystemParametersInfoW(0x0073, 260, buf, 0)  # SPI_GETDESKWALLPAPER
        ctx.prev_wallpaper = buf.value or ""
        u.SystemParametersInfoW(0x0014, 0, wp, 0x03)  # SPI_SETDESKWALLPAPER
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", "(New-Object -ComObject Shell.Application).MinimizeAll()"],
            capture_output=True, timeout=15,
        )
        time.sleep(0.6)
        # Temporarily hide desktop icons so the wallpaper stays clean like a product shot.
        try:
            EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            icons = []
            def _cb(h, _lp):
                t = ctypes.create_unicode_buffer(64)
                c = ctypes.create_unicode_buffer(64)
                u.GetWindowTextW(h, t, 64)
                u.GetClassNameW(h, c, 64)
                if t.value in ("", "Program Manager") and c.value in ("Progman", "WorkerW"):
                    sub = u.FindWindowExW(h, None, "SHELLDLL_DefView", None)
                    if sub and u.IsWindowVisible(sub):
                        u.ShowWindow(sub, 0)
                        icons.append(int(sub))
                return True
            u.EnumWindows(EnumProc(_cb), 0)
            ctx.icon_hwnds = icons
        except Exception:
            pass
    except Exception as exc:
        print(f"INFO desktop stage setup note: {exc!r}")
    time.sleep(0.2)

    ctx.tb, g_hwnd = start_tidebar(ctx)
    S.g_hwnd = g_hwnd
    V.park_mouse()
    ok, dims = wait_bar_loaded(ctx)
    if not ok:
        raise RuntimeError(f"Tidebar bar did not settle with app slots (window {dims[0]:.0f}x{dims[1]:.0f} DIP)")
    seed_clipboard_demo(ctx)
    print(f"INFO bar ready: {dims[0]:.0f}x{dims[1]:.0f} DIP, apps={len(APPS)}")


def cleanup(ctx):
    global g_hwnd
    try:
        X.close_menu()
    except Exception:
        pass
    try:
        S.key_up(S.VK_MENU)
    except Exception:
        pass
    tb = ctx.tb
    if tb is not None:
        try:
            if g_hwnd and u.IsWindow(g_hwnd):
                try:
                    V.close_tidebar(tb, g_hwnd)
                except Exception:
                    pass
            if tb.poll() is None:
                try:
                    tb.kill()
                    tb.wait(timeout=2)
                except Exception:
                    pass
        except Exception:
            try:
                tb.kill()
            except Exception:
                pass
    for p in ctx.dummies:
        if p.poll() is None:
            try:
                p.terminate()
                p.wait(timeout=1.5)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
    # Path-scoped sweep: make sure no process from our own dist/tidebar.exe or dummy copies lingers.
    try:
        V.close_exe_windows([EXE], timeout=0.8)
    except Exception:
        pass
    for exe in ctx.exes:
        try:
            V.close_exe_windows([exe], timeout=0.5)
        except Exception:
            pass
    if ctx.backdrop is not None:
        try:
            ctx.backdrop.destroy()
        except Exception:
            pass
    g_hwnd = 0
    time.sleep(0.2)
    if getattr(ctx, "saved_clip", None) is not None:
        try:
            write_clip_text(ctx.saved_clip)
        except Exception:
            pass
    # Restore the user's %APPDATA%\Tidebar and %LOCALAPPDATA%\Tidebar snapshots.
    try:
        for d in (CFG_DIR, LOCAL_DATA_DIR):
            if os.path.isdir(d):
                shutil.rmtree(d, ignore_errors=True)
        for name, dst in (("cfg_backup", CFG_DIR), ("local_backup", LOCAL_DATA_DIR)):
            backup_dir = os.path.join(ctx.tmp, name)
            if os.path.isdir(backup_dir):
                shutil.copytree(backup_dir, dst)
    except Exception as exc:
        print(f"WARN config restore failed ({exc!r}); backup kept in {ctx.tmp}")
        return
    shutil.rmtree(ctx.tmp, ignore_errors=True)


# ---------------------------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------------------------
def select_scenes(only):
    if not only or not only.strip():
        return list(SCENE_KEYS)
    chosen = set()
    for raw in only.split(","):
        item = raw.strip()
        if not item:
            continue
        if item in ALIASES:
            keys = ALIASES[item]
        elif item in SCENES:
            keys = [item]
        elif item + "-panel" in SCENES:
            keys = [item + "-panel"]
        else:
            raise ValueError(item)
        chosen.update(keys)
    return [k for k in SCENE_KEYS if k in chosen]


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="capture-showcase.py",
        description=(
            "Unattended Tidebar showcase capture: real dist/tidebar.exe over a generated dark "
            "wallpaper with four dummy app windows -> PNG screenshots + motion GIFs. Restores "
            "%APPDATA%\\Tidebar and cleans up its own processes."
        ),
        epilog=(
            "Scenes: " + ", ".join(SCENE_KEYS) + ". "
            "Aliases: bar, panels, gif, all; panel keys may omit the -panel suffix. "
            "Examples: python tools/capture-showcase.py --fast; "
            "python tools/capture-showcase.py --only home,quick,gif"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--out", default=DEFAULT_OUT, help="output directory (default: docs/verify/showcase)")
    parser.add_argument("--only", default="", help="comma-separated scene keys/aliases to capture (default: all)")
    parser.add_argument("--fast", action="store_true", help="quick rerun: shorter settles and fewer GIF frames")
    args = parser.parse_args(argv)

    try:
        scenes = select_scenes(args.only)
    except ValueError as exc:
        print(f"FAIL: unknown scene {exc.args[0]!r}; valid scenes: {', '.join(SCENE_KEYS)} (aliases: {', '.join(ALIASES)})")
        return 2
    if not scenes:
        print("FAIL: --only selected no scenes")
        return 2
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build it first (blood build -o dist/tidebar.exe)")
        return 1

    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="tidebar-showcase-")
    for src, name in ((CFG_DIR, "cfg_backup"), (LOCAL_DATA_DIR, "local_backup")):
        if os.path.isdir(src):
            try:
                shutil.copytree(src, os.path.join(tmp, name))
            except Exception as exc:
                shutil.rmtree(tmp, ignore_errors=True)
                print(f"FAIL: could not back up {src}: {exc!r}")
                return 1
    ctx = Context(out_dir, args.fast, tmp)
    failed = 0
    try:
        ctx.saved_clip = read_clip_text()
        ctx.overlappers = minimize_overlappers()
        setup(ctx)
        order_first = {"bar-rest": 0, "bar-hover": 1, "gif": 2}
        ordered = sorted(scenes, key=lambda k: (0, order_first[k]) if k in order_first else ((2, 0) if k == "alt-tab" else (1, 0)))
        print(f"INFO capturing scenes: {', '.join(ordered)} -> {out_dir}")
        for key in ordered:
            try:
                if ctx.backdrop is not None:
                    ctx.backdrop.raise_()
                status, detail = SCENES[key](ctx)
            except Exception as exc:
                traceback.print_exc()
                status, detail = "FAIL", repr(exc)
                try:
                    recover_to_bar(ctx)
                except Exception:
                    pass
            record(key, status, detail)
            if status == "FAIL":
                failed += 1
    except Exception as exc:
        traceback.print_exc()
        record("setup", "FAIL", repr(exc))
        failed += 1
    finally:
        cleanup(ctx)
        try:
            if getattr(ctx, "prev_wallpaper", ""):
                u.SystemParametersInfoW(0x0014, 0, ctx.prev_wallpaper, 0x03)
            for ih in getattr(ctx, "icon_hwnds", []) or []:
                if u.IsWindow(ih):
                    u.ShowWindow(ih, 5)  # SW_SHOW
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", "(New-Object -ComObject Shell.Application).UndoMinimizeAll()"],
                capture_output=True, timeout=15,
            )
        except Exception as exc:
            print(f"WARN desktop restore note: {exc!r}")
        restore_overlappers(ctx.overlappers)

    passed = sum(1 for _, st, _ in RESULTS if st == "PASS")
    skipped = sum(1 for _, st, _ in RESULTS if st == "SKIP")
    print(f"SUMMARY {passed} passed, {skipped} skipped, {failed} failed ({len(RESULTS)} scenes)")
    if failed:
        print("FAILED scenes: " + ", ".join(name for name, st, _ in RESULTS if st == "FAIL"))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
