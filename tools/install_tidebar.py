#!/usr/bin/env python3
"""Tidebar installer / uninstaller (PRD A-10, X-11, A-03; pure Python stdlib).

Installs a self-contained copy of Tidebar into the current user's profile, creates a Start Menu
shortcut, registers the standard per-user "Apps & features" uninstall entry, and optionally
enables per-user autostart. The uninstaller restores the native taskbar BEFORE deleting anything
(and refuses to continue when that restore fails, unless --force is given).

Usage (real mode - modifying actions require --yes):
    python tools/install_tidebar.py --install --yes
    python tools/install_tidebar.py --install --yes --src dist/release/Tidebar-0.1.0-win64.zip --autostart
    python tools/install_tidebar.py --uninstall --yes
    python tools/install_tidebar.py --uninstall --yes --purge-data
    python tools/install_tidebar.py --restore-only --yes

Sandbox mode (never touches the real registry, Start Menu, install dir or user data; no --yes):
    python tools/install_tidebar.py --install --root C:\\temp\\tidebar-sandbox --src dist/tidebar.exe
    python tools/install_tidebar.py --uninstall --root C:\\temp\\tidebar-sandbox
    python tools/install_tidebar.py --install --root C:\\temp\\tidebar-sandbox --dry-run

What gets installed (real mode defaults):
    %LOCALAPPDATA%\\Programs\\Tidebar\\tidebar.exe
    %LOCALAPPDATA%\\Programs\\Tidebar\\LICENSE
    %LOCALAPPDATA%\\Programs\\Tidebar\\THIRD-PARTY-NOTICES.md
    %LOCALAPPDATA%\\Programs\\Tidebar\\installer.py      (copy of this script, used by --uninstall)
    %APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Tidebar.lnk
    HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Tidebar
    HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run\\Tidebar  (only with --autostart)

Registry conventions mirror win/survival.cpp so the existing autostart toggle and the B6
`tb_uninst_*` enumerator see exactly the same values:
    Run value name       : "Tidebar" = "<quoted exe>" --minimized
    Uninstall subkey     : Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Tidebar
    DisplayName          : "Tidebar"
    DisplayVersion       : <version>            (default: version from package.blood)
    Publisher            : "Tidebar contributors (MIT)"
    DisplayIcon          : <exe>,0
    InstallLocation      : <install dir>
    UninstallString      : "<exe>" --uninstall
    QuietUninstallString : "<exe>" --uninstall --quiet
    NoModify=1, NoRepair=1, EstimatedSize=<KB>  (SystemComponent is NOT written, default 0)

Uninstall safety order:
    1. restore hook : run "<installed exe>" --restore  (timeout 8s, no console window)
                      -> if it fails or times out, uninstall ABORTS with exit code 2 unless --force
    2. stop only the installed exe's processes (WM_CLOSE, then terminate matching PID)
    3. delete HKCU\\...\\Run\\Tidebar, HKCU\\...\\Uninstall\\Tidebar, the Start Menu shortcut,
       and the installed files (installer.py, LICENSE, NOTICE, tidebar.exe);
       remove the install directory only when empty.
    4. user config is KEPT by default (%APPDATA%\\Tidebar + %LOCALAPPDATA%\\Tidebar);
       only --purge-data deletes those directories.

Sandbox mapping (--root <dir>):
    install dir   -> <root>/Programs/Tidebar/
    shortcut      -> <root>/StartMenu/Programs/Tidebar.lnk  (JSON placeholder, not a COM .lnk)
    registry      -> <root>/registry-sim.json               (full HKCU\\... keys as JSON objects)
    user data     -> <root>/AppData/Roaming/Tidebar, <root>/AppData/Local/Tidebar
    restore/close -> injectable hooks; default to successful no-ops recorded in backend.events

Exit codes: 0 ok; 1 general error; 2 uninstall aborted because the taskbar restore failed (or
--restore-only failed); 3 real-mode confirmation required (--yes missing).

This script never executes the source binary during --install (copy only; zip extraction uses
zipfile). The only process launch is the installed exe's `--restore` hook during uninstall.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
IS_WIN = os.name == "nt"

APP_NAME = "Tidebar"
DISPLAY_NAME = "Tidebar"
PUBLISHER = "Tidebar contributors (MIT)"
EXE_NAME = "tidebar.exe"
LNK_NAME = "Tidebar.lnk"
INSTALLER_NAME = "installer.py"
ZIP_EXE_CANDIDATES = ("Tidebar.exe", "tidebar.exe")
DOC_NAMES = ("LICENSE", "THIRD-PARTY-NOTICES.md")
OPTIONAL_EXTRA_FILES = ("RELEASE-NOTES.txt",)

UNINSTALL_SUBKEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Tidebar"
RUN_SUBKEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "Tidebar"
UNINSTALL_FULL_KEY = "HKCU\\" + UNINSTALL_SUBKEY
RUN_FULL_KEY = "HKCU\\" + RUN_SUBKEY
REGISTRY_SIM_NAME = "registry-sim.json"

VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._+-]*$")
RESTORE_TIMEOUT_S = 8.0
RESTORE_VISIBILITY_WAIT_S = 2.5
CLOSE_TIMEOUT_S = 4.0

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_RESTORE_FAILED = 2
EXIT_CONFIRM_REQUIRED = 3

WM_CLOSE = 0x0010
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_TERMINATE = 0x0001
PROCESS_SYNCHRONIZE = 0x00100000
TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = -1


# ---------------------------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------------------------
def quote_arg(arg: str) -> str:
    """Windows command-line quoting with the same escaping rules as win/survival.cpp::quote_arg."""
    out = ['"']
    backslashes = 0
    for ch in arg:
        if ch == "\\":
            backslashes += 1
            continue
        if ch == '"':
            out.append("\\" * (backslashes * 2 + 1))
            out.append('"')
            backslashes = 0
            continue
        if backslashes:
            out.append("\\" * backslashes)
            backslashes = 0
        out.append(ch)
    if backslashes:
        out.append("\\" * (backslashes * 2))
    out.append('"')
    return "".join(out)


def validate_version(value: str) -> bool:
    return isinstance(value, str) and bool(VERSION_RE.match(value.strip())) and len(value.strip()) <= 64


def parse_version_from_package(text: str) -> str:
    m = re.search(r'^\s*version\s*:\s*["\']([^"\']+)["\']', text, re.MULTILINE)
    if not m:
        raise ValueError("package.blood has no version field")
    version = m.group(1).strip()
    if not validate_version(version):
        raise ValueError(f"invalid version in package.blood: {version!r}")
    return version


def resolve_version(explicit: str | None, repo_root: Path) -> str:
    """Explicit --version (validated) or package.blood; "0.0.0" when no package.blood exists."""
    if explicit is not None:
        version = explicit.strip()
        if not validate_version(version):
            raise ValueError(f"invalid version string: {explicit!r}")
        return version
    pkg = Path(repo_root) / "package.blood"
    if pkg.is_file():
        return parse_version_from_package(pkg.read_text(encoding="utf-8", errors="replace"))
    return "0.0.0"


def build_uninstall_values(version: str, install_dir: Path, exe_path: Path, estimated_kb: int) -> dict:
    """Standard per-user Uninstall registry values (mirrors win/survival.cpp + Publisher/Quiet)."""
    exe = str(exe_path)
    quoted = quote_arg(exe)
    return {
        "DisplayName": DISPLAY_NAME,
        "DisplayVersion": version,
        "Publisher": PUBLISHER,
        "InstallLocation": str(install_dir),
        "DisplayIcon": exe + ",0",
        "UninstallString": quoted + " --uninstall",
        "QuietUninstallString": quoted + " --uninstall --quiet",
        "NoModify": 1,
        "NoRepair": 1,
        "EstimatedSize": int(estimated_kb),
    }


def build_autostart_command(exe_path: Path) -> str:
    # Matches win/survival.cpp::tb_surv_reg_autostart_enable: quote_arg(exe) + " --minimized".
    return quote_arg(str(exe_path)) + " --minimized"


@dataclass
class ShortcutSpec:
    path: str
    target: str
    arguments: str
    description: str
    icon_location: str
    icon_index: int
    working_dir: str


@dataclass
class RestoreResult:
    ok: bool
    detail: str
    skipped: bool = False


@dataclass
class CloseResult:
    ok: bool
    closed_pids: list
    forced_pids: list
    detail: str = ""


@dataclass
class SourceBundle:
    exe_path: Path
    license_path: Path
    notices_path: Path
    description: str
    temp_dir: str | None = None


def build_shortcut_spec(backend, install_dir: Path, dest_exe: Path) -> ShortcutSpec:
    return ShortcutSpec(
        path=str(backend.start_menu_lnk),
        target=str(dest_exe),
        arguments="",
        description="Tidebar — calm Windows 11 glass dock",
        icon_location=str(dest_exe),
        icon_index=0,
        working_dir=str(install_dir),
    )


def _cleanup_bundle(bundle: SourceBundle | None) -> None:
    if bundle and bundle.temp_dir:
        shutil.rmtree(bundle.temp_dir, ignore_errors=True)


def prepare_source(src_arg: str | None, repo_root: Path) -> SourceBundle:
    """Resolve the exe (and docs) to install without executing anything.

    Accepts a release .zip (extracts Tidebar.exe + LICENSE/THIRD-PARTY-NOTICES.md), a .exe file
    (docs come from repo_root), or a directory containing Tidebar.exe/tidebar.exe. When src_arg
    is None, uses <repo_root>/dist/tidebar.exe or <repo_root>/dist/release/Tidebar.exe.
    """
    repo_root = Path(repo_root)
    src: Path | None
    if src_arg is None:
        src = None
        for cand in (
            repo_root / "dist" / "tidebar.exe",
            repo_root / "dist" / "release" / "Tidebar.exe",
            repo_root / "dist" / "release" / "tidebar.exe",
        ):
            if cand.is_file():
                src = cand
                break
        if src is None:
            raise FileNotFoundError(
                "source exe not found (expected dist/tidebar.exe or dist/release/Tidebar.exe; pass --src)")
    else:
        src = Path(src_arg).expanduser()
        if not src.is_absolute():
            src = Path.cwd() / src
        if not src.exists():
            raise FileNotFoundError(f"source not found: {src}")

    if src.is_dir():
        exe = None
        for cand in ZIP_EXE_CANDIDATES:
            if (src / cand).is_file():
                exe = src / cand
                break
        if exe is None:
            raise FileNotFoundError(f"no Tidebar.exe/tidebar.exe inside directory: {src}")
        lic = src / "LICENSE" if (src / "LICENSE").is_file() else repo_root / "LICENSE"
        notices = (src / "THIRD-PARTY-NOTICES.md"
                   if (src / "THIRD-PARTY-NOTICES.md").is_file() else repo_root / "THIRD-PARTY-NOTICES.md")
        _require_source_docs(lic, notices)
        return SourceBundle(exe_path=exe, license_path=lic, notices_path=notices,
                            description=f"directory:{src}")

    if src.suffix.lower() == ".zip":
        tmp = tempfile.mkdtemp(prefix="tidebar-install-src-")
        try:
            with zipfile.ZipFile(src, "r") as zf:
                names = zf.namelist()

                def find_member(wanted: str) -> str | None:
                    for n in names:
                        base = n.replace("\\", "/").rstrip("/").split("/")[-1]
                        if base.lower() == wanted.lower():
                            return n
                    return None

                exe_name = None
                for cand in ZIP_EXE_CANDIDATES:
                    exe_name = find_member(cand)
                    if exe_name:
                        break
                if exe_name is None:
                    raise ValueError(f"release zip has no Tidebar.exe/tidebar.exe: {src}")
                exe = Path(tmp) / EXE_NAME
                exe.write_bytes(zf.read(exe_name))
                lic = Path(tmp) / "LICENSE"
                notices = Path(tmp) / "THIRD-PARTY-NOTICES.md"
                for doc, dest in (("LICENSE", lic), ("THIRD-PARTY-NOTICES.md", notices)):
                    member = find_member(doc)
                    if member:
                        dest.write_bytes(zf.read(member))
                if not lic.is_file():
                    if not (repo_root / "LICENSE").is_file():
                        raise FileNotFoundError("LICENSE not found in zip or repo root")
                    shutil.copyfile(repo_root / "LICENSE", lic)
                if not notices.is_file():
                    if not (repo_root / "THIRD-PARTY-NOTICES.md").is_file():
                        raise FileNotFoundError("THIRD-PARTY-NOTICES.md not found in zip or repo root")
                    shutil.copyfile(repo_root / "THIRD-PARTY-NOTICES.md", notices)
            return SourceBundle(exe_path=exe, license_path=lic, notices_path=notices,
                                description=f"zip:{src}", temp_dir=tmp)
        except Exception:
            shutil.rmtree(tmp, ignore_errors=True)
            raise

    # Plain executable file (not executed, copied only).
    if src.stat().st_size <= 0:
        raise ValueError(f"source exe is empty: {src}")
    lic = repo_root / "LICENSE"
    notices = repo_root / "THIRD-PARTY-NOTICES.md"
    _require_source_docs(lic, notices)
    return SourceBundle(exe_path=src, license_path=lic, notices_path=notices, description=f"file:{src}")


def _require_source_docs(lic: Path, notices: Path) -> None:
    if not lic.is_file():
        raise FileNotFoundError(f"LICENSE not found: {lic}")
    if not notices.is_file():
        raise FileNotFoundError(f"THIRD-PARTY-NOTICES.md not found: {notices}")


# ---------------------------------------------------------------------------------------------
# Win32 process helpers (real uninstall: close/terminate ONLY the installed exe path)
# ---------------------------------------------------------------------------------------------
_u32 = None
_k32 = None


if IS_WIN:
    from ctypes import wintypes as _wt

    class _PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", _wt.DWORD),
            ("cntUsage", _wt.DWORD),
            ("th32ProcessID", _wt.DWORD),
            ("th32DefaultHeapID", ctypes.c_void_p),
            ("th32ModuleID", _wt.DWORD),
            ("cntThreads", _wt.DWORD),
            ("th32ParentProcessID", _wt.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", _wt.DWORD),
            ("szExeFile", _wt.WCHAR * 260),
        ]


def _win32():
    global _u32, _k32
    if not IS_WIN:
        raise RuntimeError("real Windows process/registry operations are only available on Windows")
    if _u32 is None:
        from ctypes import wintypes as wt

        _u32 = ctypes.WinDLL("user32")
        _k32 = ctypes.WinDLL("kernel32")
        _u32.PostMessageW.argtypes = [wt.HWND, wt.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
        _u32.PostMessageW.restype = wt.BOOL
        _u32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
        _u32.GetWindowThreadProcessId.restype = wt.DWORD
        _k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        _k32.OpenProcess.restype = wt.HANDLE
        _k32.CloseHandle.argtypes = [wt.HANDLE]
        _k32.CloseHandle.restype = wt.BOOL
        _k32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
        _k32.TerminateProcess.restype = wt.BOOL
        _k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
        _k32.WaitForSingleObject.restype = wt.DWORD
        _k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
        _k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
        _k32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
        _k32.Process32FirstW.restype = wt.BOOL
        _k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
        _k32.Process32NextW.restype = wt.BOOL
        _k32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
        _k32.QueryFullProcessImageNameW.restype = wt.BOOL
    return _u32, _k32


def _norm_path(path) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def native_taskbar_visible() -> bool | None:
    """True/False when Explorer's Shell_TrayWnd exists, None when it is absent/unknown."""
    if not IS_WIN:
        return None
    try:
        from ctypes import wintypes as wt

        u = ctypes.WinDLL("user32")
        u.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
        u.FindWindowW.restype = wt.HWND
        u.IsWindowVisible.argtypes = [wt.HWND]
        u.IsWindowVisible.restype = wt.BOOL
        hwnd = u.FindWindowW("Shell_TrayWnd", None)
        if not hwnd:
            return None
        return bool(u.IsWindowVisible(hwnd))
    except Exception:  # noqa: BLE001
        return None


def _proc_image_path(k32, pid: int) -> str:
    from ctypes import wintypes as wt

    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(1024)
        if not k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return ""
        return _norm_path(buf.value)
    finally:
        k32.CloseHandle(h)


def find_pids_by_image_path(exe_path) -> list[int]:
    """PIDs whose full image path equals exe_path (case/separator-normalized); never includes self."""
    if not IS_WIN:
        return []
    _u, k32 = _win32()
    target = _norm_path(exe_path)
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == ctypes.c_void_p(INVALID_HANDLE_VALUE).value:
        return []
    pids: list[int] = []
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        if k32.Process32FirstW(snap, ctypes.byref(entry)):
            while True:
                pid = int(entry.th32ProcessID)
                if pid and pid != os.getpid() and _proc_image_path(k32, pid) == target:
                    pids.append(pid)
                if not k32.Process32NextW(snap, ctypes.byref(entry)):
                    break
    finally:
        k32.CloseHandle(snap)
    return pids


# ---------------------------------------------------------------------------------------------
# Backends
# ---------------------------------------------------------------------------------------------
class Backend:
    """Real Windows backend: real %LOCALAPPDATA% / %APPDATA% / HKCU registry / Start Menu .lnk."""

    sandbox = False

    def __init__(self):
        self.events: list[tuple] = []

    # ---- path mapping ------------------------------------------------------------------
    @staticmethod
    def _env_dir(var: str, *fallback_parts: str) -> Path:
        base = os.environ.get(var)
        if base:
            return Path(base)
        return Path(os.path.expanduser("~")).joinpath(*fallback_parts)

    @property
    def install_dir(self) -> Path:
        return self._env_dir("LOCALAPPDATA", "AppData", "Local") / "Programs" / "Tidebar"

    @property
    def start_menu_lnk(self) -> Path:
        return (self._env_dir("APPDATA", "AppData", "Roaming") / "Microsoft" / "Windows"
                / "Start Menu" / "Programs" / LNK_NAME)

    @property
    def user_data_dirs(self) -> list[Path]:
        return [
            self._env_dir("APPDATA", "AppData", "Roaming") / APP_NAME,
            self._env_dir("LOCALAPPDATA", "AppData", "Local") / APP_NAME,
        ]

    @property
    def registry_sim_path(self) -> Path | None:
        return None

    # ---- filesystem --------------------------------------------------------------------
    def ensure_dir(self, path: Path) -> None:
        Path(path).mkdir(parents=True, exist_ok=True)

    def copy_file(self, src: Path, dst: Path) -> None:
        dst = Path(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)

    def write_text(self, path: Path, text: str) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def remove_file(self, path: Path) -> bool:
        try:
            Path(path).unlink()
            return True
        except FileNotFoundError:
            return False

    def remove_dir_if_empty(self, path: Path) -> bool:
        try:
            Path(path).rmdir()
            return True
        except OSError:
            return False

    def rmtree(self, path: Path) -> bool:
        p = Path(path)
        if p.is_dir():
            shutil.rmtree(p)
            return True
        return False

    # ---- registry (HKCU, subkey relative) ---------------------------------------------
    def set_reg_values(self, subkey: str, values: dict) -> None:
        import winreg  # type: ignore

        key = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, subkey, 0,
                                 winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE)
        try:
            for name, value in values.items():
                if isinstance(value, bool):
                    value = int(value)
                if isinstance(value, int):
                    winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
                else:
                    winreg.SetValueEx(key, name, 0, winreg.REG_SZ, str(value))
        finally:
            winreg.CloseKey(key)

    def delete_reg_value(self, subkey: str, name: str) -> bool:
        import winreg  # type: ignore

        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_SET_VALUE)
        except FileNotFoundError:
            return False
        try:
            winreg.DeleteValue(key, name)
            return True
        except FileNotFoundError:
            return False
        finally:
            winreg.CloseKey(key)

    def delete_reg_key(self, subkey: str) -> bool:
        import winreg  # type: ignore

        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, subkey)
            return True
        except FileNotFoundError:
            return False

    def get_reg_value(self, subkey: str, name: str):
        import winreg  # type: ignore

        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_QUERY_VALUE)
        except OSError:
            return None
        try:
            value, _kind = winreg.QueryValueEx(key, name)
            return value
        except FileNotFoundError:
            return None
        finally:
            winreg.CloseKey(key)

    # ---- Start Menu shortcut -----------------------------------------------------------
    def write_shortcut(self, spec: ShortcutSpec) -> None:
        """Create a real Windows .lnk through PowerShell WScript.Shell (paths passed via env)."""
        if not IS_WIN:
            raise RuntimeError("real .lnk creation requires Windows")
        lnk = Path(spec.path)
        lnk.parent.mkdir(parents=True, exist_ok=True)
        script = (
            "$ErrorActionPreference = 'Stop'\n"
            "$sh = New-Object -ComObject WScript.Shell\n"
            "$l = $sh.CreateShortcut($env:TB_LNK_PATH)\n"
            "$l.TargetPath = $env:TB_LNK_TARGET\n"
            "if ($env:TB_LNK_ARGS) { $l.Arguments = $env:TB_LNK_ARGS }\n"
            "if ($env:TB_LNK_DESC) { $l.Description = $env:TB_LNK_DESC }\n"
            "if ($env:TB_LNK_ICON) { $l.IconLocation = $env:TB_LNK_ICON }\n"
            "if ($env:TB_LNK_WORKDIR) { $l.WorkingDirectory = $env:TB_LNK_WORKDIR }\n"
            "$l.Save()\n"
        )
        fd, script_path = tempfile.mkstemp(prefix="tidebar-lnk-", suffix=".ps1")
        try:
            with os.fdopen(fd, "w", encoding="utf-8-sig", newline="\r\n") as fh:
                fh.write(script)
            env = dict(os.environ)
            env.update({
                "TB_LNK_PATH": spec.path,
                "TB_LNK_TARGET": spec.target,
                "TB_LNK_ARGS": spec.arguments or "",
                "TB_LNK_DESC": spec.description or "",
                "TB_LNK_ICON": f"{spec.icon_location},{spec.icon_index}",
                "TB_LNK_WORKDIR": spec.working_dir or "",
            })
            proc = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", script_path],
                env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if proc.returncode != 0 or not lnk.is_file():
                raise RuntimeError(
                    f"Start Menu shortcut creation failed (rc={proc.returncode}): "
                    f"{((proc.stderr or '') + (proc.stdout or '')).strip()[:300]}")
        finally:
            try:
                os.unlink(script_path)
            except OSError:
                pass

    def delete_shortcut(self, path: Path) -> bool:
        return self.remove_file(path)

    # ---- process control ---------------------------------------------------------------
    def restore_taskbar(self, installed_exe: Path) -> RestoreResult:
        """Run `<installed exe> --restore` (8s timeout, no console window) before uninstalling."""
        exe = Path(installed_exe)
        if not exe.is_file():
            return RestoreResult(True, "skipped: installed exe not found", skipped=True)
        if not IS_WIN:
            return RestoreResult(False, "real taskbar restore requires Windows")
        try:
            proc = subprocess.run(
                [str(exe), "--restore"],
                timeout=RESTORE_TIMEOUT_S,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired:
            return RestoreResult(False, f"installed exe --restore timed out after {RESTORE_TIMEOUT_S:.0f}s")
        except OSError as exc:
            return RestoreResult(False, f"installed exe --restore could not start: {exc}")
        if proc.returncode != 0:
            tail = ((proc.stderr or "") + (proc.stdout or "")).strip()[-200:]
            return RestoreResult(False, f"installed exe --restore exited {proc.returncode}: {tail}")
        # Belt-and-braces (PRD A-10 "确认恢复原生任务栏"): a zero exit code is not enough if the
        # native taskbar window is still hidden (e.g. --restore not actually wired yet). Poll
        # briefly in case --restore delegated to a running instance and exited before it finished.
        visible = native_taskbar_visible()
        if visible is False:
            deadline = time.monotonic() + RESTORE_VISIBILITY_WAIT_S
            while time.monotonic() < deadline and visible is False:
                time.sleep(0.25)
                visible = native_taskbar_visible()
        if visible is False:
            return RestoreResult(False, "installed exe --restore exited 0 but Shell_TrayWnd is still hidden")
        suffix = "" if visible is True else " (Shell_TrayWnd not found; visibility not verified)"
        return RestoreResult(True, "installed exe --restore exited 0" + suffix)

    def close_instances(self, exe_path: Path) -> CloseResult:
        """Close/terminate ONLY processes whose image path matches the installed exe path."""
        if not IS_WIN:
            return CloseResult(True, [], [], "not Windows")
        target = _norm_path(exe_path)
        u32, k32 = _win32()
        pids = find_pids_by_image_path(exe_path)
        closed: list[int] = []
        if pids:
            from ctypes import wintypes as wt

            pid_set = set(pids)
            posted: set[int] = set()

            @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
            def _cb(hwnd, _lp):
                pid = wt.DWORD(0)
                u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value in pid_set:
                    u32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
                    posted.add(pid.value)
                return True

            u32.EnumWindows(_cb, 0)
            closed = sorted(posted)
            deadline = time.monotonic() + CLOSE_TIMEOUT_S
            while time.monotonic() < deadline:
                if not find_pids_by_image_path(exe_path):
                    return CloseResult(True, closed, [],
                                       f"closed {len(closed)} window(s); installed instances exited")
                time.sleep(0.15)
        remaining = find_pids_by_image_path(exe_path)
        forced: list[int] = []
        errors: list[str] = []
        for pid in remaining:
            h = k32.OpenProcess(PROCESS_TERMINATE | PROCESS_SYNCHRONIZE, False, pid)
            if not h:
                errors.append(f"OpenProcess({pid}) failed")
                continue
            try:
                if k32.TerminateProcess(h, 1):
                    k32.WaitForSingleObject(h, 2000)
                    forced.append(pid)
                else:
                    errors.append(f"TerminateProcess({pid}) failed")
            finally:
                k32.CloseHandle(h)
        still = find_pids_by_image_path(exe_path)
        detail = f"closed_windows={closed} forced={forced}" + (f" still_running={still}" if still else "")
        if errors:
            detail += " errors=" + "; ".join(errors)
        return CloseResult(not still, closed, forced, detail)


class SandboxBackend(Backend):
    """Sandbox backend: every path/registry/shortcut operation is mapped under `root`."""

    sandbox = True

    def __init__(self, root, restore_hook: Callable | None = None, close_hook: Callable | None = None):
        super().__init__()
        self.root = Path(root).resolve()
        self.restore_hook = restore_hook
        self.close_hook = close_hook
        self.restore_calls: list[str] = []
        self.close_calls: list[str] = []
        self.shortcut_calls: list[ShortcutSpec] = []

    @property
    def install_dir(self) -> Path:
        return self.root / "Programs" / "Tidebar"

    @property
    def start_menu_lnk(self) -> Path:
        return self.root / "StartMenu" / "Programs" / LNK_NAME

    @property
    def user_data_dirs(self) -> list[Path]:
        return [
            self.root / "AppData" / "Roaming" / APP_NAME,
            self.root / "AppData" / "Local" / APP_NAME,
        ]

    @property
    def registry_sim_path(self) -> Path | None:
        return self.root / REGISTRY_SIM_NAME

    # ---- simulated registry (JSON file) -------------------------------------------------
    def _load_reg(self) -> dict:
        p = self.registry_sim_path
        if p and p.is_file():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
            except (OSError, json.JSONDecodeError):
                return {}
        return {}

    def _save_reg(self, data: dict) -> None:
        p = self.registry_sim_path
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        os.replace(tmp, p)

    @staticmethod
    def _full_key(subkey: str) -> str:
        return "HKCU\\" + subkey

    def set_reg_values(self, subkey: str, values: dict) -> None:
        self.events.append(("set_reg_values", subkey))
        reg = self._load_reg()
        key = self._full_key(subkey)
        d = reg.get(key)
        if not isinstance(d, dict):
            d = {}
        for name, value in values.items():
            d[name] = int(value) if isinstance(value, bool) else (value if isinstance(value, (int, str)) else str(value))
        reg[key] = d
        self._save_reg(reg)

    def delete_reg_value(self, subkey: str, name: str) -> bool:
        self.events.append(("delete_reg_value", subkey, name))
        reg = self._load_reg()
        key = self._full_key(subkey)
        d = reg.get(key)
        if not isinstance(d, dict) or name not in d:
            return False
        del d[name]
        self._save_reg(reg)
        return True

    def delete_reg_key(self, subkey: str) -> bool:
        self.events.append(("delete_reg_key", subkey))
        reg = self._load_reg()
        key = self._full_key(subkey)
        if key not in reg:
            return False
        del reg[key]
        self._save_reg(reg)
        return True

    def get_reg_value(self, subkey: str, name: str):
        reg = self._load_reg()
        d = reg.get(self._full_key(subkey))
        if isinstance(d, dict):
            return d.get(name)
        return None

    # ---- simulated shortcut (JSON placeholder) ------------------------------------------
    def write_shortcut(self, spec: ShortcutSpec) -> None:
        self.events.append(("write_shortcut", spec.path))
        self.shortcut_calls.append(spec)
        p = Path(spec.path)
        p.parent.mkdir(parents=True, exist_ok=True)
        placeholder = {
            "sandbox_shortcut": True,
            "path": spec.path,
            "TargetPath": spec.target,
            "Arguments": spec.arguments,
            "Description": spec.description,
            "IconLocation": f"{spec.icon_location},{spec.icon_index}",
            "IconIndex": spec.icon_index,
            "WorkingDirectory": spec.working_dir,
        }
        p.write_text(json.dumps(placeholder, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    def delete_shortcut(self, path: Path) -> bool:
        self.events.append(("delete_shortcut", str(path)))
        return self.remove_file(path)

    # ---- filesystem event recording -----------------------------------------------------
    def copy_file(self, src: Path, dst: Path) -> None:
        self.events.append(("copy_file", str(dst)))
        super().copy_file(src, dst)

    def remove_file(self, path: Path) -> bool:
        self.events.append(("remove_file", str(path)))
        return super().remove_file(path)

    def remove_dir_if_empty(self, path: Path) -> bool:
        self.events.append(("remove_dir_if_empty", str(path)))
        return super().remove_dir_if_empty(path)

    def rmtree(self, path: Path) -> bool:
        self.events.append(("rmtree", str(path)))
        return super().rmtree(path)

    # ---- restore / close hooks ----------------------------------------------------------
    @staticmethod
    def _norm_restore(result) -> RestoreResult:
        if isinstance(result, RestoreResult):
            return result
        if isinstance(result, tuple) and len(result) >= 2:
            return RestoreResult(bool(result[0]), str(result[1]))
        if isinstance(result, bool):
            return RestoreResult(result, "restore_hook returned bool")
        if isinstance(result, dict):
            return RestoreResult(bool(result.get("ok")), str(result.get("detail", "restore_hook dict")))
        return RestoreResult(bool(result), f"restore_hook returned {result!r}")

    @staticmethod
    def _norm_close(result) -> CloseResult:
        if isinstance(result, CloseResult):
            return result
        if isinstance(result, tuple) and len(result) >= 3:
            return CloseResult(bool(result[0]), list(result[1]), list(result[2]),
                               str(result[3]) if len(result) > 3 else "close_hook tuple")
        if isinstance(result, bool):
            return CloseResult(result, [], [], "close_hook returned bool")
        if isinstance(result, dict):
            return CloseResult(bool(result.get("ok")), list(result.get("closed_pids", [])),
                               list(result.get("forced_pids", [])), str(result.get("detail", "")))
        return CloseResult(bool(result), [], [], f"close_hook returned {result!r}")

    def restore_taskbar(self, installed_exe: Path) -> RestoreResult:
        self.events.append(("restore", str(installed_exe)))
        self.restore_calls.append(str(installed_exe))
        if self.restore_hook is None:
            return RestoreResult(True, "sandbox: default restore hook ok (no-op)")
        try:
            return self._norm_restore(self.restore_hook(Path(installed_exe)))
        except Exception as exc:  # noqa: BLE001
            return RestoreResult(False, f"restore hook raised: {exc!r}")

    def close_instances(self, exe_path: Path) -> CloseResult:
        self.events.append(("close_instances", str(exe_path)))
        self.close_calls.append(str(exe_path))
        if self.close_hook is None:
            return CloseResult(True, [], [], "sandbox: default close hook ok (no-op)")
        try:
            return self._norm_close(self.close_hook(Path(exe_path)))
        except Exception as exc:  # noqa: BLE001
            return CloseResult(False, [], [], f"close hook raised: {exc!r}")


# ---------------------------------------------------------------------------------------------
# Install / uninstall core
# ---------------------------------------------------------------------------------------------
def install_tidebar(backend: Backend, *, src_arg: str | None = None, version: str | None = None,
                    autostart: bool = False, dry_run: bool = False,
                    repo_root: Path | None = None) -> tuple[int, dict]:
    """Install into the backend's mapped locations. Never executes the source binary."""
    repo_root = Path(repo_root) if repo_root is not None else ROOT
    bundle: SourceBundle | None = None
    ver: str | None = None
    try:
        ver = resolve_version(version, repo_root)
        bundle = prepare_source(src_arg, repo_root)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        return EXIT_ERROR, {
            "ok": False, "action": "install", "result": "source_error",
            "dry_run": bool(dry_run), "sandbox": bool(getattr(backend, "sandbox", False)),
            "installed": False, "version": ver, "error": str(exc), "errors": [str(exc)], "messages": [],
        }
    try:
        install_dir = backend.install_dir
        dest_exe = install_dir / EXE_NAME
        installer_dst = install_dir / INSTALLER_NAME
        license_dst = install_dir / "LICENSE"
        notices_dst = install_dir / "THIRD-PARTY-NOTICES.md"
        shortcut = build_shortcut_spec(backend, install_dir, dest_exe)
        source_files = [bundle.exe_path, bundle.license_path, bundle.notices_path, Path(__file__).resolve()]
        total_bytes = sum(p.stat().st_size for p in source_files if p.is_file())
        estimated_kb = max(1, (total_bytes + 1023) // 1024)
        values = build_uninstall_values(ver, install_dir, dest_exe, estimated_kb)
        autostart_cmd = build_autostart_command(dest_exe) if autostart else None

        result = {
            "ok": True,
            "action": "install",
            "result": "dry_run" if dry_run else "installed",
            "dry_run": bool(dry_run),
            "sandbox": bool(getattr(backend, "sandbox", False)),
            "installed": False,
            "already_installed": dest_exe.is_file(),
            "version": ver,
            "dir": str(install_dir),
            "exe": str(dest_exe),
            "source": bundle.description,
            "source_exe": str(bundle.exe_path),
            "uninstall_key": UNINSTALL_FULL_KEY,
            "uninstall_string": values["UninstallString"],
            "quiet_uninstall_string": values["QuietUninstallString"],
            "registry_values": values,
            "start_menu_lnk": shortcut.path,
            "shortcut": {
                "target": shortcut.target,
                "arguments": shortcut.arguments,
                "description": shortcut.description,
                "icon_location": shortcut.icon_location,
                "icon_index": shortcut.icon_index,
                "working_dir": shortcut.working_dir,
            },
            "autostart": bool(autostart),
            "autostart_command": autostart_cmd,
            "autostart_key": RUN_FULL_KEY if autostart else None,
            "files": [str(dest_exe), str(license_dst), str(notices_dst), str(installer_dst)],
            "installer_copy": str(installer_dst),
            "dry_run_plan": None,
            "errors": [],
            "messages": [],
        }

        if dry_run:
            result["dry_run_plan"] = {
                "copy_files": result["files"],
                "write_shortcut": asdict(shortcut),
                "registry_key": UNINSTALL_FULL_KEY,
                "registry_values": values,
                "autostart_value": autostart_cmd,
            }
            result["messages"].append("Dry run: no files, shortcuts or registry entries were written.")
            return EXIT_OK, result

        backend.ensure_dir(install_dir)
        backend.copy_file(bundle.exe_path, dest_exe)
        backend.copy_file(bundle.license_path, license_dst)
        backend.copy_file(bundle.notices_path, notices_dst)
        backend.copy_file(Path(__file__).resolve(), installer_dst)
        backend.write_shortcut(shortcut)
        backend.set_reg_values(UNINSTALL_SUBKEY, values)
        if autostart and autostart_cmd:
            backend.set_reg_values(RUN_SUBKEY, {RUN_VALUE_NAME: autostart_cmd})

        result["installed"] = True
        if autostart:
            result["messages"].append(f"Autostart enabled: {RUN_FULL_KEY}\\{RUN_VALUE_NAME} = {autostart_cmd}")
        else:
            result["messages"].append("Autostart not enabled (pass --autostart to enable).")
        result["messages"].append(f"Installed Tidebar {ver} to {install_dir}")
        result["messages"].append(f"UninstallString: {values['UninstallString']}")
        return EXIT_OK, result
    except Exception as exc:  # noqa: BLE001
        return EXIT_ERROR, {
            "ok": False, "action": "install", "result": "error",
            "dry_run": bool(dry_run), "sandbox": bool(getattr(backend, "sandbox", False)),
            "installed": False, "version": ver,
            "error": f"{type(exc).__name__}: {exc}", "errors": [f"{type(exc).__name__}: {exc}"],
            "messages": [],
        }
    finally:
        _cleanup_bundle(bundle)


def uninstall_tidebar(backend: Backend, *, force: bool = False, purge_data: bool = False,
                      dry_run: bool = False, restore_only: bool = False,
                      keep_user_data: bool = True, repo_root: Path | None = None) -> tuple[int, dict]:
    """Restore the taskbar first, then remove registration, shortcut and installed files.

    Returns (exit_code, result_dict). When the restore hook fails and --force is not set, the
    uninstall aborts (exit 2) without closing processes or deleting anything.
    """
    install_dir = backend.install_dir
    installed_exe = install_dir / EXE_NAME
    data_dirs = list(backend.user_data_dirs)
    result = {
        "ok": False,
        "action": "restore_only" if restore_only else "uninstall",
        "result": "pending",
        "dry_run": bool(dry_run),
        "sandbox": bool(getattr(backend, "sandbox", False)),
        "install_dir": str(install_dir),
        "installed_exe": str(installed_exe),
        "installed_exe_exists": installed_exe.is_file(),
        "restore": None,
        "closed": None,
        "removed": {
            "autostart_value": False,
            "uninstall_key": False,
            "start_menu_lnk": False,
            "files": [],
            "files_missing": [],
            "install_dir": False,
        },
        "user_data": {
            "purged": bool(purge_data),
            "kept": [str(p) for p in data_dirs if p.is_dir()],
            "removed": [],
        },
        "errors": [],
        "messages": [],
    }

    # ---- 1. Taskbar restore hook (safety gate) -----------------------------------------
    if dry_run:
        result["restore"] = {
            "ok": None, "dry_run": True, "forced": False,
            "skipped": not installed_exe.is_file(),
            "detail": "would run <installed exe> --restore before any change",
        }
        restored = True
    else:
        rr = backend.restore_taskbar(installed_exe)
        result["restore"] = {"ok": rr.ok, "detail": rr.detail, "forced": False, "skipped": rr.skipped}
        restored = rr.ok
        if not rr.ok:
            if force:
                result["restore"]["forced"] = True
                result["messages"].append(
                    "WARNING: taskbar restore failed but --force was given; continuing with uninstall.")
            else:
                result["ok"] = False
                if restore_only:
                    result["restored"] = False
                    result["result"] = "restore_failed"
                    result["error"] = f"Taskbar restore failed: {rr.detail}"
                    result["messages"].append(
                        "Restore check failed; nothing was uninstalled (--restore-only).")
                    return EXIT_RESTORE_FAILED, result
                result["result"] = "aborted_restore_failed"
                result["error"] = (
                    "Taskbar restore failed; uninstall aborted before deleting anything. "
                    "Re-run after restoring the native taskbar, or pass --force to override.")
                result["messages"].append(
                    "Uninstall aborted: taskbar restore failed and --force was not given. "
                    "No processes were stopped and no files/registry entries were removed.")
                return EXIT_RESTORE_FAILED, result

    if restore_only:
        ok = bool(restored) if not dry_run else True
        result["ok"] = ok
        result["restored"] = ok
        result["result"] = "restore_ok" if ok else ("dry_run" if dry_run else "restore_failed")
        if not ok:
            result["error"] = result["restore"].get("detail") or "restore failed"
        else:
            result["messages"].append("Restore check completed; nothing was uninstalled (--restore-only).")
        return (EXIT_OK if ok else EXIT_RESTORE_FAILED), result

    # ---- dry-run: read-only plan -------------------------------------------------------
    if dry_run:
        existing_autostart = backend.get_reg_value(RUN_SUBKEY, RUN_VALUE_NAME)
        existing_uninstall = backend.get_reg_value(UNINSTALL_SUBKEY, "DisplayName")
        known_files = [installed_exe, install_dir / INSTALLER_NAME, install_dir / "LICENSE",
                       install_dir / "THIRD-PARTY-NOTICES.md", install_dir / "RELEASE-NOTES.txt"]
        result["dry_run_plan"] = {
            "restore": result["restore"],
            "close_instances": str(installed_exe),
            "delete_reg_value": {"key": RUN_FULL_KEY, "name": RUN_VALUE_NAME, "present": existing_autostart is not None},
            "delete_reg_key": {"key": UNINSTALL_FULL_KEY, "present": existing_uninstall is not None},
            "delete_shortcut": {"path": str(backend.start_menu_lnk), "present": backend.start_menu_lnk.is_file()},
            "remove_files": [str(p) for p in known_files if p.is_file()],
            "remove_install_dir_if_empty": str(install_dir),
            "user_data": {"purge_data": bool(purge_data), "dirs": [str(p) for p in data_dirs if p.is_dir()]},
        }
        result["ok"] = True
        result["result"] = "dry_run"
        result["messages"].append("Dry run: no processes were stopped and nothing was removed.")
        return EXIT_OK, result

    # ---- 2. Stop only the installed exe's processes ------------------------------------
    cr = backend.close_instances(installed_exe)
    result["closed"] = {
        "ok": cr.ok,
        "closed_pids": list(cr.closed_pids),
        "forced_pids": list(cr.forced_pids),
        "detail": cr.detail,
    }
    if not cr.ok:
        msg = f"close_instances failed: {cr.detail}"
        result["errors"].append(msg)
        result["messages"].append("WARNING: " + msg)

    # ---- 3. Remove Run autostart value and Start Menu shortcut --------------------------
    removed = result["removed"]
    removed["autostart_value"] = bool(backend.delete_reg_value(RUN_SUBKEY, RUN_VALUE_NAME))
    removed["start_menu_lnk"] = bool(backend.delete_shortcut(backend.start_menu_lnk))

    # ---- 4. Remove installed files; remove dir only when empty -------------------------
    # The Uninstall registry key is removed LAST and only when no file removal failed, so a
    # locked/undeletable exe leaves a retry entry in Windows Settings instead of orphaning the app.
    known_files = [
        installed_exe,
        install_dir / INSTALLER_NAME,
        install_dir / "LICENSE",
        install_dir / "THIRD-PARTY-NOTICES.md",
        install_dir / "RELEASE-NOTES.txt",
    ]
    file_errors: list[str] = []
    for f in known_files:
        try:
            if backend.remove_file(f):
                removed["files"].append(str(f))
            else:
                removed["files_missing"].append(str(f))
        except OSError as exc:
            file_errors.append(f"remove {f}: {exc}")
            result["errors"].append(f"remove {f}: {exc}")
    leftover: list[str] = []
    if install_dir.is_dir():
        try:
            leftover = sorted(p.name for p in install_dir.iterdir())
        except OSError:
            leftover = []
    if install_dir.is_dir() and not leftover:
        removed["install_dir"] = bool(backend.remove_dir_if_empty(install_dir))
    elif leftover:
        result["messages"].append(f"Install directory kept with untracked leftover item(s): {leftover}")

    if file_errors:
        result["messages"].append(
            "Uninstall registry key kept because some installed files could not be removed; fix the "
            "lock/permission and re-run --uninstall.")
    else:
        removed["uninstall_key"] = bool(backend.delete_reg_key(UNINSTALL_SUBKEY))

    # ---- 5. User data: kept by default, removed only with --purge-data -----------------
    if purge_data:
        for d in data_dirs:
            try:
                if backend.rmtree(d):
                    result["user_data"]["removed"].append(str(d))
            except OSError as exc:
                result["errors"].append(f"purge {d}: {exc}")
        result["user_data"]["kept"] = [str(p) for p in data_dirs if p.is_dir()]
        if result["user_data"]["removed"]:
            result["messages"].append("Purged user data: " + ", ".join(result["user_data"]["removed"]))
        else:
            result["messages"].append("No user data directories were present to purge.")
    else:
        result["user_data"]["kept"] = [str(p) for p in data_dirs if p.is_dir()]
        kept_msg = ", ".join(result["user_data"]["kept"]) if result["user_data"]["kept"] else "(none present)"
        result["messages"].append(
            f"User data kept: {kept_msg}. Pass --purge-data to delete user settings/recovery data.")

    ok = not result["errors"] and cr.ok
    result["ok"] = ok
    result["result"] = "uninstalled" if ok else "uninstall_errors"
    if not ok and not result.get("error"):
        result["error"] = "; ".join(result["errors"]) or "close_instances failed"
    return (EXIT_OK if ok else EXIT_ERROR), result


# ---------------------------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    epilog = (
        "Examples (real mode requires --yes for every modifying action):\n"
        "  python tools/install_tidebar.py --install --yes\n"
        "  python tools/install_tidebar.py --install --yes --src dist/release/Tidebar-0.1.0-win64.zip --autostart\n"
        "  python tools/install_tidebar.py --uninstall --yes [--force] [--purge-data]\n"
        "  python tools/install_tidebar.py --restore-only --yes\n"
        "Sandbox mode (writes only under --root; never touches the real registry / Start Menu):\n"
        "  python tools/install_tidebar.py --install --root C:\\temp\\tb --src dist/tidebar.exe --autostart\n"
        "  python tools/install_tidebar.py --uninstall --root C:\\temp\\tb\n"
        "Output: a JSON summary is printed to stdout; progress messages go to stderr.\n"
        "Exit codes: 0 ok, 1 error, 2 uninstall aborted because taskbar restore failed, "
        "3 real-mode confirmation required (--yes).\n"
    )
    ap = argparse.ArgumentParser(
        prog="install_tidebar.py",
        description="Install / uninstall Tidebar for the current user (PRD A-10). Pure Python; "
                    "registry conventions mirror win/survival.cpp.",
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    grp = ap.add_mutually_exclusive_group(required=True)
    grp.add_argument("--install", action="store_true",
                     help="copy tidebar.exe + LICENSE + THIRD-PARTY-NOTICES.md + installer.py, create the "
                          "Start Menu shortcut and the HKCU Uninstall entry")
    grp.add_argument("--uninstall", action="store_true",
                     help="restore the native taskbar first, then remove autostart, Uninstall entry, "
                          "shortcut and installed files (keeps user data unless --purge-data)")
    grp.add_argument("--restore-only", action="store_true",
                     help="only run the taskbar restore check (<installed exe> --restore); remove nothing")
    ap.add_argument("--src", default=None,
                    help="source tidebar.exe or release zip (default: dist/tidebar.exe, then "
                         "dist/release/Tidebar.exe). Never executed by --install.")
    ap.add_argument("--version", default=None,
                    help="version for DisplayVersion (default: parsed from package.blood; 0.0.0 if absent)")
    ap.add_argument("--root", default=None,
                    help="sandbox root directory: maps install dir, Start Menu shortcut, registry-sim.json "
                         "and user data under <root>; disables the --yes requirement")
    ap.add_argument("--yes", action="store_true",
                    help="confirm modifying actions in real mode (required without --root unless --dry-run)")
    ap.add_argument("--dry-run", action="store_true",
                    help="validate inputs and print the planned actions without changing anything")
    ap.add_argument("--autostart", action="store_true",
                    help="(--install) write HKCU\\...\\Run\\Tidebar = \"<exe>\" --minimized")
    ap.add_argument("--force", action="store_true",
                    help="(--uninstall) continue even when the taskbar restore hook fails")
    ap.add_argument("--purge-data", action="store_true",
                    help="(--uninstall) also delete %%APPDATA%%\\Tidebar and %%LOCALAPPDATA%%\\Tidebar")
    ap.add_argument("--keep-user-data", action="store_true",
                    help="(--uninstall) explicitly keep user data (the default; conflicts with --purge-data)")
    ap.add_argument("--quiet", action="store_true", help="suppress progress messages on stderr")
    return ap


def _emit(result: dict) -> None:
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    sys.stdout.flush()


def _log(quiet: bool, msg: str) -> None:
    if not quiet:
        sys.stderr.write(f"[installer] {msg}\n")
        sys.stderr.flush()


def _validate_args(args) -> list[str]:
    errs: list[str] = []
    if args.install:
        if args.force:
            errs.append("--force is only valid with --uninstall")
        if args.purge_data or args.keep_user_data:
            errs.append("--purge-data/--keep-user-data are only valid with --uninstall")
    elif args.uninstall:
        if args.src is not None:
            errs.append("--src is only valid with --install")
        if args.version is not None:
            errs.append("--version is only valid with --install")
        if args.autostart:
            errs.append("--autostart is only valid with --install")
    elif args.restore_only:
        if args.src is not None or args.version is not None or args.autostart:
            errs.append("--src/--version/--autostart are only valid with --install")
        if args.force:
            errs.append("--force is only valid with --uninstall")
        if args.purge_data or args.keep_user_data:
            errs.append("--purge-data/--keep-user-data are only valid with --uninstall")
    if args.purge_data and args.keep_user_data:
        errs.append("--purge-data and --keep-user-data cannot be combined")
    return errs


def main(argv=None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    quiet = bool(args.quiet)
    errors = _validate_args(args)
    if errors:
        _emit({"ok": False, "error": "invalid_arguments", "errors": errors, "messages": []})
        return EXIT_ERROR

    real_mode = args.root is None
    action = "install" if args.install else ("uninstall" if args.uninstall else "restore_only")
    modifying = not args.dry_run
    if real_mode and modifying and not args.yes:
        _emit({
            "ok": False, "action": action, "error": "confirmation_required",
            "errors": ["real-mode install/uninstall/restore-only requires --yes (or pass --root <sandbox>)"],
            "messages": ["Nothing was changed. Re-run with --yes to confirm, or use --dry-run to preview."],
        })
        return EXIT_CONFIRM_REQUIRED

    if real_mode and not IS_WIN:
        _emit({"ok": False, "action": action, "error": "unsupported_platform",
               "errors": ["real mode requires Windows; use --root <sandbox> on other platforms"],
               "messages": []})
        return EXIT_ERROR

    if args.root is not None:
        backend: Backend = SandboxBackend(args.root)
        _log(quiet, f"sandbox mode: root={backend.root}")
    else:
        backend = Backend()
        _log(quiet, "real mode: HKCU registry, Start Menu and %LOCALAPPDATA% will be modified")

    try:
        if args.install:
            _log(quiet, f"installing ({'dry-run' if args.dry_run else 'real'}) ...")
            code, result = install_tidebar(
                backend, src_arg=args.src, version=args.version, autostart=args.autostart,
                dry_run=args.dry_run, repo_root=ROOT)
        elif args.uninstall:
            _log(quiet, f"uninstalling ({'dry-run' if args.dry_run else 'real'}) ...")
            code, result = uninstall_tidebar(
                backend, force=args.force, purge_data=args.purge_data, dry_run=args.dry_run,
                restore_only=False, keep_user_data=not args.purge_data, repo_root=ROOT)
        else:
            _log(quiet, f"restore-only check ({'dry-run' if args.dry_run else 'real'}) ...")
            code, result = uninstall_tidebar(
                backend, dry_run=args.dry_run, restore_only=True, repo_root=ROOT)
    except Exception as exc:  # noqa: BLE001
        code, result = EXIT_ERROR, {"ok": False, "action": action, "error": f"{type(exc).__name__}: {exc}",
                                    "errors": [f"{type(exc).__name__}: {exc}"], "messages": []}
    for msg in result.get("messages", []):
        _log(quiet, msg)
    _emit(result)
    return code


if __name__ == "__main__":
    sys.exit(main())
