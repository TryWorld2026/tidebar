#!/usr/bin/env python3
"""Tidebar M8 long-soak stability harness (24h native, short smoke via --duration-s / --minutes).

What it does (real GUI, isolated config, never touches other programs):
  1. Preflight: dist/tidebar.exe exists; NO other tidebar.exe is running (errors out instead of
     killing someone else's process); clang++/g++ available for the dummy windows.
  2. Backup + isolate %APPDATA%\\Tidebar (restored in finally), optionally minimize the Orca
     window (title "Orca", class Chrome_WidgetWin_1) so an unattended run is not obscured
     (restored in finally).
  3. Compile 4 dummy_window.cpp helpers (4 exe copies -> 4 dock groups) and start
     `dist/tidebar.exe --reset` with TIDEBAR_NO_IMPORT=1 / TIDEBAR_TEST_CLASS=DockProbeWindowClass.
  4. Warm up 20s, then run one warm-up tour of every panel/window-switch/broadcast so one-time
     lazy allocations land in the baseline instead of being misread as a leak (--no-warmup-tour
     disables the tour). A 3s settle follows, then the baseline sample is taken.
  5. Every --interval-s seconds (default 15s) rotate three event types:
       (a) open + close one of 开始菜单 / 快捷设置 / 剪贴板历史 / 主页 via the dock menu's
           面板与工具 submenu (same path as tools/verify-panels.py);
       (b) click/hover one of our own dummy windows (simulated window switch) and click back
           to the dock;
       (c) post RegisterWindowMessageW("TaskbarCreated") to HWND_BROADCAST (simulated Explorer
           restart). A real explorer.exe restart runs ONLY with --allow-real-explorer-restart.
  6. Every 5s sample GDI / USER / HANDLE / PrivateUsage / CPU seconds of the Tidebar process and
     send SendMessageTimeoutW(WM_NULL, timeout=1000ms) as a responsiveness heartbeat.
  7. Fail fast (write result:"FAIL" + site values) when:
       - Tidebar exited (crash) or the heartbeat timed out (hung);
       - GDI, USER or HANDLE net growth vs baseline > 5%, or PrivateUsage net growth > 15%,
         for two CONSECUTIVE samples (transient jitter tolerated);
       - fewer than half of the soak events succeeded (after >= 3 attempts).
  8. Normal end: close panels/menus, post WM_CLOSE, require exit code 0, then restore config,
     stop only our own dummy processes, restore Orca, remove temp files, write the JSON report.

Safety: explorer.exe is NEVER killed unless --allow-real-explorer-restart is passed explicitly;
only processes spawned by this script are terminated; the user's %APPDATA%\\Tidebar is restored.

Examples:
    python tools/soak_stability.py --duration-s 120 --out docs/verify/soak-smoke.json
    python tools/soak_stability.py --minutes 30 --out docs/verify/soak-30m.json
    python tools/soak_stability.py --duration-s 86400 --out docs/verify/soak-report.json
"""

from __future__ import annotations

import argparse
import ctypes
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from ctypes import wintypes
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "dist", "tidebar.exe")
DUMMY_SRC = os.path.join(ROOT, "tools", "dummy_window.cpp")
CFG_DIR = os.path.join(os.environ.get("APPDATA", ""), "Tidebar")
DEFAULT_OUT = "docs/verify/soak-report.json"
DEFAULT_DURATION_S = 86400.0

WARMUP_S = 20.0
WARMUP_SETTLE_S = 3.0
SAMPLE_INTERVAL_S = 5.0
HEARTBEAT_TIMEOUT_MS = 1000
THRESHOLD_HANDLE_GDI_PCT = 5.0
THRESHOLD_PRIVATE_PCT = 15.0
CONSECUTIVE_SAMPLES = 2
FULL_24H_MIN_SECONDS = 86000.0
MAX_STORED_ERRORS = 100

PANELS = ["开始菜单", "快捷设置", "剪贴板历史", "主页"]
EVENT_KINDS = ("panel", "window_switch", "taskbar_broadcast")
SUBMENU = "面板与工具"

# Dock geometry from src/layout.blood at the default tier (mirrors tools/verify-panels.py).
PAD_X, PAD_Y, PILL_H, GAP = 40.0, 30.0, 56.0, 16.0
CLOCK_W, DESK_W, SYS_W = 132.0, 56.0, 156.0
BAR0 = 376.0
CLOCK_RIGHT_OFFSET = PAD_X + SYS_W + GAP + DESK_W + GAP + CLOCK_W * 0.5  # 350 DIP from right edge
IDLE_MAX_HEIGHT_DIP = 180.0  # closed bar is 116 DIP; every opened panel is >= 400 DIP

WM_NULL = 0x0000
WM_CLOSE = 0x0010
HWND_BROADCAST = 0xFFFF
SW_MINIMIZE = 6
SW_RESTORE = 9
SMTO_NORMAL = 0x0000
ERROR_TIMEOUT = 1460
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

IS_WIN = os.name == "nt"
LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t

u32 = k32 = psapi = None


def _setup_win32() -> None:
    global u32, k32, psapi
    if not IS_WIN:
        return
    u32 = ctypes.WinDLL("user32")
    k32 = ctypes.WinDLL("kernel32")
    psapi = ctypes.WinDLL("psapi")

    u32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    u32.FindWindowW.restype = wintypes.HWND
    u32.IsWindow.argtypes = [wintypes.HWND]
    u32.IsWindow.restype = wintypes.BOOL
    u32.IsWindowVisible.argtypes = [wintypes.HWND]
    u32.IsWindowVisible.restype = wintypes.BOOL
    u32.IsIconic.argtypes = [wintypes.HWND]
    u32.IsIconic.restype = wintypes.BOOL
    u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    u32.ShowWindow.restype = wintypes.BOOL
    u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u32.GetWindowRect.restype = wintypes.BOOL
    u32.GetDpiForWindow.argtypes = [wintypes.HWND]
    u32.GetDpiForWindow.restype = ctypes.c_uint
    u32.GetDpiForSystem.argtypes = []
    u32.GetDpiForSystem.restype = ctypes.c_uint
    u32.GetForegroundWindow.argtypes = []
    u32.GetForegroundWindow.restype = wintypes.HWND
    u32.SetForegroundWindow.argtypes = [wintypes.HWND]
    u32.SetForegroundWindow.restype = wintypes.BOOL
    u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    u32.GetWindowThreadProcessId.restype = wintypes.DWORD
    u32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u32.GetClassNameW.restype = ctypes.c_int
    u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u32.GetWindowTextW.restype = ctypes.c_int
    u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
    u32.PostMessageW.restype = wintypes.BOOL
    u32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
    u32.SendMessageW.restype = LRESULT
    u32.SendMessageTimeoutW.argtypes = [
        wintypes.HWND, wintypes.UINT, WPARAM, LPARAM, wintypes.UINT, wintypes.UINT,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    u32.SendMessageTimeoutW.restype = LRESULT
    u32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
    u32.RegisterWindowMessageW.restype = wintypes.UINT
    u32.GetMenuItemCount.argtypes = [wintypes.HMENU]
    u32.GetMenuItemCount.restype = ctypes.c_int
    u32.GetMenuStringW.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.LPWSTR, ctypes.c_int, wintypes.UINT]
    u32.GetMenuStringW.restype = ctypes.c_int
    u32.GetMenuItemRect.argtypes = [wintypes.HWND, wintypes.HMENU, wintypes.UINT, ctypes.POINTER(wintypes.RECT)]
    u32.GetMenuItemRect.restype = wintypes.BOOL
    u32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    u32.SetCursorPos.restype = wintypes.BOOL
    u32.MapVirtualKeyW.argtypes = [ctypes.c_uint, ctypes.c_uint]
    u32.MapVirtualKeyW.restype = ctypes.c_uint
    u32.GetGuiResources.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    u32.GetGuiResources.restype = wintypes.DWORD
    u32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    u32.SystemParametersInfoW.restype = wintypes.BOOL
    u32.SetWindowPos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT,
    ]
    u32.SetWindowPos.restype = wintypes.BOOL
    u32.SetProcessDPIAware()

    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL
    k32.GetProcessHandleCount.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k32.GetProcessHandleCount.restype = wintypes.BOOL
    k32.GetProcessTimes.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME),
    ]
    k32.GetProcessTimes.restype = wintypes.BOOL
    k32.SetLastError.argtypes = [wintypes.DWORD]
    k32.SetLastError.restype = None
    k32.GetLastError.argtypes = []
    k32.GetLastError.restype = wintypes.DWORD

    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL


class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


_setup_win32()


class CrashError(RuntimeError):
    pass


class SoakRunner:
    def __init__(self, args, report: dict, tmp: str, requested_s: float):
        self.args = args
        self.report = report
        self.tmp = tmp
        self.requested = requested_s
        self.x = None  # tools/verify-x01.py helpers (menus / mouse / pumping)
        self.tb = None
        self.hwnd = 0
        self.dummy_procs = []
        self.dummy_titles = []
        self.dummy_hwnds = []
        self.backup = None
        self.orca_minimized = []
        self.last_sample = None
        self.baseline = None
        self.t_measure_start = 0.0
        self.measured_end = 0.0
        self.failed = False
        self.error_total = 0
        self.samples = 0
        self.streak_handle_gdi = 0
        self.streak_private = 0
        self.attempts = 0
        self.successes = 0
        self.panel_idx = 0
        self.win_idx = 0
        self.event_idx = 0
        self._idle_warned = False
        self._warned_real_explorer = False

    # ------------------------------------------------------------------ driver / helpers
    def load_driver(self) -> None:
        spec = importlib.util.spec_from_file_location("tidebar_soak_verify_x01", os.path.join(ROOT, "tools", "verify-x01.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.u.GetForegroundWindow.argtypes = []
        mod.u.GetForegroundWindow.restype = wintypes.HWND
        self.x = mod

    def utc_now(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def add_error(self, msg: str) -> None:
        self.error_total += 1
        errs = self.report.setdefault("errors", [])
        if len(errs) < MAX_STORED_ERRORS:
            errs.append(msg)
        else:
            self.report["errors_truncated"] = True
        self.report["error_count"] = self.error_total

    def fail_now(self, reason: str, detail: str, extra: dict | None = None) -> bool:
        self.failed = True
        self.report["result"] = "FAIL"
        if not self.report.get("failure"):
            failure = {
                "reason": reason,
                "detail": detail,
                "at_seconds": round(self.last_sample["t"], 3) if self.last_sample else None,
            }
            if extra:
                failure.update(extra)
            self.report["failure"] = failure
        self.add_error(f"{reason}: {detail}")
        print(f"[soak] FAIL {reason}: {detail}", flush=True)
        return False

    def win_dip(self) -> tuple[float, float, float]:
        rc = wintypes.RECT()
        u32.GetWindowRect(self.hwnd, ctypes.byref(rc))
        dpi = u32.GetDpiForWindow(self.hwnd) or 96
        s = dpi / 96.0
        return (rc.right - rc.left) / s, (rc.bottom - rc.top) / s, s

    def panel_height_dip(self) -> float:
        try:
            return self.win_dip()[1]
        except Exception:
            return 0.0

    def is_idle(self) -> bool:
        return self.panel_height_dip() <= IDLE_MAX_HEIGHT_DIP

    def wait_rect_stable(self, timeout: float = 0.6, step: float = 0.05, need: int = 2) -> bool:
        """Wait until the Tidebar window rect stops changing (spring retract can still move width)."""
        rc_prev = None
        same = 0
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            try:
                self.x.pump()
            except Exception:
                pass
            rc = wintypes.RECT()
            if not u32.GetWindowRect(self.hwnd, ctypes.byref(rc)):
                return False
            cur = (rc.left, rc.top, rc.right, rc.bottom)
            if cur == rc_prev:
                same += 1
                if same >= need:
                    return True
            else:
                rc_prev = cur
                same = 1
            time.sleep(step)
        return False

    def wait_idle(self, timeout: float) -> bool:
        """Wait until the window is a settled closed bar (116 DIP, stable rect)."""
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            try:
                self.x.pump()
            except Exception:
                pass
            try:
                if self.panel_height_dip() <= IDLE_MAX_HEIGHT_DIP:
                    left = max(0.08, min(0.6, timeout - (time.monotonic() - t0)))
                    if self.wait_rect_stable(left) and self.panel_height_dip() <= IDLE_MAX_HEIGHT_DIP:
                        return True
            except Exception:
                return False
            time.sleep(0.05)
        return self.is_idle()

    def key_tap(self, vk: int, hold: float = 0.04, gap: float = 0.14) -> None:
        scan = u32.MapVirtualKeyW(vk, 0) & 0xFF
        u32.keybd_event(vk, scan, 0, 0)
        time.sleep(hold)
        u32.keybd_event(vk, scan, 2, 0)
        time.sleep(gap)

    def click_bar_neutral(self) -> None:
        rc = wintypes.RECT()
        u32.GetWindowRect(self.hwnd, ctypes.byref(rc))
        s = (u32.GetDpiForWindow(self.hwnd) or 96) / 96.0
        w = (rc.right - rc.left) / s
        h = (rc.bottom - rc.top) / s
        ox = max(12.0, (w - BAR0) * 0.5)
        x = rc.left + (ox + 8.0) * s
        y = rc.top + (h - PAD_Y - PILL_H * 0.5) * s
        u32.SetCursorPos(int(round(x)), int(round(y)))
        time.sleep(0.12)
        u32.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.04)
        u32.mouse_event(0x0004, 0, 0, 0, 0)
        time.sleep(0.25)
        try:
            self.x.V.park_mouse()
        except Exception:
            pass

    def ensure_idle(self) -> bool:
        # Always dismiss any open popup menu first (cheap when none is open) so sampling
        # never happens while Tidebar's UI thread is inside a modal TrackPopupMenu loop.
        try:
            self.x.close_menu()
        except Exception:
            pass
        try:
            self.x.V.park_mouse()
        except Exception:
            pass
        if self.wait_idle(0.35):
            return True
        self.key_tap(0x1B)
        if self.wait_idle(1.0):
            return True
        if self.panel_height_dip() > IDLE_MAX_HEIGHT_DIP:
            try:
                self.click_bar_neutral()
            except Exception:
                pass
            if self.wait_idle(1.2):
                return True
            self.key_tap(0x1B)
            if self.wait_idle(1.0):
                return True
        ok = self.is_idle()
        if not ok and not self._idle_warned:
            self._idle_warned = True
            self.add_error(f"helpers: window stuck open (height {self.panel_height_dip():.1f} DIP) while trying to return to the bar")
        return ok

    # ------------------------------------------------------------------ dock menu panel driver
    def hmenu(self, ms) -> int:
        return int(self.x.u.SendMessageW(ms[0][0], 0x01E1, 0, 0))

    def menu_labels_of(self, hm) -> list[str]:
        labels = []
        for i in range(int(self.x.u.GetMenuItemCount(hm))):
            buf = ctypes.create_unicode_buffer(200)
            self.x.u.GetMenuStringW(hm, i, buf, 200, 0x400)
            labels.append(buf.value)
        return labels

    def open_dock_menu(self):
        self.x.V.park_mouse()
        time.sleep(0.2)
        w = self.win_dip()[0]
        clock_cx = max(PAD_X + CLOCK_W * 0.5, w - CLOCK_RIGHT_OFFSET)
        ms = self.x.open_menu_pt(self.hwnd, clock_cx, 58.0)
        if not ms:
            return None, []
        return ms, self.x.menu_labels(ms)

    def hover_sub(self, ms, parent: str):
        if not ms:
            return None, []
        ph = ms[0][0]
        hm = self.hmenu(ms)
        labels = self.menu_labels_of(hm)
        idx = None
        for i, label in enumerate(labels):
            if parent in label:
                idx = i
                break
        if idx is None:
            return None, []
        ir = wintypes.RECT()
        self.x.u.GetMenuItemRect(ph, hm, idx, ctypes.byref(ir))
        cx, cy = (ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2
        self.x.mmove(cx, cy)
        t0 = time.monotonic()
        while time.monotonic() - t0 < 2.0:
            self.x.pump()
            for m in self.x.menus():
                if m[0] == ph:
                    continue
                labs = self.menu_labels_of(self.hmenu([m]))
                if labs and any(parent not in lab for lab in labs):
                    return m, labs
            time.sleep(0.08)
        return None, []

    def toggle_panel(self, child: str) -> tuple[bool, bool]:
        """Open `child` from 面板与工具, confirm the window grew, then close it back to the bar."""
        item_missing = False
        opened = False
        if not self.wait_idle(0.35):
            self.ensure_idle()
        for _ in range(3):
            self.x.close_menu()
            ms, labels = self.open_dock_menu()
            if not ms:
                time.sleep(0.25)
                continue
            if not any(SUBMENU in lab for lab in labels):
                self.x.close_menu()
                time.sleep(0.25)
                continue
            sm, labs = self.hover_sub(ms, SUBMENU)
            if sm is None:
                self.x.close_menu()
                time.sleep(0.25)
                continue
            pos = None
            for i, lab in enumerate(labs):
                if lab == child or lab.startswith(child):
                    pos = i
                    break
            if pos is None:
                item_missing = True
                self.x.close_menu()
                time.sleep(0.2)
                break
            hm = self.hmenu(sm)
            ir = wintypes.RECT()
            self.x.u.GetMenuItemRect(sm[0], hm, pos, ctypes.byref(ir))
            if ir.right <= ir.left or ir.bottom <= ir.top:
                # Rare: item rect not ready; estimate from the submenu window rect.
                found = None
                for m in self.x.menus():
                    if m[0] == sm[0]:
                        found = m
                        break
                if found is None:
                    self.x.close_menu()
                    time.sleep(0.25)
                    continue
                px = (found[1] + found[3]) // 2
                py = int(found[2] + (pos + 1.5) * 24)
            else:
                px = (ir.left + ir.right) // 2
                py = (ir.top + ir.bottom) // 2
            self.x.mmove(px, py)
            time.sleep(0.3)
            self.x.mclick(px, py, hover=0.1)
            # Wait for the panel window to grow (>= 400 DIP tall).
            t0 = time.monotonic()
            while time.monotonic() - t0 < 3.0:
                self.x.pump()
                if self.panel_height_dip() > IDLE_MAX_HEIGHT_DIP:
                    opened = True
                    break
                time.sleep(0.06)
            break
        if item_missing:
            self.ensure_idle()
            return False, True
        if not opened:
            self.ensure_idle()
            return False, self.is_idle()
        self.x.V.park_mouse()
        time.sleep(0.35)
        closed = self.close_panel_to_bar()
        return opened, closed

    def close_panel_to_bar(self) -> bool:
        self.key_tap(0x1B)
        if self.wait_idle(1.2):
            return True
        if self.panel_height_dip() > IDLE_MAX_HEIGHT_DIP:
            try:
                self.click_bar_neutral()
            except Exception:
                pass
            if self.wait_idle(1.5):
                return True
        self.key_tap(0x1B)
        return self.wait_idle(1.2)

    # ------------------------------------------------------------------ events
    def switch_window(self) -> bool:
        if not self.dummy_hwnds:
            return False
        idx = self.win_idx % len(self.dummy_hwnds)
        self.win_idx += 1
        h = self.dummy_hwnds[idx]
        if not (h and u32.IsWindow(h)):
            h = u32.FindWindowW("DockProbeWindowClass", self.dummy_titles[idx])
            self.dummy_hwnds[idx] = h
        if not (h and u32.IsWindow(h)):
            raise RuntimeError(f"dummy window {self.dummy_titles[idx]!r} is gone")
        prev_fg = u32.GetForegroundWindow()
        rc = wintypes.RECT()
        u32.GetWindowRect(h, ctypes.byref(rc))
        cx = (rc.left + rc.right) // 2
        cy = (rc.top + rc.bottom) // 2
        # Raise our own dummy window above any unrelated app so the simulated click can only hit it.
        u32.SetWindowPos(h, wintypes.HWND(0), 0, 0, 0, 0,
                         SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
        self.x.mmove(cx - 18, cy - 10)
        time.sleep(0.08)
        self.x.mmove(cx, cy)
        time.sleep(0.15)
        self.x.mclick(cx, cy, hover=0.08)
        time.sleep(0.35)
        fg = u32.GetForegroundWindow()
        activated = bool(fg == h)
        self.x.mmove(cx + 16, cy + 12)
        time.sleep(0.2)
        # "Switch back": prefer the window that was foreground before if it is ours (dock or a
        # dummy); otherwise click one of our other dummy windows. Never activates or clicks an
        # arbitrary user window. If the dock was foreground, just hover it and settle.
        back_target = None
        if prev_fg == self.hwnd:
            try:
                u32.SetForegroundWindow(self.hwnd)
            except Exception:
                pass
        elif prev_fg and prev_fg != h and prev_fg in self.dummy_hwnds and u32.IsWindow(prev_fg):
            back_target = prev_fg
        else:
            for cand in self.dummy_hwnds:
                if cand and cand != h and u32.IsWindow(cand):
                    back_target = cand
                    break
        if back_target:
            rcb = wintypes.RECT()
            u32.GetWindowRect(back_target, ctypes.byref(rcb))
            bx = (rcb.left + rcb.right) // 2
            by = (rcb.top + rcb.bottom) // 2
            u32.SetWindowPos(back_target, wintypes.HWND(0), 0, 0, 0, 0,
                             SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
            self.x.mmove(bx - 12, by - 8)
            time.sleep(0.06)
            self.x.mmove(bx, by)
            time.sleep(0.1)
            self.x.mclick(bx, by, hover=0.06)
            time.sleep(0.25)
        else:
            rcw = wintypes.RECT()
            if u32.GetWindowRect(self.hwnd, ctypes.byref(rcw)):
                s = (u32.GetDpiForWindow(self.hwnd) or 96) / 96.0
                u32.SetCursorPos(int((rcw.left + rcw.right) // 2), int(rcw.top + PAD_Y * s))
                time.sleep(0.25)
        try:
            self.x.V.park_mouse()
        except Exception:
            pass
        time.sleep(0.15)
        return activated

    def simulate_taskbar_created(self) -> None:
        if self.args.allow_real_explorer_restart:
            if not self._warned_real_explorer:
                self._warned_real_explorer = True
                print("[soak] WARNING: --allow-real-explorer-restart set -> restarting explorer.exe for real", flush=True)
            subprocess.run(["taskkill", "/F", "/IM", "explorer.exe"], capture_output=True)
            time.sleep(1.0)
            subprocess.Popen(["explorer.exe"])
            time.sleep(6.0)
            return
        msg = u32.RegisterWindowMessageW("TaskbarCreated")
        if not msg:
            raise RuntimeError("RegisterWindowMessageW('TaskbarCreated') failed")
        ok = u32.PostMessageW(wintypes.HWND(HWND_BROADCAST), msg, 0, 0)
        if not ok:
            raise RuntimeError(f"PostMessageW(HWND_BROADCAST, TaskbarCreated) failed (err={k32.GetLastError()})")
        time.sleep(0.3)

    def record_event_failure(self, msg: str) -> None:
        self.add_error(msg)
        print(f"[soak] event failed: {msg}", flush=True)

    def run_next_event(self) -> None:
        kind = EVENT_KINDS[self.event_idx % len(EVENT_KINDS)]
        self.event_idx += 1
        self.attempts += 1
        ev = self.report["events_done"]
        ev["attempted"] = self.attempts
        ev["total"] = self.attempts
        try:
            if kind == "panel":
                child = PANELS[self.panel_idx % len(PANELS)]
                self.panel_idx += 1
                self.report["events_done"]["panel_attempts"] = ev.get("panel_attempts", 0) + 1
                opened, closed = self.toggle_panel(child)
                if opened and closed:
                    self.successes += 1
                    ev["panel_toggles"] = ev.get("panel_toggles", 0) + 1
                    by_panel = ev.setdefault("by_panel", {})
                    by_panel[child] = by_panel.get(child, 0) + 1
                    print(f"[soak] event panel ok: {child}", flush=True)
                else:
                    self.record_event_failure(f"event panel {child!r}: opened={opened} closed={closed}")
            elif kind == "window_switch":
                ev["window_attempts"] = ev.get("window_attempts", 0) + 1
                title = self.dummy_titles[self.win_idx % len(self.dummy_titles)] if self.dummy_titles else "?"
                activated = self.switch_window()
                if activated:
                    self.successes += 1
                    ev["window_switches"] = ev.get("window_switches", 0) + 1
                    print(f"[soak] event window_switch ok: {title}", flush=True)
                else:
                    self.record_event_failure(f"event window_switch {title!r}: dummy window did not reach foreground")
            else:
                ev["broadcast_attempts"] = ev.get("broadcast_attempts", 0) + 1
                self.simulate_taskbar_created()
                self.successes += 1
                ev["taskbar_broadcasts"] = ev.get("taskbar_broadcasts", 0) + 1
                mode = "real-explorer-restart" if self.args.allow_real_explorer_restart else "broadcast"
                print(f"[soak] event taskbar_created ok: {mode}", flush=True)
        except Exception as exc:  # noqa: BLE001
            self.record_event_failure(f"event {kind}: {exc!r}")
            self.ensure_idle()
        ev["succeeded"] = self.successes
        ev["failures"] = self.attempts - self.successes
        self.report["events_done"] = ev

    # ------------------------------------------------------------------ process / metrics
    def take_sample(self) -> dict:
        if self.tb is None:
            raise CrashError("tidebar process was never started")
        rc = self.tb.poll()
        if rc is not None:
            raise CrashError(f"tidebar exited unexpectedly with code {rc}")
        if not self.hwnd or not u32.IsWindow(self.hwnd):
            raise CrashError("Tidebar main window disappeared while the process is still alive")
        hb_ok, hb_err = heartbeat(self.hwnd)
        pm = read_process_metrics(self.tb.pid)
        t = time.monotonic() - self.t_measure_start
        rec = {
            "t": round(t, 3),
            "gdi": pm["gdi"],
            "user": pm["user"],
            "handles": pm["handles"],
            "private_bytes": pm["private_bytes"],
            "working_set_bytes": pm["working_set_bytes"],
            "cpu_seconds": pm["cpu_seconds"],
            "heartbeat_ok": bool(hb_ok),
            "heartbeat_error": hb_err,
        }
        return rec

    def update_peak(self, rec: dict) -> None:
        peak = self.report.setdefault("peak", {})
        for key in ("gdi", "user", "handles", "private_bytes", "cpu_seconds"):
            val = rec[key]
            if key not in peak or val > peak[key]:
                peak[key] = val

    def sample_and_check(self) -> bool:
        try:
            rec = self.take_sample()
        except CrashError as exc:
            return self.fail_now("crash", str(exc))
        except Exception as exc:  # noqa: BLE001
            return self.fail_now("sample_error", repr(exc))
        self.samples += 1
        self.last_sample = rec
        self.update_peak(rec)
        self.report["samples"] = self.samples
        self.report["final"] = public_sample(rec)
        if not rec["heartbeat_ok"]:
            return self.fail_now(
                "unresponsive",
                f"SendMessageTimeoutW(WM_NULL, {HEARTBEAT_TIMEOUT_MS}ms) failed: {rec['heartbeat_error']}",
                extra={"sample": public_sample(rec)},
            )
        net, hg_over, priv_over = evaluate_thresholds(self.baseline, rec)
        self.report["net_pct"] = net
        self.streak_handle_gdi = self.streak_handle_gdi + 1 if hg_over else 0
        self.streak_private = self.streak_private + 1 if priv_over else 0
        print(
            f"[soak] t={rec['t']:.0f}s samples={self.samples} gdi={rec['gdi']}({net['gdi']:+.1f}%) "
            f"user={rec['user']}({net['user']:+.1f}%) handles={rec['handles']}({net['handles']:+.1f}%) "
            f"private={rec['private_bytes'] / 1048576.0:.1f}MB({net['private']:+.1f}%) cpu={rec['cpu_seconds']:.1f}s",
            flush=True,
        )
        if self.streak_handle_gdi >= CONSECUTIVE_SAMPLES or self.streak_private >= CONSECUTIVE_SAMPLES:
            parts = []
            if self.streak_handle_gdi >= CONSECUTIVE_SAMPLES:
                parts.append(
                    f"GDI/USER/HANDLE net growth > {THRESHOLD_HANDLE_GDI_PCT}% for {CONSECUTIVE_SAMPLES} "
                    f"consecutive samples (gdi {net['gdi']:+.2f}%, user {net['user']:+.2f}%, handles {net['handles']:+.2f}%)"
                )
            if self.streak_private >= CONSECUTIVE_SAMPLES:
                parts.append(
                    f"PrivateUsage net growth > {THRESHOLD_PRIVATE_PCT}% for {CONSECUTIVE_SAMPLES} "
                    f"consecutive samples (private {net['private']:+.2f}%, "
                    f"{self.baseline['private_bytes']} -> {rec['private_bytes']} bytes)"
                )
            return self.fail_now(
                "threshold_exceeded", "; ".join(parts),
                extra={"net_pct": net, "streak": {"handle_gdi": self.streak_handle_gdi, "private": self.streak_private},
                       "sample": public_sample(rec)},
            )
        return True

    # ------------------------------------------------------------------ lifecycle
    def precheck(self) -> None:
        if not os.path.isfile(EXE):
            raise RuntimeError(f"dist/tidebar.exe not found: {EXE} (build first)")
        if not os.path.isfile(DUMMY_SRC):
            raise RuntimeError(f"tools/dummy_window.cpp not found: {DUMMY_SRC}")
        pids = running_tidebar_pids()
        if pids:
            raise RuntimeError(
                f"another tidebar.exe is already running (pid {pids}); refusing to kill it or share the GUI - close it first")
        if not find_clang():
            raise RuntimeError("no clang++/g++ found in PATH (needed to build the dummy windows)")

    def backup_config(self) -> None:
        existed = os.path.isdir(CFG_DIR)
        path = os.path.join(self.tmp, "cfg_backup")
        self.backup = {"existed": existed, "path": path, "ready": False}
        if existed:
            # Copy first; if this raises, the original config is still untouched and cleanup
            # (restore_config) sees ready=False and refuses to delete anything.
            shutil.copytree(CFG_DIR, path)
            self.backup["ready"] = True
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)

    def start_dummies(self) -> None:
        cc = find_clang()
        base = os.path.join(self.tmp, "soak_dummy_base.exe")
        r = subprocess.run([cc, "-O2", "-mwindows", DUMMY_SRC, "-o", base], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"dummy window compile failed: {(r.stderr or r.stdout).strip()[:400]}")
        # This script is DPI-aware (SetProcessDPIAware), but dummy_window.cpp is DPI-unaware:
        # Windows scales its window coordinates by the system DPI. Work in 96-DPI logical units
        # for the dummy launch args (mirrors tools/verify-x01.py `int(px / sw)`), otherwise on
        # 125%-200% displays the 3rd/4th dummy lands off-screen and window_switch can never hit it.
        dpi_sys = u32.GetDpiForSystem() or 96
        scale = dpi_sys / 96.0
        wa = wintypes.RECT()
        if not u32.SystemParametersInfoW(0x0030, 0, ctypes.byref(wa), 0):
            wa.left, wa.top, wa.right, wa.bottom = 0, 0, int(1920 * scale), int(1080 * scale)
        lw = max(800.0, (wa.right - wa.left) / scale)
        col = max(200.0, (lw - 80.0) / 4.0)
        for i in range(4):
            exe = os.path.join(self.tmp, f"soak_app_{i + 1}.exe")
            shutil.copyfile(base, exe)
            title = f"SoakApp-{i + 1}"
            self.dummy_titles.append(title)
            x_log = wa.left / scale + 20.0 + i * col
            y_log = wa.top / scale + 40.0
            p = subprocess.Popen([exe, title, str(12 + i), str(int(round(x_log))), str(int(round(y_log)))])
            self.dummy_procs.append(p)
            time.sleep(0.3)
        for i, title in enumerate(self.dummy_titles):
            h = 0
            for _ in range(80):
                h = u32.FindWindowW("DockProbeWindowClass", title)
                if h and u32.IsWindow(h):
                    break
                time.sleep(0.05)
            self.dummy_hwnds.append(h)
        missing = [t for t, h in zip(self.dummy_titles, self.dummy_hwnds) if not h]
        if missing:
            raise RuntimeError(f"dummy windows failed to appear: {missing}")

    def start_tidebar(self) -> None:
        env = dict(os.environ)
        env["TIDEBAR_NO_IMPORT"] = "1"
        env["TIDEBAR_TEST_CLASS"] = "DockProbeWindowClass"
        self.tb = subprocess.Popen([EXE, "--reset"], cwd=ROOT, env=env)
        hwnd = 0
        for _ in range(200):
            if self.tb.poll() is not None:
                break
            hwnd = u32.FindWindowW("TidebarGlassWnd", "Tidebar")
            if hwnd and u32.IsWindow(hwnd):
                break
            time.sleep(0.05)
        if not (hwnd and u32.IsWindow(hwnd)):
            raise RuntimeError(f"Tidebar main window not found (exit={self.tb.poll()})")
        self.hwnd = hwnd
        time.sleep(0.8)

    def wait_warmup(self) -> None:
        print(f"[soak] warmup {WARMUP_S:.0f}s ...", flush=True)
        end = time.monotonic() + WARMUP_S
        while time.monotonic() < end:
            rc = self.tb.poll()
            if rc is not None:
                raise CrashError(f"tidebar exited during warmup with code {rc}")
            time.sleep(min(0.5, max(0.05, end - time.monotonic())))

    def warmup_tour(self) -> None:
        info = self.report.setdefault("warmup", {"seconds": WARMUP_S})
        info["tour_enabled"] = True
        info["panels"] = []
        print("[soak] warmup tour: one pass of every panel / window switch / TaskbarCreated", flush=True)
        for child in PANELS:
            entry = {"panel": child}
            try:
                opened, closed = self.toggle_panel(child)
                entry.update({"opened": opened, "closed": closed})
            except Exception as exc:  # noqa: BLE001
                entry["error"] = repr(exc)
                self.ensure_idle()
            info["panels"].append(entry)
            print(f"[soak] warmup panel {child}: {entry}", flush=True)
        try:
            info["window_switch"] = bool(self.switch_window())
        except Exception as exc:  # noqa: BLE001
            info["window_switch"] = False
            info["window_switch_error"] = repr(exc)
            self.ensure_idle()
        try:
            self.simulate_taskbar_created()
            info["taskbar_broadcast"] = True
        except Exception as exc:  # noqa: BLE001
            info["taskbar_broadcast"] = False
            info["taskbar_broadcast_error"] = repr(exc)
        self.ensure_idle()
        time.sleep(WARMUP_SETTLE_S)

    def shutdown_tidebar(self, graceful: bool) -> None:
        try:
            self.ensure_idle()
        except Exception:
            pass
        try:
            self.x.close_menu()
            self.x.V.park_mouse()
        except Exception:
            pass
        if self.tb is None:
            self.report["shutdown"] = {"clean_close": False, "exit_code": None, "started": False}
            return
        if self.tb.poll() is not None:
            self.report["shutdown"] = {"clean_close": False, "exit_code": self.tb.returncode, "already_exited": True}
            if graceful:
                self.fail_now("crash", f"tidebar already exited before clean shutdown (code {self.tb.returncode})")
            return
        sent = False
        try:
            if self.hwnd and u32.IsWindow(self.hwnd):
                sent = bool(u32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0))
        except Exception:
            sent = False
        timeout = 8.0 if graceful else 3.0
        try:
            rc = self.tb.wait(timeout=timeout)
            self.report["shutdown"] = {"clean_close": rc == 0, "exit_code": rc, "wm_close_posted": sent}
            print(f"[soak] WM_CLOSE exit code: {rc}", flush=True)
            if graceful and rc != 0:
                self.fail_now("clean_close_failed", f"WM_CLOSE exit code {rc} (expected 0)")
        except subprocess.TimeoutExpired:
            self.report["shutdown"] = {"clean_close": False, "exit_code": None, "timeout": True,
                                       "wm_close_posted": sent}
            if graceful:
                self.fail_now("clean_close_timeout", f"tidebar did not exit within {timeout:.0f}s after WM_CLOSE")
            try:
                self.tb.kill()
                self.tb.wait(timeout=3.0)
            except Exception:
                pass

    def actual_elapsed(self) -> float:
        if not self.t_measure_start:
            return 0.0
        end = self.measured_end or time.monotonic()
        return max(0.0, end - self.t_measure_start)

    def abort_run(self, reason: str, detail: str, sample: dict | None = None, extra: dict | None = None) -> None:
        """Fail during/before the baseline and still record honest elapsed time + shutdown."""
        self.fail_now(reason, detail, extra=extra)
        self.measured_end = time.monotonic()
        self.report["actual_seconds"] = round(self.actual_elapsed(), 3)
        if sample is not None:
            self.report["final"] = public_sample(sample)
        try:
            self.shutdown_tidebar(graceful=False)
        except Exception:
            pass

    def run(self) -> None:
        self.precheck()
        if self.args.minimize_orca:
            self.orca_minimized = minimize_orca()
        self.backup_config()
        self.load_driver()
        self.start_dummies()
        self.start_tidebar()
        self.wait_warmup()
        if self.args.warmup_tour:
            self.warmup_tour()
        else:
            self.report.setdefault("warmup", {"seconds": WARMUP_S})["tour_enabled"] = False
        self.ensure_idle()

        self.t_measure_start = time.monotonic()
        self.report["measure_started_at"] = self.utc_now()
        try:
            base = self.take_sample()
        except CrashError as exc:
            self.abort_run("crash", f"before baseline: {exc}")
            return
        except Exception as exc:  # noqa: BLE001
            self.abort_run("baseline_error", repr(exc))
            return
        self.last_sample = base
        self.report["baseline"] = public_sample(base)
        self.samples = 1
        self.report["samples"] = self.samples
        self.update_peak(base)
        if not base["heartbeat_ok"]:
            self.abort_run("unresponsive", f"heartbeat failed at baseline: {base['heartbeat_error']}",
                           sample=base)
            return
        self.baseline = base
        print(
            f"[soak] baseline: gdi={base['gdi']} user={base['user']} handles={base['handles']} "
            f"private={base['private_bytes'] / 1048576.0:.2f}MB cpu={base['cpu_seconds']:.2f}s "
            f"requested={self.requested:.0f}s interval={self.args.interval_s:.0f}s",
            flush=True,
        )

        deadline = self.t_measure_start + self.requested
        next_event = self.t_measure_start + 0.5
        next_sample = self.t_measure_start + SAMPLE_INTERVAL_S
        while not self.failed:
            now = time.monotonic()
            if now >= deadline:
                break
            if now >= next_sample:
                if not self.sample_and_check():
                    break
                next_sample = time.monotonic() + SAMPLE_INTERVAL_S
            elif now >= next_event:
                self.run_next_event()
                next_event = time.monotonic() + self.args.interval_s
                self.ensure_idle()
            else:
                wake = min(next_event, next_sample, deadline)
                time.sleep(max(0.02, min(wake - now, 0.5)))

        if not self.failed:
            # Settle before the final sample; confirm a single threshold exceedance with a second sample.
            self.ensure_idle()
            time.sleep(1.2)
            ok = self.sample_and_check()
            if ok and (self.streak_handle_gdi == 1 or self.streak_private == 1):
                time.sleep(SAMPLE_INTERVAL_S)
                self.sample_and_check()
            if not self.failed:
                ev = self.report["events_done"]
                never_ok = []
                if ev.get("panel_attempts", 0) >= 2 and ev.get("panel_toggles", 0) == 0:
                    never_ok.append(f"panel 0/{ev['panel_attempts']}")
                if ev.get("window_attempts", 0) >= 2 and ev.get("window_switches", 0) == 0:
                    never_ok.append(f"window_switch 0/{ev['window_attempts']}")
                if ev.get("broadcast_attempts", 0) >= 2 and ev.get("taskbar_broadcasts", 0) == 0:
                    never_ok.append(f"taskbar_broadcast 0/{ev['broadcast_attempts']}")
                if never_ok:
                    self.fail_now("event_failures", "soak event type(s) never succeeded: " + ", ".join(never_ok))
                elif self.attempts >= 3 and self.successes * 2 < self.attempts:
                    self.fail_now(
                        "event_failures",
                        f"only {self.successes}/{self.attempts} soak events succeeded "
                        f"(panel={ev.get('panel_toggles', 0)}/{ev.get('panel_attempts', 0)}, "
                        f"window={ev.get('window_switches', 0)}/{ev.get('window_attempts', 0)}, "
                        f"broadcast={ev.get('taskbar_broadcasts', 0)}/{ev.get('broadcast_attempts', 0)})",
                    )

        self.measured_end = time.monotonic()
        self.report["actual_seconds"] = round(self.actual_elapsed(), 3)
        self.report["measure_finished_at"] = self.utc_now()
        graceful = (not self.failed) or (self.report.get("failure", {}).get("reason") == "threshold_exceeded")
        self.shutdown_tidebar(graceful)
        if not self.failed:
            self.report["result"] = "PASS"
            print(
                f"[soak] PASS: actual={self.report['actual_seconds']:.1f}s requested={self.requested:.0f}s "
                f"events={self.successes}/{self.attempts} samples={self.samples}",
                flush=True,
            )
        else:
            print(f"[soak] RESULT FAIL: {self.report.get('failure')}", flush=True)

    def cleanup(self) -> None:
        # 1) Close popups / park the cursor.
        if self.x is not None:
            try:
                self.x.close_menu()
            except Exception:
                pass
            try:
                self.x.V.park_mouse()
            except Exception:
                pass
        # 2) Stop only the Tidebar instance this script spawned.
        if self.tb is not None:
            try:
                if self.tb.poll() is None:
                    try:
                        if self.hwnd and u32.IsWindow(self.hwnd):
                            u32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
                            self.tb.wait(timeout=3.0)
                    except Exception:
                        pass
                    if self.tb.poll() is None:
                        self.tb.kill()
                        self.tb.wait(timeout=3.0)
            except Exception as exc:  # noqa: BLE001
                print(f"[soak] cleanup: tidebar stop failed: {exc!r}", flush=True)
        # 3) Stop our dummy windows (only PIDs we spawned; no taskkill).
        for p in self.dummy_procs:
            try:
                if p.poll() is None:
                    p.terminate()
                    try:
                        p.wait(timeout=2.0)
                    except subprocess.TimeoutExpired:
                        p.kill()
            except Exception:
                pass
        # 4) Restore %APPDATA%\Tidebar.
        try:
            restore_config(self.backup)
        except Exception as exc:  # noqa: BLE001
            print(f"[soak] cleanup: config restore failed: {exc!r}", flush=True)
        # 5) Restore the Orca window(s) we minimized.
        try:
            restore_orca(self.orca_minimized)
        except Exception:
            pass
        # 6) Temp workspace (dummy exes + config backup).
        try:
            shutil.rmtree(self.tmp, ignore_errors=True)
        except Exception:
            pass


# ---------------------------------------------------------------------------------------------
# Module helpers
# ---------------------------------------------------------------------------------------------
def heartbeat(hwnd, timeout_ms: int = HEARTBEAT_TIMEOUT_MS) -> tuple[bool, str]:
    if not hwnd or not u32.IsWindow(hwnd):
        return False, "window_missing"
    result = ctypes.c_size_t(0)
    k32.SetLastError(0)
    ok = u32.SendMessageTimeoutW(hwnd, WM_NULL, 0, 0, SMTO_NORMAL, timeout_ms, ctypes.byref(result))
    if not ok:
        err = int(k32.GetLastError())
        label = "timeout" if err == ERROR_TIMEOUT else "error"
        return False, f"{label}(GetLastError={err})"
    return True, ""


def read_process_metrics(pid: int) -> dict:
    h = k32.OpenProcess(0x1410, False, pid)  # QUERY_INFORMATION | VM_READ | QUERY_LIMITED_INFORMATION
    if not h:
        raise RuntimeError(f"OpenProcess({pid}) failed (winerr={int(k32.GetLastError())})")
    try:
        gdi = int(u32.GetGuiResources(h, 0))
        usr = int(u32.GetGuiResources(h, 1))
        hc = wintypes.DWORD(0)
        if not k32.GetProcessHandleCount(h, ctypes.byref(hc)):
            raise RuntimeError(f"GetProcessHandleCount failed (winerr={int(k32.GetLastError())})")
        pmc = PROCESS_MEMORY_COUNTERS_EX()
        pmc.cb = ctypes.sizeof(pmc)
        if not psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
            raise RuntimeError(f"GetProcessMemoryInfo failed (winerr={int(k32.GetLastError())})")
        ct, et, kt, ut = (wintypes.FILETIME() for _ in range(4))
        if not k32.GetProcessTimes(h, ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut)):
            raise RuntimeError(f"GetProcessTimes failed (winerr={int(k32.GetLastError())})")
        ksec = ((kt.dwHighDateTime << 32) | kt.dwLowDateTime) / 1e7
        usec = ((ut.dwHighDateTime << 32) | ut.dwLowDateTime) / 1e7
        return {
            "gdi": gdi,
            "user": usr,
            "handles": int(hc.value),
            "private_bytes": int(pmc.PrivateUsage),
            "working_set_bytes": int(pmc.WorkingSetSize),
            "cpu_seconds": round(ksec + usec, 4),
        }
    finally:
        k32.CloseHandle(h)


def _pct(cur: float, base: float) -> float:
    if base > 0:
        return round((cur - base) / float(base) * 100.0, 3)
    return 100.0 if cur > 0 else 0.0


def evaluate_thresholds(baseline: dict, current: dict) -> tuple[dict, bool, bool]:
    net = {
        "gdi": _pct(current["gdi"], baseline["gdi"]),
        "user": _pct(current["user"], baseline["user"]),
        "handles": _pct(current["handles"], baseline["handles"]),
        "private": _pct(current["private_bytes"], baseline["private_bytes"]),
    }
    handle_gdi_over = (
        net["gdi"] > THRESHOLD_HANDLE_GDI_PCT
        or net["user"] > THRESHOLD_HANDLE_GDI_PCT
        or net["handles"] > THRESHOLD_HANDLE_GDI_PCT
    )
    private_over = net["private"] > THRESHOLD_PRIVATE_PCT
    return net, handle_gdi_over, private_over


def public_sample(rec: dict) -> dict:
    return {
        "gdi": rec["gdi"],
        "user": rec["user"],
        "handles": rec["handles"],
        "private_bytes": rec["private_bytes"],
        "private_mb": round(rec["private_bytes"] / 1048576.0, 3),
        "working_set_bytes": rec.get("working_set_bytes", 0),
        "cpu_seconds": rec["cpu_seconds"],
        "at_seconds": rec["t"],
    }


def find_clang() -> str | None:
    for name in ("clang++", "g++"):
        p = shutil.which(name)
        if p:
            return p
    return None


def running_tidebar_pids() -> list[int]:
    """PIDs of any tidebar.exe currently running (never killed by this script)."""
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq tidebar.exe", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=15,
        )
    except Exception:
        return []
    pids = []
    for line in (out.stdout or "").splitlines():
        low = line.lower()
        if "tidebar.exe" not in low:
            continue
        parts = [p.strip().strip('"') for p in line.split(",")]
        if len(parts) >= 2 and parts[1].isdigit():
            pids.append(int(parts[1]))
    return pids


def _win_class(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(128)
    u32.GetClassNameW(hwnd, buf, 128)
    return buf.value


def _win_text(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(256)
    u32.GetWindowTextW(hwnd, buf, 256)
    return buf.value


def find_orca_windows() -> list:
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _lp):
        if u32.IsWindowVisible(hwnd) and _win_class(hwnd) == "Chrome_WidgetWin_1" and _win_text(hwnd) == "Orca":
            out.append(hwnd)
        return True

    u32.EnumWindows(cb, 0)
    return out


def minimize_orca() -> list:
    minimized = []
    for h in find_orca_windows():
        try:
            if not u32.IsIconic(h) and u32.ShowWindow(h, SW_MINIMIZE):
                minimized.append(h)
        except Exception:
            pass
    if minimized:
        print(f"[soak] minimized Orca window(s): {minimized}", flush=True)
    return minimized


def restore_orca(handles) -> None:
    for h in handles or []:
        try:
            if u32.IsWindow(h):
                u32.ShowWindow(h, SW_RESTORE)
        except Exception:
            pass
    if handles:
        print(f"[soak] restored Orca window(s): {handles}", flush=True)


def restore_config(backup: dict | None) -> None:
    if not backup:
        return
    existed = bool(backup.get("existed"))
    path = backup.get("path", "")
    if not existed:
        # Config did not exist before the soak: remove whatever the run created.
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        return
    if not backup.get("ready") or not os.path.isdir(path):
        # Backup never completed (e.g. copy failed): keep the user's original config untouched.
        return
    if os.path.isdir(CFG_DIR):
        shutil.rmtree(CFG_DIR, ignore_errors=True)
    shutil.copytree(path, CFG_DIR)


def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        prog="soak_stability.py",
        description="Tidebar M8 long-soak stability test (GDI/USER/HANDLE/private memory leak check).",
        epilog=(
            "Examples:\n"
            "  120s smoke:  python tools/soak_stability.py --duration-s 120 --out docs/verify/soak-smoke.json\n"
            "  30 min run:  python tools/soak_stability.py --minutes 30 --out docs/verify/soak-30m.json\n"
            "  full 24h:    python tools/soak_stability.py --duration-s 86400 --out docs/verify/soak-report.json\n"
            "full_24h_passed is true only when actual_seconds >= 86000 and result == PASS.\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--duration-s", type=float, default=DEFAULT_DURATION_S,
                    help=f"measured soak duration in seconds (default {DEFAULT_DURATION_S:.0f} = 24h; "
                         "excludes warmup and shutdown)")
    ap.add_argument("--minutes", type=float, default=None,
                    help="override --duration-s with minutes*60 (short smoke convenience)")
    ap.add_argument("--interval-s", type=float, default=15.0,
                    help="event cycle interval in seconds (default 15; clamped to >= 5)")
    ap.add_argument("--out", default=DEFAULT_OUT,
                    help=f"JSON report path (default {DEFAULT_OUT}, relative to repo root)")
    ap.add_argument("--minimize-orca", action=argparse.BooleanOptionalAction, default=True,
                    help="minimize the Orca window while soaking and restore it at the end (default: true)")
    ap.add_argument("--allow-real-explorer-restart", action="store_true", default=False,
                    help="opts in to REALLY killing/restarting explorer.exe instead of broadcasting "
                         "TaskbarCreated (default: false; never kills explorer without this flag)")
    ap.add_argument("--warmup-tour", action=argparse.BooleanOptionalAction, default=True,
                    help="after the 20s warmup, exercise every panel once before taking the baseline "
                         "so one-time lazy allocations are not misread as leaks (default: true)")
    args = ap.parse_args(argv)
    if args.minutes is not None:
        if args.minutes <= 0:
            ap.error("--minutes must be > 0")
        args.duration_s = args.minutes * 60.0
    if args.duration_s <= 0:
        ap.error("--duration-s must be > 0")
    if args.interval_s < 5.0:
        print(f"[soak] --interval-s {args.interval_s} clamped to 5.0 (sampling cadence is 5s)", flush=True)
        args.interval_s = 5.0
    return args


def build_initial_report(args, requested: float) -> dict:
    return {
        "script": "tools/soak_stability.py",
        "exe": EXE,
        "started_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "finished_at": None,
        "requested_seconds": round(float(requested), 3),
        "actual_seconds": 0.0,
        "full_24h_passed": False,
        "full_24h_requirement": f"actual_seconds >= {FULL_24H_MIN_SECONDS:.0f} and result == PASS",
        "warmup_seconds": WARMUP_S,
        "warmup_tour": bool(args.warmup_tour),
        "interval_seconds": args.interval_s,
        "sample_interval_seconds": SAMPLE_INTERVAL_S,
        "heartbeat_timeout_ms": HEARTBEAT_TIMEOUT_MS,
        "minimize_orca": bool(args.minimize_orca),
        "allow_real_explorer_restart": bool(args.allow_real_explorer_restart),
        "baseline": None,
        "final": None,
        "net_pct": {"gdi": 0.0, "user": 0.0, "handles": 0.0, "private": 0.0},
        "thresholds": {
            "handle_gdi_pct": THRESHOLD_HANDLE_GDI_PCT,
            "private_pct": THRESHOLD_PRIVATE_PCT,
            "consecutive_samples": CONSECUTIVE_SAMPLES,
            "applies_to": {"handle_gdi_pct": ["gdi", "user", "handles"], "private_pct": ["private"]},
        },
        "events_done": {
            "total": 0, "attempted": 0, "succeeded": 0, "failures": 0,
            "panel_toggles": 0, "panel_attempts": 0,
            "window_switches": 0, "window_attempts": 0,
            "taskbar_broadcasts": 0, "broadcast_attempts": 0, "by_panel": {},
        },
        "samples": 0,
        "peak": {"gdi": 0, "user": 0, "handles": 0, "private_bytes": 0, "cpu_seconds": 0.0},
        "errors": [],
        "result": "FAIL",
        "failure": None,
    }


def finalize_report(report: dict, actual_override: float | None = None) -> None:
    report["finished_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if actual_override is not None and not report.get("actual_seconds"):
        report["actual_seconds"] = actual_override
    actual = float(report.get("actual_seconds") or 0.0)
    report["full_24h_passed"] = bool(report.get("result") == "PASS" and actual >= FULL_24H_MIN_SECONDS)
    baseline = report.get("baseline")
    final = report.get("final")
    if final is None and baseline is not None:
        # Aborted right after the baseline with no later sample: mirror the baseline honestly.
        report["final"] = dict(baseline)
        final = report["final"]
    if baseline and final:
        report["net_pct"] = {
            "gdi": _pct(final["gdi"], baseline["gdi"]),
            "user": _pct(final["user"], baseline["user"]),
            "handles": _pct(final["handles"], baseline["handles"]),
            "private": _pct(final["private_bytes"], baseline["private_bytes"]),
        }
        report["cpu_seconds_delta"] = round(final.get("cpu_seconds", 0.0) - baseline.get("cpu_seconds", 0.0), 4)


def resolve_out_path(path: str) -> str:
    if os.path.isabs(path):
        return path
    return os.path.join(ROOT, path)


def write_report(path: str, report: dict) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp_path, path)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(errors="replace")
        except Exception:
            pass
    args = parse_args(argv)
    requested = args.duration_s if args.minutes is None else args.minutes * 60.0
    out_path = resolve_out_path(args.out)
    report = build_initial_report(args, requested)
    runner = None
    if not IS_WIN:
        report["errors"].append("soak_stability.py only runs on Windows")
        report["failure"] = {"reason": "unsupported_platform", "detail": os.name}
        finalize_report(report)
        write_report(out_path, report)
        return 1
    tmp = tempfile.mkdtemp(prefix="tidebar-soak-")
    try:
        runner = SoakRunner(args, report, tmp, requested)
        runner.run()
    except Exception as exc:  # noqa: BLE001
        detail = repr(exc)
        report["errors"].append(f"fatal: {detail}")
        report["result"] = "FAIL"
        if not report.get("failure"):
            report["failure"] = {"reason": "fatal", "detail": detail}
        traceback.print_exc()
        print(f"[soak] FATAL: {detail}", flush=True)
    finally:
        if runner is not None:
            runner.cleanup()
        else:
            shutil.rmtree(tmp, ignore_errors=True)
        if runner is not None:
            report["actual_seconds"] = round(runner.actual_elapsed(), 3)
        finalize_report(report)
        write_report(out_path, report)
        print(
            f"[soak] report written: {out_path} result={report['result']} "
            f"actual_seconds={report['actual_seconds']} requested_seconds={report['requested_seconds']} "
            f"full_24h_passed={report['full_24h_passed']}",
            flush=True,
        )
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
