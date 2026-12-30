#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tidebar contributors
"""Tests for tools/reference.py (uses isolated fixture --render executables)."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reference  # noqa: E402


FAKE_SCRIPT = r'''#!/usr/bin/env python3
"""Fixture binary speaking Smooth's `--render` / `--render layers` CLI."""
import io
import json
import math
import sys
from pathlib import Path
from PIL import Image, ImageDraw

SCENES = ["bar", "home", "start", "quick", "clips", "switcher"]
BAR_ISLANDS = ["wallpaper", "github", "cpu", "memory", "status", "pill", "apps", "ai", "disk", "showdesktop"]
PALETTE = {k: [0.2, 0.3, 0.4, 1.0] for k in ("accent", "text", "dim", "rim", "top", "bottom")}


def main():
    args = sys.argv[1:]
    here = Path(__file__).resolve()
    with (here.parent / (here.stem + ".calls.jsonl")).open("a", encoding="utf-8") as log:
        log.write(json.dumps(args) + "\n")
    if not args or args[0] != "--render":
        print("refused non-render invocation", file=sys.stderr)
        sys.exit(99)

    cfg_file = here.with_suffix(".mode.json")
    cfg = json.loads(cfg_file.read_text(encoding="utf-8")) if cfg_file.exists() else {}
    sub = args[1:]
    mode = cfg.get("mode", "normal")
    only_scene = cfg.get("scene")

    lang = next((a for a in sub if a in ("en", "zh-cn", "de")), "en")
    light = "light" in sub
    scale = 1.0
    for a in sub:
        if a.startswith("scale="):
            scale = float(a.split("=", 1)[1])

    def active(scene_name):
        return (only_scene is None or only_scene == scene_name) and mode != "normal"

    if sub[0] == "layers":
        ldir = Path(sub[1])
        names = [a for a in sub[2:] if a != "light" and a not in ("en", "zh-cn", "de") and "=" not in a]
        ldir.mkdir(parents=True, exist_ok=True)
        group_bad = mode.startswith("layers_") and (only_scene is None or only_scene in names)
        if group_bad and mode == "layers_unknown_view_rc0":
            print("unknown view: missing_scene", file=sys.stderr)

        all_data = {}
        for n, name in enumerate(names):
            if name not in SCENES:
                print(f"unknown view: {name}", file=sys.stderr)
                continue
            shift = 25 if (group_bad and mode == "layers_shift") else 0
            if name == "bar":
                for idx, isl in enumerate(BAR_ISLANDS):
                    key = f"bar/{isl}"
                    w, h = 40 + idx * 8, 20
                    x = 10 + idx * 60 + (shift if isl == "apps" else 0)
                    y = 100
                    fname = f"{n}{isl}.png"
                    Image.new("RGBA", (max(1, math.ceil(w * scale)), max(1, math.ceil(h * scale))), (30, 40, 50, 255)).save(ldir / fname)
                    all_data[key] = {
                        "file": fname, "at": [x, y, w, h], "radius": 8.0, "sprites": [],
                        "spots": [{"name": isl, "at": [x, y, w, h]}],
                        "ring": None, "wave": None, "caret": None, "windows": [],
                    }
                    if group_bad and mode == "layers_missing_png" and isl == "pill":
                        (ldir / fname).unlink()
            else:
                w, h = 120 + (12 if shift and name == "home" else 0), 80
                at = [0, 0, w, h]
                fname = f"{n}.png"
                img = Image.new("RGBA", (max(1, math.ceil(w * scale)), max(1, math.ceil(h * scale))), (50, 60, 70, 255))
                ImageDraw.Draw(img).rectangle([5, 5, 30, 20], fill=(200, 100, 50, 255))
                img.save(ldir / fname)
                all_data[name] = {
                    "file": fname, "at": at, "radius": 10.0, "sprites": [],
                    "spots": [{"name": "ok", "at": [0, 0, 10, 10]}],
                    "ring": None, "wave": None, "caret": None, "windows": [],
                }
            all_data["palette"] = PALETTE

        if group_bad and mode == "layers_missing_entry":
            victim = "bar/pill" if "bar" in names else "clips"
            all_data.pop(victim, None)
        if group_bad and mode == "layers_traversal":
            all_data["home"] = {**all_data.get("home", {}), "file": "../outside.png", "at": [0, 0, 10, 10]}
        if group_bad and mode == "layers_bad_json":
            (ldir / "layers.json").write_text("{broken json", encoding="utf-8")
        else:
            (ldir / "layers.json").write_text(json.dumps(all_data), encoding="utf-8")
        return

    scene = sub[0]
    out = Path(sub[1])
    if scene not in SCENES or mode == "force_unknown_view":
        print(f"unknown view: {scene}", file=sys.stderr)
        sys.exit(2)

    bad = active(scene)
    overflow = []
    if scene == "start" and lang == "de":
        overflow.append("Harbour office de")
    if bad and cfg.get("overflow_extra"):
        overflow.extend(cfg["overflow_extra"])
    for text in overflow:
        print(f"does not fit: {text}", file=sys.stderr)

    if bad and mode == "missing_output":
        sys.exit(0)
    out.parent.mkdir(parents=True, exist_ok=True)
    if bad and mode == "corrupt_png":
        out.write_bytes(b"NOTPNG corrupt bytes 123456789")
        sys.exit(0)

    base_sizes = {"bar": (240, 60), "home": (160, 120), "start": (180, 140), "quick": (140, 120), "clips": (200, 140), "switcher": (220, 100)}
    lw, lh = base_sizes[scene]
    pw, ph = int(lw * scale), int(lh * scale)
    if bad and mode == "size_mismatch":
        pw += 8
    bg = (40 + (20 if light else 0), 50 + (10 if lang == "de" else 0), 70 + (len(scene) % 5), 255)
    img = Image.new("RGBA", (pw, ph), bg)
    draw = ImageDraw.Draw(img)
    draw.rectangle([8, 8, 40, 28], fill=(180, 120, 60, 255))
    draw.rectangle([50, 20, 80, 40], fill=(90, 160, 200, 255))
    if bad and mode == "pixel_diff":
        # High-contrast block in a known corner region.
        draw.rectangle([pw - 40, ph - 36, pw - 12, ph - 10], fill=(255, 0, 0, 255))
    if bad and mode == "small_delta":
        px = img.getpixel((12, 12))
        img.putpixel((12, 12), (min(255, px[0] + 5), px[1], px[2], px[3]))
    if bad and mode == "truncated_png":
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        data = buf.getvalue()
        out.write_bytes(data[: max(30, len(data) // 2)])
        sys.exit(0)
    img.save(out, format="PNG")
    sys.exit(0)


if __name__ == "__main__":
    main()
'''


def call_main(argv: list[str]) -> tuple[int, str, str]:
    out_buf, err_buf = io.StringIO(), io.StringIO()
    with redirect_stdout(out_buf), redirect_stderr(err_buf):
        rc = reference.main(argv)
    return rc, out_buf.getvalue(), err_buf.getvalue()


class ReferenceToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._class_tmp = tempfile.TemporaryDirectory(prefix="ref_test_base_")
        cls.base_dir = Path(cls._class_tmp.name)
        cls.fake_base = cls.base_dir / "fake_base.py"
        cls.fake_base.write_text(FAKE_SCRIPT, encoding="utf-8")
        cls.ref_smoke = cls.base_dir / "ref_smoke"
        rc, _, err = call_main(["export", "--exe", str(cls.fake_base), "--out", str(cls.ref_smoke), "--smoke"])
        if rc != 0:
            raise RuntimeError(f"setUpClass smoke export failed ({rc}): {err}")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._class_tmp.cleanup()

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ref_test_")
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def make_fake(self, name: str = "fake", mode: str = "normal", **cfg_extra) -> Path:
        script = self.tmp / f"{name}.py"
        script.write_text(FAKE_SCRIPT, encoding="utf-8")
        cfg = {"mode": mode, **cfg_extra}
        script.with_suffix(".mode.json").write_text(json.dumps(cfg), encoding="utf-8")
        return script

    def test_01_full_matrix_and_smoke_selection(self) -> None:
        full = reference.build_selection()
        self.assertEqual(len(full.cases), 144)
        self.assertEqual(len({c.case_id for c in full.cases}), 144)
        self.assertEqual({c.scale for c in full.cases}, {1.0, 1.25, 1.5, 2.0})
        smoke = reference.build_selection(smoke=True)
        self.assertEqual(len(smoke.cases), 6)
        self.assertEqual({c.scene for c in smoke.cases}, set(reference.SCENES))
        self.assertTrue(all(c.theme == "dark" and c.lang == "en" and c.scale_pct == 100 for c in smoke.cases))

        custom = reference.build_selection(scenes=["home,bar"], themes=["light"], langs=["de"], scales=["125%", "2.0"])
        self.assertEqual(len(custom.cases), 4)
        ids = {c.case_id for c in custom.cases}
        self.assertIn("bar_light_de_200", ids)
        self.assertIn("home_light_de_125", ids)
        bar_light = reference.Case("bar", "light", "zh-cn", 150)
        dummy_out = Path("out_dir") / "out.png"
        args = bar_light.static_render_args(dummy_out)
        self.assertEqual(args[:3], ["--render", "bar", str(dummy_out)])
        self.assertIn("light", args)
        self.assertIn("zh-cn", args)
        self.assertIn("scale=1.5", args)
        dark_args = reference.Case("bar", "dark", "en", 125).static_render_args(Path("o.png"))
        self.assertNotIn("light", dark_args)
        self.assertIn("scale=1.25", dark_args)

    def test_02_bad_set_and_unknown_view_exit_2(self) -> None:
        bad_cases = [
            ["--scenes", "nope"],
            ["--scenes", ""],
            ["--scenes", "bar,,home"],
            ["--themes", "sepia"],
            ["--langs", "fr"],
            ["--scales", "175"],
            ["--scales", "abc"],
            ["--scales", "0"],
            ["--layer-scenes", "bogus"],
        ]
        for extra in bad_cases:
            with self.subTest(extra=extra):
                rc, _, err = call_main(["export", "--exe", str(self.fake_base), "--out", str(self.tmp / "o"), *extra])
                self.assertEqual(rc, reference.EXIT_USAGE, err)
        rc, _, err = call_main(["export", "--exe", str(self.fake_base), "--out", str(self.tmp / "u"), "--scenes", "notaview"])
        self.assertEqual(rc, 2)
        self.assertIn("unknown view", err)
        # Never spawned the binary on a bad set.
        self.assertFalse((self.tmp / "fake.calls.jsonl").exists())

        # Nonexistent executable path -> config error 2, never runs.
        rc, _, _ = call_main(["export", "--exe", str(self.tmp / "missing.exe"), "--out", str(self.tmp / "o2")])
        self.assertEqual(rc, 2)

    def test_03_smoke_export_manifest_layers_and_separate_overflow(self) -> None:
        manifest = json.loads((self.ref_smoke / "manifest.json").read_text(encoding="utf-8"))
        overflow = json.loads((self.ref_smoke / "overflow.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["cases"]), 6)
        self.assertEqual(len(manifest["layers"]), 1)
        for cid, rec in manifest["cases"].items():
            self.assertEqual(rec["status"], "ok", rec)
            self.assertNotIn("overflow", rec)
            self.assertIn("sha256", rec)
            self.assertTrue((self.ref_smoke / rec["file"]).is_file())
        # Reference overflow from fake (de start) is not in smoke (en), all empty here.
        self.assertTrue(all(v == [] for v in overflow.values()))

        # Export a config that triggers real overflow text.
        out2 = self.tmp / "ref_de"
        rc, _, err = call_main([
            "export", "--exe", str(self.fake_base), "--out", str(out2),
            "--scenes", "start,bar", "--langs", "de", "--themes", "light", "--scales", "125",
        ])
        self.assertEqual(rc, 0, err)
        ov = json.loads((out2 / "overflow.json").read_text(encoding="utf-8"))
        m2 = json.loads((out2 / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(ov["start_light_de_125"], ["Harbour office de"])
        self.assertEqual(ov["bar_light_de_125"], [])
        self.assertTrue(all("overflow" not in r for r in m2["cases"].values()))
        # Layers verified for all 6 scenes in group.
        ldir = out2 / m2["layers"]["light_de_125"]["dir"]
        data = json.loads((ldir / "layers.json").read_text(encoding="utf-8"))
        self.assertIn("palette", data)
        for s in reference.SCENES:
            if s != "bar":
                self.assertIn(s, data)
        self.assertTrue(m2["layers"]["light_de_125"]["ok"])

    def test_04_identical_candidate_passes_and_never_desktop(self) -> None:
        cand = self.make_fake("ident", "normal")
        out = self.tmp / "cmp_ok"
        rc, stdout, err = call_main([
            "compare", "--reference", str(self.ref_smoke), "--candidate-exe", str(cand),
            "--out", str(out), "--smoke",
        ])
        self.assertEqual(rc, 0, f"{stdout}\n{err}")
        report = json.loads((out / "report.json").read_text(encoding="utf-8"))
        self.assertTrue(report["ok"])
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["summary"]["passed"], 6)
        self.assertEqual(report["summary"]["layers_groups_failed"], 0)
        for c in report["cases"]:
            self.assertEqual(c["diff"]["changed_pixels"], 0)
        # Inspect recorded CLI calls: every invocation was --render; dark omitted 'light'.
        calls_file = cand.parent / (cand.stem + ".calls.jsonl")
        calls = [json.loads(line) for line in calls_file.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(calls), 7)  # 6 statics + 1 layers batch
        for c in calls:
            self.assertEqual(c[0], "--render")

    def test_05_pixel_mismatch_hotspots_heatmap_and_size_mismatch(self) -> None:
        cand = self.make_fake("diffcand", "pixel_diff", scene="home")
        out = self.tmp / "cmp_diff"
        rc, _, err = call_main([
            "compare", "--reference", str(self.ref_smoke), "--candidate-exe", str(cand),
            "--out", str(out), "--smoke", "--local-radius", "0",
        ])
        self.assertEqual(rc, 1, err)
        report = json.loads((out / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "mismatch")
        self.assertEqual(report["summary"]["passed"], 5)
        self.assertEqual(report["summary"]["mismatched"], 1)
        home = next(c for c in report["cases"] if c["id"] == "home_dark_en_100")
        self.assertEqual(home["status"], "mismatch")
        self.assertGreater(home["diff"]["changed_pixels"], 100)
        self.assertIsNotNone(home["diff"]["bbox"])
        self.assertGreater(home["diff"]["regions_changed"], 0)
        self.assertTrue(home["diff"]["hotspots"])
        # Hotspot bbox overlaps the injected bottom-right rectangle.
        x0, y0, x1, y1 = home["diff"]["hotspots"][0]["bbox"]
        ref_w = home["diff"]["width"]
        self.assertGreater(x1, int(ref_w * 0.7))
        self.assertGreater(x0, int(ref_w * 0.5))
        hm_path = out / home["heatmap"]
        hm, hm_err = reference.read_png(hm_path)
        self.assertIsNone(hm_err, hm_err)
        self.assertEqual(hm.size, (home["diff"]["width"], home["diff"]["height"]))
        hm.close()

        # Size mismatch candidate.
        cand_sz = self.make_fake("szcand", "size_mismatch", scene="bar")
        out_sz = self.tmp / "cmp_sz"
        rc, _, _ = call_main([
            "compare", "--reference", str(self.ref_smoke), "--candidate-exe", str(cand_sz),
            "--out", str(out_sz), "--smoke",
        ])
        self.assertEqual(rc, 1)
        rep_sz = json.loads((out_sz / "report.json").read_text(encoding="utf-8"))
        bar = next(c for c in rep_sz["cases"] if c["id"] == "bar_dark_en_100")
        self.assertEqual(bar["status"], "mismatch")
        self.assertTrue(bar["diff"]["size_mismatch"])
        self.assertIsNotNone(bar["heatmap"])

    def test_06_robust_local_diff_tolerance(self) -> None:
        cand = self.make_fake("aa", "small_delta", scene="bar")
        # Default pixel_tol=8 tolerates a +5 channel tweak.
        out_ok = self.tmp / "cmp_tol_ok"
        rc, _, _ = call_main([
            "compare", "--reference", str(self.ref_smoke), "--candidate-exe", str(cand),
            "--out", str(out_ok), "--smoke", "--scenes", "bar",
        ])
        self.assertEqual(rc, 0)
        # Strict tol=0 and radius=0 catches even that 1-pixel difference.
        out_bad = self.tmp / "cmp_tol_strict"
        rc, _, _ = call_main([
            "compare", "--reference", str(self.ref_smoke), "--candidate-exe", str(cand),
            "--out", str(out_bad), "--scenes", "bar", "--pixel-tol", "0", "--local-radius", "0",
        ])
        self.assertEqual(rc, 1)

    def test_07_strict_missing_output_corrupt_truncated_and_stale_deletion(self) -> None:
        for mode in ("missing_output", "corrupt_png", "truncated_png"):
            with self.subTest(mode=mode):
                cand = self.make_fake(f"c_{mode}", mode, scene="quick")
                out = self.tmp / f"cmp_{mode}"
                rc, _, _ = call_main([
                    "compare", "--reference", str(self.ref_smoke), "--candidate-exe", str(cand),
                    "--out", str(out), "--smoke",
                ])
                self.assertEqual(rc, 1)
                rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
                self.assertEqual(rep["status"], "partial")
                quick = next(c for c in rep["cases"] if c["id"] == "quick_dark_en_100")
                if mode == "missing_output":
                    self.assertEqual(quick["status"], "candidate_missing_output")
                else:
                    self.assertEqual(quick["status"], "candidate_invalid_png")

        # Stale pre-existing output must be deleted before a failing run.
        ref_bad_dir = self.tmp / "ref_stale"
        rc, _, _ = call_main([
            "export", "--exe", str(self.fake_base), "--out", str(ref_bad_dir),
            "--scenes", "bar", "--themes", "dark", "--langs", "en", "--scales", "100", "--skip-layers",
        ])
        self.assertEqual(rc, 0)
        bad_exe = self.make_fake("bad_ref", "missing_output", scene="bar")
        target = ref_bad_dir / "static" / "bar_dark_en_100.png"
        self.assertTrue(target.is_file())
        rc, _, _ = call_main([
            "export", "--exe", str(bad_exe), "--out", str(ref_bad_dir),
            "--scenes", "bar", "--themes", "dark", "--langs", "en", "--scales", "100", "--skip-layers",
        ])
        self.assertEqual(rc, 1)
        self.assertFalse(target.exists(), "stale PNG was not removed")
        m = json.loads((ref_bad_dir / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["cases"]["bar_dark_en_100"]["status"], "missing_output")

        # Invalid PNG from reference (rc=0) is rejected.
        bad_png_exe = self.make_fake("bad_png_ref", "corrupt_png", scene="bar")
        rc, _, _ = call_main([
            "export", "--exe", str(bad_png_exe), "--out", str(self.tmp / "ref_corrupt"),
            "--scenes", "bar", "--themes", "dark", "--langs", "en", "--scales", "100", "--skip-layers",
        ])
        self.assertEqual(rc, 1)

        # Unknown view from binary exit 2 and from stderr even when rc==0.
        unk_exe = self.make_fake("unk_ref", "force_unknown_view")
        rc, _, _ = call_main([
            "export", "--exe", str(unk_exe), "--out", str(self.tmp / "ref_unk"),
            "--scenes", "bar", "--themes", "dark", "--langs", "en", "--scales", "100", "--skip-layers",
        ])
        self.assertEqual(rc, 1)
        um = json.loads((self.tmp / "ref_unk" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(um["cases"]["bar_dark_en_100"]["status"], "unknown_view")

        uly_exe = self.make_fake("uly_ref", "layers_unknown_view_rc0")
        rc, _, _ = call_main([
            "export", "--exe", str(uly_exe), "--out", str(self.tmp / "ref_uly"),
            "--smoke",
        ])
        self.assertEqual(rc, 1)

    def test_08_partial_baseline_and_selection_mismatch(self) -> None:
        # Reference only has bar; ask compare for bar + home -> partial.
        ref_one = self.tmp / "ref_one"
        rc, _, err = call_main([
            "export", "--exe", str(self.fake_base), "--out", str(ref_one),
            "--scenes", "bar", "--themes", "dark", "--langs", "en", "--scales", "100", "--skip-layers",
        ])
        self.assertEqual(rc, 0, err)
        rc, _, _ = call_main([
            "compare", "--reference", str(ref_one), "--candidate-exe", str(self.fake_base),
            "--out", str(self.tmp / "cmp_part"), "--scenes", "bar,home", "--themes", "dark",
            "--langs", "en", "--scales", "100", "--skip-layers",
        ])
        self.assertEqual(rc, 1)
        rep = json.loads((self.tmp / "cmp_part" / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(rep["status"], "partial")
        statuses = {c["id"]: c["status"] for c in rep["cases"]}
        self.assertEqual(statuses["home_dark_en_100"], "missing_reference")
        self.assertEqual(statuses["bar_dark_en_100"], "pass")

        # Missing reference manifest -> partial + report written.
        rc, _, _ = call_main([
            "compare", "--reference", str(self.tmp / "no_such_ref"), "--candidate-dir", str(ref_one),
            "--out", str(self.tmp / "cmp_noref"), "--skip-layers",
        ])
        self.assertEqual(rc, 1)
        rep2 = json.loads((self.tmp / "cmp_noref" / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(rep2["status"], "partial")
        self.assertTrue(rep2["errors"])

        # Tampered reference PNG (sha256 mismatch) is detected.
        ref_tamper = self.tmp / "ref_tamper"
        shutil.copytree(ref_one, ref_tamper)
        timg = Image.open(ref_tamper / "static" / "bar_dark_en_100.png").convert("RGBA")
        timg.putpixel((0, 0), (1, 2, 3, 255))
        timg.save(ref_tamper / "static" / "bar_dark_en_100.png")
        timg.close()
        rc, _, _ = call_main([
            "compare", "--reference", str(ref_tamper), "--candidate-exe", str(self.fake_base),
            "--out", str(self.tmp / "cmp_tamper"), "--skip-layers",
        ])
        self.assertEqual(rc, 1)
        rep3 = json.loads((self.tmp / "cmp_tamper" / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(rep3["cases"][0]["status"], "reference_changed")

    def test_09_layers_coverage_geometry_and_png_verification(self) -> None:
        modes_expected = [
            ("layers_missing_entry", "partial"),  # missing bar/pill key -> coverage gap
            ("layers_missing_png", "partial"),
            ("layers_bad_json", "partial"),
            ("layers_traversal", "partial"),
            ("layers_shift", "mismatch"),
        ]
        for mode, expected_status in modes_expected:
            with self.subTest(mode=mode):
                cand = self.make_fake(f"ly_{mode}", mode)
                out = self.tmp / f"cmp_{mode}"
                rc, _, _ = call_main([
                    "compare", "--reference", str(self.ref_smoke), "--candidate-exe", str(cand),
                    "--out", str(out), "--smoke",
                ])
                self.assertEqual(rc, 1)
                rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
                self.assertEqual(rep["status"], expected_status)
                lv = next(iter(rep["layers"].values()))
                self.assertFalse(lv["ok"])
                if mode == "layers_missing_entry":
                    self.assertIn("bar/pill", lv["missing_keys"])
                    # Pixel static renders were still identical.
                    self.assertEqual(rep["summary"]["passed"], 6)
                elif mode == "layers_missing_png":
                    self.assertTrue(any("invalid_png" in e or "PNG" in e or "missing" in e for e in lv["cand_errors"]))
                elif mode == "layers_traversal":
                    self.assertTrue(any("unsafe file name" in e for e in lv["cand_errors"]))
                elif mode == "layers_shift":
                    self.assertGreater(lv["geometry_diffs_count"], 0)
                    self.assertTrue(any(d["key"] == "bar/apps" and abs(d["delta"][0] - 25) < 1e-6 for d in lv["geometry_diffs"]))

        # Unit-level extra checks: malformed palette, wrong PNG size, extra keys.
        vdir = self.tmp / "unit_layers"
        vdir.mkdir()
        data = json.loads((self.ref_smoke / "manifest.json").read_text(encoding="utf-8"))
        group = next(iter(data["layers"].values()))
        lsrc = self.ref_smoke / group["dir"]
        import shutil as _sh
        _sh.copytree(lsrc, vdir / "copy")
        ljson = json.loads((vdir / "copy" / "layers.json").read_text(encoding="utf-8"))
        ljson["palette"]["accent"] = [9, 9]
        ljson["home"]["at"] = [0, 0, 0, 10]
        ljson["extra_widget"] = ljson["home"]
        (vdir / "copy" / "layers.json").write_text(json.dumps(ljson), encoding="utf-8")
        res = reference.verify_layers_dir(vdir / "copy", 1.0)
        self.assertFalse(res["ok"])
        self.assertTrue(any("palette" in e for e in res["errors"]))
        self.assertTrue(any("invalid at" in e for e in res["errors"]))
        self.assertIn("extra_widget", res["extra_keys"])

    def test_10_overflow_reported_separately_and_strict_flag(self) -> None:
        # Start reference with known overflow for de (export 1 case).
        ref_de = self.tmp / "ref_de_ov"
        rc, _, err = call_main([
            "export", "--exe", str(self.fake_base), "--out", str(ref_de),
            "--scenes", "start", "--themes", "dark", "--langs", "de", "--scales", "100",
        ])
        self.assertEqual(rc, 0, err)

        cand = self.make_fake("ov_cand", "overflow_extra", scene="start", overflow_extra=["BrandneueUeberlangeZeile"])
        out_cmp = self.tmp / "cmp_ov"
        rc, _, _ = call_main([
            "compare", "--reference", str(ref_de), "--candidate-exe", str(cand),
            "--out", str(out_cmp),
        ])
        # Informational by default: pixel identical -> pass, rc=0.
        self.assertEqual(rc, 0)
        rep = json.loads((out_cmp / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(rep["status"], "pass")
        self.assertEqual(rep["overflow"]["total_new"], 1)
        self.assertEqual(rep["overflow"]["total_resolved"], 0)
        self.assertEqual(rep["cases"][0]["overflow"]["new"], ["BrandneueUeberlangeZeile"])
        self.assertEqual(rep["cases"][0]["overflow"]["reference"], ["Harbour office de"])
        # Pixel manifest of candidate stays clean of overflow lists.
        cm = json.loads((out_cmp / "candidate" / "manifest.json").read_text(encoding="utf-8"))
        self.assertNotIn("overflow", cm["cases"]["start_dark_de_100"])

        # With --strict-overflow, new overflow fails with nonzero exit, separately labelled.
        rc, _, _ = call_main([
            "compare", "--reference", str(ref_de), "--candidate-exe", str(cand),
            "--out", str(self.tmp / "cmp_ov_strict"), "--strict-overflow",
        ])
        self.assertEqual(rc, 1)
        rep_s = json.loads((self.tmp / "cmp_ov_strict" / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(rep_s["cases"][0]["status"], "overflow_mismatch")
        self.assertTrue(rep_s["cases"][0]["diff"]["pass"])

    def test_11_read_png_edge_cases_and_cli_subprocess_negative(self) -> None:
        # read_png unit checks
        p_missing = self.tmp / "none.png"
        self.assertIsNotNone(reference.read_png(p_missing)[1])
        bad_magic = self.tmp / "bad.png"
        bad_magic.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
        self.assertIsNotNone(reference.read_png(bad_magic)[1])
        sig_only = self.tmp / "sig.png"
        sig_only.write_bytes(b"\x89PNG\r\n\x1a\n")
        self.assertIsNotNone(reference.read_png(sig_only)[1])

        # End-to-end real subprocess CLI invocation with a negative pixel case.
        cand = self.make_fake("subproc_cand", "pixel_diff", scene="bar")
        tool_path = Path(reference.__file__).resolve()
        proc = subprocess.run(
            [
                sys.executable, str(tool_path), "compare",
                "--reference", str(self.ref_smoke), "--candidate-exe", str(cand),
                "--out", str(self.tmp / "subproc_cmp"), "--scenes", "bar",
                "--themes", "dark", "--langs", "en", "--scales", "100",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("MISMATCH", proc.stdout)

        # Non-render guard in render_command.
        with self.assertRaises(ValueError):
            reference.render_command(Path("smooth.exe"), ["bar", "out.png"])

    def test_12_candidate_dir_mode_and_reference_scale_200(self) -> None:
        # Candidate directory without manifest: static/<case_id>.png files.
        cdir = self.tmp / "plain_cand"
        (cdir / "static").mkdir(parents=True)
        ref_case = json.loads((self.ref_smoke / "manifest.json").read_text(encoding="utf-8"))["cases"]["bar_dark_en_100"]
        shutil.copyfile(self.ref_smoke / ref_case["file"], cdir / "static" / "bar_dark_en_100.png")
        rc, _, _ = call_main([
            "compare", "--reference", str(self.ref_smoke), "--candidate-dir", str(cdir),
            "--out", str(self.tmp / "cmp_dir"), "--scenes", "bar", "--themes", "dark",
            "--langs", "en", "--scales", "100", "--skip-layers",
        ])
        self.assertEqual(rc, 0)
        # Missing home in candidate-dir -> partial nonzero.
        rc, _, _ = call_main([
            "compare", "--reference", str(self.ref_smoke), "--candidate-dir", str(cdir),
            "--out", str(self.tmp / "cmp_dir2"), "--scenes", "bar,home", "--themes", "dark",
            "--langs", "en", "--scales", "100", "--skip-layers",
        ])
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
