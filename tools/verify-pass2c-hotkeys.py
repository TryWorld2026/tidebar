#!/usr/bin/env python3
"""PRD Pass 2C hotkey-table verification (G-01, real dist/tidebar.exe, sandboxed config).

Drives the real low-level hook with TIDEBAR_TEST_KEYS=1 (only synthetic keys accepted):
  1. Default table: Ctrl+Alt+F (ACT_FOCUS) opens the timer panel at 464x548; the emergency
     chord Ctrl+Alt+Shift+R (ACT_RESTORE_ALL) always closes it back to the 456x116 bar.
  2. Handover to Windows: sandbox hotkeys.json disables ACT_FOCUS (act 37, enabled 0) ->
     Ctrl+Alt+F is passed through (bar stays 456x116) while the other hotkeys still work
     (Win+A opens Quick Settings; ESC/bar click closes). hotkeys.json is not rewritten.
  3. Emergency key protection: a hand-edited hotkeys.json claiming act 40 enabled 0 is
     overridden by hotkey_table.sanitize/from_json; Ctrl+Alt+F opens the timer and
     Ctrl+Alt+Shift+R still restores. (hotkey_table's own unit tests plus pass2c pure tests
     cover set_enabled(...)=false rejection and should_handle==ACT_NONE pass-through.)

Sandbox: child APPDATA/LOCALAPPDATA -> temp dirs; real %APPDATA%\\Tidebar and
%LOCALAPPDATA%\\Tidebar are backed up/restored (content-hash manifest compared). No system
settings, no elevation prompts, no destructive actions. Exit 0 iff every check passes.
"""
import ctypes
import hashlib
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

_spec = importlib.util.spec_from_file_location("verify_panels_mod", os.path.join(ROOT, "tools", "verify-panels.py"))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)
X = P.X
V = P.V
u = P.u

u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
u.GetWindowRect.restype = wintypes.BOOL

WIN0 = (456.0, 116.0)
TIMER_WIN = (464.0, 548.0)
QUICK_WIN = (480.0, 596.0)
OUT_DIR = os.path.join(ROOT, "docs", "verify", "m2")

VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_LWIN = 0x5B
VK_F = 0x46
VK_R = 0x52
VK_A = 0x41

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
                out[os.path.relpath(fp, d)] = (len(data), hashlib.sha1(data).hexdigest())
            except OSError:
                pass
    return out


REAL_CFG_EXISTED = os.path.isdir(REAL_CFG)
REAL_LOCAL_EXISTED = os.path.isdir(REAL_LOCAL)
REAL_MANIFEST_BEFORE = (dir_manifest(REAL_CFG), dir_manifest(REAL_LOCAL))
BACKUP = tempfile.mkdtemp(prefix="tidebar-p2c-hk-backup-")
if REAL_CFG_EXISTED:
    shutil.copytree(REAL_CFG, os.path.join(BACKUP, "Roaming"))
if REAL_LOCAL_EXISTED:
    shutil.copytree(REAL_LOCAL, os.path.join(BACKUP, "Local"))

SANDBOX = tempfile.mkdtemp(prefix="tidebar-p2c-hk-")
ROAM = os.path.join(SANDBOX, "Roaming")
LOCAL = os.path.join(SANDBOX, "Local")
CFG = os.path.join(ROAM, "Tidebar")
HOTKEYS = os.path.join(CFG, "hotkeys.json")
os.makedirs(CFG, exist_ok=True)
os.makedirs(os.path.join(LOCAL, "Tidebar", "data"), exist_ok=True)
os.environ["APPDATA"] = ROAM
os.environ["LOCALAPPDATA"] = LOCAL


# ---- geometry / input helpers ----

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
    w, h, _rc, _s = win_dip(hwnd)
    return abs(w - ew) <= tol and abs(h - eh) <= tol, (round(w, 1), round(h, 1))


def _scan(vk):
    return u.MapVirtualKeyW(vk, 0) & 0xFF


def key_down(vk):
    u.keybd_event(vk, _scan(vk), 0, 0)


def key_up(vk):
    u.keybd_event(vk, _scan(vk), 2, 0)


def tap_combo(mods, vk, hold=0.045):
    """Press `mods` (in order), tap `vk`, release modifiers in reverse."""
    for m in mods:
        key_down(m)
        time.sleep(0.035)
    time.sleep(hold)
    key_down(vk)
    time.sleep(hold)
    key_up(vk)
    time.sleep(0.04)
    for m in reversed(mods):
        key_up(m)
        time.sleep(0.03)
    time.sleep(0.08)


def start_tb(extra_args, test_keys=True):
    env = dict(os.environ)
    env["TIDEBAR_NO_IMPORT"] = "1"
    env["TIDEBAR_TEST_CLASS"] = "DockProbeWindowClass"
    env["TIDEBAR_SILENT_BEEP"] = "1"
    if test_keys:
        env["TIDEBAR_TEST_KEYS"] = "1"
    else:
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
    time.sleep(1.0)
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


def write_hotkeys(bindings):
    with open(HOTKEYS, "w", encoding="utf-8") as fh:
        json.dump({"version": 1, "bindings": bindings}, fh)


def main():
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)
    tb = None
    try:
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)

        # ---- 1. default hotkey table: Ctrl+Alt+F opens the timer, emergency chord restores ----
        if os.path.exists(HOTKEYS):
            os.remove(HOTKEYS)
        tb, hwnd = start_tb(["--reset"])
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=4.0)
        check("default bar rests at 456 x 116 DIP", ok, dims)
        X.V.park_mouse()
        time.sleep(0.25)
        tap_combo([VK_CONTROL, VK_MENU], VK_F)
        ok, dims = wait_dip(hwnd, TIMER_WIN[0], TIMER_WIN[1], timeout=3.0)
        check("default Ctrl+Alt+F (ACT_FOCUS) opens the timer panel (464x548)", ok, dims)
        try:
            from PIL import ImageGrab
            time.sleep(0.35)
            rc = X.wrect(hwnd)
            pad = 24
            im = ImageGrab.grab(bbox=(rc.left - pad, rc.top - pad, rc.right + pad, rc.bottom + pad),
                                all_screens=True).convert("RGB")
            im.save(os.path.join(OUT_DIR, "p2c-hotkey-focus.png"))
        except Exception:
            pass
        tap_combo([VK_CONTROL, VK_MENU, VK_SHIFT], VK_R)
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=3.0)
        check("Ctrl+Alt+Shift+R (ACT_RESTORE_ALL) restores the 456x116 bar", ok, dims)
        rc = V.close_tidebar(tb, hwnd)
        tb = None
        check("default-table Tidebar exits cleanly", rc == 0, rc)

        # ---- 2. handover to Windows: ACT_FOCUS disabled in hotkeys.json ----
        write_hotkeys([{"act": 37, "enabled": 0, "mods": 6, "vk": 70, "tap": 0}])
        tb, hwnd = start_tb(["--reset"])
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=4.0)
        check("handover run starts at 456 x 116 DIP", ok, dims)
        X.V.park_mouse()
        time.sleep(0.25)
        tap_combo([VK_CONTROL, VK_MENU], VK_F)
        time.sleep(1.0)
        w, h, _, _ = win_dip(hwnd)
        check("disabled ACT_FOCUS: Ctrl+Alt+F is handed to Windows (bar stays 456x116)",
              abs(w - WIN0[0]) <= 3.0 and abs(h - WIN0[1]) <= 3.0, (round(w, 1), round(h, 1)))
        # other hotkeys keep working: Win+A -> Quick Settings (ACT_QUICK, qid 900 dispatch intact)
        tap_combo([VK_LWIN], VK_A)
        ok, dims = wait_dip(hwnd, QUICK_WIN[0], QUICK_WIN[1], timeout=3.0)
        check("Win+A still opens Quick Settings while ACT_FOCUS is disabled", ok, dims)
        P.close_panel(468.0)
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=3.0)
        check("Quick Settings closes back to WIN0", ok, dims)
        try:
            with open(HOTKEYS, "r", encoding="utf-8") as fh:
                hk_text = fh.read()
        except OSError:
            hk_text = ""
        check("hotkeys.json keeps the disabled binding untouched", '"act":37' in hk_text.replace(" ", "") and
              '"enabled":0' in hk_text.replace(" ", ""), hk_text[:80])
        rc = V.close_tidebar(tb, hwnd)
        tb = None
        check("handover Tidebar exits cleanly", rc == 0, rc)

        # ---- 3. emergency key cannot be disabled by a hand-edited hotkeys.json ----
        write_hotkeys([
            {"act": 40, "enabled": 0, "mods": 7, "vk": 82, "tap": 0},
            {"act": 37, "enabled": 1, "mods": 6, "vk": 70, "tap": 0},
        ])
        tb, hwnd = start_tb(["--reset"])
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=4.0)
        check("emergency-protection run starts at 456 x 116 DIP", ok, dims)
        X.V.park_mouse()
        time.sleep(0.25)
        tap_combo([VK_CONTROL, VK_MENU], VK_F)
        ok, dims = wait_dip(hwnd, TIMER_WIN[0], TIMER_WIN[1], timeout=3.0)
        check("Ctrl+Alt+F opens the timer with ACT_FOCUS enabled", ok, dims)
        tap_combo([VK_CONTROL, VK_MENU, VK_SHIFT], VK_R)
        ok, dims = wait_dip(hwnd, WIN0[0], WIN0[1], timeout=3.0)
        check("Ctrl+Alt+Shift+R still restores even when hotkeys.json says act 40 enabled 0", ok, dims)
        rc = V.close_tidebar(tb, hwnd)
        tb = None
        check("emergency-protection Tidebar exits cleanly", rc == 0, rc)
    finally:
        if tb is not None:
            close_tb(tb)
        # Release any modifier that might still be held if an exception interrupted a chord.
        for vk in (VK_SHIFT, 0xA0, 0xA1, VK_CONTROL, 0xA2, 0xA3, VK_MENU, 0xA4, 0xA5, VK_LWIN, 0x5C):
            try:
                u.keybd_event(vk, _scan(vk), 2, 0)
            except Exception:
                pass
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
