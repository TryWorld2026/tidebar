#!/usr/bin/env python3
"""Black-box CLI / safety-loop suite for PRD A-03 / X-11 (MOCK ONLY: never hides the real taskbar).

Every launched Tidebar runs with TIDEBAR_SURVIV_MOCK=1 and a temp TIDEBAR_SURVIV_DIR, so the
native hide/restore functions only write state files + mock.log and never call ShowWindow on
Shell_TrayWnd.  Checks:
  1. --restore without a running instance exits 0, clears recovery.json / taskbar.txt, logs restore.
  2. --quit without a running instance exits 0 and clears stale markers.
  3. invalid survival CLI (--trial=abc, --restore --quit) exits non-zero without starting UI.
  4. --mode=replace (mock): recovery.json (mode/pid/guard_pid/started_taskbar_hidden) and taskbar.txt
     are written before hide; real Shell_TrayWnd stays visible; WM_CLOSE exits 0 and restores.
  5. guard watchdog: killing only the main pid makes --guard restore + clear markers within ~5 s.
  6. external --restore while another instance runs bypasses the single-instance mutex.
  7. taskkill /F /IM tidebar.exe then --restore clears markers and logs a restore action.
  8. --trial 1 with TIDEBAR_SURVIV_TRIAL_MS expires, exits 0, never hides the taskbar (coexist).
  9. Ctrl+Alt+Shift+R (injected, TIDEBAR_TEST_KEYS=1) restores mock replace mode.
Exit code 0 iff every check passes.
"""
import ctypes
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

u32 = ctypes.windll.user32
k32 = ctypes.windll.kernel32
u32.SetProcessDPIAware()
u32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
u32.FindWindowW.restype = wintypes.HWND
u32.IsWindow.argtypes = [wintypes.HWND]
u32.IsWindow.restype = wintypes.BOOL
u32.IsWindowVisible.argtypes = [wintypes.HWND]
u32.IsWindowVisible.restype = wintypes.BOOL
u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u32.PostMessageW.restype = wintypes.BOOL
u32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
u32.MapVirtualKeyW.restype = wintypes.UINT
u32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
k32.OpenProcess.restype = wintypes.HANDLE
k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
k32.TerminateProcess.restype = wintypes.BOOL
k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
k32.WaitForSingleObject.restype = wintypes.DWORD
k32.CloseHandle.argtypes = [wintypes.HANDLE]

WM_CLOSE = 0x0010
REAL_TRAY = u32.FindWindowW("Shell_TrayWnd", None)

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


def pdir(d):
    return os.path.normpath(str(d))


def markers(d):
    return os.path.isfile(os.path.join(d, "recovery.json")), os.path.isfile(os.path.join(d, "taskbar.txt"))


def log_text(d):
    p = os.path.join(d, "mock.log")
    if not os.path.isfile(p):
        return ""
    return open(p, "r", encoding="utf-8", errors="replace").read()


def wait_until(fn, timeout=6.0, step=0.05):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if fn():
                return True
        except Exception:
            pass
        time.sleep(step)
    return False


def env_for(d, extra=None):
    e = dict(os.environ)
    e["TIDEBAR_SURVIV_MOCK"] = "1"
    e["TIDEBAR_SURVIV_DIR"] = pdir(d)
    e["TIDEBAR_NO_IMPORT"] = "1"
    if extra:
        e.update(extra)
    return e


def run_cli(args, d, extra=None, timeout=15):
    p = subprocess.run([EXE] + args, env=env_for(d, extra), cwd=ROOT,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    return p.returncode


def launch(args, d, extra=None):
    return subprocess.Popen([EXE] + args, env=env_for(d, extra), cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def pid_alive(pid):
    if pid <= 0:
        return False
    h = k32.OpenProcess(0x101000, False, pid)  # QUERY_LIMITED_INFORMATION | SYNCHRONIZE
    if not h:
        return False
    # STILL_ACTIVE via WaitForSingleObject(0) == WAIT_TIMEOUT (258)
    alive = k32.WaitForSingleObject(h, 0) == 258
    k32.CloseHandle(h)
    return alive


def find_dock():
    h = u32.FindWindowW("TidebarGlassWnd", "Tidebar")
    return h if h and u32.IsWindow(h) else 0


def close_dock():
    h = find_dock()
    if h:
        u32.PostMessageW(h, WM_CLOSE, 0, 0)
    return h


def wait_exit(p, timeout=5.0):
    try:
        return p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait(timeout=2.0)
        return -999


def force_kill_all():
    subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
    time.sleep(0.25)


def key_down(vk):
    u32.keybd_event(vk, u32.MapVirtualKeyW(vk, 0) & 0xFF, 0, 0)


def key_up(vk):
    u32.keybd_event(vk, u32.MapVirtualKeyW(vk, 0) & 0xFF, 2, 0)


def main():
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    force_kill_all()
    tmp = tempfile.mkdtemp(prefix="tidebar-surv-")
    real_vis_before = bool(REAL_TRAY and u32.IsWindowVisible(REAL_TRAY))
    procs = []
    try:
        # ---- 1. --restore without a running instance ----
        d1 = os.path.join(tmp, "restore_idle")
        os.makedirs(d1, exist_ok=True)
        open(os.path.join(d1, "recovery.json"), "w", encoding="utf-8").write(
            '{"mode":1,"pid":99999,"guard_pid":0,"ts":1,"started_taskbar_hidden":true}')
        open(os.path.join(d1, "taskbar.txt"), "w", encoding="utf-8").write("hidden=1\nmode=mock\n")
        rc = run_cli(["--restore"], d1)
        r1, t1 = markers(d1)
        check("--restore without instance exits 0 and clears recovery/taskbar markers",
              rc == 0 and not r1 and not t1, f"rc={rc} recovery={r1} taskbar={t1}")
        check("--restore logs a mock restore action and starts no UI",
              "restore(mock)" in log_text(d1) and find_dock() == 0, log_text(d1).strip())

        # ---- 2. --quit without a running instance ----
        d2 = os.path.join(tmp, "quit_idle")
        os.makedirs(d2, exist_ok=True)
        open(os.path.join(d2, "recovery.json"), "w", encoding="utf-8").write(
            '{"mode":1,"pid":99999,"guard_pid":0,"ts":1,"started_taskbar_hidden":true}')
        os.makedirs(d2, exist_ok=True)
        open(os.path.join(d2, "taskbar.txt"), "w", encoding="utf-8").write("hidden=1\nmode=mock\n")
        rc = run_cli(["--quit"], d2)
        r2, t2 = markers(d2)
        check("--quit without instance exits 0 and clears stale markers",
              rc == 0 and not r2 and not t2, f"rc={rc} recovery={r2} taskbar={t2}")

        # ---- 3. invalid survival CLI ----
        d3 = os.path.join(tmp, "invalid")
        os.makedirs(d3, exist_ok=True)
        rc_bad = run_cli(["--trial=abc"], d3)
        rc_conf = run_cli(["--restore", "--quit"], d3)
        check("invalid survival CLI exits non-zero without UI",
              rc_bad != 0 and rc_conf != 0 and find_dock() == 0, f"trial=abc:{rc_bad} conflict:{rc_conf}")

        # ---- 4. mock replace mode: state files written, real taskbar untouched, WM_CLOSE restores ----
        d4 = os.path.join(tmp, "replace_normal")
        os.makedirs(d4, exist_ok=True)
        p4 = launch(["--reset", "--mode=replace"], d4)
        procs.append(p4)
        ok4 = wait_until(lambda: all(markers(d4)), 8.0)
        rec = {}
        tbtxt = ""
        if ok4:
            try:
                rec = json.loads(open(os.path.join(d4, "recovery.json"), "r", encoding="utf-8").read())
            except Exception:
                rec = {}
            tbtxt = open(os.path.join(d4, "taskbar.txt"), "r", encoding="utf-8").read()
        check("mock replace writes recovery.json + taskbar.txt before hiding",
              ok4 and rec.get("mode") == 1 and rec.get("pid") == p4.pid and rec.get("guard_pid", 0) > 0
              and rec.get("started_taskbar_hidden") is True,
              f"ok={ok4} rec={rec}")
        check("taskbar.txt snapshot has mock mode, visibility, abm_state, work rect and ts",
              "mode=mock" in tbtxt and "hidden=1" in tbtxt and "tray_visible=" in tbtxt
              and "abm_state=" in tbtxt and "work=" in tbtxt and "ts=" in tbtxt,
              tbtxt.replace("\n", " | "))
        check("mock hide never hid the real Shell_TrayWnd",
              bool(REAL_TRAY) and bool(u32.IsWindowVisible(REAL_TRAY)) == real_vis_before,
              f"visible={bool(REAL_TRAY and u32.IsWindowVisible(REAL_TRAY))}")
        check("mock hide logged hide(mock)", "hide(mock)" in log_text(d4), log_text(d4).strip())
        guard4 = rec.get("guard_pid", 0)
        h = find_dock()
        if h:
            u32.PostMessageW(h, WM_CLOSE, 0, 0)
        rc4 = wait_exit(p4, 6.0)
        gone4 = wait_until(lambda: not any(markers(d4)), 3.0)
        check("WM_CLOSE in replace mode exits 0 and restores + clears markers",
              rc4 == 0 and gone4 and "restore(mock)" in log_text(d4),
              f"rc={rc4} gone={gone4} log={log_text(d4).strip()}")
        guard_gone = wait_until(lambda: not pid_alive(guard4), 4.0)
        check("guard exits after recovery.json is cleared", guard_gone, guard4)

        # ---- 5. guard watchdog restores after main crash ----
        d5 = os.path.join(tmp, "replace_guard")
        os.makedirs(d5, exist_ok=True)
        p5 = launch(["--reset", "--mode=replace"], d5)
        procs.append(p5)
        ok5 = wait_until(lambda: all(markers(d5)), 8.0)
        rec5 = {}
        if ok5:
            try:
                rec5 = json.loads(open(os.path.join(d5, "recovery.json"), "r", encoding="utf-8").read())
            except Exception:
                rec5 = {}
        # Make sure the first heartbeat has been written so the guard is watching freshness.
        wait_until(lambda: os.path.isfile(os.path.join(d5, "heartbeat.txt")), 3.0)
        hmain = k32.OpenProcess(0x0001, False, p5.pid)  # PROCESS_TERMINATE
        killed = bool(hmain and k32.TerminateProcess(hmain, 1))
        if hmain:
            k32.CloseHandle(hmain)
        restored5 = wait_until(lambda: not any(markers(d5)), 7.0)
        time.sleep(0.4)
        log5 = log_text(d5)
        check("guard restores the taskbar after the main process is force-terminated",
              ok5 and killed and restored5 and "restore(guard-mock)" in log5,
              f"ok={ok5} killed={killed} restored={restored5} log={log5.strip()}")
        check("real Shell_TrayWnd still visible after guard restore",
              bool(REAL_TRAY) and bool(u32.IsWindowVisible(REAL_TRAY)) == real_vis_before, "")
        try:
            p5.wait(timeout=2.0)
        except Exception:
            pass

        # ---- 6. external --restore while an instance is running (mutex bypass) ----
        d6 = os.path.join(tmp, "restore_running")
        os.makedirs(d6, exist_ok=True)
        p6 = launch(["--reset", "--mode=replace"], d6)
        procs.append(p6)
        ok6 = wait_until(lambda: all(markers(d6)), 8.0)
        rc6 = run_cli(["--restore"], d6)
        gone6 = wait_until(lambda: not any(markers(d6)), 3.0)
        check("--restore while another instance owns the mutex still restores (exit 0)",
              ok6 and rc6 == 0 and gone6 and "restore(mock)" in log_text(d6),
              f"ok={ok6} rc={rc6} gone={gone6} log={log_text(d6).strip()}")
        check("--restore leaves the running UI instance alive", p6.poll() is None, p6.poll())
        close_dock()
        rc6b = wait_exit(p6, 5.0)
        check("running instance later closes cleanly with exit 0", rc6b == 0, rc6b)

        # ---- 7. taskkill /F double kill, then --restore ----
        d7 = os.path.join(tmp, "restore_after_kill")
        os.makedirs(d7, exist_ok=True)
        p7 = launch(["--reset", "--mode=replace"], d7)
        procs.append(p7)
        ok7 = wait_until(lambda: all(markers(d7)), 8.0)
        force_kill_all()
        try:
            p7.wait(timeout=2.0)
        except Exception:
            pass
        # Simulate a double kill leaving stale markers even if the guard had no time to run.
        open(os.path.join(d7, "recovery.json"), "w", encoding="utf-8").write(
            '{"mode":1,"pid":99999,"guard_pid":0,"ts":1,"started_taskbar_hidden":true}')
        open(os.path.join(d7, "taskbar.txt"), "w", encoding="utf-8").write("hidden=1\nmode=mock\n")
        before = log_text(d7).count("restore(mock)")
        rc7 = run_cli(["--restore"], d7)
        r7, t7 = markers(d7)
        after = log_text(d7).count("restore(mock)")
        check("taskkill /F + --restore clears markers and executes a restore",
              ok7 and rc7 == 0 and not r7 and not t7 and after > before,
              f"ok={ok7} rc={rc7} markers=({r7},{t7}) restores={before}->{after}")

        # ---- 8. --trial runs coexist-only, expires and exits 0 ----
        d8 = os.path.join(tmp, "trial")
        os.makedirs(d8, exist_ok=True)
        t0 = time.time()
        p8 = launch(["--reset", "--trial", "1"], d8, {"TIDEBAR_SURVIV_TRIAL_MS": "1600"})
        procs.append(p8)
        rc8 = wait_exit(p8, 9.0)
        el8 = time.time() - t0
        log8 = log_text(d8)
        r8, t8 = markers(d8)
        check("--trial expires at the test deadline and exits 0",
              rc8 == 0 and el8 >= 1.2 and el8 <= 8.0, f"rc={rc8} elapsed={el8:.2f}s")
        check("--trial stays in coexist mode (never hides the taskbar) and restores on expiry",
              "hide(" not in log8 and "restore(mock)" in log8 and not r8 and not t8,
              f"hide_log={'hide(' in log8} markers=({r8},{t8}) log={log8.strip()}")

        # ---- 9. Ctrl+Alt+Shift+R emergency chord restores mock replace mode ----
        d9 = os.path.join(tmp, "hotkey")
        os.makedirs(d9, exist_ok=True)
        p9 = launch(["--reset", "--mode=replace"], d9, {"TIDEBAR_TEST_KEYS": "1"})
        procs.append(p9)
        ok9 = wait_until(lambda: all(markers(d9)), 8.0)
        time.sleep(0.35)
        key_down(0x11)  # Ctrl
        time.sleep(0.03)
        key_down(0x10)  # Shift
        time.sleep(0.03)
        key_down(0x12)  # Alt
        time.sleep(0.03)
        key_down(0x52)  # R
        time.sleep(0.05)
        key_up(0x52)
        time.sleep(0.03)
        key_up(0x12)
        key_up(0x10)
        key_up(0x11)
        restored9 = wait_until(lambda: not any(markers(d9)), 4.0)
        log9 = log_text(d9)
        check("Ctrl+Alt+Shift+R restores the taskbar and clears recovery markers",
              ok9 and restored9 and "restore(mock)" in log9,
              f"ok={ok9} restored={restored9} log={log9.strip()}")
        check("emergency restore keeps Tidebar running", p9.poll() is None, p9.poll())
        close_dock()
        rc9 = wait_exit(p9, 5.0)
        check("instance closes cleanly after emergency restore", rc9 == 0, rc9)

    except Exception as e:
        import traceback
        traceback.print_exc()
        check("suite_exception", False, repr(e))
    finally:
        close_dock()
        time.sleep(0.3)
        for p in procs:
            if p.poll() is None:
                try:
                    p.kill()
                except Exception:
                    pass
        force_kill_all()
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"SUMMARY {passed}/{len(results)} passed")
    return 0 if passed == len(results) and results else 1


if __name__ == "__main__":
    sys.exit(main())
