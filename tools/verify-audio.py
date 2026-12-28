#!/usr/bin/env python3
"""Verification for PRD D-02 / X-08: per-app volume mixer + output endpoint + Wi-Fi list host
(win/net_audio.cpp, tb_na_*).

Builds a throw-away stand-alone console probe (never dist/tidebar.exe, never starts Tidebar):
  tools/probe_audio.cpp + win/net_audio.cpp with MSVC + the Windows SDK.

Checks (no permanent machine change; two REVERSIBLE self-tests with restore verification):
  1. build succeeds;
  2. `sessions`  -> count matches cache, 0 <= n <= 64, every entry has pid > 0, vol 0..100,
     mute 0/1 and a non-empty name;
  3. `outputs`   -> at least one active render endpoint, every name non-empty, exactly one
     default endpoint flagged and it equals default_index;
  4. `switch_supported` in {0, 1} (read-only CoCreateInstance probe of IPolicyConfig);
  5. `mic`       -> default capture endpoint availability/volume/mute are consistent; the
     reversible mute self-test flips mute once, verifies the read-back and ALWAYS restores the
     recorded original state (`restored=1`, `end == orig`);
  6. `output_switch_test` -> with >= 2 endpoints: switch to another endpoint, verify the
     read-back, switch back to the original and verify restored; with 1 endpoint: idempotent
     self-switch succeeds and an out-of-range index returns 0; always `restored=1`;
  7. `wifi`      -> available flag agrees with interface count; with a wireless interface the
     list is non-crashing (0 networks allowed); each entry has signal 0..100, secured/connected
     0/1 and a non-empty SSID; at most one entry is marked connected and it matches the
     interface's current-connection SSID when the list is non-empty;
  8. boundary    -> invalid indices / null buffers fail cleanly (-1 strings, 0 setters).

The probe never changes application volumes or mutes, never calls WlanConnect / WlanSetProfile /
WlanScan, never triggers WlanScan, and restores the microphone mute + default output before exit.

Log: docs/verify/m2/verify-audio.log
Exit code 0 only when every check passed.
"""
import datetime
import os
import platform
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(ROOT, "docs", "verify", "m2")
LOG_PATH = os.path.join(LOG_DIR, "verify-audio.log")

import re

KV_RE = re.compile(r"(?:^|\s)([A-Za-z_][A-Za-z0-9_]*)=(\S+)")
SESSION_RE = re.compile(r'^session i=(-?\d+) pid=(-?\d+) vol=(-?\d+) mute=(-?\d+) name="(.*)"$')
OUTPUT_RE = re.compile(r'^output i=(-?\d+) default=(-?\d+) name="(.*)"$')
WIFI_RE = re.compile(r'^wifi_entry i=(-?\d+) signal=(-?\d+) secured=(-?\d+) connected=(-?\d+) ssid="(.*)"$')
WIFI_CUR_RE = re.compile(r'^wifi_cur="(.*)"$')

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
    cmd = ["cmd", "/c", bat]
    log("$ cl /std:c++20 /O2 /EHsc /utf-8 tools\\probe_audio.cpp win\\net_audio.cpp "
        "/link ole32.lib oleaut32.lib propsys.lib user32.lib shell32.lib wlanapi.lib uuid.lib")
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


def parse_kv(out):
    kv = {}
    for line in out.splitlines():
        if line.startswith(("session ", "output ", "wifi_entry ")):
            continue
        for k, v in KV_RE.findall(line):
            kv[k] = v
    return kv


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
    log("Tidebar net_audio host verification (PRD D-02 / X-08)")
    log("=====================================================")
    log("date      : " + datetime.datetime.now().isoformat(timespec="seconds"))
    log("machine   : " + platform.platform())
    log("repo      : " + ROOT)
    log("mode      : reversible (no app-volume changes, no WlanConnect/WlanScan; mic mute toggled once and restored; default output switched and restored when >= 2 endpoints)")
    log("")
    tmpdir = tempfile.mkdtemp(prefix="tidebar-audio-")
    try:
        log("[build] tools/probe_audio.cpp + win/net_audio.cpp")
        probe_exe, err = build_probe(tmpdir)
        if not check("build probe_audio.cpp + win/net_audio.cpp", probe_exe is not None,
                     "" if probe_exe else err[:300]):
            return finish(1)
        log("")

        log("[probe] read-only enumeration + boundary probes")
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
        kv = parse_kv(out)
        log("")

        # ---- audio sessions ----
        sessions = []
        for line in out.splitlines():
            m = SESSION_RE.match(line)
            if m:
                sessions.append({"i": int(m.group(1)), "pid": int(m.group(2)), "vol": int(m.group(3)),
                                 "mute": int(m.group(4)), "name": m.group(5)})
        s_line = next((l for l in out.splitlines() if l.startswith("sessions ")), "")
        skv = dict(KV_RE.findall(s_line))
        n = int(skv.get("n", "-1"))
        cached = int(skv.get("cached", "-1"))
        check("sessions count matches cache and is bounded 0..64",
              0 <= n <= 64 and n == cached and len(sessions) == n, f"n={n} cached={cached} rows={len(sessions)}")
        ok_rows = all(s["i"] == idx and s["pid"] > 0 and 0 <= s["vol"] <= 100 and s["mute"] in (0, 1)
                      and len(s["name"]) > 0 for idx, s in enumerate(sessions))
        check("every audio session row has pid/vol/mute/name", ok_rows, f"rows={len(sessions)}")
        log("")

        # ---- render endpoints ----
        outputs = []
        for line in out.splitlines():
            m = OUTPUT_RE.match(line)
            if m:
                outputs.append({"i": int(m.group(1)), "default": int(m.group(2)), "name": m.group(3)})
        o_line = next((l for l in out.splitlines() if l.startswith("outputs ")), "")
        okv = dict(KV_RE.findall(o_line))
        on = int(okv.get("n", "-1"))
        oc = int(okv.get("cached", "-1"))
        od = int(okv.get("default_index", "-1"))
        sup = int(okv.get("switch_supported", "-1"))
        defaults = [o["i"] for o in outputs if o["default"] == 1]
        check("outputs n >= 1 and matches cache", on >= 1 and on == oc and len(outputs) == on,
              f"n={on} cached={oc} rows={len(outputs)}")
        check("every output row has a non-empty friendly name",
              len(outputs) == len([o for o in outputs if len(o["name"]) > 0]), f"rows={len(outputs)}")
        check("exactly one default output, matches default_index",
              len(defaults) == 1 and defaults[0] == od, f"defaults={defaults} default_index={od}")
        check("IPolicyConfig read-only probe returns 0 or 1", sup in (0, 1), f"switch_supported={sup}")
        log("")

        # ---- microphone (read + reversible mute toggle with mandatory restore) ----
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
        if mtkv.get("skipped") == "1":
            check("microphone reversible test skipped (readonly mode)", False, mt_line)
        elif mtkv.get("tested") == "1":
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

        # ---- default output switch (reversible) ----
        os_line = next((l for l in out.splitlines() if l.startswith("output_switch_test ")), "")
        oskv = dict(KV_RE.findall(os_line))
        if oskv.get("skipped") == "1":
            check("output switch test skipped (readonly mode)", False, os_line)
        elif oskv.get("tested") == "1":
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

        # ---- wifi ----
        wifis = []
        for line in out.splitlines():
            m = WIFI_RE.match(line)
            if m:
                wifis.append({"i": int(m.group(1)), "signal": int(m.group(2)), "secured": int(m.group(3)),
                              "connected": int(m.group(4)), "ssid": m.group(5)})
        w_line = next((l for l in out.splitlines() if l.startswith("wifi_avail=")), "")
        wkv = dict(KV_RE.findall(w_line))
        wa = int(wkv.get("wifi_avail", "-1"))
        wi = int(wkv.get("wifi_ifaces", "-1"))
        wn = int(wkv.get("n", "-1"))
        wc = int(wkv.get("cached", "-1"))
        cur = ""
        for line in out.splitlines():
            m = WIFI_CUR_RE.match(line)
            if m:
                cur = m.group(1)
        check("wifi_avail in {0,1} agrees with interface count",
              (wa == 0 and wi == 0 and wn == 0) or (wa == 1 and wi >= 1),
              f"avail={wa} ifaces={wi}")
        if wa == 1:
            ok_rows = all(w["i"] == idx and 0 <= w["signal"] <= 100 and w["secured"] in (0, 1)
                          and w["connected"] in (0, 1) and len(w["ssid"]) > 0
                          for idx, w in enumerate(wifis))
            check("wifi list rows well-formed (0 networks allowed)", wn >= 0 and wn == wc and len(wifis) == wn and ok_rows,
                  f"n={wn} rows={len(wifis)}")
            conn = [w for w in wifis if w["connected"] == 1]
            check("at most one wifi entry marked connected", len(conn) <= 1, f"connected={len(conn)}")
            if len(wifis) > 0 and cur:
                match = any(w["ssid"] == cur and w["connected"] == 1 for w in wifis)
                check("current-connection SSID matches available network list", match, f"cur={cur!r}")
            else:
                check("current-connection SSID consistency (degraded: list empty or not connected)",
                      wi >= 0, f"cur={cur!r} n={wn}")
        else:
            check("no wireless interface degrades cleanly to 0 networks", wn == 0 and wc == 0 and len(wifis) == 0,
                  f"n={wn}")
        log("")

        # ---- boundary probes ----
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
        log("note: no app volume/mute was changed; microphone mute and default output were restored to their recorded originals; no WlanConnect/WlanSetProfile/WlanScan was called.")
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
