#!/usr/bin/env python3
"""Pure-Python tests for tools/install_tidebar.py (PRD A-10).

Run directly:  python tools/test_installer.py   (exit code 0 iff every check passes)

All file, shortcut, registry and user-data operations run inside tempfile.mkdtemp() sandboxes
(SandboxBackend / --root). Nothing here touches the real HKCU registry, the real Start Menu, the
real %LOCALAPPDATA%\\Programs directory, or executes an installed Tidebar binary. The only
real-mode calls are --help and invalid/missing-confirmation argument validation, which return
before any backend action.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install_tidebar as I  # noqa: E402

REPO = Path(I.__file__).resolve().parent.parent
UN_KEY = "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Tidebar"
RUN_KEY = "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run"

results: list[tuple[str, bool, str]] = []


def check(name: str, cond, detail="") -> bool:
    ok = bool(cond)
    results.append((name, ok, str(detail)))
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail != "" else ""))
    return ok


def make_fake_exe(path: Path, tag: bytes = b"v1") -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"MZ" + b"tidebar-fake-exe-" + tag)
    return path


def make_mini_repo(root: Path, version: str = "0.9.9", exe_bytes: bytes = b"MZmini-repo-exe"):
    root = Path(root)
    (root / "dist").mkdir(parents=True, exist_ok=True)
    (root / "package.blood").write_text(f'Package {{\n    name: "tidebar"\n    version: "{version}"\n}}\n', encoding="utf-8")
    shutil.copyfile(REPO / "LICENSE", root / "LICENSE")
    shutil.copyfile(REPO / "THIRD-PARTY-NOTICES.md", root / "THIRD-PARTY-NOTICES.md")
    (root / "dist" / "tidebar.exe").write_bytes(exe_bytes)
    return root


def reg_of(root) -> dict:
    p = Path(root) / I.REGISTRY_SIM_NAME
    if not p.is_file():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def read_json(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    code = None
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = I.main(argv)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    text = out.getvalue()
    data = None
    if text.strip().startswith("{"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = None
    return code, data, err.getvalue(), text


class RecordingBackend(I.SandboxBackend):
    """Subclass that mocks write_shortcut to assert the exact ShortcutSpec passed in."""

    def __init__(self, root):
        super().__init__(root)
        self.recorded_shortcuts: list[I.ShortcutSpec] = []

    def write_shortcut(self, spec: I.ShortcutSpec) -> None:
        self.recorded_shortcuts.append(spec)
        super().write_shortcut(spec)


class LockedExeBackend(I.SandboxBackend):
    """Subclass whose remove_file refuses to delete the installed exe (simulates a file lock)."""

    def remove_file(self, path) -> bool:
        if Path(path).name == "tidebar.exe":
            self.events.append(("remove_file_denied", str(path)))
            raise PermissionError(f"simulated lock on {path}")
        return super().remove_file(path)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="tidebar-installer-test-"))
    try:
        src1 = make_fake_exe(tmp / "src" / "tidebar-src.exe", b"v1")

        # ================================================================
        # 1. Pure helpers: quoting, registry values, version, source prep
        # ================================================================
        check("quote_arg quotes paths with spaces",
              I.quote_arg(r"C:\Program Files\Tidebar\tidebar.exe") == r'"C:\Program Files\Tidebar\tidebar.exe"',
              I.quote_arg(r"C:\Program Files\Tidebar\tidebar.exe"))
        check("quote_arg doubles trailing backslashes like survival.cpp",
              I.quote_arg("C:\\dir\\") == '"C:\\dir\\\\"', I.quote_arg("C:\\dir\\"))
        check("quote_arg escapes embedded double quotes",
              I.quote_arg('a"b') == '"a\\"b"', I.quote_arg('a"b'))

        spaced_dir = Path(r"C:\Users\Some User\AppData\Local\Programs\Tidebar")
        spaced_exe = spaced_dir / "tidebar.exe"
        vals = I.build_uninstall_values("1.2.3", spaced_dir, spaced_exe, 2048)
        check("Uninstall value DisplayName/DisplayVersion/Publisher follow Windows conventions",
              vals["DisplayName"] == "Tidebar" and vals["DisplayVersion"] == "1.2.3"
              and vals["Publisher"] == "Tidebar contributors (MIT)", vals)
        check("Uninstall value paths with spaces are quoted",
              vals["UninstallString"] == f'"{spaced_exe}" --uninstall'
              and vals["QuietUninstallString"] == f'"{spaced_exe}" --uninstall --quiet'
              and vals["DisplayIcon"] == f"{spaced_exe},0"
              and vals["InstallLocation"] == str(spaced_dir),
              vals["UninstallString"])
        check("Uninstall values NoModify/NoRepair/EstimatedSize set, SystemComponent absent",
              vals["NoModify"] == 1 and vals["NoRepair"] == 1 and vals["EstimatedSize"] == 2048
              and "SystemComponent" not in vals, sorted(vals))
        check("autostart command matches survival.cpp (quoted exe + --minimized)",
              I.build_autostart_command(spaced_exe) == f'"{spaced_exe}" --minimized',
              I.build_autostart_command(spaced_exe))

        check("validate_version accepts semver-ish strings and rejects spaces/empty",
              I.validate_version("1.2.3-rc+4") and I.validate_version("0.1.0")
              and not I.validate_version("bad version!") and not I.validate_version(""))
        try:
            I.resolve_version("bad version!!", REPO)
            bad_explicit = False
        except ValueError:
            bad_explicit = True
        check("resolve_version rejects invalid explicit --version", bad_explicit)
        no_pkg_root = tmp / "no_pkg_repo"
        no_pkg_root.mkdir()
        check("resolve_version falls back to 0.0.0 when package.blood is absent",
              I.resolve_version(None, no_pkg_root) == "0.0.0", I.resolve_version(None, no_pkg_root))
        check("resolve_version parses repository package.blood",
              I.resolve_version(None, REPO) == I.parse_version_from_package((REPO / "package.blood").read_text(encoding="utf-8")))

        # prepare_source: mini repo default resolution + docs from repo root
        mini_repo = make_mini_repo(tmp / "mini_repo", "0.9.9", b"MZmini-repo-exe-bytes")
        bundle = I.prepare_source(None, mini_repo)
        check("prepare_source(None) resolves <repo>/dist/tidebar.exe",
              bundle.exe_path == mini_repo / "dist" / "tidebar.exe"
              and bundle.exe_path.read_bytes() == b"MZmini-repo-exe-bytes"
              and bundle.license_path == mini_repo / "LICENSE"
              and bundle.notices_path == mini_repo / "THIRD-PARTY-NOTICES.md",
              bundle.description)

        # prepare_source: release zip
        zbuild = tmp / "zipbuild"
        (zbuild).mkdir(parents=True, exist_ok=True)
        zip_exe_bytes = b"MZzip-release-exe"
        (zbuild / "Tidebar.exe").write_bytes(zip_exe_bytes)
        (zbuild / "LICENSE").write_text("ZIP-LICENSE-TEXT\n", encoding="utf-8")
        (zbuild / "THIRD-PARTY-NOTICES.md").write_text("ZIP-NOTICES-TEXT\n", encoding="utf-8")
        (zbuild / "RELEASE-NOTES.txt").write_text("Tidebar 2.0.0\n", encoding="utf-8")
        zip_path = tmp / "Tidebar-2.0.0-win64.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for name in ("Tidebar.exe", "LICENSE", "THIRD-PARTY-NOTICES.md", "RELEASE-NOTES.txt"):
                zf.write(zbuild / name, arcname=name)
        bzip = I.prepare_source(str(zip_path), REPO)
        try:
            check("prepare_source(zip) extracts Tidebar.exe bytes and docs",
                  bzip.exe_path.read_bytes() == zip_exe_bytes
                  and bzip.license_path.read_text(encoding="utf-8") == "ZIP-LICENSE-TEXT\n"
                  and bzip.notices_path.read_text(encoding="utf-8") == "ZIP-NOTICES-TEXT\n"
                  and bzip.temp_dir and Path(bzip.temp_dir).is_dir(), bzip.description)
        finally:
            I._cleanup_bundle(bzip)
        check("_cleanup_bundle removes extracted temp dir", not Path(bzip.temp_dir).exists())

        try:
            I.prepare_source(str(tmp / "does-not-exist.exe"), REPO)
            missing_rejected = False
        except FileNotFoundError:
            missing_rejected = True
        check("prepare_source rejects a missing source path", missing_rejected)

        bad_zip = tmp / "no-exe.zip"
        with zipfile.ZipFile(bad_zip, "w") as zf:
            zf.writestr("README.txt", "no exe here")
        try:
            I.prepare_source(str(bad_zip), REPO)
            bad_zip_rejected = False
        except ValueError:
            bad_zip_rejected = True
        check("prepare_source rejects a zip without Tidebar.exe", bad_zip_rejected)

        # ================================================================
        # 2. First-time install in sandbox
        # ================================================================
        root1 = tmp / "sb1"
        backend = RecordingBackend(root1)
        code, res = I.install_tidebar(backend, src_arg=str(src1), version="1.2.3", autostart=False)
        idir = backend.install_dir
        exe = idir / "tidebar.exe"
        lnk = backend.start_menu_lnk
        check("first install succeeds with expected summary keys",
              code == 0 and res["ok"] and res["installed"] is True and res["version"] == "1.2.3"
              and res["dir"] == str(idir) and res["uninstall_key"] == I.UNINSTALL_FULL_KEY
              and res["start_menu_lnk"] == str(lnk)
              and res["already_installed"] is False, res.get("result"))
        check("install dir contains tidebar.exe, LICENSE, THIRD-PARTY-NOTICES.md, installer.py",
              exe.read_bytes() == src1.read_bytes()
              and (idir / "LICENSE").read_bytes() == (REPO / "LICENSE").read_bytes()
              and (idir / "THIRD-PARTY-NOTICES.md").read_bytes() == (REPO / "THIRD-PARTY-NOTICES.md").read_bytes()
              and (idir / "installer.py").read_bytes() == Path(I.__file__).resolve().read_bytes()
              and sorted(p.name for p in idir.iterdir()) == ["LICENSE", "THIRD-PARTY-NOTICES.md", "installer.py", "tidebar.exe"],
              sorted(p.name for p in idir.iterdir()))

        sc = read_json(lnk)
        check("Start Menu shortcut placeholder records TargetPath/Arguments/IconLocation",
              sc["sandbox_shortcut"] is True and sc["TargetPath"] == str(exe)
              and sc["IconLocation"] == f"{exe},0" and sc["IconIndex"] == 0
              and sc["Arguments"] == "" and sc["WorkingDirectory"] == str(idir), sc)
        check("backend.write_shortcut received the exact ShortcutSpec (mock interface)",
              len(backend.recorded_shortcuts) == 1
              and backend.recorded_shortcuts[0].path == str(lnk)
              and backend.recorded_shortcuts[0].target == str(exe)
              and backend.recorded_shortcuts[0].icon_location == str(exe)
              and backend.recorded_shortcuts[0].icon_index == 0,
              backend.recorded_shortcuts[0] if backend.recorded_shortcuts else None)

        reg = reg_of(root1)
        uv = reg.get(UN_KEY, {})
        check("registry-sim.json has HKCU Uninstall\\Tidebar with standard values",
              uv.get("DisplayName") == "Tidebar" and uv.get("DisplayVersion") == "1.2.3"
              and uv.get("Publisher") == "Tidebar contributors (MIT)"
              and uv.get("InstallLocation") == str(idir)
              and uv.get("DisplayIcon") == f"{exe},0"
              and uv.get("UninstallString") == f'"{exe}" --uninstall'
              and uv.get("QuietUninstallString") == f'"{exe}" --uninstall --quiet'
              and uv.get("NoModify") == 1 and uv.get("NoRepair") == 1
              and isinstance(uv.get("EstimatedSize"), int) and uv["EstimatedSize"] > 0
              and "SystemComponent" not in uv, uv)
        check("install without --autostart writes no Run\\Tidebar value",
              "Tidebar" not in reg.get(RUN_KEY, {}), reg.get(RUN_KEY, {}))

        # ================================================================
        # 3. Idempotent reinstall
        # ================================================================
        src1.write_bytes(b"MZtidebar-fake-exe-v1b-updated")
        code2, res2 = I.install_tidebar(backend, src_arg=str(src1), version="1.2.4", autostart=False)
        reg2 = reg_of(root1)
        check("reinstall is idempotent: overwrites files, single Uninstall key, no duplicate entries",
              code2 == 0 and res2["ok"] and res2["installed"] is True and res2["already_installed"] is True
              and exe.read_bytes() == b"MZtidebar-fake-exe-v1b-updated"
              and reg2[UN_KEY]["DisplayVersion"] == "1.2.4"
              and len([k for k in reg2 if "Uninstall" in k]) == 1
              and len(list(idir.iterdir())) == 4
              and len(backend.shortcut_calls) == 2
              and read_json(lnk)["TargetPath"] == str(exe),
              f"keys={sorted(reg2)} files={sorted(p.name for p in idir.iterdir())}")

        # ================================================================
        # 4. --autostart install + uninstall clears it
        # ================================================================
        root_auto = tmp / "sb_auto"
        b_auto = I.SandboxBackend(root_auto)
        code, res = I.install_tidebar(b_auto, src_arg=str(src1), version="1.2.3", autostart=True)
        exe_auto = b_auto.install_dir / "tidebar.exe"
        reg_auto = reg_of(root_auto)
        check("--autostart writes Run\\Tidebar = quoted exe + --minimized",
              code == 0 and res["ok"] and res["autostart"] is True
              and res["autostart_command"] == f'"{exe_auto}" --minimized'
              and reg_auto.get(RUN_KEY, {}).get("Tidebar") == f'"{exe_auto}" --minimized',
              reg_auto.get(RUN_KEY))
        code_u, res_u = I.uninstall_tidebar(b_auto)
        reg_auto_after = reg_of(root_auto)
        check("uninstall removes the AutoStart Run value",
              code_u == 0 and res_u["ok"] and res_u["removed"]["autostart_value"] is True
              and "Tidebar" not in reg_auto_after.get(RUN_KEY, {}), reg_auto_after.get(RUN_KEY, {}))

        # ================================================================
        # 5. Paths containing spaces are quoted in registry and shortcut
        # ================================================================
        root_sp = tmp / "Root With Spaces"
        b_sp = I.SandboxBackend(root_sp)
        code, res = I.install_tidebar(b_sp, src_arg=str(src1), version="1.2.3", autostart=True)
        exe_sp = b_sp.install_dir / "tidebar.exe"
        reg_sp = reg_of(root_sp)
        check("paths with spaces: install dir and exe actually contain spaces",
              code == 0 and " " in str(exe_sp) and " " in str(b_sp.install_dir), str(exe_sp))
        check("paths with spaces: UninstallString/QuietUninstallString/DisplayIcon/InstallLocation correct",
              reg_sp[UN_KEY]["UninstallString"] == f'"{exe_sp}" --uninstall'
              and reg_sp[UN_KEY]["QuietUninstallString"] == f'"{exe_sp}" --uninstall --quiet'
              and reg_sp[UN_KEY]["DisplayIcon"] == f"{exe_sp},0"
              and reg_sp[UN_KEY]["InstallLocation"] == str(b_sp.install_dir),
              reg_sp[UN_KEY]["UninstallString"])
        check("paths with spaces: Run value and shortcut target/icon point at the spaced exe",
              reg_sp[RUN_KEY]["Tidebar"] == f'"{exe_sp}" --minimized'
              and read_json(b_sp.start_menu_lnk)["TargetPath"] == str(exe_sp)
              and read_json(b_sp.start_menu_lnk)["IconLocation"] == f"{exe_sp},0",
              reg_sp[RUN_KEY]["Tidebar"])

        # ================================================================
        # 6. Bad version path: rejected, nothing installed
        # ================================================================
        root_badv = tmp / "sb_badver"
        b_badv = I.SandboxBackend(root_badv)
        code, res = I.install_tidebar(b_badv, src_arg=str(src1), version="bad version!!")
        check("invalid --version rejected before any file/registry write",
              code != 0 and res["ok"] is False and res["installed"] is False
              and not b_badv.install_dir.exists() and not (root_badv / I.REGISTRY_SIM_NAME).exists()
              and b_badv.events == [], res.get("error"))
        bad_pkg_repo = tmp / "bad_pkg_repo"
        make_mini_repo(bad_pkg_repo, "0.9.9")
        (bad_pkg_repo / "package.blood").write_text('Package { version: "bad version!!" }\n', encoding="utf-8")
        b_badp = I.SandboxBackend(tmp / "sb_badpkg")
        code, res = I.install_tidebar(b_badp, src_arg=None, repo_root=bad_pkg_repo)
        check("malformed package.blood version rejected without installing",
              code != 0 and res["ok"] is False and "version" in res.get("error", "").lower()
              and not b_badp.install_dir.exists(), res.get("error"))

        # ================================================================
        # 7. Dry-run install writes nothing and reports a plan
        # ================================================================
        root_dry = tmp / "sb_dry"
        b_dry = I.SandboxBackend(root_dry)
        code, res = I.install_tidebar(b_dry, src_arg=str(src1), version="1.2.3", autostart=True, dry_run=True)
        planned = res.get("dry_run_plan") or {}
        check("install --dry-run returns plan and touches nothing",
              code == 0 and res["ok"] and res["dry_run"] is True and res["installed"] is False
              and not root_dry.exists() and b_dry.events == []
              and planned.get("registry_key") == I.UNINSTALL_FULL_KEY
              and planned.get("registry_values", {}).get("DisplayName") == "Tidebar"
              and str(planned.get("autostart_value", "")).endswith("--minimized")
              and planned.get("write_shortcut", {}).get("target", "").endswith("tidebar.exe"),
              planned.get("autostart_value"))

        # ================================================================
        # 8. Install from release zip
        # ================================================================
        root_zip = tmp / "sb_zip"
        b_zip = I.SandboxBackend(root_zip)
        code, res = I.install_tidebar(b_zip, src_arg=str(zip_path), version="2.0.0")
        check("install from release zip copies Tidebar.exe + docs from the archive",
              code == 0 and res["ok"] and res["installed"] is True
              and (b_zip.install_dir / "tidebar.exe").read_bytes() == zip_exe_bytes
              and (b_zip.install_dir / "LICENSE").read_text(encoding="utf-8") == "ZIP-LICENSE-TEXT\n"
              and (b_zip.install_dir / "THIRD-PARTY-NOTICES.md").read_text(encoding="utf-8") == "ZIP-NOTICES-TEXT\n",
              res.get("source"))

        # ================================================================
        # 9. Uninstall: restore -> close -> delete order, default keeps user data
        # ================================================================
        root_un = tmp / "sb_uninstall"
        b_un = I.SandboxBackend(root_un)
        code, res = I.install_tidebar(b_un, src_arg=str(src1), version="1.2.3", autostart=True)
        exe_un = b_un.install_dir / "tidebar.exe"
        lnk_un = b_un.start_menu_lnk
        for d in b_un.user_data_dirs:
            d.mkdir(parents=True, exist_ok=True)
            (d / "settings.json").write_text('{"theme":"liquid"}', encoding="utf-8")
        order: list[str] = []
        b_un.restore_hook = lambda p: (order.append("restore"), I.RestoreResult(True, "seam restore ok"))[1]
        b_un.close_hook = lambda p: (order.append("close"), I.CloseResult(True, [4321], [], "seam close ok"))[1]
        b_un.events.clear()
        code, res = I.uninstall_tidebar(b_un)
        ev = [e[0] for e in b_un.events]
        first_remove = min(i for i, x in enumerate(ev)
                           if x in ("delete_reg_value", "delete_reg_key", "delete_shortcut", "remove_file"))
        check("uninstall succeeds and calls restore then close (hooks + recorded events)",
              code == 0 and res["ok"] and res["result"] == "uninstalled"
              and order == ["restore", "close"]
              and b_un.restore_calls == [str(exe_un)] and b_un.close_calls == [str(exe_un)]
              and res["restore"]["ok"] is True and res["closed"]["ok"] is True
              and res["closed"]["closed_pids"] == [4321], res.get("errors"))
        check("call order is restore -> close -> registry/shortcut/file removals",
              ev.index("restore") < ev.index("close_instances") < first_remove and ev[0] == "restore",
              ev)
        check("uninstall removes Uninstall key, Run value, Start Menu shortcut and all installed files",
              res["removed"]["uninstall_key"] is True and res["removed"]["autostart_value"] is True
              and res["removed"]["start_menu_lnk"] is True and res["removed"]["install_dir"] is True
              and not lnk_un.exists() and not b_un.install_dir.exists()
              and all(str(b_un.install_dir / n) in res["removed"]["files"]
                      for n in ("tidebar.exe", "LICENSE", "THIRD-PARTY-NOTICES.md", "installer.py"))
              and UN_KEY not in reg_of(root_un) and "Tidebar" not in reg_of(root_un).get(RUN_KEY, {}),
              res["removed"])
        check("user data is kept by default after uninstall",
              res["user_data"]["purged"] is False
              and all(d.is_dir() and (d / "settings.json").is_file() for d in b_un.user_data_dirs)
              and len(res["user_data"]["kept"]) == 2, res["user_data"])

        # ================================================================
        # 10. Restore failure without --force aborts before deleting anything
        # ================================================================
        root_fail = tmp / "sb_restore_fail"
        b_fail = I.SandboxBackend(root_fail,
                                  restore_hook=lambda p: I.RestoreResult(False, "simulated taskbar restore failure"))
        code, res = I.install_tidebar(b_fail, src_arg=str(src1), version="1.2.3", autostart=True)
        exe_fail = b_fail.install_dir / "tidebar.exe"
        lnk_fail = b_fail.start_menu_lnk
        b_fail.events.clear()
        code, res = I.uninstall_tidebar(b_fail, force=False)
        check("restore failure without --force aborts with exit 2 and leaves everything intact",
              code == I.EXIT_RESTORE_FAILED == 2 and res["ok"] is False
              and res["result"] == "aborted_restore_failed"
              and res["restore"]["ok"] is False and "simulated" in res["restore"]["detail"]
              and exe_fail.is_file() and lnk_fail.is_file()
              and UN_KEY in reg_of(root_fail)
              and "Tidebar" in reg_of(root_fail).get(RUN_KEY, {})
              and b_fail.close_calls == [] and [e[0] for e in b_fail.events] == ["restore"]
              and res["removed"]["files"] == [] and res["removed"]["uninstall_key"] is False,
              res.get("result"))

        # ================================================================
        # 11. Restore failure with --force continues and completes uninstall
        # ================================================================
        root_force = tmp / "sb_restore_force"
        b_force = I.SandboxBackend(root_force,
                                   restore_hook=lambda p: I.RestoreResult(False, "simulated taskbar restore failure"))
        code, res = I.install_tidebar(b_force, src_arg=str(src1), version="1.2.3", autostart=True)
        exe_force = b_force.install_dir / "tidebar.exe"
        b_force.events.clear()
        code, res = I.uninstall_tidebar(b_force, force=True)
        check("restore failure with --force continues and completes uninstall",
              code == 0 and res["ok"] is True and res["restore"]["ok"] is False
              and res["restore"]["forced"] is True
              and b_force.close_calls == [str(exe_force)]
              and not b_force.install_dir.exists() and not b_force.start_menu_lnk.exists()
              and UN_KEY not in reg_of(root_force) and "Tidebar" not in reg_of(root_force).get(RUN_KEY, {})
              and any("--force" in m for m in res["messages"]), res.get("messages"))

        # ================================================================
        # 12. --restore-only: restore check without uninstalling
        # ================================================================
        root_ro = tmp / "sb_restore_only"
        b_ro = I.SandboxBackend(root_ro)
        code, res = I.install_tidebar(b_ro, src_arg=str(src1), version="1.2.3", autostart=False)
        b_ro.restore_hook = lambda p: I.RestoreResult(True, "seam restore-only ok")
        b_ro.events.clear()
        code, res = I.uninstall_tidebar(b_ro, restore_only=True)
        check("--restore-only runs the restore hook and removes nothing",
              code == 0 and res["ok"] is True and res["action"] == "restore_only"
              and res["restored"] is True and res["restore"]["ok"] is True
              and b_ro.restore_calls == [str(b_ro.install_dir / "tidebar.exe")]
              and (b_ro.install_dir / "tidebar.exe").is_file() and b_ro.start_menu_lnk.is_file()
              and UN_KEY in reg_of(root_ro) and [e[0] for e in b_ro.events] == ["restore"],
              res.get("result"))
        root_ro2 = tmp / "sb_restore_only_fail"
        b_ro2 = I.SandboxBackend(root_ro2, restore_hook=lambda p: I.RestoreResult(False, "restore-only failed"))
        I.install_tidebar(b_ro2, src_arg=str(src1), version="1.2.3", autostart=False)
        code, res = I.uninstall_tidebar(b_ro2, restore_only=True)
        check("--restore-only with a failing restore returns exit 2 and keeps files",
              code == I.EXIT_RESTORE_FAILED and res["ok"] is False and res["restored"] is False
              and (b_ro2.install_dir / "tidebar.exe").is_file() and b_ro2.start_menu_lnk.is_file(),
              res.get("result"))

        # ================================================================
        # 13. --purge-data deletes user data; default/--keep-user-data keeps it
        # ================================================================
        root_purge = tmp / "sb_purge"
        b_purge = I.SandboxBackend(root_purge)
        I.install_tidebar(b_purge, src_arg=str(src1), version="1.2.3", autostart=False)
        for d in b_purge.user_data_dirs:
            d.mkdir(parents=True, exist_ok=True)
            (d / "settings.json").write_text("{}", encoding="utf-8")
        code, res = I.uninstall_tidebar(b_purge, purge_data=True)
        check("--purge-data removes both roaming and local Tidebar user data dirs",
              code == 0 and res["ok"] is True and res["user_data"]["purged"] is True
              and len(res["user_data"]["removed"]) == 2
              and res["user_data"]["kept"] == []
              and all(not d.exists() for d in b_purge.user_data_dirs),
              res["user_data"])

        root_keep = tmp / "sb_keepdata"
        b_keep = I.SandboxBackend(root_keep)
        I.install_tidebar(b_keep, src_arg=str(src1), version="1.2.3", autostart=False)
        for d in b_keep.user_data_dirs:
            d.mkdir(parents=True, exist_ok=True)
            (d / "settings.json").write_text("{}", encoding="utf-8")
        code, res = I.uninstall_tidebar(b_keep, purge_data=False, keep_user_data=True)
        check("explicit keep_user_data keeps both user data dirs",
              code == 0 and res["ok"] is True and res["user_data"]["purged"] is False
              and all(d.is_dir() for d in b_keep.user_data_dirs)
              and any("kept" in m.lower() or "User data kept" in m for m in res["messages"]),
              res["messages"])

        # ================================================================
        # 14. Idempotent uninstall when already removed + dry-run uninstall
        # ================================================================
        root_idem = tmp / "sb_idem"
        b_idem = I.SandboxBackend(root_idem)
        I.install_tidebar(b_idem, src_arg=str(src1), version="1.2.3", autostart=True)
        code1, res1 = I.uninstall_tidebar(b_idem)
        b_idem.events.clear()
        code2, res2 = I.uninstall_tidebar(b_idem)
        check("second uninstall is a safe no-op (exit 0, nothing reported removed)",
              code1 == 0 and code2 == 0 and res2["ok"] is True
              and res2["removed"]["uninstall_key"] is False
              and res2["removed"]["autostart_value"] is False
              and res2["removed"]["start_menu_lnk"] is False
              and res2["removed"]["files"] == [] and res2["errors"] == [],
              res2["removed"])

        root_udry = tmp / "sb_un_dry"
        b_udry = I.SandboxBackend(root_udry)
        I.install_tidebar(b_udry, src_arg=str(src1), version="1.2.3", autostart=True)
        b_udry.events.clear()
        b_udry.restore_calls.clear()
        code, res = I.uninstall_tidebar(b_udry, dry_run=True)
        plan = res.get("dry_run_plan") or {}
        check("uninstall --dry-run plans without calling hooks or removing anything",
              code == 0 and res["ok"] is True and res["dry_run"] is True and res["result"] == "dry_run"
              and b_udry.events == [] and b_udry.restore_calls == [] and b_udry.close_calls == []
              and (b_udry.install_dir / "tidebar.exe").is_file() and b_udry.start_menu_lnk.is_file()
              and UN_KEY in reg_of(root_udry)
              and plan.get("delete_reg_key", {}).get("present") is True
              and plan.get("delete_reg_value", {}).get("present") is True
              and plan.get("delete_shortcut", {}).get("present") is True,
              plan)

        # File removal failure: Uninstall key must be kept as a retry entry; error reported.
        root_lock = tmp / "sb_locked"
        b_lock = LockedExeBackend(root_lock)
        I.install_tidebar(b_lock, src_arg=str(src1), version="1.2.3", autostart=True)
        b_lock.events.clear()
        code, res = I.uninstall_tidebar(b_lock)
        check("locked installed exe: uninstall reports error and keeps Uninstall key for retry",
              code == I.EXIT_ERROR and res["ok"] is False and res["result"] == "uninstall_errors"
              and res["removed"]["uninstall_key"] is False and UN_KEY in reg_of(root_lock)
              and any("remove " in e for e in res["errors"])
              and any("Uninstall registry key kept" in m for m in res["messages"])
              and (b_lock.install_dir / "tidebar.exe").is_file()
              and (b_lock.install_dir / "LICENSE").is_file() is False,
              res.get("errors"))

        # ================================================================
        # 15. CLI end-to-end inside sandbox (--root)
        # ================================================================
        root_cli = tmp / "sb_cli"
        code, data, err, _ = run_cli([
            "--install", "--root", str(root_cli), "--src", str(src1),
            "--version", "2.0.0", "--autostart", "--quiet",
        ])
        cli_idir = root_cli / "Programs" / "Tidebar"
        check("CLI --install --root end-to-end (JSON summary, files, shortcut, registry)",
              code == 0 and data and data["ok"] and data["installed"] is True
              and data["version"] == "2.0.0" and data["dir"] == str(cli_idir)
              and data["uninstall_key"] == UN_KEY
              and data["start_menu_lnk"] == str(root_cli / "StartMenu" / "Programs" / "Tidebar.lnk")
              and (cli_idir / "tidebar.exe").is_file()
              and (root_cli / "StartMenu" / "Programs" / "Tidebar.lnk").is_file()
              and UN_KEY in reg_of(root_cli) and RUN_KEY in reg_of(root_cli),
              data.get("result") if data else "no json")
        check("CLI --quiet suppresses stderr progress while stdout stays valid JSON",
              err == "" and data is not None, repr(err[:80]))

        code, data, err, _ = run_cli(["--uninstall", "--root", str(root_cli), "--quiet"])
        check("CLI --uninstall --root end-to-end removes everything",
              code == 0 and data and data["ok"] and data["result"] == "uninstalled"
              and not cli_idir.exists()
              and not (root_cli / "StartMenu" / "Programs" / "Tidebar.lnk").exists()
              and UN_KEY not in reg_of(root_cli)
              and "Tidebar" not in reg_of(root_cli).get(RUN_KEY, {}),
              data.get("result") if data else "no json")

        # CLI --keep-user-data vs --purge-data
        root_cli2 = tmp / "sb_cli_data"
        run_cli(["--install", "--root", str(root_cli2), "--src", str(src1), "--version", "1.0.0", "--quiet"])
        for sub in ("AppData/Roaming/Tidebar", "AppData/Local/Tidebar"):
            d = root_cli2 / sub
            d.mkdir(parents=True, exist_ok=True)
            (d / "keep.txt").write_text("x", encoding="utf-8")
        code, data, _, _ = run_cli(["--uninstall", "--root", str(root_cli2), "--keep-user-data", "--quiet"])
        kept_ok = code == 0 and data["ok"] and all(
            (root_cli2 / sub / "keep.txt").is_file() for sub in ("AppData/Roaming/Tidebar", "AppData/Local/Tidebar"))
        check("CLI --uninstall --keep-user-data preserves user data", kept_ok, data.get("user_data") if data else None)

        run_cli(["--install", "--root", str(root_cli2), "--src", str(src1), "--version", "1.0.0", "--quiet"])
        code, data, _, _ = run_cli(["--uninstall", "--root", str(root_cli2), "--purge-data", "--quiet"])
        check("CLI --uninstall --purge-data deletes user data",
              code == 0 and data["ok"] and data["user_data"]["purged"] is True
              and not (root_cli2 / "AppData/Roaming/Tidebar").exists()
              and not (root_cli2 / "AppData/Local/Tidebar").exists(),
              data.get("user_data") if data else None)

        # CLI --restore-only in sandbox
        root_cli3 = tmp / "sb_cli_restore"
        run_cli(["--install", "--root", str(root_cli3), "--src", str(src1), "--version", "1.0.0", "--quiet"])
        code, data, _, _ = run_cli(["--restore-only", "--root", str(root_cli3), "--quiet"])
        check("CLI --restore-only --root runs restore and keeps files",
              code == 0 and data and data["ok"] and data["action"] == "restore_only"
              and (root_cli3 / "Programs" / "Tidebar" / "tidebar.exe").is_file(),
              data.get("result") if data else "no json")

        # CLI --dry-run in sandbox
        root_cli_dry = tmp / "sb_cli_dry"
        code, data, _, _ = run_cli([
            "--install", "--root", str(root_cli_dry), "--src", str(src1),
            "--version", "1.0.0", "--autostart", "--dry-run", "--quiet",
        ])
        check("CLI --install --dry-run writes nothing in sandbox",
              code == 0 and data and data["ok"] and data["dry_run"] is True
              and not root_cli_dry.exists(), data.get("result") if data else "no json")

        # ================================================================
        # 16. Argument validation and real-mode confirmation gate
        # ================================================================
        code, data, _, _ = run_cli(["--install", "--root", str(tmp / "conflict"), "--purge-data"])
        check("--purge-data with --install rejected as invalid_arguments",
              code != 0 and data and data["error"] == "invalid_arguments", data)
        code, data, _, _ = run_cli(["--uninstall", "--root", str(tmp / "conflict"), "--src", str(src1)])
        check("--src with --uninstall rejected as invalid_arguments",
              code != 0 and data and data["error"] == "invalid_arguments", data)
        code, data, _, _ = run_cli(["--uninstall", "--root", str(tmp / "conflict"), "--purge-data", "--keep-user-data"])
        check("--purge-data + --keep-user-data rejected",
              code != 0 and data and data["error"] == "invalid_arguments", data)

        code, data, err, help_text = run_cli(["--help"])
        check("--help exits 0 and documents --install/--uninstall/--restore-only",
              code == 0 and "--install" in help_text and "--uninstall" in help_text
              and "--restore-only" in help_text and "--root" in help_text and "--yes" in help_text,
              f"code={code}")

        # Real mode without --yes: confirmation gate returns before any backend action.
        code, data, _, _ = run_cli(["--install"])
        check("real-mode --install without --yes returns exit 3 confirmation_required",
              code == I.EXIT_CONFIRM_REQUIRED == 3 and data and data["error"] == "confirmation_required", data)
        code, data, _, _ = run_cli(["--uninstall"])
        check("real-mode --uninstall without --yes returns exit 3 confirmation_required",
              code == I.EXIT_CONFIRM_REQUIRED == 3 and data and data["error"] == "confirmation_required", data)
        code, data, _, _ = run_cli(["--restore-only"])
        check("real-mode --restore-only without --yes returns exit 3 confirmation_required",
              code == I.EXIT_CONFIRM_REQUIRED == 3 and data and data["error"] == "confirmation_required", data)

        code, _, _, _ = run_cli(["--bogus-flag"])
        check("unknown flag exits 2 (argparse)", code == 2, code)
        code, _, _, _ = run_cli(["--install", "--uninstall"])
        check("mutually exclusive actions exit 2 (argparse)", code == 2, code)
        code, _, _, _ = run_cli([])
        check("missing action exits 2 (argparse)", code == 2, code)
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        check("unexpected_test_exception", False, "see traceback above")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    failed = [r for r in results if not r[1]]
    print(f"SUMMARY {len(results) - len(failed)}/{len(results)} checks passed")
    return 0 if results and not failed else 1


if __name__ == "__main__":
    sys.exit(main())
