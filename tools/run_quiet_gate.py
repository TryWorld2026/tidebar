"""Run an M0 gate / verify script under a background window watchdog.

Keeps Orca main windows ("Chrome_WidgetWin_1", title "Orca") and large UWP
ApplicationFrameWindow windows minimized for the whole run so chat/mail
notifications cannot un-minimize them mid-capture and corrupt pixel checks.
Restores only windows that were already visible before the run started.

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
u.SetProcessDPIAware()


def sweep_targets():
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _lp):
        try:
            if not u.IsWindow(h) or u.IsIconic(h):
                return True
            c = ctypes.create_unicode_buffer(64)
            t = ctypes.create_unicode_buffer(64)
            u.GetClassNameW(h, c, 64)
            u.GetWindowTextW(h, t, 64)
            if c.value == "Chrome_WidgetWin_1" and t.value == "Orca":
                found.append(int(h))
                return True
            if c.value == "ApplicationFrameWindow":
                r = wintypes.RECT()
                u.GetWindowRect(h, ctypes.byref(r))
                if (r.right - r.left) * (r.bottom - r.top) > 100000:
                    found.append(int(h))
        except Exception:
            pass
        return True

    u.EnumWindows(cb, 0)
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scripts", nargs="*", default=["tools/tests/m0_gate.py"])
    ap.add_argument("--timeout-s", type=float, default=1100.0)
    args = ap.parse_args()
    scripts = args.scripts or ["tools/tests/m0_gate.py"]

    stop = threading.Event()
    guard_hwnds = set()
    stats = {"hits": 0, "sweeps": 0}
    lock = threading.Lock()

    def watch():
        while not stop.is_set():
            cur = sweep_targets()
            with lock:
                stats["sweeps"] += 1
                for h in cur:
                    guard_hwnds.add(h)
                    u.ShowWindow(h, 6)  # SW_MINIMIZE
                    stats["hits"] += 1
            stop.wait(0.1)

    initially_open = set(sweep_targets())
    guard_hwnds.update(initially_open)

    # Clear potentially stuck synthetic modifier keys once before starting.
    for vk in (0x12, 0xA4, 0xA5, 0x5B, 0x5C, 0x11, 0xA2, 0xA3, 0x10, 0xA0, 0xA1):
        u.keybd_event(vk, 0, 2, 0)
    time.sleep(0.2)

    for h in initially_open:
        u.ShowWindow(h, 6)
    time.sleep(0.6)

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
