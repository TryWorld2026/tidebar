#!/usr/bin/env python3
"""Read-only verification for PRD D-01/X-07 (S3f): virtual desktop query TU + bridge.

Builds a throw-away probe from win/vdesk.cpp + an embedded probe main (never dist/tidebar.exe,
never starts Tidebar) and runs only READ-ONLY checks:

  * static audit of win/vdesk.cpp (no native.h, no STL containers, exactly two tb_vd_*
    exports, uses IVirtualDesktopManager::IsWindowOnCurrentVirtualDesktop, never calls
    MoveWindowToDesktop / SwitchDesktop / CreateDesktop);
  * src/vdesk_bridge.blood symbols match the native exports;
  * probe --selftest:
      1. tb_vd_available() is 0 or 1 (normal on any Windows build);
      2. tb_vd_is_on_current(hidden own window HWND) is 0 or 1 when available (>= 0),
         or -1 when unavailable;
      3. tb_vd_is_on_current(0) and tb_vd_is_on_current(invalid HWND) return -1;
      4. GetForegroundWindow() is unchanged before/after all queries;
  * PE import table of the probe exe contains no VCRUNTIME140 / MSVCP140 (CRT-clean C++
    compatible with Tidebar's libvcruntime link line).

This probe NEVER creates, switches or moves any virtual desktop and never shows/activates
a window. Exit code 0 iff every check passed.
"""
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "win", "vdesk.cpp")
BRIDGE = os.path.join(ROOT, "src", "vdesk_bridge.blood")

EXPECTED_EXPORTS = {"tb_vd_available", "tb_vd_is_on_current"}
FORBIDDEN_IMPORTS = ("vcruntime140", "msvcp140", "vcruntime140_1")
FORBIDDEN_STL = ("<vector>", "<string>", "<iostream>", "<map>", "<memory>", "<algorithm>", "<functional>")

PROBE_MAIN = r'''
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstring>

extern "C" {
int32_t tb_vd_available(void);
int32_t tb_vd_is_on_current(uint64_t hwnd_addr);
}

static int fails = 0;

static void check(const char* name, bool ok, long long value) {
    std::printf("%s %s=%lld\n", ok ? "PASS" : "FAIL", name, value);
    if (!ok) fails++;
}

static LRESULT CALLBACK probe_wnd_proc(HWND h, UINT m, WPARAM w, LPARAM l) {
    return DefWindowProcW(h, m, w, l);
}

int main(int argc, char** argv) {
    if (argc < 2 || strcmp(argv[1], "--selftest") != 0) {
        std::printf("usage: verify_vdesk --selftest\n");
        return 2;
    }
    const HWND fg_before = GetForegroundWindow();

    // Hidden own window (WS_OVERLAPPED, never shown, never activated).
    WNDCLASSW wc{};
    wc.lpfnWndProc = probe_wnd_proc;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = L"TidebarVDeskProbeWnd";
    const ATOM atom = RegisterClassW(&wc);
    HWND hw = nullptr;
    if (atom) {
        hw = CreateWindowExW(0, wc.lpszClassName, L"TidebarVDeskProbe", WS_OVERLAPPED,
                             0, 0, 120, 80, nullptr, nullptr, wc.hInstance, nullptr);
    }
    check("probe_window_created", hw != nullptr, hw ? 1 : 0);

    const int32_t avail = tb_vd_available();
    check("available_is_0_or_1", avail == 0 || avail == 1, avail);

    const uint64_t hw_addr = static_cast<uint64_t>(reinterpret_cast<uintptr_t>(hw));
    const int32_t on = hw ? tb_vd_is_on_current(hw_addr) : -1;
    if (avail == 1) {
        // Own hidden window lives on the current desktop: expect 1 (accept 0 per contract,
        // but never -1 once the interface is available for a valid window).
        check("own_window_state_ge_0", on >= 0 && on <= 1, on);
    } else {
        check("own_window_unknown_when_unavailable", on == -1, on);
    }

    check("null_hwnd_unknown", tb_vd_is_on_current(0) == -1, tb_vd_is_on_current(0));
    check("invalid_hwnd_unknown", tb_vd_is_on_current(0xDEADULL) == -1, tb_vd_is_on_current(0xDEADULL));

    if (hw) DestroyWindow(hw);
    if (atom) UnregisterClassW(wc.lpszClassName, wc.hInstance);

    const HWND fg_after = GetForegroundWindow();
    check("foreground_unchanged", fg_before == fg_after, fg_before == fg_after ? 1 : 0);

    if (fails == 0) {
        std::printf("vdesk_probe_ok\n");
        return 0;
    }
    std::printf("vdesk_probe_failed fails=%d\n", fails);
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


def pe_imports(path):
    """Minimal PE32/PE32+ import-table reader (stdlib only). Returns DLL names."""
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) < 0x40 or data[:2] != b"MZ":
        return []
    e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
    if data[e_lfanew:e_lfanew + 4] != b"PE\0\0":
        return []
    coff = e_lfanew + 4
    nsec = struct.unpack_from("<H", data, coff + 2)[0]
    opt_size = struct.unpack_from("<H", data, coff + 16)[0]
    opt = coff + 20
    magic = struct.unpack_from("<H", data, opt)[0]
    if magic == 0x20B:      # PE32+
        dd_off = opt + 112
    elif magic == 0x10B:    # PE32
        dd_off = opt + 96
    else:
        return []
    imp_rva, imp_size = struct.unpack_from("<II", data, dd_off + 8)  # data dir 1 = imports
    if imp_rva == 0:
        return []
    sec_off = opt + opt_size
    secs = []
    for i in range(nsec):
        o = sec_off + i * 40
        vsize, vrva, rawsize, rawptr = struct.unpack_from("<IIII", data, o + 8)
        secs.append((vrva, max(vsize, rawsize), rawptr))

    def rva_to_off(rva):
        for vrva, span, rawptr in secs:
            if vrva <= rva < vrva + span:
                off = rawptr + (rva - vrva)
                if 0 <= off < len(data):
                    return off
        return None

    names = []
    off = rva_to_off(imp_rva)
    if off is None:
        return []
    while True:
        if off + 20 > len(data):
            break
        oft, ts, fwd, name_rva, ft = struct.unpack_from("<IIIII", data, off)
        if oft == 0 and ts == 0 and fwd == 0 and name_rva == 0 and ft == 0:
            break
        noff = rva_to_off(name_rva)
        if noff is None:
            break
        end = data.find(b"\0", noff)
        if end < 0:
            break
        names.append(data[noff:end].decode("ascii", errors="replace"))
        off += 20
    return names


def main():
    src = ""
    if os.path.exists(SRC):
        with open(SRC, "r", encoding="utf-8") as fh:
            src = fh.read()
    check("win/vdesk.cpp exists", len(src) > 0)
    code = re.sub(r"/\*.*?\*/", "", src.replace("\r\n", "\n"), flags=re.S)
    code = "\n".join(line.split("//", 1)[0] for line in code.splitlines())
    check("win/vdesk.cpp does not include native.h", "native.h" not in code)
    bad_stl = [h for h in FORBIDDEN_STL if h in code]
    check("win/vdesk.cpp uses no STL containers/streams", not bad_stl, ",".join(bad_stl))
    exports = set(re.findall(r"__declspec\(dllexport\)\s+int32_t\s+(tb_vd_\w+)\s*\(", code))
    check("exports are exactly tb_vd_available + tb_vd_is_on_current",
          exports == EXPECTED_EXPORTS, ",".join(sorted(exports)))
    check("uses documented IVirtualDesktopManager interface",
          "IVirtualDesktopManager" in code and "IsWindowOnCurrentVirtualDesktop" in code
          and "__uuidof(VirtualDesktopManager)" in code)
    bad_calls = [w for w in ("MoveWindowToDesktop", "SwitchDesktop", "CreateDesktop") if w in code]
    check("read-only: no desktop/window move/switch APIs", not bad_calls, ",".join(bad_calls))

    bridge = ""
    if os.path.exists(BRIDGE):
        with open(BRIDGE, "r", encoding="utf-8") as fh:
            bridge = fh.read()
    check("src/vdesk_bridge.blood exists", len(bridge) > 0)
    bcode = "\n".join(line.split("//", 1)[0] for line in bridge.replace("\r\n", "\n").splitlines())
    symbols = set(re.findall(r'=\s*"(tb_vd_\w+)"', bcode))
    check("bridge symbols match win/vdesk.cpp exports", symbols == exports, ",".join(sorted(symbols)))
    check("bridge uses tidebar.bridge_vdesk / extern service Native",
          "namespace tidebar.bridge_vdesk" in bcode and "extern service Native" in bcode)

    cc = find_compiler()
    check("clang++ or g++ available", cc is not None, cc or "")
    if cc is None or not exports:
        return finish()

    out_dir = tempfile.mkdtemp(prefix="tb-vdesk-probe-")
    probe_cpp = os.path.join(out_dir, "probe_vdesk_main.cpp")
    exe = os.path.join(out_dir, "probe_vdesk.exe")
    with open(probe_cpp, "w", encoding="utf-8") as fh:
        fh.write(PROBE_MAIN)
    cmd = [
        cc, "-std=c++20", "-O2", "-DNDEBUG", "-DWIN32_LEAN_AND_MEAN",
        probe_cpp, SRC,
        "-lole32", "-luser32",
        "-o", exe,
    ]
    print("build:", " ".join(cmd))
    b = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=150)
    check("probe builds and links tb_vd_*", b.returncode == 0, (b.stdout + b.stderr).strip()[-1200:])
    if b.returncode != 0:
        shutil.rmtree(out_dir, ignore_errors=True)
        return finish()

    try:
        imports = pe_imports(exe)
        low = [n.lower() for n in imports]
        bad = [n for n in low if any(f in n for f in FORBIDDEN_IMPORTS)]
        check("PE imports parsed", len(imports) >= 1, ",".join(imports[:12]))
        check("PE imports contain no VCRUNTIME140/MSVCP140", not bad, ",".join(bad))

        r = subprocess.run([exe, "--selftest"], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30)
        print(r.stdout)
        if r.stderr.strip():
            print("stderr:", r.stderr.strip())
        check("selftest exits 0", r.returncode == 0, f"rc={r.returncode}")
        check("selftest prints vdesk_probe_ok", "vdesk_probe_ok" in r.stdout)
        check("selftest has no FAIL lines", "FAIL " not in r.stdout)
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)
    return finish()


def finish():
    failed = [x for x in results if not x[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
