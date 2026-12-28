#!/usr/bin/env python3
"""Black-box regression suite for PRD F-04 motion feel (Springy / Calm, speed tiers, reduced motion).

Drives the real dist/tidebar.exe against two throwaway Win32 dummy apps:
  1. The dock menu exposes two new submenus: 动效手感 (弹跳 Springy / 平静 Calm) and 速度
     (快 / 标准 / 慢); defaults are Springy + 标准.
  2. Picking 平静 Calm / 慢 rewrites settings.json (motion/speed), moves the radio checkmarks,
     and leaves the bar geometry untouched (503 DIP with two slots).
  3. Both settings survive a Tidebar restart launched without --reset.
  4. Hand-editing settings.json (motion=0, speed=0) hot-reloads within a couple of seconds and
     the menu checkmarks follow.
  5. CLI flags --motion=calm --speed=slow override the settings file for that launch without
     rewriting it.
  6. --no-anim (reduced motion) still launches, keeps the bar interactive and does not alter
     the persisted motion/speed settings.

The user's %APPDATA%\\Tidebar state is backed up before the run and restored afterwards.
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
CFG_DIR = os.path.join(os.environ["APPDATA"], "Tidebar")
CFG_FILE = os.path.join(CFG_DIR, "settings.json")

_spec = importlib.util.spec_from_file_location("verify_x01_mod", os.path.join(ROOT, "tools", "verify-x01.py"))
X = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(X)
V = X.V

u = X.u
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
u.SetProcessDPIAware()
u.GetMenuItemCount.argtypes = [wintypes.HMENU]
u.GetMenuStringW.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.LPWSTR, ctypes.c_int, wintypes.UINT]
u.GetMenuItemRect.argtypes = [wintypes.HWND, wintypes.HMENU, wintypes.UINT, ctypes.POINTER(wintypes.RECT)]
u.GetMenuState.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.UINT]
u.GetMenuState.restype = wintypes.UINT

# ---- layout.blood geometry mirrored for 2 groups, default tier (standard), bottom position ----
PAD_X, PITCH = 40.0, 52.0
APPS2 = 99.0 + PITCH * 2.0   # 203
W_ALL = APPS2 + 16.0 + 132.0 + 16.0 + 56.0 + 16.0 + 156.0 + PAD_X * 2.0  # 675.33 (incl. E-01 sys capsule)

FEEL_SUB = "动效手感"
SPEED_SUB = "速度"
FEEL_ITEMS = ["弹跳 Springy", "平静 Calm"]
SPEED_ITEMS = ["快", "标准", "慢"]

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


def wdip(hwnd):
    rc = X.wrect(hwnd)
    s = X.scale_of(hwnd)
    return (rc.right - rc.left) / s, (rc.bottom - rc.top) / s


def wait_width(hwnd, exp, tol=2.5, timeout=3.0):
    t0 = time.time()
    w = 0.0
    while time.time() - t0 < timeout:
        X.pump()
        w = wdip(hwnd)[0]
        if abs(w - exp) <= tol:
            return True, round(w, 1)
        time.sleep(0.08)
    return False, round(wdip(hwnd)[0], 1)


def hmenu_of(m):
    return u.SendMessageW(m, 0x01E1, 0, 0)


def item_labels(hm):
    labels = []
    for i in range(u.GetMenuItemCount(hm)):
        buf = ctypes.create_unicode_buffer(160)
        u.GetMenuStringW(hm, i, buf, 160, 0x400)
        labels.append(buf.value)
    return labels


def menu_items(ms):
    hm = hmenu_of(ms[0][0])
    labels = item_labels(hm)
    states = {}
    for i, lab in enumerate(labels):
        states[lab] = bool(u.GetMenuState(hm, i, 0x400) & 0x8)
    return labels, states


def open_dock_menu():
    X.V.park_mouse()
    time.sleep(0.25)
    return X.open_menu_pt(g_hwnd, PAD_X + APPS2 - 18.0, 58.0)


def hover_submenu(ms, parent_label, child_needle):
    """Hover a named top-level dock entry and return (submenu window, labels)."""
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


def close_menu_safe():
    for _ in range(4):
        if not X.menus():
            return
        could = False
        for m in X.menus():
            try:
                u.SendMessageW(m[0], 0x001F, 0, 0)  # WM_CANCELMODE
                could = True
            except Exception:
                pass
        if not could:
            break
        time.sleep(0.15)


def dock_menu_idle():
    for _ in range(3):
        if not X.menus():
            break
        u.keybd_event(0x1B, 0, 0, 0)
        time.sleep(0.06)
        u.keybd_event(0x1B, 0, 2, 0)
        time.sleep(0.2)


def submenu_state(parent_label, child_needle, item_keys):
    """Open the dock menu, hover a submenu and return ({label: checked}, labels)."""
    m = open_dock_menu()
    if not m:
        return None, []
    sm, labs = hover_submenu(m, parent_label, child_needle)
    if sm is None:
        dock_menu_idle()
        return None, labs
    hm = hmenu_of(sm[0])
    got = {}
    for i, lab in enumerate(labs):
        got[lab] = bool(u.GetMenuState(hm, i, 0x400) & 0x8)
    dock_menu_idle()
    return {k: got.get(k) for k in item_keys}, labs


def pick_submenu_item(parent_label, child_needle, item_label):
    """Open the dock menu, hover a submenu and click one of its items."""
    X.V.park_mouse()
    time.sleep(0.2)
    m = open_dock_menu()
    if not m:
        return False, []
    sm, labs = hover_submenu(m, parent_label, child_needle)
    if sm is None:
        dock_menu_idle()
        return False, labs
    hm = hmenu_of(sm[0])
    pos = None
    for i, lab in enumerate(labs):
        if lab == item_label:
            pos = i
            break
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
    time.sleep(0.9)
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


def start_tidebar_args(extra):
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


def main():
    global g_hwnd
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    cc = shutil.which("clang++") or shutil.which("g++")
    if not cc:
        print("FAIL: no clang++/g++ to build dummy apps")
        return 1

    tmp = tempfile.mkdtemp(prefix="tidebar-motion-")
    base_exe = os.path.join(tmp, "motion_base.exe")
    src = os.path.join(ROOT, "tools", "dummy_window.cpp")
    r = subprocess.run([cc, "-O2", "-mwindows", src, "-o", base_exe], capture_output=True, text=True)
    if r.returncode != 0:
        print("FAIL: dummy compile failed:", r.stderr)
        shutil.rmtree(tmp, ignore_errors=True)
        return 1
    exes = []
    for i in range(2):
        e = os.path.join(tmp, f"motion_app{i}.exe")
        shutil.copyfile(base_exe, e)
        exes.append(e)

    backup_dir = None
    if os.path.isdir(CFG_DIR):
        backup_dir = os.path.join(tmp, "cfg_backup")
        shutil.copytree(CFG_DIR, backup_dir)

    dummies = []
    tb = None
    g_hwnd = 0
    try:
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        subprocess.run(["taskkill", "/F", "/FI", "IMAGENAME eq motion_app*.exe"], capture_output=True)

        rcw = wintypes.RECT()
        u.SystemParametersInfoW(0x0030, 0, ctypes.byref(rcw), 0)
        sw = (u.GetDpiForSystem() or 96) / 96.0
        dock_top = int(rcw.bottom - 104 * sw - 16 * sw)
        dock_bot = int(rcw.bottom - 16 * sw)
        bgw = 1100
        bgx = int((rcw.left + rcw.right - bgw) // 2)
        bgy = int(dock_top - 140)
        X.make_stripes(bgx, bgy, bgw, int(dock_bot + 50 - bgy))

        names = ["Motion Alpha", "Motion Beta"]
        for i in range(2):
            dummies.append(subprocess.Popen([exes[i], names[i], str(12 + i), str(rcw.left + 60 + i * 300), str(rcw.top + 40)]))
        for _ in range(25):
            X.pump()
            time.sleep(0.04)
        for _ in range(40):
            h = u.FindWindowW("DockProbeWindowClass", names[0])
            if h and u.IsWindow(h):
                break
            time.sleep(0.05)

        # ---- 1. Default bar; dock menu gains two motion submenus ----
        tb, g_hwnd = V.start_tidebar(ROOT, ["--reset"])
        ok, w = wait_width(g_hwnd, W_ALL, timeout=4.0)
        check("default bar with two slot apps is 503 DIP", ok, w)

        m = open_dock_menu()
        labels, _states = menu_items(m)
        check("dock menu opens", bool(m), labels[:8])
        check("dock menu lists 动效手感 and 速度 submenus", FEEL_SUB in labels and SPEED_SUB in labels, labels)
        check("motion items are not top-level entries", all(x not in labels for x in FEEL_ITEMS + SPEED_ITEMS), labels)
        dock_menu_idle()

        st, labs = submenu_state(FEEL_SUB, "弹跳 Springy", FEEL_ITEMS)
        check("动效手感 submenu has Springy and Calm", labs == FEEL_ITEMS, labs)
        check("default motion is 弹跳 Springy", st == {FEEL_ITEMS[0]: True, FEEL_ITEMS[1]: False}, st)

        st, labs = submenu_state(SPEED_SUB, "标准", SPEED_ITEMS)
        check("速度 submenu lists 快 / 标准 / 慢", labs == SPEED_ITEMS, labs)
        check("default speed is 标准", st == {SPEED_ITEMS[0]: False, SPEED_ITEMS[1]: True, SPEED_ITEMS[2]: False}, st)

        # ---- 2. Pick Calm and slow; persisted and reflected in the menu ----
        okp, labs = pick_submenu_item(FEEL_SUB, "弹跳 Springy", "平静 Calm")
        check("pick 平静 Calm in submenu", okp, labs)
        check("motion persisted as 1", read_cfg_retry("motion", 1) == 1, read_cfg().get("motion"))
        st, _ = submenu_state(FEEL_SUB, "弹跳 Springy", FEEL_ITEMS)
        check("menu shows 平静 Calm checked", st == {FEEL_ITEMS[0]: False, FEEL_ITEMS[1]: True}, st)
        ok, w = wait_width(g_hwnd, W_ALL, timeout=1.2)
        check("motion feel leaves bar width unchanged (503 DIP)", ok, w)

        okp, labs = pick_submenu_item(SPEED_SUB, "标准", "慢")
        check("pick 慢 in speed submenu", okp, labs)
        check("speed persisted as 2", read_cfg_retry("speed", 2) == 2, read_cfg().get("speed"))
        st, _ = submenu_state(SPEED_SUB, "标准", SPEED_ITEMS)
        check("menu shows 慢 checked", st == {SPEED_ITEMS[0]: False, SPEED_ITEMS[1]: False, SPEED_ITEMS[2]: True}, st)

        # ---- 3. Restart without --reset: both settings survive ----
        X.V.park_mouse()
        vrc = V.close_tidebar(tb, g_hwnd)
        tb = None
        check("clean shutdown before restart", vrc == 0, vrc)
        time.sleep(0.4)
        tb, g_hwnd = start_tidebar_args([])
        ok, w = wait_width(g_hwnd, W_ALL, timeout=4.0)
        check("bar returns after restart (503 DIP)", ok, w)
        st_f, _ = submenu_state(FEEL_SUB, "弹跳 Springy", FEEL_ITEMS)
        st_s, _ = submenu_state(SPEED_SUB, "标准", SPEED_ITEMS)
        check("motion (Calm) survives restart", st_f == {FEEL_ITEMS[0]: False, FEEL_ITEMS[1]: True}, st_f)
        check("speed (慢) survives restart", st_s == {SPEED_ITEMS[0]: False, SPEED_ITEMS[1]: False, SPEED_ITEMS[2]: True}, st_s)

        # ---- 4. Hot reload: hand edit settings.json back to Springy + fast ----
        write_cfg_patch(motion=0, speed=0)
        deadline = time.time() + 4.0
        st_f, st_s = None, None
        while time.time() < deadline:
            X.pump()
            time.sleep(0.45)
            st_f, _ = submenu_state(FEEL_SUB, "弹跳 Springy", FEEL_ITEMS)
            st_s, _ = submenu_state(SPEED_SUB, "标准", SPEED_ITEMS)
            if st_f == {FEEL_ITEMS[0]: True, FEEL_ITEMS[1]: False} and st_s == {SPEED_ITEMS[0]: True, SPEED_ITEMS[1]: False, SPEED_ITEMS[2]: False}:
                break
        check("hot reload applies motion=0 (Springy)", st_f == {FEEL_ITEMS[0]: True, FEEL_ITEMS[1]: False}, st_f)
        check("hot reload applies speed=0 (快)", st_s == {SPEED_ITEMS[0]: True, SPEED_ITEMS[1]: False, SPEED_ITEMS[2]: False}, st_s)

        # ---- 5. CLI override --motion=calm --speed=slow wins over the file, without rewriting it ----
        X.V.park_mouse()
        vrc = V.close_tidebar(tb, g_hwnd)
        tb = None
        check("clean shutdown before CLI override start", vrc == 0, vrc)
        time.sleep(0.4)
        tb, g_hwnd = start_tidebar_args(["--motion=calm", "--speed=slow"])
        ok, w = wait_width(g_hwnd, W_ALL, timeout=4.0)
        check("bar returns with CLI motion flags (503 DIP)", ok, w)
        st_f, _ = submenu_state(FEEL_SUB, "弹跳 Springy", FEEL_ITEMS)
        st_s, _ = submenu_state(SPEED_SUB, "标准", SPEED_ITEMS)
        check("--motion=calm shows Calm checked", st_f == {FEEL_ITEMS[0]: False, FEEL_ITEMS[1]: True}, st_f)
        check("--speed=slow shows 慢 checked", st_s == {SPEED_ITEMS[0]: False, SPEED_ITEMS[1]: False, SPEED_ITEMS[2]: True}, st_s)
        cfg_after = read_cfg()
        check("CLI overrides do not rewrite settings.json", cfg_after.get("motion") == 0 and cfg_after.get("speed") == 0,
              (cfg_after.get("motion"), cfg_after.get("speed")))

        # ---- 6. --no-anim (reduced motion) still runs, stays interactive, keeps persisted settings ----
        X.V.park_mouse()
        vrc = V.close_tidebar(tb, g_hwnd)
        tb = None
        check("clean shutdown before --no-anim start", vrc == 0, vrc)
        time.sleep(0.4)
        tb, g_hwnd = start_tidebar_args(["--no-anim"])
        ok, w = wait_width(g_hwnd, W_ALL, timeout=4.0)
        check("--no-anim starts with the normal bar (503 DIP)", ok, w)
        hwnd_a = u.FindWindowW("DockProbeWindowClass", names[0])
        hwnd_b = u.FindWindowW("DockProbeWindowClass", names[1])
        u.ShowWindow(hwnd_b, 9)  # SW_RESTORE
        u.SetForegroundWindow(hwnd_b)
        time.sleep(0.3)
        rc = X.wrect(g_hwnd)
        s = X.scale_of(g_hwnd)
        slot0_x = rc.left + 115.5 * s
        slot0_y = rc.top + 58.0 * s
        X.mmove(int(slot0_x), int(slot0_y))
        time.sleep(0.35)
        u.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.03)
        u.mouse_event(0x0004, 0, 0, 0, 0)
        activated = False
        t0 = time.time()
        while time.time() - t0 < 3.0:
            X.pump()
            if u.GetForegroundWindow() == hwnd_a:
                activated = True
                break
            time.sleep(0.05)
        check("--no-anim click still activates the slot window", activated, u.GetForegroundWindow())
        time.sleep(0.5)
        st_f, _ = submenu_state(FEEL_SUB, "弹跳 Springy", FEEL_ITEMS)
        st_s, _ = submenu_state(SPEED_SUB, "标准", SPEED_ITEMS)
        check("--no-anim keeps menu states from settings.json", st_f == {FEEL_ITEMS[0]: True, FEEL_ITEMS[1]: False} and st_s == {SPEED_ITEMS[0]: True, SPEED_ITEMS[1]: False, SPEED_ITEMS[2]: False},
              (st_f, st_s))
        cfg_after = read_cfg()
        check("--no-anim does not rewrite settings.json", cfg_after.get("motion") == 0 and cfg_after.get("speed") == 0,
              (cfg_after.get("motion"), cfg_after.get("speed")))
    finally:
        try:
            if tb is not None and tb.poll() is None:
                try:
                    V.close_tidebar(tb, g_hwnd)
                except Exception:
                    tb.kill()
        except Exception:
            pass
        for p in dummies:
            if p.poll() is None:
                try:
                    p.terminate()
                    p.wait(timeout=2)
                except Exception:
                    p.kill()
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        if backup_dir is not None:
            shutil.copytree(backup_dir, CFG_DIR)
        shutil.rmtree(tmp, ignore_errors=True)

    failed = sum(1 for _, ok, _ in results if not ok)
    print("SUMMARY %d/%d passed" % (len(results) - failed, len(results)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
