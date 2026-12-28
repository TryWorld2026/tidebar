#!/usr/bin/env python3
"""Black-box verification for PRD D-03 / X-09: the UIA tray host (win/tray_host.cpp).

Builds two throwaway stand-alone executables (never dist/tidebar.exe, never the Tidebar
single-instance mutex or %APPDATA%/Tidebar):
  * tools/tray_fixture.cpp   - registers a real notification-area icon via Shell_NotifyIconW
                               (tooltip "TidebarTrayProbeFixture") and logs every callback it
                               receives to --log;
  * tools/tray_probe.cpp + win/tray_host.cpp - CLI over tb_tray_* (avail / list / invoke /
                               invoke-right / open-overflow / close-overflow).

Sequence:
  1. Start the fixture, wait for NIM_ADD ok=1.
  2. probe avail  -> avail=1 (Shell_TrayWnd + UI Automation reachable).
  3. probe list   -> count>=1, the fixture tooltip is listed (retry while Explorer registers
                     the new icon), rects are valid physical pixels, boundary probes fail
                     cleanly (-1 / 0), and B5 real icon pixels were extracted from the screen
                     (icons_ok > 0, the fixture overflow cell carries a HICON, visible system
                     buttons carry HICONs, tb_tray_hicon boundary probes are 0/0) plus a pure
                     code check for the panel_tray / bridge / content.cpp real-icon API.
  4. probe invoke <fixture_index> -> result=1, and the fixture log shows a real callback
                     delivered by Explorer: NIN_SELECT (and/or WM_LBUTTONDOWN) with id=7.
  5. open-overflow twice -> result=1 / visible=1 (idempotent); close-overflow twice ->
                     result=1 / visible=0 (idempotent); the overflow window is checked from
                     this process with FindWindowW + IsWindowVisible.
  6. B5 invoke-right <fixture_index> -> result=1, the fixture log shows a real
                     WM_CONTEXTMENU / WM_RBUTTON* callback, the cursor is restored afterwards
                     (the probe moves it to the icon for <1 s during the call) and Esc +
                     close-overflow leave no flyout open. The fixture shows no real menu, so
                     Esc is a best-effort cleanup for owners that do.
  7. Close the fixture via WM_CLOSE (after one Esc); its log must show NIM_DELETE ok=1.

Note: this script briefly moves the user's cursor during step 6 and always restores it; run
it on a quiet desktop (not while another GUI soak / demo is running).

Log: docs/verify/m2/verify-tray.log (created when missing).
Exit code 0 only when every check passed.
"""
import ctypes
import datetime
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(ROOT, "docs", "verify", "m2")
LOG_PATH = os.path.join(LOG_DIR, "verify-tray.log")

FIXTURE_NAME = "TidebarTrayProbeFixture"
FIXTURE_UID = 7
FIXTURE_SECONDS = 40

ICON_RE = re.compile(
    r"^icon (-?\d+) kind=(-?\d+) rect_ok=(\d+) rect=(-?\d+),(-?\d+),(-?\d+),(-?\d+) hicon=(\d+) name=(.*)$")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

LINES = []
RESULTS = []


def log(msg=""):
    LINES.append(msg)
    try:
        print(msg, flush=True)
    except Exception:
        print(msg.encode("ascii", "backslashreplace").decode("ascii"), flush=True)


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    log(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))
    return bool(ok)


# ---- Win32 helpers (state checks from this process) ----
u32 = ctypes.windll.user32
u32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
u32.FindWindowW.restype = wintypes.HWND
u32.IsWindowVisible.argtypes = [wintypes.HWND]
u32.IsWindowVisible.restype = wintypes.BOOL
u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u32.PostMessageW.restype = wintypes.BOOL


class _POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


u32.GetCursorPos.argtypes = [ctypes.POINTER(_POINT)]
u32.GetCursorPos.restype = wintypes.BOOL
u32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_void_p]
u32.keybd_event.restype = None

WM_CLOSE = 0x0010
VK_ESCAPE = 0x1B
KEYEVENTF_KEYUP = 0x0002
OVERFLOW_CLASSES = ("TopLevelWindowForOverflowXamlIsland", "NotifyIconOverflowWindow")


def cursor_pos():
    """Current physical-pixel cursor position as (x, y); (-1, -1) when unavailable."""
    p = _POINT()
    if not u32.GetCursorPos(ctypes.byref(p)):
        return (-1, -1)
    return (int(p.x), int(p.y))


def send_escape():
    """Best-effort Esc key tap to dismiss any context menu / popup; immediate key-up."""
    try:
        u32.keybd_event(VK_ESCAPE, 0, 0, None)
        time.sleep(0.02)
        u32.keybd_event(VK_ESCAPE, 0, KEYEVENTF_KEYUP, None)
    except Exception:
        pass


def overflow_visible_py():
    for cls in OVERFLOW_CLASSES:
        h = u32.FindWindowW(cls, None)
        if h and u32.IsWindowVisible(h):
            return True
    return False


def tray_window_present_py():
    return bool(u32.FindWindowW("Shell_TrayWnd", None))


def find_compiler():
    for name in ("clang++", "g++"):
        p = shutil.which(name)
        if p:
            return p
    return None


def compile_exe(cc, args, out_exe):
    cmd = [cc] + args + ["-o", out_exe]
    log("$ " + " ".join(cmd))
    p = subprocess.run(cmd, capture_output=True, timeout=180)
    out = (p.stdout + p.stderr).decode("utf-8", errors="replace").strip()
    if out:
        for line in out.splitlines()[:20]:
            log("  " + line)
    return p.returncode == 0, out


def run_probe(probe_exe, *args, timeout=30):
    cmd = [probe_exe] + list(args)
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, timeout=timeout)
    wall = int((time.time() - t0) * 1000)
    out = p.stdout.decode("utf-8", errors="replace")
    err = p.stderr.decode("utf-8", errors="replace")
    log(f"$ tray_probe {' '.join(args)}  (exit={p.returncode}, wall={wall}ms)")
    for line in out.splitlines():
        log("  " + line)
    if err.strip():
        log("  stderr: " + err.strip())
    return p.returncode, out


KV_TOKEN_RE = re.compile(r"(?:^|\s)([A-Za-z_][A-Za-z0-9_\-]*)=(\S+)")


def parse_kv(out):
    """key=value tokens from probe output lines (skips `icon ...` records)."""
    kv = {}
    for line in out.splitlines():
        if line.startswith("icon "):
            continue
        for k, v in KV_TOKEN_RE.findall(line):
            kv[k] = v
    return kv


def parse_icons(out):
    icons = []
    for line in out.splitlines():
        m = ICON_RE.match(line)
        if not m:
            continue
        icons.append({
            "i": int(m.group(1)),
            "kind": int(m.group(2)),
            "rect_ok": int(m.group(3)),
            "rect": (int(m.group(4)), int(m.group(5)), int(m.group(6)), int(m.group(7))),
            "hicon": int(m.group(8)),
            "name": m.group(9),
        })
    return icons


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except (FileNotFoundError, PermissionError):
        return ""


def wait_fixture_log(path, pred, timeout):
    deadline = time.time() + timeout
    txt = ""
    while time.time() < deadline:
        txt = read_text(path)
        if pred(txt):
            return txt
        time.sleep(0.05)
    return read_text(path)


def callback_events(txt):
    return [ln for ln in txt.splitlines() if "callback event=" in ln]


def main():
    log("Tidebar tray host verification (PRD D-03 / X-09)")
    log("================================================")
    log("date      : " + datetime.datetime.now().isoformat(timespec="seconds"))
    log("machine   : " + platform.platform())
    log("repo      : " + ROOT)
    log("")

    cc = find_compiler()
    if not cc:
        log("FAIL: no clang++/g++ on PATH")
        return 1
    ver = subprocess.run([cc, "--version"], capture_output=True, timeout=30)
    log("compiler  : " + ver.stdout.decode("utf-8", errors="replace").splitlines()[0])
    log("")

    tmpdir = tempfile.mkdtemp(prefix="tidebar-tray-")
    fixture_exe = os.path.join(tmpdir, "tray_fixture.exe")
    probe_exe = os.path.join(tmpdir, "tray_probe.exe")
    fixture_log = os.path.join(tmpdir, "fixture.log")
    fixture_proc = None
    rc = 1
    try:
        fixture_src = os.path.join(ROOT, "tools", "tray_fixture.cpp")
        probe_src = os.path.join(ROOT, "tools", "tray_probe.cpp")
        host_src = os.path.join(ROOT, "win", "tray_host.cpp")

        log("[build] fixture + probe")
        ok, _ = compile_exe(
            cc, ["-std=c++20", "-O2", "-mwindows", fixture_src,
                 "-lshell32", "-luser32", "-lole32", "-loleaut32", "-luuid"],
            fixture_exe)
        if not check("build tray_fixture.cpp", ok and os.path.exists(fixture_exe)):
            return finish(rc)
        ok, _ = compile_exe(
            cc, ["-std=c++20", "-O2", probe_src, host_src,
                 "-lole32", "-loleaut32", "-luuid", "-luser32", "-lgdi32"],
            probe_exe)
        if not check("build tray_probe.cpp + win/tray_host.cpp", ok and os.path.exists(probe_exe)):
            return finish(rc)
        log("")

        # ---- 1. fixture registers a real tray icon ----
        log("[fixture] start")
        fixture_proc = subprocess.Popen(
            [fixture_exe, "--seconds", str(FIXTURE_SECONDS), "--log", fixture_log,
             "--name", FIXTURE_NAME, "--uid", str(FIXTURE_UID)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        txt = wait_fixture_log(fixture_log, lambda t: "NIM_ADD ok=1" in t and "NIM_SETVERSION version=4 ok=1" in t, 5.0)
        for line in txt.splitlines():
            log("  " + line)
        if not check("fixture NIM_ADD ok=1 + NIM_SETVERSION version=4",
                     "NIM_ADD ok=1" in txt and "NIM_SETVERSION version=4 ok=1" in txt):
            return finish(rc)
        log("")

        # ---- 2. avail ----
        log("[avail]")
        code, out = run_probe(probe_exe, "avail")
        kv = parse_kv(out)
        if not check("tb_tray_avail() == 1 (Shell_TrayWnd + UIA reachable)",
                     code == 0 and kv.get("avail") == "1", out.strip()):
            return finish(rc)
        log("")

        # ---- 3. list (retry while Explorer registers the fresh icon) ----
        log("[list] refresh + enumerate tray and overflow icons")
        icons = []
        fixture_idx = -1
        kv = {}
        for attempt in range(1, 9):
            code, out = run_probe(probe_exe, "list")
            kv = parse_kv(out)
            icons = parse_icons(out)
            fixture_idx = next((ic["i"] for ic in icons if ic["name"] == FIXTURE_NAME), -1)
            if fixture_idx >= 0:
                break
            log(f"  (attempt {attempt}: fixture icon not listed yet; retrying)")
            time.sleep(0.35)
        count = int(kv.get("count", "-1"))
        check("list reports count >= 1", count >= 1, f"count={count}")
        check("fixture icon listed by tooltip name", fixture_idx >= 0, f"index={fixture_idx}")
        check("count_check == count", kv.get("count_check") == str(count), kv.get("count_check", ""))
        if not RESULTS[-1][1] or fixture_idx < 0:
            return finish(rc)
        kinds = {}
        for ic in icons:
            kinds[ic["kind"]] = kinds.get(ic["kind"], 0) + 1
        log(f"  icons: count={count} by_kind(0=overflow,1=system,2=pinned)={kinds} refresh_ms={kv.get('refresh_ms')}")
        check("all icons have valid physical-pixel rects (w>0, h>0)",
              all(ic["rect_ok"] == 1 and ic["rect"][2] > 0 and ic["rect"][3] > 0 for ic in icons))
        check("all icon kinds in {0,1,2}", all(ic["kind"] in (0, 1, 2) for ic in icons))
        fix = icons[fixture_idx]
        check("fixture icon is a third-party kind (0 overflow or 2 pinned)", fix["kind"] in (0, 2),
              f"kind={fix['kind']} rect={fix['rect']}")
        check("boundary probes fail cleanly (kind -1, rect 0, name -1/0)",
              kv.get("invalid_kind") == "-1/-1" and kv.get("invalid_rect") == "0/0/0"
              and kv.get("invalid_name") == "-1/-1",
              f"kind={kv.get('invalid_kind')} rect={kv.get('invalid_rect')} name={kv.get('invalid_name')}")
        # ---- B5: real icon pixels captured from the screen (no injection) ----
        icons_ok = int(kv.get("icons_ok", "-1"))
        sys_ok = int(kv.get("icons_sys_ok", "-1"))
        ov_ok = int(kv.get("icons_overflow_ok", "-1"))
        check("real tray icon HICONs extracted from screen pixels (icons_ok > 0)",
              icons_ok > 0, f"icons_ok={icons_ok} sys_ok={sys_ok} overflow_ok={ov_ok}")
        check("fixture overflow icon carries extracted icon pixels (hicon=1)",
              fix.get("hicon") == 1, f"fixture kind={fix['kind']} hicon={fix.get('hicon')}")
        check("visible taskbar buttons also yield real icon pixels (sys_ok >= 1)",
              sys_ok >= 1, f"sys_ok={sys_ok}")
        check("tb_tray_hicon boundary probes fail cleanly (0 for -1 and count)",
              kv.get("invalid_hicon") == "0/0", kv.get("invalid_hicon", ""))
        api_missing = []
        for rel, needle in (
            ("src/panel_tray.blood", "pub fn draw2("),
            ("src/panel_tray.blood", "pub fn slot_icon_intent("),
            ("src/tray_host_bridge.blood", "fn icon(i: i32, cx: f32, cy: f32, size: f32)"),
            ("src/tray_host_bridge.blood", "fn invoke_right(i: i32) -> i32"),
            ("win/content.cpp", "tb_tray_icon"),
            ("win/tray_host.cpp", "tb_tray_hicon"),
            ("win/tray_host.cpp", "tb_tray_invoke_right"),
        ):
            if needle not in read_text(os.path.join(ROOT, rel)):
                api_missing.append(rel + " :: " + needle)
        check("panel_tray real-icon API surface present (pure code check)",
              len(api_missing) == 0, "; ".join(api_missing))
        log("")

        # ---- 4. invoke the fixture icon -> real callback at the owner window ----
        log("[invoke] left-activate the fixture icon through UIA")
        before_events = len(callback_events(read_text(fixture_log)))
        code, out = run_probe(probe_exe, "invoke", str(fixture_idx))
        kv = parse_kv(out)
        check("tb_tray_invoke(fixture) -> result=1", code == 0 and kv.get("result") == "1", out.strip())
        txt = wait_fixture_log(
            fixture_log,
            lambda t: len(callback_events(t)) > before_events
            and any(("NIN_SELECT" in ln or "WM_LBUTTONDOWN" in ln) for ln in callback_events(t)[before_events:]),
            4.0)
        events = callback_events(txt)
        new_events = events[before_events:]
        for line in txt.splitlines():
            if "callback event=" in line or "coords" in line:
                log("  fixture| " + line.strip())
        hit = [ln for ln in new_events if "NIN_SELECT" in ln or "WM_LBUTTONDOWN" in ln]
        check("fixture received a real click callback (NIN_SELECT / WM_LBUTTONDOWN)",
              len(hit) > 0, f"{len(new_events)} new callback line(s)")
        check("callback carries the fixture icon id", any(f" id={FIXTURE_UID} " in (" " + ln + " ") for ln in hit),
              f"id={FIXTURE_UID}")
        time.sleep(0.1)
        check("overflow flyout closed again after invoke", not overflow_visible_py())
        log("")

        # ---- 5. overflow open/close idempotence ----
        log("[overflow] open/close idempotence")
        code, out = run_probe(probe_exe, "open-overflow")
        kv = parse_kv(out)
        vis_py = overflow_visible_py()
        check("open-overflow #1 -> result=1, flyout visible",
              code == 0 and kv.get("result") == "1" and kv.get("visible") == "1" and vis_py,
              f"result={kv.get('result')} probe_visible={kv.get('visible')} py_visible={int(vis_py)}")
        code, out = run_probe(probe_exe, "open-overflow")
        kv = parse_kv(out)
        vis_py = overflow_visible_py()
        check("open-overflow #2 (already open) -> result=1, still visible",
              code == 0 and kv.get("result") == "1" and kv.get("visible") == "1" and vis_py,
              f"result={kv.get('result')} probe_visible={kv.get('visible')} py_visible={int(vis_py)}")
        code, out = run_probe(probe_exe, "close-overflow")
        kv = parse_kv(out)
        vis_py = overflow_visible_py()
        check("close-overflow #1 -> result=1, flyout hidden",
              code == 0 and kv.get("result") == "1" and kv.get("visible") == "0" and not vis_py,
              f"result={kv.get('result')} probe_visible={kv.get('visible')} py_visible={int(vis_py)}")
        code, out = run_probe(probe_exe, "close-overflow")
        kv = parse_kv(out)
        vis_py = overflow_visible_py()
        check("close-overflow #2 (already closed) -> result=1, still hidden",
              code == 0 and kv.get("result") == "1" and kv.get("visible") == "0" and not vis_py,
              f"result={kv.get('result')} probe_visible={kv.get('visible')} py_visible={int(vis_py)}")
        log("")

        # ---- 5b. B5 right-click forwarding -> real WM_CONTEXTMENU at the owner ----
        log("[invoke-right] right-click the fixture icon (cursor moves briefly, then restores)")
        cursor_before = cursor_pos()
        before_events = len(callback_events(read_text(fixture_log)))
        code, out = run_probe(probe_exe, "invoke-right", str(fixture_idx))
        kv = parse_kv(out)
        cursor_after = cursor_pos()
        check("tb_tray_invoke_right(fixture) -> result=1",
              code == 0 and kv.get("result") == "1", out.strip())
        txt = wait_fixture_log(
            fixture_log,
            lambda t: any(("WM_CONTEXTMENU" in ln or "WM_RBUTTON" in ln)
                          for ln in callback_events(t)[before_events:]),
            4.0)
        events = callback_events(txt)
        new_events = events[before_events:]
        for line in txt.splitlines():
            if "callback event=" in line or "coords" in line:
                log("  fixture| " + line.strip())
        ctx = [ln for ln in new_events if "WM_CONTEXTMENU" in ln or "WM_RBUTTON" in ln]
        check("fixture received a real context-menu callback (WM_CONTEXTMENU / WM_RBUTTON*)",
              len(ctx) > 0, f"{len(new_events)} new callback line(s)")
        check("cursor restored after right-click",
              cursor_before[0] >= 0
              and abs(cursor_after[0] - cursor_before[0]) <= 2
              and abs(cursor_after[1] - cursor_before[1]) <= 2,
              f"before={cursor_before} after={cursor_after}")
        # Cleanup: Esc dismisses any popup menu, close-overflow hides the flyout we left open.
        send_escape()
        time.sleep(0.12)
        code, out = run_probe(probe_exe, "close-overflow")
        kv = parse_kv(out)
        time.sleep(0.08)
        vis_py = overflow_visible_py()
        check("overflow flyout hidden after right-click cleanup (Esc + close-overflow)",
              code == 0 and kv.get("result") == "1" and not vis_py,
              f"result={kv.get('result')} visible={int(vis_py)}")
        log("")

        # ---- 6. fixture cleanup ----
        log("[cleanup] close fixture via WM_CLOSE")
        send_escape()  # dismiss any popup before closing the owner window
        time.sleep(0.05)
        hwnd = u32.FindWindowW("TidebarTrayFixtureWnd", None)
        if hwnd:
            u32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        try:
            fixture_proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            fixture_proc.terminate()
        txt = wait_fixture_log(fixture_log, lambda t: "NIM_DELETE ok=1" in t, 3.0)
        for line in txt.splitlines()[-4:]:
            log("  fixture| " + line.strip())
        check("fixture cleaned up (NIM_DELETE ok=1, process exited)",
              "NIM_DELETE ok=1" in txt and fixture_proc.poll() is not None)
        fixture_proc = None

        # Final health: the flyout must not be left open by this run.
        ok_final = True
        try:
            run_probe(probe_exe, "close-overflow")
        except Exception:
            ok_final = False
        log("")
        passed = sum(1 for r in RESULTS if r[1])
        failed = len(RESULTS) - passed
        log(f"summary: {passed} passed, {failed} failed")
        rc = 0 if failed == 0 and ok_final else 1
        return finish(rc)
    except Exception as exc:  # noqa: BLE001 - report any harness failure in the log
        log(f"FAIL exception: {type(exc).__name__}: {exc}")
        return finish(1)
    finally:
        if fixture_proc is not None and fixture_proc.poll() is None:
            try:
                send_escape()  # dismiss any leftover popup menu before closing the fixture
                time.sleep(0.05)
                hwnd = u32.FindWindowW("TidebarTrayFixtureWnd", None)
                if hwnd:
                    u32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
                fixture_proc.wait(timeout=2)
            except Exception:
                fixture_proc.terminate()
        shutil.rmtree(tmpdir, ignore_errors=True)


def finish(rc):
    passed = sum(1 for r in RESULTS if r[1])
    failed = len(RESULTS) - passed
    log("")
    log(f"RESULT: {'PASS' if rc == 0 else 'FAIL'} ({passed}/{len(RESULTS)} checks passed)")
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(LOG_PATH, "w", encoding="utf-8") as f:
            f.write("\n".join(LINES) + "\n")
        print("log: " + LOG_PATH, flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"failed to write log {LOG_PATH}: {exc}", flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
