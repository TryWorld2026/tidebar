#!/usr/bin/env python3
"""Safety self-test / link probe for X-06 S3e: win/launch_ext.cpp + src/launch_ext_bridge.blood.

Builds a throw-away stand-alone probe (never dist/tidebar.exe, never starts Tidebar) from
win/launch_ext.cpp + an embedded probe main, links shell32/ole32/user32, and exercises ONLY
failure-safe branches (never a real existing program, never UAC):

  --selftest  calls tb_launch_open_as / tb_launch_open_new / tb_launch_reveal with
              * a missing path (Z:\\__no_such_dir__\\nope_missing_9999.exe)
              * a second missing path (C:\\__tidebar_no_such__\\x.exe)
              * empty string, whitespace, surrounding quotes around a missing path
              * NULL pointer / zero length
              * an over-long path (> 4096 bytes)
              Every call MUST return 0 quickly (GetFileAttributesW guard fires before any
              shell call -> no dialog, no UAC, no Explorer). Prints `launch_ext_link_ok`.

Static audits (no execution):
  * win/launch_ext.cpp does not include native.h;
  * exactly the three tb_launch_* exports are defined;
  * in EACH export the existing_path()/GetFileAttributesW guard precedes every
    ShellExecute* call (so missing paths can never reach the shell);
  * no MessageBox / UI error dialog APIs are referenced;
  * src/launch_ext_bridge.blood symbols match the native exports one-to-one and use
    namespace tidebar.bridge_launch_ext / extern service Native.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "win", "launch_ext.cpp")
BRIDGE = os.path.join(ROOT, "src", "launch_ext_bridge.blood")

EXPECTED_EXPORTS = {
    "tb_launch_open_as",
    "tb_launch_open_new",
    "tb_launch_reveal",
}

PROBE_MAIN = r'''
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

extern "C" {
int32_t tb_launch_open_as(uint64_t ptr_addr, uint64_t len);
int32_t tb_launch_open_new(uint64_t ptr_addr, uint64_t len);
int32_t tb_launch_reveal(uint64_t ptr_addr, uint64_t len);
}

static int fails = 0;

static void check(const char* name, bool ok, long long value) {
    std::printf("%s %s=%lld\n", ok ? "PASS" : "FAIL", name, value);
    if (!ok) fails++;
}

typedef int32_t (*Fn)(uint64_t, uint64_t);

static int32_t call_str(Fn fn, const char* s) {
    return fn(reinterpret_cast<uint64_t>(reinterpret_cast<uintptr_t>(s)),
              static_cast<uint64_t>(std::strlen(s)));
}

static void expect_zero(Fn fn, const char* fn_name, const char* case_name, const char* s) {
    const int32_t r = call_str(fn, s);
    char label[160];
    std::snprintf(label, sizeof(label), "%s_%s", fn_name, case_name);
    check(label, r == 0, r);
}

int main(int argc, char** argv) {
    if (argc < 2 || std::strcmp(argv[1], "--selftest") != 0) {
        std::printf("usage: probe_launch_ext --selftest\n");
        return 2;
    }
    Fn fns[3] = { tb_launch_open_as, tb_launch_open_new, tb_launch_reveal };
    const char* names[3] = { "open_as", "open_new", "reveal" };
    const char* missing_a = "Z:\\__no_such_dir__\\nope_missing_9999.exe";
    const char* missing_b = "C:\\__tidebar_no_such__\\x.exe";
    const char* quoted = "\"Z:\\__no_such_dir__\\nope_missing_9999.exe\"";
    const char* empty = "";
    const char* spaces = "   \t ";
    static char long_path[4200];
    std::memset(long_path, 'a', sizeof(long_path) - 1);
    long_path[sizeof(long_path) - 1] = '\0';

    for (int i = 0; i < 3; ++i) {
        // Only failure-safe inputs: missing paths, empty, whitespace, quotes, over-long, NULL.
        expect_zero(fns[i], names[i], "missing_z", missing_a);
        expect_zero(fns[i], names[i], "missing_c", missing_b);
        expect_zero(fns[i], names[i], "quoted_missing", quoted);
        expect_zero(fns[i], names[i], "empty", empty);
        expect_zero(fns[i], names[i], "spaces", spaces);
        expect_zero(fns[i], names[i], "overlong", long_path);
        const int32_t rn = fns[i](0, 0);
        char label[160];
        std::snprintf(label, sizeof(label), "%s_null", names[i]);
        check(label, rn == 0, rn);
    }
    if (fails == 0) {
        std::printf("launch_ext_link_ok\n");
        return 0;
    }
    std::printf("launch_ext_failed fails=%d\n", fails);
    return 1;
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
    src = ""
    if os.path.exists(SRC):
        with open(SRC, "r", encoding="utf-8") as fh:
            src = fh.read()
    check("win/launch_ext.cpp exists", len(src) > 0)
    code = strip_comments(src)
    check("win/launch_ext.cpp does not include native.h", "native.h" not in code)
    check("win/launch_ext.cpp does not reference MessageBox", "MessageBox" not in code)

    exports = re.findall(r"__declspec\(dllexport\)\s+int32_t\s+(tb_launch_\w+)\s*\(", code)
    check("exports are exactly the three tb_launch_* symbols",
          set(exports) == EXPECTED_EXPORTS and len(exports) == 3, ",".join(exports))

    # In each export, the existence guard must precede every ShellExecute* call.
    chunks = code.split("__declspec(dllexport)")
    guards_ok = True
    guard_detail = []
    for ch in chunks[1:]:
        m = re.search(r"int32_t\s+(tb_launch_\w+)\s*\(", ch)
        if not m:
            continue
        name = m.group(1)
        first_shell = ch.find("ShellExecute")
        first_guard = ch.find("existing_path(")
        ok = first_shell >= 0 and first_guard >= 0 and first_guard < first_shell
        if not ok:
            guards_ok = False
            guard_detail.append(name + f"(guard={first_guard},shell={first_shell})")
    check("every export checks existing_path before any ShellExecute call", guards_ok,
          ",".join(guard_detail))
    check("guard uses GetFileAttributesW", "GetFileAttributesW(" in code)
    check("open_as uses SEE_MASK_FLAG_NO_UI (no failure dialog)", "SEE_MASK_FLAG_NO_UI" in code)

    bridge = ""
    if os.path.exists(BRIDGE):
        with open(BRIDGE, "r", encoding="utf-8") as fh:
            bridge = fh.read()
    check("src/launch_ext_bridge.blood exists", len(bridge) > 0)
    bcode = strip_comments(bridge)
    symbols = set(re.findall(r'=\s*"(tb_launch_\w+)"', bcode))
    check("bridge symbols match win/launch_ext.cpp exports", symbols == set(exports),
          ",".join(sorted(symbols)))
    check("bridge uses tidebar.bridge_launch_ext / extern service Native",
          "namespace tidebar.bridge_launch_ext" in bcode and "extern service Native" in bcode)

    # The probe may only pass failure-safe strings (no real paths, no drive roots).
    safe_tokens = ["__no_such_dir__", "__tidebar_no_such__", "nope_missing_9999"]
    probe_ok = all(t in PROBE_MAIN for t in safe_tokens) and "C:\\\\Windows" not in PROBE_MAIN
    check("probe only passes missing/fake paths", probe_ok)

    cc = find_compiler()
    check("clang++ or g++ available", cc is not None, cc or "")
    if cc is None or not exports:
        failed = [x for x in results if not x[1]]
        print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
        return 1

    out_dir = tempfile.mkdtemp(prefix="tb-launch-ext-probe-")
    probe_cpp = os.path.join(out_dir, "probe_launch_ext_main.cpp")
    exe = os.path.join(out_dir, "probe_launch_ext.exe")
    with open(probe_cpp, "w", encoding="utf-8") as fh:
        fh.write(PROBE_MAIN)

    cmd = [
        cc, "-std=c++20", "-O2", "-DNDEBUG", "-DWIN32_LEAN_AND_MEAN",
        probe_cpp, SRC,
        "-lshell32", "-lole32", "-luser32",
        "-o", exe,
    ]
    print("build:", " ".join(cmd))
    b = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=150)
    check("probe builds and links tb_launch_*", b.returncode == 0, (b.stdout + b.stderr).strip()[-1200:])
    if b.returncode != 0:
        shutil.rmtree(out_dir, ignore_errors=True)
        failed = [x for x in results if not x[1]]
        print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
        return 1

    try:
        r = subprocess.run([exe, "--selftest"], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30)
        print(r.stdout)
        if r.stderr.strip():
            print("stderr:", r.stderr.strip())
        check("selftest exits 0 without hanging/dialogs", r.returncode == 0, f"rc={r.returncode}")
        check("selftest prints launch_ext_link_ok", "launch_ext_link_ok" in r.stdout)
        check("selftest has no FAIL lines", "FAIL " not in r.stdout)
        check("all 21 failure-safe calls returned 0", r.stdout.count("PASS ") >= 21,
              str(r.stdout.count("PASS ")))
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)

    failed = [x for x in results if not x[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
