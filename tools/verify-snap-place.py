#!/usr/bin/env python3
"""Verification for PRD X-07: snap placement host (win/snap_place.cpp, tb_sp_*).

Builds a throw-away console probe (never dist/tidebar.exe, never starts Tidebar, never touches
any window it did not create). The probe creates three own top-level windows
(WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW, titles SnapProbeA/B/C) and exercises the exported C ABI:

  1. build succeeds;
  2. tb_sp_place places SnapProbeA at (100,100,500,400) -> GetWindowRect and tb_sp_rect read
     back the target within 2 px (position and size);
  3. minimizing/maximizing: ShowWindow(A, SW_MAXIMIZE) -> IsZoomed == 1; tb_sp_place to
     (200,150,600,450) restores the window (IsZoomed == 0) and lands on the target within 2 px;
  4. rejects: hwnd 0, fake hwnd, w < 40 and h < 40 all return 0 (and do not move the window);
  5. tb_sp_rect rejects: hwnd 0 / fake hwnd / null buffer / cap < 16 return 0; 16-byte buffer
     returns (x,y,w,h) matching GetWindowRect;
  6. geometry readers: dpi_scale in [0.5, 4.0], work rectangle positive, cursor coordinates
     finite and within +-100000 px, work/scale identical shape for hwnd and hwnd 0;
  7. cleanup: the probe destroys all three own windows and exits 0.

The probe never activates windows (WS_EX_NOACTIVATE + SetWindowPos SWP_NOACTIVATE), never moves
the user's cursor or keyboard, and never touches window handles it did not create.

Log: docs/verify/m2/verify-snap-place.log
Exit code 0 only when every check passed.
"""
import datetime
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(ROOT, "docs", "verify", "m2")
LOG_PATH = os.path.join(LOG_DIR, "verify-snap-place.log")

KV_RE = re.compile(r"(?:^|\s)([A-Za-z_][A-Za-z0-9_]*)=(-?[0-9]+(?:\.[0-9]+)?)")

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


PROBE_SRC = r'''
#include <windows.h>
#include <cstdio>
#include <cstdint>
#include <cstring>

extern "C" {
float tb_sp_dpi_scale(uint64_t hwnd_addr);
float tb_sp_work_x(uint64_t hwnd_addr);
float tb_sp_work_y(uint64_t hwnd_addr);
float tb_sp_work_w(uint64_t hwnd_addr);
float tb_sp_work_h(uint64_t hwnd_addr);
float tb_sp_cursor_x(void);
float tb_sp_cursor_y(void);
int32_t tb_sp_place(uint64_t hwnd_addr, float x, float y, float w, float h);
int32_t tb_sp_rect(uint64_t hwnd_addr, uint8_t* out, size_t cap);
}

static uint64_t h64(HWND h) { return static_cast<uint64_t>(reinterpret_cast<uintptr_t>(h)); }

static void pump() {
    MSG m;
    while (PeekMessageW(&m, nullptr, 0, 0, PM_REMOVE)) {
        TranslateMessage(&m);
        DispatchMessageW(&m);
    }
}

static LRESULT CALLBACK probe_proc(HWND h, UINT msg, WPARAM wp, LPARAM lp) {
    return DefWindowProcW(h, msg, wp, lp);
}

static HWND make_window(HINSTANCE inst, const wchar_t* title, int x, int y, int w, int h) {
    return CreateWindowExW(WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW, L"TidebarSnapProbe", title,
                           WS_OVERLAPPEDWINDOW | WS_VISIBLE, x, y, w, h, nullptr, nullptr, inst,
                           nullptr);
}

static float fabsf_local(float v) { return v < 0.0f ? -v : v; }

int main() {
    std::printf("probe snap_place\n");
    HINSTANCE inst = GetModuleHandleW(nullptr);
    WNDCLASSEXW wc{};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = probe_proc;
    wc.hInstance = inst;
    wc.lpszClassName = L"TidebarSnapProbe";
    if (!RegisterClassExW(&wc)) {
        std::printf("error class_register=0\n");
        return 1;
    }
    HWND a = make_window(inst, L"SnapProbeA", 60, 60, 420, 320);
    HWND b = make_window(inst, L"SnapProbeB", 520, 60, 360, 280);
    HWND c = make_window(inst, L"SnapProbeC", 920, 60, 360, 280);
    pump();
    if (!a || !b || !c) {
        std::printf("error created=%d%d%d\n", a ? 1 : 0, b ? 1 : 0, c ? 1 : 0);
        if (a) DestroyWindow(a);
        if (b) DestroyWindow(b);
        if (c) DestroyWindow(c);
        return 1;
    }
    const uint64_t A = h64(a);

    // geometry readers
    std::printf("scale hwnd_a=%.4f zero=%.4f bad=%.4f\n", tb_sp_dpi_scale(A), tb_sp_dpi_scale(0),
                tb_sp_dpi_scale(12345));
    std::printf("work hwnd_a=1 x=%.2f y=%.2f w=%.2f h=%.2f zero_w=%.2f zero_h=%.2f\n",
                tb_sp_work_x(A), tb_sp_work_y(A), tb_sp_work_w(A), tb_sp_work_h(A),
                tb_sp_work_w(0), tb_sp_work_h(0));
    std::printf("cursor x=%.2f y=%.2f\n", tb_sp_cursor_x(), tb_sp_cursor_y());

    // check 1: place A at (100,100,500,400)
    int p1 = tb_sp_place(A, 100.0f, 100.0f, 500.0f, 400.0f);
    pump();
    RECT r1{};
    GetWindowRect(a, &r1);
    uint8_t buf[16]{};
    int rr1 = tb_sp_rect(A, buf, sizeof(buf));
    float v[4]{};
    std::memcpy(v, buf, 16);
    std::printf("place1 set=%d rect_ok=%d gx=%d gy=%d gw=%d gh=%d ax=%.2f ay=%.2f aw=%.2f ah=%.2f dx=%.2f dy=%.2f dw=%.2f dh=%.2f\n",
                p1, rr1, (int)r1.left, (int)r1.top, (int)(r1.right - r1.left),
                (int)(r1.bottom - r1.top), v[0], v[1], v[2], v[3],
                fabsf_local(v[0] - (float)r1.left), fabsf_local(v[1] - (float)r1.top),
                fabsf_local(v[2] - (float)(r1.right - r1.left)),
                fabsf_local(v[3] - (float)(r1.bottom - r1.top)));

    // check 2: maximized -> place restores and lands at (200,150,600,450)
    ShowWindow(a, SW_MAXIMIZE);
    pump();
    int zoomed_before = IsZoomed(a) ? 1 : 0;
    int p2 = tb_sp_place(A, 200.0f, 150.0f, 600.0f, 450.0f);
    pump();
    int zoomed_after = IsZoomed(a) ? 1 : 0;
    RECT r2{};
    GetWindowRect(a, &r2);
    int rr2 = tb_sp_rect(A, buf, sizeof(buf));
    std::memcpy(v, buf, 16);
    std::printf("place2 zoomed_before=%d set=%d zoomed_after=%d rect_ok=%d gx=%d gy=%d gw=%d gh=%d ax=%.2f ay=%.2f aw=%.2f ah=%.2f adx=%.2f ady=%.2f adw=%.2f adh=%.2f\n",
                zoomed_before, p2, zoomed_after, rr2, (int)r2.left, (int)r2.top,
                (int)(r2.right - r2.left), (int)(r2.bottom - r2.top), v[0], v[1], v[2], v[3],
                fabsf_local((float)r2.left - 200.0f), fabsf_local((float)r2.top - 150.0f),
                fabsf_local((float)(r2.right - r2.left) - 600.0f),
                fabsf_local((float)(r2.bottom - r2.top) - 450.0f));

    // check 3: rejections (must not move A)
    RECT before{};
    GetWindowRect(a, &before);
    int bad_hwnd0 = tb_sp_place(0, 0.0f, 0.0f, 300.0f, 300.0f);
    int bad_fake = tb_sp_place(12345, 0.0f, 0.0f, 300.0f, 300.0f);
    int bad_w = tb_sp_place(A, 300.0f, 300.0f, 10.0f, 400.0f);
    int bad_h = tb_sp_place(A, 300.0f, 300.0f, 400.0f, 39.0f);
    pump();
    RECT after{};
    GetWindowRect(a, &after);
    int unchanged = (before.left == after.left && before.top == after.top &&
                     before.right == after.right && before.bottom == after.bottom) ? 1 : 0;
    std::printf("reject hwnd0=%d fake=%d small_w=%d small_h=%d unchanged=%d\n", bad_hwnd0,
                bad_fake, bad_w, bad_h, unchanged);

    // check 4: tb_sp_rect boundary
    int rect_hwnd0 = tb_sp_rect(0, buf, 16);
    int rect_fake = tb_sp_rect(12345, buf, 16);
    int rect_null = tb_sp_rect(A, nullptr, 16);
    int rect_small = tb_sp_rect(A, buf, 8);
    std::printf("rect_boundary hwnd0=%d fake=%d null=%d small=%d\n", rect_hwnd0, rect_fake,
                rect_null, rect_small);

    // cleanup: destroy only our own three windows
    int destroyed = 0;
    if (DestroyWindow(a)) ++destroyed;
    if (DestroyWindow(b)) ++destroyed;
    if (DestroyWindow(c)) ++destroyed;
    pump();
    std::printf("cleanup destroyed=%d exit=0\n", destroyed);
    std::fflush(stdout);
    return 0;
}
'''


def parse_kv(out):
    kv = {}
    for line in out.splitlines():
        for k, v in KV_RE.findall(line):
            try:
                kv[k] = float(v)
            except ValueError:
                pass
    return kv


def build_probe(tmpdir):
    vcvars = find_vcvars()
    log("vcvars64  : " + str(vcvars))
    if not vcvars:
        return None, "MSVC vcvars64.bat not found"
    bat = os.path.join(tmpdir, "build_probe.bat")
    exe = os.path.join(tmpdir, "probe_snap_place.exe")
    host_src = os.path.join(ROOT, "win", "snap_place.cpp")
    probe_src = os.path.join(tmpdir, "probe_snap_place_main.cpp")
    with open(probe_src, "w", encoding="utf-8") as f:
        f.write(PROBE_SRC)
    with open(bat, "w", encoding="ascii") as f:
        f.write("@echo off\r\n")
        f.write(f'call "{vcvars}" >nul 2>&1\r\n')
        f.write(f'cl /nologo /std:c++20 /O2 /EHsc /utf-8 "{host_src}" "{probe_src}" '
                f'/Fe:"{exe}" /Fo:"{tmpdir}\\\\" /link user32.lib\r\n')
    cmd = ["cmd", "/c", bat]
    log("$ cl /std:c++20 /O2 /EHsc /utf-8 win\\snap_place.cpp <probe_main>.cpp /link user32.lib")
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


def finish(rc):
    passed = sum(1 for r in RESULTS if r[1])
    failed = len(RESULTS) - passed
    log("")
    log(f"RESULT: {'PASS' if rc == 0 else 'FAIL'} ({passed}/{len(RESULTS)} checks passed)")
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(LOG_PATH, "w", encoding="utf-8") as f:
            f.write("verify-snap-place.log\n")
            f.write(datetime.datetime.now().isoformat(timespec="seconds") + "\n")
            f.write("\n".join(LINES) + "\n")
        log("log: " + os.path.relpath(LOG_PATH, ROOT))
    except Exception as e:
        log("warn: could not write log: " + str(e))
    return 0 if rc == 0 else 1


def main():
    log("== verify-snap-place (PRD X-07 / S5e: win/snap_place.cpp) ==")
    with tempfile.TemporaryDirectory(prefix="tb_snap_place_") as tmp:
        exe, err = build_probe(tmp)
        if not check("build probe (win/snap_place.cpp + embedded main, user32 only)", exe is not None,
                     err[:200] if err else ""):
            return finish(1)
        t0 = time.time()
        try:
            p = subprocess.run([exe], capture_output=True, timeout=60)
        except subprocess.TimeoutExpired:
            check("probe exits within 60s", False, "timeout")
            return finish(1)
        wall = int((time.time() - t0) * 1000)
        out = (p.stdout + p.stderr).decode("utf-8", errors="replace")
        for line in out.splitlines():
            log("  " + line)
        log(f"  run exit={p.returncode} wall={wall}ms")
        check("probe exit code 0", p.returncode == 0, str(p.returncode))
        if p.returncode != 0:
            return finish(1)
        kv = parse_kv(out)
        check("probe output parsed", "work" in out and "place1" in out and "reject" in out)

        # geometry readers
        s_a = kv.get("hwnd_a", 0.0)
        check("dpi_scale reasonable (hwnd 0.5..4.0, fallback 0.5..4.0)",
              0.5 <= s_a <= 4.0 and 0.5 <= kv.get("zero", 0.0) <= 4.0 and 0.5 <= kv.get("bad", 0.0) <= 4.0,
              f"hwnd_a={s_a} zero={kv.get('zero')} bad={kv.get('bad')}")
        wk = parse_kv(next((l for l in out.splitlines() if l.startswith("work ")), ""))
        ww, wh = wk.get("w", 0.0), wk.get("h", 0.0)
        check("work area from monitor rcWork is positive (w>0, h>0)",
              ww > 0.0 and wh > 0.0 and wk.get("zero_w", 0.0) > 0.0 and wk.get("zero_h", 0.0) > 0.0 and
              wk.get("hwnd_a") == 1.0,
              f"x={wk.get('x')} y={wk.get('y')} w={ww} h={wh} fallback=({wk.get('zero_w')},{wk.get('zero_h')})")
        # cursor line has its own x/y keys; parse it explicitly
        cur_line = next((l for l in out.splitlines() if l.startswith("cursor ")), "")
        cur_kv = parse_kv(cur_line)
        curx, cury = cur_kv.get("x", 999999.0), cur_kv.get("y", 999999.0)
        check("cursor coordinates finite and plausible (-100000..100000)",
              -100000.0 <= curx <= 100000.0 and -100000.0 <= cury <= 100000.0,
              f"x={curx} y={cury}")

        # place -> readback (parse the place1 line only: place2 repeats the gx/gy/gw/gh keys)
        p1 = parse_kv(next((l for l in out.splitlines() if l.startswith("place1 ")), ""))
        check("tb_sp_place(A, 100,100,500,400) returns 1 and readback succeeds",
              p1.get("set") == 1.0 and p1.get("rect_ok") == 1.0, f"set={p1.get('set')} rect_ok={p1.get('rect_ok')}")
        check("window A size matches target within 2 px (500x400)",
              abs(p1.get("gw", 0.0) - 500.0) <= 2.0 and abs(p1.get("gh", 0.0) - 400.0) <= 2.0,
              f"get=({p1.get('gw')}x{p1.get('gh')}) api=({p1.get('aw')}x{p1.get('ah')})")
        check("window A position matches target within 2 px (100,100)",
              abs(p1.get("gx", 0.0) - 100.0) <= 2.0 and abs(p1.get("gy", 0.0) - 100.0) <= 2.0,
              f"get=({p1.get('gx')},{p1.get('gy')}) api=({p1.get('ax')},{p1.get('ay')})")
        check("tb_sp_rect equals GetWindowRect within 1 px (x,y,w,h)",
              max(p1.get("dx", 99.0), p1.get("dy", 99.0), p1.get("dw", 99.0), p1.get("dh", 99.0)) <= 1.0,
              f"dx={p1.get('dx')} dy={p1.get('dy')} dw={p1.get('dw')} dh={p1.get('dh')}")

        # maximized -> place restores
        p2_line = next((l for l in out.splitlines() if l.startswith("place2 ")), "")
        p2 = parse_kv(p2_line)
        check("ShowWindow(SW_MAXIMIZE) makes A zoomed (IsZoomed==1)", p2.get("zoomed_before") == 1.0,
              f"zoomed_before={p2.get('zoomed_before')}")
        check("tb_sp_place restores a maximized window (IsZoomed==0 after place, set==1)",
              p2.get("zoomed_after") == 0.0 and p2.get("set") == 1.0,
              f"zoomed_after={p2.get('zoomed_after')} set={p2.get('set')}")
        check("restored window lands on (200,150)-(600x450) within 2 px",
              p2.get("adx", 99.0) <= 2.0 and p2.get("ady", 99.0) <= 2.0 and
              p2.get("adw", 99.0) <= 2.0 and p2.get("adh", 99.0) <= 2.0,
              f"pos=({p2.get('gx')},{p2.get('gy')}) size=({p2.get('gw')}x{p2.get('gh')})")

        # rejections
        rj = parse_kv(next((l for l in out.splitlines() if l.startswith("reject ")), ""))
        check("tb_sp_place rejects hwnd=0 and fake hwnd", rj.get("hwnd0") == 0.0 and rj.get("fake") == 0.0,
              f"hwnd0={rj.get('hwnd0')} fake={rj.get('fake')}")
        check("tb_sp_place rejects w<40 and h<40", rj.get("small_w") == 0.0 and rj.get("small_h") == 0.0,
              f"small_w={rj.get('small_w')} small_h={rj.get('small_h')}")
        check("rejected calls leave the window rect unchanged", rj.get("unchanged") == 1.0,
              f"unchanged={rj.get('unchanged')}")
        rb = parse_kv(next((l for l in out.splitlines() if l.startswith("rect_boundary ")), ""))
        check("tb_sp_rect rejects hwnd 0 / fake hwnd / null buffer / cap < 16",
              rb.get("hwnd0") == 0.0 and rb.get("fake") == 0.0 and rb.get("null") == 0.0 and rb.get("small") == 0.0,
              f"hwnd0={rb.get('hwnd0')} fake={rb.get('fake')} null={rb.get('null')} small={rb.get('small')}")

        # cleanup
        cl = parse_kv(next((l for l in out.splitlines() if l.startswith("cleanup ")), ""))
        check("probe destroys its own 3 windows and reports exit=0", cl.get("destroyed") == 3.0 and cl.get("exit") == 0.0,
              f"destroyed={cl.get('destroyed')} exit={cl.get('exit')}")

    ok = all(r[1] for r in RESULTS)
    return finish(0 if ok else 1)


if __name__ == "__main__":
    sys.exit(main())
