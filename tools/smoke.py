#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tidebar contributors
#
# Overlay window-pair, input-region, layout and shell behaviour verified against
# Smooth relative sources:
#   - crates/shell/src/win.rs        (Smooth commit 1f8b2cc07c88b0a524974bae6487ce537c1d9786)
#   - crates/shell/src/overlay.rs    (Smooth commit 1f8b2cc07c88b0a524974bae6487ce537c1d9786)
#   - crates/shell/src/views/bar.rs  (Smooth commit 1f8b2cc07c88b0a524974bae6487ce537c1d9786)
#   - crates/shell/src/views/home.rs (Smooth commit 1f8b2cc07c88b0a524974bae6487ce537c1d9786)
# Smooth's shell crate is licensed GPL-3.0-only (see smooth/Cargo.toml and smooth/LICENSE);
# this harness is GPL-3.0-only (see LICENSE and NOTICE.md in this repository).
"""Windows smoke and continuous-motion check of the actual Tidebar Blood overlay.

Usage
-----
    python tools/smoke.py --exe <tidebar.exe> --out <dir>
    python tools/smoke.py --help
    python tools/smoke.py --self-test

Complements ``tools/reference.py`` (headless ``--render`` comparisons): this script
never uses ``--render``.  It launches ONLY the binary given via ``--exe`` as
``--try --diagnostics --no-media`` with ``USERNAME=Ada`` and a fresh temporary
``TIDEBAR_HOME`` on top of an opaque, test-only, striped tkinter backdrop placed
inside the primary work area near the bottom.

Privacy / non-fixture capture protections:
  - Every screen grab rectangle is strictly inside the backdrop client area on the
    screen (and above ``SPI_GETWORKAREA.bottom``, never over the taskbar).
  - Before any capture, a grid of ``WindowFromPoint`` probes must resolve only to
    our own Python PID (plus the spawned Tidebar PID once it is running).  A 3x3
    ownership grid is also checked on EVERY frame of the continuous series before
    the frame is retained or written to disk.  No window titles or full screen are
    ever captured; JSON contains no environment user names or user-profile paths.
  - Never messages, closes or kills an existing/foreign Tidebar instance.  A
    pre-existing ``Tidebar.Blood.Overlay`` window aborts pre-flight (exit 2).

Shutdown policy: send ``WM_CLOSE`` via ``PostMessageW`` ONLY to the input HWND
verified by ``GetWindowThreadProcessId`` to belong to our own ``Popen`` PID, wait
for clean exit; only if our own child is stuck, ``terminate()``/``kill()`` that
``Popen`` object (never by image name).

Exit codes (matching reference.py): 0 pass, 1 check failed, 2 usage/precondition.
Requires Windows and Pillow (stdlib + Pillow only, no numpy).
"""

from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any, Callable, Sequence

from PIL import Image, ImageChops, ImageGrab, ImageStat

UPSTREAM_COMMIT = "1f8b2cc07c88b0a524974bae6487ce537c1d9786"
WINDOW_CLASS = "Tidebar.Blood.Overlay"
WINDOW_TITLE_INPUT = "Tidebar"
SYNTHETIC_USERNAME = "Ada"

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2

# Messages handled by Tidebar's main loop / wndproc (window.blood, main.blood).
WM_NULL = 0x0000
WM_CLOSE = 0x0010
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205

SPI_GETWORKAREA = 0x0030
GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
GA_ROOT = 2
SMTO_BLOCK = 0x0001
SMTO_ABORTIFHUNG = 0x0002

MOTION_FRAME_NAMES = [f"motion_{i}.png" for i in range(6)]


class PreconditionError(RuntimeError):
    """Environment or CLI precondition failed before overlay interaction."""


class CheckFailure(RuntimeError):
    """A runtime smoke assertion failed."""


# ---------------------------------------------------------------------------
# Pure helpers (offline-testable, no Win32 state)
# ---------------------------------------------------------------------------


def pack_lparam(x: float | int, y: float | int) -> int:
    """Native 32-bit client-coordinate lParam for PostMessageW."""
    xi = int(round(x)) & 0xFFFF
    yi = int(round(y)) & 0xFFFF
    return (yi << 16) | xi


def runs_from_flags(flags: Sequence[bool], start: int = 0) -> list[tuple[int, int]]:
    """Half-open [left, right) runs of True; start is the coordinate of flags[0]."""
    out: list[tuple[int, int]] = []
    run_start: int | None = None
    for i, flag in enumerate(flags):
        pos = start + i
        if flag and run_start is None:
            run_start = pos
        elif not flag and run_start is not None:
            out.append((run_start, pos))
            run_start = None
    if run_start is not None:
        out.append((run_start, start + len(flags)))
    return out


def merge_close_runs(
    runs: Sequence[tuple[int, int]], max_gap: int
) -> list[tuple[int, int]]:
    if not runs:
        return []
    out = [tuple(runs[0])]
    for a, b in runs[1:]:
        if a - out[-1][1] <= max_gap:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


def expected_home_height_dip(room_dip: float) -> float:
    """parts() in src/home.blood with st.whole == false (weeks = 1)."""
    base = 246.0 + 40.0
    h = base + (62.0 if room_dip >= base + 62.0 else 0.0)
    if room_dip >= h + 176.0:
        list_h = min(186.0, room_dip - h - 56.0)
        h += list_h + 56.0
    return min(h, room_dip)


def expected_home_dip(room_dip: float) -> tuple[float, float]:
    return 456.0, expected_home_height_dip(room_dip)


def size_within(measured_px: float, expected_px: float, tol_px: float) -> bool:
    return abs(measured_px - expected_px) <= tol_px


def diff_metrics(a: Image.Image, b: Image.Image, threshold: int = 8) -> dict[str, Any]:
    """Pure Pillow pixel-diff statistics between equal-sized RGB images."""
    if a.size != b.size:
        raise ValueError(f"image size mismatch: {a.size} vs {b.size}")
    diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
    stat = ImageStat.Stat(diff)
    mean_abs = sum(stat.mean[:3]) / 3.0
    gray = diff.convert("L")
    # Point mapping is evaluated per possible byte value once (256-entry LUT).
    lut = [255 if v > threshold else 0 for v in range(256)]
    changed = gray.point(lut).histogram()[255]
    total = a.size[0] * a.size[1]
    bbox = gray.point(lut).getbbox()
    return {
        "mean_abs_diff": round(mean_abs, 4),
        "changed_ratio": round(changed / total if total else 0.0, 6),
        "changed_pixels": int(changed),
        "bbox": list(bbox) if bbox else None,
    }



def summarize_consecutive_diffs(
    pairs: Sequence[dict[str, Any]],
    mean_min: float = 0.3,
    ratio_min: float = 0.001,
) -> dict[str, Any]:
    active = [
        (p["mean_abs_diff"] >= mean_min and p["changed_ratio"] >= ratio_min)
        for p in pairs
    ]
    longest = 0
    cur = 0
    for flag in active:
        cur = cur + 1 if flag else 0
        longest = max(longest, cur)
    return {
        "consecutive_pairs": len(pairs),
        "active_transitions": sum(1 for f in active if f),
        "longest_active_run": longest,
        "continuous_ok": len(pairs) >= 10 and longest >= 3 and sum(active) >= 4,
    }


def motion_timing(timestamps_s: Sequence[float]) -> dict[str, Any]:
    """Measured timing only: never assumes or fabricates a frame rate."""
    if len(timestamps_s) < 2:
        return {
            "frames": len(timestamps_s),
            "duration_s": 0.0,
            "measured_fps": 0.0,
            "interval_ms": {"min": 0.0, "median": 0.0, "max": 0.0},
        }
    dts = [
        (timestamps_s[i + 1] - timestamps_s[i]) * 1000.0
        for i in range(len(timestamps_s) - 1)
    ]
    duration = timestamps_s[-1] - timestamps_s[0]
    return {
        "frames": len(timestamps_s),
        "duration_s": round(duration, 4),
        "measured_fps": round((len(timestamps_s) - 1) / duration, 2) if duration > 0 else 0.0,
        "interval_ms": {
            "min": round(min(dts), 2),
            "median": round(statistics.median(dts), 2),
            "max": round(max(dts), 2),
        },
    }


def pick_motion_frame_indices(n: int, count: int = len(MOTION_FRAME_NAMES)) -> list[int]:
    if n <= 0:
        return []
    if n == 1:
        return [0]
    last = n - 1
    out: list[int] = []
    for i in range(count):
        idx = int(round(i * last / (count - 1)))
        if idx not in out:
            out.append(idx)
    return out


def redact_text(text: str, extra_secrets: Sequence[str] = ()) -> str:
    out = text
    for secret in extra_secrets:
        if secret:
            out = out.replace(secret, "<redacted>")
    out = re.sub(r"[A-Za-z]:\\[^\s\"']+", "<path>", out)
    out = re.sub(r"(?i)([A-Z]:/Users/)[^/\s\"']+", r"\1<redacted>", out)
    return out[:240]


def box_contained_in(inner: Sequence[int], outer: Sequence[int]) -> bool:
    return (
        inner[0] < inner[2]
        and inner[1] < inner[3]
        and inner[0] >= outer[0]
        and inner[1] >= outer[1]
        and inner[2] <= outer[2]
        and inner[3] <= outer[3]
    )


def run_containing_point(
    runs: Sequence[tuple[int, int]], x: int
) -> tuple[int, int] | None:
    for a, b in runs:
        if a <= x < b:
            return a, b
    return None


def crop_from_screen_box(
    im: Image.Image, im_origin: tuple[int, int], screen_box: Sequence[int]
) -> Image.Image:
    ox, oy = im_origin
    rel = (
        int(screen_box[0]) - ox,
        int(screen_box[1]) - oy,
        int(screen_box[2]) - ox,
        int(screen_box[3]) - oy,
    )
    if not box_contained_in(rel, (0, 0, im.size[0], im.size[1])):
        raise ValueError(f"crop {rel} outside image size {im.size}")
    return im.crop(rel)


def top_corner_probe_points(
    left: int, right: int, top: int, k: float, stripe_period: int
) -> tuple[tuple[int, int], tuple[int, int], tuple[int, int], tuple[int, int]]:
    """Fixed top-left/right outside and inside probe points (client coords), no search."""
    oy = int(round(top + 2.0 * k))
    iy = int(round(top + 12.0 * k))
    oxl = int(round(left + 2.0 * k))
    oxr = int(round(right - 2.0 * k)) - 2
    return (oxl, oy), (oxr, oy), (oxl + stripe_period, iy), (oxr - stripe_period, iy)


def rounded_corner_verdict(
    outside_diffs: Sequence[float],
    inside_diffs: Sequence[float],
    outside_region_excluded: bool,
    inside_region_included: bool,
    background_phase_matched: bool = True,
    radius_dip: float = 23.0,
) -> dict[str, Any]:
    """Require every fixed corner pair to beat its outside diff by >5, with unchanged region flags."""
    if not outside_diffs or len(outside_diffs) != len(inside_diffs):
        raise ValueError("outside/inside diff lists must be non-empty and equal length")
    diff_out = round(sum(outside_diffs) / len(outside_diffs), 4)
    diff_in = round(sum(inside_diffs) / len(inside_diffs), 4)
    ok = bool(
        outside_region_excluded
        and inside_region_included
        and background_phase_matched
        and all(i_d > o_d + 5.0 for o_d, i_d in zip(outside_diffs, inside_diffs))
    )
    return {
        "outside_region_excluded": bool(outside_region_excluded),
        "inside_region_included": bool(inside_region_included),
        "background_phase_matched": bool(background_phase_matched),
        "outside_pixel_diff_vs_backdrop": round(diff_out, 2),
        "inside_pixel_diff_vs_backdrop": round(diff_in, 2),
        "corner_radius_dip_est": radius_dip,
        "ok": ok,
    }


# ---------------------------------------------------------------------------
# Win32 bindings (loaded lazily on Windows only)
# ---------------------------------------------------------------------------


class Win32:
    def __init__(self) -> None:
        if sys.platform != "win32":
            raise PreconditionError("smoke live check requires Windows")
        self.u = ctypes.windll.user32
        self.g = ctypes.windll.gdi32
        u, g = self.u, self.g

        def proto(dll: Any, name: str, restype: Any, argtypes: list[Any]) -> Any:
            fn = getattr(dll, name)
            fn.restype = restype
            fn.argtypes = argtypes
            return fn

        self.SetProcessDpiAwarenessContext = proto(
            u, "SetProcessDpiAwarenessContext", wintypes.BOOL, [ctypes.c_void_p]
        )
        self.FindWindowW = proto(
            u, "FindWindowW", wintypes.HWND, [wintypes.LPCWSTR, wintypes.LPCWSTR]
        )
        self.GetClassNameW = proto(
            u, "GetClassNameW", ctypes.c_int, [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        )
        self.GetWindowTextW = proto(
            u, "GetWindowTextW", ctypes.c_int, [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        )
        self.GetWindowThreadProcessId = proto(
            u, "GetWindowThreadProcessId", wintypes.DWORD,
            [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)],
        )
        self.IsWindowVisible = proto(u, "IsWindowVisible", wintypes.BOOL, [wintypes.HWND])
        self.GetWindowRgn = proto(
            u, "GetWindowRgn", ctypes.c_int, [wintypes.HWND, ctypes.c_void_p]
        )
        self.GetWindowRect = proto(
            u, "GetWindowRect", wintypes.BOOL, [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        )
        self.GetClientRect = proto(
            u, "GetClientRect", wintypes.BOOL, [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        )
        self.ClientToScreen = proto(
            u, "ClientToScreen", wintypes.BOOL, [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        )
        self.GetDpiForWindow = proto(u, "GetDpiForWindow", wintypes.UINT, [wintypes.HWND])
        self.SystemParametersInfoW = proto(
            u, "SystemParametersInfoW", wintypes.BOOL,
            [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT],
        )
        self.PostMessageW = proto(
            u, "PostMessageW", wintypes.BOOL,
            [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM],
        )
        self.SendMessageTimeoutW = proto(
            u, "SendMessageTimeoutW", ctypes.c_ssize_t,
            [
                wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t),
            ],
        )
        self.WindowFromPoint = proto(
            u, "WindowFromPoint", wintypes.HWND, [wintypes.POINT]
        )
        self.GetAncestor = proto(
            u, "GetAncestor", wintypes.HWND, [wintypes.HWND, wintypes.UINT]
        )
        self.GetParent = proto(u, "GetParent", wintypes.HWND, [wintypes.HWND])
        self.SetWindowLongPtrW = proto(
            u, "SetWindowLongPtrW", ctypes.c_ssize_t,
            [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t],
        )
        self.GetWindowLongPtrW = proto(
            u, "GetWindowLongPtrW", ctypes.c_ssize_t, [wintypes.HWND, ctypes.c_int]
        )
        self.EnumWindows = proto(
            u, "EnumWindows", wintypes.BOOL, [ctypes.c_void_p, wintypes.LPARAM]
        )
        self.CreateRectRgn = proto(
            g, "CreateRectRgn", ctypes.c_void_p,
            [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int],
        )
        self.PtInRegion = proto(
            g, "PtInRegion", wintypes.BOOL, [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        )
        self.GetRgnBox = proto(
            g, "GetRgnBox", ctypes.c_int, [ctypes.c_void_p, ctypes.POINTER(wintypes.RECT)]
        )
        self.DeleteObject = proto(g, "DeleteObject", wintypes.BOOL, [ctypes.c_void_p])

        self.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

    # -- basic queries ------------------------------------------------------

    def pid_of(self, hwnd: int | None) -> int:
        if not hwnd:
            return 0
        pid = wintypes.DWORD(0)
        self.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)

    def class_of(self, hwnd: int) -> str:
        buf = ctypes.create_unicode_buffer(256)
        n = self.GetClassNameW(hwnd, buf, len(buf))
        return buf.value if n > 0 else ""

    def title_of(self, hwnd: int) -> str:
        # Only ever called on HWNDs verified to belong to our spawned PID.
        buf = ctypes.create_unicode_buffer(64)
        n = self.GetWindowTextW(hwnd, buf, len(buf))
        return buf.value if n > 0 else ""

    def work_area(self) -> tuple[int, int, int, int]:
        rect = wintypes.RECT()
        if not self.SystemParametersInfoW(
            SPI_GETWORKAREA, 0, ctypes.byref(rect), 0
        ):
            raise CheckFailure("SPI_GETWORKAREA failed")
        return int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)

    def window_rect(self, hwnd: int) -> tuple[int, int, int, int]:
        rect = wintypes.RECT()
        if not self.GetWindowRect(hwnd, ctypes.byref(rect)):
            raise CheckFailure(f"GetWindowRect failed for hwnd {hwnd}")
        return int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)

    def client_origin_on_screen(self, hwnd: int) -> tuple[int, int]:
        pt = wintypes.POINT(0, 0)
        if not self.ClientToScreen(hwnd, ctypes.byref(pt)):
            raise CheckFailure(f"ClientToScreen failed for hwnd {hwnd}")
        return int(pt.x), int(pt.y)

    def enum_overlay_windows(self) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        cb_type = ctypes.CFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        me = self

        def _cb(hwnd: int, _lparam: int) -> bool:
            try:
                if me.class_of(hwnd) == WINDOW_CLASS:
                    r = me.window_rect(hwnd)
                    results.append(
                        {
                            "hwnd": int(hwnd),
                            "pid": me.pid_of(hwnd),
                            "visible": bool(me.IsWindowVisible(hwnd)),
                            "rect": list(r),
                        }
                    )
            except Exception:
                pass
            return True

        cb = cb_type(_cb)
        self.EnumWindows(ctypes.cast(cb, ctypes.c_void_p), 0)
        return results

    def hwnds_for_pid(self, pid: int) -> list[int]:
        return [w["hwnd"] for w in self.enum_overlay_windows() if w["pid"] == pid]

    def find_input_hwnd(self, pid: int | None = None) -> int:
        hwnd = self.FindWindowW(WINDOW_CLASS, WINDOW_TITLE_INPUT)
        if not hwnd:
            return 0
        owner_pid = self.pid_of(hwnd)
        if pid is not None and owner_pid != pid:
            return 0
        return int(hwnd)

    def window_from_point_pid(self, x_screen: int, y_screen: int) -> tuple[int, int]:
        hwnd = self.WindowFromPoint(wintypes.POINT(int(x_screen), int(y_screen)))
        if not hwnd:
            return 0, 0
        return int(hwnd), self.pid_of(hwnd)

    def is_pid_responsive(self, hwnd: int, pid: int) -> bool:
        if not hwnd or self.pid_of(hwnd) != pid:
            return False
        result = ctypes.c_size_t(0)
        ok = self.SendMessageTimeoutW(
            hwnd, WM_NULL, 0, 0, SMTO_ABORTIFHUNG | SMTO_BLOCK, 1500,
            ctypes.byref(result),
        )
        return bool(ok)

    def post_client(
        self, hwnd: int, pid: int, msg: int, x_client: float, y_client: float
    ) -> None:
        if self.pid_of(hwnd) != pid:
            raise CheckFailure("refusing PostMessageW: HWND does not belong to child PID")
        lp = pack_lparam(x_client, y_client)
        if not self.PostMessageW(hwnd, msg, 0, lp):
            raise CheckFailure(f"PostMessageW({hex(msg)}) failed")

    def post_close(self, hwnd: int, pid: int) -> bool:
        if self.pid_of(hwnd) != pid:
            return False
        return bool(self.PostMessageW(hwnd, WM_CLOSE, 0, 0))

    # -- region helpers (HRGN always deleted) -------------------------------

    def with_region(self, hwnd: int, fn: Callable[[ctypes.c_void_p, Any], Any]) -> Any:
        rgn = self.CreateRectRgn(0, 0, 0, 0)
        if not rgn:
            raise CheckFailure("CreateRectRgn failed")
        try:
            rc = self.GetWindowRgn(hwnd, rgn)
            box = wintypes.RECT()
            rt = self.GetRgnBox(rgn, ctypes.byref(box)) if rc else 0
            rbox = (
                int(box.left), int(box.top), int(box.right), int(box.bottom)
            ) if rt else (0, 0, 0, 0)
            return fn(rgn, rbox)
        finally:
            self.DeleteObject(rgn)

    def pt_in_region(self, rgn: ctypes.c_void_p, x_client: int, y_client: int) -> bool:
        return bool(self.PtInRegion(rgn, int(x_client), int(y_client)))

    def horizontal_runs(
        self, rgn: ctypes.c_void_p, y_client: int, x0: int, x1: int
    ) -> list[tuple[int, int]]:
        # Sample only in the window's bounding band; callers pass x0/x1 bounds.
        flags = [
            bool(self.PtInRegion(rgn, x, y_client))
            for x in range(x0, x1 + 1)
        ]
        return runs_from_flags(flags, start=x0)

    def region_snapshot(
        self, hwnd: int, y_client: int | None = None
    ) -> dict[str, Any]:
        wl, wt, wr, wb = self.window_rect(hwnd)

        def _query(rgn: ctypes.c_void_p, rbox: tuple[int, int, int, int]) -> dict[str, Any]:
            out: dict[str, Any] = {
                "rgn_box_client": list(rbox),
                "has_area": (rbox[2] - rbox[0]) > 8 and (rbox[3] - rbox[1]) > 8,
            }
            if y_client is not None:
                out["scan_y_client"] = y_client
                out["runs_client"] = self.horizontal_runs(
                    rgn, y_client, max(0, rbox[0] - 2), max(0, rbox[2] + 2)
                ) if (rbox[2] - rbox[0]) > 2 else []
            return out

        snap = self.with_region(hwnd, _query)
        snap["window_rect_screen"] = [wl, wt, wr, wb]
        snap["origin_screen"] = [wl, wt]
        return snap

    def vertical_extent_client(
        self, hwnd: int, x_client: int, y_inside: int
    ) -> tuple[int, int]:
        """Top (inclusive) and bottom (exclusive) of the PtInRegion run at x."""
        wl, wt, wr, wb = self.window_rect(hwnd)

        def _scan(rgn: ctypes.c_void_p, _rbox: Any) -> tuple[int, int]:
            if not self.PtInRegion(rgn, x_client, y_inside):
                raise CheckFailure("vertical_extent start point is outside window region")
            y = y_inside
            while y > 0 and self.PtInRegion(rgn, x_client, y - 1):
                y -= 1
            top = y
            y = y_inside
            limit = max(wb - wt, wb) + 64
            while y < limit and self.PtInRegion(rgn, x_client, y + 1):
                y += 1
            return top, y + 1

        return self.with_region(hwnd, _scan)


# ---------------------------------------------------------------------------
# Backdrop (opaque, striped, test-only, inside work area, never capturing user UI)
# ---------------------------------------------------------------------------


STRIPE_LIGHT = "#f4d35e"
STRIPE_DARK = "#1d2d50"


class Backdrop:
    def __init__(self, win: Win32) -> None:
        import tkinter as tk

        self.win = win
        self.tk = tk
        wx0, wy0, wx1, wy1 = win.work_area()
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.title("")
        self.root.resizable(False, False)
        raw_hwnd = int(self.root.winfo_id())
        top_hwnd = int(win.GetAncestor(raw_hwnd, GA_ROOT) or raw_hwnd)
        self.hwnd = top_hwnd

        # Never activate/focus or show a taskbar button; strip caption first.
        exstyle = int(win.GetWindowLongPtrW(self.hwnd, GWL_EXSTYLE))
        win.SetWindowLongPtrW(
            self.hwnd, GWL_EXSTYLE, exstyle | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
        )
        dpi = int(win.GetDpiForWindow(self.hwnd)) or 96
        k = dpi / 96.0
        work_w = wx1 - wx0
        work_h = wy1 - wy0
        bh = min(work_h, int(math.ceil(680.0 * k)))
        bx0, bx1, by1 = wx0, wx1, wy1
        by0 = by1 - bh
        self.rect = (bx0, by0, bx1, by1)
        self.scale = k

        self.canvas = tk.Canvas(
            self.root, bg=STRIPE_DARK, width=work_w, height=bh,
            highlightthickness=0, bd=0,
        )
        self.canvas.pack(fill="both", expand=True)
        sw = max(6, int(round(6.0 * k)))
        for x in range(0, work_w, sw):
            idx = x // sw
            color = STRIPE_LIGHT if idx % 2 == 0 else STRIPE_DARK
            self.canvas.create_rectangle(x, 0, x + sw, bh, fill=color, width=0)
        self.root.geometry(f"{work_w}x{bh}+{bx0}+{by0}")
        # Keep below Tidebar: pump initial paint BEFORE Tidebar is launched and
        # never call lift()/SetWindowPos afterwards.

    def pump(self, seconds: float, proc: subprocess.Popen[bytes] | None = None) -> None:
        deadline = time.perf_counter() + seconds
        while True:
            self.root.update()
            if proc is not None and proc.poll() is not None:
                raise CheckFailure(f"Tidebar exited early with code {proc.returncode}")
            now = time.perf_counter()
            if now >= deadline:
                break
            time.sleep(min(0.02, max(0.0, deadline - now)))

    def client_screen_box(self) -> tuple[int, int, int, int]:
        # Exact client rectangle origin (ClientToScreen) and size (GetClientRect).
        ox, oy = self.win.client_origin_on_screen(self.hwnd)
        cr = wintypes.RECT()
        if not self.win.GetClientRect(self.hwnd, ctypes.byref(cr)):
            raise CheckFailure("GetClientRect failed for backdrop")
        return ox, oy, ox + int(cr.right), oy + int(cr.bottom)

    def safe_interior(self, margin: int = 8) -> tuple[int, int, int, int]:
        cx0, cy0, cx1, cy1 = self.client_screen_box()
        return (cx0 + margin, cy0 + margin, cx1 - margin, cy1 - margin)

    def guard_box(
        self, box: tuple[int, int, int, int], allowed_pids: set[int], dense: bool = True
    ) -> None:
        interior = self.safe_interior(margin=6)
        if not box_contained_in(box, interior):
            raise CheckFailure(
                f"refusing capture: box {box} not strictly inside backdrop {interior}"
            )
        wx0, wy0, wx1, wy1 = self.win.work_area()
        if box[3] > wy1 or box[0] < wx0 or box[2] > wx1:
            raise CheckFailure(f"refusing capture: box {box} outside work area")
        cols = (0.15, 0.5, 0.85) if not dense else (0.1, 0.25, 0.4, 0.55, 0.7, 0.85)
        rows = (0.2, 0.5, 0.8) if not dense else (0.12, 0.3, 0.5, 0.7, 0.88)
        for fx in cols:
            for fy in rows:
                px = int(box[0] + (box[2] - box[0]) * fx)
                py = int(box[1] + (box[3] - box[1]) * fy)
                hwnd, pid = self.win.window_from_point_pid(px, py)
                if pid not in allowed_pids:
                    raise CheckFailure(
                        "refusing capture: non-fixture window at "
                        f"({px},{py}) hwnd={hwnd} pid={pid}"
                    )

    def grab(
        self, box: tuple[int, int, int, int], allowed_pids: set[int], dense: bool = True
    ) -> Image.Image:
        self.guard_box(box, allowed_pids, dense=dense)
        return ImageGrab.grab(bbox=box)

    def destroy(self) -> None:
        try:
            self.root.destroy()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Region analysis helpers on window-region snapshots
# ---------------------------------------------------------------------------


def measure_bar_geometry(
    win: Win32, input_hwnd: int, bottom_screen: int, k: float
) -> dict[str, Any]:
    wl, wt, _wr, _wb = win.window_rect(input_hwnd)
    bar_y_client = bottom_screen - wt - int(30.0 * k)

    def _q(rgn: ctypes.c_void_p, rbox: tuple[int, int, int, int]) -> list[tuple[int, int]]:
        x0 = max(0, rbox[0] - 4)
        x1 = rbox[2] + 4
        return win.horizontal_runs(rgn, bar_y_client, x0, x1)

    runs = win.with_region(input_hwnd, _q)
    islands: list[dict[str, Any]] = []
    for left, right in runs:
        mx = (left + right) // 2
        try:
            top, bot = win.vertical_extent_client(input_hwnd, mx, bar_y_client)
        except CheckFailure:
            continue
        islands.append(
            {
                "left": left, "right": right, "top": top, "bot": bot,
                "w_px": right - left, "h_px": bot - top, "cx": mx,
                "cy": (top + bot) // 2,
            }
        )

    # Pill is the tallest closed bar island (46 DIP height / 8 DIP margin vs 40/11).
    pill = max(islands, key=lambda d: d["h_px"]) if islands else None

    # Rounded-region checks on each wide-enough island.
    round_checks: list[dict[str, Any]] = []

    def _chord_at(
        rgn: ctypes.c_void_p, yc: int, mx: int
    ) -> tuple[int, int] | None:
        # At centre x=mx, the chord containing mx belongs to this convex island.
        runs_y = win.horizontal_runs(rgn, yc, max(0, mx - 900), mx + 900)
        return run_containing_point(runs_y, mx)

    for isl in islands:
        if isl["w_px"] < 50:
            continue
        y_edge = isl["top"] + max(1, int(round(2.0 * k)))
        mid_chord, edge_chord = win.with_region(
            input_hwnd,
            lambda rgn, _rb, i=isl, ye=y_edge: (
                _chord_at(rgn, i["cy"], i["cx"]),
                _chord_at(rgn, ye, i["cx"]),
            ),
        )
        if mid_chord and edge_chord:
            mid_w = mid_chord[1] - mid_chord[0]
            edge_w = edge_chord[1] - edge_chord[0]
            corner_sq_excluded = win.with_region(
                input_hwnd,
                lambda rgn, _rb, i=isl: not win.pt_in_region(
                    rgn, i["left"] + 2, i["top"] + 2
                ),
            )
            inside_diag_included = win.with_region(
                input_hwnd,
                lambda rgn, _rb, i=isl: win.pt_in_region(
                    rgn, i["left"] + int(8.0 * k), i["top"] + int(8.0 * k)
                ),
            )
            narrow_ok = edge_w <= mid_w - max(3.0, 4.0 * k)
            round_checks.append(
                {
                    "island_width_px": isl["w_px"],
                    "mid_chord_px": mid_w,
                    "near_top_chord_px": edge_w,
                    "corner_square_outside_region": corner_sq_excluded,
                    "diagonal_inside_region": inside_diag_included,
                    "ok": bool(narrow_ok and corner_sq_excluded and inside_diag_included),
                }
            )

    # Independent hit-test checks: WindowFromPoint + gap passthrough via backdrop.
    ox, oy = wl, wt
    inside_hits: list[dict[str, Any]] = []
    for isl in islands:
        _hwnd, pid = win.window_from_point_pid(isl["cx"] + ox, isl["cy"] + oy)
        inside_hits.append({"point_screen": [isl["cx"] + ox, isl["cy"] + oy], "pid": pid})

    gap_hits: list[dict[str, Any]] = []
    for a, b in zip(islands, islands[1:]):
        gap_px = b["left"] - a["right"]
        if gap_px >= 4:
            gx = (a["right"] + b["left"]) // 2
            gy = bar_y_client
            in_rgn = win.with_region(
                input_hwnd, lambda rgn, _rb, x=gx, y=gy: win.pt_in_region(rgn, x, y)
            )
            wp_hwnd, wp_pid = win.window_from_point_pid(gx + ox, gy + oy)
            gap_hits.append(
                {
                    "gap_px": gap_px,
                    "pt_in_region": in_rgn,
                    "window_from_point_pid": wp_pid,
                    "window_from_point_hwnd": wp_hwnd,
                    "ok": (not in_rgn) and wp_pid == os.getpid(),
                }
            )

    return {
        "bar_y_client": bar_y_client,
        "runs_client": [[i["left"], i["right"]] for i in islands],
        "interval_count": len(islands),
        "islands": islands,
        "pill": pill,
        "round_checks": round_checks,
        "inside_hits": inside_hits,
        "gap_hits": gap_hits,
    }


def measure_top_panel_rect(
    win: Win32, input_hwnd: int, k: float
) -> dict[str, Any]:
    """Largest/tallest panel rect: union top + scanline at top + 30 DIP below r=28 DIP."""
    def _q(rgn: ctypes.c_void_p, rbox: tuple[int, int, int, int]) -> dict[str, Any]:
        if (rbox[2] - rbox[0]) <= 8 or (rbox[3] - rbox[1]) <= 8:
            raise CheckFailure("window region empty while measuring panel")
        yc = rbox[1] + max(1, int(round(30.0 * k)))
        runs = win.horizontal_runs(rgn, yc, max(0, rbox[0] - 4), rbox[2] + 4)
        if not runs:
            raise CheckFailure("no horizontal region runs at panel scanline")
        left, right = max(runs, key=lambda ab: ab[1] - ab[0])
        mx = (left + right) // 2
        if not win.pt_in_region(rgn, mx, yc):
            raise CheckFailure("panel scanline midpoint outside region")
        bot = yc
        limit = max(rbox[3], yc + 200) + 400
        while bot < limit and win.pt_in_region(rgn, mx, bot + 1):
            bot += 1
        return {
            "left": left, "right": right, "top": rbox[1], "bot": bot + 1,
            "w_px": right - left, "h_px": (bot + 1) - rbox[1],
            "scan_y_client": yc, "intervals_at_line": len(runs),
        }

    rect = win.with_region(input_hwnd, _q)
    wl, wt, _wr, _wb = win.window_rect(input_hwnd)
    rect["box_screen"] = [
        wl + rect["left"], wt + rect["top"], wl + rect["right"], wt + rect["bot"]
    ]
    rect["origin_screen"] = [wl, wt]
    return rect


# ---------------------------------------------------------------------------
# Smoke runner
# ---------------------------------------------------------------------------


def _wait_for_input_window(
    win: Win32, proc: subprocess.Popen[bytes], backdrop: Backdrop, timeout_s: float
) -> tuple[int, int]:
    deadline = time.perf_counter() + timeout_s
    last_err = "window not found"
    while time.perf_counter() < deadline:
        backdrop.pump(0.0)
        if proc.poll() is not None:
            raise CheckFailure(
                f"Tidebar exited before ready (code {proc.returncode})"
            )
        # Refuse to touch a foreign instance if another PID appears in this class.
        overlay = win.enum_overlay_windows()
        foreign = [w for w in overlay if w["pid"] != proc.pid]
        if foreign:
            raise CheckFailure("foreign Tidebar.Blood.Overlay window present")
        hwnd = win.find_input_hwnd(pid=proc.pid)
        if hwnd and win.IsWindowVisible(hwnd):
            snap = win.region_snapshot(hwnd)
            if snap["has_area"]:
                try:
                    bar_y = win.work_area()[3] - win.window_rect(hwnd)[1] - int(
                        30.0 * (win.GetDpiForWindow(hwnd) or 96) / 96.0
                    )
                    runs = win.with_region(
                        hwnd,
                        lambda rgn, rbox: win.horizontal_runs(
                            rgn, bar_y, max(0, rbox[0]), max(1, rbox[2])
                        ),
                    )
                    if len(runs) >= 3:
                        return hwnd, int(win.GetDpiForWindow(hwnd)) or 96
                except CheckFailure as exc:
                    last_err = str(exc)
        backdrop.pump(0.025)
    raise CheckFailure(f"readiness timeout via real window: {last_err}")


def _wait_region_stable(
    win: Win32,
    input_hwnd: int,
    pid: int,
    backdrop: Backdrop,
    proc: subprocess.Popen[bytes],
    timeout_s: float = 5.0,
    min_wait_s: float = 0.65,
) -> dict[str, Any]:
    start = time.perf_counter()
    deadline = start + timeout_s
    last_sig: tuple[int, int, int, int] | None = None
    stable_count = 0
    while time.perf_counter() < deadline:
        backdrop.pump(0.035, proc)
        snap = win.region_snapshot(input_hwnd)
        if not snap["has_area"]:
            last_sig = None
            stable_count = 0
            continue
        b = tuple(snap["rgn_box_client"])
        sig = (b[0], b[1], b[2] - b[0], b[3] - b[1])
        if last_sig is not None and max(abs(sig[i] - last_sig[i]) for i in range(4)) <= 1:
            stable_count += 1
        else:
            stable_count = 0
        last_sig = sig
        if (
            time.perf_counter() - start >= min_wait_s and stable_count >= 3
        ):
            return snap
    raise CheckFailure("window region did not stabilize before timeout")


def run_smoke(
    exe: Path,
    out_dir: Path,
    timeout_s: float,
    motion_duration_s: float,
    min_motion_frames: int,
    max_motion_frames: int,
) -> dict[str, Any]:
    if sys.platform != "win32":
        raise PreconditionError("live smoke check is Windows-only")
    if not exe.is_file():
        raise PreconditionError(f"--exe not found or not a file: {exe}")
    out_dir.mkdir(parents=True, exist_ok=True)

    win = Win32()
    preexisting = win.enum_overlay_windows()
    if preexisting or win.FindWindowW(WINDOW_CLASS, None) or win.FindWindowW(WINDOW_CLASS, WINDOW_TITLE_INPUT):
        raise PreconditionError(
            "an existing Tidebar.Blood.Overlay window is present; refusing to launch or touch it"
        )

    summary: dict[str, Any] = {
        "ok": False,
        "smooth_commit": UPSTREAM_COMMIT,
        "exe_name": exe.name,
        "username_fixture": SYNTHETIC_USERNAME,
        "errors": [],
    }
    proc: subprocess.Popen[bytes] | None = None
    backdrop: Backdrop | None = None
    temp_home = Path(tempfile.mkdtemp(prefix="tidebar-smoke-home-"))
    real_user = os.environ.get("USERNAME", "")
    stderr_tail: list[str] = []
    stdout_tail: list[str] = []
    reader_threads: list[threading.Thread] = []

    def _reader(stream: Any, sink: list[str]) -> None:
        try:
            for line in iter(stream.readline, b""):
                s = line.decode("utf-8", errors="replace").rstrip("\r\n")
                sink.append(redact_text(s, [real_user, str(temp_home)]))
                if len(sink) > 40:
                    del sink[0]
        except Exception:
            pass

    input_hwnd = 0

    try:
        backdrop = Backdrop(win)
        backdrop.pump(0.3)
        summary["backdrop_screen_client"] = list(backdrop.client_screen_box())
        summary["work_area"] = list(win.work_area())

        # Backdrop-only baseline captured BEFORE Tidebar exists on screen.
        bar_band_box = (
            backdrop.rect[0] + 12,
            backdrop.rect[1] + 12,
            backdrop.rect[2] - 12,
            backdrop.rect[3] - 6,
        )
        allowed_only_backdrop = {os.getpid()}
        backdrop_only_full = backdrop.grab(bar_band_box, allowed_only_backdrop)
        if ImageStat.Stat(backdrop_only_full.convert("L")).stddev[0] < 15.0:
            raise PreconditionError("backdrop stripes are not visibly painted on screen")

        proc = subprocess.Popen(
            [str(exe), "--try", "--diagnostics", "--no-media"],
            cwd=str(exe.parent),
            env=dict(
                os.environ,
                USERNAME=SYNTHETIC_USERNAME,
                TIDEBAR_HOME=str(temp_home),
            ),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for stream, sink in ((proc.stdout, stdout_tail), (proc.stderr, stderr_tail)):
            t = threading.Thread(target=_reader, args=(stream, sink), daemon=True)
            t.start()
            reader_threads.append(t)

        input_hwnd, dpi = _wait_for_input_window(win, proc, backdrop, timeout_s)
        k = dpi / 96.0
        summary["pid"] = proc.pid
        summary["dpi"] = dpi
        summary["scale"] = round(k, 4)

        # Enumerate windows and prove every overlay HWND belongs to this child.
        overlay_wins = [w for w in win.enum_overlay_windows() if w["pid"] == proc.pid]
        hwnds = win.hwnds_for_pid(proc.pid)
        if not hwnds or any(win.pid_of(h) != proc.pid for h in hwnds):
            raise CheckFailure("overlay HWND ownership by child PID failed")
        found_input = win.find_input_hwnd()
        if found_input and win.pid_of(found_input) != proc.pid:
            raise CheckFailure("FindWindowW returned a foreign input HWND")
        summary["overlay_windows_for_pid"] = len(overlay_wins)
        summary["input_hwnd_owned_by_child"] = win.pid_of(input_hwnd) == proc.pid

        wl, wt, _wr, _wb = win.window_rect(input_hwnd)
        bottom_screen = win.work_area()[3]
        room_dip = bottom_screen / k - 24.0

        backdrop.pump(0.7, proc)

        # Diagnostics readiness line (secondary to real-window readiness).
        ready_lines = [s for s in stderr_tail if s.startswith("Ready ")]
        summary["diagnostics_ready_line_seen"] = bool(ready_lines)
        if ready_lines:
            summary["diagnostics_ready"] = ready_lines[0]

        # ---- Resting state ----
        bar_y = bottom_screen - wt - int(30.0 * k)
        bar_snap = win.region_snapshot(input_hwnd, bar_y)
        xs0 = max(0, bar_snap["rgn_box_client"][0] - 30)
        xs1 = bar_snap["rgn_box_client"][2] + 30
        bars_box_client = (xs0, bar_y - int(40 * k), xs1, bottom_screen - wt)
        bar_box_screen = (
            wl + bars_box_client[0],
            wt + bars_box_client[1],
            wl + bars_box_client[2],
            wt + bars_box_client[3],
        )
        # Clamp bar_box strictly inside backdrop safe interior while keeping islands.
        bi = backdrop.safe_interior(margin=6)
        bar_box_screen = (
            max(bi[0], bar_box_screen[0]),
            max(bi[1], bar_box_screen[1]),
            min(bi[2], bar_box_screen[2]),
            min(bi[3], bar_box_screen[3]),
        )
        allowed_live = {os.getpid(), proc.pid}
        rest_img = backdrop.grab(bar_box_screen, allowed_live)

        geom = measure_bar_geometry(win, input_hwnd, bottom_screen, k)
        gaps = geom["gap_hits"]
        rounds = geom["round_checks"]
        inside_hits = geom["inside_hits"]
        pill = geom["pill"]
        resting_ok = (
            geom["interval_count"] >= 3
            and len(gaps) >= 2
            and all(g["ok"] for g in gaps)
            and len(rounds) >= 3
            and all(r["ok"] for r in rounds)
            and len(inside_hits) >= 3
            and all(h["pid"] == proc.pid for h in inside_hits)
            and pill is not None
            and win.is_pid_responsive(input_hwnd, proc.pid)
        )
        if pill is None:
            raise CheckFailure("resting pill island not identified")

        # Blur + rounded corner checks on pill (clean ink-free bottom band of pill).
        l, r_, t, b_ = pill["left"], pill["right"], pill["top"], pill["bot"]
        pw, ph = pill["w_px"], pill["h_px"]

        blur_client_box = (
            l + int(0.35 * pw), b_ - int(6.0 * k),
            l + int(0.65 * pw), b_ - int(2.5 * k),
        )
        bx_a = min(blur_client_box[0], blur_client_box[2] - 8)
        bx_b = max(blur_client_box[2], bx_a + 8)
        by_a = min(blur_client_box[1], blur_client_box[3] - 4)
        by_b = max(blur_client_box[3], by_a + 4)
        blur_screen_abs = (wl + bx_a, wt + by_a, wl + bx_b, wt + by_b)

        blur_bg_crop = crop_from_screen_box(backdrop_only_full, bar_band_box[:2], blur_screen_abs)
        blur_rest_crop = crop_from_screen_box(rest_img, bar_box_screen[:2], blur_screen_abs)
        std_bg = float(ImageStat.Stat(blur_bg_crop.convert("L")).stddev[0])
        std_glass = float(ImageStat.Stat(blur_rest_crop.convert("L")).stddev[0])
        tint_diff = diff_metrics(blur_bg_crop, blur_rest_crop)["mean_abs_diff"]
        blur_ratio = (std_glass / std_bg) if std_bg > 0 else 1.0
        blur_ok = std_bg >= 20.0 and blur_ratio <= 0.7 and tint_diff >= 3.0

        # Rounded corners on pill (radius = 23 DIP). Fixed top-left and top-right
        # probes avoid the deep bottom drop shadow. Inside probes shift by one
        # integer stripe period so each pair shares identical background phase.
        # Probe geometry and region checks are pre-determined, never chosen by
        # diff outcomes; each fixed corner must satisfy diff_in > diff_out + 5.
        stripe_period = 2 * max(6, int(round(6.0 * backdrop.scale)))
        out_l_pt, out_r_pt, in_l_pt, in_r_pt = top_corner_probe_points(l, r_, t, k, stripe_period)
        probe_pts = (out_l_pt, out_r_pt, in_l_pt, in_r_pt)
        screen_boxes = [
            (wl + px, wt + py, wl + px + 2, wt + py + 2) for (px, py) in probe_pts
        ]
        for sb in screen_boxes:
            if not (box_contained_in(sb, bar_band_box) and box_contained_in(sb, bar_box_screen)):
                raise CheckFailure(f"top-corner probe box {sb} outside capture boxes")
        out_crops = [
            (
                crop_from_screen_box(backdrop_only_full, bar_band_box[:2], screen_boxes[i]),
                crop_from_screen_box(rest_img, bar_box_screen[:2], screen_boxes[i]),
            )
            for i in (0, 1)
        ]
        in_crops = [
            (
                crop_from_screen_box(backdrop_only_full, bar_band_box[:2], screen_boxes[i]),
                crop_from_screen_box(rest_img, bar_box_screen[:2], screen_boxes[i]),
            )
            for i in (2, 3)
        ]
        outside_diffs = [diff_metrics(a, b)["mean_abs_diff"] for a, b in out_crops]
        inside_diffs = [diff_metrics(a, b)["mean_abs_diff"] for a, b in in_crops]
        bg_phase_ok = all(op[0].tobytes() == ip[0].tobytes() for op, ip in zip(out_crops, in_crops))
        (ox_l, oy_t), (ox_r, _), (ix_l, iy_t), (ix_r, _) = probe_pts
        corner_rgn_outside, corner_rgn_inside = win.with_region(
            input_hwnd,
            lambda rgn, _rb: (
                not win.pt_in_region(rgn, ox_l, oy_t) and not win.pt_in_region(rgn, ox_r, oy_t),
                bool(win.pt_in_region(rgn, ix_l, iy_t)) and bool(win.pt_in_region(rgn, ix_r, iy_t)),
            ),
        )
        corner_res = rounded_corner_verdict(
            outside_diffs, inside_diffs,
            bool(corner_rgn_outside), bool(corner_rgn_inside), bg_phase_ok,
        )
        corner_res["probes"] = "top-left+top-right"
        corner_clip_ok = corner_res["ok"]

        summary["resting"] = {
            "ok": bool(resting_ok),
            "interval_count": geom["interval_count"],
            "intervals_client": geom["runs_client"],
            "pill_dip_size": [round(pw / k, 2), round(ph / k, 2)],
            "gap_passthrough_count": sum(1 for g in gaps if g["ok"]),
            "gaps_checked": len(gaps),
            "gap_details": [
                {"gap_px": g["gap_px"], "wp_pid_is_backdrop": g["ok"]} for g in gaps
            ],
            "rounded_region_checks": len(rounds),
            "rounded_region_passed": sum(1 for x in rounds if x["ok"]),
            "inside_window_from_point_child_pid": sum(
                1 for h in inside_hits if h["pid"] == proc.pid
            ),
            "responds_wm_null": win.is_pid_responsive(input_hwnd, proc.pid),
            "blur": {
                "backdrop_stddev": round(std_bg, 2),
                "glass_stddev": round(std_glass, 2),
                "stddev_ratio": round(blur_ratio, 4),
                "mean_abs_tint_diff": round(tint_diff, 2),
                "ok": bool(blur_ok),
            },
            "rounded_corners": corner_res,
        }
        # Do not silently ignore blur/corner failures: include in overall verdict.
        summary["resting"]["ok"] = bool(
            summary["resting"]["ok"] and blur_ok and corner_clip_ok
        )
        rest_img.save(out_dir / "frame_rest.png")

        # ---- Click pill + continuous motion series (same instance) ----
        motion_w = int(round(456.0 * k)) + int(round(80.0 * k))
        mx_screen = int(wl + pill["cx"])
        x0 = mx_screen - motion_w // 2
        x0 = max(bi[0], min(bi[2] - motion_w, x0))
        motion_box = (
            int(x0),
            bi[1],
            int(x0 + motion_w),
            bi[3],
        )
        if not box_contained_in(motion_box, bi):
            raise CheckFailure(f"motion capture box {motion_box} escapes backdrop {bi}")

        pre_click = backdrop.grab(motion_box, allowed_live)
        click_x_client = pill["cx"]
        click_y_client = pill["cy"]
        t_post = time.perf_counter()
        win.post_client(input_hwnd, proc.pid, WM_LBUTTONUP, click_x_client, click_y_client)

        frames: list[Image.Image] = []
        timestamps: list[float] = []
        while len(frames) < max_motion_frames:
            backdrop.pump(0.0)
            if proc.poll() is not None:
                raise CheckFailure("Tidebar exited during continuous motion capture")
            t0 = time.perf_counter()
            im = ImageGrab.grab(bbox=motion_box)
            t1 = time.perf_counter()
            # Every retained frame passes a 3x3 live WindowFromPoint ownership grid.
            backdrop.guard_box(motion_box, allowed_live, dense=False)
            frames.append(im)
            timestamps.append((t0 + t1) * 0.5 - t_post)
            if len(frames) >= min_motion_frames and timestamps[-1] >= motion_duration_s:
                break

        backdrop.pump(0.8, proc)
        _home_snap = _wait_region_stable(
            win, input_hwnd, proc.pid, backdrop, proc, timeout_s=timeout_s, min_wait_s=0.2
        )
        home_rect = measure_top_panel_rect(win, input_hwnd, k)
        home_img = backdrop.grab(motion_box, allowed_live)
        home_img.save(out_dir / "frame_home.png")

        # Pixel-change evidence across consecutive frames and vs rest/final.
        consecutive = [
            diff_metrics(frames[i], frames[i + 1]) for i in range(len(frames) - 1)
        ]
        consec_summary = summarize_consecutive_diffs(consecutive)
        rest_diffs = [diff_metrics(pre_click, f)["mean_abs_diff"] for f in frames]
        home_diffs = [diff_metrics(home_img, f)["mean_abs_diff"] for f in frames]
        intermediate_both = sum(
            1 for d_r, d_h in zip(rest_diffs, home_diffs) if d_r >= 0.5 and d_h >= 0.5
        )
        overall_change_vs_rest = diff_metrics(pre_click, home_img)["mean_abs_diff"]
        timing = motion_timing(timestamps)
        motion_ok = (
            timing["frames"] >= min(min_motion_frames, 20)
            and consec_summary["continuous_ok"]
            and overall_change_vs_rest >= 2.0
            and intermediate_both >= 3
            and max(rest_diffs, default=0.0) >= 1.0
        )

        exp_hw, exp_hh = expected_home_dip(room_dip)
        exp_wp = exp_hw * k
        exp_hp = exp_hh * k
        home_tol = max(5.0, 4.0 * k)
        home_rect_ok = (
            size_within(home_rect["w_px"], exp_wp, home_tol)
            and size_within(home_rect["h_px"], exp_hp, home_tol)
            and home_rect["w_px"] > pill["w_px"] * 1.4
        )
        home_box = home_rect["box_screen"]
        home_contained_in_motion = (
            motion_box[0] <= home_box[0] and motion_box[1] <= home_box[1]
            and motion_box[2] >= home_box[2] and motion_box[3] >= home_box[3]
        )
        _home_wfm_hwnd, home_wfm_pid = win.window_from_point_pid(
            (home_box[0] + home_box[2]) // 2, (home_box[1] + home_box[3]) // 2
        )
        home_responsive = win.is_pid_responsive(input_hwnd, proc.pid)

        summary["motion"] = {
            "ok": bool(motion_ok),
            "source": "PIL.ImageGrab",
            "same_instance_pid": proc.pid,
            "instance_still_running": proc.poll() is None,
            "time_since_click_first_frame_s": round(timestamps[0], 4) if timestamps else None,
            "time_since_click_last_frame_s": round(timestamps[-1], 4) if timestamps else None,
            "timing": timing,
            "consecutive": consec_summary,
            "consecutive_mean_abs_diff": [p["mean_abs_diff"] for p in consecutive],
            "max_mean_diff_vs_rest": round(max(rest_diffs, default=0.0), 3),
            "overall_change_rest_to_home": round(overall_change_vs_rest, 3),
            "intermediate_frames_differing_from_rest_and_home": intermediate_both,
        }
        summary["home"] = {
            "ok": bool(home_rect_ok and home_contained_in_motion and home_wfm_pid == proc.pid and home_responsive),
            "measured_dip_size": [
                round(home_rect["w_px"] / k, 2), round(home_rect["h_px"] / k, 2)
            ],
            "expected_dip_size": [exp_hw, round(exp_hh, 2)],
            "pixel_width_expected": exp_wp,
            "pixel_height_expected": round(exp_hp, 2),
            "region_box_screen": home_box,
            "contained_in_motion_capture": home_contained_in_motion,
            "window_from_point_child_pid": home_wfm_pid == proc.pid,
            "responds_wm_null": home_responsive,
        }

        saved_motion_names: list[str] = []
        for name, idx in zip(MOTION_FRAME_NAMES, pick_motion_frame_indices(len(frames))):
            frames[idx].save(out_dir / name)
            saved_motion_names.append(name)
        summary["saved_frames"] = [
            "frame_rest.png", "frame_home.png", *saved_motion_names
        ]

        # ---- Menu opening via native right-button message ----
        menu_click_x = home_rect["left"] + home_rect["w_px"] // 2
        menu_click_y_screen = bottom_screen - int(30.0 * k)
        menu_click_y_client = menu_click_y_screen - wt
        win.post_client(
            input_hwnd, proc.pid, WM_RBUTTONUP, menu_click_x, menu_click_y_client
        )
        backdrop.pump(0.75, proc)
        _menu_snap = _wait_region_stable(
            win, input_hwnd, proc.pid, backdrop, proc, timeout_s=timeout_s, min_wait_s=0.1
        )
        menu_rect = measure_top_panel_rect(win, input_hwnd, k)
        exp_menu_w, exp_menu_h = 232.0 * k, 154.0 * k
        menu_tol = max(5.0, 4.0 * k)
        menu_size_ok = (
            size_within(menu_rect["w_px"], exp_menu_w, menu_tol)
            and size_within(menu_rect["h_px"], exp_menu_h, menu_tol)
            and menu_rect["w_px"] < home_rect["w_px"] * 0.8
        )
        mb = menu_rect["box_screen"]
        menu_crop = (
            max(bi[0], mb[0] - int(20 * k)),
            max(bi[1], mb[1] - int(20 * k)),
            min(bi[2], mb[2] + int(20 * k)),
            min(bi[3], mb[3] + int(20 * k)),
        )
        menu_img = backdrop.grab(menu_crop, allowed_live)
        menu_img.save(out_dir / "frame_menu.png")
        summary["saved_frames"].append("frame_menu.png")

        # Space vacated by Home must be click-through again (backdrop underneath).
        vacated_points_checked = 0
        vacated_passthrough_ok = 0
        hx0, hy0, hx1, hy1 = home_box
        for fx in (0.08, 0.25, 0.5, 0.75, 0.92):
            for fy in (0.06, 0.2, 0.4, 0.6, 0.85):
                sx = int(hx0 + (hx1 - hx0) * fx)
                sy = int(hy0 + (hy1 - hy0) * fy)
                cxp, cyp = sx - wl, sy - wt
                if not (
                    bi[0] <= sx < bi[2] and bi[1] <= sy < bi[3]
                ):
                    continue
                in_rgn = win.with_region(
                    input_hwnd, lambda rgn, _rb, x=cxp, y=cyp: win.pt_in_region(rgn, x, y)
                )
                if not in_rgn:
                    vacated_points_checked += 1
                    _h, wpid = win.window_from_point_pid(sx, sy)
                    if wpid == os.getpid():
                        vacated_passthrough_ok += 1

        menu_responsive = win.is_pid_responsive(input_hwnd, proc.pid)
        menu_wfm_inside = win.with_region(
            input_hwnd,
            lambda rgn, _rb: win.pt_in_region(
                rgn, (menu_rect["left"] + menu_rect["right"]) // 2,
                (menu_rect["top"] + menu_rect["bot"]) // 2,
            ),
        )
        summary["menu"] = {
            "ok": bool(
                menu_size_ok
                and menu_responsive
                and menu_wfm_inside
                and vacated_points_checked >= 2
                and vacated_passthrough_ok == vacated_points_checked
            ),
            "measured_dip_size": [
                round(menu_rect["w_px"] / k, 2), round(menu_rect["h_px"] / k, 2)
            ],
            "expected_dip_size": [232.0, 154.0],
            "region_box_screen": mb,
            "responds_wm_null": menu_responsive,
            "vacated_home_points_outside_region": vacated_points_checked,
            "vacated_home_points_hit_backdrop": vacated_passthrough_ok,
        }

        summary["ok"] = bool(
            summary["resting"]["ok"]
            and summary["motion"]["ok"]
            and summary["home"]["ok"]
            and summary["menu"]["ok"]
        )

    except Exception as exc:
        summary["errors"].append(f"{type(exc).__name__}: {redact_text(str(exc), [real_user, str(temp_home)])}")
    finally:
        # Only ever close/kill the Popen we spawned, and verify HWND ownership first.
        shutdown: dict[str, Any] = {
            "wm_close_sent_to_own_hwnd": False,
            "closed_cleanly": False,
            "exit_code": None,
            "forced_terminate": False,
        }
        if proc is not None:
            try:
                if proc.poll() is None:
                    target_hwnd = 0
                    if input_hwnd and win.pid_of(input_hwnd) == proc.pid:
                        target_hwnd = input_hwnd
                    else:
                        cand = win.hwnds_for_pid(proc.pid)
                        target_hwnd = cand[0] if cand else 0
                    if target_hwnd and win.pid_of(target_hwnd) == proc.pid:
                        shutdown["wm_close_sent_to_own_hwnd"] = bool(
                            win.PostMessageW(target_hwnd, WM_CLOSE, 0, 0)
                        )
                    try:
                        shutdown["exit_code"] = proc.wait(timeout=5.0)
                        shutdown["closed_cleanly"] = shutdown["exit_code"] == 0
                    except subprocess.TimeoutExpired:
                        # Terminate ONLY our own stuck child process object.
                        shutdown["forced_terminate"] = True
                        proc.terminate()
                        try:
                            shutdown["exit_code"] = proc.wait(timeout=3.0)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            shutdown["exit_code"] = proc.wait(timeout=3.0)
                else:
                    shutdown["exit_code"] = proc.returncode
                if not shutdown["closed_cleanly"]:
                    summary["ok"] = False
                    if shutdown["forced_terminate"]:
                        summary["errors"].append(
                            "Tidebar did not exit cleanly via WM_CLOSE on its own HWND; terminated own child"
                        )
            except Exception as exc:
                shutdown["error"] = redact_text(str(exc), [real_user, str(temp_home)])
                summary["ok"] = False
        summary["shutdown"] = shutdown
        if backdrop is not None:
            backdrop.destroy()
        shutil.rmtree(temp_home, ignore_errors=True)

    # Atomic-ish summary write (write temp then replace).
    summary_path = out_dir / "summary.json"
    tmp_path = out_dir / "summary.json.tmp"
    tmp_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, summary_path)
    summary["summary_path"] = str(summary_path)
    return summary


# ---------------------------------------------------------------------------
# Offline self-tests (no windows, no screen grabs, no exe launch)
# ---------------------------------------------------------------------------


def run_self_tests() -> list[str]:
    from PIL import Image as PILImage

    checks: list[tuple[str, Callable[[], None]]] = []

    def check(cond: bool, msg: str = "") -> None:
        if not cond:
            raise AssertionError(msg)

    def t_lparam() -> None:
        check(pack_lparam(100, 200) == (200 << 16) | 100)
        check(pack_lparam(70000, -1) == ((0xFFFF) << 16) | (70000 - 65536))
        check(pack_lparam(0, 0) == 0)

    def t_runs() -> None:
        check(runs_from_flags([]) == [])
        check(runs_from_flags([False, False]) == [])
        check(runs_from_flags([True, True, False, True], start=10) == [(10, 12), (13, 14)])
        check(runs_from_flags([True, False, True]) == [(0, 1), (2, 3)])
        check(merge_close_runs([(0, 10), (14, 20), (40, 50)], 5) == [(0, 20), (40, 50)])

    def t_home_height() -> None:
        check(abs(expected_home_height_dip(904.0) - 590.0) < 1e-6)
        check(abs(expected_home_height_dip(348.0) - 348.0) < 1e-6)
        check(abs(expected_home_height_dip(300.0) - 286.0) < 1e-6)
        check(abs(expected_home_height_dip(200.0) - 200.0) < 1e-6)
        check(expected_home_dip(904.0) == (456.0, 590.0))

    def t_diff() -> None:
        a = PILImage.new("RGB", (20, 20), (0, 0, 0))
        b = a.copy()
        m0 = diff_metrics(a, b)
        check(m0["mean_abs_diff"] == 0.0 and m0["changed_pixels"] == 0)
        for x in range(2, 12):
            for y in range(3, 13):
                b.putpixel((x, y), (200, 0, 0))
        m1 = diff_metrics(a, b)
        check(m1["changed_pixels"] == 100, str(m1))
        check(m1["bbox"] == [2, 3, 12, 13], str(m1["bbox"]))
        expected_mean = (200.0 * 100.0 / 3.0) / 400.0
        check(abs(m1["mean_abs_diff"] - expected_mean) < 0.01, str(m1))

    def t_consec() -> None:
        z = [{"mean_abs_diff": 0.0, "changed_ratio": 0.0} for _ in range(15)]
        check(not summarize_consecutive_diffs(z)["continuous_ok"])
        spike = list(z)
        spike[3] = {"mean_abs_diff": 5.0, "changed_ratio": 0.2}
        check(not summarize_consecutive_diffs(spike)["continuous_ok"])
        good = list(z)
        for i in range(4, 9):
            good[i] = {"mean_abs_diff": 1.2, "changed_ratio": 0.05}
        check(summarize_consecutive_diffs(good)["continuous_ok"])

    def t_rounded_corners() -> None:
        from PIL import ImageDraw

        # Strict +5 gate, region flags and matched background phase.
        check(not rounded_corner_verdict([26.0], [23.0], True, True)["ok"])
        check(not rounded_corner_verdict([10.0], [15.0], True, True)["ok"])
        check(rounded_corner_verdict([10.0], [15.1], True, True)["ok"])
        check(not rounded_corner_verdict([1.0], [30.0], False, True)["ok"])
        check(not rounded_corner_verdict([1.0], [30.0], True, False)["ok"])
        check(not rounded_corner_verdict([1.0], [30.0], True, True, False)["ok"])
        # Both fixed corners must pass individually, never best-corner or mean-only selection.
        check(not rounded_corner_verdict([2.0, 30.0], [12.0, 12.0], True, True)["ok"])
        # One square corner must not pass by averaging with the other rounded corner.
        check(not rounded_corner_verdict([50.0, 1.0], [52.0, 30.0], True, True)["ok"])
        check(not rounded_corner_verdict([1.0, 50.0], [30.0, 52.0], True, True)["ok"])

        def hex_rgb(value: str) -> tuple[int, int, int]:
            h = value.lstrip("#")
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

        light = hex_rgb(STRIPE_LIGHT)
        dark = hex_rgb(STRIPE_DARK)
        glass = (50, 49, 39)

        def in_rr(x: int, y: int, l: int, t: int, r: int, b: int, rad: float, square: bool = False) -> bool:
            if not (l <= x < r and t <= y < b):
                return False
            if square or (l + rad <= x < r - rad) or (t + rad <= y < b - rad):
                return True
            cx = l + rad if x < l + rad else r - rad
            cy = t + rad if y < t + rad else b - rad
            return (x - cx) ** 2 + (y - cy) ** 2 <= rad * rad

        orig_x, orig_y = 300, 900
        W, H = 700, 140
        bg_cache: dict[tuple[int, int], tuple[Image.Image, Image.Image]] = {}
        scenes = 0
        for sw in (6, 9, 12):
            period = 2 * sw
            for k in (1.0, 1.5, 2.0):
                for soff in (0, sw // 3, sw - 1):
                    key = (sw, soff)
                    if key not in bg_cache:
                        bg = PILImage.new("RGB", (W, H))
                        d = ImageDraw.Draw(bg)
                        for i in range(-soff // sw - 2, W // sw + 2):
                            x0 = soff + i * sw
                            col = light if i % 2 == 0 else dark
                            d.rectangle([x0, 0, x0 + sw - 1, H], fill=col)
                        dark_bg = Image.eval(bg, lambda v: int(v * 0.3))
                        bg_cache[key] = (bg, dark_bg)
                    bg, dark_bg = bg_cache[key]
                    rad = 23.0 * k
                    for l_off in range(0, period, max(1, period // 6)):
                        scenes += 1
                        l = 320 + l_off
                        t = 40
                        r = l + int(round(115.33 * k))
                        b = t + int(round(46.0 * k))
                        out_l, out_r, in_l, in_r = top_corner_probe_points(l, r, t, k, period)
                        out_excl = not in_rr(out_l[0], out_l[1], l, t, r, b, rad) and not in_rr(out_r[0], out_r[1], l, t, r, b, rad)
                        in_incl = in_rr(in_l[0], in_l[1], l, t, r, b, rad) and in_rr(in_r[0], in_r[1], l, t, r, b, rad)

                        def pair_diffs(rest_im: Image.Image) -> tuple[list[float], list[float], bool]:
                            outs: list[float] = []
                            ins: list[float] = []
                            bgs: list[bool] = []
                            for (ox, oy), (ix, iy) in ((out_l, in_l), (out_r, in_r)):
                                obox = (orig_x + ox, orig_y + oy, orig_x + ox + 2, orig_y + oy + 2)
                                ibox = (orig_x + ix, orig_y + iy, orig_x + ix + 2, orig_y + iy + 2)
                                obg = crop_from_screen_box(bg, (orig_x, orig_y), obox)
                                ibg = crop_from_screen_box(bg, (orig_x, orig_y), ibox)
                                orst = crop_from_screen_box(rest_im, (orig_x, orig_y), obox)
                                irst = crop_from_screen_box(rest_im, (orig_x, orig_y), ibox)
                                outs.append(diff_metrics(obg, orst)["mean_abs_diff"])
                                ins.append(diff_metrics(ibg, irst)["mean_abs_diff"])
                                bgs.append(obg.tobytes() == ibg.tobytes())
                            return outs, ins, all(bgs)


                        # Rounded glass with bottom drop shadow passes fixed top probes.
                        rest = bg.copy()
                        mask = PILImage.new("L", (W, H), 0)
                        md = ImageDraw.Draw(mask)
                        md.rounded_rectangle([l, t + 6, r, b + 6], radius=rad, fill=255)
                        rest.paste(dark_bg, (0, 0), mask)
                        ImageDraw.Draw(rest).rounded_rectangle([l, t, r, b], radius=rad, fill=glass)
                        outs, ins, bg_ok = pair_diffs(rest)
                        check(bg_ok, "same-period top probes must share background phase")
                        vr = rounded_corner_verdict(outs, ins, out_excl, in_incl, bg_ok)
                        check(vr["ok"], f"rounded top corner failed: {vr} sw={sw} k={k} l_off={l_off}")

                        # Wrong square glass with forced-True region flags fails pixel check alone.
                        sq = bg.copy()
                        ImageDraw.Draw(sq).rectangle([l, t, r, b], fill=glass)
                        souts, sins, sbg_ok = pair_diffs(sq)
                        vs = rounded_corner_verdict(souts, sins, True, True, sbg_ok)
                        check(not vs["ok"], f"square pixels must fail even with region flags true: {vs}")
                        # Square region flags also fail region assertions.
                        sq_out_excl = not in_rr(out_l[0], out_l[1], l, t, r, b, rad, True) and not in_rr(out_r[0], out_r[1], l, t, r, b, rad, True)
                        vs_reg = rounded_corner_verdict(souts, sins, sq_out_excl, True, sbg_ok)
                        check(not vs_reg["ok"] and not sq_out_excl)
        check(scenes >= 150, str(scenes))

    def t_timing() -> None:
        m = motion_timing([0.0, 0.05, 0.12])
        check(m["frames"] == 3)
        check(abs(m["duration_s"] - 0.12) < 1e-4)
        check(abs(m["measured_fps"] - (2.0 / 0.12)) < 0.02, str(m))

    def t_indices() -> None:
        idx = pick_motion_frame_indices(30)
        check(idx[0] == 0 and idx[-1] == 29 and idx == sorted(set(idx)))
        check(pick_motion_frame_indices(1) == [0])

    def t_safety_pure() -> None:
        check(box_contained_in((10, 10, 20, 20), (5, 5, 25, 25)))
        check(box_contained_in((5, 10, 20, 20), (5, 5, 25, 25)))  # boundary-equal allowed (outer is pre-inset)
        check(not box_contained_in((10, 10, 10, 20), (5, 5, 25, 25)))
        r = redact_text("fail C:\\Users\\Alice\\secret.txt USER_A", ["USER_A"])
        check("Alice" not in r and "USER_A" not in r and "<path>" in r, r)
        check(size_within(684.0, 456.0 * 1.5, 5.0))
        check(run_containing_point([(0, 10), (20, 40)], 25) == (20, 40))
        check(run_containing_point([(0, 10), (20, 40)], 12) is None)
        im = PILImage.new("RGB", (30, 20), (10, 20, 30))
        im.putpixel((12, 7), (200, 100, 50))
        c = crop_from_screen_box(im, (100, 200), (105, 203, 125, 218))
        check(c.size == (20, 15) and c.getpixel((7, 4)) == (200, 100, 50))

    checks.extend([
        ("lparam", t_lparam),
        ("runs", t_runs),
        ("home_height", t_home_height),
        ("diff_metrics", t_diff),
        ("consecutive", t_consec),
        ("motion_timing", t_timing),
        ("frame_indices", t_indices),
        ("safety_pure", t_safety_pure),
        ("rounded_corners", t_rounded_corners),
    ])

    failures: list[str] = []
    for name, fn in checks:
        try:
            fn()
            print(f"self-test ok: {name}")
        except Exception as exc:
            failures.append(f"{name}: {exc}")
            print(f"self-test FAILED: {name}: {exc}", file=sys.stderr)
    return failures


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description=(
            "Windows smoke and continuous-motion check of the actual Tidebar Blood "
            "overlay on an isolated striped backdrop (never touches pre-existing instances)."
        )
    )
    p.add_argument("--exe", type=Path, help="path to the Tidebar Blood executable to launch")
    p.add_argument("--out", type=Path, help="output directory for summary.json and selected frames")
    p.add_argument("--timeout", type=float, default=20.0, help="window readiness/stability timeout (s, default 20)")
    p.add_argument("--motion-duration", type=float, default=0.9, help="target continuous capture span in seconds (default 0.9; real measured fps is reported)")
    p.add_argument("--min-motion-frames", type=int, default=24, help="minimum frames before duration stop (default 24)")
    p.add_argument("--max-motion-frames", type=int, default=64, help="hard cap on continuous motion frames (default 64)")
    p.add_argument("--self-test", action="store_true", help="run offline pure/Pillow unit tests only (no windows, no exe launch)")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        failures = run_self_tests()
        return EXIT_OK if not failures else EXIT_FAIL
    if args.exe is None or args.out is None:
        parser.error("--exe and --out are required unless --self-test")
    if args.timeout <= 0 or args.motion_duration <= 0:
        print("error: --timeout and --motion-duration must be > 0", file=sys.stderr)
        return EXIT_USAGE
    if args.min_motion_frames < 12 or args.max_motion_frames < args.min_motion_frames:
        print("error: invalid motion frame bounds", file=sys.stderr)
        return EXIT_USAGE

    try:
        summary = run_smoke(
            args.exe,
            args.out,
            args.timeout,
            args.motion_duration,
            args.min_motion_frames,
            args.max_motion_frames,
        )
    except PreconditionError as exc:
        print(f"precondition/config error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    if summary.get("ok"):
        m = summary["motion"]
        print(
            f"smoke PASS: pid={summary.get('pid')} rest_islands={summary['resting']['interval_count']} "
            f"home_dip={summary['home']['measured_dip_size']} menu_dip={summary['menu']['measured_dip_size']} "
            f"motion_frames={m['timing']['frames']} measured_fps={m['timing']['measured_fps']} "
            f"closed_cleanly={summary['shutdown']['closed_cleanly']} -> {summary['summary_path']}"
        )
        return EXIT_OK
    print(
        f"smoke FAIL: errors={summary.get('errors')} -> {summary.get('summary_path')}",
        file=sys.stderr,
    )
    return EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
