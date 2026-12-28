#!/usr/bin/env python3
"""Verification for PRD E-04: screenshot annotation PNG burn-in (win/shot_burn.cpp,
tb_shot_burn_png).

Pure file + pixel test (no GUI, never starts Tidebar):
  1. builds a throw-away console probe from win/shot_burn.cpp + an embedded probe main
     (MSVC + Windows SDK, links windowscodecs.lib gdi32.lib ole32.lib user32.lib shell32.lib).
     The probe converts its UTF-16 command line to UTF-8 and calls tb_shot_burn_png, exactly
     like the Blood FFI would;
  2. generates a 120x90 RGB(30,40,50) PNG with PIL and a segment text file in the same
     format as tidebar.shot_annotate.pack_for_png:
       red line (10,10)->(100,10) width 6, green rect (20,30)-(80,70) width 3
       (5 segments: 1 line + 4 rect edges);
  3. runs the burn and checks with PIL:
       - return code == 5 segments, PNG still 120x90;
       - red line centre (50,10) is red (R > 220, G < 40, B < 40);
       - green rect edge (20,50) / top (50,30) / right (80,50) / bottom (50,70) are green;
       - rect interior (50,50) and far corner (115,85) stay exactly (30,40,50);
       - stroke width stays bounded: (50,14) is untouched background;
  4. extra positive cases: PNG with a CJK + space file name (UTF-8 -> UTF-16 path), burning
     twice on the same PNG, a zero-length segment drawn as a round dot, blank data = no-op;
  5. failure cases: missing path -> negative code and no "<png>.tmp" residue; malformed
     segment text -> negative code, original PNG byte-identical, no .tmp residue.

Log: docs/verify/m1/verify-shot-burn.log
Exit code 0 only when every check passed.
"""
import datetime
import glob
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(ROOT, "docs", "verify", "m1")
LOG_PATH = os.path.join(LOG_DIR, "verify-shot-burn.log")

RC_RE = re.compile(r"^burn_rc=(-?\d+)$")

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


# Probe main: UTF-8 args sent to tb_shot_burn_png exactly like the Blood FFI
# (path/data as ptr_addr + byte_len). Command line is read as UTF-16 and re-encoded to UTF-8
# so CJK / space file names exercise the bridge's MultiByteToWideChar path.
PROBE_CPP = r'''#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <shellapi.h>

#include <cstdint>
#include <cstdio>
#include <string>

extern "C" int32_t tb_shot_burn_png(uint64_t path_addr, uint64_t path_len,
                                    uint64_t data_addr, uint64_t data_len);

namespace {

std::string to_utf8(const wchar_t* w) {
    const int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    std::string tmp(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, -1, tmp.data(), n, nullptr, nullptr);
    while (!tmp.empty() && tmp.back() == '\0') tmp.pop_back();
    return tmp;
}

bool read_all(const wchar_t* path, std::string& out) {
    HANDLE h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    LARGE_INTEGER sz{};
    bool ok = GetFileSizeEx(h, &sz) && sz.QuadPart >= 0 && sz.QuadPart <= 8 * 1024 * 1024;
    if (ok) {
        out.resize(static_cast<size_t>(sz.QuadPart));
        size_t off = 0;
        while (off < out.size()) {
            DWORD got = 0;
            if (!ReadFile(h, out.data() + off, static_cast<DWORD>(out.size() - off), &got, nullptr) || got == 0) {
                ok = false;
                break;
            }
            off += got;
        }
    }
    CloseHandle(h);
    return ok;
}

} // namespace

int main() {
    int argc = 0;
    LPWSTR* argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv || argc < 4) {
        std::printf("usage: probe burn <png> <data>\n");
        if (argv) LocalFree(argv);
        return 2;
    }
    const std::string cmd = to_utf8(argv[1]);
    const std::string png = to_utf8(argv[2]);
    std::string data;
    const bool have_data = read_all(argv[3], data);
    LocalFree(argv);
    if (cmd != "burn" || !have_data) {
        std::printf("cmd=%s read_data=%d\n", cmd.c_str(), have_data ? 1 : 0);
        return 3;
    }
    const int32_t rc = tb_shot_burn_png(reinterpret_cast<uint64_t>(png.data()), png.size(),
                                        data.empty() ? 0ull : reinterpret_cast<uint64_t>(data.data()),
                                        data.size());
    std::printf("cmd=burn\npng_bytes=%zu\ndata_bytes=%zu\nburn_rc=%d\n", png.size(), data.size(), rc);
    return 0;
}
'''


def build_probe(tmpdir):
    vcvars = find_vcvars()
    log("vcvars64  : " + str(vcvars))
    if not vcvars:
        return None, "MSVC vcvars64.bat not found"
    probe_src = os.path.join(tmpdir, "probe_shot_burn.cpp")
    with open(probe_src, "w", encoding="ascii", newline="\n") as f:
        f.write(PROBE_CPP)
    host_src = os.path.join(ROOT, "win", "shot_burn.cpp")
    bat = os.path.join(tmpdir, "build_probe.bat")
    exe = os.path.join(tmpdir, "probe_shot_burn.exe")
    with open(bat, "w", encoding="ascii") as f:
        f.write("@echo off\r\n")
        f.write(f'call "{vcvars}" >nul 2>&1\r\n')
        f.write(f'cl /nologo /std:c++20 /O2 /EHsc /utf-8 "{probe_src}" "{host_src}" '
                f'/Fe:"{exe}" /Fo:"{tmpdir}\\\\" '
                f'/link windowscodecs.lib gdi32.lib ole32.lib user32.lib shell32.lib uuid.lib\r\n')
    cmd = ["cmd", "/c", bat]
    log("$ cl /std:c++20 /O2 /EHsc probe_shot_burn.cpp win/shot_burn.cpp "
        "/link windowscodecs.lib gdi32.lib ole32.lib user32.lib shell32.lib")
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


def run_probe(exe, png_path, data_path):
    p = subprocess.run([exe, "burn", png_path, data_path], capture_output=True, timeout=60)
    out = p.stdout.decode("utf-8", errors="replace")
    err = p.stderr.decode("utf-8", errors="replace")
    rc = None
    for line in out.splitlines():
        m = RC_RE.match(line.strip())
        if m:
            rc = int(m.group(1))
    return p.returncode, rc, out, err


def make_base_png(path, w=120, h=90, bg=(30, 40, 50)):
    im = Image.new("RGB", (w, h), bg)
    im.save(path, format="PNG")
    return im


def px(im, x, y):
    return im.getpixel((x, y))


def rgb(c):
    # The burn bridge re-encodes 32bpp BGRA (like tb_shot_save_png), so PIL may load RGBA;
    # alpha is forced to 255 by the bridge.
    return c[:3]


def alpha_ok(c):
    return len(c) < 4 or c[3] == 255


def is_red(c):
    c = rgb(c)
    return c[0] > 220 and c[1] < 40 and c[2] < 40


def is_green(c):
    c = rgb(c)
    return c[1] > 150 and c[0] < 40 and c[2] < 40


def is_bg(c, bg=(30, 40, 50)):
    c = rgb(c)
    return abs(c[0] - bg[0]) <= 1 and abs(c[1] - bg[1]) <= 1 and abs(c[2] - bg[2]) <= 1


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    log("Tidebar screenshot annotation burn-in verification (PRD E-04 / win/shot_burn.cpp)")
    log("===============================================================================")
    log("date      : " + datetime.datetime.now().isoformat(timespec="seconds"))
    log("machine   : " + platform.platform())
    log("repo      : " + ROOT)
    log("mode      : pure file + pixel probe (no GUI, never starts Tidebar)")
    log("")
    tmpdir = tempfile.mkdtemp(prefix="tidebar-shot-burn-")
    try:
        log("[build] win/shot_burn.cpp + embedded probe main")
        exe, err = build_probe(tmpdir)
        if not check("build probe + win/shot_burn.cpp", exe is not None, "" if exe else err[:300]):
            return finish(1)
        log("")

        # ---- 1. main pixel scenario: 120x90 background, red line + green rect ----
        log("[burn] 120x90 RGB(30,40,50) base + 5 segments (red line, green rect x4)")
        png = os.path.join(tmpdir, "base.png")
        make_base_png(png)
        data_txt = (
            "10.00,10.00,100.00,10.00,6.00,FF0000\n"
            "20.00,30.00,80.00,30.00,3.00,00C800\n"
            "80.00,30.00,80.00,70.00,3.00,00C800\n"
            "80.00,70.00,20.00,70.00,3.00,00C800\n"
            "20.00,70.00,20.00,30.00,3.00,00C800\n"
        )
        data_path = os.path.join(tmpdir, "segments.txt")
        with open(data_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(data_txt)
        pre_code, rc, out, errout = run_probe(exe, png, data_path)
        for line in out.splitlines():
            log("  " + line)
        if errout.strip():
            log("  stderr: " + errout.strip())
        check("probe exit code 0", pre_code == 0, f"exit={pre_code}")
        check("burn returns segment count 5", rc == 5, f"burn_rc={rc}")
        im = Image.open(png)
        im.load()
        check("PNG stays 120x90 and opaque", im.size == (120, 90) and im.mode in ("RGB", "RGBA")
              and alpha_ok(px(im, 115, 85)), f"size={im.size} mode={im.mode}")
        c_line = px(im, 50, 10)
        check("red line centre (50,10) is red", is_red(c_line), c_line)
        c_line2 = px(im, 20, 10)
        check("red line near its start (20,10) is red", is_red(c_line2), c_line2)
        c_gap = px(im, 50, 14)
        check("stroke width bounded: (50,14) stays background", is_bg(c_gap), c_gap)
        c_left = px(im, 20, 50)
        check("green rect left edge (20,50) is green", is_green(c_left), c_left)
        c_top = px(im, 50, 30)
        check("green rect top edge (50,30) is green", is_green(c_top), c_top)
        c_right = px(im, 80, 50)
        check("green rect right edge (80,50) is green", is_green(c_right), c_right)
        c_bottom = px(im, 50, 70)
        check("green rect bottom edge (50,70) is green", is_green(c_bottom), c_bottom)
        c_corner = px(im, 20, 30)
        check("green rect corner (20,30) is green (round join)", is_green(c_corner), c_corner)
        c_in = px(im, 50, 50)
        check("rect interior (50,50) untouched", is_bg(c_in), c_in)
        c_far = px(im, 115, 85)
        check("far corner (115,85) is still (30,40,50)", rgb(c_far) == (30, 40, 50) and alpha_ok(c_far), c_far)
        c_corner_bg = px(im, 2, 2)
        check("top-left corner (2,2) still (30,40,50)", rgb(c_corner_bg) == (30, 40, 50) and alpha_ok(c_corner_bg), c_corner_bg)
        log("")

        # ---- 2. no .tmp residue after a successful burn ----
        tmps = glob.glob(os.path.join(tmpdir, "*.tmp"))
        check("successful burn leaves no .tmp residue", len(tmps) == 0, [os.path.basename(t) for t in tmps])
        log("")

        # ---- 3. idempotent second burn on the same PNG (draws again, still valid) ----
        pre2, rc2, _, _ = run_probe(exe, png, data_path)
        im2 = Image.open(png)
        im2.load()
        check("second burn on same PNG returns 5 and keeps pixels",
              pre2 == 0 and rc2 == 5 and is_red(px(im2, 50, 10)) and is_green(px(im2, 20, 50))
              and rgb(px(im2, 115, 85)) == (30, 40, 50), f"rc={rc2}")
        log("")

        # ---- 4. CJK + space file name through UTF-8 -> UTF-16 path conversion ----
        cjk_png = os.path.join(tmpdir, "烧录 测试 图.png")
        make_base_png(cjk_png)
        blue_path = os.path.join(tmpdir, "blue.txt")
        with open(blue_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("10.00,80.00,110.00,80.00,5.00,0000FF\n")
        pre3, rc3, _, _ = run_probe(exe, cjk_png, blue_path)
        im3 = Image.open(cjk_png)
        im3.load()
        c_blue = rgb(px(im3, 60, 80))
        check("CJK + space PNG path burns a blue line",
              pre3 == 0 and rc3 == 1 and c_blue[2] > 200 and c_blue[0] < 40 and c_blue[1] < 40,
              f"rc={rc3} px={c_blue}")
        log("")

        # ---- 5. zero-length segment draws a round dot ----
        dot_png = os.path.join(tmpdir, "dot.png")
        make_base_png(dot_png)
        dot_path = os.path.join(tmpdir, "dot.txt")
        with open(dot_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("40,40,40,40,8,FFFFFF\n")
        pre4, rc4, _, _ = run_probe(exe, dot_png, dot_path)
        im4 = Image.open(dot_png)
        im4.load()
        c_dot = rgb(px(im4, 40, 40))
        check("zero-length segment draws a white dot at (40,40)",
              pre4 == 0 and rc4 == 1 and c_dot[0] > 220 and c_dot[1] > 220 and c_dot[2] > 220,
              f"rc={rc4} px={c_dot}")
        log("")

        # ---- 6. blank data is a no-op (returns 0, file byte-identical) ----
        blank_png = os.path.join(tmpdir, "blank.png")
        make_base_png(blank_png)
        h0 = sha256(blank_png)
        blank_path = os.path.join(tmpdir, "blank.txt")
        with open(blank_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n  \r\n\n")
        pre5, rc5, _, _ = run_probe(exe, blank_png, blank_path)
        check("blank segment list returns 0 and leaves PNG byte-identical",
              pre5 == 0 and rc5 == 0 and sha256(blank_png) == h0, f"rc={rc5}")
        log("")

        # ---- 7. failure: nonexistent path -> negative code, no .tmp residue ----
        missing = os.path.join(tmpdir, "missing.png")
        pre6, rc6, _, _ = run_probe(exe, missing, data_path)
        check("missing PNG returns a negative code", pre6 == 0 and rc6 is not None and rc6 < 0,
              f"rc={rc6}")
        check("missing PNG leaves no missing.png.tmp behind", not os.path.exists(missing + ".tmp"),
              missing + ".tmp")
        log("")

        # ---- 8. failure: malformed segment text -> negative code, PNG untouched, no .tmp ----
        bad_png = os.path.join(tmpdir, "bad.png")
        make_base_png(bad_png)
        h_bad = sha256(bad_png)
        bad_data = os.path.join(tmpdir, "bad.txt")
        with open(bad_data, "w", encoding="utf-8", newline="\n") as f:
            f.write("10,10,100,10,6,ZZZZZZ\n")
        pre7, rc7, _, _ = run_probe(exe, bad_png, bad_data)
        check("malformed colour token returns a negative code", pre7 == 0 and rc7 is not None and rc7 < 0,
              f"rc={rc7}")
        check("malformed payload leaves PNG byte-identical and no .tmp",
              sha256(bad_png) == h_bad and not os.path.exists(bad_png + ".tmp"))
        log("")

        # ---- 9. no stray .tmp files anywhere in the temp dir ----
        strays = glob.glob(os.path.join(tmpdir, "*.tmp"))
        check("no .tmp residue in temp dir after all cases", len(strays) == 0,
              [os.path.basename(s) for s in strays])
        return finish(0)
    finally:
        if all(r[1] for r in RESULTS):
            shutil.rmtree(tmpdir, ignore_errors=True)


def finish(rc):
    passed = sum(1 for r in RESULTS if r[1])
    failed = len(RESULTS) - passed
    log("")
    log(f"RESULT: {'PASS' if rc == 0 and failed == 0 else 'FAIL'} ({passed}/{len(RESULTS)} checks passed)")
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(LOG_PATH, "w", encoding="utf-8") as f:
            f.write("\n".join(LINES) + "\n")
        print("log: " + LOG_PATH, flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"failed to write log {LOG_PATH}: {exc}", flush=True)
    return rc if failed == 0 else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
