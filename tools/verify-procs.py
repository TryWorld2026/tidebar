#!/usr/bin/env python3
"""Read-only verification for PRD E-01: process Top list host (win/procs.cpp, tb_pt_*).

Builds a throw-away stand-alone console probe (never dist/tidebar.exe, never starts Tidebar):
  tools/probe_procs.cpp + win/procs.cpp (kernel32 K32* exports + shell32/user32 only).

Checks (nothing is modified, no process is killed, Task Manager / Settings is never opened):
  1. static safety audit of win/procs.cpp: read-only enumeration (no TerminateProcess /
     PROCESS_TERMINATE / CreateProcess / WinExec / system), ShellExecuteW appears only in
     the two explicit navigation helpers (taskmgr.exe, ms-settings:storagesense);
  2. static API audit: all tb_pt_* exports exist, procs_bridge.blood declares them, the probe
     never references the two open-navigation exports, panel_sys exposes draw/hit/decode;
  3. prime sample: 5 <= count <= 32, count_check == count, memory (MB) non-increasing,
     pids valid, names non-empty UTF-8;
  4. second sample ~1.1 s later after a short busy loop: CPU-sorted, 0 <= cpu_pct <= 100,
     cpu_pct non-increasing, at least one row used CPU, the probe process itself appears
     with its real exe name when found in the Top 32;
  5. immediate re-sort back to memory (inside the rescan throttle): cached CPU percents are
     preserved while the order changes to memory descending;
  6. boundary probes: invalid indices return -1, null buffer is safe, small buffer NUL-
     terminates and still returns the full name length.

Log: docs/verify/m2/verify-procs.log
Exit code 0 only when every check passed.
"""
import datetime
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(ROOT, "docs", "verify", "m2")
LOG_PATH = os.path.join(LOG_DIR, "verify-procs.log")

SRC = os.path.join(ROOT, "win", "procs.cpp")
PROBE = os.path.join(ROOT, "tools", "probe_procs.cpp")
BRIDGE = os.path.join(ROOT, "src", "procs_bridge.blood")
PANEL = os.path.join(ROOT, "src", "panel_sys.blood")

ROW_RE = re.compile(
    r"^row phase=(\w+) i=(-?\d+) pid=(-?\d+) mem_mb=(-?\d+) cpu_pct=(-?\d+) name=(.*)$")
KV_RE = re.compile(r"(?:^|\s)([A-Za-z_][A-Za-z0-9_\-]*)=(\S+)")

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


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except FileNotFoundError:
        return ""


def strip_cpp_comments(src):
    src = src.replace("\r\n", "\n")
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return "\n".join(line.split("//", 1)[0] for line in src.splitlines())


def find_compiler():
    for name in ("clang++", "g++"):
        p = shutil.which(name)
        if p:
            return p
    return None


def parse_output(out):
    rows = {"prime": [], "cpu": [], "mem2": []}
    kv = {}
    for line in out.splitlines():
        m = ROW_RE.match(line)
        if m:
            phase = m.group(1)
            if phase not in rows:
                rows[phase] = []
            rows[phase].append({
                "i": int(m.group(2)),
                "pid": int(m.group(3)),
                "mem_mb": int(m.group(4)),
                "cpu_pct": int(m.group(5)),
                "name": m.group(6),
            })
            continue
        for k, v in KV_RE.findall(line):
            kv[k] = v
    return rows, kv


def non_increasing(values, tol=0):
    return all(values[i + 1] <= values[i] + tol for i in range(len(values) - 1))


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
    log("Tidebar process Top host verification (PRD E-01, read-only)")
    log("===========================================================")
    log("date      : " + datetime.datetime.now().isoformat(timespec="seconds"))
    log("machine   : " + platform.platform())
    log("repo      : " + ROOT)
    log("")

    # ---- static safety / API audit ----
    src = read_text(SRC)
    probe_src = read_text(PROBE)
    bridge_src = read_text(BRIDGE)
    panel_src = read_text(PANEL)
    code = strip_cpp_comments(src)
    forbidden = [
        "TerminateProcess", "PROCESS_TERMINATE", "NtTerminateProcess", "CreateProcess",
        "WinExec", "system(", "popen(", "ExitProcess", "DebugActiveProcess",
    ]
    bad = [w for w in forbidden if w in code]
    check("win/procs.cpp is read-only (no terminate / spawn APIs)", len(src) > 0 and not bad, ",".join(bad))
    shell_n = code.count("ShellExecuteW")
    shell_ok = ("taskmgr.exe" in code and "ms-settings:storagesense" in code
                and "PROCESS_QUERY_LIMITED_INFORMATION" in code
                and "K32EnumProcesses" in code and "K32GetProcessMemoryInfo" in code)
    check("only navigation ShellExecuteW (taskmgr + storage settings) + K32 enumeration",
          shell_ok and shell_n == 2, f"ShellExecuteW count={shell_n}")
    exports = [
        "tb_pt_refresh", "tb_pt_count", "tb_pt_name", "tb_pt_mem_mb", "tb_pt_cpu_pct",
        "tb_pt_pid", "tb_pt_open_taskmgr", "tb_pt_open_storage",
    ]
    miss_exp = [e for e in exports if e not in src]
    check("win/procs.cpp exports all tb_pt_* symbols", not miss_exp, ",".join(miss_exp))
    miss_bridge = [e for e in exports if e not in bridge_src]
    check("procs_bridge.blood declares all tb_pt_* FFI symbols",
          "namespace tidebar.bridge_procs" in bridge_src and not miss_bridge, ",".join(miss_bridge))
    probe_calls_open = ("tb_pt_open_taskmgr" in probe_src) or ("tb_pt_open_storage" in probe_src)
    check("probe never references the Task Manager / storage open exports", not probe_calls_open)
    panel_ok = ("namespace tidebar.panel_sys" in panel_src and "pub fn draw(" in panel_src
                and "pub fn hit(" in panel_src and "pub fn decode_action(" in panel_src)
    check("panel_sys exposes pure draw/hit/decode_action API", panel_ok)
    log("")

    cc = find_compiler()
    if not check("clang++ or g++ on PATH", cc is not None, cc or ""):
        return finish(1)

    tmpdir = tempfile.mkdtemp(prefix="tidebar-procs-")
    exe = os.path.join(tmpdir, "probe_procs.exe")
    rc = 1
    try:
        cmd = [cc, "-std=c++20", "-O2", "-DNDEBUG", "-DWIN32_LEAN_AND_MEAN", PROBE, SRC,
               "-luser32", "-lshell32", "-o", exe]
        log("[build] " + " ".join(cmd))
        b = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=180)
        bout = (b.stdout + b.stderr).strip()
        if bout:
            for line in bout.splitlines()[:20]:
                log("  " + line)
        if not check("build probe_procs.cpp + win/procs.cpp", b.returncode == 0 and os.path.exists(exe)):
            return finish(rc)
        log("")

        log("[run] prime -> busy ~0.8s -> cpu sample -> mem re-sort (read-only)")
        t0 = datetime.datetime.now()
        r = subprocess.run([exe], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60)
        wall_ms = int((datetime.datetime.now() - t0).total_seconds() * 1000)
        for line in r.stdout.splitlines():
            log("  " + line)
        if r.stderr.strip():
            log("  stderr: " + r.stderr.strip())
        if not check("probe exits 0", r.returncode == 0, f"rc={r.returncode} wall={wall_ms}ms"):
            return finish(rc)
        rows, kv = parse_output(r.stdout)
        prime, cpu, mem2 = rows.get("prime", []), rows.get("cpu", []), rows.get("mem2", [])
        log("")

        # ---- prime: memory-sorted ----
        n0 = int(kv.get("count", "-1"))
        check("prime count in [5, 32] and count_check matches",
              5 <= n0 <= 32 and len(prime) == n0 and kv.get("count_check") == str(n0),
              f"count={n0} rows={len(prime)} check={kv.get('count_check')}")
        mem_vals = [row["mem_mb"] for row in prime]
        check("prime rows are sorted by memory descending (mem_mb non-increasing)",
              len(mem_vals) > 0 and non_increasing(mem_vals, 1),
              f"first={mem_vals[:4]} last={mem_vals[-3:]}")
        pids_ok = all(row["pid"] > 4 for row in prime)
        names_ok = all(len(row["name"]) > 0 and "\ufffd" not in row["name"]
                       and all(ord(ch) >= 0x20 for ch in row["name"]) for row in prime)
        nonneg = all(row["mem_mb"] >= 0 for row in prime)
        check("prime rows: valid pids, non-empty UTF-8 names, mem_mb >= 0",
              len(prime) > 0 and pids_ok and names_ok and nonneg,
              f"pids_ok={pids_ok} names_ok={names_ok} mem_nonneg={nonneg}")
        log("")

        # ---- cpu sample: cpu-sorted, cpu in 0..100, at least one active process ----
        n1 = int(kv.get("count", "-1"))
        cpu_vals = [row["cpu_pct"] for row in cpu]
        nonzero = [row for row in cpu if row["cpu_pct"] > 0]
        check("cpu sample count in [5, 32] and count_check matches",
              5 <= n1 <= 32 and len(cpu) == n1 and kv.get("count_check") == str(n1),
              f"count={n1} rows={len(cpu)} check={kv.get('count_check')}")
        check("cpu rows are sorted by CPU descending (cpu_pct non-increasing)",
              len(cpu_vals) > 0 and non_increasing(cpu_vals, 0),
              f"first={cpu_vals[:5]} last={cpu_vals[-3:]}")
        range_ok = all(0 <= row["cpu_pct"] <= 100 and row["mem_mb"] >= 0 for row in cpu)
        check("cpu_pct within 0..100 and mem_mb >= 0 for every row",
              len(cpu) > 0 and range_ok, f"max_cpu={max(cpu_vals) if cpu_vals else -1}")
        check("cpu delta produced at least one non-zero process over the ~1.1 s window",
              len(nonzero) >= 1, f"nonzero={len(nonzero)} top={[(r['name'], r['cpu_pct']) for r in cpu[:3]]}")
        busy_ms = int(kv.get("busy_ms", "0"))
        wait_ms = int(kv.get("wait_ms", "0"))
        own_found = kv.get("own_found") == "1"
        own_ok = True
        if own_found:
            own_pid = int(kv.get("own_pid", "-1"))
            own_rows = [row for row in cpu if row["pid"] == own_pid]
            own_ok = len(own_rows) == 1 and own_rows[0]["name"].lower() == "probe_procs.exe"
        check("probe process appears with its real exe name when in the CPU Top 32",
              own_ok and busy_ms >= 700 and wait_ms >= 1000,
              f"own_found={own_found} own_cpu={kv.get('own_cpu')} busy_ms={busy_ms} wait_ms={wait_ms}")
        log("")

        # ---- immediate re-sort back to memory inside the throttle: cache preserved ----
        n2 = int(kv.get("count", "-1"))
        mem2_vals = [row["mem_mb"] for row in mem2]
        check("mem2 re-sort count matches cpu sample and memory order is restored",
              5 <= n2 <= 32 and len(mem2) == n2 and kv.get("count_check") == str(n2)
              and len(mem2_vals) > 0 and non_increasing(mem2_vals, 1),
              f"count={n2} first={mem2_vals[:4]}")
        cpu_by_pid = {row["pid"]: row["cpu_pct"] for row in cpu}
        inter = [row for row in mem2 if row["pid"] in cpu_by_pid]
        preserved = all(row["cpu_pct"] == cpu_by_pid[row["pid"]] for row in inter) and len(inter) > 0
        check("CPU percents preserved across the cached memory re-sort (no rescan)",
              preserved, f"overlap={len(inter)} nonzero_mem2={sum(1 for r in mem2 if r['cpu_pct'] > 0)}")
        log("")

        # ---- boundary probes ----
        check("invalid indices return -1 for name/mem/cpu/pid",
              kv.get("invalid_name") == "-1/-1" and kv.get("invalid_mem") == "-1/-1"
              and kv.get("invalid_cpu") == "-1/-1" and kv.get("invalid_pid") == "-1/-1",
              f"name={kv.get('invalid_name')} mem={kv.get('invalid_mem')} "
              f"cpu={kv.get('invalid_cpu')} pid={kv.get('invalid_pid')}")
        check("null buffer is safe and a 4-byte buffer NUL-terminates with full length",
              kv.get("null_name_ok") == "1" and kv.get("trunc_ok") == "1"
              and int(kv.get("trunc_full", "-1")) >= 0,
              f"null={kv.get('null_name_ok')} trunc={kv.get('trunc_ok')} full={kv.get('trunc_full')}")

        passed = sum(1 for x in RESULTS if x[1])
        failed = len(RESULTS) - passed
        rc = 0 if failed == 0 else 1
        return finish(rc)
    except Exception as exc:  # noqa: BLE001
        log(f"FAIL exception: {type(exc).__name__}: {exc}")
        return finish(1)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
