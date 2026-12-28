#!/usr/bin/env python3
"""Black-box regression suite for PRD F-04 (accent colour sources + custom accent controls).

Drives the real dist/tidebar.exe against a throwaway Win32 dummy app (tools/dummy_window.cpp)
launched twice so its slot carries the accent-coloured multi-window count badge; the badge's
mean hue is sampled from screen captures to verify the accent actually changes.

Covered sources (Dock menu -> 强调色):
  1. --accent=indigo baseline (indigo badge) + submenu labels & check state.
  2. Palette presets (琥珀 Amber, 玫红 Rose) -> accent=4, accent_hex persisted, badge hue follows.
  3. 跟随 Windows (accent=2) -> badge hue matches DWM colourization colour.
  4. 壁纸取色（自动） (accent=0) -> wallpaper-derived badge stays saturated, app healthy.
  5. 从屏幕取色… (accent=3) -> full-screen overlay, click on a known stripe -> accent_hex ≈ pixel.
  6. 自定义色值… -> dialog rejects garbage (MessageBox, stays open), accepts #FF00AA; Cancel keeps.
  7. settings.json hot-reload (accent=4 teal) -> badge hue follows without restart.
  8. Restart persistence (no --reset) keeps teal; CLI --accent / --accent-color override display
     without touching the saved file.

User %APPDATA%\\Tidebar state is backed up before the run and restored afterwards; captures go to
docs/verify/m1/. Exit code 0 iff every check passes.
"""

import colorsys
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
k32 = ctypes.windll.kernel32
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
u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u.SendMessageW.restype = ctypes.c_ssize_t
u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u.PostMessageW.restype = wintypes.BOOL
u.SetProcessDPIAware()

# ---- layout.blood mirrored: 1 group / 1 slot, default tier, bottom position ----
N_SLOTS = 1
PAD_X = 40.0
APPS_W = 99.0 + 52.0 * N_SLOTS            # 151
WIN_W = APPS_W + 16.0 + 132.0 + 16.0 + 56.0 + 16.0 + 156.0 + PAD_X * 2.0  # 623.33 (incl. E-01 sys capsule)
WIN_H = 116.0
SLOT0_CX = 115.5
ICON_MID_Y = 58.0
BADGE_OFF = 31.0 * 0.5 - 3.0               # 12.5
BADGE_HALF = 8.0

ACCENT_SUB = "强调色"
ACCENT_NEEDLE = "壁纸取色"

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


def hue_of(rgb):
    h, s, v = colorsys.rgb_to_hsv(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    return h * 360.0, s, v


def hue_diff(a, b):
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def badge_box(g_hwnd):
    l, t, _, _ = wrect(g_hwnd)
    s = scale_of(g_hwnd)
    cx = SLOT0_CX + BADGE_OFF
    cy = ICON_MID_Y - BADGE_OFF
    x0 = l + int(round((cx - BADGE_HALF) * s))
    y0 = t + int(round((cy - BADGE_HALF) * s))
    x1 = l + int(round((cx + BADGE_HALF) * s))
    y1 = t + int(round((cy + BADGE_HALF) * s))
    return (x0, y0, x1, y1)


def badge_sample(g_hwnd):
    """Mean colour and hue of saturated badge pixels (None when the badge is absent)."""
    img = ImageGrab.grab(bbox=badge_box(g_hwnd), all_screens=True).convert("RGB")
    px = img.load()
    w, h = img.size
    rs = gs = bs = 0.0
    n = 0
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            mx, mn = max(r, g, b), min(r, g, b)
            if mx >= 90 and mx - mn >= 50:
                rs += r
                gs += g
                bs += b
                n += 1
    if n < 25:
        return None
    mean = (rs / n, gs / n, bs / n)
    hue, sat, val = hue_of(mean)
    return {"rgb": tuple(round(v, 1) for v in mean), "hue": round(hue, 1), "n": n}


def badge_hue_matches(g_hwnd, expected_rgb, tol=30.0, timeout=4.0):
    exp_hue = hue_of(expected_rgb)[0]
    got = []

    def ok():
        smp = badge_sample(g_hwnd)
        got.clear()
        if smp is not None:
            got.append(smp)
        return smp is not None and hue_diff(smp["hue"], exp_hue) <= tol

    wait_until(ok, timeout)
    return ok(), (got[0] if got else None), round(exp_hue, 1)


def grab_window(hwnd, fname, pad=24):
    l, t, r, b = wrect(hwnd)
    box = (l - pad, t - pad, r + pad, b + pad)
    ImageGrab.grab(bbox=box, all_screens=True).save(os.path.join(OUT_DIR, fname))


def dwm_accent():
    try:
        dwm = ctypes.windll.dwmapi
        col = wintypes.DWORD()
        op = wintypes.BOOL()
        dwm.DwmGetColorizationColor.argtypes = [ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.BOOL)]
        hr = dwm.DwmGetColorizationColor(ctypes.byref(col), ctypes.byref(op))
        if hr == 0:
            c = col.value
            return ((c >> 16) & 255, (c >> 8) & 255, c & 255)
    except Exception:
        pass
    return None


# ---- menu helpers (from tools/verify-motion.py) ----
def hmenu_of(m):
    return u.SendMessageW(m, 0x01E1, 0, 0)


def item_labels(hm):
    labels = []
    for i in range(u.GetMenuItemCount(hm)):
        buf = ctypes.create_unicode_buffer(160)
        u.GetMenuStringW(hm, i, buf, 160, 0x400)
        labels.append(buf.value)
    return labels


def open_dock_menu():
    X.V.park_mouse()
    time.sleep(0.25)
    return X.open_menu_pt(g_hwnd, PAD_X + APPS_W - 18.0, 58.0)


def hover_submenu(ms, parent_label, child_needle):
    if not ms:
        return None, []
    ph = ms[0][0]
    hm = hmenu_of(ph)
    labels = item_labels(hm)
    idx = None
    for i, lab in enumerate(labels):
        if parent_label in lab:
            idx = i
            break
    if idx is None:
        return None, []
    ir = wintypes.RECT()
    u.GetMenuItemRect(ph, hm, idx, ctypes.byref(ir))
    cx, cy = (ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2
    X.mmove(cx, cy)
    t0 = time.time()
    while time.time() - t0 < 1.8:
        X.pump()
        for m in X.menus():
            if m[0] == ph:
                continue
            labs = item_labels(hmenu_of(m[0]))
            if any(child_needle in l for l in labs):
                return m, labs
        time.sleep(0.08)
    return None, []


def dock_menu_idle():
    for _ in range(3):
        if not X.menus():
            break
        u.keybd_event(0x1B, 0, 0, 0)
        time.sleep(0.06)
        u.keybd_event(0x1B, 0, 2, 0)
        time.sleep(0.2)


def accent_submenu():
    """Open dock menu -> 强调色 submenu; returns (submenu window, items [(label, checked)])."""
    ms = open_dock_menu()
    if not ms:
        return None, None, []
    sm, labs = hover_submenu(ms, ACCENT_SUB, ACCENT_NEEDLE)
    if sm is None:
        dock_menu_idle()
        return None, None, []
    hm = hmenu_of(sm[0])
    items = []
    n = u.GetMenuItemCount(hm)
    for i in range(n):
        lab = labs[i] if i < len(labs) else ""
        checked = bool(u.GetMenuState(hm, i, 0x400) & 0x8)
        items.append((lab, checked))
    return ms, sm, items


def pick_accent(label_substr, wait=0.8):
    """Open dock menu -> 强调色 -> click the item whose label contains label_substr."""
    X.V.park_mouse()
    time.sleep(0.2)
    sm, items = None, []
    for _attempt in range(3):
        ms, sm, items = accent_submenu()
        if sm is not None:
            break
        dock_menu_idle()
        time.sleep(0.3)
    if sm is None:
        return False, []
    hm = hmenu_of(sm[0])
    pos = None
    labs = []
    for i, (lab, _chk) in enumerate(items):
        labs.append(lab)
        if label_substr in lab and pos is None:
            pos = i
    if pos is None:
        dock_menu_idle()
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


def read_cfg():
    try:
        with open(CFG_FILE, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def read_cfg_retry(key, exp, timeout=2.5):
    t0 = time.time()
    val = None
    while time.time() - t0 < timeout:
        val = read_cfg().get(key)
        if val == exp:
            return val
        time.sleep(0.08)
    return read_cfg().get(key)


def write_cfg_patch(**kv):
    c = read_cfg()
    c.update(kv)
    tmp = CFG_FILE + ".pytest"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(c, fh, ensure_ascii=False)
    os.replace(tmp, CFG_FILE)


def start_tidebar(extra):
    env = dict(os.environ)
    env["TIDEBAR_NO_IMPORT"] = "1"
    env["TIDEBAR_TEST_CLASS"] = "DockProbeWindowClass"
    tb = subprocess.Popen([EXE] + list(extra), cwd=ROOT, env=env)
    hwnd = 0
    for _ in range(140):
        hwnd = u.FindWindowW("TidebarGlassWnd", "Tidebar")
        if hwnd and u.IsWindow(hwnd):
            break
        time.sleep(0.05)
    if not hwnd or not u.IsWindow(hwnd):
        raise RuntimeError("Tidebar window not found")
    time.sleep(0.9)
    return tb, hwnd


def stop_tb(tb):
    if tb is None:
        return
    try:
        if tb.poll() is None:
            tb.terminate()
            try:
                tb.wait(timeout=3)
            except Exception:
                tb.kill()
    except Exception:
        pass
    time.sleep(0.4)
    subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)


def find_child(hwnd, cls_name):
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _lp):
        if X.cls(h) == cls_name:
            out.append(h)
        return True

    u.EnumChildWindows(hwnd, cb, 0)
    return out[0] if out else 0


def set_edit_text(hwnd, text):
    buf = ctypes.create_unicode_buffer(text)
    u.SendMessageW(hwnd, 0x000C, 0, ctypes.addressof(buf))


def find_visible_class(cls_name, timeout=3.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(h, _lp):
            if u.IsWindowVisible(h) and X.cls(h) == cls_name:
                found.append(h)
            return True

        u.EnumWindows(cb, 0)
        if found:
            return found[0]
        time.sleep(0.06)
    return 0


def find_dummy(title, timeout=4.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        h = u.FindWindowW("DockProbeWindowClass", title)
        if h and u.IsWindow(h):
            return h
        time.sleep(0.06)
    return 0


def main():
    global g_hwnd
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    cc = shutil.which("clang++") or shutil.which("g++")
    if not cc:
        print("FAIL: no clang++/g++ to build dummy apps")
        return 1

    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="tidebar-accent-")
    base_exe = os.path.join(tmp, "acc_base.exe")
    src = os.path.join(ROOT, "tools", "dummy_window.cpp")
    r = subprocess.run([cc, "-O2", "-mwindows", src, "-o", base_exe], capture_output=True, text=True)
    if r.returncode != 0:
        print("FAIL: dummy compile failed:", r.stderr)
        shutil.rmtree(tmp, ignore_errors=True)
        return 1
    dup_exe = os.path.join(tmp, "acc_dup.exe")
    shutil.copyfile(base_exe, dup_exe)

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
        subprocess.run(["taskkill", "/F", "/FI", "IMAGENAME eq acc_*.exe"], capture_output=True)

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

        # One group with two windows -> count badge drawn in the accent colour.
        dummies.append(subprocess.Popen([dup_exe, "AccA", "13", str(rcw.left + 120), str(rcw.top + 80)]))
        dummies.append(subprocess.Popen([dup_exe, "AccB", "14", str(rcw.left + 540), str(rcw.top + 80)]))
        h_a = find_dummy("AccA")
        h_b = find_dummy("AccB")
        check("two dummy windows are visible", all([h_a, h_b]), (h_a, h_b))

        tb, g_hwnd = start_tidebar(["--accent=indigo"])
        ok, dims = wait_size(g_hwnd, WIN_W, WIN_H, timeout=4.0)
        time.sleep(1.0)
        ok, dims = wait_size(g_hwnd, WIN_W, WIN_H, timeout=1.5)
        check("one group: bar is 1 slot wide (451.3 x 116 DIP)",
              ok and abs(dims[0] - WIN_W) <= 2.5 and abs(dims[1] - WIN_H) <= 2.5, dims)
        V.park_mouse()
        time.sleep(0.4)

        # ---- 1. Baseline indigo badge + submenu shape ----
        ok, smp, exp = badge_hue_matches(g_hwnd, (0x63, 0x66, 0xF1), tol=28.0, timeout=3.0)
        check("--accent=indigo draws an indigo badge on the multi-window slot", ok, (smp, "expected hue", exp))
        grab_window(g_hwnd, "accent-indigo.png")

        ms, sm, items = accent_submenu()
        labs = [lab for lab, _c in items]
        states = {lab: c for lab, c in items}
        dock_menu_idle()
        check("dock menu has an 强调色 submenu", bool(labs), labs)
        for want in ("壁纸取色（自动）", "跟随 Windows", "从屏幕取色…", "自定义色值…", "靛蓝 Indigo", "青绿 Teal", "琥珀 Amber", "玫红 Rose"):
            check("accent submenu lists " + want, any(want in lab for lab in labs), labs)
        custom_lab = next((lab for lab in labs if "自定义色值" in lab), "")
        check("custom hex item shows current hex (#6366F1)", "#6366F1" in custom_lab, custom_lab)
        indigo_lab = next((lab for lab in labs if "靛蓝 Indigo" in lab), "")
        check("--accent=indigo checks 靛蓝 Indigo", states.get(indigo_lab, False), states)

        # ---- 2. Palette presets ----
        okp, labs = pick_accent("琥珀")
        check("click 琥珀 Amber in the submenu", okp, labs)
        check("amber writes accent=4, accent_hex=0xF59E0B",
              read_cfg_retry("accent", 4) == 4 and read_cfg_retry("accent_hex", 0xF59E0B) == 0xF59E0B, read_cfg())
        ok, smp, exp = badge_hue_matches(g_hwnd, (0xF5, 0x9E, 0x0B), tol=28.0)
        check("badge hue follows amber", ok, (smp, "expected hue", exp))
        grab_window(g_hwnd, "accent-amber.png")

        okp, _labs = pick_accent("玫红")
        check("click 玫红 Rose in the submenu", okp)
        check("rose writes accent=4, accent_hex=0xF43F5E",
              read_cfg_retry("accent_hex", 0xF43F5E) == 0xF43F5E, read_cfg())
        ok, smp, exp = badge_hue_matches(g_hwnd, (0xF4, 0x3F, 0x5E), tol=28.0)
        check("badge hue follows rose", ok, (smp, "expected hue", exp))

        ms, sm, items = accent_submenu()
        st = {lab: c for lab, c in items}
        dock_menu_idle()
        rose_lab = next((lab for lab in st if "玫红 Rose" in lab), "")
        check("rose item is checked after picking it", st.get(rose_lab, False), st)

        # ---- 3. Follow Windows (DWM colorization colour) ----
        okp, _labs = pick_accent("跟随 Windows")
        check("click 跟随 Windows", okp)
        check("follow-Windows writes accent=2", read_cfg_retry("accent", 2) == 2, read_cfg())
        dwm_rgb = dwm_accent()
        if dwm_rgb is not None:
            smp = None
            wait_until(lambda: badge_sample(g_hwnd) is not None, 2.0)
            time.sleep(0.5)
            smp = badge_sample(g_hwnd)
            _, dsat, _ = hue_of(dwm_rgb)
            if dsat >= 0.15:
                ok, smp2, exp = badge_hue_matches(g_hwnd, dwm_rgb, tol=32.0)
                check("badge hue follows the Windows accent colour", ok,
                      {"dwm": dwm_rgb, "dwm_hue": round(exp, 1), "badge": smp})
            else:
                check("badge stays accent-coloured under a grey Windows accent", smp is not None, {"dwm": dwm_rgb, "badge": smp})
            grab_window(g_hwnd, "accent-windows.png")
        else:
            check("DWM colorization colour readable", False)

        # ---- 4. Wallpaper-derived accent ----
        okp, _labs = pick_accent("壁纸取色")
        check("click 壁纸取色（自动）", okp)
        check("wallpaper mode writes accent=0", read_cfg_retry("accent", 0) == 0, read_cfg())
        wait_until(lambda: badge_sample(g_hwnd) is not None, 2.0)
        time.sleep(0.4)
        wp_smp = badge_sample(g_hwnd)
        check("wallpaper accent still draws a saturated badge", wp_smp is not None, wp_smp)
        check("tidebar stays alive after wallpaper accent", tb.poll() is None, tb.poll())
        grab_window(g_hwnd, "accent-wallpaper.png")

        # ---- 5. Screen eyedropper ----
        # Sample the target stripe pixel while the screen is unobstructed (the picker overlay is a
        # 70% black layer, so ImageGrab after it opens would read the darkened blend).
        stripe_w = bgw // 8
        tx = bgx + 3 * stripe_w + stripe_w // 2
        ty = bgy + 40
        img0 = ImageGrab.grab(bbox=(tx - 1, ty - 1, tx + 2, ty + 2), all_screens=True).convert("RGB")
        target = img0.getpixel((1, 1))
        okp, _labs = pick_accent("从屏幕取色", wait=0.3)
        check("click 从屏幕取色…", okp)
        ov = find_visible_class("TidebarPickWnd", timeout=3.0)
        check("full-screen picker overlay appears", bool(ov), ov)
        X.mmove(tx, ty)
        time.sleep(0.25)
        u.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.08)
        u.mouse_event(0x0004, 0, 0, 0, 0)
        wait_until(lambda: not u.IsWindow(ov), 3.0)
        X.pump()
        check("picker overlay closes after the click", bool(ov) and not u.IsWindow(ov), ov)
        check("eyedropper writes accent=3", read_cfg_retry("accent", 3) == 3, read_cfg())
        picked = read_cfg().get("accent_hex")
        close = picked is not None and all(abs(((picked >> sh) & 255) - target[i]) <= 14 for i, sh in enumerate((16, 8, 0)))
        check("picked accent_hex matches the clicked screen pixel", close, {"accent_hex": hex(picked) if picked is not None else None, "target": target})
        if picked is not None:
            ok, smp, exp = badge_hue_matches(g_hwnd, ((picked >> 16) & 255, (picked >> 8) & 255, picked & 255), tol=30.0)
            check("badge hue follows the picked colour", ok, (smp, "expected hue", exp))
        grab_window(g_hwnd, "accent-picked.png")
        V.park_mouse()
        time.sleep(0.3)

        # ---- 6. Custom hex dialog ----
        okp, _labs = pick_accent("自定义色值", wait=0.4)
        check("click 自定义色值…", okp)
        dlg = find_visible_class("TidebarHexWnd", timeout=3.0)
        check("hex input dialog opens", bool(dlg), dlg)
        if dlg:
            ed = find_child(dlg, "Edit")
            check("dialog has an edit box", bool(ed), ed)
            before_acc = read_cfg().get("accent")
            before_hex = read_cfg().get("accent_hex")
            # 6a. garbage is rejected: message box appears, dialog stays open, nothing saved.
            set_edit_text(ed, "not-a-color")
            u.PostMessageW(dlg, 0x0111, 1, 0)  # WM_COMMAND IDOK
            mb = 0
            t0 = time.time()
            while time.time() - t0 < 2.5:
                for _ in range(20):
                    X.pump()
                cand = [w for w in X.find_title("Tidebar") if X.cls(w) == "#32770" and w != dlg]
                if cand:
                    mb = cand[0]
                    break
                time.sleep(0.05)
            check("invalid hex raises a Tidebar message box", bool(mb), mb)
            if mb:
                u.PostMessageW(mb, 0x0010, 0, 0)  # WM_CLOSE
                wait_until(lambda: not u.IsWindow(mb), 2.0)
            check("dialog stays open after invalid input", bool(u.IsWindow(dlg)) and bool(u.IsWindowVisible(dlg)), dlg)
            check("invalid input saves nothing", read_cfg().get("accent") == before_acc and read_cfg().get("accent_hex") == before_hex, read_cfg().get("accent_hex"))
            # 6b. valid custom colour #FF00AA.
            set_edit_text(ed, "#FF00AA")
            u.PostMessageW(dlg, 0x0111, 1, 0)
            wait_until(lambda: not u.IsWindow(dlg), 3.0)
            X.pump()
            check("valid hex closes the dialog", not u.IsWindow(dlg), dlg)
            check("custom hex writes accent=4, accent_hex=0xFF00AA",
                  read_cfg_retry("accent", 4) == 4 and read_cfg_retry("accent_hex", 0xFF00AA) == 0xFF00AA, read_cfg())
            ok, smp, exp = badge_hue_matches(g_hwnd, (0xFF, 0x00, 0xAA), tol=30.0)
            check("badge hue follows the custom colour", ok, (smp, "expected hue", exp))
            grab_window(g_hwnd, "accent-custom.png")

            # 6c. Cancel keeps the saved colour.
            okp, _labs = pick_accent("自定义色值", wait=0.4)
            dlg2 = find_visible_class("TidebarHexWnd", timeout=3.0)
            check("hex dialog reopens for cancel test", okp and bool(dlg2), dlg2)
            if dlg2:
                ed2 = find_child(dlg2, "Edit")
                set_edit_text(ed2, "#00FF00")
                u.PostMessageW(dlg2, 0x0111, 2, 0)  # WM_COMMAND IDCANCEL
                wait_until(lambda: not u.IsWindow(dlg2), 3.0)
                X.pump()
                check("cancel closes the dialog", not u.IsWindow(dlg2), dlg2)
                check("cancel keeps accent_hex=0xFF00AA", read_cfg().get("accent_hex") == 0xFF00AA, read_cfg().get("accent_hex"))
                ok, smp, exp = badge_hue_matches(g_hwnd, (0xFF, 0x00, 0xAA), tol=30.0)
                check("badge stays magenta after cancel", ok, smp)

        # ---- 7. Custom hex persists across restart (no CLI override), then hot reload ----
        # Note: the session so far ran with --accent=indigo, a CLI override that (by design) pins
        # the accent against settings.json reloads; restart cleanly without it first.
        u.PostMessageW(g_hwnd, 0x0010, 0, 0)  # WM_CLOSE
        try:
            code = tb.wait(timeout=4)
        except Exception:
            code = None
        check("tidebar exits cleanly before restart", code == 0, code)
        tb = None
        time.sleep(0.6)
        tb, g_hwnd = start_tidebar([])
        ok, dims = wait_size(g_hwnd, WIN_W, WIN_H, timeout=4.0)
        check("restart without --reset keeps custom #FF00AA persisted",
              ok and read_cfg().get("accent") == 4 and read_cfg().get("accent_hex") == 0xFF00AA, read_cfg())
        ok, smp, exp = badge_hue_matches(g_hwnd, (0xFF, 0x00, 0xAA), tol=30.0)
        check("custom magenta badge persists across restart", ok, (smp, "expected hue", exp))

        write_cfg_patch(accent=4, accent_hex=0x14B8A6)
        ok, smp, exp = badge_hue_matches(g_hwnd, (0x14, 0xB8, 0xA6), tol=30.0, timeout=4.0)
        check("hot reload picks teal (#14B8A6) from settings.json", ok, (smp, "expected hue", exp))
        grab_window(g_hwnd, "accent-teal.png")

        # ---- 8. Teal persists across restart; CLI overrides leave the file untouched ----
        u.PostMessageW(g_hwnd, 0x0010, 0, 0)  # WM_CLOSE
        try:
            code = tb.wait(timeout=4)
        except Exception:
            code = None
        check("tidebar exits cleanly after hot-reload teal", code == 0, code)
        tb = None
        time.sleep(0.6)
        tb, g_hwnd = start_tidebar([])
        ok, dims = wait_size(g_hwnd, WIN_W, WIN_H, timeout=4.0)
        check("restart without --reset keeps the persisted teal accent",
              ok and read_cfg().get("accent") == 4 and read_cfg().get("accent_hex") == 0x14B8A6, read_cfg())
        ok, smp, exp = badge_hue_matches(g_hwnd, (0x14, 0xB8, 0xA6), tol=30.0)
        check("teal badge persists across restart", ok, (smp, "expected hue", exp))

        u.PostMessageW(g_hwnd, 0x0010, 0, 0)
        try:
            tb.wait(timeout=4)
        except Exception:
            pass
        tb = None
        time.sleep(0.6)
        tb, g_hwnd = start_tidebar(["--accent=indigo"])
        ok, dims = wait_size(g_hwnd, WIN_W, WIN_H, timeout=4.0)
        ok, smp, exp = badge_hue_matches(g_hwnd, (0x63, 0x66, 0xF1), tol=28.0)
        check("CLI --accent=indigo overrides the saved teal accent", ok, smp)
        check("CLI override leaves settings.json teal untouched",
              read_cfg().get("accent") == 4 and read_cfg().get("accent_hex") == 0x14B8A6, read_cfg())

        u.PostMessageW(g_hwnd, 0x0010, 0, 0)
        try:
            tb.wait(timeout=4)
        except Exception:
            pass
        tb = None
        time.sleep(0.6)
        tb, g_hwnd = start_tidebar(["--accent-color", "#FF00AA"])
        ok, dims = wait_size(g_hwnd, WIN_W, WIN_H, timeout=4.0)
        ok, smp, exp = badge_hue_matches(g_hwnd, (0xFF, 0x00, 0xAA), tol=30.0)
        check("CLI --accent-color=#FF00AA overrides to magenta", ok, smp)
        check("--accent-color leaves settings.json untouched",
              read_cfg().get("accent") == 4 and read_cfg().get("accent_hex") == 0x14B8A6, read_cfg())

        u.PostMessageW(g_hwnd, 0x0010, 0, 0)
        try:
            code = tb.wait(timeout=4)
        except Exception:
            code = None
        check("final clean exit", code == 0, code)
        tb = None
    finally:
        stop_tb(tb if tb is not None else None)
        for p in dummies:
            try:
                if p.poll() is None:
                    p.kill()
            except Exception:
                pass
        for hw, br in stripes:
            if u.IsWindow(hw):
                u.DestroyWindow(hw)
            if br:
                ctypes.windll.gdi32.DeleteObject(br)
        time.sleep(0.3)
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
