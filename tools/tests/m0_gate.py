#!/usr/bin/env python3
"""M0 milestone black-box gate (PRD §6 M0 + §5.2):

1. Runs tools/verify-taskbar.py (window groups, elastic width, pass-through, live glass backdrop,
   click/wheel/middle behavior, idle CPU, --middle=close).
1b. Runs tools/verify-x01.py (X-01 app context menu: change/reset icon incl. PNG decode, hide app,
   end-task confirm, properties sheet, launch bounce, HSHELL_FLASH amber highlight).
1c. Runs tools/verify-a06.py (A-06 preview quick-arrange toolbar: cascade/side/grid/quadrant on
   five windows, drag-out follows and drops, Esc restores the pre-drag rectangle).
1d. Runs tools/verify-a05-overflow.py (A-05 overflow island: 16 groups fold into 14 visible slots
   plus the "»" island, popup activates folded windows, hosts the full app menu and collapses
   when the last folded app is hidden).
1e. Runs tools/verify-x02.py (X-02 bar-content submenu: clock / 24h / app island / desktop button
   toggles persist, resize the bar and survive restart).
1f. Runs tools/verify-a04-badge.py (A-04 multi-window count badge: two-window group shows the
   indigo badge, closing one window removes it, a new second instance restores it).
1g. Runs tools/verify-motion.py (F-04 motion feel: 动效手感 / 速度 submenus persist Springy/Calm
   and fast/normal/slow, survive restart, hot-reload, CLI overrides, and --no-anim stays interactive).
1h. Runs tools/verify-accent.py (F-04 accent sources: palette presets, follow-Windows DWM colour,
   wallpaper-derived accent, full-screen eyedropper pick, custom hex dialog with validation/cancel,
   settings.json hot-reload, restart persistence, and CLI overrides that leave the file untouched).
1i. Runs tools/verify-palette.py (F-04 wallpaper palette: five 壁纸主色 swatches ordered by
   population and matching an independent Python port, pick persists accent=5 + raw hex, badge hue
   follows vivid(swatch), restart + preset + hot-reload switching).
1j. Runs tools/verify-strength.py (A-01 glass strength presets: dock 玻璃强度 submenu with five
   levels, radio check sync, visible tint opacity change, persistence, hot reload, CLI override).
1k. Runs tools/verify-sysinfo.py (E-01 system-info capsule: default 623.3 DIP bar with live CPU /
   memory / net / disk text, five-toggle Bar submenu, toggle shrink/persist/restart, --no-sys CLI).
2. Runs tools/check-license.py.
3. PE import-directory check on dist/tidebar.exe: zero VCRUNTIME140*/MSVCP140*/MSVCR* DLL imports.
4. Per-user single-instance mutex: second instance exits non-zero quickly, first stays alive;
   first exits 0 cleanly on WM_CLOSE.
5. 200 full glass-island close/reopen cycles (WM_APP+0x51) after warmup: net GDI & USER object
   growth measured via GetGuiResources must be zero.
6. Three presets (LiquidGlass / CalmGlass / Blood) x (rest / hover) = 6 real screenshots under
   docs/verify/m0/, each asserting clock text non-background pixel count > 80, hover region pixel
   difference vs rest > threshold, plus runtime clock-click preset cycling color verification.

Writes machine-readable summary to docs/verify/m0/m0-gate-results.json and records M0 gate runs
in docs/verify/gate-runs.json.
"""

import ctypes
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes

sys.path.insert(0, str(os.path.dirname(os.path.abspath(__file__))))
from _gate_util import ROOT, record_run  # noqa: E402

ROOT_STR = str(ROOT)
VERIFY_DIR = ROOT / "docs" / "verify" / "m0"
VERIFY_DIR.mkdir(parents=True, exist_ok=True)

# Load verify-taskbar.py helpers (main() is guarded by __name__ == "__main__").
spec = importlib.util.spec_from_file_location("verify_taskbar_mod", ROOT / "tools" / "verify-taskbar.py")
V = importlib.util.module_from_spec(spec)
spec.loader.exec_module(V)

u32, k32, g32 = V.u32, V.k32, V.g32
u32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
u32.SendMessageW.restype = ctypes.c_ssize_t
u32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
u32.SetCursorPos.restype = wintypes.BOOL
u32.GetGuiResources.argtypes = [wintypes.HANDLE, wintypes.DWORD]
u32.GetGuiResources.restype = wintypes.DWORD
k32.GetProcessHandleCount.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
k32.GetProcessHandleCount.restype = wintypes.BOOL

WM_MOUSEMOVE = 0x0200
WM_APP = 0x8000
ISLAND_CYCLE_MSG = WM_APP + 0x51


def pe_imported_dlls(exe_path: str):
    data = open(exe_path, "rb").read()
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    assert data[pe_off:pe_off + 4] == b"PE\0\0", "bad PE signature"
    num_sections = struct.unpack_from("<H", data, pe_off + 6)[0]
    opt_size = struct.unpack_from("<H", data, pe_off + 20)[0]
    opt_off = pe_off + 24
    magic = struct.unpack_from("<H", data, opt_off)[0]
    assert magic == 0x20B, f"expected PE32+ image, got magic {magic:#x}"
    # Import table data directory entry is index 1 at offset 112 in PE32+ optional header.
    imp_rva, imp_size = struct.unpack_from("<II", data, opt_off + 112 + 8)
    sec_off = opt_off + opt_size
    secs = []
    for i in range(num_sections):
        so = sec_off + i * 40
        va, vsz, raw_sz, raw_ptr = struct.unpack_from("<IIII", data, so + 8)[0:4]
        # fields: VirtualSize (8), VirtualAddress (12), SizeOfRawData (16), PointerToRawData (20)
        vsz, va, raw_sz, raw_ptr = struct.unpack_from("<IIII", data, so + 8)
        secs.append((va, max(vsz, raw_sz), raw_ptr))

    def rva_to_off(rva):
        for va, sz, rp in secs:
            if va <= rva < va + sz:
                return rp + (rva - va)
        raise ValueError(f"RVA {rva:#x} not mapped in sections")

    out = []
    if imp_rva == 0:
        return out
    io = rva_to_off(imp_rva)
    for idx in range(512):
        oft, _tds, _fwd, name_rva, ft = struct.unpack_from("<IIIII", data, io + idx * 20)
        if oft == 0 and name_rva == 0 and ft == 0:
            break
        no = rva_to_off(name_rva)
        end = data.index(b"\x00", no)
        out.append(data[no:end].decode("ascii", errors="replace"))
    return sorted(set(out))


def res_counts(pid: int):
    h = k32.OpenProcess(0x0400, False, pid)
    assert h, "OpenProcess failed for resource probe"
    try:
        gdi = int(u32.GetGuiResources(h, 0))
        usr = int(u32.GetGuiResources(h, 1))
        hc = wintypes.DWORD(0)
        k32.GetProcessHandleCount(h, ctypes.byref(hc))
        return gdi, usr, int(hc.value)
    finally:
        k32.CloseHandle(h)


def nonbg_clock_pixels(png_path: str, clock_x_dip: float, scale: float, pad_px: int = 24):
    from PIL import Image

    im = Image.open(png_path).convert("RGB")
    # pad_px is already physical screen pixels (grab margin); DIP offsets convert via scale only.
    x0 = pad_px + int(round((clock_x_dip + 13.0) * scale))
    x1 = pad_px + int(round((clock_x_dip + 102.0 - 13.0) * scale))
    y0 = pad_px + int(round((18.0 + 14.0) * scale))
    y1 = pad_px + int(round((18.0 + 68.0 - 14.0) * scale))
    crop = im.crop((x0, y0, x1, y1))
    raw = crop.tobytes()
    n = len(raw) // 3
    # Dark presets draw near-white (247,250,255) glyphs on dark frosted glass over saturated red/blue props;
    # background props can never produce neutral bright pixels with all channels >= 180.
    cnt = sum(
        1
        for i in range(n)
        if raw[i * 3] >= 180 and raw[i * 3 + 1] >= 180 and raw[i * 3 + 2] >= 180
        and (max(raw[i * 3], raw[i * 3 + 1], raw[i * 3 + 2]) - min(raw[i * 3], raw[i * 3 + 1], raw[i * 3 + 2])) <= 36
    )
    return cnt


def band_mean_rgb(png_path: str, app_w_dip: float, scale: float, pad_px: int = 24):
    from PIL import Image

    im = Image.open(png_path).convert("RGB")
    lx0 = int(round((pad_px + 24.0 + 50.0) * scale))
    lx1 = int(round((pad_px + 24.0 + app_w_dip - 50.0) * scale))
    ly0 = int(round((pad_px + 26.0) * scale))
    ly1 = int(round((pad_px + 32.0) * scale))
    raw = im.crop((lx0, max(ly0, 0), max(lx1, lx0 + 1), max(ly1, ly0 + 1))).tobytes()
    cnt = max(1, len(raw) // 3)
    return tuple(sum(raw[i] for i in range(ch, len(raw), 3)) / cnt for ch in range(3))


def rgb_dist(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])


def post_mouse_move(hwnd, dip_x, dip_y):
    s = V.scale_of(hwnd)
    cx, cy = int(round(dip_x * s)), int(round(dip_y * s))
    lp = ((cy & 0xFFFF) << 16) | (cx & 0xFFFF)
    u32.PostMessageW(hwnd, WM_MOUSEMOVE, 0, lp)


def main() -> int:
    from PIL import Image, ImageChops, ImageGrab

    exe = os.path.join(ROOT_STR, "dist", "tidebar.exe")
    results = []
    summary = {"checks": {}, "imports": [], "island_leak": {}, "presets": {}}

    def record(name, ok, detail):
        results.append((name, bool(ok), str(detail)))
        summary["checks"][name] = {"pass": bool(ok), "detail": str(detail)}

    # 0. Make sure no stale Tidebar process holds the single-instance mutex or locks files.
    subprocess.run(["taskkill", "/IM", "tidebar.exe", "/F"], capture_output=True)
    time.sleep(0.3)

    # 1. verify-taskbar.py
    vt_rc, vt_log = 1, ""
    try:
        p = subprocess.run([sys.executable, os.path.join(ROOT_STR, "tools", "verify-taskbar.py")],
                           cwd=ROOT_STR, capture_output=True, text=True, timeout=240)
        vt_rc = p.returncode
        vt_log = (p.stdout or "") + (p.stderr or "")
    except Exception as exc:
        vt_log = repr(exc)
    (VERIFY_DIR / "verify-taskbar.log").write_text(vt_log, encoding="utf-8")
    record_run("tools/verify-taskbar.py", vt_rc, "M0", "docs/verify/m0/verify-taskbar.log")
    record("verify_taskbar_regression", vt_rc == 0, f"exit={vt_rc}")
    for src_name, dst_name in [("verify-backdrop-red.png", "backdrop-red.png"), ("verify-backdrop-blue.png", "backdrop-blue.png")]:
        sp = ROOT / "design" / src_name
        if sp.is_file():
            shutil.copyfile(sp, VERIFY_DIR / dst_name)

    # 1b. verify-x01.py
    x01_rc, x01_log = 1, ""
    try:
        p = subprocess.run([sys.executable, os.path.join(ROOT_STR, "tools", "verify-x01.py")],
                           cwd=ROOT_STR, capture_output=True, text=True, timeout=300)
        x01_rc = p.returncode
        x01_log = (p.stdout or "") + (p.stderr or "")
    except Exception as exc:
        x01_log = repr(exc)
    (VERIFY_DIR / "verify-x01.log").write_text(x01_log, encoding="utf-8")
    record_run("tools/verify-x01.py", x01_rc, "M0", "docs/verify/m0/verify-x01.log")
    record("verify_x01_regression", x01_rc == 0, f"exit={x01_rc}")

    # 1c. verify-a06.py
    a06_rc, a06_log = 1, ""
    try:
        p = subprocess.run([sys.executable, os.path.join(ROOT_STR, "tools", "verify-a06.py")],
                           cwd=ROOT_STR, capture_output=True, text=True, timeout=300)
        a06_rc = p.returncode
        a06_log = (p.stdout or "") + (p.stderr or "")
    except Exception as exc:
        a06_log = repr(exc)
    (VERIFY_DIR / "verify-a06.log").write_text(a06_log, encoding="utf-8")
    record_run("tools/verify-a06.py", a06_rc, "M0", "docs/verify/m0/verify-a06.log")
    record("verify_a06_regression", a06_rc == 0, f"exit={a06_rc}")

    # 1d. verify-a05-overflow.py
    a05_rc, a05_log = 1, ""
    try:
        p = subprocess.run([sys.executable, os.path.join(ROOT_STR, "tools", "verify-a05-overflow.py")],
                           cwd=ROOT_STR, capture_output=True, text=True, timeout=300)
        a05_rc = p.returncode
        a05_log = (p.stdout or "") + (p.stderr or "")
    except Exception as exc:
        a05_log = repr(exc)
    (VERIFY_DIR / "verify-a05-overflow.log").write_text(a05_log, encoding="utf-8")
    record_run("tools/verify-a05-overflow.py", a05_rc, "M0", "docs/verify/m0/verify-a05-overflow.log")
    record("verify_a05_overflow_regression", a05_rc == 0, f"exit={a05_rc}")

    # 1e. verify-x02.py
    x02_rc, x02_log = 1, ""
    try:
        p = subprocess.run([sys.executable, os.path.join(ROOT_STR, "tools", "verify-x02.py")],
                           cwd=ROOT_STR, capture_output=True, text=True, timeout=300)
        x02_rc = p.returncode
        x02_log = (p.stdout or "") + (p.stderr or "")
    except Exception as exc:
        x02_log = repr(exc)
    (VERIFY_DIR / "verify-x02.log").write_text(x02_log, encoding="utf-8")
    record_run("tools/verify-x02.py", x02_rc, "M0", "docs/verify/m0/verify-x02.log")
    record("verify_x02_regression", x02_rc == 0, f"exit={x02_rc}")

    # 1f. verify-a04-badge.py
    a04_rc, a04_log = 1, ""
    try:
        p = subprocess.run([sys.executable, os.path.join(ROOT_STR, "tools", "verify-a04-badge.py")],
                           cwd=ROOT_STR, capture_output=True, text=True, timeout=300)
        a04_rc = p.returncode
        a04_log = (p.stdout or "") + (p.stderr or "")
    except Exception as exc:
        a04_log = repr(exc)
    (VERIFY_DIR / "verify-a04-badge.log").write_text(a04_log, encoding="utf-8")
    record_run("tools/verify-a04-badge.py", a04_rc, "M0", "docs/verify/m0/verify-a04-badge.log")
    record("verify_a04_badge_regression", a04_rc == 0, f"exit={a04_rc}")

    # 1g. verify-motion.py
    mot_rc, mot_log = 1, ""
    try:
        p = subprocess.run([sys.executable, os.path.join(ROOT_STR, "tools", "verify-motion.py")],
                           cwd=ROOT_STR, capture_output=True, text=True, timeout=300)
        mot_rc = p.returncode
        mot_log = (p.stdout or "") + (p.stderr or "")
    except Exception as exc:
        mot_log = repr(exc)
    (VERIFY_DIR / "verify-motion.log").write_text(mot_log, encoding="utf-8")
    record_run("tools/verify-motion.py", mot_rc, "M0", "docs/verify/m0/verify-motion.log")
    record("verify_motion_regression", mot_rc == 0, f"exit={mot_rc}")

    # 1h. verify-accent.py
    acc_rc, acc_log = 1, ""
    try:
        p = subprocess.run([sys.executable, os.path.join(ROOT_STR, "tools", "verify-accent.py")],
                           cwd=ROOT_STR, capture_output=True, text=True, timeout=300)
        acc_rc = p.returncode
        acc_log = (p.stdout or "") + (p.stderr or "")
    except Exception as exc:
        acc_log = repr(exc)
    (VERIFY_DIR / "verify-accent.log").write_text(acc_log, encoding="utf-8")
    record_run("tools/verify-accent.py", acc_rc, "M0", "docs/verify/m0/verify-accent.log")
    record("verify_accent_regression", acc_rc == 0, f"exit={acc_rc}")

    # 1i. verify-palette.py
    pal_rc, pal_log = 1, ""
    try:
        p = subprocess.run([sys.executable, os.path.join(ROOT_STR, "tools", "verify-palette.py")],
                           cwd=ROOT_STR, capture_output=True, text=True, timeout=300)
        pal_rc = p.returncode
        pal_log = (p.stdout or "") + (p.stderr or "")
    except Exception as exc:
        pal_log = repr(exc)
    (VERIFY_DIR / "verify-palette.log").write_text(pal_log, encoding="utf-8")
    record_run("tools/verify-palette.py", pal_rc, "M0", "docs/verify/m0/verify-palette.log")
    record("verify_palette_regression", pal_rc == 0, f"exit={pal_rc}")

    # 1j. verify-strength.py
    str_rc, str_log = 1, ""
    try:
        p = subprocess.run([sys.executable, os.path.join(ROOT_STR, "tools", "verify-strength.py")],
                           cwd=ROOT_STR, capture_output=True, text=True, timeout=300)
        str_rc = p.returncode
        str_log = (p.stdout or "") + (p.stderr or "")
    except Exception as exc:
        str_log = repr(exc)
    (VERIFY_DIR / "verify-strength.log").write_text(str_log, encoding="utf-8")
    record_run("tools/verify-strength.py", str_rc, "M0", "docs/verify/m0/verify-strength.log")
    record("verify_strength_regression", str_rc == 0, f"exit={str_rc}")

    # 1k. verify-sysinfo.py
    sinfo_rc, sinfo_log = 1, ""
    try:
        p = subprocess.run([sys.executable, os.path.join(ROOT_STR, "tools", "verify-sysinfo.py")],
                           cwd=ROOT_STR, capture_output=True, text=True, timeout=300)
        sinfo_rc = p.returncode
        sinfo_log = (p.stdout or "") + (p.stderr or "")
    except Exception as exc:
        sinfo_log = repr(exc)
    (VERIFY_DIR / "verify-sysinfo.log").write_text(sinfo_log, encoding="utf-8")
    record_run("tools/verify-sysinfo.py", sinfo_rc, "M0", "docs/verify/m0/verify-sysinfo.log")
    record("verify_sysinfo_regression", sinfo_rc == 0, f"exit={sinfo_rc}")

    # 2. License check
    try:
        lp = subprocess.run([sys.executable, os.path.join(ROOT_STR, "tools", "check-license.py")],
                            cwd=ROOT_STR, capture_output=True, text=True, timeout=60)
        lrc = lp.returncode
        lout = (lp.stdout or "") + (lp.stderr or "")
    except Exception as exc:
        lrc, lout = 1, repr(exc)
    (VERIFY_DIR / "license-check.log").write_text(lout, encoding="utf-8")
    record("license_gate", lrc == 0, f"exit={lrc}")

    # 3. PE imports check
    try:
        dlls = pe_imported_dlls(exe)
        summary["imports"] = dlls
        bad = [d for d in dlls if d.lower().startswith(("vcruntime140", "msvcp", "msvcr"))]
        record("pe_imports_no_vc_runtime_dlls", not bad, f"bad={bad}, dlls={dlls}")
    except Exception as exc:
        record("pe_imports_no_vc_runtime_dlls", False, repr(exc))

    # 4. Single-instance mutex + clean close
    p1 = None
    try:
        subprocess.run(["taskkill", "/IM", "tidebar.exe", "/F"], capture_output=True)
        time.sleep(0.2)
        p1 = subprocess.Popen([exe], cwd=ROOT_STR)
        hwnd1 = 0
        for _ in range(400):
            if p1.poll() is not None:
                break
            hwnd1 = u32.FindWindowW("TidebarGlassWnd", "Tidebar")
            if hwnd1 and u32.IsWindow(hwnd1):
                break
            time.sleep(0.05)
        assert hwnd1 and u32.IsWindow(hwnd1), "first instance window missing"
        owner_pid = wintypes.DWORD(0)
        u32.GetWindowThreadProcessId(hwnd1, ctypes.byref(owner_pid))
        p2 = subprocess.Popen([exe], cwd=ROOT_STR)
        rc2 = p2.wait(timeout=8.0)
        still_first = bool(u32.IsWindow(hwnd1)) and int(owner_pid.value) == p1.pid
        u32.PostMessageW(hwnd1, V.WM_CLOSE, 0, 0)
        rc1 = p1.wait(timeout=6.0)
        time.sleep(0.2)
        gone = not u32.IsWindow(hwnd1)
        record("single_instance_and_clean_close", rc2 != 0 and still_first and rc1 == 0 and gone,
               f"second_exit={rc2}, first_kept_window={still_first}, first_close_exit={rc1}, window_destroyed={gone}")
    except Exception as exc:
        record("single_instance_and_clean_close", False, repr(exc))
    finally:
        if p1 and p1.poll() is None:
            p1.kill()

    # Build dummy window exes for realistic icons & multi-slot layout.
    cc, _ = V.find_clang()
    tmp = tempfile.mkdtemp(prefix="tidebar-m0gate-")
    dummy_a = os.path.join(tmp, "tb_gate_a.exe")
    dummy_b = os.path.join(tmp, "tb_gate_b.exe")
    dummies = []
    bgs = []
    tb = None
    try:
        if cc:
            for out in (dummy_a, dummy_b):
                subprocess.run([cc, "-O2", "-mwindows", str(ROOT / "tools" / "dummy_window.cpp"), "-o", out],
                               check=True, capture_output=True)
            dummies.append(subprocess.Popen([dummy_a, "M0GateAlpha", "13", "300", "220"]))
            time.sleep(0.5)
            dummies.append(subprocess.Popen([dummy_b, "M0GateBeta", "44", "900", "230"]))
            time.sleep(1.2)

        # 5. 200 island open/close cycles GDI/USER/HANDLE leak check.
        tb, hwnd = V.start_tidebar(ROOT_STR, ["--preset=0"])
        for _ in range(15):
            u32.SendMessageW(hwnd, ISLAND_CYCLE_MSG, 0, 0)
            V.pump_msgs()
        time.sleep(1.5)
        g0, u0, h0 = res_counts(tb.pid)
        for i in range(200):
            u32.SendMessageW(hwnd, ISLAND_CYCLE_MSG, 0, 0)
            if (i + 1) % 20 == 0:
                V.pump_msgs()
                time.sleep(0.02)
        time.sleep(2.0)
        g1, u1, h1 = res_counts(tb.pid)
        dg, du, dh = g1 - g0, u1 - u0, h1 - h0
        summary["island_leak"] = {
            "before_gdi_user_handle": [g0, u0, h0],
            "after_gdi_user_handle": [g1, u1, h1],
            "delta": [dg, du, dh],
        }
        record("island_200_cycles_zero_gdi_user_leak", dg == 0 and du == 0,
               f"GDI delta={dg}, USER delta={du}, HANDLE delta={dh} (baseline {g0}/{u0}/{h0} -> {g1}/{u1}/{h1})")
        V.close_tidebar(tb, hwnd)
        tb = None
        time.sleep(0.3)

        # 6. Three presets x (rest / hover) screenshots + clock pixel check + preset switching.
        presets = [("liquid", 0), ("calm", 1), ("blood", 2)]
        rest_band = {}
        for name, pid in presets:
            tb, hwnd = V.start_tidebar(ROOT_STR, [f"--preset={pid}"])
            L, T, R, B = V.bar_rect(hwnd)
            s = V.scale_of(hwnd)
            # Colorful blurred sibling backdrop behind glass (toolwindows excluded from dock groups).
            pad_l = L - 60
            pad_w = (R - L) // 2 + 60
            b1, br1 = V.make_solid_bg("TidebarM0BgA", (232, 52, 68), pad_l, T - 40, pad_w, (B - T) + 80)
            b2, br2 = V.make_solid_bg("TidebarM0BgB", (34, 108, 236), pad_l + pad_w, T - 40, pad_w, (B - T) + 80)
            bgs.extend([(b1, br1), (b2, br2)])
            u32.SetCursorPos(40, 40)
            time.sleep(0.9)

            pad_px = 24
            rest_path = VERIFY_DIR / f"{name}-rest.png"
            im_r = ImageGrab.grab(bbox=(L - pad_px, T - pad_px, R + pad_px, B + pad_px), all_screens=True).convert("RGB")
            im_r.save(rest_path)

            n_total = V.group_n_from_width(R - L, s)
            app_w, clock_x, _ = V.layout_for(n_total)
            clock_nonbg = nonbg_clock_pixels(str(rest_path), clock_x, s, pad_px)
            band_rgb = band_mean_rgb(str(rest_path), app_w, s, pad_px)
            rest_band[name] = band_rgb

            # Hover over a real dummy slot near the right of the app capsule.
            hover_slot = max(0, n_total - 2)
            hx_dip = 24.0 + 20.0 + 33.0 + hover_slot * 66.0
            L, T, R, B = V.bar_rect(hwnd)
            sx = L + int(round(hx_dip * s))
            sy = T + int(round(52.0 * s))
            u32.SetCursorPos(sx, sy)
            post_mouse_move(hwnd, hx_dip, 52.0)
            time.sleep(0.5)
            post_mouse_move(hwnd, hx_dip + 4.0, 52.0)
            time.sleep(0.4)

            hover_path = VERIFY_DIR / f"{name}-hover.png"
            im_h = ImageGrab.grab(bbox=(L - pad_px, T - pad_px, R + pad_px, B + pad_px), all_screens=True).convert("RGB")
            im_h.save(hover_path)

            # Hover pixel delta inside app capsule body.
            hx0 = int(round((pad_px + 24.0) * s))
            hx1 = int(round((pad_px + 24.0 + app_w) * s))
            hy0 = int(round((pad_px + 18.0) * s))
            hy1 = int(round((pad_px + 18.0 + 68.0) * s))
            diff = ImageChops.difference(im_r.crop((hx0, hy0, hx1, hy1)), im_h.crop((hx0, hy0, hx1, hy1)))
            hist = diff.histogram()
            mean_abs = sum(val * cnt for band in range(3) for val, cnt in enumerate(hist[band * 256:(band + 1) * 256])) / max(1, sum(hist))

            # Also verify runtime clock left-click switches preset palette from default (only on liquid run).
            clicked_shift = None
            if name == "liquid":
                # Reset cursor away and click clock center twice -> presets 1 and 2, then back to 0.
                u32.SetCursorPos(40, 40)
                time.sleep(0.3)
                V.click_dock(hwnd, clock_x + 51.0, 52.0)
                time.sleep(0.7)
                L2, T2, R2, B2 = V.bar_rect(hwnd)
                p1_path = VERIFY_DIR / "liquid-after-clock-click-1.png"
                ImageGrab.grab(bbox=(L2 - pad_px, T2 - pad_px, R2 + pad_px, B2 + pad_px), all_screens=True).convert("RGB").save(p1_path)
                c1 = band_mean_rgb(str(p1_path), app_w, s, pad_px)
                V.click_dock(hwnd, clock_x + 51.0, 52.0)
                time.sleep(0.7)
                L3, T3, R3, B3 = V.bar_rect(hwnd)
                p2_path = VERIFY_DIR / "liquid-after-clock-click-2.png"
                ImageGrab.grab(bbox=(L3 - pad_px, T3 - pad_px, R3 + pad_px, B3 + pad_px), all_screens=True).convert("RGB").save(p2_path)
                c2 = band_mean_rgb(str(p2_path), app_w, s, pad_px)
                V.click_dock(hwnd, clock_x + 51.0, 52.0)
                time.sleep(0.7)
                L4, T4, R4, B4 = V.bar_rect(hwnd)
                p0_path = VERIFY_DIR / "liquid-after-clock-click-3.png"
                ImageGrab.grab(bbox=(L4 - pad_px, T4 - pad_px, R4 + pad_px, B4 + pad_px), all_screens=True).convert("RGB").save(p0_path)
                c0 = band_mean_rgb(str(p0_path), app_w, s, pad_px)
                clicked_shift = {
                    "rest_rgb": [round(x, 1) for x in band_rgb],
                    "after_1_click_rgb": [round(x, 1) for x in c1],
                    "after_2_clicks_rgb": [round(x, 1) for x in c2],
                    "after_3_clicks_rgb": [round(x, 1) for x in c0],
                    "d1": round(rgb_dist(band_rgb, c1), 1),
                    "d2": round(rgb_dist(band_rgb, c2), 1),
                    "d_back": round(rgb_dist(band_rgb, c0), 1),
                }
                summary["presets"]["clock_click_switch"] = clicked_shift
                record("clock_click_cycles_presets_runtime",
                       clicked_shift["d1"] > 3.0 and clicked_shift["d2"] > 3.0 and clicked_shift["d_back"] < clicked_shift["d1"],
                       clicked_shift)

            summary["presets"][name] = {
                "clock_nonbg_px": clock_nonbg,
                "hover_mean_abs_diff": round(mean_abs, 3),
                "band_rgb": [round(x, 1) for x in band_rgb],
            }
            ok_visual = clock_nonbg > 80 and mean_abs > 0.4
            record(f"preset_{name}_rest_and_hover_pixels", ok_visual,
                   f"clock_nonbg={clock_nonbg} (>80), hover_mean_abs_diff={mean_abs:.2f} (>0.4), band_rgb={[round(x,1) for x in band_rgb]}")

            # Clean up background props before next preset run to keep color baseline identical.
            for hw, br in bgs:
                V.destroy_solid_bg(hw, br)
            bgs.clear()

            u32.SetCursorPos(40, 40)
            V.close_tidebar(tb, hwnd)
            tb = None
            time.sleep(0.3)
    except Exception as exc:
        record("m0_gate_exception", False, repr(exc))
    finally:
        if tb and tb.poll() is None:
            try:
                V.close_tidebar(tb, u32.FindWindowW("TidebarGlassWnd", "Tidebar"))
            except Exception:
                tb.kill()
        for hw, br in bgs:
            V.destroy_solid_bg(hw, br)
        for p in dummies:
            if p.poll() is None:
                try:
                    p.terminate()
                    p.wait(timeout=2)
                except Exception:
                    p.kill()
        shutil.rmtree(tmp, ignore_errors=True)

    failed = 0
    lines = []
    for name, ok, detail in results:
        lines.append(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        if not ok:
            failed += 1
    lines.append(f"M0 gate summary: {len(results) - failed}/{len(results)} checks passed")
    text = "\n".join(lines) + "\n"
    (VERIFY_DIR / "m0-gate.log").write_text(text, encoding="utf-8")
    (VERIFY_DIR / "m0-gate-results.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rc = 1 if failed else 0
    record_run("tools/tests/m0_gate.py", rc, "M0", "docs/verify/m0/m0-gate.log")
    print(text)
    return rc


if __name__ == "__main__":
    sys.exit(main())
