#!/usr/bin/env python3
"""Tidebar release packager + self-update safety primitives (PRD M7 / M8 / X-11 ④).

Usage:
    python tools/package_release.py [--version X.Y.Z] [--skip-build] [--out-dir dist/release/]

Build branch (no --skip-build):
    blood check
    blood build -o dist/tidebar.exe
Both branches:
    python tools/check-license.py must PASS
    PE import table of dist/tidebar.exe must contain zero VCRUNTIME140* / MSVCP140* / MSVCR* DLLs

Outputs (default dist/release/, which is git-ignored via `dist/`):
    Tidebar.exe                  copy of dist/tidebar.exe (byte-identical)
    LICENSE
    THIRD-PARTY-NOTICES.md
    RELEASE-NOTES.txt            version, unsigned notice, MIT statement, exe SHA-256
    Tidebar-<version>-win64.zip  Tidebar.exe + LICENSE + THIRD-PARTY-NOTICES.md + RELEASE-NOTES.txt
    SHA256SUMS.txt               `sha256sum -c` compatible lines for every artifact in out-dir
    release-manifest.json        version, sha256/size_bytes (of Tidebar.exe), unsigned: true,
                                 files[] (every file inside the zip), artifact{zip}

Self-update safety primitives (pure, exercised by tools/test_release_manifest.py):
    verify_candidate(...)         file-exists + SHA-256 gate BEFORE any optional --version exec;
                                  a hash-mismatched binary is NEVER executed
    handover_swap(exe_path)       <stem>.exe -> <stem>.old.exe, <stem>.new.exe -> <stem>.exe
    finalize_or_rollback(...)     healthy=True deletes .old; healthy=False restores .old over bad exe

Naming: for `C:\\...\\tidebar.exe` the staging file is `tidebar.new.exe` and the backup is
`tidebar.old.exe` in the same directory (`<exe>.new.exe` / `<exe>.old.exe` in the PRD wording,
where `<exe>` is the executable stem). That matches the planned native updater (win/update.cpp).

Status of the native updater (2026-12-29, this repo): Tidebar 0.1.0 does NOT implement an update
client yet; `--version` stdout output and `--apply-update` handover/rollback are not wired. These
Python functions are the executable specification + regression oracle for that future C++ code.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT_DIR = "dist/release"
EXE_SRC = ROOT / "dist" / "tidebar.exe"
PACKAGE_BLOOD = ROOT / "package.blood"
LICENSE_FILE = ROOT / "LICENSE"
NOTICES_FILE = ROOT / "THIRD-PARTY-NOTICES.md"
CHECK_LICENSE = ROOT / "tools" / "check-license.py"

ZIP_EXE_NAME = "Tidebar.exe"
RELEASE_NOTES_NAME = "RELEASE-NOTES.txt"
ZIP_DOCS = ("LICENSE", "THIRD-PARTY-NOTICES.md")
FORBIDDEN_IMPORT_PREFIXES = ("vcruntime140", "msvcp140", "msvcr")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._+-]*$")


# ---------------------------------------------------------------------------------------------
# PE import table (self-contained; same logic as tools/tests/m0_gate.py::pe_imported_dlls)
# ---------------------------------------------------------------------------------------------
def pe_imported_dlls(exe_path) -> list[str]:
    """Return the sorted, unique DLL names from the PE32+ import directory of `exe_path`."""
    data = Path(exe_path).read_bytes()
    if len(data) < 64 or data[:2] != b"MZ":
        raise ValueError("not a PE image (missing MZ header)")
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    if pe_off + 24 > len(data) or data[pe_off:pe_off + 4] != b"PE\0\0":
        raise ValueError("not a PE image (bad PE signature)")
    num_sections = struct.unpack_from("<H", data, pe_off + 6)[0]
    opt_size = struct.unpack_from("<H", data, pe_off + 20)[0]
    opt_off = pe_off + 24
    if opt_off + 120 > len(data):
        raise ValueError("truncated PE optional header")
    magic = struct.unpack_from("<H", data, opt_off)[0]
    if magic != 0x20B:
        raise ValueError(f"expected PE32+ image (0x20b), got magic {magic:#x}")
    # DataDirectory[1] = Import Table: RVA/size at optional header offset 112 + 8 (PE32+).
    imp_rva, _imp_size = struct.unpack_from("<II", data, opt_off + 112 + 8)
    sec_off = opt_off + opt_size
    secs = []
    for i in range(num_sections):
        so = sec_off + i * 40
        if so + 40 > len(data):
            raise ValueError("truncated PE section table")
        # +8 VirtualSize, +12 VirtualAddress, +16 SizeOfRawData, +20 PointerToRawData
        vsz, va, raw_sz, raw_ptr = struct.unpack_from("<IIII", data, so + 8)
        secs.append((va, max(vsz, raw_sz), raw_ptr))

    def rva_to_off(rva: int) -> int:
        for va, sz, raw_ptr in secs:
            if va <= rva < va + sz:
                return raw_ptr + (rva - va)
        raise ValueError(f"RVA {rva:#x} is not mapped by any section")

    if imp_rva == 0:
        return []
    io = rva_to_off(imp_rva)
    out: list[str] = []
    for idx in range(1024):
        off = io + idx * 20
        if off + 20 > len(data):
            raise ValueError("truncated PE import directory")
        oft, _tds, _fwd, name_rva, ft = struct.unpack_from("<IIIII", data, off)
        if oft == 0 and name_rva == 0 and ft == 0:
            break
        no = rva_to_off(name_rva)
        end = data.find(b"\x00", no, min(len(data), no + 256))
        if end < 0:
            raise ValueError("unterminated PE import DLL name")
        out.append(data[no:end].decode("ascii", errors="replace"))
    return sorted(set(out))


def forbidden_runtime_imports(dlls) -> list[str]:
    """DLLs that would require a separately installed VC++ redistributable."""
    return [d for d in dlls if str(d).lower().startswith(FORBIDDEN_IMPORT_PREFIXES)]


# ---------------------------------------------------------------------------------------------
# Hashing / version helpers
# ---------------------------------------------------------------------------------------------
def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_sha256(value) -> str:
    """Lower-case, trimmed hex digest; '' if the value is not a string."""
    if not isinstance(value, str):
        return ""
    return value.strip().lower()


def is_sha256_hex(value) -> bool:
    return bool(HEX64_RE.match(normalize_sha256(value)))


def parse_package_version(text: str) -> str:
    """Extract `version: "x.y.z"` from package.blood text."""
    m = re.search(r'^\s*version\s*:\s*["\']([^"\']+)["\']', text, re.MULTILINE)
    if not m:
        raise ValueError("package.blood has no `version: \"...\"` field")
    version = m.group(1).strip()
    if not VERSION_RE.match(version):
        raise ValueError(f"unsupported version string: {version!r}")
    return version


def read_package_version(path=PACKAGE_BLOOD) -> str:
    return parse_package_version(Path(path).read_text(encoding="utf-8"))


def format_sha256sums(items) -> str:
    """`items`: iterable of (name, sha256_hex). Returns sha256sum-compatible text."""
    rows = sorted((str(name), normalize_sha256(sha)) for name, sha in items)
    return "".join(f"{sha}  {name}\n" for name, sha in rows)


# ---------------------------------------------------------------------------------------------
# Manifest schema / validation
# ---------------------------------------------------------------------------------------------
MANIFEST_REQUIRED = ("version", "sha256", "size_bytes", "unsigned", "files")


def validate_manifest(manifest) -> tuple[bool, str]:
    """Structural validation of a release-manifest.json object."""
    if not isinstance(manifest, dict):
        return False, "manifest_not_object"
    for key in MANIFEST_REQUIRED:
        if key not in manifest:
            return False, f"manifest_missing_field:{key}"
    version = manifest["version"]
    if not isinstance(version, str) or not VERSION_RE.match(version.strip()):
        return False, "manifest_bad_version"
    if not is_sha256_hex(manifest["sha256"]):
        return False, "manifest_bad_sha256"
    size = manifest["size_bytes"]
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        return False, "manifest_bad_size"
    # This project ships unsigned builds (sha256_gh trust chain). A manifest that denies being
    # unsigned would claim a signature we cannot verify, so it is rejected as corrupt/unsupported.
    if manifest["unsigned"] is not True:
        return False, "manifest_unsigned_flag_required"
    files = manifest["files"]
    if not isinstance(files, list) or not files:
        return False, "manifest_bad_files"
    seen = set()
    for entry in files:
        if not isinstance(entry, dict):
            return False, "manifest_bad_files"
        name = entry.get("name")
        if not isinstance(name, str) or not name or "/" in name or "\\" in name or name in (".", ".."):
            return False, "manifest_bad_file_name"
        if name in seen:
            return False, f"manifest_duplicate_file:{name}"
        seen.add(name)
        if not is_sha256_hex(entry.get("sha256")):
            return False, f"manifest_bad_file_sha256:{name}"
        fsize = entry.get("size_bytes")
        if isinstance(fsize, bool) or not isinstance(fsize, int) or fsize < 0:
            return False, f"manifest_bad_file_size:{name}"
    artifact = manifest.get("artifact")
    if artifact is not None:
        if not isinstance(artifact, dict):
            return False, "manifest_bad_artifact"
        if not isinstance(artifact.get("name"), str) or not artifact["name"]:
            return False, "manifest_bad_artifact"
        if not is_sha256_hex(artifact.get("sha256")):
            return False, "manifest_bad_artifact_sha256"
        asize = artifact.get("size_bytes")
        if isinstance(asize, bool) or not isinstance(asize, int) or asize < 0:
            return False, "manifest_bad_artifact_size"
    return True, "ok"


def load_manifest(path) -> tuple[dict | None, str]:
    """Read + validate a manifest file. Returns (manifest, 'ok') or (None, reason)."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, "manifest_missing"
    except (OSError, UnicodeDecodeError):
        return None, "manifest_unreadable"
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        return None, "manifest_invalid_json"
    ok, reason = validate_manifest(obj)
    if not ok:
        return None, reason
    return obj, "ok"


def verify_manifest_artifact(file_path, manifest) -> tuple[bool, str]:
    """Check that a local artifact matches the manifest's top-level sha256/size_bytes."""
    ok, reason = validate_manifest(manifest)
    if not ok:
        return False, reason
    p = Path(file_path)
    if not p.is_file():
        return False, "file_missing"
    if p.stat().st_size != manifest["size_bytes"]:
        return False, "size_mismatch"
    try:
        actual = sha256_file(p)
    except OSError:
        return False, "file_unreadable"
    if actual != normalize_sha256(manifest["sha256"]):
        return False, "sha256_mismatch"
    return True, "ok"


def make_manifest(version: str, exe_sha256: str, exe_size: int, files, artifact=None,
                  unsigned: bool = True) -> dict:
    """Build the release-manifest.json object (pure; used by main() and tests)."""
    manifest = {
        "product": "Tidebar",
        "version": version,
        "sha256": normalize_sha256(exe_sha256),
        "size_bytes": int(exe_size),
        "unsigned": bool(unsigned),
        "signing": "unsigned: no Authenticode signature; trust chain is sha256_gh "
                   "(SHA-256 manifest from the same GitHub Releases channel)",
        "generated_by": "tools/package_release.py",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "files": [
            {
                "name": f["name"],
                "sha256": normalize_sha256(f["sha256"]),
                "size_bytes": int(f["size_bytes"]),
            }
            for f in files
        ],
    }
    if artifact is not None:
        manifest["artifact"] = {
            "name": artifact["name"],
            "sha256": normalize_sha256(artifact["sha256"]),
            "size_bytes": int(artifact["size_bytes"]),
        }
    return manifest


# ---------------------------------------------------------------------------------------------
# Self-update safety primitives (executable spec for win/update.cpp)
# ---------------------------------------------------------------------------------------------
def _default_version_runner(file_path: str):
    """Default `--version` probe. Only reached after the SHA-256 gate has passed.

    Tidebar 0.1.0 does NOT implement `--version` stdout output yet; calling the real binary
    with an unknown flag would launch the GUI, which is why `require_exec_check` defaults to
    False. Once `tidebar.exe --version` prints the version and exits 0, this probe becomes safe.
    """
    return subprocess.run(
        [file_path, "--version"],
        timeout=5.0,
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def verify_candidate(file_path, expected_sha256, require_exec_check: bool = False,
                     expected_version: str = "", run_version_check=None) -> tuple[bool, str]:
    """Verify a downloaded update candidate BEFORE it can ever be executed.

    Order matters:
      1. file exists;
      2. expected digest is well-formed hex and the file's SHA-256 matches (case-insensitive);
      3. only when `require_exec_check=True` run the candidate with `--version` (timeout 5s)
         and optionally match `expected_version`.
    A SHA-256 mismatch returns (False, "sha256_mismatch") immediately; the runner is NOT called
    and the binary is never executed. `run_version_check` is injectable for tests.

    Returns (ok, reason): "ok" on success; otherwise "file_missing", "file_unreadable",
    "sha256_invalid_format", "sha256_mismatch", "version_check_timeout",
    "version_check_exec_error", "version_check_error", "version_check_failed",
    "version_mismatch", "version_output_empty".
    """
    p = Path(file_path)
    if not p.is_file():
        return False, "file_missing"
    expected = normalize_sha256(expected_sha256)
    if not is_sha256_hex(expected):
        return False, "sha256_invalid_format"
    try:
        actual = sha256_file(p)
    except OSError:
        return False, "file_unreadable"
    if actual != expected:
        return False, "sha256_mismatch"
    if not require_exec_check:
        return True, "ok"
    runner = run_version_check or _default_version_runner
    try:
        result = runner(str(p))
    except subprocess.TimeoutExpired:
        return False, "version_check_timeout"
    except OSError:
        return False, "version_check_exec_error"
    except Exception:
        return False, "version_check_error"
    rc = getattr(result, "returncode", None)
    if rc is None or int(rc) != 0:
        return False, "version_check_failed"
    stdout = getattr(result, "stdout", "") or ""
    if isinstance(stdout, (bytes, bytearray)):
        stdout = bytes(stdout).decode("utf-8", errors="replace")
    out = str(stdout).strip()
    want = (expected_version or "").strip()
    if want:
        if want not in out:
            return False, "version_mismatch"
    elif not out:
        return False, "version_output_empty"
    return True, "ok"


def new_exe_path(exe_path) -> Path:
    """Staging path for a downloaded update: `<stem>.new.exe` beside `<stem>.exe`."""
    p = Path(exe_path)
    return p.with_name(p.stem + ".new.exe")


def old_exe_path(exe_path) -> Path:
    """Backup path of the replaced executable: `<stem>.old.exe` beside `<stem>.exe`."""
    p = Path(exe_path)
    return p.with_name(p.stem + ".old.exe")


def handover_swap(exe_path) -> bool:
    """Swap a verified staging `<stem>.new.exe` into place as `<stem>.exe`; True on success.

    Mirrors the updater handover step:
      1. require the installed exe and the staged .new exe to exist (missing .new = no-op fail;
         the original exe is never removed);
      2. drop a stale .old backup, rename exe -> .old;
      3. rename .new -> exe; on failure restore .old -> exe.
    Use `handover_swap_verbose(exe_path) -> (bool, reason)` when the failure reason is needed.
    """
    return handover_swap_verbose(exe_path)[0]


def handover_swap_verbose(exe_path) -> tuple[bool, str]:
    """Same as `handover_swap`, plus a reason: "ok", "exe_missing", "new_missing",
    "old_conflict_not_file", "old_cleanup_failed", "rename_exe_to_old_failed",
    "rename_new_to_exe_failed", "rename_new_to_exe_failed_rollback_failed".
    """
    exe = Path(exe_path)
    new = new_exe_path(exe)
    old = old_exe_path(exe)
    if not exe.is_file():
        return False, "exe_missing"
    if not new.is_file():
        return False, "new_missing"
    if old.exists():
        if not old.is_file():
            return False, "old_conflict_not_file"
        try:
            old.unlink()
        except OSError:
            return False, "old_cleanup_failed"
    try:
        os.rename(exe, old)
    except OSError:
        return False, "rename_exe_to_old_failed"
    try:
        os.rename(new, exe)
    except OSError:
        # Put the original executable back under its canonical name.
        try:
            if exe.exists() and exe.is_file():
                exe.unlink()
            os.rename(old, exe)
        except OSError:
            return False, "rename_new_to_exe_failed_rollback_failed"
        return False, "rename_new_to_exe_failed"
    return True, "ok"


def finalize_or_rollback(exe_path, healthy: bool) -> str:
    """Finish (or undo) a handover after the health-heartbeat window.

    healthy=True  -> delete the `.old` backup; returns "committed" (or "commit_cleanup_failed" /
                     "commit_failed_old_not_file").
    healthy=False -> restore `.old` over the bad new exe (deleting the bad one); returns
                     "rolled_back" (or "rollback_failed*" leaving files as safe as possible).
    """
    exe = Path(exe_path)
    old = old_exe_path(exe)
    if healthy:
        if old.exists():
            if not old.is_file():
                return "commit_failed_old_not_file"
            try:
                old.unlink()
            except OSError:
                return "commit_cleanup_failed"
        return "committed"
    if not old.exists():
        return "rollback_failed_no_old"
    if not old.is_file():
        return "rollback_failed_old_not_file"
    try:
        # Atomic replace: removes the bad exe and puts the old one back in one step.
        os.replace(old, exe)
        return "rolled_back"
    except OSError:
        pass
    try:
        if exe.exists():
            if not exe.is_file():
                return "rollback_failed_exe_not_file"
            exe.unlink()
        os.rename(old, exe)
    except OSError:
        return "rollback_failed"
    return "rolled_back"


# ---------------------------------------------------------------------------------------------
# Packaging
# ---------------------------------------------------------------------------------------------
def build_release_notes(version: str, exe_sha256: str, exe_size: int) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    return (
        "Tidebar {ver} — Release Notes\n"
        "========================================\n"
        "Product  : Tidebar\n"
        "Version  : {ver}\n"
        "Platform : Windows 11 x64\n"
        "Built    : {stamp}\n"
        "\n"
        "SHA-256 (Tidebar.exe)\n"
        "---------------------\n"
        "{sha}\n"
        "\n"
        "Size (Tidebar.exe): {size} bytes\n"
        "\n"
        "Unsigned build notice\n"
        "---------------------\n"
        "This build is NOT code-signed (no Authenticode signature). Windows SmartScreen may show\n"
        "\"Windows protected your PC\"; choose \"More info\" -> \"Run anyway\" only after verifying\n"
        "that the SHA-256 above matches SHA256SUMS.txt / release-manifest.json from the release.\n"
        "\n"
        "License\n"
        "-------\n"
        "Tidebar is released under the MIT License (see LICENSE).\n"
        "Third-party attribution and notices are in THIRD-PARTY-NOTICES.md.\n"
        "\n"
        "Integrity\n"
        "---------\n"
        "Verify downloads with SHA256SUMS.txt (`sha256sum -c SHA256SUMS.txt`) before running.\n"
        "Trust model: sha256_gh (SHA-256 manifest from the same GitHub Releases channel protects\n"
        "against transfer corruption and single-point package damage, not against a compromised\n"
        "release channel). Authenticode signing is planned for the first formal release.\n"
    ).format(ver=version, sha=exe_sha256, size=exe_size, stamp=stamp)


def _run_step(cmd, label: str, timeout: float = 900.0) -> tuple[bool, str]:
    print(f"[package] {label}: {' '.join(str(c) for c in cmd)}", flush=True)
    try:
        proc = subprocess.run([str(c) for c in cmd], cwd=str(ROOT), capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"{label} timed out after {timeout:.0f}s"
    except OSError as exc:
        return False, f"{label} could not start: {exc}"
    out = ((proc.stdout or "") + (proc.stderr or "")).strip()
    if out:
        print(out, flush=True)
    if proc.returncode != 0:
        return False, f"{label} failed with exit code {proc.returncode}"
    return True, out


def find_blood() -> str | None:
    exe = shutil.which("blood")
    if exe:
        return exe
    for cand in (r"D:\Blood\bin\blood.exe",):
        if Path(cand).is_file():
            return cand
    return None


def run_build() -> tuple[bool, str]:
    blood = find_blood()
    if not blood:
        return False, "blood compiler not found in PATH (expected `blood` or D:\\Blood\\bin\\blood.exe)"
    ok, _ = _run_step([blood, "check"], "blood check")
    if not ok:
        return False, "blood check failed"
    ok, _ = _run_step([blood, "build", "-o", "dist/tidebar.exe"], "blood build")
    if not ok:
        return False, "blood build failed"
    if not EXE_SRC.is_file():
        return False, "blood build reported success but dist/tidebar.exe is missing"
    return True, ""


def run_license_gate() -> tuple[bool, str]:
    if not CHECK_LICENSE.is_file():
        return False, "tools/check-license.py is missing"
    ok, out = _run_step([sys.executable, CHECK_LICENSE], "check-license")
    if not ok:
        return False, "check-license.py failed (must PASS before packaging)"
    if "PASS" not in out:
        return False, "check-license.py exited 0 without a PASS line"
    return True, ""


def package_release(version: str, out_dir: Path) -> tuple[bool, str]:
    """Package an already-built dist/tidebar.exe into `out_dir`. Returns (ok, message)."""
    if not EXE_SRC.is_file():
        return False, "dist/tidebar.exe not found; build first (run without --skip-build or `blood build -o dist/tidebar.exe`)"
    for doc in (LICENSE_FILE, NOTICES_FILE):
        if not doc.is_file():
            return False, f"required release document missing: {doc.name}"

    # PE import gate: zero VC runtime DLL imports (fully self-contained binary).
    try:
        dlls = pe_imported_dlls(EXE_SRC)
    except (OSError, ValueError) as exc:
        return False, f"PE import parse failed for dist/tidebar.exe: {exc}"
    bad = forbidden_runtime_imports(dlls)
    if bad:
        return False, f"dist/tidebar.exe imports forbidden VC runtime DLL(s): {bad}"
    print(f"[package] PE imports OK: {len(dlls)} DLLs, zero VCRUNTIME140*/MSVCP140*/MSVCR* imports", flush=True)

    exe_bytes = EXE_SRC.read_bytes()
    exe_sha = sha256_bytes(exe_bytes)
    exe_size = len(exe_bytes)

    out_dir.mkdir(parents=True, exist_ok=True)
    out_exe = out_dir / ZIP_EXE_NAME
    notes_path = out_dir / RELEASE_NOTES_NAME
    zip_name = f"Tidebar-{version}-win64.zip"
    zip_path = out_dir / zip_name

    shutil.copyfile(EXE_SRC, out_exe)
    shutil.copyfile(LICENSE_FILE, out_dir / "LICENSE")
    shutil.copyfile(NOTICES_FILE, out_dir / "THIRD-PARTY-NOTICES.md")
    notes_path.write_text(build_release_notes(version, exe_sha, exe_size), encoding="utf-8", newline="\n")

    # Sanity: copy must be byte-identical.
    if sha256_file(out_exe) != exe_sha:
        return False, "copied Tidebar.exe hash differs from dist/tidebar.exe"

    zip_entries = [ZIP_EXE_NAME, *ZIP_DOCS, RELEASE_NOTES_NAME]
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in zip_entries:
            zf.write(out_dir / name, arcname=name)
    zip_sha = sha256_file(zip_path)
    zip_size = zip_path.stat().st_size

    files = []
    for name in zip_entries:
        fp = out_dir / name
        files.append({"name": name, "sha256": sha256_file(fp), "size_bytes": fp.stat().st_size})

    manifest = make_manifest(
        version,
        exe_sha,
        exe_size,
        files,
        artifact={"name": zip_name, "sha256": zip_sha, "size_bytes": zip_size},
        unsigned=True,
    )
    ok, reason = validate_manifest(manifest)
    if not ok:
        return False, f"internal manifest validation failed: {reason}"
    ok, reason = verify_manifest_artifact(out_exe, manifest)
    if not ok:
        return False, f"internal artifact verification failed: {reason}"

    # Cross-check every zip entry against the manifest file table.
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        if sorted(names) != sorted(zip_entries):
            return False, f"zip entry set mismatch: {names}"
        by_name = {f["name"]: f for f in manifest["files"]}
        for name in names:
            data = zf.read(name)
            if sha256_bytes(data) != by_name[name]["sha256"] or len(data) != by_name[name]["size_bytes"]:
                return False, f"zip entry {name} does not match manifest"

    sums_items = [(name, sha256_file(out_dir / name)) for name in zip_entries]
    sums_items.append((zip_name, zip_sha))
    (out_dir / "SHA256SUMS.txt").write_text(format_sha256sums(sums_items), encoding="utf-8", newline="\n")
    (out_dir / "release-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )

    msg = (
        f"version={version} exe_sha256={exe_sha} exe_size={exe_size} zip={zip_name} "
        f"zip_sha256={zip_sha} zip_size={zip_size} out={out_dir}"
    )
    print(f"[package] OK: {msg}", flush=True)
    print(f"[package] files: {', '.join(zip_entries)}, SHA256SUMS.txt, release-manifest.json", flush=True)
    return True, msg


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Package Tidebar release artifacts (zip + SHA256SUMS + manifest) and run gates.")
    ap.add_argument("--version", default=None,
                    help="release version (default: parsed from package.blood)")
    ap.add_argument("--skip-build", action="store_true",
                    help="package the existing dist/tidebar.exe without running blood check/build")
    ap.add_argument("--out-dir", default=DEFAULT_OUT_DIR,
                    help=f"output directory (default: {DEFAULT_OUT_DIR}, git-ignored)")
    args = ap.parse_args(argv)

    try:
        version = args.version.strip() if args.version is not None else read_package_version()
        if not VERSION_RE.match(version):
            raise ValueError(f"unsupported version string: {version!r}")
    except (OSError, ValueError) as exc:
        print(f"[package] FAIL: {exc}", file=sys.stderr)
        return 1

    if not args.skip_build:
        ok, err = run_build()
        if not ok:
            print(f"[package] FAIL: {err}", file=sys.stderr)
            return 1

    ok, err = run_license_gate()
    if not ok:
        print(f"[package] FAIL: {err}", file=sys.stderr)
        return 1

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    ok, msg = package_release(version, out_dir)
    if not ok:
        print(f"[package] FAIL: {msg}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
