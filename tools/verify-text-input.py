#!/usr/bin/env python3
"""Verification for PRD C-06 / C-07 / A-10: generic native text-input dialog
(win/text_input.cpp, tb_tin_run).

Builds a throw-away console probe (never dist/tidebar.exe, never starts Tidebar):
  tools/probe_text_input.cpp + win/text_input.cpp, pure Win32 (user32 + gdi32 + ole32).

The probe exercises the real dialog creation + confirm/cancel code path through the
documented automation hook (TIDEBAR_TIN_AUTO / TIDEBAR_TIN_AUTO_EMPTY /
TIDEBAR_TIN_AUTO_CANCEL): in auto mode the window and all controls are created, the EDIT is
filled with SetWindowTextW and read back with GetWindowTextW, then the window is destroyed.
No window is shown, no mouse/keyboard input is synthesised and no desktop state changes.

Checks:
  1. static audit: no native.h / resource loading, exports tb_tin_run, deletes its font;
  2. build succeeds;
  3. Chinese UTF-8 round-trip ("明天下午3点 看牙医") -> rc > 0, bytes exact, NUL-terminated;
  4. ASCII round-trip ("buy milk") -> rc == 8, "buy milk";
  5. TIDEBAR_TIN_AUTO_EMPTY=1 -> confirm with empty EDIT returns 0 and clears out[0];
  6. TIDEBAR_TIN_AUTO_CANCEL=1 -> returns -1 and clears out[0];
  7. small output cap -> UTF-8 scalar-boundary truncation, NUL kept at the cut;
  8. 20 auto-mode loops -> GDI / USER handle delta <= 2.

Exit code 0 only when every check passed. Log is written to $TIDEBAR_VERIFY_LOG or
%TEMP%/tidebar-verify-text-input.log (no repo files are created).
"""
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "win", "text_input.cpp")
PROBE = os.path.join(ROOT, "tools", "probe_text_input.cpp")
LOG_PATH = os.environ.get("TIDEBAR_VERIFY_LOG") or os.path.join(
    tempfile.gettempdir(), "tidebar-verify-text-input.log")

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
        pass


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    log(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))
    return bool(ok)


def find_compiler():
    for name in ("clang++", "g++"):
        p = shutil.which(name)
        if p:
            return ("gnu", p)
    vcvars = os.path.join(
        r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat")
    if os.path.exists(vcvars):
        return ("msvc", vcvars)
    return (None, None)


def build_probe(work_dir):
    kind, tool = find_compiler()
    if kind is None:
        return None, "no clang++/g++ and no MSVC BuildTools vcvars64.bat"
    exe = os.path.join(work_dir, "probe_text_input.exe")
    if kind == "gnu":
        cmd = [
            tool, "-std=c++20", "-O2", "-DNDEBUG", "-DWIN32_LEAN_AND_MEAN",
            "-finput-charset=UTF-8", "-fexec-charset=UTF-8",
            PROBE, SRC, "-luser32", "-lgdi32", "-lole32", "-o", exe,
        ]
        log("build: " + " ".join(cmd))
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=240)
        out = (p.stdout + p.stderr).decode("utf-8", errors="replace").strip()
        if p.returncode != 0:
            return None, out[-1200:]
        return exe, ""
    # MSVC fallback
    bat = os.path.join(work_dir, "build_probe.bat")
    with open(bat, "w", encoding="ascii") as f:
        f.write("@echo off\r\n")
        f.write(f'call "{tool}" >nul 2>&1\r\n')
        f.write(f'cl /nologo /std:c++20 /O2 /EHsc /utf-8 /DWIN32_LEAN_AND_MEAN "{PROBE}" "{SRC}" '
                f'/Fe:"{exe}" /Fo:"{work_dir}\\\\" '
                f'/link user32.lib gdi32.lib ole32.lib comctl32.lib\r\n')
    log("build: cl /std:c++20 /O2 /EHsc /utf-8 tools\\probe_text_input.cpp win\\text_input.cpp "
        "/link user32.lib gdi32.lib ole32.lib comctl32.lib")
    p = subprocess.run(["cmd", "/c", bat], cwd=ROOT, capture_output=True, timeout=300)
    out = (p.stdout + p.stderr).decode("utf-8", errors="replace").strip()
    if p.returncode != 0 or not os.path.exists(exe):
        return None, out[-1200:]
    return exe, ""


def run_probe(exe, mode):
    p = subprocess.run([exe, mode], cwd=ROOT, capture_output=True, timeout=60)
    out = p.stdout.decode("utf-8", errors="replace")
    err = p.stderr.decode("utf-8", errors="replace")
    log(f"$ probe_text_input.exe {mode}  (exit={p.returncode})")
    for line in out.splitlines():
        log("  " + line)
    if err.strip():
        log("  stderr: " + err.strip())
    return p.returncode, out


def parse_checks(out):
    found = {}
    for m in re.finditer(r"^check=(\S+) ok=([01])(.*)$", out, re.M):
        found[m.group(1)] = (m.group(2) == "1", m.group(3).strip())
    return found


def parse_kv(out):
    kv = {}
    for m in re.finditer(r"(?:^|\s)([a-z_][a-z0-9_]*)=(-?\d+)", out):
        kv[m.group(1)] = int(m.group(2))
    return kv


def static_audit():
    src = ""
    if os.path.exists(SRC):
        with open(SRC, "r", encoding="utf-8") as f:
            src = f.read()
    ok = check("win/text_input.cpp exists", len(src) > 0)
    with open(PROBE, "r", encoding="utf-8") as f:
        probe_src = f.read()
    no_native = ('native.h"' not in src and "native.h>" not in src
                 and 'native.h"' not in probe_src)
    ok = check("TU does not include native.h", no_native) and ok
    no_res = not any(tok in src for tok in
                     ("FindResource", "LoadResource", "DialogBox", "LoadIconW", "LoadImageW"))
    ok = check("TU loads no resources/dialogs", no_res) and ok
    ok = check("exports tb_tin_run", "tb_tin_run" in src) and ok
    ok = check("creates and deletes its font (CreateFontW + DeleteObject)",
               "CreateFontW" in src and "DeleteObject" in src) and ok
    ok = check("uses WS_EX_TOOLWINDOW (no taskbar button)", "WS_EX_TOOLWINDOW" in src) and ok
    ok = check("supports TIDEBAR_TIN_AUTO* automation hooks",
               "TIDEBAR_TIN_AUTO" in src and "TIDEBAR_TIN_AUTO_CANCEL" in src
               and "TIDEBAR_TIN_AUTO_EMPTY" in src) and ok
    return ok


def main():
    log("Tidebar native text-input dialog verification (PRD C-06 / C-07 / A-10)")
    log("======================================================================")
    log("repo      : " + ROOT)
    log("platform  : " + platform.platform())
    log("mode      : automation hook only (no window shown, no synthetic input, no Tidebar exe)")
    log("")
    log("[static] win/text_input.cpp + tools/probe_text_input.cpp")
    static_audit()
    log("")

    work_dir = tempfile.mkdtemp(prefix="tidebar-tin-")
    try:
        log("[build] probe_text_input.cpp + win/text_input.cpp")
        exe, err = build_probe(work_dir)
        if not check("probe builds", exe is not None, "" if exe else err[:400]):
            return finish(1)
        log("")

        log("[probe] functional round-trips + cancel/empty/cap")
        rc, out = run_probe(exe, "all")
        found = parse_checks(out)
        expected = ["auto_zh_utf8", "ascii", "empty_confirm_zero", "cancel_minus_one",
                    "cap_ascii", "cap_zh_scalar_boundary"]
        for name in expected:
            ok, detail = found.get(name, (False, "not reported"))
            check("probe check " + name, ok, detail)
        check("probe all exits 0", rc == 0, f"exit={rc}")
        check("probe reports RESULT: PASS", "RESULT: PASS (6/6 checks passed)" in out)
        log("")

        log("[probe] handle leak loop (20 auto-mode runs)")
        rc, out = run_probe(exe, "loop")
        kv = parse_kv(out)
        gdi_delta = kv.get("gdi_delta", 999)
        user_delta = kv.get("user_delta", 999)
        check("loop 20 runs all returned the Chinese text", kv.get("runs") == 20 and kv.get("all_ok") == 1,
              f"runs={kv.get('runs')} all_ok={kv.get('all_ok')}")
        check("GDI handle delta <= 2", gdi_delta <= 2,
              f"before={kv.get('gdi_before')} after={kv.get('gdi_after')} delta={gdi_delta}")
        check("USER handle delta <= 2", user_delta <= 2,
              f"before={kv.get('user_before')} after={kv.get('user_after')} delta={user_delta}")
        check("loop mode exits 0", rc == 0, f"exit={rc}")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    return finish(0 if all(r[1] for r in RESULTS) else 1)


def finish(rc):
    passed = sum(1 for r in RESULTS if r[1])
    failed = len(RESULTS) - passed
    ok = rc == 0 and failed == 0
    log("")
    log(f"RESULT: {'PASS' if ok else 'FAIL'} ({passed}/{len(RESULTS)} checks passed)")
    try:
        with open(LOG_PATH, "w", encoding="utf-8") as f:
            f.write("\n".join(LINES) + "\n")
        log("log: " + LOG_PATH)
    except Exception as exc:  # noqa: BLE001
        log(f"failed to write log {LOG_PATH}: {exc}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
