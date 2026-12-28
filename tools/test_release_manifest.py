#!/usr/bin/env python3
"""Pure-Python unit tests for tools/package_release.py (no Tidebar GUI, no build required).

Run directly:  python tools/test_release_manifest.py   (exit code 0 iff every check passes)

Covers:
  * SHA-256 gate: correct hash, wrong hash, upper-case/whitespace hex, malformed digest, missing file;
  * "bad package is never executed": marker script + injected runner proves the runner is called
    zero times on a hash mismatch (and IS called, with marker written, on a match);
  * optional --version exec check: success, version mismatch, non-zero exit, timeout, exec error;
  * manifest validation/loading: valid manifest, corrupted JSON, missing fields, bad sha/size/type,
    unsigned flag, duplicate/traversal file names, artifact hash/size verification;
  * handover_swap / finalize_or_rollback in temp directories with fake text executables:
    swap, unhealthy rollback restores original bytes, healthy commit deletes .old, missing .new /
    missing exe / rename failure / stale .old / missing .old / locked exe safety;
  * PE import parser on a synthetic minimal PE32+ image (allowed vs forbidden VC runtime DLL);
  * package.blood version parsing and SHA256SUMS formatting.
"""

from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import package_release as PR  # noqa: E402

results: list[tuple[str, bool, str]] = []


def check(name: str, cond, detail="") -> bool:
    ok = bool(cond)
    results.append((name, ok, str(detail)))
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail != "" else ""))
    return ok


def _make_minimal_pe(dll_name: str) -> bytes:
    """Build a tiny valid PE32+ image whose import table names a single DLL."""
    pe_off = 0x80
    opt_size = 240
    buf = bytearray(0x400)
    buf[0:2] = b"MZ"
    struct.pack_into("<I", buf, 0x3C, pe_off)
    buf[pe_off:pe_off + 4] = b"PE\0\0"
    struct.pack_into("<H", buf, pe_off + 4, 0x8664)   # Machine: AMD64
    struct.pack_into("<H", buf, pe_off + 6, 1)        # NumberOfSections
    struct.pack_into("<H", buf, pe_off + 20, opt_size)
    opt_off = pe_off + 24
    struct.pack_into("<H", buf, opt_off, 0x20B)       # PE32+
    struct.pack_into("<I", buf, opt_off + 108, 16)    # NumberOfRvaAndSizes
    struct.pack_into("<II", buf, opt_off + 112 + 8, 0x1000, 40)  # DataDirectory[1] = import table
    sec_off = opt_off + opt_size  # 0x188
    buf[sec_off:sec_off + 8] = b".rdata\0\0"
    # VirtualSize, VirtualAddress, SizeOfRawData, PointerToRawData
    struct.pack_into("<IIII", buf, sec_off + 8, 0x200, 0x1000, 0x200, 0x200)
    # One import descriptor at RVA 0x1000 (raw 0x200), Name RVA 0x1040 (raw 0x240).
    struct.pack_into("<IIIII", buf, 0x200, 0, 0, 0, 0x1040, 0)
    raw_name = dll_name.encode("ascii") + b"\0"
    buf[0x240:0x240 + len(raw_name)] = raw_name
    return bytes(buf)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="tidebar-release-test-"))
    try:
        # =====================================================================
        # 1. verify_candidate: SHA-256 gate first, never execute a bad binary
        # =====================================================================
        fake_exe = tmp / "tidebar.exe"
        exe_bytes = b"MZ" + b"tidebar-fake-binary-" * 16
        fake_exe.write_bytes(exe_bytes)
        good_sha = PR.sha256_file(fake_exe)
        bad_sha = "0" * 64

        ok, reason = PR.verify_candidate(fake_exe, good_sha)
        check("verify_candidate accepts matching SHA-256 (no exec)", ok and reason == "ok", reason)

        ok, reason = PR.verify_candidate(fake_exe, good_sha.upper())
        check("verify_candidate accepts upper-case hex digest", ok and reason == "ok", reason)

        ok, reason = PR.verify_candidate(fake_exe, "  " + good_sha.upper() + "\n")
        check("verify_candidate tolerates whitespace + case", ok and reason == "ok", reason)

        ok, reason = PR.verify_candidate(fake_exe, bad_sha)
        check("verify_candidate rejects wrong SHA-256", (not ok) and reason == "sha256_mismatch", reason)

        calls = {"n": 0}

        def counting_runner(_path):
            calls["n"] += 1
            return SimpleNamespace(returncode=0, stdout="Tidebar 0.1.0\n", stderr="")

        with mock.patch.object(PR, "sha256_file", side_effect=OSError("simulated permission denied")):
            ok, reason = PR.verify_candidate(fake_exe, good_sha, require_exec_check=True,
                                             run_version_check=counting_runner)
        check("verify_candidate returns file_unreadable instead of raising",
              (not ok) and reason == "file_unreadable", reason)

        ok, reason = PR.verify_candidate(fake_exe, bad_sha, require_exec_check=True, run_version_check=counting_runner)
        check("wrong SHA + require_exec_check: rejected before runner", (not ok) and reason == "sha256_mismatch")
        check("wrong SHA: injected version runner call count == 0", calls["n"] == 0, calls)

        # Real marker proof: the candidate is a Python script that would write a marker file if
        # executed. With a wrong digest, verify_candidate must NOT launch it.
        marker = tmp / "EXECUTED_MARKER.txt"
        evil = tmp / "evil_candidate.py"
        evil.write_text(
            "import sys\n"
            "from pathlib import Path\n"
            "Path(r'''" + str(marker) + "''').write_text('executed')\n"
            "print('Tidebar 9.9.9')\n"
            "sys.exit(0)\n",
            encoding="utf-8",
        )
        evil_sha = PR.sha256_file(evil)
        evil_bad_sha = ("0" * 63) + ("1" if evil_sha[-1] != "1" else "2")
        real_calls = {"n": 0}

        def real_python_runner(path):
            real_calls["n"] += 1
            return subprocess.run([sys.executable, path, "--version"], capture_output=True, text=True, timeout=10)

        ok, reason = PR.verify_candidate(evil, evil_bad_sha, require_exec_check=True,
                                         expected_version="9.9.9", run_version_check=real_python_runner)
        check("marker script with bad hash rejected", (not ok) and reason == "sha256_mismatch", reason)
        check("bad-hash script was NEVER executed (marker file absent)", not marker.exists() and real_calls["n"] == 0,
              f"marker={marker.exists()} calls={real_calls['n']}")

        # Positive control: matching hash + require_exec_check actually runs the runner.
        ok, reason = PR.verify_candidate(evil, evil_sha, require_exec_check=True,
                                         expected_version="9.9.9", run_version_check=real_python_runner)
        check("matching hash + exec check runs runner and matches version",
              ok and reason == "ok" and marker.exists() and real_calls["n"] == 1,
              f"{reason} marker={marker.exists()} calls={real_calls['n']}")

        # Without require_exec_check even a matching hash must not run anything.
        marker.unlink()
        ok, reason = PR.verify_candidate(evil, evil_sha, require_exec_check=False, run_version_check=real_python_runner)
        check("matching hash, require_exec_check=False: runner not called",
              ok and reason == "ok" and not marker.exists() and real_calls["n"] == 1, real_calls)

        calls["n"] = 0
        ok, reason = PR.verify_candidate(tmp / "does-not-exist.exe", good_sha, require_exec_check=True,
                                         run_version_check=counting_runner)
        check("missing candidate -> file_missing, runner not called",
              (not ok) and reason == "file_missing" and calls["n"] == 0, reason)

        for label, bad_digest in [("empty", ""), ("short", "abc123"), ("non-hex", "z" * 64), ("non-str", 123)]:
            calls["n"] = 0
            ok, reason = PR.verify_candidate(fake_exe, bad_digest, require_exec_check=True,
                                             run_version_check=counting_runner)
            check(f"malformed expected digest ({label}) rejected without exec",
                  (not ok) and reason == "sha256_invalid_format" and calls["n"] == 0, reason)

        def runner_with(stdout, returncode=0):
            return lambda _p: SimpleNamespace(returncode=returncode, stdout=stdout, stderr="")

        ok, reason = PR.verify_candidate(fake_exe, good_sha, require_exec_check=True,
                                         expected_version="0.1.0", run_version_check=runner_with("Tidebar 0.1.0\n"))
        check("exec check: version present in stdout -> ok", ok and reason == "ok", reason)

        ok, reason = PR.verify_candidate(fake_exe, good_sha, require_exec_check=True,
                                         expected_version="0.2.0", run_version_check=runner_with("Tidebar 0.1.0\n"))
        check("exec check: wrong version -> version_mismatch", (not ok) and reason == "version_mismatch", reason)

        ok, reason = PR.verify_candidate(fake_exe, good_sha, require_exec_check=True,
                                         expected_version="0.1.0", run_version_check=runner_with("", returncode=2))
        check("exec check: non-zero exit -> version_check_failed", (not ok) and reason == "version_check_failed", reason)

        ok, reason = PR.verify_candidate(fake_exe, good_sha, require_exec_check=True,
                                         expected_version="", run_version_check=runner_with("   \n"))
        check("exec check: empty stdout with no expected version -> version_output_empty",
              (not ok) and reason == "version_output_empty", reason)

        def timeout_runner(_p):
            raise subprocess.TimeoutExpired(cmd=["tidebar.exe", "--version"], timeout=5)

        ok, reason = PR.verify_candidate(fake_exe, good_sha, require_exec_check=True, run_version_check=timeout_runner)
        check("exec check: timeout -> version_check_timeout", (not ok) and reason == "version_check_timeout", reason)

        def oserror_runner(_p):
            raise OSError("simulated exec failure")

        ok, reason = PR.verify_candidate(fake_exe, good_sha, require_exec_check=True, run_version_check=oserror_runner)
        check("exec check: OSError -> version_check_exec_error", (not ok) and reason == "version_check_exec_error", reason)

        # =====================================================================
        # 2. Manifest build / validation / loading / artifact verification
        # =====================================================================
        doc = tmp / "LICENSE"
        doc.write_text("MIT License\n", encoding="utf-8")
        files = [
            {"name": "Tidebar.exe", "sha256": good_sha, "size_bytes": len(exe_bytes)},
            {"name": "LICENSE", "sha256": PR.sha256_file(doc), "size_bytes": doc.stat().st_size},
        ]
        art_sha = PR.sha256_bytes(b"fake-zip-bytes")
        manifest = PR.make_manifest(
            "0.1.0", good_sha, len(exe_bytes), files,
            artifact={"name": "Tidebar-0.1.0-win64.zip", "sha256": art_sha, "size_bytes": 14},
        )
        ok, reason = PR.validate_manifest(manifest)
        check("make_manifest output validates", ok and reason == "ok", reason)
        check("manifest carries unsigned: true and all required fields",
              manifest.get("unsigned") is True and all(k in manifest for k in PR.MANIFEST_REQUIRED),
              sorted(manifest.keys()))

        ok, reason = PR.verify_manifest_artifact(fake_exe, manifest)
        check("manifest artifact verification passes for matching exe", ok and reason == "ok", reason)

        same_size_diff = tmp / "same-size-different.exe"
        same_size_diff.write_bytes(bytes([exe_bytes[0] ^ 0xFF]) + exe_bytes[1:])
        ok, reason = PR.verify_manifest_artifact(same_size_diff, manifest)
        check("manifest rejects same-size tampered exe (sha256_mismatch)",
              (not ok) and reason == "sha256_mismatch", reason)

        shorter = tmp / "shorter.exe"
        shorter.write_bytes(exe_bytes[:10])
        ok, reason = PR.verify_manifest_artifact(shorter, manifest)
        check("manifest rejects truncated exe (size_mismatch)", (not ok) and reason == "size_mismatch", reason)

        manifest_path = tmp / "release-manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        loaded, reason = PR.load_manifest(manifest_path)
        check("load_manifest reads a valid manifest", reason == "ok" and loaded is not None
              and loaded["version"] == "0.1.0" and len(loaded["files"]) == 2, reason)

        corrupt_path = tmp / "corrupt-manifest.json"
        corrupt_path.write_text('{"version": "0.1.0", "sha256": ', encoding="utf-8")
        loaded, reason = PR.load_manifest(corrupt_path)
        check("corrupted JSON manifest rejected", loaded is None and reason == "manifest_invalid_json", reason)

        loaded, reason = PR.load_manifest(tmp / "missing-manifest.json")
        check("missing manifest rejected", loaded is None and reason == "manifest_missing", reason)

        def mutated(**kw):
            m = json.loads(json.dumps(manifest))
            m.update(kw)
            return m

        ok, reason = PR.validate_manifest(mutated(sha256="abc"))
        check("manifest with malformed sha256 rejected", (not ok) and reason == "manifest_bad_sha256", reason)

        m_missing = json.loads(json.dumps(manifest))
        del m_missing["unsigned"]
        ok, reason = PR.validate_manifest(m_missing)
        check("manifest missing required field rejected", (not ok) and reason == "manifest_missing_field:unsigned", reason)

        ok, reason = PR.validate_manifest(mutated(unsigned=False))
        check("manifest claiming signed/unsigned=false rejected", (not ok) and reason == "manifest_unsigned_flag_required", reason)

        ok, reason = PR.validate_manifest(mutated(size_bytes=True))
        check("manifest with boolean size_bytes rejected", (not ok) and reason == "manifest_bad_size", reason)

        ok, reason = PR.validate_manifest(mutated(files=[]))
        check("manifest with empty files list rejected", (not ok) and reason == "manifest_bad_files", reason)

        dup = json.loads(json.dumps(manifest))
        dup["files"].append(dict(dup["files"][0]))
        ok, reason = PR.validate_manifest(dup)
        check("manifest with duplicate file entries rejected", (not ok) and reason.startswith("manifest_duplicate_file"), reason)

        trav = json.loads(json.dumps(manifest))
        trav["files"][0]["name"] = "../evil.exe"
        ok, reason = PR.validate_manifest(trav)
        check("manifest with path-traversal file name rejected", (not ok) and reason == "manifest_bad_file_name", reason)

        badfile = json.loads(json.dumps(manifest))
        badfile["files"][0]["sha256"] = "not-a-hash"
        ok, reason = PR.validate_manifest(badfile)
        check("manifest with bad per-file sha256 rejected", (not ok) and reason.startswith("manifest_bad_file_sha256"), reason)

        badart = json.loads(json.dumps(manifest))
        badart["artifact"]["sha256"] = "0" * 63
        ok, reason = PR.validate_manifest(badart)
        check("manifest with bad artifact sha256 rejected", (not ok) and reason == "manifest_bad_artifact_sha256", reason)

        upper = mutated(sha256=good_sha.upper())
        ok, reason = PR.validate_manifest(upper)
        check("manifest tolerates upper-case sha256 hex", ok and reason == "ok", reason)

        # =====================================================================
        # 3. Handover / rollback simulation in temp dirs (fake text executables)
        # =====================================================================
        def make_swap_dir(tag: str):
            d = tmp / f"swap_{tag}"
            d.mkdir(parents=True, exist_ok=True)
            exe = d / "Tidebar.exe"
            exe.write_bytes(b"OLD-EXE-v1")
            return d, exe, PR.new_exe_path(exe), PR.old_exe_path(exe)

        d, exe, new, old = make_swap_dir("missing_new")
        check("naming: staging/backup are <stem>.new.exe / <stem>.old.exe",
              new.name == "Tidebar.new.exe" and old.name == "Tidebar.old.exe", f"{new.name} {old.name}")
        r_bool = PR.handover_swap(exe)
        check("handover_swap(exe) returns plain bool False on failure", r_bool is False, repr(r_bool))
        ok, reason = PR.handover_swap_verbose(exe)
        check("handover_swap without .new fails safely, original untouched",
              (not ok) and reason == "new_missing" and exe.read_bytes() == b"OLD-EXE-v1"
              and not old.exists(), reason)

        d2 = tmp / "swap_missing_exe"
        d2.mkdir(parents=True, exist_ok=True)
        exe2 = d2 / "Tidebar.exe"
        PR.new_exe_path(exe2).write_bytes(b"NEW-EXE")
        ok, reason = PR.handover_swap_verbose(exe2)
        check("handover_swap without installed exe fails, .new preserved",
              (not ok) and reason == "exe_missing" and PR.new_exe_path(exe2).read_bytes() == b"NEW-EXE",
              reason)

        d, exe, new, old = make_swap_dir("rollback")
        new.write_bytes(b"BAD-NEW-EXE-v2")
        r_bool = PR.handover_swap(exe)
        check("handover_swap(exe) returns plain bool True on success", r_bool is True, repr(r_bool))
        # Recreate the scenario to inspect the verbose reason too.
        d_b, exe_b, new_b, old_b = make_swap_dir("rollback_verbose")
        new_b.write_bytes(b"BAD-NEW-EXE-v2")
        ok, reason = PR.handover_swap_verbose(exe_b)
        check("handover_swap swaps exe->.old and .new->exe",
              ok and reason == "ok" and exe_b.read_bytes() == b"BAD-NEW-EXE-v2"
              and old_b.read_bytes() == b"OLD-EXE-v1" and not new_b.exists(), reason)
        verdict = PR.finalize_or_rollback(exe, healthy=False)
        check("unhealthy finalize rolls back to original bytes",
              verdict == "rolled_back" and exe.read_bytes() == b"OLD-EXE-v1"
              and not old.exists() and not new.exists(), f"{verdict} exe={exe.read_bytes()!r}")

        d, exe, new, old = make_swap_dir("commit")
        new.write_bytes(b"GOOD-NEW-EXE-v2")
        ok = PR.handover_swap(exe)
        verdict = PR.finalize_or_rollback(exe, healthy=True)
        check("healthy finalize commits and deletes .old",
              ok and verdict == "committed" and exe.read_bytes() == b"GOOD-NEW-EXE-v2"
              and not old.exists(), verdict)

        d, exe, new, old = make_swap_dir("stale_old")
        old.write_bytes(b"STALE-OLDER")
        new.write_bytes(b"NEW-EXE-v3")
        ok, reason = PR.handover_swap_verbose(exe)
        check("stale .old is replaced by the current exe during swap",
              ok and reason == "ok" and old.read_bytes() == b"OLD-EXE-v1", reason)
        verdict = PR.finalize_or_rollback(exe, healthy=False)
        check("rollback after stale-old swap restores the pre-swap exe",
              verdict == "rolled_back" and exe.read_bytes() == b"OLD-EXE-v1", verdict)

        # Rename of .new fails after exe was moved to .old -> must restore original exe.
        d, exe, new, old = make_swap_dir("rename_fail")
        new.write_bytes(b"LOCKED-NEW")
        real_rename = os.rename

        def failing_new_rename(src, dst):
            if Path(src) == new:
                raise PermissionError("simulated locked .new")
            return real_rename(src, dst)

        with mock.patch.object(PR.os, "rename", side_effect=failing_new_rename):
            ok, reason = PR.handover_swap_verbose(exe)
        check("handover_swap restores exe when .new rename fails",
              (not ok) and reason == "rename_new_to_exe_failed" and exe.read_bytes() == b"OLD-EXE-v1"
              and not old.exists() and new.read_bytes() == b"LOCKED-NEW",
              f"{reason} exe_exists={exe.exists()} old_exists={old.exists()}")

        # Rename of exe -> .old fails: nothing else moves.
        d, exe, new, old = make_swap_dir("first_rename_fail")
        new.write_bytes(b"NEW")

        def failing_exe_rename(src, dst):
            if Path(src) == exe:
                raise PermissionError("simulated running exe lock")
            return real_rename(src, dst)

        with mock.patch.object(PR.os, "rename", side_effect=failing_exe_rename):
            ok, reason = PR.handover_swap_verbose(exe)
        check("handover_swap fails cleanly when exe is locked",
              (not ok) and reason == "rename_exe_to_old_failed" and exe.read_bytes() == b"OLD-EXE-v1"
              and new.read_bytes() == b"NEW" and not old.exists(), reason)

        # Rollback when .old is missing: do not delete the only remaining exe.
        d, exe, new, old = make_swap_dir("rollback_no_old")
        exe.write_bytes(b"BAD-ONLY-EXE")
        verdict = PR.finalize_or_rollback(exe, healthy=False)
        check("rollback without .old leaves current exe in place (nothing lost)",
              verdict == "rollback_failed_no_old" and exe.read_bytes() == b"BAD-ONLY-EXE", verdict)

        # Healthy finalize with no .old is idempotent.
        verdict = PR.finalize_or_rollback(exe, healthy=True)
        check("healthy finalize without .old is idempotent", verdict == "committed" and exe.exists(), verdict)

        # Locked bad exe blocks rollback on Windows; once released, rollback succeeds.
        d, exe, new, old = make_swap_dir("rollback_locked")
        new.write_bytes(b"BAD-LOCKED-EXE")
        ok, _ = PR.handover_swap_verbose(exe)
        if os.name == "nt":
            with open(exe, "rb"):
                verdict_locked = PR.finalize_or_rollback(exe, healthy=False)
            old_kept = old.exists()
            bad_kept = exe.read_bytes() == b"BAD-LOCKED-EXE"
            verdict_after = PR.finalize_or_rollback(exe, healthy=False)
            check("locked bad exe blocks rollback without losing .old; retry succeeds",
                  ok and verdict_locked == "rollback_failed" and old_kept and bad_kept
                  and verdict_after == "rolled_back" and exe.read_bytes() == b"OLD-EXE-v1",
                  f"locked={verdict_locked} old_kept={old_kept} after={verdict_after}")
        else:
            verdict_after = PR.finalize_or_rollback(exe, healthy=False)
            check("rollback of bad exe restores original", ok and verdict_after == "rolled_back"
                  and exe.read_bytes() == b"OLD-EXE-v1", verdict_after)

        # End-to-end simulated update: verify_candidate -> swap -> heartbeat fails -> rollback.
        d = tmp / "e2e_update"
        d.mkdir(parents=True, exist_ok=True)
        exe = d / "Tidebar.exe"
        exe.write_bytes(b"OLD-RELEASE")
        new = PR.new_exe_path(exe)
        new.write_bytes(b"BROKEN-NEW-RELEASE")
        bad_expected = "f" * 64
        ok_verify, why = PR.verify_candidate(new, bad_expected)
        check("e2e: bad release rejected before swap", (not ok_verify) and why == "sha256_mismatch"
              and exe.read_bytes() == b"OLD-RELEASE", why)
        ok_verify, why = PR.verify_candidate(new, PR.sha256_file(new))
        ok_swap, why_swap = PR.handover_swap_verbose(exe) if ok_verify else (False, "verify_failed")
        verdict = PR.finalize_or_rollback(exe, healthy=False) if ok_swap else "not_swapped"
        check("e2e: verified release swaps in, unhealthy heartbeat rolls back",
              ok_verify and ok_swap and verdict == "rolled_back" and exe.read_bytes() == b"OLD-RELEASE"
              and not PR.old_exe_path(exe).exists(), f"{why} {why_swap} {verdict}")

        # =====================================================================
        # 4. PE parser (synthetic PE32+) + version parsing + SHA256SUMS formatting
        # =====================================================================
        pe_ok = tmp / "pe_ok.exe"
        pe_ok.write_bytes(_make_minimal_pe("KERNEL32.dll"))
        dlls = PR.pe_imported_dlls(pe_ok)
        check("PE parser reads import DLL from synthetic PE32+", dlls == ["KERNEL32.dll"], dlls)
        check("PE parser finds zero forbidden imports for KERNEL32.dll",
              PR.forbidden_runtime_imports(dlls) == [], dlls)

        pe_bad = tmp / "pe_bad.exe"
        pe_bad.write_bytes(_make_minimal_pe("VCRUNTIME140.dll"))
        dlls_bad = PR.pe_imported_dlls(pe_bad)
        check("PE parser + gate reject VCRUNTIME140.dll",
              dlls_bad == ["VCRUNTIME140.dll"] and PR.forbidden_runtime_imports(dlls_bad) == ["VCRUNTIME140.dll"],
              dlls_bad)

        pe_msvcp = tmp / "pe_msvcp.exe"
        pe_msvcp.write_bytes(_make_minimal_pe("MSVCP140_1.dll"))
        check("forbidden_runtime_imports catches MSVCP140* and MSVCR*",
              PR.forbidden_runtime_imports(["msvcp140_1.dll", "msvcr120.dll", "user32.dll", "VCRUNTIME140.dll"])
              == ["msvcp140_1.dll", "msvcr120.dll", "VCRUNTIME140.dll"])

        garbage = tmp / "garbage.exe"
        garbage.write_bytes(b"not a pe file at all" * 8)
        try:
            PR.pe_imported_dlls(garbage)
            pe_rejected = False
        except ValueError:
            pe_rejected = True
        check("PE parser rejects non-PE garbage with ValueError", pe_rejected)

        ver = PR.parse_package_version('Package {\n    name: "tidebar"\n    version: "0.1.0"\n}\n')
        check("parse_package_version extracts version", ver == "0.1.0", ver)
        try:
            PR.parse_package_version('Package { name: "tidebar" }')
            ver_rejected = False
        except ValueError:
            ver_rejected = True
        check("parse_package_version rejects missing version", ver_rejected)
        try:
            real_ver = PR.read_package_version()
            ver_ok = bool(PR.VERSION_RE.match(real_ver))
        except Exception as exc:  # noqa: BLE001
            real_ver, ver_ok = repr(exc), False
        check("repository package.blood version parses", ver_ok, real_ver)

        sums = PR.format_sha256sums([("b.zip", "B" * 64), ("a.exe", "A" * 64)])
        check("format_sha256sums sorts by name and uses two-space format",
              sums == ("a" * 64 + "  a.exe\n" + "b" * 64 + "  b.zip\n"), repr(sums))
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        check("unexpected_test_exception", False, "see traceback above")
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

    failed = [r for r in results if not r[1]]
    print(f"SUMMARY {len(results) - len(failed)}/{len(results)} checks passed")
    return 0 if results and not failed else 1


if __name__ == "__main__":
    sys.exit(main())
