#!/usr/bin/env python3
"""Black-box gate for PRD M7 / F-01(3): `tidebar.exe --statusline` fast path.

PRD M7 wording enforced here:
  "`--statusline` 500ms 超时预算内返回（实测 < 200ms）且写入字节数/哈希一致；无 TTY stdin
   EOF 不挂死"

What it does (never starts the GUI / never touches the user's real %APPDATA%):
  * runs `--exe --statusline` with a throw-away environment where APPDATA and LOCALAPPDATA point
    into a fresh temp directory, so the cache (%APPDATA%\\Tidebar\\statusline-usage.json) is
    isolated; the real user cache is snapshotted before/after and must stay untouched;
  * 5x typical Claude Code statusline JSON (~2 KB, UTF-8 Chinese labels): every run exits 0,
    prints the compact status line, and the cache bytes equal the stdin bytes (length +
    SHA-256); latency gate: max < 500 ms AND median < 200 ms (min/median/max recorded);
  * large payload (~48 KB; the Blood fast path reads into a 64 KiB buffer, so 48 KB is the
    supported end-to-end size): byte/hash-identical cache within 500 ms;
  * oversize payload (> 64 KiB with the usage keys past the truncation point): exits 0,
    no crash, good cache NOT overwritten (safe degradation);
  * bad / unrelated JSON never overwrites a good cache;
  * EOF never hangs: empty stdin (closed immediately) and stdin=DEVNULL both exit within 1 s;
  * concurrent runs (separate APPDATA and shared APPDATA) all exit 0 with valid caches
    (shared APPDATA exercises the atomic cache write: the final file is one complete payload);
  * the target exe's PE import table has zero VCRUNTIME140* / MSVCP140* / MSVCR* DLLs
    (M0 zero-VC-runtime gate stays green);
  * no Tidebar main window appears (FindWindowW("TidebarGlassWnd", "Tidebar") stays 0 when it
    was 0 before the run).

CLI:  python tools/verify-m7-statusline-gate.py [--exe PATH] [--report PATH]
      python tools/verify-m7-statusline-gate.py --selftest
Defaults: --exe <repo>/dist/tidebar.exe, --report <repo>/docs/verify/m7-statusline-report.json.
Exit code 0 only when every check passes.
"""
import argparse
import ctypes
import datetime
import hashlib
import json
import os
import platform
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_EXE = os.path.join(ROOT, "dist", "tidebar.exe")
DEFAULT_REPORT = os.path.join(ROOT, "docs", "verify", "m7-statusline-report.json")

WINDOW_CLASS = "TidebarGlassWnd"
WINDOW_TITLE = "Tidebar"
EXPECTED_LINE = "Claude · 5h:23% 周:41%"
RUNS = 5
TYPICAL_TARGET = 2200
LARGE_TARGET = 48000     # < 64 KiB fast-path read buffer (statusline_fast uses 65536 bytes)
OVERSIZE_TARGET = 80000  # > 64 KiB buffer; usage keys placed past the truncation point

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


# ---------------------------------------------------------------------------
# Pure helpers (also covered by --selftest)
# ---------------------------------------------------------------------------

def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def strip_trailing_nuls(raw):
    """S4c cache rule: the cache stores the raw stdin bytes with trailing NUL padding removed."""
    end = len(raw)
    while end > 0 and raw[end - 1] == 0:
        end -= 1
    return raw[:end]


def expected_cache_bytes(raw):
    return strip_trailing_nuls(raw)


def latency_stats(walls):
    """Latency verdicts for a list of wall-clock samples in ms.

    PRD M7 budget: every run < 500 ms; measured target < 200 ms encoded as the median gate
    (individual runs may jitter above 200 ms on a loaded machine; max must stay < 500 ms)."""
    if not walls:
        return {
            "n": 0, "min_ms": None, "median_ms": None, "max_ms": None,
            "under_500": False, "median_under_200": False, "median_under_300": False,
            "gate_ok": False,
        }
    min_ms = min(walls)
    max_ms = max(walls)
    med_ms = statistics.median(walls)
    under_500 = max_ms < 500.0
    med_200 = med_ms < 200.0
    return {
        "n": len(walls),
        "min_ms": round(min_ms, 1),
        "median_ms": round(med_ms, 1),
        "max_ms": round(max_ms, 1),
        "under_500": under_500,
        "median_under_200": med_200,
        "median_under_300": med_ms < 300.0,
        "gate_ok": bool(under_500 and med_200),
    }


def _statusline_doc(five, week):
    return {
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
            "five_hour": {"used_percentage": five, "resets_at": 1738425600, "标签": "5小时窗口"},
            "seven_day": {"used_percentage": week, "resets_at": 1738857600, "标签": "周窗口"},
        },
    }


def build_payload(target_bytes=TYPICAL_TARGET, five=23.4, week=41.2):
    """Realistic Claude Code statusLine JSON (same schema as src/statusline.blood's fixture),
    padded with harmless metadata fields until >= target_bytes UTF-8 bytes."""
    doc = _statusline_doc(five, week)
    raw = json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8")
    k = 0
    while len(raw) < target_bytes:
        doc["meta_%d" % k] = "状态行示例数据-" + ("x" * 40)
        k += 1
        raw = json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8")
    return raw


def build_oversize_payload(target_bytes=OVERSIZE_TARGET):
    """A JSON object whose usage keys sit AFTER the 64 KiB fast-path buffer, so the truncated
    prefix is not parseable usage data -> the fast path must leave the cache untouched."""
    pad = "x" * (target_bytes - 200)
    doc = {"pad": pad, "rate_limits": {"five_hour": {"used_percentage": 55}, "seven_day": {"used_percentage": 66}}}
    raw = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    return raw


def make_temp_env(root):
    appdata = os.path.join(root, "appdata")
    localappdata = os.path.join(root, "localappdata")
    os.makedirs(appdata, exist_ok=True)
    os.makedirs(localappdata, exist_ok=True)
    env = dict(os.environ)
    env["APPDATA"] = appdata
    env["LOCALAPPDATA"] = localappdata
    return env, appdata


def cache_path_for_appdata(appdata):
    return os.path.join(appdata, "Tidebar", "statusline-usage.json")


def snapshot_file(path):
    if not path or not os.path.exists(path):
        return {"exists": False, "size": 0, "sha256": ""}
    data = open(path, "rb").read()
    return {"exists": True, "size": len(data), "sha256": sha256_hex(data)}


# ---- Minimal PE import-table reader (same logic as tools/verify-statusline.py / m0_gate) ----

def pe_imports_bytes(data):
    if len(data) < 0x40 or data[:2] != b"MZ":
        return []
    e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
    if e_lfanew + 24 > len(data) or data[e_lfanew:e_lfanew + 4] != b"PE\0\0":
        return []
    coff = e_lfanew + 4
    num_sections = struct.unpack_from("<H", data, coff + 2)[0]
    opt_size = struct.unpack_from("<H", data, coff + 16)[0]
    opt = coff + 20
    if opt + 2 > len(data):
        return []
    magic = struct.unpack_from("<H", data, opt)[0]
    dd_off = opt + (112 if magic == 0x20B else 96)
    if dd_off + 16 > len(data):
        return []
    imp_rva, imp_size = struct.unpack_from("<II", data, dd_off + 8)
    sec_off = opt + opt_size
    sections = []
    for i in range(num_sections):
        s = sec_off + i * 40
        if s + 40 > len(data):
            break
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


def pe_imports(path):
    try:
        with open(path, "rb") as f:
            return pe_imports_bytes(f.read())
    except Exception:
        return []


def forbidden_vc_imports(dlls):
    return [d for d in dlls if d.lower().startswith(("vcruntime140", "msvcp140", "msvcr"))]


def find_tidebar_window():
    """HWND of the Tidebar bar window if present (0 when absent); None if the query failed."""
    try:
        hwnd = ctypes.windll.user32.FindWindowW(WINDOW_CLASS, WINDOW_TITLE)
        return int(hwnd) if hwnd else 0
    except Exception:
        return None


def real_user_cache_path():
    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return ""
    return cache_path_for_appdata(appdata)


# ---- Gate runner ----

class Gate:
    def __init__(self, verbose=True):
        self.checks = []
        self.verbose = verbose

    def check(self, name, ok, detail=""):
        self.checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})
        if self.verbose:
            try:
                print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""), flush=True)
            except Exception:
                print(("PASS " if ok else "FAIL ") + name, flush=True)
        return bool(ok)

    def passed(self):
        return sum(1 for c in self.checks if c["ok"])

    def failed(self):
        return sum(1 for c in self.checks if not c["ok"])


def run_statusline(exe, env, input_bytes=None, timeout=1.0, devnull=False):
    """Run `exe --statusline` once; returns rc/out/err/wall_ms/timeout (never raises)."""
    t0 = time.perf_counter()
    kwargs = {"capture_output": True, "timeout": timeout, "env": env}
    if devnull:
        kwargs["stdin"] = subprocess.DEVNULL
    else:
        kwargs["input"] = b"" if input_bytes is None else input_bytes
    try:
        r = subprocess.run([exe, "--statusline"], **kwargs)
        return {
            "rc": r.returncode,
            "out": r.stdout,
            "err": r.stderr,
            "wall_ms": (time.perf_counter() - t0) * 1000.0,
            "timeout": False,
        }
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or b""
        err = exc.stderr or b""
        return {
            "rc": None,
            "out": out,
            "err": err,
            "wall_ms": (time.perf_counter() - t0) * 1000.0,
            "timeout": True,
        }


# ---------------------------------------------------------------------------
# --selftest (pure Python; never runs an external exe)
# ---------------------------------------------------------------------------

def build_minimal_pe_with_import(dll_name):
    """Tiny synthetic PE32+ image with one section and one import descriptor naming dll_name."""
    name_bytes = dll_name.encode("ascii") + b"\0"
    # Layout: DOS hdr (0x40) | PE sig+COFF (24) | optional hdr (240) | section hdr (40)
    #         -> file offsets: headers 0x200, section raw 0x400 (0x1000 bytes)
    e_lfanew = 0x80
    opt_size = 240
    sec_off = e_lfanew + 24 + opt_size
    raw_ptr = 0x400
    sec_rva = 0x1000
    sec_raw = 0x1000
    # Section content:
    #   0x000: import descriptor for KERNEL32-like dll (20 bytes)
    #   0x020: descriptor terminator (20 zero bytes)
    #   0x040: DLL name
    #   0x080: ILT with one thunk then 0
    #   0x0A0: IAT same
    content = bytearray(sec_raw)
    content[0x40:0x40 + len(name_bytes)] = name_bytes
    struct.pack_into("<IIIII", content, 0x00, sec_rva + 0x80, 0, 0, sec_rva + 0x40, sec_rva + 0xA0)
    struct.pack_into("<Q", content, 0x80, 0x1000)  # one hint/name thunk (value unused by parser)
    struct.pack_into("<Q", content, 0xA0, 0x1000)

    img = bytearray(raw_ptr + sec_raw)
    img[0:2] = b"MZ"
    struct.pack_into("<I", img, 0x3C, e_lfanew)
    img[e_lfanew:e_lfanew + 4] = b"PE\0\0"
    coff = e_lfanew + 4
    struct.pack_into("<HHIIIHH", img, coff, 0x8664, 1, 0, 0, 0, opt_size, 0x0022)
    opt = coff + 20
    struct.pack_into("<H", img, opt, 0x20B)  # PE32+
    dd_off = opt + 112
    struct.pack_into("<II", img, dd_off + 8, sec_rva + 0x00, 20)  # import dir -> rva 0x1000
    # section header
    img[sec_off:sec_off + 8] = b".rdata\0\0"
    struct.pack_into("<IIII", img, sec_off + 8, sec_raw, sec_rva, sec_raw, raw_ptr)
    struct.pack_into("<I", img, sec_off + 36, 0x40000040)
    img[raw_ptr:raw_ptr + sec_raw] = content
    return bytes(img)


def selftest():
    g = Gate()
    # hashing / cache rule helpers
    g.check("sha256 helper matches hashlib", sha256_hex(b"abc") == hashlib.sha256(b"abc").hexdigest())
    g.check("expected_cache_bytes trims only trailing NULs", expected_cache_bytes(b'{"a":1}\x00\x00') == b'{"a":1}')
    g.check("expected_cache_bytes keeps a trailing newline (byte-identical payload)",
            expected_cache_bytes(b'{"a":1}\n') == b'{"a":1}\n')
    g.check("expected_cache_bytes keeps the payload untouched", expected_cache_bytes(b'{"rate_limits":{}}') == b'{"rate_limits":{}}')

    # latency verdict rules
    ok_stats = latency_stats([140.0, 120.0, 160.0, 150.0, 130.0])
    g.check("latency: warm 120-160ms passes gate", ok_stats["gate_ok"] and ok_stats["median_under_200"]
            and ok_stats["under_500"] and ok_stats["median_ms"] == 140.0, ok_stats)
    bad_max = latency_stats([100.0, 100.0, 100.0, 100.0, 501.0])
    g.check("latency: any run >= 500ms fails the gate", (not bad_max["gate_ok"]) and (not bad_max["under_500"]), bad_max)
    bad_med = latency_stats([210.0, 220.0, 230.0, 240.0, 250.0])
    g.check("latency: median >= 200ms fails the gate even under 500ms max",
            (not bad_med["gate_ok"]) and bad_med["under_500"] and (not bad_med["median_under_200"]), bad_med)
    four = latency_stats([100.0, 400.0, 150.0, 160.0, 120.0])
    g.check("latency: single jitter above 200ms keeps median gate green", four["gate_ok"] and four["median_ms"] == 150.0
            and four["max_ms"] == 400.0, four)
    empty = latency_stats([])
    g.check("latency: empty samples never pass", not empty["gate_ok"] and empty["n"] == 0)

    # payload builders
    p = build_payload(TYPICAL_TARGET)
    doc = json.loads(p.decode("utf-8"))
    g.check("typical payload >= target bytes and valid UTF-8 JSON", len(p) >= TYPICAL_TARGET)
    g.check("typical payload carries the 5h/week rate_limits schema",
            doc["rate_limits"]["five_hour"]["used_percentage"] == 23.4
            and doc["rate_limits"]["seven_day"]["used_percentage"] == 41.2)
    g.check("typical payload has Chinese labels (UTF-8)", "主模型" in doc["model"]["标签"])
    g.check("typical payload summary maps to the expected status line",
            "5h:23%" in EXPECTED_LINE and "周:41%" in EXPECTED_LINE)
    big = build_payload(LARGE_TARGET)
    g.check("large payload fits the 64 KiB fast-path buffer", LARGE_TARGET <= len(big) < 65536, len(big))
    over = build_oversize_payload(OVERSIZE_TARGET)
    g.check("oversize payload exceeds the 64 KiB buffer and hides usage keys past it",
            len(over) > 65536 and b"rate_limits" not in over[:65536])
    alt = build_payload(500, five=11.0, week=22.0)
    g.check("alternate payload varies the summary inputs",
            json.loads(alt.decode("utf-8"))["rate_limits"]["five_hour"]["used_percentage"] == 11.0)

    # env isolation helper
    tmp = tempfile.mkdtemp(prefix="sl-selftest-")
    try:
        saved = dict(os.environ)
        env, appdata = make_temp_env(tmp)
        g.check("temp env redirects APPDATA and LOCALAPPDATA into the temp root",
                env["APPDATA"] == appdata and env["LOCALAPPDATA"] == os.path.join(tmp, "localappdata")
                and os.path.isdir(appdata) and os.path.isdir(env["LOCALAPPDATA"]))
        g.check("temp env does not mutate os.environ", dict(os.environ) == saved)
        g.check("temp cache path lives under the redirected APPDATA",
                cache_path_for_appdata(appdata).startswith(tmp) and cache_path_for_appdata(appdata).endswith("statusline-usage.json"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # PE parser helper on a synthetic image
    pe = build_minimal_pe_with_import("KERNEL32.dll")
    g.check("PE import parser reads a synthetic KERNEL32.dll import", pe_imports_bytes(pe) == ["KERNEL32.dll"], pe_imports_bytes(pe))
    pe_bad = build_minimal_pe_with_import("VCRUNTIME140.dll")
    g.check("forbidden_vc_imports flags VCRUNTIME140.dll and MSVCP140.dll",
            forbidden_vc_imports(["KERNEL32.dll", "VCRUNTIME140.dll", "MSVCP140.dll"]) == ["VCRUNTIME140.dll", "MSVCP140.dll"]
            and forbidden_vc_imports(pe_imports_bytes(pe_bad)) == ["VCRUNTIME140.dll"])
    g.check("PE parser survives garbage bytes", pe_imports_bytes(b"not a pe file") == [])

    # default paths are repo-relative
    g.check("default exe is <repo>/dist/tidebar.exe", DEFAULT_EXE.replace("\\", "/").endswith("/dist/tidebar.exe"))
    g.check("default report is docs/verify/m7-statusline-report.json",
            DEFAULT_REPORT.replace("\\", "/").endswith("/docs/verify/m7-statusline-report.json"))

    passed = g.passed()
    failed = g.failed()
    print("SUMMARY %d passed, %d failed (selftest)" % (passed, failed))
    return 0 if failed == 0 else 1


# ---------------------------------------------------------------------------
# Main gate (runs the target exe)
# ---------------------------------------------------------------------------

def write_report(path, report):
    if not path:
        return
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print("REPORT " + path, flush=True)
    except Exception as exc:  # noqa: BLE001
        print("WARNING: could not write report %s: %s" % (path, exc), flush=True)


def run_gate(exe, report_path):
    g = Gate()
    print("Tidebar M7 --statusline black-box gate")
    print("======================================")
    print("date  : " + datetime.datetime.now().isoformat(timespec="seconds"))
    print("machine: " + platform.platform())
    print("exe   : " + exe)
    print("")

    report = {
        "gate": "m7-statusline",
        "prd": "M7 / F-01 --statusline 500ms budget, <200ms measured, written byte/hash equality, no-TTY stdin EOF no hang",
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "exe": exe,
        "checks": [],
    }

    exe_exists = os.path.isfile(exe)
    if not g.check("target exe exists", exe_exists, exe):
        report["checks"] = g.checks
        report["result"] = "FAIL"
        report["passed"] = g.passed()
        report["failed"] = g.failed()
        write_report(report_path, report)
        print("SUMMARY %d passed, %d failed" % (g.passed(), g.failed()))
        return 1

    report["exe_size"] = os.path.getsize(exe)
    try:
        report["exe_sha256"] = sha256_hex(open(exe, "rb").read())
    except Exception:
        report["exe_sha256"] = ""

    # --- PE import table: no MSVC runtime DLLs (M0 zero-VC gate) ---
    imports = pe_imports(exe)
    forbidden = forbidden_vc_imports(imports)
    g.check("PE import table has zero VCRUNTIME140*/MSVCP140*/MSVCR* DLLs", len(forbidden) == 0,
            ("forbidden=" + ",".join(forbidden)) if forbidden else "%d system DLLs" % len(imports))
    report["pe_import_count"] = len(imports)
    report["pe_forbidden"] = forbidden

    # Snapshot the real user cache and Tidebar window before touching anything.
    real_cache = real_user_cache_path()
    real_before = snapshot_file(real_cache)
    win_before = find_tidebar_window()
    print("real user cache: %s (exists=%s)" % (real_cache or "<none>", real_before["exists"]))
    print("Tidebar window before: %s" % win_before)
    print("")

    tmp_root = tempfile.mkdtemp(prefix="tidebar-m7-gate-")
    payload = build_payload(TYPICAL_TARGET)
    want_line = EXPECTED_LINE.encode("utf-8")
    walls = []
    rc_ok = True
    stdout_ok = True
    cache_ok = True
    details = []
    try:
        # ---- 1) typical payload x RUNS ----
        print("[typical] %d runs, %d bytes, sha256=%s" % (RUNS, len(payload), sha256_hex(payload)[:16]))
        env1, appdata1 = make_temp_env(os.path.join(tmp_root, "typical"))
        cache1 = cache_path_for_appdata(appdata1)
        for i in range(RUNS):
            r = run_statusline(exe, env1, input_bytes=payload, timeout=2.0)
            walls.append(r["wall_ms"])
            ok_rc = (not r["timeout"]) and r["rc"] == 0
            ok_out = r["out"] == want_line
            cb = open(cache1, "rb").read() if os.path.exists(cache1) else b""
            exp = expected_cache_bytes(payload)
            ok_cache = (len(cb) == len(exp)) and (sha256_hex(cb) == sha256_hex(exp)) and cb == exp
            if not ok_rc:
                rc_ok = False
            if not ok_out:
                stdout_ok = False
            if not ok_cache:
                cache_ok = False
                details.append("run%d cache=%d exp=%d sha=%s" % (i + 1, len(cb), len(exp), sha256_hex(cb)[:12]))
            print("  run %d: rc=%s wall=%.1fms out=%s cache_bytes=%d" % (
                i + 1, r["rc"], r["wall_ms"], r["out"].decode("utf-8", "replace")[:40], len(cb)))
        g.check("typical payload: all %d runs exit 0 (no timeout)" % RUNS, rc_ok, "")
        g.check("typical payload: stdout is the compact status line on every run",
                stdout_ok, want_line.decode("utf-8"))
        g.check("typical payload: cache bytes == stdin bytes (length + SHA-256) on every run",
                cache_ok, "; ".join(details) if details else "sha=%s" % sha256_hex(payload)[:16])
        stats = latency_stats(walls)
        report["typical_runs"] = {"count": RUNS, "payload_bytes": len(payload), "walls_ms": [round(w, 1) for w in walls]}
        report["latency"] = stats
        g.check("latency gate: max wall < 500 ms AND median wall < 200 ms",
                stats["gate_ok"],
                "min=%.1f median=%.1f max=%.1f ms" % (stats["min_ms"], stats["median_ms"], stats["max_ms"]))
        g.check("m7_median_under_200ms", stats["median_under_200"], "median=%.1f ms" % stats["median_ms"])
        print("")

        # ---- 2) large payload (~48 KB, under the 64 KiB fast-path buffer) ----
        big = build_payload(LARGE_TARGET)
        env2, appdata2 = make_temp_env(os.path.join(tmp_root, "large"))
        cache2 = cache_path_for_appdata(appdata2)
        r2 = run_statusline(exe, env2, input_bytes=big, timeout=2.0)
        cb2 = open(cache2, "rb").read() if os.path.exists(cache2) else b""
        print("[large] %d bytes: rc=%s wall=%.1fms cache_bytes=%d" % (len(big), r2["rc"], r2["wall_ms"], len(cb2)))
        g.check("large payload (~48 KB): exit 0 and stdout status line",
                (not r2["timeout"]) and r2["rc"] == 0 and r2["out"] == want_line,
                "rc=%s out=%r" % (r2["rc"], r2["out"].decode("utf-8", "replace")[:40]))
        g.check("large payload (~48 KB): byte/SHA-256 identical cache",
                cb2 == expected_cache_bytes(big) and sha256_hex(cb2) == sha256_hex(big),
                "cache=%d in=%d sha=%s" % (len(cb2), len(big), sha256_hex(cb2)[:16]))
        g.check("large payload (~48 KB): wall < 500 ms", r2["wall_ms"] < 500.0, "wall=%.1fms" % r2["wall_ms"])
        report["large_payload"] = {"bytes": len(big), "wall_ms": round(r2["wall_ms"], 1), "hash_equal": cb2 == big}
        print("")

        # ---- 3) oversize payload (>64 KiB buffer, usage keys past truncation) -> safe no-op ----
        over = build_oversize_payload(OVERSIZE_TARGET)
        env3, appdata3 = make_temp_env(os.path.join(tmp_root, "oversize"))
        cache3 = cache_path_for_appdata(appdata3)
        # pre-seed a good cache to prove oversize input does not clobber it
        run_statusline(exe, env3, input_bytes=payload, timeout=2.0)
        good_sha = snapshot_file(cache3)["sha256"]
        r3 = run_statusline(exe, env3, input_bytes=over, timeout=2.0)
        after_sha = snapshot_file(cache3)["sha256"]
        print("[oversize] %d bytes: rc=%s wall=%.1fms cache_sha_unchanged=%s" % (len(over), r3["rc"], r3["wall_ms"], after_sha == good_sha))
        g.check("oversize payload (>64 KiB): exits 0 within 500 ms without crashing",
                (not r3["timeout"]) and r3["rc"] == 0 and r3["wall_ms"] < 500.0,
                "rc=%s wall=%.1fms" % (r3["rc"], r3["wall_ms"]))
        g.check("oversize payload: existing good cache left untouched", after_sha == good_sha and good_sha != "")
        print("")

        # ---- 4) bad / unrelated JSON never overwrites a good cache ----
        env4, appdata4 = make_temp_env(os.path.join(tmp_root, "badjson"))
        cache4 = cache_path_for_appdata(appdata4)
        rg = run_statusline(exe, env4, input_bytes=payload, timeout=2.0)
        good_sha4 = snapshot_file(cache4)["sha256"]
        bad_ok = True
        for bad in (b"not a json at all", b'{"unrelated": true}', b"[1, 2, 3]"):
            rb = run_statusline(exe, env4, input_bytes=bad, timeout=2.0)
            sha_now = snapshot_file(cache4)["sha256"]
            if rb["timeout"] or rb["rc"] != 0 or rb["out"] != b"" or sha_now != good_sha4:
                bad_ok = False
                print("  bad input %r -> rc=%s out=%r sha_changed=%s" % (bad, rb["rc"], rb["out"], sha_now != good_sha4))
        print("[badjson] good sha=%s preserved across junk inputs" % good_sha4[:16])
        g.check("bad/unrelated JSON: exit 0, empty stdout, good cache SHA-256 unchanged",
                rg["rc"] == 0 and bad_ok and good_sha4 != "")
        print("")

        # ---- 5) EOF never hangs ----
        env5, appdata5 = make_temp_env(os.path.join(tmp_root, "eof"))
        r_empty = run_statusline(exe, env5, input_bytes=b"", timeout=1.0)
        print("[eof] empty input (stdin closed): rc=%s wall=%.1fms out=%r" % (r_empty["rc"], r_empty["wall_ms"], r_empty["out"]))
        g.check("empty stdin (closed pipe): exits within 1 s (no hang), rc recorded",
                (not r_empty["timeout"]) and r_empty["wall_ms"] < 1000.0 and r_empty["out"] == b"",
                "rc=%s wall=%.1fms" % (r_empty["rc"], r_empty["wall_ms"]))
        r_devnull = run_statusline(exe, env5, timeout=1.0, devnull=True)
        print("[eof] stdin=DEVNULL: rc=%s wall=%.1fms out=%r" % (r_devnull["rc"], r_devnull["wall_ms"], r_devnull["out"]))
        g.check("stdin=DEVNULL (no TTY): exits within 1 s, no hang, no output",
                (not r_devnull["timeout"]) and r_devnull["wall_ms"] < 1000.0 and r_devnull["out"] == b"",
                "rc=%s wall=%.1fms" % (r_devnull["rc"], r_devnull["wall_ms"]))
        g.check("EOF runs exit code is 0", r_empty["rc"] == 0 and r_devnull["rc"] == 0,
                "empty_rc=%s devnull_rc=%s" % (r_empty["rc"], r_devnull["rc"]))
        report["eof"] = {
            "empty_pipe_wall_ms": round(r_empty["wall_ms"], 1), "empty_pipe_rc": r_empty["rc"],
            "devnull_wall_ms": round(r_devnull["wall_ms"], 1), "devnull_rc": r_devnull["rc"],
        }
        print("")

        # ---- 6) concurrent runs ----
        # 6a) separate APPDATA per process
        env_a, app_a = make_temp_env(os.path.join(tmp_root, "conc_a"))
        env_b, app_b = make_temp_env(os.path.join(tmp_root, "conc_b"))
        pa = _spawn(exe, env_a)
        pb = _spawn(exe, env_b)
        t0 = time.perf_counter()
        oa, _ = pa.communicate(payload, timeout=1.5)
        ob, _ = pb.communicate(payload, timeout=1.5)
        conc_wall = (time.perf_counter() - t0) * 1000.0
        ca = snapshot_file(cache_path_for_appdata(app_a))
        cb = snapshot_file(cache_path_for_appdata(app_b))
        print("[concurrent/separate] rc=(%s,%s) wall=%.1fms caches=(%s,%s)" % (pa.returncode, pb.returncode, conc_wall, ca["sha256"][:8], cb["sha256"][:8]))
        g.check("concurrent (separate APPDATA): both exit 0, own stdout, valid cache",
                pa.returncode == 0 and pb.returncode == 0 and oa == want_line and ob == want_line
                and ca["sha256"] == sha256_hex(payload) and cb["sha256"] == sha256_hex(payload))
        # 6b) shared APPDATA (atomic cache write)
        env_s, app_s = make_temp_env(os.path.join(tmp_root, "conc_shared"))
        cache_s = cache_path_for_appdata(app_s)
        payload_b = build_payload(TYPICAL_TARGET, five=11.0, week=22.0)
        want_b = "Claude · 5h:11% 周:22%".encode("utf-8")
        ps1 = _spawn(exe, env_s)
        ps2 = _spawn(exe, env_s)
        os1, _ = ps1.communicate(payload, timeout=1.5)
        os2, _ = ps2.communicate(payload_b, timeout=1.5)
        final = open(cache_s, "rb").read() if os.path.exists(cache_s) else b""
        final_ok = final in (payload, payload_b)
        print("[concurrent/shared] rc=(%s,%s) final_cache=%d atomic=%s" % (ps1.returncode, ps2.returncode, len(final), final_ok))
        g.check("concurrent (shared APPDATA): both exit 0, own stdout, atomic complete cache",
                ps1.returncode == 0 and ps2.returncode == 0 and os1 == want_line and os2 == want_b and final_ok,
                "final=%d bytes matches=%s" % (len(final), final_ok))
        print("")

        # ---- 7) no GUI side effects ----
        win_after = find_tidebar_window()
        window_ok = (win_before != 0) or (win_after == 0)
        g.check("no Tidebar main window created (FindWindowW stays absent)",
                window_ok, "before=%s after=%s%s" % (win_before, win_after, " (pre-existing window, skipped)" if win_before else ""))
        real_after = snapshot_file(real_cache)
        g.check("real user %APPDATA%\\Tidebar\\statusline-usage.json untouched (isolation)",
                real_before == real_after, "exists=%s" % real_after["exists"])
        g.check("temp isolated cache file was actually created at <tmp>\\Tidebar\\statusline-usage.json",
                os.path.exists(cache1) and cache_path_for_appdata(appdata1).startswith(tmp_root))
        report["window_before"] = win_before
        report["window_after"] = win_after
        report["real_cache_touched"] = (real_before != real_after)
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)

    report["checks"] = g.checks
    report["passed"] = g.passed()
    report["failed"] = g.failed()
    report["result"] = "PASS" if g.failed() == 0 else "FAIL"
    write_report(report_path, report)
    print("SUMMARY %d passed, %d failed" % (g.passed(), g.failed()))
    return 0 if g.failed() == 0 else 1


def _spawn(exe, env):
    return subprocess.Popen([exe, "--statusline"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, env=env)


def main(argv=None):
    ap = argparse.ArgumentParser(description="PRD M7 --statusline black-box gate")
    ap.add_argument("--exe", default=DEFAULT_EXE, help="path to tidebar.exe (default: <repo>/dist/tidebar.exe)")
    ap.add_argument("--report", default=DEFAULT_REPORT, help="JSON report path (default: docs/verify/m7-statusline-report.json)")
    ap.add_argument("--selftest", action="store_true", help="run pure-Python helper/arg tests only (no exe)")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    return run_gate(os.path.abspath(args.exe), args.report)


if __name__ == "__main__":
    sys.exit(main())
