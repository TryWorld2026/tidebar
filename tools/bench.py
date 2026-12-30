"""Compare --try on one desktop. Run one shell at a time, with isolated data."""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from smoke import Win32

WINDOW = {"Tidebar": "Tidebar.Blood.Overlay", "Smooth": "SmoothShell"}
SMOOTH_CONFIG = """[general]
updates = false
welcomed = true
[feeds]
clipboard = false
[home]
notifications = false
[alerts]
in_pill = false
codes = false
shots = false
[ai]
t3 = false
claude = false
codex = false
orca = false
"""


class MemoryCounters(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("faults", ctypes.c_uint32),
                ("peak", ctypes.c_size_t), ("working_set", ctypes.c_size_t),
                ("other", ctypes.c_size_t * 6)]


def sample(proc: subprocess.Popen) -> tuple[float, float, int, int]:
    handle = ctypes.c_void_p(int(proc._handle))
    kernel = ctypes.windll.kernel32
    times = [ctypes.c_uint64() for _ in range(4)]
    handles = ctypes.c_uint32()
    mem = MemoryCounters(size=ctypes.sizeof(MemoryCounters))
    if not kernel.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
        raise ctypes.WinError()
    if not kernel.GetProcessHandleCount(handle, ctypes.byref(handles)):
        raise ctypes.WinError()
    if not ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(mem), mem.size):
        raise ctypes.WinError()
    return time.perf_counter(), (times[2].value + times[3].value) * 1e-7, mem.working_set, handles.value


def wait_ready(win: Win32, name: str, proc: subprocess.Popen, start: float) -> float:
    region = win.CreateRectRgn(0, 0, 0, 0)
    if not region:
        raise ctypes.WinError()
    try:
        while time.perf_counter() - start < 10:
            if proc.poll() is not None:
                raise RuntimeError(f"{name} exited during startup ({proc.returncode})")
            hwnd = win.FindWindowW(WINDOW[name], name)
            if hwnd and win.pid_of(hwnd) == proc.pid and win.IsWindowVisible(hwnd):
                # An empty region is a created window that cannot take clicks yet.
                if win.GetWindowRgn(hwnd, region) > 1 and win.is_pid_responsive(hwnd, proc.pid):
                    return time.perf_counter() - start
            time.sleep(0.002)
        raise TimeoutError(f"{name} never exposed a responsive input region")
    finally:
        win.DeleteObject(region)


def run(win: Win32, name: str, exe: Path) -> dict:
    if any(win.FindWindowW(cls, title) for title, cls in WINDOW.items()):
        raise RuntimeError("Close the existing instance before benchmarking")
    with tempfile.TemporaryDirectory(prefix="tidebar-bench-") as folder:
        env = dict(os.environ, TIDEBAR_HOME=folder, SMOOTH_HOME=folder, SMOOTH_TEST="1", USERNAME="Ada")
        if name == "Smooth":
            Path(folder, "config.toml").write_text(SMOOTH_CONFIG, encoding="utf8")
        start = time.perf_counter()
        proc = subprocess.Popen([str(exe), "--try"], env=env)
        try:
            ready = wait_ready(win, name, proc, start)
            time.sleep(6.25)
            before, cpu, ws, handles = sample(proc)
            time.sleep(10)
            after, last_cpu, last_ws, last_handles = sample(proc)
            hwnd = win.FindWindowW(WINDOW[name], name)
            if not hwnd or not win.is_pid_responsive(hwnd, proc.pid):
                raise RuntimeError(f"{name} lost its input window")
            close = time.perf_counter()
            subprocess.run([str(exe), "--quit"], env=env, check=True, timeout=15)
            if proc.wait(timeout=10) != 0:
                raise RuntimeError(f"{name} exited with {proc.returncode}")
            return {
                "app": name,
                "ready_ms": round(ready * 1000, 1),
                "idle_s": round(after - before, 3),
                "cpu_ms": round((last_cpu - cpu) * 1000, 1),
                "core_pct": round(100 * (last_cpu - cpu) / (after - before), 3),
                "start_ws_mib": round(ws / 2**20, 2),
                "end_ws_mib": round(last_ws / 2**20, 2),
                "handles": [handles, last_handles],
                "quit_ms": round((time.perf_counter() - close) * 1000, 1),
            }
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=Path("dist/Tidebar.exe"))
    parser.add_argument("--smooth", type=Path)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--out", type=Path, default=Path("outputs/bench.json"))
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be positive")
    win = Win32()
    apps = [("Tidebar", args.exe.resolve(strict=True))]
    if args.smooth:
        apps.append(("Smooth", args.smooth.resolve(strict=True)))
    rows = []
    for index in range(args.rounds):
        for name, path in (apps if index % 2 == 0 else reversed(apps)):
            result = run(win, name, path)
            print(result, flush=True)
            rows.append(result)
    metrics = ["ready_ms", "core_pct", "end_ws_mib", "quit_ms"]
    medians = {
        name: {m: statistics.median(row[m] for row in rows if row["app"] == name) for m in metrics}
        for name, _ in apps
    }
    args.out.parent.mkdir(exist_ok=True, parents=True)
    args.out.write_text(json.dumps({"median": medians, "runs": rows}, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
