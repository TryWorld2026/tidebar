#!/usr/bin/env python3
"""PRD Pass 2C black-box parity (real dist/tidebar.exe, sandboxed config).

Covers the Pass 2C wiring:
  1. Dock menu keeps 面板与工具 at 14 items and exposes top-level 中央液态胶囊 (cmd 313)
     and 到时提示音 (cmd 319).
  2. Quick Settings page 2 (S5c / X-08): 更多 › (410) switches to the extended tiles,
     window size unchanged; slot 1 (qid 921, 音频混音器) opens the audio mixer; ‹ 返回 (411)
     and the bottom back pill return to the identical page 1; (293,155) still opens clipboard.
  3. Audio mixer (S5b draw2/hit2): opens at 440x500, paints the mic pill content, Esc closes.
  4. Central capsule (C-01) + code event (C-05): default event-driven mode keeps the exact
     456x116 WIN0 bar when idle; cmd 313 cycles 1 (events) -> 2 (always) -> 0 (off) -> 1;
     copying a synthetic login-code text pops the Code card (460x260 window); clicking the
     card copies the raw code and dismisses back to WIN0.
  5. Privacy assertion: the synthetic code never appears in this script's log lines, in any
     file under the sandbox temp dirs, or in the real %APPDATA%\\Tidebar manifest.

Sandbox: child APPDATA/LOCALAPPDATA -> temp dirs; the real %APPDATA%\\Tidebar and
%LOCALAPPDATA%\\Tidebar are backed up and restored (manifest compared); the clipboard text is
backed up and restored (never printed). Screenshots land in docs/verify/m2/p2c-*.png.
Exit code 0 iff every check passes.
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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "dist", "tidebar.exe")
OUT_DIR = os.path.join(ROOT, "docs", "verify", "m2")

_spec = importlib.util.spec_from_file_location("verify_panels_mod", os.path.join(ROOT, "tools", "verify-panels.py"))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)
X = P.X
V = P.V
u = P.u

from PIL import ImageGrab  # noqa: E402

u.GetMenuItemID.argtypes = [wintypes.HMENU, ctypes.c_int]
u.GetMenuItemID.restype = ctypes.c_uint
u.GetMenuState.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.UINT]
u.GetMenuState.restype = ctypes.c_uint
u.GetMenuItemRect.argtypes = [wintypes.HWND, wintypes.HMENU, wintypes.UINT, ctypes.POINTER(wintypes.RECT)]
u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u.PostMessageW.restype = wintypes.BOOL

PAD_X, PAD_Y, PILL_H, PREV_GAP = 40.0, 30.0, 56.0, 12.0
BAR0 = 376.0
WIN0 = (456.0, 116.0)
SUBMENU = "面板与工具"
PANEL_ITEMS = ["开始菜单", "快捷设置", "剪贴板历史", "计时器 / 番茄钟", "设置", "截图", "媒体控制",
               "主页 / 待办与便签", "AI 用量", "系统托盘", "通知中心", "音频混音器", "日历月视图", "Stash 暂存架"]

QUICK_WIN = (480.0, 596.0)
QUICK_PW, QUICK_PH = 400.0, 468.0
AUDIO_WIN = (520.0, 628.0)
AUDIO_PW, AUDIO_PH = 440.0, 500.0
PILL_IDLE_WIN = (456.0, 176.0)
PILL_CODE_WIN = (460.0, 260.0)
PILL_CODE = "482913"
PILL_CODE_TEXT = "Your login code is 482913. It expires in 10 minutes."

results = []
TRANSCRIPT = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    line = ("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else "")
    TRANSCRIPT.append(line)
    print(line, flush=True)


# ---- sandbox / real-config safety ----

ORIG_APPDATA = os.environ.get("APPDATA", "")
ORIG_LOCALAPPDATA = os.environ.get("LOCALAPPDATA", "")
REAL_CFG = os.path.join(ORIG_APPDATA, "Tidebar") if ORIG_APPDATA else ""
REAL_LOCAL = os.path.join(ORIG_LOCALAPPDATA, "Tidebar") if ORIG_LOCALAPPDATA else ""


def dir_manifest(d):
    out = {}
    if not d or not os.path.isdir(d):
        return out
    for root, _dirs, files in os.walk(d):
        for fn in files:
            fp = os.path.join(root, fn)
            try:
                st = os.stat(fp)
                out[os.path.relpath(fp, d)] = (st.st_size, st.st_mtime_ns)
            except OSError:
                pass
    return out


REAL_CFG_EXISTED = os.path.isdir(REAL_CFG)
REAL_LOCAL_EXISTED = os.path.isdir(REAL_LOCAL)
REAL_MANIFEST_BEFORE = (dir_manifest(REAL_CFG), dir_manifest(REAL_LOCAL))
BACKUP = tempfile.mkdtemp(prefix="tidebar-p2c-backup-")
if REAL_CFG_EXISTED:
    shutil.copytree(REAL_CFG, os.path.join(BACKUP, "Roaming"))
if REAL_LOCAL_EXISTED:
    shutil.copytree(REAL_LOCAL, os.path.join(BACKUP, "Local"))

SANDBOX = tempfile.mkdtemp(prefix="tidebar-p2c-parity-")
ROAM = os.path.join(SANDBOX, "Roaming")
LOCAL = os.path.join(SANDBOX, "Local")
os.makedirs(os.path.join(ROAM, "Tidebar"), exist_ok=True)
os.makedirs(os.path.join(LOCAL, "Tidebar", "data"), exist_ok=True)
os.environ["APPDATA"] = ROAM
os.environ["LOCALAPPDATA"] = LOCAL

# ---- clipboard backup (contents never printed) ----

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_u32 = ctypes.WinDLL("user32", use_last_error=True)
_k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
_k32.GlobalAlloc.restype = wintypes.HGLOBAL
_k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
_k32.GlobalLock.restype = ctypes.c_void_p
_k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
_k32.GlobalUnlock.restype = wintypes.BOOL
_k32.GlobalFree.argtypes = [wintypes.HGLOBAL]
_k32.GlobalFree.restype = wintypes.HGLOBAL
_u32.OpenClipboard.argtypes = [ctypes.c_void_p]
_u32.SetClipboardData.restype = ctypes.c_void_p
_u32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
_u32.GetClipboardData.restype = ctypes.c_void_p
_u32.GetClipboardData.argtypes = [ctypes.c_uint]


def clip_set(text):
    data = (text + "\0").encode("utf-16-le")
    for _ in range(40):
        if _u32.OpenClipboard(None):
            break
        time.sleep(0.01)
    else:
        return False
    try:
        _u32.EmptyClipboard()
        h = _k32.GlobalAlloc(0x0002, len(data))
        p = _k32.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        _k32.GlobalUnlock(h)
        _u32.SetClipboardData(13, h)
    finally:
        _u32.CloseClipboard()
    return True


def clip_get():
    for _ in range(40):
        if _u32.OpenClipboard(None):
            break
        time.sleep(0.01)
    else:
        return None
    try:
        h = _u32.GetClipboardData(13)
        if not h:
            return ""
        p = _k32.GlobalLock(h)
        try:
            return ctypes.wstring_at(p) if p else ""
        finally:
            _k32.GlobalUnlock(h)
    finally:
        _u32.CloseClipboard()


CLIP_BACKUP = clip_get()


# ---- geometry / capture helpers ----

def win_dip(hwnd):
    rc = X.wrect(hwnd)
    s = X.scale_of(hwnd)
    return (rc.right - rc.left) / s, (rc.bottom - rc.top) / s, rc, s


def wait_dip(hwnd, ew, eh, tol=3.0, timeout=3.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if not V.u32.IsWindow(hwnd):
            return False, None
        w, h, _rc, _s = win_dip(hwnd)
        if abs(w - ew) <= tol and abs(h - eh) <= tol:
            return True, (round(w, 1), round(h, 1))
        X.pump()
        time.sleep(0.06)
    if not V.u32.IsWindow(hwnd):
        return False, None
    w, h, _rc, _s = win_dip(hwnd)
    return False, (round(w, 1), round(h, 1))


def wait_height_gt(hwnd, thr, timeout=3.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        w, h, _rc, _s = win_dip(hwnd)
        if h > thr:
            return True, (round(w, 1), round(h, 1))
        X.pump()
        time.sleep(0.06)
    w, h, _rc, _s = win_dip(hwnd)
    return h > thr, (round(w, 1), round(h, 1))


def snap(hwnd, pad=24):
    rc = X.wrect(hwnd)
    s = X.scale_of(hwnd)
    im = ImageGrab.grab(bbox=(rc.left - pad, rc.top - pad, rc.right + pad, rc.bottom + pad),
                        all_screens=True).convert("RGB")
    return im, s, pad


def crop_win(im, s, pad, wx, wy, w, h):
    return im.crop((int(round(pad + wx * s)), int(round(pad + wy * s)),
                    int(round(pad + (wx + w) * s)), int(round(pad + (wy + h) * s))))


def bright(img, thr=150):
    raw = img.tobytes()
    return sum(1 for i in range(0, len(raw) - 2, 3) if min(raw[i], raw[i + 1], raw[i + 2]) > thr)


def diff_px(a, b, thr=18):
    da, db = a.tobytes(), b.tobytes()
    if len(da) != len(db):
        return 10 ** 9
    return sum(1 for x, y in zip(da, db) if abs(x - y) > thr)


def click_at(hwnd, wx, wy, settle=0.45):
    rc = X.wrect(hwnd)
    s = X.scale_of(hwnd)
    X.mmove(int(round(rc.left + wx * s)), int(round(rc.top + wy * s)))
    time.sleep(0.2)
    u.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.05)
    u.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(settle)


def panel_xy(lx, ly, pw):
    win_w = max(BAR0, pw) + PAD_X * 2.0
    return (win_w - pw) * 0.5 + lx, PAD_Y + ly


def click_panel(hwnd, pw, lx, ly, settle=0.45):
    wx, wy = panel_xy(lx, ly, pw)
    click_at(hwnd, wx, wy, settle=settle)


def panel_crop(im, s, pad, pw, ph):
    win_w = max(BAR0, pw) + PAD_X * 2.0
    px = (win_w - pw) * 0.5
    return crop_win(im, s, pad, px, PAD_Y, pw, ph)


# ---- Tidebar process helpers ----

def start_tb(extra_args):
    env = dict(os.environ)
    env["TIDEBAR_NO_IMPORT"] = "1"
    env["TIDEBAR_TEST_CLASS"] = "DockProbeWindowClass"
    env["TIDEBAR_SILENT_BEEP"] = "1"
    env.pop("TIDEBAR_TEST_KEYS", None)
    tb = subprocess.Popen([EXE] + list(extra_args), cwd=ROOT, env=env,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    hwnd = 0
    for _ in range(160):
        hwnd = V.u32.FindWindowW("TidebarGlassWnd", "Tidebar")
        if hwnd and V.u32.IsWindow(hwnd):
            break
        time.sleep(0.05)
    if not hwnd or not V.u32.IsWindow(hwnd):
        raise RuntimeError("Tidebar window not found")
    time.sleep(0.9)
    P.g_hwnd = hwnd
    return tb, hwnd


def close_tb(tb):
    try:
        tb.terminate()
        tb.wait(timeout=3.0)
    except Exception:
        try:
            subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        except Exception:
            pass


# ---- dock menu helpers ----

def dock_menu(hwnd=None):
    # Geometry-aware dock right-click: the bar pill sits at the bottom of the window, so
    # when the capsule grows the window upward the bar row moves down (win_h - 58 DIP).
    hwnd = hwnd or P.g_hwnd
    w, h, _rc, _s = win_dip(hwnd)
    ox = (w - BAR0) * 0.5
    cx = max(0.0, ox + P.CLOCK_W * 0.5)
    cy = h - (PAD_Y + PILL_H * 0.5)
    X.V.park_mouse()
    time.sleep(0.25)
    ms = X.open_menu_pt(hwnd, cx, cy)
    if not ms:
        return None, []
    return ms, X.menu_labels(ms)


def hover_sub(ms, parent):
    ph = ms[0][0]
    hm = P.hmenu_of(ph)
    labels = P.item_labels(hm)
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
            labs = P.item_labels(P.hmenu_of(m[0]))
            if labs and any(parent not in l for l in labs):
                return m, labs
        time.sleep(0.08)
    return None, []


def _find_top(label):
    ms, labels = dock_menu()
    if not ms:
        return None, False, [], None, None
    hm = P.hmenu_of(ms[0][0])
    pos = None
    for i, l in enumerate(labels):
        if l == label:
            pos = i
            break
    if pos is None:
        return None, False, labels, hm, None
    checked = bool(u.GetMenuState(hm, pos, 0x400) & 0x8)
    ir = wintypes.RECT()
    u.GetMenuItemRect(ms[0][0], hm, pos, ctypes.byref(ir))
    return ms, checked, labels, hm, ir


def read_top_state(label):
    """Open the dock menu, read a top-level item's checkmark, close without clicking."""
    ms, checked, labels, _hm, _ir = _find_top(label)
    found = _ir is not None
    if ms:
        X.close_menu()
        time.sleep(0.25)
    return found, checked, labels


def click_top(label):
    """Click a top-level item; returns (found, checked_before, labels)."""
    ms, checked, labels, hm, ir = _find_top(label)
    if ms is None:
        return False, checked, labels
    if ir is None:
        X.close_menu()
        time.sleep(0.25)
        return False, checked, labels
    px, py = (ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2
    X.mmove(px, py)
    time.sleep(0.25)
    X.mclick(px, py, hover=0.1)
    X.V.park_mouse()
    time.sleep(0.7)
    return True, checked, labels


def close_via_esc(ph):
    P.close_panel(ph)


# ---- privacy: sandbox file scan (never prints the code) ----

def sandbox_contains(needle):
    nb = needle.encode("utf-8")
    hits = []
    for base in (SANDBOX,):
        for root, _dirs, files in os.walk(base):
            for fn in files:
                try:
                    with open(os.path.join(root, fn), "rb") as fh:
                        if nb in fh.read():
                            hits.append(fn)
                except OSError:
                    pass
    return hits


def main():
    global P
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)
    tb = None
    try:
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        tb, hwnd = start_tb(["--reset"])
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=4.0)
        check("default bar rests at 456 x 116 DIP (no pill when idle)", ok, dims)

        # ---- 1. dock menu: 面板与工具 stays 14; 313 / 319 are top-level ----
        ms, labels = dock_menu(hwnd)
        sm, sub_labs = hover_sub(ms, SUBMENU) if ms else (None, [])
        check("面板与工具 submenu still lists fourteen tools", sub_labs == PANEL_ITEMS, sub_labs)
        X.close_menu()
        time.sleep(0.25)
        check("top-level 中央液态胶囊 and 到时提示音 exist (not in panel submenu)",
              "中央液态胶囊" in labels and "到时提示音" in labels
              and "中央液态胶囊" not in sub_labs and "到时提示音" not in sub_labs,
              [l for l in labels if l in ("中央液态胶囊", "到时提示音")])

        # ---- 2. Quick Settings page 2 (S5c / X-08) ----
        opened = P.open_panel("快捷设置")
        ok, dims = wait_dip(hwnd, QUICK_WIN[0], QUICK_WIN[1], timeout=3.0)
        check("快捷设置 opens at 400x468 (480x596 window)", opened and ok, dims)
        im_main, s, pad = snap(hwnd)
        q_main = panel_crop(im_main, s, pad, QUICK_PW, QUICK_PH)
        q_main.save(os.path.join(OUT_DIR, "p2c-quick-main.png"))
        click_panel(hwnd, QUICK_PW, 268.0, 26.0)  # 更多 › (page_nav_rect centre)
        time.sleep(0.55)
        w2, h2, _, _ = win_dip(hwnd)
        im_ext, s, pad = snap(hwnd)
        q_ext = panel_crop(im_ext, s, pad, QUICK_PW, QUICK_PH)
        q_ext.save(os.path.join(OUT_DIR, "p2c-quick-ext.png"))
        d_ext = diff_px(q_main, q_ext)
        check("Quick 更多 › switches to page 2 (render changes, window unchanged)",
              d_ext > 1500 and abs(w2 - QUICK_WIN[0]) <= 3.0 and abs(h2 - QUICK_WIN[1]) <= 3.0,
              f"diff={d_ext} dims=({w2:.1f},{h2:.1f})")

        # slot 1 = 音频混音器 (qid 921) opens the audio mixer panel
        click_panel(hwnd, QUICK_PW, 200.0, 104.0)
        ok, dims = wait_dip(hwnd, AUDIO_WIN[0], AUDIO_WIN[1], timeout=3.0)
        check("Quick page 2 tile 音频混音器 opens the audio mixer (qid 921)", ok, dims)
        time.sleep(0.25)
        im_au, s, pad = snap(hwnd)
        au_p = panel_crop(im_au, s, pad, AUDIO_PW, AUDIO_PH)
        au_p.save(os.path.join(OUT_DIR, "p2c-audio-mixer.png"))
        n_au = bright(au_p)
        check("音频混音器 (draw2) paints live content incl. header area", n_au > 1000, f"bright={n_au}")
        P.key_tap(0x1B)
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=3.0)
        check("音频混音器: Esc closes back to the 456 DIP bar", ok, dims)

        # back to page 1: header ‹ 返回 and bottom pill both return to an identical page 1
        opened = P.open_panel("快捷设置")
        wait_dip(hwnd, QUICK_WIN[0], QUICK_WIN[1], timeout=3.0)
        click_panel(hwnd, QUICK_PW, 268.0, 26.0)  # 更多 ›
        time.sleep(0.5)
        click_panel(hwnd, QUICK_PW, 268.0, 26.0)  # ‹ 返回 (header pill)
        time.sleep(0.5)
        im_b1, s, pad = snap(hwnd)
        q_b1 = panel_crop(im_b1, s, pad, QUICK_PW, QUICK_PH)
        d_b1 = diff_px(q_main, q_b1)
        check("Quick header ‹ 返回 restores page 1", d_b1 < 600, f"diff={d_b1}")
        click_panel(hwnd, QUICK_PW, 268.0, 26.0)  # 更多 › again
        time.sleep(0.5)
        click_panel(hwnd, QUICK_PW, 200.0, 406.0)  # bottom ‹ 返回快捷设置
        time.sleep(0.5)
        im_b2, s, pad = snap(hwnd)
        q_b2 = panel_crop(im_b2, s, pad, QUICK_PW, QUICK_PH)
        d_b2 = diff_px(q_main, q_b2)
        check("Quick bottom ‹ 返回快捷设置 restores page 1", d_b2 < 600, f"diff={d_b2}")
        # page 1 clipboard tile (293,155) still jumps to clipboard
        click_panel(hwnd, QUICK_PW, 293.0, 155.0)
        ok, dims = wait_dip(hwnd, 800.0, 628.0, timeout=3.0)
        check("Quick page 1 (293,155) still opens the clipboard panel", ok, dims)
        close_via_esc(500.0)
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=3.0)
        check("clipboard panel closes back to WIN0", ok, dims)

        # ---- 3. audio mixer direct from the menu (draw2 render, Esc) ----
        opened = P.open_panel("音频混音器")
        ok, dims = wait_dip(hwnd, AUDIO_WIN[0], AUDIO_WIN[1], timeout=3.0)
        check("音频混音器 opens from 面板与工具 at 440x500 (520x628 window)", opened and ok, dims)
        im_zh, s, pad = snap(hwnd)
        au_zh = panel_crop(im_zh, s, pad, AUDIO_PW, AUDIO_PH)
        n_zh = bright(au_zh)
        check("音频混音器 paints live mixer / mic chrome", n_zh > 1000, f"bright={n_zh}")
        P.key_tap(0x1B)
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=3.0)
        check("音频混音器 closes with Esc", ok, dims)

        # ---- 4. central capsule + code event ----
        # 4a. cmd 313: 1 events (default) -> 2 always -> 0 off -> 1 events
        found, checked, _ = read_top_state("中央液态胶囊")
        check("cmd 313 default state is checked (events mode)", found and checked)
        click_top("中央液态胶囊")
        ok, dims = wait_dip(hwnd, PILL_IDLE_WIN[0], PILL_IDLE_WIN[1], timeout=2.5)
        check("cmd 313 #1 -> always mode shows the idle minimal capsule (456x176)", ok, dims)
        im_idle, s, pad = snap(hwnd)
        im_idle.save(os.path.join(OUT_DIR, "p2c-pill-idle.png"))
        n_idle = bright(crop_win(im_idle, s, pad, 40.0, 30.0, 196.0, 48.0))
        check("idle capsule paints content on surface 13", n_idle > 150, f"bright={n_idle}")
        found, checked, _ = read_top_state("中央液态胶囊")
        check("cmd 313 #1 (always) keeps the checkmark on", found and checked)
        click_top("中央液态胶囊")
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=2.5)
        check("cmd 313 #2 -> off hides the capsule (back to WIN0)", ok, dims)
        found, checked, _ = read_top_state("中央液态胶囊")
        check("cmd 313 #2 turns the checkmark off", found and not checked)
        click_top("中央液态胶囊")
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=1.5)
        check("cmd 313 #3 -> events mode again, still WIN0 when idle", ok, dims)
        found, checked, _ = read_top_state("中央液态胶囊")
        check("cmd 313 #3 restores the checkmark", found and checked)
        pill_cfg_path = os.path.join(ROAM, "Tidebar", "pill.json")
        try:
            with open(pill_cfg_path, "r", encoding="utf-8") as fh:
                cfg = fh.read()
        except OSError:
            cfg = ""
        check("pill.json persisted the mode/sound state", '"mode":1' in cfg and '"sound":' in cfg, cfg)

        # 4b. idle stability: no random popups (battery / AI reminders stay quiet)
        time.sleep(1.2)
        w0, h0, _, _ = win_dip(hwnd)
        check("no random capsule popup while idle (still 456x116)", abs(w0 - 456.0) <= 3.0 and abs(h0 - 116.0) <= 3.0,
              (round(w0, 1), round(h0, 1)))

        # 4c. clipboard synthetic code -> Code card on pill
        clip_set(PILL_CODE_TEXT)
        got, dims = wait_dip(hwnd, PILL_CODE_WIN[0], PILL_CODE_WIN[1], timeout=3.0)
        check("clipboard login code pops the Code card (460x260 window)", got, dims)
        im_code, s, pad = snap(hwnd)
        im_code.save(os.path.join(OUT_DIR, "p2c-pill-code.png"))
        code_region = crop_win(im_code, s, pad, 40.0, 30.0, 380.0, 132.0)
        n_code = bright(code_region)
        check("Code card paints the spaced digits + copy button", n_code > 400, f"bright={n_code}")

        # 4d. click the copy button (card-local 297,101 -> window DIP 337,131) -> copies raw code + dismisses
        click_at(hwnd, 337.0, 131.0, settle=0.35)
        X.V.park_mouse()  # move off the pill: an idle capsule under the cursor expands as a hover detail
        time.sleep(0.35)
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=2.5)
        check("clicking the Code card copy button dismisses back to WIN0", ok, dims)
        time.sleep(0.2)
        got_clip = clip_get()
        check("Code card copy writes the raw (unspaced) code to the clipboard", got_clip == PILL_CODE,
              "clipboard length=%d" % (len(got_clip) if got_clip is not None else -1))

        # ---- 5. privacy: code text never written to logs / temp files ----
        check("test log lines contain no code plaintext", all(PILL_CODE not in ln for ln in TRANSCRIPT),
              f"lines={len(TRANSCRIPT)}")
        hits = sandbox_contains(PILL_CODE)
        check("sandbox config/temp files contain no code plaintext", len(hits) == 0, hits)

        rc = V.close_tidebar(tb, hwnd)
        tb = None
        check("Tidebar exits cleanly on WM_CLOSE", rc == 0, rc)
    finally:
        if tb is not None:
            close_tb(tb)
        try:
            if CLIP_BACKUP is not None:
                clip_set(CLIP_BACKUP)
        except Exception:
            pass
        # real %APPDATA%/LOCALAPPDATA must be untouched; restore from the warm backup if not.
        after = (dir_manifest(REAL_CFG), dir_manifest(REAL_LOCAL))
        if after != REAL_MANIFEST_BEFORE:
            if os.path.isdir(REAL_CFG):
                shutil.rmtree(REAL_CFG, ignore_errors=True)
            if REAL_CFG_EXISTED:
                shutil.copytree(os.path.join(BACKUP, "Roaming"), REAL_CFG)
            if os.path.isdir(REAL_LOCAL):
                shutil.rmtree(REAL_LOCAL, ignore_errors=True)
            if REAL_LOCAL_EXISTED:
                shutil.copytree(os.path.join(BACKUP, "Local"), REAL_LOCAL)
        restored = (dir_manifest(REAL_CFG), dir_manifest(REAL_LOCAL)) == REAL_MANIFEST_BEFORE
        check("real %APPDATA%/LOCALAPPDATA config restored untouched", restored)
        shutil.rmtree(BACKUP, ignore_errors=True)
        shutil.rmtree(SANDBOX, ignore_errors=True)

    passed = sum(1 for _n, ok, _d in results if ok)
    failed = len(results) - passed
    print(f"SUMMARY {passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
