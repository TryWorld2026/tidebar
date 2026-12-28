#!/usr/bin/env python3
"""Read-only verification for PRD C-03 focus helpers (win/focus_aux.cpp).

Builds a throwaway console probe (source kept in a temp dir, never in the repo) linked
against win/focus_aux.cpp and checks:
  * the C++ TU contains no registry writes, process creation or file playback APIs;
  * the probe links all four exports (takes the address of the settings-guide symbol but
    never calls it);
  * tb_fa_supported() == 1; tb_fa_dnd_query() returns 0/1 (read-only) and is deterministic;
  * tb_fa_beep() returns 1 while TIDEBAR_SILENT_BEEP=1 / TIDEBAR_TEST_SILENT=1 suppress the
    sound — the probe runs with those env vars set, so NOTHING is played or opened.

Never calls tb_fa_open_focus_settings(), never plays an audible beep, never writes registry.
Exit code 0 iff every check passes.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "win", "focus_aux.cpp")

FORBIDDEN = [
    "RegSetValue",
    "RegSetKeyValue",
    "RegCreateKey",
    "RegDeleteKey",
    "RegDeleteValue",
    "CreateProcess",
    "WinExec",
    "system(",
    "popen(",
    "PlaySound",
    "ShellExecuteEx",
    "WriteFile",
]

PROBE_SRC = r'''
#include <cstdint>
#include <cstdio>
#include <cstring>

extern "C" {
int32_t tb_fa_supported(void);
int32_t tb_fa_beep(int32_t style);
int32_t tb_fa_dnd_query(void);
int32_t tb_fa_open_focus_settings(void);
}

int main(int argc, char** argv) {
    bool allow_beep = false;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--allow-beep") == 0) allow_beep = true;
    }
    // Link coverage for the settings-guide export without ever invoking it.
    volatile auto guide_fn = &tb_fa_open_focus_settings;
    (void)guide_fn;

    const int32_t supported = tb_fa_supported();
    const int32_t dnd1 = tb_fa_dnd_query();
    const int32_t dnd2 = tb_fa_dnd_query();
    int32_t beep_rc = -1;
    if (allow_beep) {
        beep_rc = tb_fa_beep(1);
        const int32_t invalid_style = tb_fa_beep(999); // invalid style maps to MB_OK; suppressed by env
        (void)invalid_style;
    }
    std::printf("supported=%d\n", static_cast<int>(supported));
    std::printf("dnd_query=%d\n", static_cast<int>(dnd1));
    std::printf("dnd_query_repeat=%d\n", static_cast<int>(dnd2));
    if (allow_beep) std::printf("beep=%d\n", static_cast<int>(beep_rc));

    int failures = 0;
    if (supported != 1) { std::printf("FAIL supported\n"); ++failures; }
    if (!(dnd1 == -1 || dnd1 == 0 || dnd1 == 1)) { std::printf("FAIL dnd range\n"); ++failures; }
    if (dnd1 != dnd2) { std::printf("FAIL dnd deterministic\n"); ++failures; }
    if (allow_beep && beep_rc != 1) { std::printf("FAIL silent beep\n"); ++failures; }
    if (failures) { std::printf("RESULT: FAIL\n"); return 1; }
    std::printf("RESULT: PASS\n");
    return 0;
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
    code = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return "\n".join(line.split("//", 1)[0] for line in code.splitlines())


def parse_kv(text):
    out = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def run_probe(exe, args, env_extra):
    env = os.environ.copy()
    env.update(env_extra)
    return subprocess.run([exe] + args, cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=30, env=env)


def main():
    with open(SRC, "r", encoding="utf-8") as fh:
        src = fh.read()
    check("win/focus_aux.cpp exists", len(src) > 0)
    code = strip_comments(src)
    bad = [w for w in FORBIDDEN if w in code]
    check("source has no registry writes / process spawn / file playback", not bad, ",".join(bad))
    check("source reads NOC_GLOBAL_SETTING_TOASTS_ENABLED",
          "NOC_GLOBAL_SETTING_TOASTS_ENABLED" in code)
    check("source uses ms-settings:quiethours", "ms-settings:quiethours" in code)
    check("source maps MessageBeep styles", "MessageBeep" in code and "MB_ICONASTERISK" in code
          and "MB_ICONEXCLAMATION" in code)
    probe_code = strip_comments(PROBE_SRC)
    check("probe does not call open_focus_settings", "tb_fa_open_focus_settings();" not in probe_code
          and "&tb_fa_open_focus_settings" in probe_code)
    check("probe only beeps behind --allow-beep", "if (allow_beep)" in probe_code)

    cc = find_compiler()
    check("clang++ or g++ available", cc is not None, cc or "")
    if cc is None:
        return 1

    out_dir = tempfile.mkdtemp(prefix="tb-focus-aux-")
    probe_cpp = os.path.join(out_dir, "probe_focus_aux.cpp")
    exe = os.path.join(out_dir, "probe_focus_aux.exe")
    try:
        with open(probe_cpp, "w", encoding="utf-8") as fh:
            fh.write(PROBE_SRC)
        cmd = [
            cc, "-std=c++20", "-O2", "-DNDEBUG", "-DWIN32_LEAN_AND_MEAN",
            probe_cpp, SRC,
            "-luser32", "-ladvapi32", "-lshell32",
            "-o", exe,
        ]
        print("build:", " ".join(cmd))
        b = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=180)
        check("probe builds and links all exports", b.returncode == 0,
              (b.stdout + b.stderr).strip()[-1200:])
        if b.returncode != 0:
            return 1

        # Default run: dnd_query + supported only; beep path not taken.
        r0 = run_probe(exe, [], {"TIDEBAR_SILENT_BEEP": "1"})
        print(r0.stdout)
        if r0.stderr.strip():
            print("stderr:", r0.stderr.strip())
        kv0 = parse_kv(r0.stdout)
        check("default probe exits 0", r0.returncode == 0, f"rc={r0.returncode}")
        check("default probe reports PASS", "RESULT: PASS" in r0.stdout)
        check("tb_fa_supported == 1", kv0.get("supported") == "1", kv0.get("supported"))
        dnd = kv0.get("dnd_query")
        check("dnd_query in {-1,0,1}", dnd in ("-1", "0", "1"), dnd)
        check("dnd_query readable as 0/1 on this machine", dnd in ("0", "1"), dnd)
        check("dnd_query deterministic", kv0.get("dnd_query") == kv0.get("dnd_query_repeat"))
        check("default run did not invoke beep", "beep=" not in r0.stdout)

        # Explicit --allow-beep runs, but with BOTH silent env switches set so no sound plays.
        for env_name in ("TIDEBAR_SILENT_BEEP", "TIDEBAR_TEST_SILENT"):
            rb = run_probe(exe, ["--allow-beep"], {env_name: "1"})
            kvb = parse_kv(rb.stdout)
            check(f"--allow-beep suppressed by {env_name}", rb.returncode == 0 and kvb.get("beep") == "1",
                  f"rc={rb.returncode} beep={kvb.get('beep')}")
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)

    failed = [x for x in results if not x[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
