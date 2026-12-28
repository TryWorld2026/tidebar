#!/usr/bin/env python3
"""Read-only verification for PRD B-01/B-02 registry uninstall enumeration.

Builds tools/probe_uninstall.cpp + win/uninstall.cpp into a throwaway executable, runs it
and checks:
  * TB_uninst source contains no execution APIs (ShellExecute/CreateProcess/system/...);
  * the probe reports >= 5 installed applications, no empty names/commands, sorted output,
    no duplicate name+uninstall pairs and a low duplicate-name rate;
  * refresh is read-only and deterministic, accessors respect the (out, cap) ABI.

Nothing is uninstalled and no registry value is written. Exit code 0 iff every check passes.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "win", "uninstall.cpp")
PROBE = os.path.join(ROOT, "tools", "probe_uninstall.cpp")

FORBIDDEN = [
    "ShellExecute",
    "CreateProcess",
    "WinExec",
    "system(",
    "popen(",
    "RegDeleteKey",
    "RegDeleteValue",
    "RegSetValue",
    "RegCreateKey",
]

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


def find_compiler():
    for name in ("clang++", "g++"):
        p = shutil.which(name)
        if p:
            return p
    return None


def main():
    # Static safety audit: the TU must be read-only and never spawn a process.
    with open(SRC, "r", encoding="utf-8") as fh:
        src = fh.read()
    check("win/uninstall.cpp exists", len(src) > 0)
    src = src.replace("\r\n", "\n")
    code = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    code = "\n".join(line.split("//", 1)[0] for line in code.splitlines())
    bad = [w for w in FORBIDDEN if w in code]
    check("source contains no process execution or registry writes", not bad, ",".join(bad))

    cc = find_compiler()
    check("clang++ or g++ available", cc is not None, cc or "")
    if cc is None:
        return 1

    out_dir = tempfile.mkdtemp(prefix="tb-uninst-")
    exe = os.path.join(out_dir, "probe_uninstall.exe")
    cmd = [
        cc,
        "-std=c++20",
        "-O2",
        "-DNDEBUG",
        "-DWIN32_LEAN_AND_MEAN",
        PROBE,
        SRC,
        "-ladvapi32",
        "-o",
        exe,
    ]
    print("build:", " ".join(cmd))
    b = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=180)
    check("probe builds", b.returncode == 0, (b.stdout + b.stderr).strip()[-1200:])
    if b.returncode != 0:
        shutil.rmtree(out_dir, ignore_errors=True)
        return 1

    try:
        r = subprocess.run([exe], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        print(r.stdout)
        if r.stderr.strip():
            print("stderr:", r.stderr.strip())
        check("probe exits 0", r.returncode == 0, f"rc={r.returncode}")
        check("probe reports PASS", "RESULT: PASS" in r.stdout)
        count_m = None
        for line in r.stdout.splitlines():
            if "tb_uninst_refresh (cold) = " in line:
                try:
                    count_m = int(line.split("=")[1].strip().split()[0])
                except Exception:
                    pass
        check("enumerated >= 5 installed apps", count_m is not None and count_m >= 5, f"count={count_m}")
        check("probe printed first 5 entries", "  [4] " in r.stdout)
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)

    failed = [x for x in results if not x[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
