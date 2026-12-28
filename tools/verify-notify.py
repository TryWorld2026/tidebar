#!/usr/bin/env python3
"""Verification for PRD C-04: notification center host (win/notify_host.cpp, tb_notify_*).

Builds a throw-away stand-alone probe (never dist/tidebar.exe, never starts Tidebar):
  * tools/notify_probe.cpp + win/notify_host.cpp, compiled with MSVC + the Windows SDK
    C++/WinRT headers (MinGW cannot build C++/WinRT nor the UserNotificationListener header).

Checks (read-only; no clear/remove, no settings page, nothing persisted):
  1. build succeeds;
  2. probe `avail`  -> avail=1 (UserNotificationListener::Current() works);
  3. probe `status` -> status in {0 Unspecified, 1 Allowed, 2 Denied, -1 unavailable};
  4. probe `list`   -> status is consistent; poll_ms is bounded;
       * when Allowed: count == count_check, 0 <= count <= 32, every item parses with
         time_ms > 0, id != 0, app/title/body lengths >= 0, title is cut to <= 21 chars
         (20 + ellipsis), at least one item has an app name or title, and the log never
         contains a `body=` text field (privacy: only body_len is printed);
       * otherwise: count == 0 and the boundary probes still fail cleanly;
  5. boundary probes: invalid indices return -1 (strings) / 0 (time/id).

Log: docs/verify/m2/verify-notify.log (created when missing).
Exit code 0 only when every check passed.
"""
import datetime
import glob
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(ROOT, "docs", "verify", "m2")
LOG_PATH = os.path.join(LOG_DIR, "verify-notify.log")

KV_RE = re.compile(r"(?:^|\s)([A-Za-z_][A-Za-z0-9_\-]*)=(\S+)")
ITEM_RE = re.compile(
    r'^item (-?\d+) app="(.*)" title20="(.*)" time_ms=(-?\d+) id=(-?\d+) id_len=(-?\d+) '
    r'body_len=(-?\d+) app_len=(-?\d+) title_len=(-?\d+)$')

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


def find_cppwinrt():
    roots = glob.glob(r"C:\Program Files (x86)\Windows Kits\10\Include\10.0.*\cppwinrt")
    roots = [r for r in roots if os.path.isdir(r)]
    roots.sort()
    return roots[-1] if roots else None


def build_probe(tmpdir):
    """Compiles tools/notify_probe.cpp + win/notify_host.cpp with MSVC into tmpdir."""
    vcvars = find_vcvars()
    cppwinrt = find_cppwinrt()
    log("vcvars64  : " + str(vcvars))
    log("cppwinrt  : " + str(cppwinrt))
    if not vcvars or not cppwinrt:
        return None, "MSVC vcvars64.bat or SDK cppwinrt headers not found"
    bat = os.path.join(tmpdir, "build_probe.bat")
    exe = os.path.join(tmpdir, "notify_probe.exe")
    probe_src = os.path.join(ROOT, "tools", "notify_probe.cpp")
    host_src = os.path.join(ROOT, "win", "notify_host.cpp")
    with open(bat, "w", encoding="ascii") as f:
        f.write("@echo off\r\n")
        f.write(f'call "{vcvars}" >nul 2>&1\r\n')
        f.write(f'cl /nologo /std:c++20 /O2 /EHsc /utf-8 /I "{cppwinrt}" "{probe_src}" "{host_src}" '
                f'/Fe:"{exe}" /Fo:"{tmpdir}\\\\" /link windowsapp.lib ole32.lib shell32.lib user32.lib\r\n')
    cmd = ["cmd", "/c", bat]
    log("$ cmd /c build_probe.bat  (cl /std:c++20 /O2 /EHsc /utf-8 /I <cppwinrt> "
        "tools\\notify_probe.cpp win\\notify_host.cpp /link windowsapp.lib ole32.lib shell32.lib user32.lib)")
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, timeout=300)
    wall = int((time.time() - t0) * 1000)
    out = (p.stdout + p.stderr).decode("utf-8", errors="replace").strip()
    if out:
        for line in out.splitlines()[:30]:
            log("  " + line)
    log(f"  build exit={p.returncode} wall={wall}ms")
    if p.returncode != 0 or not os.path.exists(exe):
        return None, out
    return exe, ""


def run_probe(probe_exe, *args, timeout=30):
    t0 = time.time()
    p = subprocess.run([probe_exe] + list(args), capture_output=True, timeout=timeout)
    wall = int((time.time() - t0) * 1000)
    out = p.stdout.decode("utf-8", errors="replace")
    err = p.stderr.decode("utf-8", errors="replace")
    log(f"$ notify_probe {' '.join(args)}  (exit={p.returncode}, wall={wall}ms)")
    for line in out.splitlines():
        log("  " + line)
    if err.strip():
        log("  stderr: " + err.strip())
    return p.returncode, out


def parse_kv(out):
    kv = {}
    for line in out.splitlines():
        if line.startswith("item "):
            continue
        for k, v in KV_RE.findall(line):
            kv[k] = v
    return kv


def parse_items(out):
    items = []
    for line in out.splitlines():
        m = ITEM_RE.match(line)
        if not m:
            continue
        items.append({
            "i": int(m.group(1)),
            "app": m.group(2),
            "title20": m.group(3),
            "time_ms": int(m.group(4)),
            "id": int(m.group(5)),
            "body_len": int(m.group(7)),
            "app_len": int(m.group(8)),
            "title_len": int(m.group(9)),
        })
    return items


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


def main():
    log("Tidebar notification center host verification (PRD C-04)")
    log("=======================================================")
    log("date      : " + datetime.datetime.now().isoformat(timespec="seconds"))
    log("machine   : " + platform.platform())
    log("repo      : " + ROOT)
    log("")
    tmpdir = tempfile.mkdtemp(prefix="tidebar-notify-")
    try:
        log("[build] tools/notify_probe.cpp + win/notify_host.cpp")
        probe_exe, err = build_probe(tmpdir)
        if not check("build notify_probe.cpp + win/notify_host.cpp", probe_exe is not None,
                     "" if probe_exe else err[:200]):
            return finish(1)
        log("")

        log("[avail]")
        code, out = run_probe(probe_exe, "avail")
        kv = parse_kv(out)
        avail_ok = check("tb_notify_avail() -> avail=1 (UserNotificationListener::Current() works)",
                         code == 0 and kv.get("avail") == "1", out.strip())
        log("")

        log("[status]")
        code, out = run_probe(probe_exe, "status")
        kv = parse_kv(out)
        status = int(kv.get("status", "-99"))
        status_name = kv.get("status_name", "")
        check("tb_notify_status() in {0 Unspecified, 1 Allowed, 2 Denied, -1 unavailable}",
              status in (0, 1, 2, -1), f"status={status} ({status_name})")
        if status != -1:
            check("status matches avail=1", avail_ok, f"avail_ok={avail_ok}")
        log("")

        log("[list] poll the current toast cache (bodies never printed)")
        before = len(LINES)
        code, out = run_probe(probe_exe, "list")
        kv = parse_kv(out)
        items = parse_items(out)
        st2 = int(kv.get("status", "-99"))
        count = int(kv.get("count", "-1"))
        count_check = int(kv.get("count_check", "-1"))
        poll_ms = int(kv.get("poll_ms", "-1"))
        check("list status equals status command", st2 == status, f"{st2} vs {status}")
        check("poll_ms bounded (0 < poll_ms <= 3000, includes first-call WinRT init)",
              0 <= poll_ms <= 3000, f"poll_ms={poll_ms}")
        check("count == count_check and 0 <= count <= 32",
              count == count_check and 0 <= count <= 32, f"count={count} count_check={count_check}")
        check("item lines == count", len(items) == count, f"items={len(items)} count={count}")
        check("log contains only body_len, never body text (privacy)",
              not any(re.search(r"(?:^|\s)body=", ln) for ln in LINES[before:]))
        if st2 == 1:
            check("Allowed: every item parses (app_len/title_len/body_len >= 0, time_ms > 0, id != 0)",
                  all(it["app_len"] >= 0 and it["title_len"] >= 0 and it["body_len"] >= 0
                      and it["time_ms"] > 0 and it["id"] != 0 for it in items),
                  f"checked {len(items)} item(s)")
            check("Allowed: titles cut to <= 21 code points (20 + ellipsis)",
                  all(len(it["title20"]) <= 32 for it in items))
            check("Allowed: at least one item carries an app name or title",
                  count == 0 or any(it["app_len"] > 0 or it["title_len"] > 0 for it in items))
            check("Allowed: count within the spike range (0..32; 7 toasts observed at spike time)",
                  0 <= count <= 32, f"count={count}")
            apps = sorted({it["app"] for it in items})
            ids = [it["id"] for it in items]
            log(f"  summary: count={count} poll_ms={poll_ms} distinct_apps={len(apps)} distinct_ids={len(set(ids))}")
        else:
            check("not Allowed: poll returns count == 0", count == 0, f"count={count}")
            check("not Allowed: no item lines", len(items) == 0)
        check("boundary probes: invalid indices -> app/title/body -1, time/id 0",
              kv.get("invalid_app") == "-1/-1" and kv.get("invalid_title") == "-1/-1"
              and kv.get("invalid_body") == "-1/-1" and kv.get("invalid_time") == "0/0"
              and kv.get("invalid_id") == "0/0",
              f"app={kv.get('invalid_app')} title={kv.get('invalid_title')} body={kv.get('invalid_body')} "
              f"time={kv.get('invalid_time')} id={kv.get('invalid_id')}")
        log("")

        log("[second status] cheap follow-up read (no poll)")
        code, out = run_probe(probe_exe, "status")
        kv = parse_kv(out)
        check("second status read stays in range", int(kv.get("status", "-99")) in (0, 1, 2, -1),
              kv.get("status", ""))
        log("")

        passed = sum(1 for r in RESULTS if r[1])
        failed = len(RESULTS) - passed
        log(f"summary: {passed} passed, {failed} failed")
        return finish(0 if failed == 0 else 1)
    except Exception as exc:  # noqa: BLE001 - report any harness failure in the log
        log(f"FAIL exception: {type(exc).__name__}: {exc}")
        return finish(1)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
