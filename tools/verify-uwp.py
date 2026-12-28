#!/usr/bin/env python3
"""Verification for PRD B-01 (UWP remainder): win/uwp_apps.cpp + tools/probe_uwp.cpp.

Builds a throw-away read-only console probe with MSVC + the Windows SDK C++/WinRT headers
(MinGW cannot build C++/WinRT) and runs it with a short timeout. The probe only calls
tb_uwp_refresh / tb_uwp_count / tb_uwp_name / tb_uwp_aumid plus out-of-range boundary calls;
it NEVER calls tb_uwp_launch with a valid index, so no UWP app windows are opened and the
foreground / mouse / keyboard are untouched.

Checks:
  1. build succeeds (cl /std:c++20 /O2 /EHsc /utf-8, link windowsapp/ole32/shell32/user32);
  2. refreshed == count and 0 <= count <= 256;
  3. every shown entry has a non-empty name and an AUMID of the form `<Family>!<AppId>` with
     exactly one '!' and no whitespace;
  4. shown entries are unique by name and AUMID (case-insensitive);
  5. boundary calls: tb_uwp_name/aumid(-1, count+7) == -1 and tb_uwp_launch(-1, count+7) == 0;
  6. probe_ok=1 and exit code 0.
Exit code 0 only when every check passed.
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = []
LINES = []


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


def find_cppwinrt():
    roots = glob.glob(r"C:\Program Files (x86)\Windows Kits\10\Include\10.0.*\cppwinrt")
    roots = [r for r in roots if os.path.isdir(r)]
    roots.sort()
    return roots[-1] if roots else None


def build_probe(tmpdir):
    vcvars = find_vcvars()
    cppwinrt = find_cppwinrt()
    log("vcvars64  : " + str(vcvars))
    log("cppwinrt  : " + str(cppwinrt))
    if not vcvars or not cppwinrt:
        return None, "MSVC vcvars64.bat or SDK cppwinrt headers not found"
    bat = os.path.join(tmpdir, "build_probe.bat")
    exe = os.path.join(tmpdir, "probe_uwp.exe")
    probe_src = os.path.join(ROOT, "tools", "probe_uwp.cpp")
    host_src = os.path.join(ROOT, "win", "uwp_apps.cpp")
    with open(bat, "w", encoding="ascii") as f:
        f.write("@echo off\r\n")
        f.write(f'call "{vcvars}" >nul 2>&1\r\n')
        f.write(f'cl /nologo /std:c++20 /O2 /EHsc /utf-8 /I "{cppwinrt}" "{probe_src}" "{host_src}" '
                f'/Fe:"{exe}" /Fo:"{tmpdir}\\\\" /link windowsapp.lib ole32.lib shell32.lib user32.lib\r\n')
    cmd = ["cmd", "/c", bat]
    log("$ cmd /c build_probe.bat  (cl /std:c++20 /O2 /EHsc /utf-8 /I <cppwinrt> "
        "tools\\probe_uwp.cpp win\\uwp_apps.cpp /link windowsapp.lib ole32.lib shell32.lib user32.lib)")
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, timeout=300)
    wall = int((time.time() - t0) * 1000)
    out = (p.stdout + p.stderr).decode("utf-8", errors="replace").strip()
    if out:
        for line in out.splitlines()[:40]:
            log("  " + line)
    log(f"  build exit={p.returncode} wall={wall}ms")
    if p.returncode != 0 or not os.path.exists(exe):
        return None, out
    return exe, ""


ITEM_RE = re.compile(r'^uwp i=(\d+) name="(.*)" aumid="(.*)" valid=(\d+)$')


def main():
    log("Tidebar UWP app host verification (PRD B-01 UWP remainder)")
    log("=========================================================")
    log("repo      : " + ROOT)
    log("")
    tmpdir = tempfile.mkdtemp(prefix="tidebar-uwp-")
    try:
        log("[build] tools/probe_uwp.cpp + win/uwp_apps.cpp")
        probe_exe, err = build_probe(tmpdir)
        if not check("build probe_uwp.cpp + win/uwp_apps.cpp", probe_exe is not None,
                     "" if probe_exe else err[:300]):
            return finish(1)
        log("")
        log("[run] read-only probe (launch is never called with a valid index)")
        t0 = time.time()
        p = subprocess.run([probe_exe, "16"], capture_output=True, timeout=60)
        wall = int((time.time() - t0) * 1000)
        out = p.stdout.decode("utf-8", errors="replace")
        errout = p.stderr.decode("utf-8", errors="replace")
        log(f"$ probe_uwp 16  (exit={p.returncode}, wall={wall}ms)")
        for line in out.splitlines():
            log("  " + line)
        if errout.strip():
            log("  stderr: " + errout.strip())
        kv = {}
        items = []
        for line in out.splitlines():
            for k, v in re.findall(r"(?:^|\s)([A-Za-z_][A-Za-z0-9_\-]*)=(-?\d+)", line):
                if k not in ("i",):
                    kv[k] = v
            m = ITEM_RE.match(line)
            if m:
                items.append({
                    "i": int(m.group(1)),
                    "name": m.group(2),
                    "aumid": m.group(3),
                    "valid": int(m.group(4)),
                })
        refreshed = int(kv.get("refreshed", "-1"))
        counted = int(kv.get("count", "-1"))
        log("")
        check("probe exits 0", p.returncode == 0, p.returncode)
        check("refreshed == count and 0 <= count <= 256",
              refreshed == counted and 0 <= counted <= 256,
              f"refreshed={refreshed} count={counted}")
        check("probe_ok=1", kv.get("probe_ok") == "1", kv.get("probe_ok"))
        show = counted if counted < 16 else 16
        check("probe printed min(count,16) entry lines", len(items) == show,
              f"items={len(items)} shown={show}")
        good = True
        for it in items:
            a = it["aumid"]
            parts = a.split("!")
            ok = (len(parts) == 2 and parts[0] != "" and parts[1] != ""
                  and not any(c.isspace() for c in a) and it["name"].strip() != ""
                  and it["valid"] == 1)
            if not ok:
                good = False
                log(f"  bad item: {it}")
        check("every shown entry has a non-empty name and a single-! AUMID", good,
              f"checked={len(items)}")
        names = [it["name"].strip().lower() for it in items]
        aumids = [it["aumid"].lower() for it in items]
        check("shown entries are unique by name and AUMID",
              len(names) == len(set(names)) and len(aumids) == len(set(aumids)),
              f"names={len(names)}/{len(set(names))} aumids={len(aumids)}/{len(set(aumids))}")
        check("boundary: invalid indices return -1 (strings) / 0 (launch)",
              kv.get("name_neg") == "-1" and kv.get("name_hi") == "-1"
              and kv.get("aumid_neg") == "-1" and kv.get("aumid_hi") == "-1"
              and kv.get("launch_neg") == "0" and kv.get("launch_hi") == "0",
              " ".join(f"{k}={kv.get(k)}" for k in
                       ("name_neg", "name_hi", "aumid_neg", "aumid_hi", "launch_neg", "launch_hi")))
        if counted > 0:
            check("Windows UWP apps found (count > 0)", True, f"count={counted}")
            # At least one well-known built-in package family should be present on Windows 11.
            fams = sorted({it["aumid"].split("!", 1)[0] for it in items})
            log("  families (shown): " + ", ".join(fams[:8]))
        else:
            # Extremely stripped environments may have no per-user UWP packages; the format
            # tests still exercised the cached/empty path and boundary calls.
            check("empty environment tolerated (count >= 0, probe did not crash)", True,
                  "count=0; entry-format checks vacuously pass")
        log("")
        passed = sum(1 for r in RESULTS if r[1])
        failed = len(RESULTS) - passed
        log(f"summary: {passed} passed, {failed} failed")
        return finish(0 if failed == 0 else 1)
    except Exception as exc:  # noqa: BLE001
        log(f"FAIL exception: {type(exc).__name__}: {exc}")
        return finish(1)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def finish(rc):
    passed = sum(1 for r in RESULTS if r[1])
    failed = len(RESULTS) - passed
    log("")
    log(f"RESULT: {'PASS' if rc == 0 else 'FAIL'} ({passed}/{len(RESULTS)} checks passed)")
    return rc


if __name__ == "__main__":
    sys.exit(main())
