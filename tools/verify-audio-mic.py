#!/usr/bin/env python3
"""Verification for S5b (PRD D-02 / X-08): microphone mute + default output switch host
functions added to win/net_audio.cpp (tb_na_mic_*, tb_na_output_set_default).

Builds the throw-away console probe (tools/probe_audio.cpp + win/net_audio.cpp) with MSVC and
runs its REVERSIBLE self-tests, which always restore the recorded original state:
  1. build succeeds;
  2. microphone state: avail in {0,1}; when available vol 0..100 and muted 0/1, otherwise -1;
  3. microphone reversible test: mute is flipped once, the read-back is checked, and the
     original value is restored (`restored=1`, `end == orig`). If the endpoint is busy the
     toggle may degrade but the original state must still read back unchanged;
  4. default output switch: with >= 2 endpoints switch to another endpoint, verify read-back,
     switch back to the original and verify `restored=1` / default index / flag; with a single
     endpoint verify idempotent self-switch, out-of-range -> 0 and `restored=1`;
  5. boundary: out-of-range output_set_default returns 0; null/invalid reads stay safe.

Never calls WlanConnect / WlanSetProfile / WlanScan, never starts Tidebar, never touches the
mouse or keyboard. Log: docs/verify/m2/verify-audio-mic.log
"""
import datetime
import os
import platform
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(ROOT, "docs", "verify", "m2")
LOG_PATH = os.path.join(LOG_DIR, "verify-audio-mic.log")
KV_RE = re.compile(r"(?:^|\s)([A-Za-z_][A-Za-z0-9_]*)=(\S+)")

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


def build_probe(tmpdir):
    vcvars = find_vcvars()
    log("vcvars64  : " + str(vcvars))
    if not vcvars:
        return None, "MSVC vcvars64.bat not found"
    bat = os.path.join(tmpdir, "build_probe.bat")
    exe = os.path.join(tmpdir, "probe_audio.exe")
    probe_src = os.path.join(ROOT, "tools", "probe_audio.cpp")
    host_src = os.path.join(ROOT, "win", "net_audio.cpp")
    with open(bat, "w", encoding="ascii") as f:
        f.write("@echo off\r\n")
        f.write(f'call "{vcvars}" >nul 2>&1\r\n')
        f.write(f'cl /nologo /std:c++20 /O2 /EHsc /utf-8 "{probe_src}" "{host_src}" '
                f'/Fe:"{exe}" /Fo:"{tmpdir}\\\\" '
                f'/link ole32.lib oleaut32.lib propsys.lib user32.lib shell32.lib wlanapi.lib uuid.lib\r\n')
    t0 = time.time()
    p = subprocess.run(["cmd", "/c", bat], capture_output=True, timeout=300)
    wall = int((time.time() - t0) * 1000)
    out = (p.stdout + p.stderr).decode("utf-8", errors="replace").strip()
    if out:
        for line in out.splitlines()[:30]:
            log("  " + line)
    log(f"  build exit={p.returncode} wall={wall}ms")
    if p.returncode != 0 or not os.path.exists(exe):
        return None, out
    return exe, ""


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
    log("Tidebar S5b microphone + default-output switch verification (PRD D-02 / X-08)")
    log("=================================================================================")
    log("date      : " + datetime.datetime.now().isoformat(timespec="seconds"))
    log("machine   : " + platform.platform())
    log("repo      : " + ROOT)
    log("mode      : reversible (mic mute toggled once + restored; default output switched + restored)")
    log("")
    tmpdir = tempfile.mkdtemp(prefix="tidebar-audiomic-")
    try:
        log("[build] tools/probe_audio.cpp + win/net_audio.cpp")
        probe_exe, err = build_probe(tmpdir)
        if not check("build probe_audio.cpp + net_audio.cpp", probe_exe is not None,
                     "" if probe_exe else err[:300]):
            return finish(1)
        log("")

        log("[probe] reversible microphone + output switch tests")
        t0 = time.time()
        p = subprocess.run([probe_exe], capture_output=True, timeout=60)
        wall = int((time.time() - t0) * 1000)
        out = p.stdout.decode("utf-8", errors="replace")
        err = p.stderr.decode("utf-8", errors="replace")
        log(f"$ probe_audio.exe  (exit={p.returncode}, wall={wall}ms)")
        for line in out.splitlines():
            log("  " + line)
        if err.strip():
            log("  stderr: " + err.strip())
        check("probe exits 0", p.returncode == 0, f"exit={p.returncode}")
        log("")

        # ---- microphone ----
        mic_line = next((l for l in out.splitlines() if l.startswith("mic ")), "")
        mikv = dict(KV_RE.findall(mic_line))
        mavail = int(mikv.get("avail", "-1"))
        mvol = int(mikv.get("vol", "-99"))
        mmuted = int(mikv.get("muted", "-99"))
        check("microphone state is consistent (avail in {0,1})",
              (mavail == 1 and 0 <= mvol <= 100 and mmuted in (0, 1))
              or (mavail == 0 and mvol == -1 and mmuted == -1),
              f"avail={mavail} vol={mvol} muted={mmuted}")
        mt_line = next((l for l in out.splitlines() if l.startswith("mic_test ")), "")
        mtkv = dict(KV_RE.findall(mt_line))
        if mtkv.get("tested") == "1":
            orig = int(mtkv.get("orig", "-1"))
            target = int(mtkv.get("target", "-1"))
            t_set = int(mtkv.get("toggle_set", "0"))
            t_read = int(mtkv.get("toggle_read", "-1"))
            end = int(mtkv.get("end", "-1"))
            restored = int(mtkv.get("restored", "0"))
            check("microphone mute test restores the original state", restored == 1 and end == orig,
                  f"orig={orig} end={end} restored={restored}")
            if t_set == 1:
                check("microphone mute toggle takes effect and reads back",
                      t_read == target and t_read != orig, f"target={target} read={t_read}")
            else:
                check("microphone mute toggle degraded (set failed, original left intact)",
                      end == orig, f"toggle_set={t_set} end={end}")
        else:
            check("microphone reversible test degrades cleanly (no capture endpoint)",
                  mavail == 0 and mikv.get("avail") == "0", mt_line)
        log("")

        # ---- default output switch ----
        os_line = next((l for l in out.splitlines() if l.startswith("output_switch_test ")), "")
        oskv = dict(KV_RE.findall(os_line))
        if oskv.get("tested") == "1":
            d0 = int(oskv.get("d0", "-1"))
            d1 = int(oskv.get("d1", "-1"))
            restored = int(oskv.get("restored", "0"))
            check("default output switches to another endpoint and reads back",
                  int(oskv.get("switch_set", "0")) == 1 and int(oskv.get("default_after", "-1")) == d1
                  and int(oskv.get("is_default_d1", "-1")) == 1,
                  f"d0={d0} d1={d1} switch_set={oskv.get('switch_set')} after={oskv.get('default_after')}")
            check("default output is restored to the original endpoint",
                  restored == 1 and int(oskv.get("restore_set", "0")) == 1
                  and int(oskv.get("default_back", "-1")) == d0
                  and int(oskv.get("is_default_d0", "-1")) == 1,
                  f"d0={d0} back={oskv.get('default_back')} restored={restored}")
            check("out-of-range output_set_default returns 0", int(oskv.get("invalid", "-1")) == 0,
                  f"invalid={oskv.get('invalid')}")
        else:
            check("single output endpoint: idempotent self-switch succeeds and stays default",
                  int(oskv.get("self_set", "0")) == 1 and int(oskv.get("self_default", "-1")) == 0,
                  f"self_set={oskv.get('self_set')} self_default={oskv.get('self_default')}")
            check("single output endpoint: out-of-range output_set_default returns 0",
                  int(oskv.get("invalid", "-1")) == 0, f"invalid={oskv.get('invalid')}")
            check("single output endpoint: state unchanged (restored=1)",
                  int(oskv.get("restored", "0")) == 1, os_line)
        log("")

        # ---- boundary ----
        b_line = next((l for l in out.splitlines() if l.startswith("boundary")), "")
        bkv = dict(KV_RE.findall(b_line))
        expect = {
            "name_m1": "-1", "name_9999": "-1", "name_null": "-1",
            "vol_9999": "-1", "mute_9999": "-1", "pid_9999": "-1",
            "set_vol_9999": "0", "set_mute_9999": "0",
            "out_name_9999": "-1", "out_default_9999": "-1", "out_switch_9999": "0",
            "wifi_ssid_9999": "-1", "wifi_signal_9999": "-1",
            "wifi_secured_9999": "-1", "wifi_connected_9999": "-1",
        }
        bad = {k: bkv.get(k) for k, v in expect.items() if bkv.get(k) != v}
        check("invalid index / null buffer probes fail cleanly", len(bad) == 0, bad if bad else "all as expected")
        log("")
        log("note: original microphone mute and default output were restored before the probe exited.")
    finally:
        try:
            for f in os.listdir(tmpdir):
                os.remove(os.path.join(tmpdir, f))
            os.rmdir(tmpdir)
        except Exception:
            pass
    failed = [r for r in RESULTS if not r[1]]
    return finish(0 if not failed else 1)


if __name__ == "__main__":
    sys.exit(main())
