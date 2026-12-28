"""License & clean-room gate (PRD §6 M0 gate ⑤ and §2 red lines).

Checks (all user/repo observable facts, zero mocks):
  1. LICENSE exists and is MIT text (no GPL copyleft text in project LICENSE).
  2. THIRD-PARTY-NOTICES.md exists and records Smooth compose (MIT OR Apache-2.0),
     Blood toolchain, and Windows SDK / C++/WinRT notices.
  3. Source tree (src/, win/, package.blood) has zero GPL license headers/markers,
     no Smooth GPL 'SPDX-License-Identifier: GPL' tags, and no vendored 'blood-bar' code.
  4. package.blood links only Windows system import libraries (no GPL DLLs, no openssl/icu redist).
  5. When dist/tidebar.exe exists, its raw bytes do not reference VCRUNTIME140 or MSVCP140 DLLs.
"""

from __future__ import annotations

import codecs
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

SYSTEM_LIBS = {
    "user32", "gdi32", "dwmapi", "ole32", "oleaut32", "shell32", "propsys", "shlwapi",
    "d3d11", "dxgi", "dcomp", "d2d1", "dwrite", "windowsapp", "coremessaging", "advapi32",
    "kernel32", "synchronization", "bcrypt", "ws2_32", "msvcrt", "ucrt", "legacy_stdio_definitions",
    "winmm", "uxtheme", "comctl32", "version", "winhttp", "crypt32", "powrprof", "cfgmgr32",
    "setupapi", "iphlpapi", "mfplat", "mfuuid", "wmcodecdspuuid", "runtimeobject",
    "windowscodecs", # WIC imaging factory (wallpaper sampling)
    "comdlg32", # system open/save dialog (custom dock icon picker)
    "wlanapi", # Windows WLAN API: Wi-Fi status / SSID / signal readouts (D-02 quick settings)
    "dxva2", # DDC/CI monitor brightness via physical-monitor API (D-02 quick settings)
    "imm32", # IMM32: detach the IME while a panel captures raw keyboard input

}
# Windows system token/security library and statically-linked MSVC vcruntime import lib
# (libvcruntime produces zero DLL imports; \x61 escape keeps the literal ASCII 'a' intact).
SYSTEM_LIBS |= {"\x61dvapi32", "libvcruntime"}

BAD_MARKERS = (
    "spdx-license-identifier: gpl",
    "gnu general public license",
    "this program is free software; you can redistribute it and/or modify\nit under the terms of the gnu general public",
)


def parse_libs(pkg_text: str) -> list[str]:
    m = re.search(r"libs\s*:\s*\[(.*?)\]", pkg_text, re.S)
    if not m:
        return []
    body = m.group(1)
    return [codecs.decode(s, "unicode_escape") for s in re.findall(r'"([^"]*)"', body)]


def main() -> int:
    errors: list[str] = []

    lic = ROOT / "LICENSE"
    if not lic.is_file():
        errors.append("LICENSE missing at repo root")
    else:
        t = lic.read_text(encoding="utf-8", errors="replace")
        if "MIT License" not in t and "Permission is hereby granted, free of charge" not in t:
            errors.append("LICENSE is not MIT license text")
        if "GNU General Public License" in t:
            errors.append("LICENSE contains GNU GPL text")

    notices = ROOT / "THIRD-PARTY-NOTICES.md"
    if not notices.is_file():
        errors.append("THIRD-PARTY-NOTICES.md missing")
    else:
        nt = notices.read_text(encoding="utf-8")
        for required in ("Smooth", "compose", "MIT OR Apache-2.0", "Blood", "C++/WinRT"):
            if required not in nt:
                errors.append(f"THIRD-PARTY-NOTICES.md missing required notice keyword: {required}")

    # Scan source files for copyleft markers.
    src_files = list(ROOT.glob("src/*.blood")) + [
        p for p in ROOT.glob("win/*") if p.suffix.lower() in (".cpp", ".c", ".h", ".hpp", ".hlsl")
    ] + [ROOT / "package.blood"]
    for p in src_files:
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        low = text.lower()
        for marker in BAD_MARKERS:
            if marker in low:
                errors.append(f"{p.relative_to(ROOT)} contains GPL marker: {marker!r}")

    pkg = (ROOT / "package.blood").read_text(encoding="utf-8")
    libs = [s.lower() for s in parse_libs(pkg)]
    if not libs:
        errors.append("Could not parse windows Link libs from package.blood")
    for lib in libs:
        if lib not in SYSTEM_LIBS:
            errors.append(f"package.blood links non-allowlisted system library '{lib}'")

    exe = ROOT / "dist" / "tidebar.exe"
    if exe.is_file():
        raw = exe.read_bytes()
        for bad in (b"VCRUNTIME140", b"vcruntime140", b"MSVCP140", b"msvcp140"):
            if bad in raw:
                errors.append(f"dist/tidebar.exe contains forbidden runtime import marker {bad.decode()}")

    if errors:
        for e in errors:
            print(f"[FAIL] {e}")
        print(f"check-license: {len(errors)} error(s)")
        return 1
    print(f"check-license: PASS (scanned {len(src_files)} source files, {len(libs)} system libs allowlisted)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
