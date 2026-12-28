#!/usr/bin/env python3
"""Verification for PRD X-11 (4) / M7: self-update native safety primitives
(win/update_aux.cpp, tb_up_*).

Builds a throw-away console probe in a temp directory (the tiny probe main is written into
that temp directory; nothing is added to the repo) from win/update_aux.cpp + kernel32 only,
then exercises every primitive on FAKE text files inside tempfile.mkdtemp():

  1. SHA-256 NIST vectors (empty, "abc", the 448-bit two-block vector) byte-exact against the
     hard-coded digests and hashlib.sha256; multi-chunk file; Chinese/binary payload; missing
     file -> -1; small output cap / null args -> -1.
  2. copy_new -> stage_ready -> swap -> rollback (simulated crash) -> old exe restored;
     copy_new -> swap -> commit (healthy) -> .old deleted; stale .old / stale .new handling.
  3. Failure atomicity: no .new => swap returns 0 and the original exe bytes are untouched;
     missing/empty source => copy_new returns 0 and no .new is left behind.
  4. Chinese + space directory paths for hash + swap/rollback/commit.
  5. Path guards: exe paths ending .old/.new/.old.exe/.new.exe are rejected; empty path -> 0.
  6. launch_detached is only called with empty / nonexistent paths (must return 0); it is
     NEVER called on a real executable.

Tidebar itself (dist/tidebar.exe) is never touched and never launched. All temp files are
deleted afterwards. Exit code 0 only when every check passed. Log goes to
$TIDEBAR_VERIFY_LOG or %TEMP%/tidebar-verify-update-aux.log.
"""
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "win", "update_aux.cpp")
LOG_PATH = os.environ.get("TIDEBAR_VERIFY_LOG") or os.path.join(
    tempfile.gettempdir(), "tidebar-verify-update-aux.log")

NIST_VECTORS = [
    (b"", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
    (b"abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
    (b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq",
     "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"),
]

PROBE_SRC = r"""
// Throw-away probe main for win/update_aux.cpp (generated into a temp dir by
// tools/verify-update-aux.py). Paths arrive through UTF-16 environment variables so
// Chinese characters and spaces survive regardless of the ANSI code page.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

extern "C" {
int32_t tb_up_sha256_file(uint64_t path_addr, uint64_t path_len, uint8_t* out_hex, size_t cap);
int32_t tb_up_stage_ready(uint64_t exe_addr, uint64_t exe_len);
int32_t tb_up_copy_new(uint64_t src_addr, uint64_t src_len, uint64_t exe_addr, uint64_t exe_len);
int32_t tb_up_swap(uint64_t exe_addr, uint64_t exe_len);
int32_t tb_up_rollback(uint64_t exe_addr, uint64_t exe_len);
int32_t tb_up_commit(uint64_t exe_addr, uint64_t exe_len);
int32_t tb_up_launch_detached(uint64_t exe_addr, uint64_t exe_len);
}

namespace {

std::string env_utf8(const wchar_t* name) {
    wchar_t buf[4096];
    DWORD n = GetEnvironmentVariableW(name, buf, 4096);
    if (n == 0 || n >= 4096) return std::string();
    int need = WideCharToMultiByte(CP_UTF8, 0, buf, static_cast<int>(n), nullptr, 0, nullptr, nullptr);
    if (need <= 0) return std::string();
    std::string s(static_cast<size_t>(need), '\0');
    WideCharToMultiByte(CP_UTF8, 0, buf, static_cast<int>(n), s.data(), need, nullptr, nullptr);
    return s;
}

uint64_t A(const std::string& s) { return static_cast<uint64_t>(reinterpret_cast<uintptr_t>(s.data())); }
uint64_t L(const std::string& s) { return static_cast<uint64_t>(s.size()); }

} // namespace

int main() {
    const std::string cmd = env_utf8(L"TB_UP_CMD");
    const std::string a = env_utf8(L"TB_UP_A");
    const std::string b = env_utf8(L"TB_UP_B");
    if (cmd == "sha") {
        uint8_t hex[96];
        std::memset(hex, 0x7E, sizeof(hex));
        const int32_t rc = tb_up_sha256_file(A(a), L(a), hex, sizeof(hex));
        std::printf("rc=%d hex=%s\n", rc, rc > 0 ? reinterpret_cast<char*>(hex) : "");
        return 0;
    }
    if (cmd == "sha_small") {
        uint8_t hex[64];
        std::memset(hex, 0x7E, sizeof(hex));
        std::printf("rc=%d\n", tb_up_sha256_file(A(a), L(a), hex, sizeof(hex)));
        return 0;
    }
    if (cmd == "sha_null") {
        uint8_t hex[96];
        std::memset(hex, 0x7E, sizeof(hex));
        const int32_t r1 = tb_up_sha256_file(0, 0, hex, sizeof(hex));
        const int32_t r2 = tb_up_sha256_file(A(a), L(a), nullptr, 96);
        const int32_t r3 = tb_up_sha256_file(A(a), L(a), hex, 0);
        std::printf("r1=%d r2=%d r3=%d\n", r1, r2, r3);
        return 0;
    }
    if (cmd == "stage") { std::printf("ret=%d\n", tb_up_stage_ready(A(a), L(a))); return 0; }
    if (cmd == "copy") { std::printf("ret=%d\n", tb_up_copy_new(A(a), L(a), A(b), L(b))); return 0; }
    if (cmd == "swap") { std::printf("ret=%d\n", tb_up_swap(A(a), L(a))); return 0; }
    if (cmd == "rollback") { std::printf("ret=%d\n", tb_up_rollback(A(a), L(a))); return 0; }
    if (cmd == "commit") { std::printf("ret=%d\n", tb_up_commit(A(a), L(a))); return 0; }
    if (cmd == "launch") {
        const int32_t r = a.empty() ? tb_up_launch_detached(0, 0)
                                    : tb_up_launch_detached(A(a), L(a));
        std::printf("ret=%d\n", r);
        return 0;
    }
    if (cmd == "null_exe") {
        std::printf("stage=%d swap=%d rollback=%d commit=%d launch=%d\n",
                    tb_up_stage_ready(0, 0), tb_up_swap(0, 0), tb_up_rollback(0, 0),
                    tb_up_commit(0, 0), tb_up_launch_detached(0, 0));
        return 0;
    }
    return 2;
}
"""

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
        pass


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    log(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))
    return bool(ok)


def find_compiler():
    for name in ("clang++", "g++"):
        p = shutil.which(name)
        if p:
            return ("gnu", p)
    vcvars = os.path.join(
        r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat")
    if os.path.exists(vcvars):
        return ("msvc", vcvars)
    return (None, None)


def build_probe(work_dir):
    kind, tool = find_compiler()
    if kind is None:
        return None, "no clang++/g++ and no MSVC BuildTools vcvars64.bat"
    probe_cpp = os.path.join(work_dir, "probe_update_aux.cpp")
    with open(probe_cpp, "w", encoding="utf-8") as fh:
        fh.write(PROBE_SRC)
    exe = os.path.join(work_dir, "probe_update_aux.exe")
    if kind == "gnu":
        cmd = [
            tool, "-std=c++20", "-O2", "-DNDEBUG", "-DWIN32_LEAN_AND_MEAN",
            "-finput-charset=UTF-8", "-fexec-charset=UTF-8",
            probe_cpp, SRC, "-lkernel32", "-o", exe,
        ]
        log("build: clang++/g++ probe_update_aux.cpp + win/update_aux.cpp -lkernel32")
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=240)
        out = (p.stdout + p.stderr).decode("utf-8", errors="replace").strip()
        if p.returncode != 0:
            return None, out[-1200:]
        return exe, ""
    bat = os.path.join(work_dir, "build_probe.bat")
    with open(bat, "w", encoding="ascii") as fh:
        fh.write("@echo off\r\n")
        fh.write(f'call "{tool}" >nul 2>&1\r\n')
        fh.write(f'cl /nologo /std:c++20 /O2 /EHsc /utf-8 /DWIN32_LEAN_AND_MEAN "{probe_cpp}" "{SRC}" '
                 f'/Fe:"{exe}" /Fo:"{work_dir}\\\\" /link kernel32.lib\r\n')
    log("build: cl /std:c++20 /O2 /EHsc /utf-8 probe_update_aux.cpp win\\update_aux.cpp /link kernel32.lib")
    p = subprocess.run(["cmd", "/c", bat], cwd=ROOT, capture_output=True, timeout=300)
    out = (p.stdout + p.stderr).decode("utf-8", errors="replace").strip()
    if p.returncode != 0 or not os.path.exists(exe):
        return None, out[-1200:]
    return exe, ""


class Probe:
    def __init__(self, exe):
        self.exe = exe

    def call(self, cmd, a="", b=""):
        env = os.environ.copy()
        env["TB_UP_CMD"] = cmd
        env["TB_UP_A"] = a
        env["TB_UP_B"] = b
        p = subprocess.run([self.exe], env=env, capture_output=True, timeout=30)
        out = p.stdout.decode("utf-8", errors="replace").strip()
        kv = {}
        for m in re.finditer(r"([a-z0-9_]+)=([^\s]*)", out):
            kv[m.group(1)] = m.group(2)
        log(f"  probe {cmd}({a!r}, {b!r}) -> {out}")
        return kv


def sha_file_py(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_bytes(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)


def read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


def static_audit():
    src = ""
    if os.path.exists(SRC):
        with open(SRC, "r", encoding="utf-8") as fh:
            src = fh.read()
    ok = check("win/update_aux.cpp exists", len(src) > 0)
    ok = check("TU does not include native.h", 'native.h"' not in src and "native.h>" not in src) and ok
    low = src.lower()
    ok = check("no BCrypt/bcrypt dependency (pure C++ SHA-256)",
               "bcrypt.h" not in low and "bcryptopenalgorithmprovider" not in low
               and "#pragma comment(lib" not in low) and ok
    ok = check("SHA-256 uses FIPS 180-2 initial constants",
               "0x6a09e667" in src and "0x5be0cd19" in src) and ok
    for sym in ("tb_up_sha256_file", "tb_up_stage_ready", "tb_up_copy_new", "tb_up_swap",
                "tb_up_rollback", "tb_up_commit", "tb_up_launch_detached"):
        ok = check("exports " + sym, sym in src) and ok
    ok = check("C ABI boundary catches exceptions", src.count("catch (...)") >= 7) and ok
    ok = check("only kernel32 Win32 APIs (no ShellExecute/CreateProcess in unsafe form)",
               "ShellExecute" not in src and "WinExec" not in src) and ok
    return ok


def main():
    log("Tidebar self-update native primitives verification (PRD X-11 (4) / M7)")
    log("======================================================================")
    log("repo      : " + ROOT)
    log("platform  : " + platform.platform())
    log("mode      : temp-dir fake files only; dist/tidebar.exe is never touched or launched")
    log("")
    log("[static] win/update_aux.cpp")
    static_audit()
    log("")

    work_dir = tempfile.mkdtemp(prefix="tidebar-updaux-")
    try:
        log("[build] probe + win/update_aux.cpp")
        exe, err = build_probe(work_dir)
        if not check("probe builds (kernel32 only)", exe is not None, "" if exe else err[:400]):
            return finish(1)
        log("")
        probe = Probe(exe)

        # ---------------- 1. SHA-256 ----------------
        log("[1] SHA-256: NIST vectors + streaming + Chinese/binary + error paths")
        vec_dir = os.path.join(work_dir, "sha")
        os.makedirs(vec_dir)
        for idx, (data, want) in enumerate(NIST_VECTORS):
            path = os.path.join(vec_dir, f"nist_{idx}.bin")
            write_bytes(path, data)
            kv = probe.call("sha", path)
            got = kv.get("hex", "")
            py = hashlib.sha256(data).hexdigest()
            check(f"NIST vector {idx} matches hard-coded digest and hashlib",
                  kv.get("rc") == "64" and got == want and got == py,
                  f"rc={kv.get('rc')} got={got[:16]}… want={want[:16]}…")

        big = bytes(((i * 37 + 11) % 256) for i in range(200003))  # > 3 x 64 KiB chunks
        p_big = os.path.join(vec_dir, "big.bin")
        write_bytes(p_big, big)
        kv = probe.call("sha", p_big)
        check("multi-chunk 200003-byte file hash matches hashlib",
              kv.get("rc") == "64" and kv.get("hex") == sha_file_py(p_big),
              f"rc={kv.get('rc')} hex={kv.get('hex', '')[:16]}…")

        cjk_zh = "中文目录".encode("utf-8")
        payload = ("你好，Tidebar 更新 ✅\r\n".encode("utf-8") + bytes(range(256)) * 3
                   + cjk_zh)
        cjk_path = os.path.join(vec_dir, "中文 文件.bin")
        write_bytes(cjk_path, payload)
        kv = probe.call("sha", cjk_path)
        check("Chinese/space path + UTF-8/binary payload hash matches hashlib",
              kv.get("rc") == "64" and kv.get("hex") == sha_file_py(cjk_path),
              f"rc={kv.get('rc')} hex={kv.get('hex', '')[:16]}…")

        kv = probe.call("sha", os.path.join(vec_dir, "does-not-exist.bin"))
        check("missing file -> -1 and empty hex", kv.get("rc") == "-1" and kv.get("hex", "") == "",
              f"rc={kv.get('rc')}")
        kv = probe.call("sha_small", p_big)
        check("cap < 65 -> -1", kv.get("rc") == "-1", f"rc={kv.get('rc')}")
        kv = probe.call("sha_null", p_big)
        check("null addr / null out / zero cap -> -1",
              kv.get("r1") == "-1" and kv.get("r2") == "-1" and kv.get("r3") == "-1",
              f"r1={kv.get('r1')} r2={kv.get('r2')} r3={kv.get('r3')}")
        log("")

        # ---------------- 2. swap / rollback / commit ----------------
        log("[2] handover lifecycle on fake app.exe files (OLD_VERSION / NEW_VERSION)")
        d1 = os.path.join(work_dir, "life")
        os.makedirs(d1)
        app = os.path.join(d1, "app.exe")
        src = os.path.join(d1, "download.bin")
        write_bytes(app, b"OLD_VERSION")
        write_bytes(src, b"NEW_VERSION")

        check("stage_ready before copy is 0", probe.call("stage", app).get("ret") == "0")
        check("rollback / commit without .old return 0",
              probe.call("rollback", app).get("ret") == "0"
              and probe.call("commit", app).get("ret") == "0")
        kv = probe.call("swap", app)
        check("swap without .new fails safely (0) and keeps original exe",
              kv.get("ret") == "0" and read_bytes(app) == b"OLD_VERSION"
              and not os.path.exists(app + ".old") and not os.path.exists(app + ".new"))

        check("copy_new src -> <exe>.new returns 1",
              probe.call("copy", src, app).get("ret") == "1"
              and read_bytes(app + ".new") == b"NEW_VERSION")
        check("stage_ready after copy is 1", probe.call("stage", app).get("ret") == "1")

        # Simulated crash: swap then rollback restores OLD.
        check("swap returns 1 and moves old/new into place",
              probe.call("swap", app).get("ret") == "1"
              and read_bytes(app) == b"NEW_VERSION" and read_bytes(app + ".old") == b"OLD_VERSION"
              and not os.path.exists(app + ".new"))
        check("rollback returns 1 and restores OLD_VERSION, removing .old/.bad",
              probe.call("rollback", app).get("ret") == "1"
              and read_bytes(app) == b"OLD_VERSION" and not os.path.exists(app + ".old")
              and not os.path.exists(app + ".bad"))
        check("stage_ready after rollback is 0", probe.call("stage", app).get("ret") == "0")

        # Happy path: copy -> swap -> healthy commit deletes .old.
        check("second copy_new returns 1", probe.call("copy", src, app).get("ret") == "1")
        check("second swap returns 1", probe.call("swap", app).get("ret") == "1")
        check("commit returns 1, deletes .old and keeps NEW_VERSION",
              probe.call("commit", app).get("ret") == "1"
              and read_bytes(app) == b"NEW_VERSION" and not os.path.exists(app + ".old"))
        check("commit/rollback are idempotent no-ops after commit",
              probe.call("commit", app).get("ret") == "0"
              and probe.call("rollback", app).get("ret") == "0"
              and read_bytes(app) == b"NEW_VERSION")

        # Stale .old is replaced by swap; stale .new is replaced by copy_new.
        d2 = os.path.join(work_dir, "stale")
        os.makedirs(d2)
        app2 = os.path.join(d2, "app.exe")
        src2 = os.path.join(d2, "dl.bin")
        write_bytes(app2, b"OLD2")
        write_bytes(app2 + ".old", b"STALE_OLD")
        write_bytes(app2 + ".new", b"STALE_NEW")
        write_bytes(src2, b"NEW2")
        check("copy_new overwrites a stale .new",
              probe.call("copy", src2, app2).get("ret") == "1"
              and read_bytes(app2 + ".new") == b"NEW2")
        check("swap replaces a stale .old",
              probe.call("swap", app2).get("ret") == "1"
              and read_bytes(app2) == b"NEW2" and read_bytes(app2 + ".old") == b"OLD2")
        log("")

        # ---------------- 3. failure atomicity ----------------
        log("[3] failure atomicity: swap without .new / copy_new with missing or empty src")
        d3 = os.path.join(work_dir, "atomic")
        os.makedirs(d3)
        app3 = os.path.join(d3, "app.exe")
        write_bytes(app3, b"OLD_ONLY")
        kv = probe.call("swap", app3)
        check("swap with only app.exe returns 0 and leaves bytes untouched",
              kv.get("ret") == "0" and read_bytes(app3) == b"OLD_ONLY"
              and not os.path.exists(app3 + ".old") and not os.path.exists(app3 + ".new"))
        empty_src = os.path.join(d3, "empty.bin")
        write_bytes(empty_src, b"")
        check("copy_new rejects an empty source (0, no .new)",
              probe.call("copy", empty_src, app3).get("ret") == "0"
              and not os.path.exists(app3 + ".new") and read_bytes(app3) == b"OLD_ONLY")
        check("copy_new rejects a missing source (0, no .new)",
              probe.call("copy", os.path.join(d3, "missing.bin"), app3).get("ret") == "0"
              and not os.path.exists(app3 + ".new") and read_bytes(app3) == b"OLD_ONLY")
        log("")

        # ---------------- 4. Chinese + space directory ----------------
        log("[4] Chinese + space directory paths")
        d4 = os.path.join(work_dir, "中文 目录")
        os.makedirs(d4)
        app4 = os.path.join(d4, "应用 程序.exe")
        src4 = os.path.join(d4, "下载 包.bin")
        write_bytes(app4, "旧版本OLD".encode("utf-8"))
        write_bytes(src4, "新版本NEW".encode("utf-8"))
        kv = probe.call("sha", app4)
        check("hash of Chinese-path file matches hashlib",
              kv.get("rc") == "64" and kv.get("hex") == sha_file_py(app4))
        ok_copy = probe.call("copy", src4, app4).get("ret") == "1"
        ok_stage = probe.call("stage", app4).get("ret") == "1"
        ok_swap = probe.call("swap", app4).get("ret") == "1"
        ok_mid = read_bytes(app4) == "新版本NEW".encode("utf-8") and \
            read_bytes(app4 + ".old") == "旧版本OLD".encode("utf-8")
        ok_rb = probe.call("rollback", app4).get("ret") == "1"
        ok_after = read_bytes(app4) == "旧版本OLD".encode("utf-8") and \
            not os.path.exists(app4 + ".old")
        check("Chinese dir: copy -> stage -> swap -> rollback restores content",
              ok_copy and ok_stage and ok_swap and ok_mid and ok_rb and ok_after)
        ok2 = (probe.call("copy", src4, app4).get("ret") == "1"
               and probe.call("swap", app4).get("ret") == "1"
               and probe.call("commit", app4).get("ret") == "1"
               and read_bytes(app4) == "新版本NEW".encode("utf-8")
               and not os.path.exists(app4 + ".old"))
        check("Chinese dir: copy -> swap -> commit keeps new content, removes .old", ok2)
        log("")

        # ---------------- 5. path guards ----------------
        log("[5] path guards: .old/.new/.old.exe/.new.exe suffixes and empty paths")
        d5 = os.path.join(work_dir, "guards")
        os.makedirs(d5)
        src5 = os.path.join(d5, "src.bin")
        write_bytes(src5, b"PAYLOAD")
        guard_ok = True
        for suffix in (".old", ".new", ".old.exe", ".new.exe"):
            g = os.path.join(d5, "app.exe" + suffix)
            write_bytes(g, b"GUARD")
            r_stage = probe.call("stage", g).get("ret")
            r_copy = probe.call("copy", src5, g).get("ret")
            r_swap = probe.call("swap", g).get("ret")
            r_rb = probe.call("rollback", g).get("ret")
            r_cm = probe.call("commit", g).get("ret")
            if not (r_stage == "0" and r_copy == "0" and r_swap == "0" and r_rb == "0" and r_cm == "0"):
                guard_ok = False
        check("suffixed exe paths are rejected by every file primitive", guard_ok)
        kv = probe.call("null_exe")
        check("null/empty exe path -> all primitives 0",
              kv.get("stage") == "0" and kv.get("swap") == "0" and kv.get("rollback") == "0"
              and kv.get("commit") == "0" and kv.get("launch") == "0",
              str(kv))
        log("")

        # ---------------- 6. launch_detached safe failures only ----------------
        log("[6] launch_detached safety only (empty / nonexistent path -> 0)")
        check("launch_detached(empty) -> 0", probe.call("launch", "").get("ret") == "0")
        check("launch_detached(nonexistent) -> 0",
              probe.call("launch", os.path.join(work_dir, "no-such-app.exe")).get("ret") == "0")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    return finish(0 if all(r[1] for r in RESULTS) else 1)


def finish(rc):
    passed = sum(1 for r in RESULTS if r[1])
    failed = len(RESULTS) - passed
    ok = rc == 0 and failed == 0
    log("")
    log(f"RESULT: {'PASS' if ok else 'FAIL'} ({passed}/{len(RESULTS)} checks passed)")
    try:
        with open(LOG_PATH, "w", encoding="utf-8") as fh:
            fh.write("\n".join(LINES) + "\n")
        log("log: " + LOG_PATH)
    except Exception as exc:  # noqa: BLE001
        log(f"failed to write log {LOG_PATH}: {exc}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
