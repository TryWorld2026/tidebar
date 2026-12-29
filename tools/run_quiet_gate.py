"""Run an M0 gate / verify script under a background-window isolation watchdog.

Keeps ALL normal pre-existing top-level app windows (browsers, Orca, editors, UWP
Settings frames) minimized for the entire run so background apps never cover test
stripes, steal focus/clicks, or corrupt pixel captures. Never touches Windows shell
surfaces (taskbar, Progman/desktop, IME/text input host, Search/Start hosts) and never
touches windows created after startup (the gate's own tidebar.exe / dummy windows).

Restores all initially visible snapshot windows in `finally` and closes Settings
windows that tests opened during the run.

Usage:
    python tools/run_quiet_gate.py                       # tools/tests/m0_gate.py
    python tools/run_quiet_gate.py --timeout-s 900 tools/verify-panels.py
"""
import argparse
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from ctypes import wintypes

ROOT = Path(__file__).resolve().parents[1]

u = ctypes.windll.user32
k = ctypes.windll.kernel32
u.SetProcessDPIAware()

SHELL_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW"}
SHELL_EXES = {
    "textinputhost.exe", "shellexperiencehost.exe", "searchhost.exe",
    "startmenuexperiencehost.exe", "shellhost.exe",
}
SETTINGS_EXES = {"systemsettings.exe", "applicationframehost.exe"}


def _exe_base(hwnd):
    pid = wintypes.DWORD(0)
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    ph = k.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not ph:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(260)
        sz = wintypes.DWORD(260)
        if k.QueryFullProcessImageNameW(ph, 0, buf, ctypes.byref(sz)):
            return buf.value.replace("\\", "/").rsplit("/", 1)[-1].lower()
    except Exception:
        pass
    finally:
        k.CloseHandle(ph)
    return ""


def _win_info(h):
    c = ctypes.create_unicode_buffer(128)
    t = ctypes.create_unicode_buffer(256)
    u.GetClassNameW(h, c, 128)
    u.GetWindowTextW(h, t, 256)
    r = wintypes.RECT()
    u.GetWindowRect(h, ctypes.byref(r))
    return c.value, t.value, (r.right - r.left) * (r.bottom - r.top)


def _is_dynamic_target(h, c, area, exe):
    if c == "Chrome_WidgetWin_1" and exe == "orca.exe":
        return True
    if c == "ApplicationFrameWindow" and area > 100000:
        return True
    if exe == "systemsettings.exe":
        return True
    return False


def snapshot_visible():
    snap = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _lp):
        try:
            if not u.IsWindowVisible(h) or u.IsIconic(h):
                return True
            c, _t, area = _win_info(h)
            if c in SHELL_CLASSES or area < 10000:
                return True
            exe = _exe_base(h)
            if exe in SHELL_EXES:
                return True
            if c == "Windows.UI.Core.CoreWindow" and exe in SHELL_EXES:
                return True
            snap.append(int(h))
        except Exception:
            pass
        return True

    u.EnumWindows(cb, 0)
    return snap


def dynamic_targets():
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _lp):
        try:
            if not u.IsWindowVisible(h) or u.IsIconic(h):
                return True
            c, _t, area = _win_info(h)
            if c in SHELL_CLASSES:
                return True
            exe = _exe_base(h)
            if exe in SHELL_EXES or exe == "explorer.exe":
                return True
            if _is_dynamic_target(h, c, area, exe):
                found.append(int(h))
        except Exception:
            pass
        return True

    u.EnumWindows(cb, 0)
    return found


def release_modifiers():
    for vk in (0x10, 0xA0, 0xA1, 0x11, 0xA2, 0xA3, 0x12, 0xA4, 0xA5, 0x5B, 0x5C):
        u.keybd_event(vk, 0, 2, 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scripts", nargs="*", default=["tools/tests/m0_gate.py"])
    ap.add_argument("--timeout-s", type=float, default=1100.0)
    args = ap.parse_args()
    scripts = args.scripts or ["tools/tests/m0_gate.py"]

    stop = threading.Event()
    stats = {"sweeps": 0, "hits": 0, "late_settings": set()}
    lock = threading.Lock()

    initially_open = snapshot_visible()
    snap_set = set(initially_open)

    release_modifiers()
    for h in initially_open:
        u.ShowWindow(h, 6)  # SW_MINIMIZE
    time.sleep(0.6)

    def watch():
        while not stop.is_set():
            try:
                with lock:
                    stats["sweeps"] += 1
                    targets = set(snap_set) | set(dynamic_targets())
                    for h in targets:
                        if u.IsWindow(h) and u.IsWindowVisible(h) and not u.IsIconic(h):
                            u.ShowWindow(h, 6)
                            stats["hits"] += 1
                            c, _t, _a = _win_info(h)
                            exe = _exe_base(h)
                            if h not in snap_set and (exe == "systemsettings.exe" or (c == "ApplicationFrameWindow" and exe == "applicationframehost.exe")):
                                stats["late_settings"].add(int(h))
            except Exception:
                pass
            stop.wait(0.1)

    th = threading.Thread(target=watch, daemon=True)
    th.start()

    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)

    t0 = time.time()
    rc = 0
    try:
        for script in scripts:
            if not (ROOT / script).is_file():
                print(f"[GUARD] script not found: {script}", flush=True)
                rc = 2
                break
            try:
                p = subprocess.run(
                    [sys.executable, "-u", script],
                    cwd=str(ROOT),
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    timeout=args.timeout_s,
                )
                out = (p.stdout or b"").decode("utf-8", errors="replace")
                sys.stdout.buffer.write(out.encode("utf-8", errors="replace"))
                sys.stdout.buffer.flush()
                rc = p.returncode
            except subprocess.TimeoutExpired:
                print(f"[GUARD] TIMEOUT: {script}", flush=True)
                rc = 1
            if rc != 0:
                break
    finally:
        stop.set()
        th.join(timeout=3)
        release_modifiers()
        # Politely close Settings windows spawned by tests (not user's original ones).
        try:
            for h in list(stats["late_settings"]):
                if u.IsWindow(h):
                    u.PostMessageW(h, 0x0010, 0, 0)  # WM_CLOSE
        except Exception:
            pass
        time.sleep(0.3)
        for h in initially_open:
            try:
                if u.IsWindow(h):
                    u.ShowWindow(h, 9)  # SW_RESTORE
            except Exception:
                pass
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)

    print(
        f"\n[GUARD] exit={rc} wall={time.time() - t0:.0f}s "
        f"watchdog_sweeps={stats['sweeps']} re_minimize_hits={stats['hits']} "
        f"restored_windows={len(initially_open)}",
        flush=True,
    )
    return rc


if __name__ == "__main__":
    sys.exit(main())
