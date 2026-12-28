#!/usr/bin/env python3
"""Safety self-test / link probe for PRD B-02 S3b: win/power.cpp + src/power_bridge.blood.

Builds a throw-away stand-alone probe (never dist/tidebar.exe, never starts Tidebar) from
win/power.cpp plus an embedded probe main, then runs TWO safe modes:

  --selftest   links all five `tb_pw_*` exports and calls ONLY read-only functions:
               tb_pw_supported(kind) for 0..5 and 9999, tb_pw_battery_pct() (must be
               -1 or 0..100), plus empty-input short circuits tb_pw_confirm_text(0,0)
               and tb_pw_uninstall_run(0,0) (both must return 0 without any dialog or
               process). Prints `power_link_ok` and exits 0.
  --bad-kind   calls ONLY tb_pw_power(9999): out-of-range kind must return 0 and perform
               no OS action. Prints `bad_kind_ok` and exits 0.

SAFETY: the probe NEVER calls tb_pw_power with 1..5, NEVER calls tb_pw_confirm_text with
non-empty text and NEVER calls tb_pw_uninstall_run with a non-empty command. Nothing here
locks the screen, sleeps, restarts, shuts down, signs out or uninstalls anything.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "win", "power.cpp")
BRIDGE = os.path.join(ROOT, "src", "power_bridge.blood")

EXPECTED_EXPORTS = {
    "tb_pw_supported",
    "tb_pw_battery_pct",
    "tb_pw_confirm_text",
    "tb_pw_power",
    "tb_pw_uninstall_run",
}

# Embedded probe main. `tb_pw_power` is only ever called with the invalid kind 9999.
PROBE_MAIN = r'''
#include <cstdint>
#include <cstdio>
#include <cstring>

extern "C" {
int32_t tb_pw_supported(int32_t kind);
int32_t tb_pw_battery_pct(void);
int32_t tb_pw_confirm_text(uint64_t ptr_addr, uint64_t len);
int32_t tb_pw_power(int32_t kind);
int32_t tb_pw_uninstall_run(uint64_t ptr_addr, uint64_t len);
}

static int fails = 0;

static void check(const char* name, bool ok, long long value) {
    std::printf("%s %s=%lld\n", ok ? "PASS" : "FAIL", name, value);
    if (!ok) fails++;
}

int main(int argc, char** argv) {
    if (argc < 2) {
        std::printf("usage: probe_power --selftest | --bad-kind\n");
        return 2;
    }
    if (std::strcmp(argv[1], "--selftest") == 0) {
        // Read-only only: capability query, battery telemetry, empty-input short circuits.
        check("supported_1", tb_pw_supported(1) == 1, tb_pw_supported(1));
        check("supported_2", tb_pw_supported(2) == 1, tb_pw_supported(2));
        check("supported_3", tb_pw_supported(3) == 1, tb_pw_supported(3));
        check("supported_4", tb_pw_supported(4) == 1, tb_pw_supported(4));
        check("supported_5", tb_pw_supported(5) == 1, tb_pw_supported(5));
        check("supported_0", tb_pw_supported(0) == 0, tb_pw_supported(0));
        check("supported_9999", tb_pw_supported(9999) == 0, tb_pw_supported(9999));
        const int32_t bat = tb_pw_battery_pct();
        check("battery_pct_reasonable", bat >= -1 && bat <= 100, bat);
        // Empty inputs short-circuit before any dialog / CreateProcessW call.
        const int32_t c0 = tb_pw_confirm_text(0, 0);
        check("confirm_empty_zero", c0 == 0, c0);
        const int32_t u0 = tb_pw_uninstall_run(0, 0);
        check("uninstall_empty_zero", u0 == 0, u0);
        if (fails == 0) {
            std::printf("power_link_ok\n");
            return 0;
        }
        std::printf("power_link_failed fails=%d\n", fails);
        return 1;
    }
    if (std::strcmp(argv[1], "--bad-kind") == 0) {
        // ONLY the out-of-range kind: must return 0 without any OS action.
        const int32_t r = tb_pw_power(9999);
        check("power_9999_zero", r == 0, r);
        if (fails == 0) {
            std::printf("bad_kind_ok\n");
            return 0;
        }
        return 1;
    }
    std::printf("unknown mode\n");
    return 2;
}
'''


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


def strip_comments(src):
    src = src.replace("\r\n", "\n")
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return "\n".join(line.split("//", 1)[0] for line in src.splitlines())


def main():
    # ---- static audits (no compilation needed) ----
    src = ""
    if os.path.exists(SRC):
        with open(SRC, "r", encoding="utf-8") as fh:
            src = fh.read()
    check("win/power.cpp exists", len(src) > 0)
    code = strip_comments(src)
    check("win/power.cpp does not include native.h", "native.h" not in code)

    exports = set(re.findall(r"__declspec\(dllexport\)\s+int32_t\s+(tb_pw_\w+)\s*\(", code))
    check("exports are exactly the five tb_pw_* symbols", exports == EXPECTED_EXPORTS,
          ",".join(sorted(exports)))

    # The out-of-range guard must come BEFORE any OS action call in tb_pw_power.
    idx_fn = code.find("tb_pw_power")
    idx_guard = code.find("if (kind < 1 || kind > 5) return 0;")
    idx_lock = code.find("LockWorkStation()")
    check("tb_pw_power rejects out-of-range kinds before any OS call",
          0 <= idx_fn < idx_guard < idx_lock, f"fn={idx_fn} guard={idx_guard} lock={idx_lock}")

    # Bridge extern symbols must match the native exports one-to-one.
    bridge = ""
    if os.path.exists(BRIDGE):
        with open(BRIDGE, "r", encoding="utf-8") as fh:
            bridge = fh.read()
    check("src/power_bridge.blood exists", len(bridge) > 0)
    bcode = strip_comments(bridge)
    symbols = set(re.findall(r'=\s*"(tb_pw_\w+)"', bcode))
    check("bridge symbols match win/power.cpp exports", symbols == exports,
          ",".join(sorted(symbols)))
    check("bridge namespace/type are tidebar.bridge_power / Native",
          "namespace tidebar.bridge_power" in bcode and "extern service Native" in bcode)

    # The probe itself must never pass a valid kind 1..5 to tb_pw_power.
    bad_kinds = [k for k in re.findall(r"tb_pw_power\(\s*(-?\d+)", PROBE_MAIN) if k != "9999"]
    check("probe calls tb_pw_power only with 9999", not bad_kinds, ",".join(bad_kinds))

    cc = find_compiler()
    check("clang++ or g++ available", cc is not None, cc or "")
    if cc is None or not exports:
        failed = [x for x in results if not x[1]]
        print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
        return 1

    out_dir = tempfile.mkdtemp(prefix="tb-power-probe-")
    probe_cpp = os.path.join(out_dir, "probe_power_main.cpp")
    exe = os.path.join(out_dir, "probe_power.exe")
    with open(probe_cpp, "w", encoding="utf-8") as fh:
        fh.write(PROBE_MAIN)

    cmd = [
        cc, "-std=c++20", "-O2", "-DNDEBUG", "-DWIN32_LEAN_AND_MEAN",
        probe_cpp, SRC,
        "-luser32", "-lpowrprof", "-ladvapi32",
        "-o", exe,
    ]
    print("build:", " ".join(cmd))
    b = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=120)
    check("probe builds and links tb_pw_*", b.returncode == 0, (b.stdout + b.stderr).strip()[-1200:])
    if b.returncode != 0:
        shutil.rmtree(out_dir, ignore_errors=True)
        failed = [x for x in results if not x[1]]
        print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
        return 1

    try:
        r1 = subprocess.run([exe, "--selftest"], cwd=ROOT, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=30)
        print(r1.stdout)
        if r1.stderr.strip():
            print("stderr:", r1.stderr.strip())
        check("selftest exits 0", r1.returncode == 0, f"rc={r1.returncode}")
        check("selftest prints power_link_ok", "power_link_ok" in r1.stdout)
        check("selftest has no FAIL lines", "FAIL " not in r1.stdout)

        r2 = subprocess.run([exe, "--bad-kind"], cwd=ROOT, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=30)
        print(r2.stdout)
        if r2.stderr.strip():
            print("stderr:", r2.stderr.strip())
        check("bad-kind probe exits 0", r2.returncode == 0, f"rc={r2.returncode}")
        check("bad-kind probe prints bad_kind_ok", "bad_kind_ok" in r2.stdout)
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)

    failed = [x for x in results if not x[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
