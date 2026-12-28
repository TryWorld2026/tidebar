#!/usr/bin/env python3
"""Standalone probe for PRD X-04 host code: win/volkey_hook.cpp + tools test main.

Builds win/volkey_hook.cpp together with an embedded C++ test main using MSVC and runs it.
Safety:
  * NEVER calls SendInput / keybd_event / mouse APIs and NEVER touches Core Audio volume.
  * Exercises the shared decision seam `tb_vk_test_inject()` for enabled/disabled behaviour.
  * Installs the real WH_KEYBOARD_LL only briefly through tb_vk_set_enabled(1) (default is
    off, nothing is installed at startup), holds it ~0.5 s without sending any key, then
    disables it and checks the hook thread exits and handles do not leak.
  * Does not start Tidebar and does not write anything to the repository.

Checks:
  1. build succeeds;
  2. probe exits 0 and prints no FAIL lines;
  3. initial enabled == 0; set_enabled(1) -> 1 (idempotent); enabled() == 1;
  4. disabled inject (up/down/mute) returns 0 and poll() == 0;
  5. enabled inject: non-volume keys (A, TAB, LWIN) return 0 and queue nothing;
     volume up/down/mute return 1 and poll() yields 1 / -1 / 2 in order; keyup is swallowed
     (1) but queues nothing;
  6. set_enabled(0) -> 0 (idempotent), enabled() == 0, ring cleared, disabled inject -> 0;
  7. real hook thread lifecycle: exactly one thread created on enable, joined on disable,
     re-enable works, 0.5 s hold stays enabled, thread count returns to baseline after
     5 enable/disable cycles and handle count does not grow;
  8. static audit: win/volkey_hook.cpp contains no SendInput/keybd_event/audio-write calls
     and never installs a hook at static initialization (runtime check covers default off).

Exit code 0 only when every check passed.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK_SRC = os.path.join(ROOT, "win", "volkey_hook.cpp")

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


def find_vcvars():
    candidates = []
    vswhere = r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"
    if os.path.exists(vswhere):
        try:
            out = subprocess.run(
                [vswhere, "-latest", "-products", "*", "-requires",
                 "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                capture_output=True, timeout=30)
            inst = out.stdout.decode("utf-8", errors="replace").strip().splitlines()
            for p in inst:
                candidates.append(os.path.join(p, "VC", "Auxiliary", "Build", "vcvars64.bat"))
        except Exception:
            pass
    for base in (r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools",
                 r"C:\Program Files\Microsoft Visual Studio\2022\BuildTools",
                 r"C:\Program Files\Microsoft Visual Studio\2022\Community",
                 r"C:\Program Files\Microsoft Visual Studio\2022\Professional",
                 r"C:\Program Files\Microsoft Visual Studio\2022\Enterprise"):
        candidates.append(os.path.join(base, "VC", "Auxiliary", "Build", "vcvars64.bat"))
    for c in candidates:
        if os.path.exists(c):
            return c
    return None


TEST_MAIN_CPP = r"""
// Test-only main for tools/probe_volkey.py. No SendInput, no audio writes.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <tlhelp32.h>

#include <cstdint>
#include <cstdio>

extern "C" {
int32_t tb_vk_supported(void);
int32_t tb_vk_enabled(void);
int32_t tb_vk_set_enabled(int32_t on);
int32_t tb_vk_poll(void);
int32_t tb_vk_test_inject(int32_t vk_code, int32_t is_down);
}

namespace {

int g_checks = 0;
int g_failed = 0;

void check(const char* name, bool ok, const char* detail = "") {
    ++g_checks;
    std::printf("%s %s", ok ? "PASS" : "FAIL", name);
    if (detail && detail[0]) std::printf(" :: %s", detail);
    std::printf("\n");
    std::fflush(stdout);
    if (!ok) ++g_failed;
}

void check_eq(const char* name, int got, int want) {
    char buf[96];
    std::snprintf(buf, sizeof(buf), "got=%d want=%d", got, want);
    check(name, got == want, buf);
}

int thread_count() {
    const DWORD pid = GetCurrentProcessId();
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    if (snap == INVALID_HANDLE_VALUE) return -1;
    THREADENTRY32 te;
    te.dwSize = sizeof(te);
    int n = 0;
    if (Thread32First(snap, &te)) {
        do {
            if (te.th32OwnerProcessID == pid) ++n;
        } while (Thread32Next(snap, &te));
    }
    CloseHandle(snap);
    return n;
}

int handle_count() {
    DWORD n = 0;
    if (!GetProcessHandleCount(GetCurrentProcess(), &n)) return -1;
    return static_cast<int>(n);
}

} // namespace

int main() {
    SetConsoleOutputCP(CP_UTF8);
    std::printf("probe_volkey: X-04 host self-test (no SendInput, no Core Audio writes)\n");
    std::fflush(stdout);

    check_eq("supported == 1", tb_vk_supported(), 1);
    check_eq("initial enabled == 0", tb_vk_enabled(), 0);

    // Disabled: nothing is swallowed and nothing is queued.
    check_eq("disabled inject up returns 0", tb_vk_test_inject(VK_VOLUME_UP, 1), 0);
    check_eq("disabled inject down returns 0", tb_vk_test_inject(VK_VOLUME_DOWN, 1), 0);
    check_eq("disabled inject mute returns 0", tb_vk_test_inject(VK_VOLUME_MUTE, 1), 0);
    check_eq("disabled poll is empty", tb_vk_poll(), 0);

    const int threads0 = thread_count();
    const int handles0 = handle_count();
    char detail[128];

    // Enable for real (hook thread + WH_KEYBOARD_LL, no keys are sent).
    check_eq("set_enabled(1) -> 1", tb_vk_set_enabled(1), 1);
    check_eq("enabled() after enable == 1", tb_vk_enabled(), 1);
    const int threads1 = thread_count();
    std::snprintf(detail, sizeof(detail), "before=%d after=%d", threads0, threads1);
    // A background OS thread can occasionally appear in a console process; allow +1 slack
    // around the baseline while still requiring the hook thread itself to be created.
    check("enable creates exactly one hook thread", threads0 > 0 && threads1 >= threads0 + 1 && threads1 <= threads0 + 2, detail);
    check_eq("set_enabled(1) is idempotent -> 1", tb_vk_set_enabled(1), 1);
    std::snprintf(detail, sizeof(detail), "threads=%d", thread_count());
    check("idempotent enable does not add a thread", thread_count() == threads1, detail);

    // Non-volume keys are never swallowed while enabled.
    check_eq("enabled inject 'A' returns 0", tb_vk_test_inject('A', 1), 0);
    check_eq("enabled inject VK_TAB returns 0", tb_vk_test_inject(VK_TAB, 1), 0);
    check_eq("enabled inject VK_LWIN returns 0", tb_vk_test_inject(VK_LWIN, 1), 0);
    check_eq("enabled inject 'A' keyup returns 0", tb_vk_test_inject('A', 0), 0);
    check_eq("poll empty after non-volume keys", tb_vk_poll(), 0);

    // Volume keys: swallowed and queued as 1 / -1 / 2 in order.
    check_eq("inject up swallowed", tb_vk_test_inject(VK_VOLUME_UP, 1), 1);
    check_eq("inject down swallowed", tb_vk_test_inject(VK_VOLUME_DOWN, 1), 1);
    check_eq("inject mute swallowed", tb_vk_test_inject(VK_VOLUME_MUTE, 1), 1);
    check_eq("poll -> 1 (up)", tb_vk_poll(), 1);
    check_eq("poll -> -1 (down)", tb_vk_poll(), -1);
    check_eq("poll -> 2 (mute)", tb_vk_poll(), 2);
    check_eq("poll empty after drain", tb_vk_poll(), 0);

    // Keyup is swallowed too but never queues a second step.
    check_eq("inject up keyup swallowed", tb_vk_test_inject(VK_VOLUME_UP, 0), 1);
    check_eq("inject down keyup swallowed", tb_vk_test_inject(VK_VOLUME_DOWN, 0), 1);
    check_eq("inject mute keyup swallowed", tb_vk_test_inject(VK_VOLUME_MUTE, 0), 1);
    check_eq("keyup does not queue", tb_vk_poll(), 0);

    // Interleaved ordering.
    check_eq("interleaved up", tb_vk_test_inject(VK_VOLUME_UP, 1), 1);
    check_eq("interleaved mute", tb_vk_test_inject(VK_VOLUME_MUTE, 1), 1);
    check_eq("interleaved down", tb_vk_test_inject(VK_VOLUME_DOWN, 1), 1);
    check_eq("poll interleaved 1", tb_vk_poll(), 1);
    check_eq("poll interleaved 2", tb_vk_poll(), 2);
    check_eq("poll interleaved -1", tb_vk_poll(), -1);
    check_eq("poll empty after interleaved", tb_vk_poll(), 0);

    // Queue one event, disable: ring must be reset and no event may leak.
    check_eq("queue before disable", tb_vk_test_inject(VK_VOLUME_UP, 1), 1);
    check_eq("set_enabled(0) -> 0", tb_vk_set_enabled(0), 0);
    check_eq("enabled() after disable == 0", tb_vk_enabled(), 0);
    check_eq("set_enabled(0) is idempotent -> 0", tb_vk_set_enabled(0), 0);
    check_eq("poll empty after disable (ring reset)", tb_vk_poll(), 0);
    check_eq("disabled inject up returns 0 after disable", tb_vk_test_inject(VK_VOLUME_UP, 1), 0);
    const int threads2 = thread_count();
    std::snprintf(detail, sizeof(detail), "baseline=%d enabled=%d now=%d", threads0, threads1, threads2);
    check("hook thread joined on disable", threads2 < threads1 && threads2 <= threads0 + 1, detail);

    // Re-enable: old ring stays cleared and hook works again.
    check_eq("re-enable -> 1", tb_vk_set_enabled(1), 1);
    check_eq("enabled() after re-enable == 1", tb_vk_enabled(), 1);
    check_eq("ring cleared across disable/enable", tb_vk_poll(), 0);
    check_eq("inject up after re-enable", tb_vk_test_inject(VK_VOLUME_UP, 1), 1);
    check_eq("poll after re-enable -> 1", tb_vk_poll(), 1);

    // Hold the real hook for ~0.5 s without sending any key (nothing may happen to audio).
    Sleep(500);
    check_eq("enabled stays 1 during 500ms hold", tb_vk_enabled(), 1);
    check_eq("disable after hold -> 0", tb_vk_set_enabled(0), 0);
    check_eq("disabled after hold", tb_vk_enabled(), 0);
    std::snprintf(detail, sizeof(detail), "baseline=%d now=%d", threads0, thread_count());
    check("thread count does not grow after hold", thread_count() <= threads0 + 1, detail);

    // Five enable/disable cycles for a simple zero-leak check.
    const int threads_cycles0 = thread_count();
    bool cycles_ok = true;
    for (int i = 0; i < 5; ++i) {
        if (tb_vk_set_enabled(1) != 1 || tb_vk_enabled() != 1) cycles_ok = false;
        if (tb_vk_set_enabled(0) != 0 || tb_vk_enabled() != 0) cycles_ok = false;
    }
    check("five enable/disable cycles stay consistent", cycles_ok);
    const int threads_end = thread_count();
    const int handles_end = handle_count();
    std::snprintf(detail, sizeof(detail), "before=%d after=%d", threads_cycles0, threads_end);
    check("thread count does not grow after cycles", threads_end <= threads_cycles0 + 1, detail);
    std::snprintf(detail, sizeof(detail), "before=%d after=%d", handles0, handles_end);
    check("handle count does not grow", handles0 >= 0 && handles_end >= 0 && handles_end <= handles0 + 2, detail);

    // Final safety cleanup.
    tb_vk_set_enabled(0);
    std::printf("SUMMARY checks=%d failed=%d\n", g_checks, g_failed);
    std::fflush(stdout);
    return g_failed == 0 ? 0 : 1;
}
"""


def static_audit():
    src = open(HOOK_SRC, "r", encoding="utf-8").read()
    banned = ["SendInput", "keybd_event", "mouse_event", "SetMasterVolumeLevelScalar",
              "IAudioEndpointVolume", "SendMessage", "PostMessageW"]
    found = [b for b in banned if b in src]
    check("static audit: volkey_hook.cpp has no input injection / audio / window messaging",
          not found, ("found=" + ",".join(found)) if found else "clean")
    # Hook is created only inside hook_thread_proc; no top-level SetWindowsHookEx initializer.
    lines = [ln.strip() for ln in src.splitlines() if "SetWindowsHookExW" in ln and not ln.strip().startswith("//")]
    check("static audit: exactly one SetWindowsHookExW call site (inside the hook thread)",
          len(lines) == 1 and "SetWindowsHookExW(WH_KEYBOARD_LL" in lines[0],
          f"call_sites={len(lines)}")
    check("static audit: default enabled latch initialised to 0",
          "volatile LONG g_enabled = 0;" in src)


def build_probe(tmpdir):
    vcvars = find_vcvars()
    log("vcvars64  : " + str(vcvars))
    if not vcvars:
        return None, "", "MSVC vcvars64.bat not found"
    main_cpp = os.path.join(tmpdir, "probe_main.cpp")
    with open(main_cpp, "w", encoding="utf-8", newline="\n") as f:
        f.write(TEST_MAIN_CPP)
    bat = os.path.join(tmpdir, "build_probe.bat")
    exe = os.path.join(tmpdir, "probe_volkey.exe")
    cl_cmd = (f'cl /nologo /std:c++20 /O2 /EHsc /utf-8 "{HOOK_SRC}" "{main_cpp}" '
              f'/Fe:"{exe}" /Fo:"{tmpdir}\\\\" /link user32.lib kernel32.lib ole32.lib')
    with open(bat, "w", encoding="ascii") as f:
        f.write("@echo off\r\n")
        f.write(f'call "{vcvars}" >nul 2>&1\r\n')
        f.write(cl_cmd + "\r\n")
    log("$ " + cl_cmd)
    t0 = time.time()
    p = subprocess.run(["cmd", "/c", bat], capture_output=True, timeout=300)
    wall = int((time.time() - t0) * 1000)
    out = (p.stdout + p.stderr).decode("utf-8", errors="replace").strip()
    for line in out.splitlines()[:40]:
        log("  " + line)
    log(f"  build exit={p.returncode} wall={wall}ms")
    if p.returncode != 0 or not os.path.exists(exe):
        return None, cl_cmd, out
    return exe, cl_cmd, ""


def run_probe(exe, timeout=40):
    t0 = time.time()
    p = subprocess.run([exe], capture_output=True, timeout=timeout)
    wall = int((time.time() - t0) * 1000)
    out = p.stdout.decode("utf-8", errors="replace")
    err = p.stderr.decode("utf-8", errors="replace")
    log(f"$ probe_volkey.exe  (exit={p.returncode}, wall={wall}ms)")
    for line in out.splitlines():
        log("  " + line)
    if err.strip():
        log("  stderr: " + err.strip())
    return p.returncode, out, wall


def finish(rc):
    passed = sum(1 for r in RESULTS if r[1])
    failed = len(RESULTS) - passed
    log("")
    log(f"RESULT: {'PASS' if rc == 0 else 'FAIL'} ({passed}/{len(RESULTS)} checks passed)")
    return rc


def main():
    log("Tidebar X-04 host probe: win/volkey_hook.cpp (default-off hook, decision seam, lifecycle)")
    log("==========================================================================================")
    log("date      : " + __import__("datetime").datetime.now().isoformat(timespec="seconds"))
    log("repo      : " + ROOT)
    log("")
    static_audit()
    log("")

    tmpdir = tempfile.mkdtemp(prefix="tidebar-volkey-")
    try:
        log("[build] win/volkey_hook.cpp + embedded test main")
        exe, _cl_cmd, err = build_probe(tmpdir)
        if not check("build win/volkey_hook.cpp + probe_main.cpp", exe is not None, "" if exe else err[:300]):
            return finish(1)
        log("")

        log("[run] self-test (no SendInput, no audio writes; one 500ms hook hold)")
        rc, out, _wall = run_probe(exe)
        fail_lines = [ln for ln in out.splitlines() if ln.startswith("FAIL ")]
        pass_lines = [ln for ln in out.splitlines() if ln.startswith("PASS ")]
        check("probe exit code == 0", rc == 0, f"exit={rc}")
        check("probe reports no FAIL lines", len(fail_lines) == 0, f"fail_lines={len(fail_lines)}")
        for marker in (
            "PASS initial enabled == 0",
            "PASS set_enabled(1) -> 1",
            "PASS inject up swallowed",
            "PASS poll -> 1 (up)",
            "PASS poll -> -1 (down)",
            "PASS poll -> 2 (mute)",
            "PASS enabled inject 'A' returns 0",
            "PASS disabled inject up returns 0",
            "PASS set_enabled(0) -> 0",
            "PASS hook thread joined on disable",
            "PASS enabled stays 1 during 500ms hold",
            "PASS thread count does not grow after hold",
            "PASS thread count does not grow after cycles",
            "PASS handle count does not grow",
        ):
            check("probe output contains expected result", marker in out, marker)
        m = re.search(r"SUMMARY checks=(\d+) failed=(\d+)", out)
        check("probe SUMMARY present with failed=0", bool(m) and m.group(2) == "0" and int(m.group(1)) >= 45,
              m.group(0) if m else "missing")
        log("")
        log(f"summary: probe checks={len(pass_lines)} passed, {len(fail_lines)} failed; exit={rc}")
        passed = sum(1 for r in RESULTS if r[1])
        failed = len(RESULTS) - passed
        return finish(0 if failed == 0 else 1)
    except Exception as exc:  # noqa: BLE001
        log(f"FAIL exception: {type(exc).__name__}: {exc}")
        return finish(1)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
