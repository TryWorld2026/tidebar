"""Cross-worktree GUI mutex + full background-window isolation watchdog.

All worktrees on this machine share one physical desktop. Never run two live
tidebar.exe verify scripts concurrently. Wrap any live command with:

    python E:/CodingXM/Tidebar/.collab/gui_run.py --owner <name> -- python tools/verify-panels.py
    python E:/CodingXM/Tidebar/.collab/gui_run.py --owner <name> -- python tools/run_quiet_gate.py

What it does while the command runs:
- Holds atomic lock dir E:/CodingXM/Tidebar/.collab/GUI_MUTEX (heartbeat, stale reclaim).
- Snapshots all currently-visible normal top-level windows at startup and keeps them
  minimized (browsers/Edge/Orca/editors), plus dynamically minimizes Orca windows,
  large UWP ApplicationFrameWindows and Settings windows even if opened mid-run.
- Never touches Windows shell chrome (taskbar, Progman, WorkerW, TextInputHost,
  Search/Start/ShellExperienceHost) or windows created after startup (test apps).
- Releases stuck modifier keys on acquire and release; restores all snapshot windows
  in `finally`; politely WM_CLOSEs Settings windows spawned by tests.

Default child cwd is the caller's current directory (`--cwd` overrides). Never nest
gui_run.py inside gui_run.py.
"""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import uuid

SHARED = Path(r"E:/CodingXM/Tidebar/.collab")
LOCK = SHARED / "GUI_MUTEX"

u = ctypes.windll.user32
k = ctypes.windll.kernel32
u.SetProcessDPIAware()

SHELL_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW"}
SHELL_EXES = {
    "textinputhost.exe", "shellexperiencehost.exe", "searchhost.exe",
    "startmenuexperiencehost.exe", "shellhost.exe",
}


def _exe_base(hwnd):
    pid = wintypes.DWORD(0)
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    ph = k.OpenProcess(0x1000, False, pid.value)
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
    u.GetClassNameW(h, c, 128)
    r = wintypes.RECT()
    u.GetWindowRect(h, ctypes.byref(r))
    return c.value, (r.right - r.left) * (r.bottom - r.top)


def snapshot_visible():
    snap = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _lp):
        try:
            if not u.IsWindowVisible(h) or u.IsIconic(h):
                return True
            c, area = _win_info(h)
            if c in SHELL_CLASSES or area < 10000:
                return True
            exe = _exe_base(h)
            if exe in SHELL_EXES:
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
            c, area = _win_info(h)
            if c in SHELL_CLASSES:
                return True
            exe = _exe_base(h)
            if exe in SHELL_EXES or exe == "explorer.exe":
                return True
            if (c == "Chrome_WidgetWin_1" and exe == "orca.exe") or (c == "ApplicationFrameWindow" and area > 100000) or exe == "systemsettings.exe":
                found.append(int(h))
        except Exception:
            pass
        return True

    u.EnumWindows(cb, 0)
    return found


def release_modifiers():
    for vk in (0x10, 0xA0, 0xA1, 0x11, 0xA2, 0xA3, 0x12, 0xA4, 0xA5, 0x5B, 0x5C):
        u.keybd_event(vk, 0, 2, 0)


def release_lock(token: str):
    try:
        cur = (LOCK / "token").read_text(encoding="utf-8")
    except Exception:
        return
    if cur != token:
        return
    grave = SHARED / f"GUI_MUTEX.done.{uuid.uuid4().hex[:8]}"
    try:
        os.rename(str(LOCK), str(grave))
        shutil.rmtree(str(grave), ignore_errors=True)
    except Exception:
        pass


def main():
    argv = sys.argv[1:]
    owner = "worker"
    cwd = os.getcwd()
    if "--owner" in argv:
        i = argv.index("--owner")
        owner = argv[i + 1]
        del argv[i:i + 2]
    if "--cwd" in argv:
        i = argv.index("--cwd")
        cwd = argv[i + 1]
        del argv[i:i + 2]
    if argv and argv[0] == "--":
        argv = argv[1:]
    if not argv:
        print("gui_run: missing command after --", flush=True)
        return 2

    SHARED.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    t_start = time.time()
    while True:
        try:
            os.mkdir(str(LOCK))
            (LOCK / "token").write_text(token, encoding="utf-8")
            (LOCK / "owner").write_text(f"{owner} pid={os.getpid()}", encoding="utf-8")
            (LOCK / "heartbeat").touch()
            break
        except FileExistsError:
            hb = LOCK / "heartbeat"
            try:
                age = time.time() - hb.stat().st_mtime
            except Exception:
                age = 999.0
            if age > 180.0:
                stale = SHARED / f"GUI_MUTEX.stale.{uuid.uuid4().hex[:8]}"
                try:
                    os.rename(str(LOCK), str(stale))
                    shutil.rmtree(str(stale), ignore_errors=True)
                    print(f"[GUI-LOCK] reclaimed stale lock (hb age {age:.0f}s)", flush=True)
                    continue
                except Exception:
                    pass
            if time.time() - t_start > 2700:
                print("[GUI-LOCK] timed out waiting 45 min for GUI lock", flush=True)
                return 3
            time.sleep(5.0)

    print(f"[GUI-LOCK] acquired by {owner} after {time.time() - t_start:.0f}s wait", flush=True)
    release_modifiers()
    stop = threading.Event()
    initially_open = snapshot_visible()
    snap_set = set(initially_open)
    stats = {"hb": 0, "min": 0, "late_sys": set()}
    lock = threading.Lock()

    for h in initially_open:
        u.ShowWindow(h, 6)

    def worker():
        n = 0
        while not stop.is_set():
            n += 1
            if n % 33 == 1:
                try:
                    (LOCK / "heartbeat").touch()
                    stats["hb"] += 1
                except Exception:
                    pass
            try:
                with lock:
                    for h in set(snap_set) | set(dynamic_targets()):
                        if u.IsWindow(h) and u.IsWindowVisible(h) and not u.IsIconic(h):
                            u.ShowWindow(h, 6)
                            stats["min"] += 1
                            if h not in snap_set and _exe_base(h) == "systemsettings.exe":
                                stats["late_sys"].add(int(h))
            except Exception:
                pass
            stop.wait(0.15)

    th = threading.Thread(target=worker, daemon=True)
    th.start()
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    rc = 1
    try:
        p = subprocess.run(argv, cwd=cwd, env=env)
        rc = p.returncode
    except Exception as e:
        print(f"[GUI-LOCK] runner exception: {e!r}", flush=True)
        rc = 1
    finally:
        stop.set()
        th.join(timeout=3)
        release_modifiers()
        try:
            for h in list(stats["late_sys"]):
                if u.IsWindow(h):
                    u.PostMessageW(h, 0x0010, 0, 0)
        except Exception:
            pass
        for h in initially_open:
            try:
                if u.IsWindow(h):
                    u.ShowWindow(h, 9)
            except Exception:
                pass
        release_lock(token)
    print(
        f"[GUI-LOCK] released by {owner}, rc={rc}, heartbeats={stats['hb']}, "
        f"minimize_ops={stats['min']}, restored={len(initially_open)}",
        flush=True,
    )
    return rc


if __name__ == "__main__":
    sys.exit(main())
