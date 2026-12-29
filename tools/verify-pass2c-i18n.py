#!/usr/bin/env python3
"""PRD Pass 2C i18n verification (G-03, real dist/tidebar.exe, sandboxed config).

1. Default language (settings.lang = -1, Windows UI zh-CN): every dock-menu label is the
   exact pre-i18n Chinese string (预设 / 材质 / 外观 / 动效手感 / 速度 / 面板与工具 14 items),
   and Home / Quick render the Chinese copy (baseline screenshots p2c-*-zh.png).
2. settings.json "lang": 0 (English) written in the sandbox config dir: the dock menu shows
   English labels for the mapped items (Preset / Material / Appearance / Motion feel / Speed /
   Accent colour; panel submenu Start / Quick settings / Clipboard / Timer / Pomodoro /
   Settings / Screenshot), unmapped items keep their Chinese default; Home and Quick render
   English copy (p2c-home-en.png, p2c-quick-en.png; pixel diff vs the Chinese baseline).
3. Hot reload: editing settings.json back to "lang": -1 restores the exact Chinese labels
   without restarting Tidebar.

Sandbox: child APPDATA/LOCALAPPDATA -> temp dirs; the real %APPDATA%\\Tidebar and
%LOCALAPPDATA%\\Tidebar are backed up and restored (manifest compared). Never modifies the
real settings.json. Exit code 0 iff every check passes.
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

u.GetMenuItemRect.argtypes = [wintypes.HWND, wintypes.HMENU, wintypes.UINT, ctypes.POINTER(wintypes.RECT)]

PAD_X, PAD_Y, PILL_H = 40.0, 30.0, 56.0
BAR0 = 376.0
WIN0 = (456.0, 116.0)
SUBMENU = "面板与工具"
PANEL_ITEMS = ["开始菜单", "快捷设置", "剪贴板历史", "计时器 / 番茄钟", "设置", "截图", "媒体控制",
               "主页 / 待办与便签", "AI 用量", "系统托盘", "通知中心", "音频混音器", "日历月视图", "Stash 暂存架"]
HOME_WIN = (680.0, 688.0)
HOME_PW, HOME_PH = 600.0, 560.0
QUICK_WIN = (480.0, 596.0)
QUICK_PW, QUICK_PH = 400.0, 468.0
ZH_TOP = ["预设", "材质", "外观", "动效手感", "速度", "强调色", "圆角", "玻璃强度"]
EN_TOP = ["Preset", "Material", "Appearance", "Motion feel", "Speed", "Accent colour", "Corner radius", "Glass strength"]
EN_SUB_FIRST6 = ["Start", "Quick settings", "Clipboard", "Timer / Pomodoro", "Settings", "Screenshot"]

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""), flush=True)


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
                with open(fp, "rb") as fh:
                    data = fh.read()
                out[os.path.relpath(fp, d)] = (len(data), __import__("hashlib").sha1(data).hexdigest())
            except OSError:
                pass
    return out


REAL_CFG_EXISTED = os.path.isdir(REAL_CFG)
REAL_LOCAL_EXISTED = os.path.isdir(REAL_LOCAL)
REAL_MANIFEST_BEFORE = (dir_manifest(REAL_CFG), dir_manifest(REAL_LOCAL))
BACKUP = tempfile.mkdtemp(prefix="tidebar-p2c-i18n-backup-")
if REAL_CFG_EXISTED:
    shutil.copytree(REAL_CFG, os.path.join(BACKUP, "Roaming"))
if REAL_LOCAL_EXISTED:
    shutil.copytree(REAL_LOCAL, os.path.join(BACKUP, "Local"))
# win_enum.cpp loads ghost pins from the REAL roaming path (SHGetKnownFolderPath), so the
# real config dirs are hidden for the duration and restored verbatim from BACKUP in finally.
if REAL_CFG_EXISTED:
    shutil.rmtree(REAL_CFG, ignore_errors=True)
if REAL_LOCAL_EXISTED:
    shutil.rmtree(REAL_LOCAL, ignore_errors=True)

SANDBOX = tempfile.mkdtemp(prefix="tidebar-p2c-i18n-")
ROAM = os.path.join(SANDBOX, "Roaming")
LOCAL = os.path.join(SANDBOX, "Local")
CFG = os.path.join(ROAM, "Tidebar")
SETTINGS = os.path.join(CFG, "settings.json")
os.makedirs(CFG, exist_ok=True)
os.makedirs(os.path.join(LOCAL, "Tidebar", "data"), exist_ok=True)
os.environ["APPDATA"] = ROAM
os.environ["LOCALAPPDATA"] = LOCAL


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


def snap(hwnd, pad=24):
    rc = X.wrect(hwnd)
    s = X.scale_of(hwnd)
    im = ImageGrab.grab(bbox=(rc.left - pad, rc.top - pad, rc.right + pad, rc.bottom + pad),
                        all_screens=True).convert("RGB")
    return im, s, pad


def crop_win(im, s, pad, wx, wy, w, h):
    return im.crop((int(round(pad + wx * s)), int(round(pad + wy * s)),
                    int(round(pad + (wx + w) * s)), int(round(pad + (wy + h) * s))))


def panel_crop(im, s, pad, pw, ph):
    win_w = max(BAR0, pw) + PAD_X * 2.0
    px = (win_w - pw) * 0.5
    return crop_win(im, s, pad, px, PAD_Y, pw, ph)


def bright(img, thr=150):
    raw = img.tobytes()
    return sum(1 for i in range(0, len(raw) - 2, 3) if min(raw[i], raw[i + 1], raw[i + 2]) > thr)


def diff_px(a, b, thr=18):
    da, db = a.tobytes(), b.tobytes()
    if len(da) != len(db):
        return 10 ** 9
    return sum(1 for x, y in zip(da, db) if abs(x - y) > thr)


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


def dock_menu(hwnd):
    X.V.park_mouse()
    time.sleep(0.25)
    ms = X.open_menu_pt(hwnd, PAD_X + P.CLOCK_W * 0.5, 58.0)
    if not ms:
        return None, []
    return ms, X.menu_labels(ms)


def sub_labels(ms, parent=SUBMENU):
    ph = ms[0][0]
    hm = P.hmenu_of(ph)
    labels = P.item_labels(hm)
    idx = None
    for i, l in enumerate(labels):
        if parent in l:
            idx = i
            break
    if idx is None:
        return []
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
                return labs
        time.sleep(0.08)
    return []


def open_and_shoot(hwnd, child, pw, ph, win_w, win_h, out_name):
    opened = P.open_panel(child)
    ok, dims = wait_dip(hwnd, win_w, win_h, timeout=4.0)
    time.sleep(0.35)
    im, s, pad = snap(hwnd)
    pan = panel_crop(im, s, pad, pw, ph)
    pan.save(os.path.join(OUT_DIR, out_name))
    return opened and ok, dims, pan


def write_settings(lang):
    cfg = {
        "preset": 0, "dark": 0, "material": 0, "strength": 64, "size": 1, "pos": 0,
        "clock": True, "h24": True, "accent": 0, "accent_hex": 6514417, "middle": 0,
        "autohide": 0, "apps": True, "xoff": 0, "radius": 0, "gap": 0, "show_desk": True,
        "sys": True, "motion": 0, "speed": 1, "lang": lang, "imported": False,
        "pins": [], "order": [],
    }
    with open(SETTINGS, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False)


def main():
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)
    tb = None
    try:
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)

        # ---- 1. default language (-1, zh-CN system): original Chinese labels ----
        tb, hwnd = start_tb(["--reset"])
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=4.0)
        check("default bar rests at 456 x 116 DIP", ok, dims)
        ms, labels = dock_menu(hwnd)
        check("default dock menu keeps every Chinese label (预设/材质/外观/动效手感/速度/...)",
              all(l in labels for l in ZH_TOP) and not any(l in labels for l in ("Preset", "Motion feel", "Speed")),
              [l for l in labels if l in ZH_TOP])
        labs = sub_labels(ms)
        check("default 面板与工具 submenu keeps all 14 Chinese items", labs == PANEL_ITEMS, labs)
        X.close_menu()
        time.sleep(0.3)
        ok, dims, home_zh = open_and_shoot(hwnd, "主页", HOME_PW, HOME_PH, HOME_WIN[0], HOME_WIN[1], "p2c-home-zh.png")
        check("主页 (zh baseline) opens at 600x560 and paints live content", ok and bright(home_zh) > 1200,
              f"{dims} bright={bright(home_zh)}")
        P.close_panel(560.0)
        wait_dip(hwnd, WIN0[0], WIN0[1], timeout=3.0)
        ok, dims, quick_zh = open_and_shoot(hwnd, "快捷设置", QUICK_PW, QUICK_PH, QUICK_WIN[0], QUICK_WIN[1], "p2c-quick-zh.png")
        check("快捷设置 (zh baseline) opens at 400x468 and paints live content", ok and bright(quick_zh) > 1200,
              f"{dims} bright={bright(quick_zh)}")
        P.close_panel(468.0)
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=3.0)
        check("Quick closes back to WIN0", ok, dims)
        rc = V.close_tidebar(tb, hwnd)
        tb = None
        check("default-language Tidebar exits cleanly", rc == 0, rc)

        # ---- 2. English preference persisted in the sandbox settings.json ----
        write_settings(0)
        tb, hwnd = start_tb([])
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=4.0)
        check("lang=0 (English) starts at the same 456 x 116 bar", ok, dims)
        ms, labels = dock_menu(hwnd)
        check("English dock menu localizes the mapped labels (Preset/Material/Appearance/...)",
              all(l in labels for l in EN_TOP) and not any(l in labels for l in ("预设", "材质", "外观", "动效手感", "速度", "强调色")),
              [l for l in labels if l in EN_TOP])
        check("unmapped panel-group title stays Chinese by design", SUBMENU in labels, SUBMENU in labels)
        labs = sub_labels(ms)
        check("English 面板与工具 submenu still has 14 items; first 6 mapped to English",
              len(labs) == 14 and labs[:6] == EN_SUB_FIRST6 and labs[6] == "媒体控制", labs)
        X.close_menu()
        time.sleep(0.3)

        ok, dims, quick_en = open_and_shoot(hwnd, "Quick settings", QUICK_PW, QUICK_PH, QUICK_WIN[0], QUICK_WIN[1], "p2c-quick-en.png")
        dq = diff_px(quick_zh, quick_en)
        check("Quick settings renders English copy (diff vs zh baseline)", ok and dq > 1500,
              f"{dims} diff={dq} bright={bright(quick_en)}")
        P.close_panel(468.0)
        wait_dip(hwnd, WIN0[0], WIN0[1], timeout=3.0)

        ok, dims, home_en = open_and_shoot(hwnd, "主页", HOME_PW, HOME_PH, HOME_WIN[0], HOME_WIN[1], "p2c-home-en.png")
        dh = diff_px(home_zh, home_en)
        check("Home renders English copy (diff vs zh baseline)", ok and dh > 1500,
              f"{dims} diff={dh} bright={bright(home_en)}")
        P.close_panel(560.0)
        wait_dip(hwnd, WIN0[0], WIN0[1], timeout=3.0)

        # ---- 3. hot reload: settings.json lang -1 restores the exact Chinese menu ----
        write_settings(-1)
        restored = False
        t0 = time.time()
        while time.time() - t0 < 3.5 and not restored:
            time.sleep(0.4)
            ms, labels = dock_menu(hwnd)
            if ms and all(l in labels for l in ZH_TOP) and not any(l in labels for l in ("Preset", "Motion feel", "Speed")):
                restored = True
            X.close_menu()
            time.sleep(0.2)
        check("hot reload: settings.json lang=-1 restores the exact Chinese labels", restored)
        rc = V.close_tidebar(tb, hwnd)
        tb = None
        check("English Tidebar exits cleanly", rc == 0, rc)
    finally:
        if tb is not None:
            close_tb(tb)
        # Always restore the real config dirs from the warm backup first (they were hidden).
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
