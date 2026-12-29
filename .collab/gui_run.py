"""Cross-worktree GUI mutex + window watchdog for Tidebar live tests.

All worktrees on this machine share one physical desktop. Never run two live
tidebar.exe verify scripts concurrently: they taskkill each other and steal
focus/captures. Wrap any live command with:

    python E:/CodingXM/Tidebar/.collab/gui_run.py --owner <name> -- python tools/run_quiet_gate.py

or for a batch script:

    python E:/CodingXM/Tidebar/.collab/gui_run.py --owner <name> -- python -u <script>

Lock dir: E:/CodingXM/Tidebar/.collab/GUI_MUTEX (atomic mkdir + heartbeat).
Stale locks (heartbeat older than 180s) are reclaimed via atomic rename.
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
ROOT = Path(r"E:/CodingXM/Tidebar")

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


def release_modifiers():
    for vk in (0x10, 0xA0, 0xA1, 0x11, 0xA2, 0xA3, 0x12, 0xA4, 0xA5, 0x5B, 0x5C):
        u.keybd_event(vk, 0, 2, 0)  # KEYEVENTF_KEYUP


def release_lock(token: str):
    # Only rename away if it is still OUR lock (token check prevents deleting a new owner's lock).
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
    initially_open = set(sweep_targets())
    stats = {"hb": 0, "min": 0}

    def worker():
        n = 0
        while not stop.is_set():
            n += 1
            if n % 25 == 1:
                try:
                    (LOCK / "heartbeat").touch()
                    stats["hb"] += 1
                except Exception:
                    pass
            try:
                for h in sweep_targets():
                    u.ShowWindow(h, 6)
                    stats["min"] += 1
            except Exception:
                pass
            stop.wait(0.2)

    for h in initially_open:
        u.ShowWindow(h, 6)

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
        for h in initially_open:
            try:
                if u.IsWindow(h):
                    u.ShowWindow(h, 9)
            except Exception:
                pass
        release_lock(token)
    print(f"[GUI-LOCK] released by {owner}, rc={rc}, heartbeats={stats['hb']}, minimize_ops={stats['min']}", flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
