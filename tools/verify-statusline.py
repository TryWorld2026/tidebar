#!/usr/bin/env python3
"""Verification for PRD F-01 / M7: `--statusline` native fast-path helpers.

Builds a throw-away stand-alone probe (win/statusline_host.cpp + an embedded mini main that
emulates the fast path: read stdin -> echo the exact bytes to stdout -> write timing metrics),
then checks (never starts Tidebar, never touches GUI state):
  1. win/statusline_host.cpp is a pure-Win32 TU (no native.h, no STL strings/vectors/locale);
  2. the probe builds under the project's static-CRT link model
     (/NODEFAULTLIB:msvcprt + static libvcruntime) and its PE import table contains no
     VCRUNTIME140* / MSVCP140* / MSVCR* DLLs (M0 gate stays green when this TU joins Tidebar);
  3. pipe payload (~2 KB UTF-8 statusline JSON with Chinese labels): the process returns in
     well under 200 ms (internal read+write time measured with QueryPerformanceCounter), and
     stdout is byte-identical to stdin (length + SHA-256 equal = PRD "写入字节数/哈希一致");
  4. a large payload (48 KB) split into two chunks 5 ms apart is aggregated and echoed
     byte-identically (length + SHA-256);
  5. EOF never hangs: a closed empty stdin pipe returns 0 bytes with exit 0 and a tiny
     in-process read time; stdin=DEVNULL also returns immediately;
  6. no-write open pipe times out at the 120 ms budget (bounded, never hangs) with 0 bytes.

Exit code 0 only when every check passes. Log: docs/verify/m2/verify-statusline.log
"""
import datetime
import hashlib
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST_SRC = os.path.join(ROOT, "win", "statusline_host.cpp")
LOG_DIR = os.path.join(ROOT, "docs", "verify", "m2")
LOG_PATH = os.path.join(LOG_DIR, "verify-statusline.log")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

LINES = []
RESULTS = []


def log(msg=""):
    LINES.append(str(msg))
    try:
        print(msg, flush=True)
    except Exception:
        print(str(msg).encode("ascii", "backslashreplace").decode("ascii"), flush=True)


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    log(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))
    return bool(ok)


# Emulated fast path: pure Win32 + the three tb_sl_* exports (no stdio/std::string).
PROBE_SRC = r"""
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <cstdint>
#include <cstddef>

extern "C" {
int64_t tb_sl_now_ms(void);
int32_t tb_sl_read_stdin(uint8_t* out, size_t cap, int32_t timeout_ms);
int32_t tb_sl_write_stdout(const uint8_t* data, size_t len);
}

static unsigned char g_buf[1 << 20];

static int parse_int(const char* s) {
    int v = 0;
    if (!s) return 0;
    while (*s >= '0' && *s <= '9') { v = v * 10 + (*s - '0'); ++s; }
    return v;
}

static int append_str(char* out, int at, int cap, const char* s) {
    while (*s && at + 1 < cap) out[at++] = *s++;
    return at;
}

static int append_ll(char* out, int at, int cap, long long v) {
    char tmp[24];
    int n = 0;
    unsigned long long u = v < 0 ? (unsigned long long)(-v) : (unsigned long long)v;
    if (v < 0) { if (at + 1 < cap) out[at++] = '-'; }
    do { tmp[n++] = (char)('0' + (u % 10)); u /= 10; } while (u > 0);
    while (n > 0 && at + 1 < cap) out[at++] = tmp[--n];
    return at;
}

static void write_metrics(const char* path, long long read_us, long long write_us, long long total_us,
                          long long now_ms, int bytes_read, int bytes_written, int timeout_ms) {
    if (!path || !path[0]) return;
    wchar_t wp[1024];
    int wl = MultiByteToWideChar(CP_UTF8, 0, path, -1, wp, 1024);
    if (wl <= 0) return;
    char text[512];
    int at = 0;
    at = append_str(text, at, (int)sizeof(text), "read_us="); at = append_ll(text, at, (int)sizeof(text), read_us);
    at = append_str(text, at, (int)sizeof(text), " write_us="); at = append_ll(text, at, (int)sizeof(text), write_us);
    at = append_str(text, at, (int)sizeof(text), " total_us="); at = append_ll(text, at, (int)sizeof(text), total_us);
    at = append_str(text, at, (int)sizeof(text), " now_ms="); at = append_ll(text, at, (int)sizeof(text), now_ms);
    at = append_str(text, at, (int)sizeof(text), " bytes_read="); at = append_ll(text, at, (int)sizeof(text), bytes_read);
    at = append_str(text, at, (int)sizeof(text), " bytes_written="); at = append_ll(text, at, (int)sizeof(text), bytes_written);
    at = append_str(text, at, (int)sizeof(text), " timeout_ms="); at = append_ll(text, at, (int)sizeof(text), timeout_ms);
    at = append_str(text, at, (int)sizeof(text), "\n");
    HANDLE h = CreateFileW(wp, GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD wrote = 0;
    WriteFile(h, text, (DWORD)at, &wrote, nullptr);
    CloseHandle(h);
}

int main(int argc, char** argv) {
    LARGE_INTEGER freq, t0, t1, t2, t3;
    QueryPerformanceFrequency(&freq);
    QueryPerformanceCounter(&t0);
    const char* metrics_path = argc > 1 ? argv[1] : "";
    const int timeout_ms = argc > 2 ? parse_int(argv[2]) : 120;

    const int32_t n = tb_sl_read_stdin(g_buf, sizeof(g_buf), timeout_ms);
    QueryPerformanceCounter(&t1);
    int32_t w = 0;
    if (n > 0) w = tb_sl_write_stdout(g_buf, (size_t)n);
    QueryPerformanceCounter(&t2);
    const int64_t now_ms = tb_sl_now_ms();
    QueryPerformanceCounter(&t3);

    const long long rd = (t1.QuadPart - t0.QuadPart) * 1000000LL / freq.QuadPart;
    const long long wr = (t2.QuadPart - t1.QuadPart) * 1000000LL / freq.QuadPart;
    const long long tot = (t2.QuadPart - t0.QuadPart) * 1000000LL / freq.QuadPart;
    (void)t3;
    write_metrics(metrics_path, rd, wr, tot, (long long)now_ms, (int)n, (int)w, timeout_ms);
    return 0;
}
"""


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
    probe_src = os.path.join(tmpdir, "statusline_probe.cpp")
    with open(probe_src, "w", encoding="ascii") as f:
        f.write(PROBE_SRC)
    bat = os.path.join(tmpdir, "build_probe.bat")
    exe = os.path.join(tmpdir, "statusline_probe.exe")
    with open(bat, "w", encoding="ascii") as f:
        f.write("@echo off\r\n")
        f.write(f'call "{vcvars}" >nul 2>&1\r\n')
        # Same link model as Tidebar: no msvcprt, static libvcruntime (M0 zero-VC-imports gate).
        f.write(f'cl /nologo /std:c++20 /O2 /DNDEBUG /utf-8 "{probe_src}" "{HOST_SRC}" '
                f'/Fe:"{exe}" /Fo:"{tmpdir}\\\\" '
                f'/link /NODEFAULTLIB:msvcprt /NODEFAULTLIB:msvcprt.lib /NODEFAULTLIB:vcruntime '
                f'/NODEFAULTLIB:vcruntime.lib /DEFAULTLIB:libvcruntime.lib user32.lib\r\n')
    log("[build] cl /std:c++20 /O2 /DNDEBUG /utf-8 probe.cpp win\\statusline_host.cpp /link "
        "/NODEFAULTLIB:msvcprt /NODEFAULTLIB:vcruntime /DEFAULTLIB:libvcruntime.lib")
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


def pe_imports(path):
    data = open(path, "rb").read()
    if data[:2] != b"MZ":
        return []
    e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
    if data[e_lfanew:e_lfanew + 4] != b"PE\0\0":
        return []
    coff = e_lfanew + 4
    num_sections = struct.unpack_from("<H", data, coff + 2)[0]
    opt_size = struct.unpack_from("<H", data, coff + 16)[0]
    opt = coff + 20
    magic = struct.unpack_from("<H", data, opt)[0]
    if magic == 0x20B:
        dd_off = opt + 112
    else:
        dd_off = opt + 96
    imp_rva, imp_size = struct.unpack_from("<II", data, dd_off + 8)  # data directory 1 = import table
    sec_off = opt + opt_size
    sections = []
    for i in range(num_sections):
        s = sec_off + i * 40
        vsize, vaddr, rawsize, rawptr = struct.unpack_from("<IIII", data, s + 8)
        sections.append((vaddr, vsize, rawptr, rawsize))

    def rva_to_off(rva):
        for vaddr, vsize, rawptr, rawsize in sections:
            span = vsize if vsize > rawsize else rawsize
            if vaddr <= rva < vaddr + span:
                off = rawptr + (rva - vaddr)
                if 0 <= off < len(data):
                    return off
        return None

    if imp_rva == 0:
        return []
    off = rva_to_off(imp_rva)
    if off is None:
        return []
    names = []
    for _ in range(256):
        if off + 20 > len(data):
            break
        ilt, ts, fwd, name_rva, iat = struct.unpack_from("<IIIII", data, off)
        if ilt == 0 and ts == 0 and fwd == 0 and name_rva == 0 and iat == 0:
            break
        no = rva_to_off(name_rva)
        if no is None:
            break
        end = data.find(b"\0", no)
        if end < 0:
            break
        names.append(data[no:end].decode("ascii", "replace"))
        off += 20
    return names


def parse_metrics(path):
    out = {}
    if not os.path.exists(path):
        return out
    txt = open(path, "r", encoding="utf-8", errors="replace").read()
    for part in txt.split():
        if "=" in part:
            k, v = part.split("=", 1)
            try:
                out[k] = int(v)
            except Exception:
                out[k] = v
    return out


def make_payload(n_bytes_target=2200):
    """Realistic Claude Code statusLine JSON (~2 KB, UTF-8 Chinese labels) similar to
    ai_usage.blood's statusline fixture."""
    doc = {
        "hook_event_name": "Status",
        "session_id": "5f0c8c2e-9a2b-4a4e-9f61-7d2a1b3c4d5e",
        "transcript_path": "C:/Users/demo/.claude/projects/demo/5f0c8c2e.jsonl",
        "cwd": "C:/Users/demo/projects/demo",
        "model": {"id": "claude-opus-4-1", "display_name": "Opus 4.1", "标签": "主模型"},
        "workspace": {"current_dir": "C:/Users/demo/projects/demo", "project_dir": "C:/Users/demo/projects/demo", "说明": "工作区"},
        "version": "1.0.80",
        "output_style": {"name": "default"},
        "cost": {"total_cost_usd": 0.4231, "total_duration_ms": 392000, "total_api_duration_ms": 214000,
                 "total_lines_added": 42, "total_lines_removed": 7, "备注": "本次会话"},
        "context_window": {"total_input_tokens": 128400, "total_output_tokens": 18200,
                           "context_window_size": 200000, "used_percentage": 64, "剩余": "36%"},
        "rate_limits": {
            "five_hour": {"used_percentage": 23.4, "resets_at": 1738425600, "标签": "5小时窗口"},
            "seven_day": {"used_percentage": 41.2, "resets_at": 1738857600, "标签": "周窗口"},
        },
    }
    raw = json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8")
    # pad with a harmless metadata field until we reach the requested size
    extra = 0
    while len(raw) < n_bytes_target:
        doc[f"meta_{extra}"] = "状态行示例数据-" + ("x" * 40)
        extra += 1
        raw = json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8")
    return raw


def run_echo(exe, tmpdir, payload, timeout_ms=120, split=None, hold_open=False):
    metrics = os.path.join(tmpdir, "metrics.txt")
    if os.path.exists(metrics):
        os.remove(metrics)
    t0 = time.perf_counter()
    p = subprocess.Popen([exe, metrics, str(timeout_ms)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE)
    if split is not None:
        a, b = split
        try:
            p.stdin.write(a)
            p.stdin.flush()
            time.sleep(0.005)
            p.stdin.write(b)
            p.stdin.flush()
            p.stdin.close()
        except Exception:
            pass
    elif hold_open:
        # leave stdin open without writing (timeout path)
        pass
    else:
        try:
            p.stdin.write(payload)
            p.stdin.flush()
            p.stdin.close()
        except Exception:
            pass
    out = p.stdout.read()
    err = p.stderr.read()
    rc = p.wait(timeout=2.0)
    wall = time.perf_counter() - t0
    if hold_open:
        try:
            p.stdin.close()
        except Exception:
            pass
    return rc, out, err, wall, parse_metrics(metrics)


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
    log("Tidebar --statusline native helper verification (PRD F-01 / M7)")
    log("================================================================")
    log("date      : " + datetime.datetime.now().isoformat(timespec="seconds"))
    log("machine   : " + platform.platform())
    log("repo      : " + ROOT)
    log("mode      : PROBE (win/statusline_host.cpp + embedded mini main; never tidebar.exe)")
    log("")

    # Static audit of the host TU.
    with open(HOST_SRC, "r", encoding="utf-8") as fh:
        src = fh.read()
    check("win/statusline_host.cpp does not include native.h", '#include "native.h"' not in src)
    heavies = ["std::string", "std::vector", "std::wstring", "std::to_wstring", "std::stoi", "<string>",
               "<vector>", "<locale>", "<cstdio>", "<iostream>"]
    bad = [h for h in heavies if h in src]
    check("win/statusline_host.cpp is pure Win32 (no STL/locale/stdio)", not bad, ",".join(bad))
    exports = ["tb_sl_now_ms", "tb_sl_read_stdin", "tb_sl_write_stdout"]
    missing = [e for e in exports if ("__declspec(dllexport)" not in src or (e + "(") not in src)]
    check("win/statusline_host.cpp exports tb_sl_now_ms / tb_sl_read_stdin / tb_sl_write_stdout",
          not missing, ",".join(missing))
    check("win/statusline_host.cpp uses PeekNamedPipe + bounded poll (never blocks on a TTY)",
          "PeekNamedPipe" in src and "FILE_TYPE_CHAR" in src and "Sleep(kPollStepMs)" in src)
    log("")

    tmpdir = tempfile.mkdtemp(prefix="tidebar-sld-")
    try:
        log("[build] probe + win/statusline_host.cpp (static CRT, no msvcprt)")
        exe, err = build_probe(tmpdir)
        if not check("build probe with /NODEFAULTLIB:msvcprt + libvcruntime", exe is not None,
                     "" if exe else err[:400]):
            return finish(0 if False else 1)
        log("")

        # PE import table: must not pull any MSVC runtime DLL.
        imports = pe_imports(exe)
        log("  PE imports: " + ", ".join(imports))
        forbidden = [d for d in imports if d.lower().startswith(("vcruntime140", "msvcp140", "msvcr"))]
        check("probe PE import table has zero VCRUNTIME140*/MSVCP140*/MSVCR* DLLs", len(forbidden) == 0, forbidden)
        check("probe imports only inbox system DLLs (kernel32/user32/ucrt)", all(
            d.lower().startswith(("kernel32", "kernelbase", "user32", "api-ms-win-", "ucrtbase", "ntdll"))
            for d in imports), imports)
        log("")

        # 1) Typical ~2 KB UTF-8 payload: latency + byte-exact echo (length + SHA-256).
        payload = make_payload(2200)
        log(f"[pipe] typical statusline JSON: {len(payload)} bytes, sha256={hashlib.sha256(payload).hexdigest()[:16]}...")
        rc, out, err, wall, m = run_echo(exe, tmpdir, payload)
        log(f"  rc={rc} wall={wall * 1000:.1f}ms metrics={m}")
        check("typical payload: probe exits 0", rc == 0, f"rc={rc}")
        check("typical payload: stdout bytes == stdin bytes (length)",
              len(out) == len(payload) and m.get("bytes_read") == len(payload) and m.get("bytes_written") == len(payload),
              f"in={len(payload)} out={len(out)} read={m.get('bytes_read')} wrote={m.get('bytes_written')}")
        check("typical payload: SHA-256 of stdout equals stdin (写入字节数/哈希一致)",
              hashlib.sha256(out).hexdigest() == hashlib.sha256(payload).hexdigest(),
              hashlib.sha256(out).hexdigest()[:24])
        total_us = int(m.get("total_us", 10 ** 9))
        check("typical payload: in-process read+write < 200 ms (PRD budget < 500 ms)",
              total_us < 200000 and wall < 0.5, f"total_us={total_us} wall_ms={wall * 1000:.1f}")
        log("")

        # 2) Large payload split across two writes 5 ms apart: aggregation + hash equality.
        big = make_payload(48000)
        half = len(big) // 2
        log(f"[pipe] split payload: {len(big)} bytes in two chunks 5 ms apart")
        rc2, out2, err2, wall2, m2 = run_echo(exe, tmpdir, b"", split=(big[:half], big[half:]))
        log(f"  rc={rc2} wall={wall2 * 1000:.1f}ms metrics={m2}")
        check("split payload: collected both chunks and exited 0",
              rc2 == 0 and len(out2) == len(big) and m2.get("bytes_read") == len(big),
              f"in={len(big)} out={len(out2)} read={m2.get('bytes_read')}")
        check("split payload: SHA-256 equal", hashlib.sha256(out2).hexdigest() == hashlib.sha256(big).hexdigest())
        check("split payload: in-process time < 200 ms", int(m2.get("total_us", 10 ** 9)) < 200000,
              f"total_us={m2.get('total_us')}")
        log("")

        # 3) EOF without input: closed empty pipe must not hang.
        metrics3 = os.path.join(tmpdir, "metrics_eof.txt")
        if os.path.exists(metrics3):
            os.remove(metrics3)
        t0 = time.perf_counter()
        p = subprocess.Popen([exe, metrics3, "120"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        p.stdin.close()  # no bytes ever written, EOF immediately
        out3 = p.stdout.read()
        rc3 = p.wait(timeout=1.0)
        wall3 = time.perf_counter() - t0
        m3 = parse_metrics(metrics3)
        log(f"[eof] closed empty stdin pipe: rc={rc3} wall={wall3 * 1000:.1f}ms metrics={m3}")
        check("closed empty stdin: exit 0 and no stdout", rc3 == 0 and out3 == b"", f"rc={rc3} out={out3!r}")
        check("closed empty stdin: in-process read returns immediately (< 20 ms)",
              int(m3.get("read_us", 10 ** 9)) < 20000, f"read_us={m3.get('read_us')}")
        check("closed empty stdin: process returns within 120 ms", wall3 < 0.120, f"wall_ms={wall3 * 1000:.1f}")
        log("")

        # 4) stdin = DEVNULL (no TTY / no handle): immediate EOF.
        metrics4 = os.path.join(tmpdir, "metrics_devnull.txt")
        if os.path.exists(metrics4):
            os.remove(metrics4)
        t0 = time.perf_counter()
        p = subprocess.Popen([exe, metrics4, "120"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out4 = p.stdout.read()
        rc4 = p.wait(timeout=1.0)
        wall4 = time.perf_counter() - t0
        m4 = parse_metrics(metrics4)
        log(f"[eof] stdin=DEVNULL: rc={rc4} wall={wall4 * 1000:.1f}ms metrics={m4}")
        check("stdin=DEVNULL: exit 0, no broadcast, fast return",
              rc4 == 0 and out4 == b"" and int(m4.get("read_us", 10 ** 9)) < 50000 and wall4 < 0.5,
              f"rc={rc4} out={out4!r} read_us={m4.get('read_us')} wall_ms={wall4 * 1000:.1f}")
        log("")

        # 5) Open pipe that never receives data: bounded timeout (~120 ms), never hangs.
        metrics5 = os.path.join(tmpdir, "metrics_timeout.txt")
        if os.path.exists(metrics5):
            os.remove(metrics5)
        t0 = time.perf_counter()
        p = subprocess.Popen([exe, metrics5, "120"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out5 = p.stdout.read()
        rc5 = p.wait(timeout=2.0)
        wall5 = time.perf_counter() - t0
        m5 = parse_metrics(metrics5)
        try:
            p.stdin.close()
        except Exception:
            pass
        log(f"[timeout] open silent pipe: rc={rc5} wall={wall5 * 1000:.1f}ms metrics={m5}")
        check("silent open pipe: bounded timeout returns 0 bytes with exit 0",
              rc5 == 0 and out5 == b"" and m5.get("bytes_read") == 0, f"rc={rc5} read={m5.get('bytes_read')}")
        check("silent open pipe: returns near the 120 ms budget (never hangs)",
              int(m5.get("read_us", 0)) >= 100000 and int(m5.get("read_us", 0)) < 400000 and wall5 < 0.8,
              f"read_us={m5.get('read_us')} wall_ms={wall5 * 1000:.1f}")
        log("")

        # 6) Large-pipe exact echo sanity on a 1 MB cap boundary (still well under 200 ms).
        metrics6 = os.path.join(tmpdir, "metrics_cap.txt")
        if os.path.exists(metrics6):
            os.remove(metrics6)
        big2 = b"{" + b"a" * (200 * 1024) + b"}"
        rc6, out6, err6, wall6, m6 = run_echo(exe, tmpdir, big2, timeout_ms=120)
        log(f"[pipe] 200 KB payload: rc={rc6} wall={wall6 * 1000:.1f}ms metrics={m6}")
        check("200 KB payload: byte-identical echo", rc6 == 0 and out6 == big2
              and hashlib.sha256(out6).hexdigest() == hashlib.sha256(big2).hexdigest(),
              f"in={len(big2)} out={len(out6)}")
        check("200 KB payload: in-process time < 200 ms", int(m6.get("total_us", 10 ** 9)) < 200000,
              f"total_us={m6.get('total_us')}")
    finally:
        try:
            shutil.rmtree(tmpdir, ignore_errors=True)
        except Exception:
            pass

    failed = [x for x in RESULTS if not x[1]]
    return finish(0 if not failed else 1)


if __name__ == "__main__":
    sys.exit(main())
