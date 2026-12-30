#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tidebar contributors
#
# Headless render interface derived from Smooth relative sources:
#   - crates/shell/src/render.rs (Smooth commit 1f8b2cc07c88b0a524974bae6487ce537c1d9786)
#   - crates/shell/src/main.rs   (Smooth commit 1f8b2cc07c88b0a524974bae6487ce537c1d9786)
# Smooth's shell crate is licensed GPL-3.0-only (see smooth/Cargo.toml and smooth/LICENSE);
# this port/harness is GPL-3.0-only (see LICENSE and NOTICE.md in this repository).
"""Capture and compare Smooth/Tidebar headless renders and layers.

Only ever invokes binaries in ``--render`` mode (never desktop mode).  No network
access is used or required.

Subcommands
-----------
export
    Render static scenes and ``--render layers`` batches into ``--out`` and write
    ``manifest.json`` (pixels + geometry baseline) and a separate
    ``overflow.json`` (``does not fit: ...`` stderr lines, never mixed into the
    pixel baseline).  Default selection is the full 144-case matrix
    (6 scenes x 2 themes x 3 languages x 4 scales); ``--smoke`` selects 6 cases.

compare
    Compare candidate static pixels (rendered via ``--candidate-exe`` or read
    from ``--candidate-dir``) against a reference export directory.  Produces
    regional geometry statistics, hotspot lists, robust local-diff heatmaps,
    layer coverage/geometry checks and a JSON report.  Exits 0 on pass, 1 on
    mismatch/partial/failure, 2 on invalid CLI selection/configuration.

A ``.py`` executable path is launched with ``sys.executable`` (useful for fixture
harnesses); other paths are launched directly.  Always pass an absolute or
explicit executable path for the reference; the default search looks at
``$SMOOTH_REFERENCE_EXE`` and a sibling ``../smooth/target/release/smooth.exe``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Any, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, UnidentifiedImageError

UPSTREAM_COMMIT = "1f8b2cc07c88b0a524974bae6487ce537c1d9786"
MANIFEST_VERSION = 1

SCENES: tuple[str, ...] = ("bar", "home", "start", "quick", "clips", "switcher")
THEMES: tuple[str, ...] = ("dark", "light")
LANGS: tuple[str, ...] = ("en", "zh-cn", "de")
SCALE_PCTS: tuple[int, ...] = (100, 125, 150, 200)

# demo() in crates/shell/src/render.rs sets order = [Wallpaper, Github, Cpu, Memory,
# Status, Pill, Apps, Ai, Disk] and right = [ShowDesktop]; layers() keys these as
# bar/<lowercase debug name>.
EXPECTED_BAR_ISLANDS: tuple[str, ...] = (
    "wallpaper",
    "github",
    "cpu",
    "memory",
    "status",
    "pill",
    "apps",
    "ai",
    "disk",
    "showdesktop",
)
PALETTE_KEYS: tuple[str, ...] = ("accent", "text", "dim", "rim", "top", "bottom")
OVERFLOW_PREFIX = "does not fit:"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_PNG_BYTES = 512 * 1024 * 1024

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2


class SelectionError(ValueError):
    """Invalid scene/theme/lang/scale selection (bad set or unknown view)."""

    def __init__(self, message: str, kind: str = "bad_set") -> None:
        super().__init__(message)
        self.kind = kind


def format_scale(scale_pct: int) -> str:
    return f"{scale_pct / 100.0:g}"


def parse_scale_token(token: str) -> int:
    raw = token.strip()
    if not raw:
        raise SelectionError("empty scale in bad set", "bad_set")
    try:
        if raw.endswith("%"):
            pct = float(raw[:-1].strip())
        else:
            value = float(raw)
            if not math.isfinite(value):
                raise ValueError(raw)
            pct = value if value > 10 else value * 100.0
    except ValueError as exc:
        raise SelectionError(f"invalid scale {token!r} in bad set", "bad_set") from exc
    if not math.isfinite(pct):
        raise SelectionError(f"non-finite scale {token!r} in bad set", "bad_set")
    rounded = int(round(pct))
    if abs(pct - rounded) > 1e-6 or rounded not in SCALE_PCTS:
        raise SelectionError(
            f"unsupported scale {token!r} in bad set (expected one of "
            f"{', '.join(str(p) for p in SCALE_PCTS)}%)",
            "bad_set",
        )
    return rounded


@dataclass(frozen=True)
class Case:
    scene: str
    theme: str
    lang: str
    scale_pct: int

    @property
    def case_id(self) -> str:
        return f"{self.scene}_{self.theme}_{self.lang}_{self.scale_pct}"

    @property
    def group_id(self) -> str:
        return f"{self.theme}_{self.lang}_{self.scale_pct}"

    @property
    def scale(self) -> float:
        return self.scale_pct / 100.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene": self.scene,
            "theme": self.theme,
            "lang": self.lang,
            "scale_pct": self.scale_pct,
            "scale": self.scale,
        }

    def static_render_args(self, out_png: Path) -> list[str]:
        args = ["--render", self.scene, str(out_png)]
        if self.theme == "light":
            args.append("light")
        args.extend([self.lang, f"scale={format_scale(self.scale_pct)}"])
        return args

    def layer_render_args(self, layer_dir: Path, scenes: Sequence[str] = SCENES) -> list[str]:
        args = ["--render", "layers", str(layer_dir), *scenes]
        if self.theme == "light":
            args.append("light")
        args.extend([self.lang, f"scale={format_scale(self.scale_pct)}"])
        return args


@dataclass(frozen=True)
class Selection:
    scenes: tuple[str, ...]
    themes: tuple[str, ...]
    langs: tuple[str, ...]
    scale_pcts: tuple[int, ...]
    layer_scenes: tuple[str, ...] = SCENES

    @property
    def cases(self) -> list[Case]:
        return [
            Case(scene, theme, lang, pct)
            for scene in self.scenes
            for theme in self.themes
            for lang in self.langs
            for pct in self.scale_pcts
        ]

def _split_values(values: Sequence[str] | None) -> list[str] | None:
    if values is None:
        return None
    out: list[str] = []
    for item in values:
        out.extend(part.strip() for part in str(item).split(","))
    return out


def _ordered_subset(
    values: Sequence[str] | None, allowed: Sequence[str], what: str, kind: str
) -> tuple[str, ...]:
    if values is None:
        return tuple(allowed)
    if not values or any(v == "" for v in values):
        raise SelectionError(f"empty {what} selection is a bad set", kind)
    bad = [v for v in values if v not in allowed]
    if bad:
        label = "unknown view" if kind == "unknown_view" else f"unknown {what}"
        raise SelectionError(f"{label}: {', '.join(bad)} (bad set)", kind)
    return tuple(item for item in allowed if item in set(values))


def build_selection(
    *,
    scenes: Sequence[str] | None = None,
    themes: Sequence[str] | None = None,
    langs: Sequence[str] | None = None,
    scales: Sequence[str] | None = None,
    layer_scenes: Sequence[str] | None = None,
    smoke: bool = False,
) -> Selection:
    """Validate CLI dimensions strictly.

    Without any explicit dimension and without ``smoke``, defaults to the full
    144-case matrix.  ``smoke`` defaults unmentioned dimensions to
    all scenes at dark/en/100% (overridden by explicit flags).  Explicit flags
    never silently drop unknown values.
    """
    raw_scenes = _split_values(scenes)
    raw_themes = _split_values(themes)
    raw_langs = _split_values(langs)
    raw_scales = _split_values(scales)

    sel_scenes = _ordered_subset(raw_scenes, SCENES, "scene", "unknown_view")
    sel_themes = _ordered_subset(raw_themes, THEMES, "theme", "bad_set")
    sel_langs = _ordered_subset(raw_langs, LANGS, "language", "bad_set")

    if raw_scales is None:
        sel_scales = (100,) if smoke else SCALE_PCTS
    else:
        if not raw_scales or any(s == "" for s in raw_scales):
            raise SelectionError("empty scale selection is a bad set", "bad_set")
        parsed = {parse_scale_token(s) for s in raw_scales}
        sel_scales = tuple(p for p in SCALE_PCTS if p in parsed)

    if smoke and raw_themes is None:
        sel_themes = ("dark",)
    if smoke and raw_langs is None:
        sel_langs = ("en",)

    raw_lscenes = _split_values(layer_scenes)
    sel_lscenes = _ordered_subset(raw_lscenes, SCENES, "layer scene", "unknown_view")
    return Selection(sel_scenes, sel_themes, sel_langs, sel_scales, sel_lscenes)


def expected_layer_keys(scenes: Sequence[str]) -> set[str]:
    keys = {"palette"}
    for scene in scenes:
        if scene == "bar":
            keys.update(f"bar/{island}" for island in EXPECTED_BAR_ISLANDS)
        else:
            keys.add(scene)
    return keys


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def valid_rect(value: Any) -> bool:
    return (
        isinstance(value, (list, tuple))
        and len(value) == 4
        and all(is_number(v) for v in value)
        and value[2] > 0
        and value[3] > 0
    )


def safe_layer_filename(name: Any) -> bool:
    if not isinstance(name, str) or not name:
        return False
    if name in (".", "..") or "/" in name or "\\" in name or "\x00" in name:
        return False
    if Path(name).is_absolute() or PureWindowsPath(name).drive:
        return False
    return os.path.basename(name) == name


def read_png(
    path: Path | str,
    expected_size: tuple[int, int] | None = None,
    size_tol: int = 0,
) -> tuple[Image.Image | None, str | None]:
    """Strictly read a PNG; returns (RGBA image or None, error or None)."""
    p = Path(path)
    try:
        if not p.is_file():
            return None, f"missing file: {p}"
        size_bytes = p.stat().st_size
        if size_bytes < 24 or size_bytes > MAX_PNG_BYTES:
            return None, f"bad PNG byte size {size_bytes}: {p}"
        with p.open("rb") as fh:
            if fh.read(8) != PNG_SIGNATURE:
                return None, f"bad PNG signature: {p}"
        with Image.open(p) as im:
            if im.format != "PNG":
                return None, f"not a PNG (format={im.format}): {p}"
            im.load()
            w, h = im.size
            if w <= 0 or h <= 0:
                return None, f"zero-sized PNG: {p}"
            if expected_size is not None:
                ew, eh = expected_size
                if abs(w - ew) > size_tol or abs(h - eh) > size_tol:
                    return None, f"PNG size {(w, h)} != expected {(ew, eh)} (tol {size_tol}): {p}"
            rgba = im.convert("RGBA")
            rgba.load()
        return rgba, None
    except (OSError, ValueError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        return None, f"invalid PNG {p}: {exc}"
    except Exception as exc:  # PIL plugin errors vary by version
        return None, f"invalid PNG {p}: {type(exc).__name__}: {exc}"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_overflow(stderr_text: str) -> list[str]:
    """Extract unique ``does not fit: ...`` texts from stderr, sorted for stability."""
    found: set[str] = set()
    for line in stderr_text.splitlines():
        stripped = line.strip()
        if stripped.startswith(OVERFLOW_PREFIX):
            text = stripped[len(OVERFLOW_PREFIX) :].strip()
            if text:
                found.add(text)
    return sorted(found)


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False), encoding="utf-8")
    os.replace(tmp, path)


def _load_json(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def render_command(exe: Path | str, render_args: Sequence[str]) -> list[str]:
    """Build a subprocess command that can ONLY run headless ``--render``."""
    if not render_args or render_args[0] != "--render":
        raise ValueError("refusing to run Smooth/candidate outside --render mode")
    exe_str = str(exe)
    suffix = Path(exe_str).suffix.lower()
    if suffix in (".py", ".pyw"):
        return [sys.executable, "-B", exe_str, *render_args]
    return [exe_str, *render_args]


def run_render(
    exe: Path | str,
    render_args: Sequence[str],
    *,
    timeout: float,
    cwd: Path,
) -> dict[str, Any]:
    cmd = render_command(exe, render_args)
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
        return {
            "returncode": proc.returncode,
            "stdout": proc.stdout.decode("utf-8", errors="replace"),
            "stderr": proc.stderr.decode("utf-8", errors="replace"),
            "timed_out": False,
            "spawn_error": None,
        }
    except subprocess.TimeoutExpired as exc:
        err = (exc.stderr or b"").decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return {
            "returncode": None,
            "stdout": "",
            "stderr": err,
            "timed_out": True,
            "spawn_error": f"timed out after {timeout:g}s",
        }
    except OSError as exc:
        return {
            "returncode": None,
            "stdout": "",
            "stderr": "",
            "timed_out": False,
            "spawn_error": f"{type(exc).__name__}: {exc}",
        }


def verify_layers_data(
    data: Any,
    layer_dir: Path | str,
    scale: float,
    *,
    expected_scenes: Sequence[str] = SCENES,
    size_tol: int = 1,
) -> dict[str, Any]:
    """Verify layers.json structure, expected scene/island coverage and PNGs."""
    layer_path = Path(layer_dir)
    errors: list[str] = []
    missing_keys: list[str] = []
    extra_keys: list[str] = []
    invalid_entries: list[dict[str, str]] = []
    entries: dict[str, Any] = {}

    if not isinstance(data, dict):
        return {
            "ok": False,
            "errors": ["layers.json root is not a JSON object"],
            "missing_keys": sorted(expected_layer_keys(expected_scenes)),
            "extra_keys": [],
            "invalid_entries": [],
            "entries": {},
            "palette": None,
        }

    expected = expected_layer_keys(expected_scenes)
    actual_scene_keys = {k for k in data if isinstance(k, str) and k != "palette"}
    missing_keys = sorted(expected - set(data.keys()))
    extra_keys = sorted(actual_scene_keys - expected)
    if missing_keys:
        errors.append(f"missing expected layer keys: {', '.join(missing_keys[:12])}" + (" ..." if len(missing_keys) > 12 else ""))
    if extra_keys:
        errors.append(f"unexpected extra layer keys: {', '.join(extra_keys[:12])}" + (" ..." if len(extra_keys) > 12 else ""))

    palette = data.get("palette")
    palette_ok = isinstance(palette, dict) and all(
        k in palette
        and isinstance(palette[k], list)
        and len(palette[k]) == 4
        and all(is_number(v) and -0.001 <= v <= 1.001 for v in palette[k])
        for k in PALETTE_KEYS
    )
    if not palette_ok:
        errors.append("palette missing or malformed")

    scene_keys = sorted(k for k in actual_scene_keys if not k.startswith("bar/"))
    bar_keys = sorted(k for k in actual_scene_keys if k.startswith("bar/"))
    check_keys = sorted(set(scene_keys) | set(bar_keys) | (expected & actual_scene_keys))
    for key in check_keys:
        view = data.get(key)
        if not isinstance(view, dict):
            invalid_entries.append({"key": key, "error": "entry is not an object"})
            continue
        at = view.get("at")
        if not valid_rect(at):
            invalid_entries.append({"key": key, "error": f"invalid at rect: {at!r}"})
            continue
        fname = view.get("file")
        if not safe_layer_filename(fname):
            invalid_entries.append({"key": key, "error": f"unsafe file name: {fname!r}"})
            continue
        exp_w = max(1, math.ceil(at[2] * scale - 1e-4))
        exp_h = max(1, math.ceil(at[3] * scale - 1e-4))
        _, png_err = read_png(layer_path / fname, (exp_w, exp_h), size_tol=size_tol)
        if png_err:
            invalid_entries.append({"key": key, "error": png_err})
            continue

        sprites_raw = view.get("sprites", [])
        if not isinstance(sprites_raw, list):
            invalid_entries.append({"key": key, "error": "sprites is not a list"})
            continue
        sprites_ok = True
        sprites_norm: list[dict[str, Any]] = []
        for sp in sprites_raw:
            if not isinstance(sp, dict) or not valid_rect(sp.get("at")) or not safe_layer_filename(sp.get("file")):
                invalid_entries.append({"key": key, "error": "malformed sprite entry"})
                sprites_ok = False
                break
            _, sp_err = read_png(layer_path / sp["file"])
            if sp_err:
                invalid_entries.append({"key": key, "error": f"sprite: {sp_err}"})
                sprites_ok = False
                break
            sprites_norm.append({"at": [float(v) for v in sp["at"]], "file": sp["file"]})
        if not sprites_ok:
            continue

        spots_raw = view.get("spots", [])
        if not isinstance(spots_raw, list):
            invalid_entries.append({"key": key, "error": "spots is not a list"})
            continue
        spots_norm: list[dict[str, Any]] = []
        spots_ok = True
        for spot in spots_raw:
            if not isinstance(spot, dict) or not isinstance(spot.get("name"), str) or not valid_rect(spot.get("at")):
                invalid_entries.append({"key": key, "error": "malformed spot entry"})
                spots_ok = False
                break
            spots_norm.append({"name": spot["name"], "at": [float(v) for v in spot["at"]]})
        if not spots_ok:
            continue

        windows_raw = view.get("windows", [])
        windows_count = len(windows_raw) if isinstance(windows_raw, list) else 0
        entries[key] = {
            "at": [float(v) for v in at],
            "size": [exp_w, exp_h],
            "file": fname,
            "sprites": sprites_norm,
            "spots": spots_norm,
            "windows_count": windows_count,
        }

    for item in invalid_entries:
        errors.append(f"layer {item['key']}: {item['error']}")

    return {
        "ok": not errors,
        "errors": errors,
        "missing_keys": missing_keys,
        "extra_keys": extra_keys,
        "invalid_entries": invalid_entries,
        "entries": entries,
        "palette": palette if palette_ok else None,
    }


def verify_layers_dir(
    layer_dir: Path | str,
    scale: float,
    *,
    expected_scenes: Sequence[str] = SCENES,
    size_tol: int = 1,
) -> dict[str, Any]:
    ldir = Path(layer_dir)
    meta = ldir / "layers.json"
    if not meta.is_file():
        return verify_layers_data(None, ldir, scale, expected_scenes=expected_scenes, size_tol=size_tol)
    try:
        raw = meta.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, ValueError) as exc:
        res = verify_layers_data(None, ldir, scale, expected_scenes=expected_scenes, size_tol=size_tol)
        res["errors"].insert(0, f"unreadable layers.json: {exc}")
        return res
    return verify_layers_data(data, ldir, scale, expected_scenes=expected_scenes, size_tol=size_tol)


def default_reference_exe() -> Path | None:
    for var in ("SMOOTH_REFERENCE_EXE", "SMOOTH_EXE"):
        val = os.environ.get(var)
        if val and Path(val).is_file():
            return Path(val).resolve()
    repo_root = Path(__file__).resolve().parent.parent
    candidates = [
        repo_root.parent / "smooth" / "target" / "release" / "smooth.exe",
        repo_root / "smooth" / "target" / "release" / "smooth.exe",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand.resolve()
    return None


def resolve_executable(exe: Path | str | None, *, kind: str) -> Path:
    if exe is None:
        found = default_reference_exe() if kind == "reference" else None
        if found is None:
            raise SelectionError(
                f"{kind} executable not found; pass --exe/--{kind}-exe or set SMOOTH_REFERENCE_EXE",
                "config",
            )
        return found
    p = Path(exe)
    if not p.is_file():
        raise SelectionError(f"{kind} executable does not exist: {p}", "config")
    return p.resolve()


def export_baseline(
    exe: Path | str,
    out_dir: Path | str,
    selection: Selection,
    *,
    skip_layers: bool = False,
    timeout: float = 120.0,
    kind: str = "reference",
    cases_override: Sequence[Case] | None = None,
) -> dict[str, Any]:
    """Render statics and layers into ``out_dir``; never trust stale outputs."""
    exe_path = resolve_executable(exe, kind=kind)
    root = Path(out_dir).resolve()
    static_dir = root / "static"
    layers_root = root / "layers"
    logs_dir = root / "logs"
    for d in (static_dir, layers_root, logs_dir):
        d.mkdir(parents=True, exist_ok=True)

    manifest_path = root / "manifest.json"
    overflow_path = root / "overflow.json"
    old_manifest = _load_json(manifest_path)
    old_overflow = _load_json(overflow_path)

    cases_manifest: dict[str, Any] = {}
    if isinstance(old_manifest, dict) and isinstance(old_manifest.get("cases"), dict):
        for cid, rec in old_manifest["cases"].items():
            if isinstance(rec, dict):
                cases_manifest[cid] = rec
    layers_manifest: dict[str, Any] = {}
    if isinstance(old_manifest, dict) and isinstance(old_manifest.get("layers"), dict):
        for gid, rec in old_manifest["layers"].items():
            if isinstance(rec, dict):
                layers_manifest[gid] = rec

    overflow_map: dict[str, list[str]] = {}
    if isinstance(old_overflow, dict):
        for cid, vals in old_overflow.items():
            if isinstance(vals, list) and all(isinstance(v, str) for v in vals):
                overflow_map[cid] = vals

    overflow_by_case: dict[str, list[str]] = {}
    failed_cases: list[str] = []
    cases = list(cases_override) if cases_override is not None else selection.cases

    for case in cases:
        cid = case.case_id
        target = static_dir / f"{cid}.png"
        # Delete any pre-existing output first so failed renders cannot pass stale.
        target.unlink(missing_ok=True)
        abs_target = target.resolve()
        res = run_render(exe_path, case.static_render_args(abs_target), timeout=timeout, cwd=root)
        stderr_text = res["stderr"]
        stdout_text = res["stdout"]
        overflow = parse_overflow(stderr_text)
        overflow_by_case[cid] = overflow
        overflow_map[cid] = overflow
        if stderr_text.strip() or stdout_text.strip():
            (logs_dir / f"{cid}.stderr.txt").write_text(stderr_text, encoding="utf-8")
            if stdout_text.strip():
                (logs_dir / f"{cid}.stdout.txt").write_text(stdout_text, encoding="utf-8")

        rec: dict[str, Any] = {
            **case.to_dict(),
            "file": f"static/{cid}.png",
            "returncode": res["returncode"],
            "status": "ok",
            "error": None,
        }
        combined_err = stderr_text + "\n" + stdout_text
        if res["timed_out"]:
            rec["status"] = "timeout"
            rec["error"] = res["spawn_error"]
        elif res["spawn_error"] is not None:
            rec["status"] = "spawn_error"
            rec["error"] = res["spawn_error"]
        elif "unknown view:" in combined_err or res["returncode"] == 2:
            rec["status"] = "unknown_view" if "unknown view:" in combined_err else "render_error"
            rec["error"] = next(
                (ln.strip() for ln in stderr_text.splitlines() if "unknown view:" in ln),
                f"exit code {res['returncode']}",
            )
        elif res["returncode"] != 0:
            rec["status"] = "render_error"
            rec["error"] = f"exit code {res['returncode']}: {stderr_text.strip()[-400:]}"
        else:
            img, png_err = read_png(abs_target)
            if img is None:
                if png_err and png_err.startswith("missing file:"):
                    rec["status"] = "missing_output"
                else:
                    rec["status"] = "invalid_png"
                rec["error"] = png_err
            else:
                rec["width"], rec["height"] = img.size
                img.close()
                rec["sha256"] = sha256_file(abs_target)

        if rec["status"] != "ok":
            failed_cases.append(cid)
            (logs_dir / f"{cid}.stderr.txt").write_text(stderr_text, encoding="utf-8")
        cases_manifest[cid] = rec

    failed_groups: list[str] = []
    if not skip_layers:
        groups: list[Case] = []
        seen_groups: set[str] = set()
        for c in cases:
            if c.group_id not in seen_groups:
                seen_groups.add(c.group_id)
                groups.append(c)
        for group in groups:
            gid = group.group_id
            gdir = layers_root / gid
            if gdir.exists():
                shutil.rmtree(gdir)
            gdir.mkdir(parents=True, exist_ok=True)
            gscenes = list(selection.layer_scenes)
            res = run_render(exe_path, group.layer_render_args(gdir.resolve(), gscenes), timeout=timeout, cwd=root)
            stderr_text = res["stderr"]
            (logs_dir / f"layers_{gid}.stderr.txt").write_text(stderr_text, encoding="utf-8")
            v = verify_layers_dir(gdir, group.scale, expected_scenes=gscenes, size_tol=1)
            errors: list[str] = []
            combined_err = stderr_text + "\n" + res["stdout"]
            if res["timed_out"]:
                errors.append(res["spawn_error"] or "layers timeout")
            elif res["spawn_error"] is not None:
                errors.append(res["spawn_error"])
            elif res["returncode"] != 0:
                errors.append(f"layers exit code {res['returncode']}: {stderr_text.strip()[-300:]}")
            elif "unknown view:" in combined_err:
                bad = [ln.strip() for ln in stderr_text.splitlines() if "unknown view:" in ln]
                errors.append("; ".join(bad) or "unknown view in layers stderr")
            if not v["ok"]:
                errors.extend(v["errors"])
            rec_g = {
                "dir": f"layers/{gid}",
                "scale": group.scale,
                "scale_pct": group.scale_pct,
                "theme": group.theme,
                "lang": group.lang,
                "scenes": gscenes,
                "ok": not errors,
                "returncode": res["returncode"],
                "errors": errors,
            }
            layers_manifest[gid] = rec_g
            if errors:
                failed_groups.append(gid)

    manifest = {
        "version": MANIFEST_VERSION,
        "kind": kind,
        "upstream_commit": UPSTREAM_COMMIT,
        "exe": str(exe_path),
        "cases": dict(sorted(cases_manifest.items())),
        "layers": dict(sorted(layers_manifest.items())),
    }
    _atomic_write_json(manifest_path, manifest)
    # Text overflow is kept in its own baseline file, separate from pixels/manifest.
    _atomic_write_json(overflow_path, dict(sorted(overflow_map.items())))

    return {
        "ok": not failed_cases and not failed_groups,
        "out_dir": str(root),
        "captured": sum(1 for c in cases if cases_manifest[c.case_id]["status"] == "ok"),
        "total": len(cases),
        "failed_cases": failed_cases,
        "failed_layers": failed_groups,
        "manifest": manifest,
        "overflow": overflow_by_case,
    }


# ---------------------------------------------------------------------------
# Robust local pixel diff, regional statistics and heatmaps
# ---------------------------------------------------------------------------


def _local_ref_bounds(ref_rgba: Image.Image, radius: int) -> tuple[np.ndarray, np.ndarray] | None:
    if radius <= 0:
        return None
    k = 2 * radius + 1
    lo = np.stack([np.asarray(ref_rgba.getchannel(i).filter(ImageFilter.MinFilter(k)), dtype=np.int16) for i in range(4)], axis=-1)
    hi = np.stack([np.asarray(ref_rgba.getchannel(i).filter(ImageFilter.MaxFilter(k)), dtype=np.int16) for i in range(4)], axis=-1)
    return lo, hi


def render_heatmap(
    ref_rgba: Image.Image,
    raw_diff: np.ndarray,
    changed: np.ndarray,
    hotspots: Sequence[dict[str, Any]],
    out_path: Path,
) -> None:
    w, h = ref_rgba.size
    gray = np.asarray(ref_rgba.convert("L"), dtype=np.float32)
    base = (gray * 0.30).astype(np.float32)
    # Color ramp: dim reference background + red/yellow heat where changed.
    heat = np.where(changed, np.clip(np.maximum(raw_diff.astype(np.float32), 48.0), 0, 255), 0.0)
    t = heat / 255.0
    r = np.clip(base + 255.0 * np.clip(t * 1.8, 0, 1), 0, 255)
    g = np.clip(base + 220.0 * np.clip(t * 2.2 - 1.0, 0, 1), 0, 255)
    b = np.clip(base * (1.0 - 0.8 * (t > 0)), 0, 255)
    rgb = np.stack([r, g, b], axis=-1).astype(np.uint8)
    im = Image.fromarray(rgb)
    draw = ImageDraw.Draw(im)
    for idx, hs in enumerate(hotspots[:8]):
        x0, y0, x1, y1 = hs["bbox"]
        pad = 2 + (idx % 2)
        draw.rectangle([max(0, x0 - pad), max(0, y0 - pad), min(w - 1, x1 + pad), min(h - 1, y1 + pad)], outline=(0, 255, 255), width=2)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_path, format="PNG")
    im.close()


def render_size_mismatch_heatmap(ref_rgba: Image.Image, cand_rgba: Image.Image, out_path: Path) -> None:
    w = max(ref_rgba.width, cand_rgba.width)
    h = max(ref_rgba.height, cand_rgba.height)
    canvas = Image.new("RGB", (w, h), (40, 0, 60))
    canvas.paste(ref_rgba.convert("RGB"), (0, 0))
    # Tint candidate border in magenta where dimensions disagree.
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    d.rectangle([0, 0, cand_rgba.width - 1, cand_rgba.height - 1], outline=(255, 0, 220, 255), width=4)
    canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")
    canvas.close()


def _diff_arrays(ref_rgba: Image.Image, cand_rgba: Image.Image, pixel_tol: int, local_radius: int) -> tuple[np.ndarray, np.ndarray]:
    ref_c = ref_rgba.convert("RGBA")
    cand_c = cand_rgba.convert("RGBA")
    a = np.asarray(ref_c, dtype=np.int16)
    b = np.asarray(cand_c, dtype=np.int16)
    raw_diff = np.abs(a - b).max(axis=2)
    bounds = _local_ref_bounds(ref_c, local_radius)
    if bounds is not None:
        lo, hi = bounds
        below = np.maximum(lo - pixel_tol - b, 0)
        above = np.maximum(b - (hi + pixel_tol), 0)
        changed = np.maximum(below, above).max(axis=2) > 0
    else:
        changed = raw_diff > pixel_tol
    return raw_diff, changed


def compute_diff(
    ref_rgba: Image.Image,
    cand_rgba: Image.Image,
    *,
    pixel_tol: int = 8,
    local_radius: int = 1,
    region_size: int = 64,
    top_hotspots: int = 10,
    max_diff_ratio: float = 0.0,
    _precomputed: tuple[np.ndarray, np.ndarray] | None = None,
) -> dict[str, Any]:
    """Compare actual RGBA pixels with a local-neighbourhood tolerant metric.

    A pixel counts as changed only when its distance outside the reference's
    (2*local_radius+1)^2 min/max channel box, expanded by ``pixel_tol``, exceeds 0.
    This suppresses 1px anti-aliasing/glyph fringe noise while still flagging
    structural and regional differences.  ``raw_diff`` statistics are reported
    alongside the local metric.
    """
    raw_diff, changed = _precomputed if _precomputed is not None else _diff_arrays(ref_rgba, cand_rgba, pixel_tol, local_radius)
    h, w = raw_diff.shape

    total = int(w * h)
    changed_pixels = int(changed.sum())
    changed_ratio = changed_pixels / total if total else 0.0
    raw_changed = int((raw_diff > pixel_tol).sum())

    ys, xs = np.nonzero(changed)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1] if xs.size else None

    tiles: list[dict[str, Any]] = []
    rsize = max(1, int(region_size))
    changed_regions = 0
    total_regions = 0
    for y0 in range(0, h, rsize):
        y1 = min(h, y0 + rsize)
        for x0 in range(0, w, rsize):
            x1 = min(w, x0 + rsize)
            total_regions += 1
            sub_mask = changed[y0:y1, x0:x1]
            cnt = int(sub_mask.sum())
            if cnt == 0:
                continue
            changed_regions += 1
            area = (y1 - y0) * (x1 - x0)
            sub_raw = raw_diff[y0:y1, x0:x1]
            tiles.append(
                {
                    "bbox": [x0, y0, x1, y1],
                    "changed_pixels": cnt,
                    "changed_ratio": cnt / area,
                    "mean_abs_diff": float(sub_raw.mean()),
                    "max_abs_diff": int(sub_raw.max()),
                }
            )
    tiles.sort(key=lambda t: (t["changed_pixels"], t["mean_abs_diff"]), reverse=True)
    hotspots = tiles[: max(0, int(top_hotspots))]

    passed = changed_ratio <= max_diff_ratio
    return {
        "width": w,
        "height": h,
        "total_pixels": total,
        "changed_pixels": changed_pixels,
        "changed_ratio": changed_ratio,
        "raw_changed_pixels": raw_changed,
        "raw_changed_ratio": (raw_changed / total if total else 0.0),
        "mean_abs_diff": float(raw_diff.mean()) if total else 0.0,
        "max_abs_diff": int(raw_diff.max()) if total else 0,
        "bbox": bbox,
        "region_size": rsize,
        "regions_total": total_regions,
        "regions_changed": changed_regions,
        "hotspots": hotspots,
        "pass": passed,
    }


def compare_layers_info(
    ref_v: dict[str, Any],
    cand_v: dict[str, Any],
    *,
    geom_tol: float = 1.0,
) -> dict[str, Any]:
    ref_entries = ref_v.get("entries", {})
    cand_entries = cand_v.get("entries", {})
    # Compare reference layer keys plus expected keys, so broken entries cannot hide.
    ref_layer_keys = set(ref_entries.keys()) | set(ref_v.get("missing_keys", []))
    cand_layer_keys = set(cand_entries.keys()) | set(cand_v.get("extra_keys", []))
    for item in ref_v.get("invalid_entries", []):
        ref_layer_keys.add(item["key"])
    for item in cand_v.get("invalid_entries", []):
        cand_layer_keys.add(item["key"])

    missing_keys = sorted(ref_layer_keys - cand_layer_keys)
    extra_keys = sorted(cand_layer_keys - ref_layer_keys)
    # Union with candidate coverage gaps reported by verify_layers_data.
    for k in cand_v.get("missing_keys", []):
        if k not in missing_keys:
            missing_keys.append(k)
    missing_keys.sort()

    geometry_diffs: list[dict[str, Any]] = []
    spot_diffs: list[dict[str, Any]] = []
    max_delta = 0.0
    spot_delta_max = 0.0
    common = sorted(ref_layer_keys & cand_layer_keys)
    for key in common:
        re = ref_entries.get(key)
        ce = cand_entries.get(key)
        if re is None or ce is None:
            continue
        delta = [ce["at"][i] - re["at"][i] for i in range(4)]
        m = max(abs(d) for d in delta)
        max_delta = max(max_delta, m)
        if m > geom_tol:
            geometry_diffs.append({"key": key, "ref_at": re["at"], "cand_at": ce["at"], "delta": delta})
        rspots = re.get("spots", [])
        cspots = ce.get("spots", [])
        if len(rspots) != len(cspots) or re.get("windows_count", 0) != ce.get("windows_count", 0):
            spot_diffs.append(
                {
                    "key": key,
                    "kind": "count",
                    "ref_spots": len(rspots),
                    "cand_spots": len(cspots),
                    "ref_windows": re.get("windows_count", 0),
                    "cand_windows": ce.get("windows_count", 0),
                }
            )
        else:
            worst_spot = 0.0
            for rs, cs in zip(rspots, cspots):
                sd = max(abs(cs["at"][i] - rs["at"][i]) for i in range(4))
                worst_spot = max(worst_spot, sd)
            spot_delta_max = max(spot_delta_max, worst_spot)
            if worst_spot > geom_tol:
                spot_diffs.append({"key": key, "kind": "rect", "max_delta": worst_spot})

    palette_max_delta = None
    if ref_v.get("palette") and cand_v.get("palette"):
        palette_max_delta = max(
            abs(cand_v["palette"][k][i] - ref_v["palette"][k][i])
            for k in PALETTE_KEYS
            for i in range(4)
        )

    ok = (
        ref_v["ok"]
        and cand_v["ok"]
        and not missing_keys
        and not extra_keys
        and not geometry_diffs
        and not spot_diffs
    )
    return {
        "ok": ok,
        "ref_ok": ref_v["ok"],
        "cand_ok": cand_v["ok"],
        "missing_keys": missing_keys,
        "extra_keys": extra_keys,
        "geometry_diffs": geometry_diffs[:100],
        "geometry_diffs_count": len(geometry_diffs),
        "max_rect_delta": max_delta,
        "spot_diffs": spot_diffs[:50],
        "spot_diffs_count": len(spot_diffs),
        "max_spot_delta": spot_delta_max,
        "palette_max_delta": palette_max_delta,
        "ref_errors": ref_v.get("errors", [])[:20],
        "cand_errors": cand_v.get("errors", [])[:40],
        "cand_invalid_entries": cand_v.get("invalid_entries", [])[:40],
    }


def _candidate_static_path(candidate_dir: Path, cid: str, manifest: dict[str, Any] | None) -> Path:
    if manifest and isinstance(manifest.get("cases"), dict):
        rec = manifest["cases"].get(cid)
        if isinstance(rec, dict) and isinstance(rec.get("file"), str):
            return candidate_dir / rec["file"]
    p1 = candidate_dir / "static" / f"{cid}.png"
    if p1.exists():
        return p1
    return candidate_dir / f"{cid}.png"


def _case_sort_key(rec: dict[str, Any], cid: str) -> tuple[int, int, int, int, str]:
    def idx(seq: Sequence[Any], val: Any) -> int:
        try:
            return seq.index(val)
        except ValueError:
            return len(seq)

    return (
        idx(SCENES, rec.get("scene")),
        idx(THEMES, rec.get("theme")),
        idx(LANGS, rec.get("lang")),
        idx(SCALE_PCTS, rec.get("scale_pct")),
        cid,
    )


def compare_runs(
    reference_dir: Path | str,
    *,
    candidate_exe: Path | str | None = None,
    candidate_dir: Path | str | None = None,
    out_dir: Path | str = "build/compare",
    selection: Selection | None = None,
    explicit_selection: bool = True,
    skip_layers: bool = False,
    pixel_tol: int = 8,
    local_radius: int = 1,
    region_size: int = 64,
    top_hotspots: int = 10,
    max_diff_ratio: float = 0.0,
    geom_tol: float = 1.0,
    heatmaps: str = "mismatch",
    strict_overflow: bool = False,
    timeout: float = 120.0,
) -> dict[str, Any]:
    if candidate_exe is None and candidate_dir is None:
        raise SelectionError("compare requires --candidate-exe or --candidate-dir", "config")
    if candidate_exe is not None and candidate_dir is not None:
        raise SelectionError("pass only one of --candidate-exe or --candidate-dir", "config")
    if not (0 <= pixel_tol <= 255):
        raise SelectionError("pixel-tol must be in 0..255", "bad_set")
    if local_radius < 0:
        raise SelectionError("local-radius must be >= 0", "bad_set")
    if region_size <= 0 or top_hotspots < 0:
        raise SelectionError("region-size must be > 0 and top-hotspots >= 0", "bad_set")
    if not (0.0 <= max_diff_ratio <= 1.0) or geom_tol < 0:
        raise SelectionError("max-diff-ratio must be in 0..1 and geom-tol >= 0", "bad_set")
    if heatmaps not in ("mismatch", "all", "none"):
        raise SelectionError("heatmaps must be mismatch, all or none", "bad_set")

    ref_root = Path(reference_dir).resolve()
    out_root = Path(out_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    report_path = out_root / "report.json"

    ref_manifest = _load_json(ref_root / "manifest.json")
    global_errors: list[str] = []
    if not isinstance(ref_manifest, dict) or not isinstance(ref_manifest.get("cases"), dict):
        ref_manifest = {"version": MANIFEST_VERSION, "cases": {}, "layers": {}}
        global_errors.append(f"missing or invalid reference manifest in {ref_root}")

    ref_cases: dict[str, dict[str, Any]] = ref_manifest["cases"]
    ref_overflow = _load_json(ref_root / "overflow.json")
    if not isinstance(ref_overflow, dict):
        ref_overflow = {}

    if explicit_selection and selection is not None:
        selected_ids = [c.case_id for c in selection.cases]
        sel_cases: dict[str, dict[str, Any]] = {}
        for c in selection.cases:
            sel_cases[c.case_id] = ref_cases.get(c.case_id, {**c.to_dict(), "file": f"static/{c.case_id}.png"})
        ordered_ids = sorted(selected_ids, key=lambda cid: _case_sort_key(sel_cases[cid], cid))
    else:
        ordered_ids = sorted(ref_cases.keys(), key=lambda cid: _case_sort_key(ref_cases[cid], cid))
        sel_cases = {cid: ref_cases[cid] for cid in ordered_ids}

    cand_manifest: dict[str, Any] | None = None
    cand_root: Path | None = None
    cand_overflow: dict[str, Any] = {}
    cand_exe_resolved: Path | None = None

    if candidate_exe is not None:
        cand_exe_resolved = resolve_executable(candidate_exe, kind="candidate")
        cand_root = out_root / "candidate"
        target_cases: list[Case] = []
        for cid in ordered_ids:
            rc = sel_cases[cid]
            if (
                rc.get("scene") in SCENES
                and rc.get("theme") in THEMES
                and rc.get("lang") in LANGS
                and rc.get("scale_pct") in SCALE_PCTS
            ):
                target_cases.append(Case(rc["scene"], rc["theme"], rc["lang"], int(rc["scale_pct"])))
        if not target_cases:
            raise SelectionError("no valid cases selected for candidate render", "bad_set")
        export_sel = selection if selection is not None else Selection(SCENES, THEMES, LANGS, SCALE_PCTS)
        export_summary = export_baseline(
            cand_exe_resolved,
            cand_root,
            export_sel,
            skip_layers=skip_layers,
            timeout=timeout,
            kind="candidate",
            cases_override=target_cases,
        )
        cand_manifest = export_summary["manifest"]
        loaded_ov = _load_json(cand_root / "overflow.json")
        cand_overflow = loaded_ov if isinstance(loaded_ov, dict) else {}
    else:
        cand_root = Path(candidate_dir).resolve()  # type: ignore[arg-type]
        loaded_cm = _load_json(cand_root / "manifest.json")
        if isinstance(loaded_cm, dict):
            cand_manifest = loaded_cm
        loaded_ov = _load_json(cand_root / "overflow.json")
        if isinstance(loaded_ov, dict):
            cand_overflow = loaded_ov

    cand_cases_manifest = (cand_manifest or {}).get("cases", {})
    cand_layers_manifest = (cand_manifest or {}).get("layers", {})

    # Layer groups needed by the selected cases.
    group_ids: list[str] = []
    for cid in ordered_ids:
        rc = sel_cases[cid]
        theme, lang, pct = rc.get("theme"), rc.get("lang"), rc.get("scale_pct")
        if theme in THEMES and lang in LANGS and pct in SCALE_PCTS:
            gid = f"{theme}_{lang}_{pct}"
            if gid not in group_ids:
                group_ids.append(gid)

    layers_report: dict[str, Any] = {}
    if not skip_layers:
        ref_layers_manifest = ref_manifest.get("layers", {}) or {}
        for gid in group_ids:
            rcfg = ref_layers_manifest.get(gid) if isinstance(ref_layers_manifest, dict) else None
            # Derive theme/lang/scale from group_id parts (theme_lang_pct with zh-cn).
            parts = gid.rsplit("_", 2)
            theme = parts[0] if len(parts) == 3 else "dark"
            lang = parts[1] if len(parts) == 3 else "en"
            pct = int(parts[2]) if len(parts) == 3 and parts[2].isdigit() else 100
            scale = pct / 100.0
            gscenes: Sequence[str] = SCENES
            if isinstance(rcfg, dict):
                if isinstance(rcfg.get("scenes"), list):
                    gscenes = [s for s in rcfg["scenes"] if s in SCENES] or list(SCENES)
                if "scale" in rcfg and is_number(rcfg["scale"]):
                    scale = float(rcfg["scale"])
            ref_gdir = ref_root / (rcfg.get("dir", f"layers/{gid}") if isinstance(rcfg, dict) else f"layers/{gid}")
            ref_v = verify_layers_dir(ref_gdir, scale, expected_scenes=gscenes, size_tol=1)
            if not ref_v["ok"]:
                ref_v_errors = list(ref_v["errors"])
                ref_v["errors"] = ["reference baseline: " + e for e in ref_v_errors]

            cand_gdir: Path | None = None
            if cand_manifest is not None:
                cg_rec = cand_layers_manifest.get(gid) if isinstance(cand_layers_manifest, dict) else None
                if isinstance(cg_rec, dict) and isinstance(cg_rec.get("dir"), str):
                    cand_gdir = cand_root / cg_rec["dir"]  # type: ignore[operator]
            if cand_gdir is None and cand_root is not None:
                cand_gdir = cand_root / "layers" / gid
            if cand_gdir is not None and cand_gdir.is_dir():
                cand_v = verify_layers_dir(cand_gdir, scale, expected_scenes=gscenes, size_tol=1)
            else:
                cand_v = verify_layers_data(None, cand_gdir or Path(gid), scale, expected_scenes=gscenes, size_tol=1)
                cand_v["errors"].insert(0, f"candidate layers directory missing: {cand_gdir}")

            cmp_l = compare_layers_info(ref_v, cand_v, geom_tol=geom_tol)
            cmp_l["ref_dir"] = str(ref_gdir)
            cmp_l["cand_dir"] = str(cand_gdir) if cand_gdir is not None else None
            layers_report[gid] = cmp_l

    case_results: list[dict[str, Any]] = []
    counts = {
        "selected": len(ordered_ids),
        "compared": 0,
        "passed": 0,
        "mismatched": 0,
        "partial": 0,
    }
    new_overflow_cases: list[str] = []
    total_new_overflow = 0
    total_resolved_overflow = 0
    heatmap_dir = out_root / "heatmaps"

    for cid in ordered_ids:
        rc = sel_cases[cid]
        ref_file_rel = rc.get("file") if isinstance(rc.get("file"), str) else f"static/{cid}.png"
        ref_png_path = ref_root / ref_file_rel
        ref_img: Image.Image | None = None
        cand_img: Image.Image | None = None

        overflow_entry = {
            "reference": list(ref_overflow.get(cid, [])) if isinstance(ref_overflow.get(cid, []), list) else [],
            "candidate": list(cand_overflow.get(cid, [])) if isinstance(cand_overflow.get(cid, []), list) else [],
            "new": [],
            "resolved": [],
        }
        new_items = sorted(set(overflow_entry["candidate"]) - set(overflow_entry["reference"]))
        resolved_items = sorted(set(overflow_entry["reference"]) - set(overflow_entry["candidate"]))
        overflow_entry["new"] = new_items
        overflow_entry["resolved"] = resolved_items
        if new_items:
            new_overflow_cases.append(cid)
            total_new_overflow += len(new_items)
        total_resolved_overflow += len(resolved_items)

        base_res: dict[str, Any] = {
            "id": cid,
            **{k: rc.get(k) for k in ("scene", "theme", "lang", "scale_pct")},
            "status": None,
            "error": None,
            "diff": None,
            "heatmap": None,
            "side_by_side": None,
            "overflow": overflow_entry,
        }

        ref_usable = False
        if cid not in ref_cases or rc.get("status") != "ok":
            base_res["status"] = "missing_reference"
            base_res["error"] = f"reference baseline does not contain an ok capture for {cid}"
        else:
            ref_img, ref_err = read_png(ref_png_path)
            if ref_img is None:
                base_res["status"] = "reference_invalid_png"
                base_res["error"] = ref_err
            elif isinstance(rc.get("sha256"), str) and sha256_file(ref_png_path) != rc["sha256"]:
                base_res["status"] = "reference_changed"
                base_res["error"] = "reference PNG sha256 differs from baseline manifest"
            else:
                ref_usable = True

        cand_status = "ok"
        cand_err: str | None = None
        if cand_manifest is not None:
            crec = cand_cases_manifest.get(cid)
            if not isinstance(crec, dict):
                cand_status, cand_err = "missing_output", "candidate manifest has no entry for case"
            elif crec.get("status") != "ok":
                cand_status = str(crec.get("status", "render_error"))
                cand_err = crec.get("error") or f"candidate capture status {cand_status}"
            else:
                cp_path = cand_root / str(crec.get("file", f"static/{cid}.png"))  # type: ignore[operator]
                cand_img, png_err = read_png(cp_path)
                if cand_img is None:
                    cand_status = "missing_output" if (png_err and png_err.startswith("missing file:")) else "invalid_png"
                    cand_err = png_err
        else:
            cp_path = _candidate_static_path(cand_root, cid, None) if cand_root is not None else Path(f"{cid}.png")
            cand_img, png_err = read_png(cp_path)
            if cand_img is None:
                cand_status = "missing_output" if (png_err and png_err.startswith("missing file:")) else "invalid_png"
                cand_err = png_err

        overflow_failed = strict_overflow and bool(new_items)

        if not ref_usable:
            base_res["status"] = base_res["status"] or "missing_reference"
            counts["partial"] += 1
        elif cand_status != "ok" or cand_img is None:
            base_res["status"] = f"candidate_{cand_status}"
            base_res["error"] = cand_err
            counts["partial"] += 1
        else:
            counts["compared"] += 1
            if ref_img.size != cand_img.size:
                diff_info = {
                    "width": ref_img.size[0],
                    "height": ref_img.size[1],
                    "candidate_width": cand_img.size[0],
                    "candidate_height": cand_img.size[1],
                    "size_mismatch": True,
                    "pass": False,
                }
                base_res["status"] = "mismatch"
                base_res["error"] = f"size mismatch: reference {ref_img.size} vs candidate {cand_img.size}"
                base_res["diff"] = diff_info
                if heatmaps in ("mismatch", "all"):
                    hm_rel = f"heatmaps/{cid}_heat.png"
                    render_size_mismatch_heatmap(ref_img, cand_img, out_root / hm_rel)
                    base_res["heatmap"] = hm_rel
                counts["mismatched"] += 1
            else:
                precomputed = _diff_arrays(ref_img, cand_img, pixel_tol, local_radius)
                diff = compute_diff(
                    ref_img,
                    cand_img,
                    pixel_tol=pixel_tol,
                    local_radius=local_radius,
                    region_size=region_size,
                    top_hotspots=top_hotspots,
                    max_diff_ratio=max_diff_ratio,
                    _precomputed=precomputed,
                )
                base_res["diff"] = diff
                pixel_ok = bool(diff["pass"])
                if pixel_ok and not overflow_failed:
                    base_res["status"] = "pass"
                    counts["passed"] += 1
                else:
                    base_res["status"] = "mismatch" if not pixel_ok else "overflow_mismatch"
                    counts["mismatched"] += 1
                if heatmaps == "all" or (heatmaps == "mismatch" and base_res["status"] != "pass"):
                    hm_rel = f"heatmaps/{cid}_heat.png"
                    render_heatmap(ref_img, precomputed[0], precomputed[1], diff["hotspots"], out_root / hm_rel)
                    base_res["heatmap"] = hm_rel

        if ref_img is not None:
            ref_img.close()
        if cand_img is not None:
            cand_img.close()
        case_results.append(base_res)

    layers_failed = any(not v["ok"] for v in layers_report.values())
    layers_partial = any(not v["ref_ok"] or not v["cand_ok"] for v in layers_report.values())
    if counts["partial"] > 0 or global_errors or layers_partial:
        status = "partial"
    elif counts["mismatched"] > 0 or layers_failed:
        status = "mismatch"
    else:
        status = "pass"

    report = {
        "version": 1,
        "ok": status == "pass",
        "status": status,
        "reference_dir": str(ref_root),
        "candidate": str(cand_exe_resolved) if cand_exe_resolved is not None else str(cand_root),
        "summary": {
            **counts,
            "layers_groups_checked": len(layers_report),
            "layers_groups_failed": sum(1 for v in layers_report.values() if not v["ok"]),
            "heatmaps_mode": heatmaps,
        },
        "config": {
            "pixel_tol": pixel_tol,
            "local_radius": local_radius,
            "region_size": region_size,
            "top_hotspots": top_hotspots,
            "max_diff_ratio": max_diff_ratio,
            "geom_tol": geom_tol,
            "strict_overflow": strict_overflow,
            "skip_layers": skip_layers,
        },
        "errors": global_errors,
        "overflow": {
            "note": "Text overflow ('does not fit') is reported separately from the pixel baseline; only --strict-overflow fails on new items.",
            "cases_with_new_overflow": new_overflow_cases,
            "total_new": total_new_overflow,
            "total_resolved": total_resolved_overflow,
        },
        "layers": layers_report,
        "cases": case_results,
    }
    _atomic_write_json(report_path, report)
    report["report_path"] = str(report_path)
    return report


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _add_selection_flags(p: argparse.ArgumentParser, *, include_layer_scenes: bool = True) -> None:
    p.add_argument("--smoke", action="store_true", help="Select smoke subset (all 6 scenes, dark/en/100%% unless overridden).")
    p.add_argument("--scenes", action="append", default=None, help=f"Comma-separated scenes from {','.join(SCENES)}.")
    p.add_argument("--themes", action="append", default=None, help=f"Comma-separated themes from {','.join(THEMES)}.")
    p.add_argument("--langs", action="append", default=None, help=f"Comma-separated languages from {','.join(LANGS)}.")
    p.add_argument("--scales", action="append", default=None, help="Comma-separated scales (100,125,150,200 or 100%%,1.25,...).")
    if include_layer_scenes:
        p.add_argument("--layer-scenes", action="append", default=None, help="Scenes to include in each --render layers batch (default: all 6).")


def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="reference.py",
        description="Headless --render / --render layers export and pixel/layer comparison harness.",
    )
    sub = ap.add_subparsers(dest="command", required=True)

    pe = sub.add_parser("export", help="Render static scenes and layers into a baseline directory.")
    pe.add_argument("--exe", "--reference-exe", dest="exe", default=None, help="Path to Smooth.exe (or fixture .py). Default: $SMOOTH_REFERENCE_EXE or sibling ../smooth/target/release/smooth.exe.")
    pe.add_argument("--out", default="build/reference", help="Output baseline directory (default: build/reference).")
    pe.add_argument("--kind", choices=["reference", "candidate"], default="reference", help="Manifest label (default: reference).")
    pe.add_argument("--skip-layers", action="store_true", help="Only capture static PNGs, skip --render layers.")
    pe.add_argument("--timeout", type=float, default=120.0, help="Per-invocation timeout in seconds (default: 120).")
    _add_selection_flags(pe)

    pc = sub.add_parser("compare", help="Compare candidate static pixels and layers against a reference export.")
    pc.add_argument("--reference", default="build/reference", help="Reference export directory with manifest.json (default: build/reference).")
    cand_grp = pc.add_mutually_exclusive_group(required=True)
    cand_grp.add_argument("--candidate-exe", default=None, help="Candidate binary with the same --render CLI (or .py fixture).")
    cand_grp.add_argument("--candidate-dir", default=None, help="Directory of pre-rendered candidate PNGs (static/<id>.png or <id>.png) or candidate export.")
    pc.add_argument("--out", default="build/compare", help="Report/output directory (default: build/compare).")
    pc.add_argument("--skip-layers", action="store_true", help="Skip layer coverage and geometry checks.")
    pc.add_argument("--pixel-tol", type=int, default=8, help="Per-channel tolerance (0..255) inside the local reference window (default: 8).")
    pc.add_argument("--local-radius", type=int, default=1, help="Local anti-aliasing neighbourhood radius in px; 0 disables (default: 1).")
    pc.add_argument("--region-size", type=int, default=64, help="Regional grid tile size in px for geometry/hotspot stats (default: 64).")
    pc.add_argument("--top-hotspots", type=int, default=10, help="Maximum hotspot regions recorded per case (default: 10).")
    pc.add_argument("--max-diff-ratio", type=float, default=0.0, help="Max allowed changed-pixel fraction for a pass (default: 0.0).")
    pc.add_argument("--geom-tol", type=float, default=1.0, help="Layer rect geometry tolerance in logical px (default: 1.0).")
    pc.add_argument("--heatmaps", choices=["mismatch", "all", "none"], default="mismatch", help="When to write diff heatmaps (default: mismatch).")
    pc.add_argument("--strict-overflow", action="store_true", help="Fail (nonzero) if candidate has new 'does not fit' strings absent from reference.")
    pc.add_argument("--timeout", type=float, default=120.0, help="Per-invocation timeout in seconds (default: 120).")
    pc.add_argument("--json", action="store_true", help="Print full JSON report to stdout.")
    _add_selection_flags(pc)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    ap = build_arg_parser()
    args = ap.parse_args(list(argv) if argv is not None else None)

    try:
        selection = build_selection(
            scenes=args.scenes,
            themes=args.themes,
            langs=args.langs,
            scales=args.scales,
            layer_scenes=getattr(args, "layer_scenes", None),
            smoke=args.smoke,
        )
        if args.command == "export":
            if args.timeout <= 0:
                raise SelectionError("--timeout must be > 0", "bad_set")
            exe = resolve_executable(args.exe, kind=args.kind)
            summary = export_baseline(
                exe,
                args.out,
                selection,
                skip_layers=args.skip_layers,
                timeout=args.timeout,
                kind=args.kind,
            )
            print(
                f"export {'ok' if summary['ok'] else 'FAILED'}: {summary['captured']}/{summary['total']} static ok, "
                f"{len(summary['failed_layers'])} layer groups failed -> {summary['out_dir']}"
            )
            if summary["failed_cases"]:
                print("failed cases: " + ", ".join(summary["failed_cases"][:20]), file=sys.stderr)
            if summary["failed_layers"]:
                print("failed layer groups: " + ", ".join(summary["failed_layers"][:20]), file=sys.stderr)
            return EXIT_OK if summary["ok"] else EXIT_FAIL

        # compare
        explicit_sel = bool(args.smoke or args.scenes or args.themes or args.langs or args.scales)
        if args.timeout <= 0:
            raise SelectionError("--timeout must be > 0", "bad_set")
        report = compare_runs(
            args.reference,
            candidate_exe=args.candidate_exe,
            candidate_dir=args.candidate_dir,
            out_dir=args.out,
            selection=selection,
            explicit_selection=explicit_sel,
            skip_layers=args.skip_layers,
            pixel_tol=args.pixel_tol,
            local_radius=args.local_radius,
            region_size=args.region_size,
            top_hotspots=args.top_hotspots,
            max_diff_ratio=args.max_diff_ratio,
            geom_tol=args.geom_tol,
            heatmaps=args.heatmaps,
            strict_overflow=args.strict_overflow,
            timeout=args.timeout,
        )
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            s = report["summary"]
            print(
                f"compare {report['status'].upper()}: passed={s['passed']} mismatch={s['mismatched']} "
                f"partial={s['partial']} selected={s['selected']} "
                f"layers_failed={s['layers_groups_failed']}/{s['layers_groups_checked']} -> {report['report_path']}"
            )
            for c in report["cases"]:
                if c["status"] not in ("pass",):
                    err = c["error"] or (f"changed_ratio={c['diff']['changed_ratio']:.5f}" if c.get("diff") else "")
                    print(f"  {c['id']}: {c['status']} {err}", file=sys.stderr)
            for gid, lv in report["layers"].items():
                if not lv["ok"]:
                    print(
                        f"  layers {gid}: missing={lv['missing_keys'][:6]} extra={lv['extra_keys'][:6]} "
                        f"geom_diffs={lv['geometry_diffs_count']} errors={lv['cand_errors'][:3]}",
                        file=sys.stderr,
                    )
            if report["overflow"]["total_new"]:
                print(
                    f"  overflow (informational unless --strict-overflow): "
                    f"{report['overflow']['total_new']} new 'does not fit' strings across "
                    f"{len(report['overflow']['cases_with_new_overflow'])} cases",
                    file=sys.stderr,
                )
        return EXIT_OK if report["ok"] else EXIT_FAIL
    except SelectionError as exc:
        print(f"selection/config error ({exc.kind}): {exc}", file=sys.stderr)
        return EXIT_USAGE
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
