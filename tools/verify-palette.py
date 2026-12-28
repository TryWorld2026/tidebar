#!/usr/bin/env python3
"""Black-box regression suite for PRD F-04 (8) — wallpaper palette (3-5 dominant colours).

Drives the real dist/tidebar.exe with a clean config (default accent = wallpaper auto) against a
throwaway Win32 dummy app launched twice so its slot carries an accent-coloured multi-window count
badge. The accent submenu must list five wallpaper swatches (壁纸主色 1..5（#RRGGBB）), ordered by
population, close to an independent Python re-implementation of palette.blood's greedy-seed + 2x
Lloyd clustering over the same 48x27 wallpaper sample. Picking a swatch must persist accent=5 +
the raw sampled hex, check that item, and paint the badge in vivid(sample); the choice must survive
a restart, switch cleanly back to a preset, and hot-reload back to a swatch from settings.json.

User %APPDATA%\\Tidebar state is backed up before the run and restored afterwards; captures go to
docs/verify/m1/. Exit code 0 iff every check passes.
"""

import colorsys
import ctypes
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes

from PIL import Image, ImageGrab

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "dist", "tidebar.exe")
CFG_DIR = os.path.join(os.environ["APPDATA"], "Tidebar")
CFG_FILE = os.path.join(CFG_DIR, "settings.json")
PINS_FILE = os.path.join(CFG_DIR, "pins.txt")
HIDDEN_FILE = os.path.join(CFG_DIR, "hidden.txt")
ICONS_DIR = os.path.join(CFG_DIR, "icons")

_spec = importlib.util.spec_from_file_location("verify_accent_mod", os.path.join(ROOT, "tools", "verify-accent.py"))
A = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(A)
X = A.X

u = ctypes.windll.user32
u.SetProcessDPIAware()

# ---- layout.blood mirrored: 1 group / 1 slot, default tier, bottom position ----
WIN_W = 451.33
WIN_H = 116.0
PAL_RE = re.compile(r"壁纸主色\s*(\d).*?[（(]#([0-9A-Fa-f]{6})[）)]")
HEX_RE = re.compile(r"（#([0-9A-Fa-f]{6})）")

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


def palette_submenu():
    """Open dock menu -> 强调色; returns (items [(label, checked, grayed)], accent items)."""
    sm, labs = None, []
    for _attempt in range(3):
        ms = A.open_dock_menu()
        if not ms:
            A.dock_menu_idle()
            time.sleep(0.3)
            continue
        sm, labs = A.hover_submenu(ms, A.ACCENT_SUB, A.ACCENT_NEEDLE)
        if sm is not None:
            break
        A.dock_menu_idle()
        time.sleep(0.3)
    if sm is None:
        return [], []
    hm = A.hmenu_of(sm[0])
    items = []
    n = u.GetMenuItemCount(hm)
    for i in range(n):
        lab = labs[i] if i < len(labs) else ""
        st = u.GetMenuState(hm, i, 0x400)
        items.append((lab, bool(st & 0x8), bool(st & 0x1)))
    A.dock_menu_idle()
    return items, labs


def launch_dummies(dup_exe, rcw):
    ps = [
        subprocess.Popen([dup_exe, "PalA", "13", str(rcw.left + 120), str(rcw.top + 80)]),
        subprocess.Popen([dup_exe, "PalB", "14", str(rcw.left + 540), str(rcw.top + 80)]),
    ]
    t0 = time.time()
    while time.time() - t0 < 4.0:
        if A.find_dummy("PalA") and A.find_dummy("PalB"):
            break
        time.sleep(0.06)
    return ps, A.find_dummy("PalA"), A.find_dummy("PalB")


# ---- independent Python port of palette.blood's wallpaper palette ----
def py_hsl(r, g, b):
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return h * 360.0, l, s


def py_from_hsl(h, l, s):
    r, g, b = colorsys.hls_to_rgb(h / 360.0, l, s)
    return r, g, b


def _lin(c):
    return c * c


def _lum(c):
    return 0.2126 * _lin(c[0]) + 0.7152 * _lin(c[1]) + 0.0722 * _lin(c[2])


def _contrast(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def py_vivid(rgb):
    h, l, s = py_hsl(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    c = py_from_hsl(h, min(max(l, 0.58), 0.68), min(max(s, 0.55), 0.85))
    base = (0x13 / 255.0, 0x13 / 255.0, 0x18 / 255.0)
    out = list(c)
    for _ in range(8):
        if _contrast(out, base) >= 5.0:
            break
        out = [v + (1.0 - v) * 0.08 for v in out]
    return tuple(int(min(max(v, 0.0), 1.0) * 255.0 + 0.5) for v in out)


def bucket_of(r, g, b):
    ri = min(int(r * 4.0), 3)
    gi = min(int(g * 4.0), 3)
    bi = min(int(b * 4.0), 3)
    return ri * 16 + gi * 4 + bi


def dist2(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2


def pack_hex(c):
    return tuple(int(min(max(v, 0.0), 1.0) * 255.0 + 0.5) for v in c)


def python_palette(samples):
    """samples: list of (r, g, b) floats in 0..1."""
    seeds = []
    ns = 0
    while ns < 5:
        best_b, best_sc, best_c = -1, 0.0, None
        for bidx in range(64):
            pts = [p for p in samples if bucket_of(*p) == bidx]
            if not pts:
                continue
            cnt = len(pts)
            cr = sum(p[0] for p in pts) / cnt
            cg = sum(p[1] for p in pts) / cnt
            cb = sum(p[2] for p in pts) / cnt
            cc = (cr, cg, cb)
            sat = py_hsl(cr, cg, cb)[2]
            sc = cnt * (0.35 + sat)
            if ns > 0:
                md = min(dist2(cc, s) for s in seeds)
                sc = sc * math.sqrt(md)
            if sc > best_sc:
                best_sc, best_b, best_c = sc, bidx, cc
        if best_b < 0:
            break
        seeds.append(best_c)
        ns += 1
    if not seeds:
        return []
    counts = [0.0] * ns
    sums = [[0.0, 0.0, 0.0] for _ in range(ns)]
    for _it in range(2):
        counts = [0.0] * ns
        sums = [[0.0, 0.0, 0.0] for _ in range(ns)]
        for p in samples:
            bi = 0
            bd = dist2(p, seeds[0])
            for k in range(1, ns):
                d = dist2(p, seeds[k])
                if d < bd:
                    bd, bi = d, k
            counts[bi] += 1.0
            sums[bi][0] += p[0]
            sums[bi][1] += p[1]
            sums[bi][2] += p[2]
        for k in range(ns):
            if counts[k] > 0:
                seeds[k] = (sums[k][0] / counts[k], sums[k][1] / counts[k], sums[k][2] / counts[k])
    order = sorted(range(ns), key=lambda k: counts[k], reverse=True)
    out = []
    for k in order:
        r, g, b = pack_hex(seeds[k])
        out.append((r, g, b))
    return out


def wallpaper_python_palette():
    buf = ctypes.create_unicode_buffer(260)
    if not u.SystemParametersInfoW(0x0073, 260, buf, 0):
        return None, ""
    path = buf.value
    if not path or not os.path.isfile(path):
        return None, path
    try:
        im = Image.open(path).convert("RGB").resize((48, 27), Image.LANCZOS)
    except Exception:
        return None, path
    samples = []
    raw = im.tobytes()
    for i in range(0, len(raw), 3):
        samples.append((raw[i] / 255.0, raw[i + 1] / 255.0, raw[i + 2] / 255.0))
    return python_palette(samples), path


def parse_swatches(labs):
    out = []
    for lab in labs:
        m = PAL_RE.search(lab)
        if m:
            out.append((int(m.group(1)), int(m.group(2), 16), lab))
    return out


def close_app(tb):
    if tb is None:
        return None
    u.PostMessageW(A.g_hwnd, 0x0010, 0, 0)
    try:
        code = tb.wait(timeout=4)
    except Exception:
        code = None
    time.sleep(0.6)
    return code


def main():
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    cc = shutil.which("clang++") or shutil.which("g++")
    if not cc:
        print("FAIL: no clang++/g++ to build dummy apps")
        return 1

    os.makedirs(A.OUT_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="tidebar-palette-")
    base_exe = os.path.join(tmp, "pal_base.exe")
    src = os.path.join(ROOT, "tools", "dummy_window.cpp")
    r = subprocess.run([cc, "-O2", "-mwindows", src, "-o", base_exe], capture_output=True, text=True)
    if r.returncode != 0:
        print("FAIL: dummy compile failed:", r.stderr)
        shutil.rmtree(tmp, ignore_errors=True)
        return 1
    dup_exe = os.path.join(tmp, "pal_dup.exe")
    shutil.copyfile(base_exe, dup_exe)

    backup = {}
    for f in (CFG_FILE, PINS_FILE, HIDDEN_FILE):
        if os.path.exists(f):
            with open(f, "rb") as fh:
                backup[f] = fh.read()
    backup_icons = {}
    if os.path.isdir(ICONS_DIR):
        for fn in os.listdir(ICONS_DIR):
            with open(os.path.join(ICONS_DIR, fn), "rb") as fh:
                backup_icons[fn] = fh.read()

    dummies = []
    tb = None
    try:
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        for f in (CFG_FILE, PINS_FILE, HIDDEN_FILE):
            if os.path.exists(f):
                os.remove(f)
        if os.path.isdir(ICONS_DIR):
            for fn in os.listdir(ICONS_DIR):
                os.remove(os.path.join(ICONS_DIR, fn))
        subprocess.run(["taskkill", "/F", "/FI", "IMAGENAME eq pal_*.exe"], capture_output=True)

        rcw = wintypes.RECT()
        u.SystemParametersInfoW(0x0030, 0, ctypes.byref(rcw), 0)
        dummies, h_a, h_b = launch_dummies(dup_exe, rcw)
        check("two dummy windows are visible", all([h_a, h_b]), (h_a, h_b))

        tb, g_hwnd = A.start_tidebar([])
        A.g_hwnd = g_hwnd
        ok, dims = A.wait_size(g_hwnd, WIN_W, WIN_H, timeout=4.0)
        time.sleep(1.0)
        ok, dims = A.wait_size(g_hwnd, WIN_W, WIN_H, timeout=1.5)
        check("one group: bar is 1 slot wide (451.3 x 116 DIP)",
              ok and abs(dims[0] - WIN_W) <= 2.5 and abs(dims[1] - WIN_H) <= 2.5, dims)
        X.V.park_mouse()
        time.sleep(0.4)

        # ---- 1. palette swatches listed in the accent submenu ----
        py_pal, wp_path = wallpaper_python_palette()
        check("wallpaper sample computed in Python", bool(py_pal), (wp_path, py_pal))
        items, labs = palette_submenu()
        sw = parse_swatches([lab for lab, _c, _g in items])
        check("accent submenu lists five 壁纸主色 swatches with #RRGGBB labels",
              len(sw) == 5 and [s[0] for s in sw] == [1, 2, 3, 4, 5], [s[2] for s in sw])
        item_map = {lab: (chk, gry) for lab, chk, gry in items}
        check("wallpaper swatches are enabled (wallpaper sampled)",
              all(not item_map[s[2]][1] for s in sw), [(s[2], item_map[s[2]]) for s in sw])
        hexes = [s[1] for s in sw]
        check("five swatches are sampled colours (not all identical, none is the fallback indigo)",
              len(set(hexes)) >= 3 and 0x6366F1 not in hexes, ["#%06X" % h for h in hexes])
        auto_lab = next((lab for lab, _c, _g in items if "壁纸取色（自动）" in lab), "")
        check("default accent=wallpaper checks 壁纸取色（自动）", item_map.get(auto_lab, (False, False))[0], item_map.get(auto_lab))
        check("no wallpaper swatch is checked while accent=0",
              all(not item_map[s[2]][0] for s in sw), [(s[2], item_map[s[2]][0]) for s in sw])

        # ---- 2. independent Python port comparison ----
        if py_pal and len(sw) == 5:
            errs = []
            for k in range(min(len(py_pal), len(sw))):
                pr, pg, pb = py_pal[k]
                got = sw[k][1]
                er = abs(((got >> 16) & 255) - pr)
                eg = abs(((got >> 8) & 255) - pg)
                eb = abs((got & 255) - pb)
                errs.append((k + 1, max(er, eg, eb), "#%06X" % got, "#%02X%02X%02X" % (pr, pg, pb)))
            good = sum(1 for _k, e, _g, _p in errs if e <= 28)
            check("swatch hexes match the Python palette port (>=4 of 5 within 28/channel)",
                  good >= 4, errs)

        # ---- 3. pick 壁纸主色 1 -> accent=5 + raw hex persisted ----
        hex1 = sw[0][1] if sw else 0
        hex2 = sw[1][1] if len(sw) > 1 else 0
        hex3 = sw[2][1] if len(sw) > 2 else 0
        okp, _labs = A.pick_accent("壁纸主色 1")
        check("click 壁纸主色 1 in the submenu", okp, _labs)
        time.sleep(0.4)
        cfg = A.read_cfg()
        check("picking swatch 1 persists accent=5 + raw sampled hex",
              cfg.get("accent") == 5 and cfg.get("accent_hex") == hex1, (cfg.get("accent"), hex(cfg.get("accent_hex", 0)), hex(hex1)))
        v1 = py_vivid(((hex1 >> 16) & 255, (hex1 >> 8) & 255, hex1 & 255))
        ok, smp, exp = A.badge_hue_matches(g_hwnd, v1, tol=32.0)
        check("badge hue follows vivid(wallpaper swatch 1)", ok, (smp, "expected hue", exp, "vivid", v1))
        items2, _l2 = palette_submenu()
        im2 = {lab: (chk, gry) for lab, chk, gry in items2}
        s_lab1 = next((lab for lab, _c, _g in items2 if PAL_RE.search(lab) and PAL_RE.search(lab).group(1) == "1"), "")
        check("swatch 1 is checked in the submenu", im2.get(s_lab1, (False, False))[0], im2.get(s_lab1))
        auto2 = next((lab for lab, _c, _g in items2 if "壁纸取色（自动）" in lab), "")
        check("壁纸取色（自动） is unchecked after picking a swatch", not im2.get(auto2, (False, False))[0], im2.get(auto2))
        check("no other swatch is checked", all(not im2[s[2]][0] for s in parse_swatches(list(im2))[1:]), [(s[2], im2[s[2]][0]) for s in parse_swatches(list(im2))])
        A.grab_window(g_hwnd, "f04-wallpaper-palette.png")

        # ---- 4. pick 壁纸主色 3 -> distinct swatch ----
        okp, _labs = A.pick_accent("壁纸主色 3")
        check("click 壁纸主色 3 in the submenu", okp, _labs)
        time.sleep(0.4)
        cfg = A.read_cfg()
        check("picking swatch 3 updates accent_hex to its raw sampled hex",
              cfg.get("accent") == 5 and cfg.get("accent_hex") == hex3, (cfg.get("accent"), hex(cfg.get("accent_hex", 0)), hex(hex3)))
        if hex3 and hex3 != hex1:
            v3 = py_vivid(((hex3 >> 16) & 255, (hex3 >> 8) & 255, hex3 & 255))
            ok, smp, exp = A.badge_hue_matches(g_hwnd, v3, tol=32.0)
            check("badge hue follows vivid(wallpaper swatch 3)", ok, (smp, "expected hue", exp, "vivid", v3))
        items3, _l3 = palette_submenu()
        im3 = {lab: (chk, gry) for lab, chk, gry in items3}
        s_lab3 = next((lab for lab, _c, _g in items3 if PAL_RE.search(lab) and PAL_RE.search(lab).group(1) == "3"), "")
        check("swatch 3 is checked (and swatch 1 is not)",
              im3.get(s_lab3, (False, False))[0] and not im3.get(s_lab1, (False, False))[0], im3.get(s_lab3))

        # ---- 5. restart persistence ----
        code = close_app(tb)
        check("tidebar exits cleanly (WM_CLOSE)", code == 0, code)
        tb = None
        tb, g_hwnd = A.start_tidebar([])
        A.g_hwnd = g_hwnd
        ok, dims = A.wait_size(g_hwnd, WIN_W, WIN_H, timeout=4.0)
        time.sleep(0.8)
        cfg = A.read_cfg()
        check("restart without --reset keeps accent=5 + swatch 3 hex",
              ok and cfg.get("accent") == 5 and cfg.get("accent_hex") == hex3, cfg)
        items4, _l4 = palette_submenu()
        im4 = {lab: (chk, gry) for lab, chk, gry in items4}
        s_lab3b = next((lab for lab, _c, _g in items4 if PAL_RE.search(lab) and PAL_RE.search(lab).group(1) == "3"), "")
        check("swatch 3 is still checked after restart", im4.get(s_lab3b, (False, False))[0], im4.get(s_lab3b))
        if hex3:
            v3 = py_vivid(((hex3 >> 16) & 255, (hex3 >> 8) & 255, hex3 & 255))
            ok, smp, exp = A.badge_hue_matches(g_hwnd, v3, tol=32.0)
            check("swatch 3 badge colour persists across restart", ok, (smp, "expected hue", exp))

        # ---- 6. preset after swatch ----
        okp, _labs = A.pick_accent("青绿 Teal")
        check("click 青绿 Teal preset after a swatch", okp, _labs)
        time.sleep(0.4)
        cfg = A.read_cfg()
        check("preset writes accent=4, accent_hex=0x14B8A6",
              cfg.get("accent") == 4 and cfg.get("accent_hex") == 0x14B8A6, (cfg.get("accent"), hex(cfg.get("accent_hex", 0))))
        items5, _l5 = palette_submenu()
        im5 = {lab: (chk, gry) for lab, chk, gry in items5}
        teal_lab = next((lab for lab, _c, _g in items5 if "青绿 Teal" in lab), "")
        sw5 = parse_swatches(list(im5))
        check("Teal is checked and all wallpaper swatches are unchecked",
              im5.get(teal_lab, (False, False))[0] and all(not im5[s[2]][0] for s in sw5),
              (im5.get(teal_lab), [(s[2], im5[s[2]][0]) for s in sw5]))
        ok, smp, exp = A.badge_hue_matches(g_hwnd, (0x14, 0xB8, 0xA6), tol=30.0)
        check("badge hue follows Teal after swatch", ok, (smp, "expected hue", exp))

        # ---- 7. hot reload back to a palette swatch (accent=5) ----
        if hex2:
            A.write_cfg_patch(accent=5, accent_hex=hex2)
            v2 = py_vivid(((hex2 >> 16) & 255, (hex2 >> 8) & 255, hex2 & 255))
            ok, smp, exp = A.badge_hue_matches(g_hwnd, v2, tol=32.0, timeout=4.0)
            check("hot reload applies accent=5 swatch 2 from settings.json", ok, (smp, "expected hue", exp,
                  "cfg", (A.read_cfg().get("accent"), hex(A.read_cfg().get("accent_hex", 0)))))
            items6, _l6 = palette_submenu()
            im6 = {lab: (chk, gry) for lab, chk, gry in items6}
            s_lab2 = next((lab for lab, _c, _g in items6 if PAL_RE.search(lab) and PAL_RE.search(lab).group(1) == "2"), "")
            check("hot-reloaded swatch 2 is checked in the submenu", im6.get(s_lab2, (False, False))[0], im6.get(s_lab2))

        code = close_app(tb)
        check("final clean exit", code == 0, code)
        tb = None
    finally:
        A.stop_tb(tb if tb is not None else None)
        for p in dummies:
            try:
                if p.poll() is None:
                    p.kill()
            except Exception:
                pass
        time.sleep(0.3)
        for f in (CFG_FILE, PINS_FILE, HIDDEN_FILE):
            if f in backup:
                with open(f, "wb") as fh:
                    fh.write(backup[f])
            elif os.path.exists(f):
                os.remove(f)
        if os.path.isdir(ICONS_DIR):
            for fn in os.listdir(ICONS_DIR):
                os.remove(os.path.join(ICONS_DIR, fn))
            for fn, data in backup_icons.items():
                with open(os.path.join(ICONS_DIR, fn), "wb") as fh:
                    fh.write(data)
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for _, ok, _ in results if ok)
    print("SUMMARY %d/%d passed" % (passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
