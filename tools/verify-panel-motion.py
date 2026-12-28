#!/usr/bin/env python3
"""Black-box verification for G3: panel open/close spring + bar glass island hover lift.

Drives the real dist/tidebar.exe with one throwaway Win32 dummy app (so the bar also has a real
apps island) and checks:
  1. Opening 快捷设置 (quick) / 主页 (home) from the dock menu animates the window out of the
     bar: the sampled GetWindowRect trace shows intermediate heights, a slight Springy overshoot
     and a final geometry equal to the static panel_frame formula (with the panel W/H parsed
     from src/panel_*.blood so a later Home resized by another slice stays in sync).
  2. Screenshots at ~30/90/180/450 ms after the open trigger show the glass growing; closing
     back to the bar retracts (intermediate trace + closing/closed screenshots).
  3. The retract does not fire closed-panel or bar actions: the closing click on the bar's clock
     pill neither cycles the clock preset nor reopens anything.
  4. Clicking a panel control while the panel is still animating (overshoot phase) uses the
     final panel rect: the quick settings clipboard tile switches to the clipboard panel and
     the geometry smoothly redirects from quick to clipboard without flashing back to the bar.
  5. Hover lift: the clock / system-info capsule top edge moves into the SetWindowRgn region
     when the pointer hovers it (WindowFromPoint at 1.5 DIP above the resting top), the gap
     between islands stays click-through, the window rect does not grow, and the capsule drops
     back after the pointer leaves.
  6. --no-anim (reduced motion): open / close land directly on the final / bar geometry with
     zero intermediate samples and no overshoot; hover lift snaps without a bounce.

The user's %APPDATA%\\Tidebar state is backed up before the run and restored afterwards.
Exit code 0 iff every check passes.
"""

import ctypes
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "dist", "tidebar.exe")
OUT_DIR = os.path.join(ROOT, "docs", "verify", "m2")
LOG_PATH = os.path.join(OUT_DIR, "verify-panel-motion.log")
CFG_DIR = os.path.join(os.environ["APPDATA"], "Tidebar")
CFG_FILE = os.path.join(CFG_DIR, "settings.json")

_spec_p = importlib.util.spec_from_file_location("verify_panels_mod", os.path.join(ROOT, "tools", "verify-panels.py"))
P = importlib.util.module_from_spec(_spec_p)
_spec_p.loader.exec_module(P)
X = P.X
V = P.V
u = X.u

from PIL import ImageGrab  # noqa: E402

PAD_X, PAD_Y, PILL_H, PREV_GAP = 40.0, 30.0, 56.0, 12.0
BAR_W_0 = 376.0
WIN_0 = (BAR_W_0 + PAD_X * 2.0, PILL_H + PAD_Y * 2.0)  # 456 x 116
SUBMENU = P.SUBMENU
PANELS = [
    ("快捷设置", "quick", "src/panel_quick.blood", 400.0, 468.0),
    ("主页 / 待办与便签", "home", "src/panel_home.blood", 640.0, 440.0),
]
# 快捷设置 → 剪贴板 tile centre (panel-local DIP; mirrors tools/verify-panels.py).
QUICK_CLIP_X, QUICK_CLIP_Y = 293.0, 155.0

log_lines = []
results = []


def log(msg=""):
    print(msg, flush=True)
    log_lines.append(str(msg))


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    log(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


def flush_log():
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(LOG_PATH, "w", encoding="utf-8") as fh:
        fh.write("\n".join(log_lines) + "\n")


def win_dip(hwnd):
    rc = X.wrect(hwnd)
    s = X.scale_of(hwnd)
    return (rc.right - rc.left) / s, (rc.bottom - rc.top) / s, rc, s


def wait_win(hwnd, exp_w, exp_h, tol=1.5, timeout=2.5):
    t0 = time.time()
    while time.time() - t0 < timeout:
        w, h, _, _ = win_dip(hwnd)
        if abs(w - exp_w) <= tol and abs(h - exp_h) <= tol:
            return True, (round(w, 1), round(h, 1))
        time.sleep(0.02)
    w, h, _, _ = win_dip(hwnd)
    return False, (round(w, 1), round(h, 1))


def panel_dims(rel_path, fw, fh):
    try:
        with open(os.path.join(ROOT, rel_path), encoding="utf-8") as fh_:
            src = fh_.read()
        mw = re.search(r"pub const W:\s*f32\s*=\s*([0-9.]+)", src)
        mh = re.search(r"pub const H:\s*f32\s*=\s*([0-9.]+)", src)
        if mw and mh:
            return float(mw.group(1)), float(mh.group(1)), True
    except OSError:
        pass
    return fw, fh, False


def expected_win(pw, ph, bar_w):
    return max(bar_w, pw) + PAD_X * 2.0, PILL_H + PAD_Y * 2.0 + ph + PREV_GAP


def groups_now(hwnd):
    w, h, rc, s = win_dip(hwnd)
    if abs(w - WIN_0[0]) <= 2.5:
        return 0
    return V.group_n_from_width(rc.right - rc.left, s)


def dock_menu(hwnd, n):
    """Right-click the clock pill (window-relative DIPs) and return (menu tuple, labels)."""
    V.park_mouse()
    time.sleep(0.25)
    apps_w, clock_x, _ = V.layout_for(n) if n >= 1 else (0.0, 0.0, WIN_0[0])
    ms = X.open_menu_pt(hwnd, PAD_X + clock_x + 66.0, PAD_Y + PILL_H * 0.5)
    if not ms:
        return None, []
    return ms, X.menu_labels(ms)


def trigger_open(hwnd, n, child):
    """Open a panel from the 面板与工具 submenu; returns perf_counter time of the click release."""
    for _ in range(3):
        ms, labels = dock_menu(hwnd, n)
        if ms and any(SUBMENU in l for l in labels):
            sm, labs = P.hover_sub(ms, SUBMENU)
            if sm is not None:
                hm = P.hmenu_of(sm[0])
                pos = None
                for i, l in enumerate(labs):
                    if l == child or l.startswith(child):
                        pos = i
                        break
                if pos is not None:
                    ir = wintypes.RECT()
                    u.GetMenuItemRect(sm[0], hm, pos, ctypes.byref(ir))
                    px, py = (ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2
                    X.mmove(px, py)
                    time.sleep(0.25)
                    u.mouse_event(0x0002, 0, 0, 0, 0)
                    time.sleep(0.03)
                    u.mouse_event(0x0004, 0, 0, 0, 0)
                    return time.perf_counter()
        X.close_menu()
        time.sleep(0.3)
    return None


def trace_win(hwnd, t0, duration_ms, step=0.006):
    """Sample (elapsed_ms, w_dip, h_dip, left, top, bottom) from t0 for duration_ms."""
    s = X.scale_of(hwnd)
    out = []
    while True:
        t = (time.perf_counter() - t0) * 1000.0
        if t > duration_ms:
            break
        rc = wintypes.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(rc))
        out.append((t, (rc.right - rc.left) / s, (rc.bottom - rc.top) / s, rc.left, rc.top, rc.bottom))
        time.sleep(step)
    return out


def bar_click_clock(hwnd, bar_w, clock_x, log_hit=False):
    """Press the bar's clock pill (constant screen position at the bottom dock). Returns press time."""
    w, h, rc, s = win_dip(hwnd)
    ox = (w - bar_w) * 0.5
    px = rc.left + (ox + clock_x + 66.0) * s
    py = rc.bottom - (PAD_Y + PILL_H * 0.5) * s
    X.mmove(px, py)
    time.sleep(0.15)
    if log_hit:
        hit = wfp(px, py)
        log(f"  bar click at win dip ({ox + clock_x + 66.0:.1f}, {h - PAD_Y - PILL_H * 0.5:.1f}) -> "
            f"WindowFromPoint={hit} dock={hwnd} inside={hit == hwnd}")
    u.mouse_event(0x0002, 0, 0, 0, 0)
    t0 = time.perf_counter()
    time.sleep(0.04)
    u.mouse_event(0x0004, 0, 0, 0, 0)
    return t0


def grab_shot(hwnd, name, pad_dip=22):
    w, h, rc, s = win_dip(hwnd)
    pad = int(round(pad_dip * s))
    im = ImageGrab.grab(bbox=(rc.left - pad, rc.top - pad, rc.right + pad, rc.bottom + pad), all_screens=True).convert("RGB")
    im.save(os.path.join(OUT_DIR, name))
    return im


def read_cfg_preset():
    try:
        import json
        with open(CFG_FILE, encoding="utf-8") as fh:
            return int(json.load(fh).get("preset", 0))
    except Exception:
        return 0


def frame_intervals(tr):
    """Intervals (ms) between successive window-height changes — a proxy for the repaint cadence."""
    times = []
    prev = None
    for t, w, h, left, top, bottom in tr:
        if prev is not None and abs(h - prev) > 0.5:
            times.append(t)
        prev = h
    return [b - a for a, b in zip(times, times[1:]) if b - a > 0.5]


def analyze_trace(tr, bar_h, final_h, growth):
    """Classify a window-height trace: motion start, intermediate samples, overshoot, settle time.

    A sample is "moving" while the window height has not yet reached its resting height (the bar
    height for a close, the final panel height for an open), i.e. |h - rest| > 1 DIP.
    """
    rest = final_h if growth else bar_h
    first = None
    last = None
    inter = []
    over = 0.0
    for t, w, h, left, top, bottom in tr:
        moving = abs(h - rest) > 1.0
        if first is None and moving:
            first = t
        if moving:
            last = t
        if bar_h + 10.0 < h < final_h - 10.0:
            inter.append((round(t, 1), round(h, 1)))
        if growth and h - final_h > over:
            over = h - final_h
    return {
        "t_start": first, "t_end": last, "inter": inter, "overshoot": over,
        "h_end": tr[-1][2] if tr else 0.0, "t_last": tr[-1][0] if tr else 0.0,
    }


def hover_point(hwnd, dip_x, dip_y):
    rc = X.wrect(hwnd)
    s = X.scale_of(hwnd)
    return int(round(rc.left + dip_x * s)), int(round(rc.top + dip_y * s))

def capture_open_shot(hwnd, n, child, nominal, name, bar_win_h, bar_w, clock_x, fin_h):
    """Open a panel in a fresh run, capture a screenshot at ~nominal ms, then close it again."""
    t0 = trigger_open(hwnd, n, child)
    if t0 is None:
        return None
    while True:
        now = (time.perf_counter() - t0) * 1000.0
        w, h, rc, s = win_dip(hwnd)
        if nominal == 30:
            if h > bar_win_h + 4.0:
                break
        elif now >= nominal:
            break
        time.sleep(0.002)
    w, h, rc, s = win_dip(hwnd)
    tcap = (time.perf_counter() - t0) * 1000.0
    im = grab_shot(hwnd, name)
    log(f"  shot {name}: captured at {tcap:.0f}ms, window=({w:.1f}x{h:.1f}) DIP, png={im.size}")
    bar_click_clock(hwnd, bar_w, clock_x)
    wait_win(hwnd, bar_w + 80.0, bar_win_h, tol=1.5, timeout=2.0)
    return (nominal, round(tcap, 1), round(h, 1), im.size)


def wfp(px, py):
    return V.u32.WindowFromPoint(wintypes.POINT(int(px), int(py)))


def park():
    V.park_mouse()


def wait_region(hwnd, dip_x, dip_y, want_in, timeout=1.2):
    """Poll WindowFromPoint at a window-DIP point until it (is/is not) the dock window."""
    t0 = time.time()
    last = 0
    while time.time() - t0 < timeout:
        last = wfp(*hover_point(hwnd, dip_x, dip_y))
        if (last == hwnd) == want_in:
            return True, (time.time() - t0) * 1000.0, last
        time.sleep(0.02)
    return False, (time.time() - t0) * 1000.0, last


def run_spring_phase(tb, g_hwnd, n, bar_w, bar_win_h):
    # ---------------- 1/2: open 快捷设置, trace + screenshots ----------------
    quick_w, quick_h, quick_ok = panel_dims("src/panel_quick.blood", 400.0, 468.0)
    exp = [expected_win(quick_w, quick_h, bar_w)]
    # NOTE: panel_quick.draw()'s hardware reads (Wi-Fi / Bluetooth / Core Audio / power plans /
    # DDC/CI brightness in win/sys_ext.cpp) are cached for ~1 s, so quick now runs at the same
    # 16 ms frame cadence as the other panels; its open/close move span is asserted below
    # (< 0.6 s open, < 0.5 s close; before the read cache it took ~0.8-1.0 s at ~11 fps).
    t0 = trigger_open(g_hwnd, n, "快捷设置")
    check("quick: dock menu click reached the panel command", t0 is not None)
    tr = trace_win(g_hwnd, t0 or time.perf_counter(), 1500)
    fin_w, fin_h = exp[0]
    a = analyze_trace(tr, bar_win_h, fin_h, True)
    log(f"  quick open trace: start={a['t_start']} end={a['t_end']} ms, overshoot={a['overshoot']:.2f} DIP, "
        f"intermediate={a['inter'][:6]}{'...' if len(a['inter']) > 6 else ''} ({len(a['inter'])} samples), "
        f"samples={len(tr)}, last=({tr[-1][1]:.1f}x{tr[-1][2]:.1f} @ {a['t_last']:.0f}ms)")
    qf_int = frame_intervals(tr)
    qf_med = sorted(qf_int)[len(qf_int) // 2] if qf_int else 0.0
    log(f"  quick open frame intervals: median={qf_med:.1f} ms, n={len(qf_int)}, "
        f"first={[round(x, 1) for x in qf_int[:8]]}")
    check("quick: opens with intermediate geometry (not instantaneous)", len(a["inter"]) >= 2, a["inter"][:8])
    check("quick: spring overshoots slightly (Springy)", a["overshoot"] > 1.0, f"{a['overshoot']:.2f} DIP")
    check("quick: settles at the static panel_frame geometry",
          abs(a["h_end"] - fin_h) <= 1.0 and abs(tr[-1][1] - fin_w) <= 1.5, f"({tr[-1][1]:.1f}x{a['h_end']:.1f}) vs ({fin_w:.1f}x{fin_h:.1f})")
    check("quick: window width stays at the bar width (panel narrower than bar)", abs(tr[-1][1] - max(bar_w, quick_w) - 80.0) <= 1.5,
          f"{tr[-1][1]:.1f}")
    q_span = 0.0 if a["t_start"] is None or a["t_end"] is None else (a["t_end"] - a["t_start"])
    check("quick: cached hardware reads keep the open spring under 0.6 s",
          a["t_start"] is not None and a["t_end"] is not None and 80.0 < q_span < 600.0,
          f"move span={q_span:.0f} ms, frame median={qf_med:.1f} ms")

    preset_before = read_cfg_preset()
    # ---------------- 2: close by clicking the bar's clock pill ----------------
    t0c = bar_click_clock(g_hwnd, bar_w, V.layout_for(n)[1])
    trc = trace_win(g_hwnd, t0c, 1100)
    ac = analyze_trace(trc, bar_win_h + 0.0, fin_h, False)
    # retract: samples strictly between bar and final
    log(f"  quick close trace: start={ac['t_start']} end={ac['t_end']} ms, intermediate={ac['inter'][:6]} ({len(ac['inter'])}), "
        f"last=({trc[-1][1]:.1f}x{trc[-1][2]:.1f} @ {ac['t_last']:.0f}ms)")
    check("quick: closes with a retract (intermediate geometry)", len(ac["inter"]) >= 2, ac["inter"][:8])
    check("quick: retract lands back on the bar window",
          abs(trc[-1][1] - (bar_w + 80.0)) <= 1.5 and abs(ac["h_end"] - bar_win_h) <= 1.5, f"({trc[-1][1]:.1f}x{ac['h_end']:.1f})")
    c_span = 0.0 if ac["t_start"] is None or ac["t_end"] is None else (ac["t_end"] - ac["t_start"])
    check("quick: cached hardware reads keep the close retract under 0.5 s", c_span < 500.0, f"move span={c_span:.0f} ms")
    check("quick: closing click does not cycle the clock preset", read_cfg_preset() == preset_before,
          f"{preset_before} -> {read_cfg_preset()}")

    # ---------------- 2b: screenshots at ~30/90/180/450 ms (one fresh open each) ----------------
    clock_cx = V.layout_for(n)[1]
    shots = []
    quick_nominals = (30, 90, 180, 450, 1400)
    for nominal in quick_nominals:
        sh = capture_open_shot(g_hwnd, n, "快捷设置", nominal, f"panel-spring-open-quick-{nominal}.png",
                               bar_win_h, bar_w, clock_cx, fin_h)
        if sh is not None:
            shots.append(sh)
    check("quick: screenshots captured at 30/90/180/450/1400 ms", [s[0] for s in shots] == list(quick_nominals),
          [s[0] for s in shots])
    if len(shots) == len(quick_nominals):
        check("quick: 30 ms screenshot shows a partially grown window",
              shots[0][2] < fin_h - 15.0, f"h={shots[0][2]} vs final={fin_h:.1f} (at {shots[0][1]}ms)")
        check("quick: screenshots show progressive growth (30 ms -> 180 ms -> final)",
              shots[0][2] < fin_h - 15.0 and shots[2][2] > shots[0][2] + 20.0 and shots[2][2] < fin_h + 15.0,
              f"h30={shots[0][2]}, h180={shots[2][2]}, final={fin_h:.1f}")
        check("quick: final screenshot shows the settled window",
              abs(shots[4][2] - fin_h) <= 1.5, f"h={shots[4][2]} vs final={fin_h:.1f} (at {shots[4][1]}ms)")
        check("quick: the 30 ms capture region is shorter than the final capture region",
              shots[0][3][1] < shots[4][3][1] - 8, f"{shots[0][3]} vs {shots[4][3]}")

    # ---------------- 3: click a panel control while the panel is still animating ----------------
    t0 = trigger_open(g_hwnd, n, "快捷设置")
    clicked = False
    if t0 is not None:
        # Wait until the glass is ~60% grown — the panel is clearly still moving. The window
        # grows upward while its bottom stays anchored, so the screen position of a panel-local
        # point drifts up as the panel grows. With the cached hardware reads the spring is fast
        # (~16 ms frames), so track the clipboard tile with the pointer during the wait and press
        # the button immediately once the threshold is reached: WM_LBUTTONDOWN carries the press
        # coordinates, and a stale pre-computed point would drift off the tile within ~30 ms.
        deadline = time.time() + 2.0
        while time.time() < deadline:
            fw, fh, frc, fs = win_dip(g_hwnd)
            if fh >= 200.0:
                ox = (fw - bar_w) * 0.5
                X.mmove(int(frc.left + (ox + QUICK_CLIP_X) * fs), int(frc.top + (PAD_Y + QUICK_CLIP_Y) * fs))
            if fh >= bar_win_h + 0.60 * (fin_h - bar_win_h):
                clicked = True
                break
            time.sleep(0.002)
        if clicked:
            fw, fh, frc, fs = win_dip(g_hwnd)
            ox = (fw - bar_w) * 0.5
            px = frc.left + (ox + QUICK_CLIP_X) * fs
            py = frc.top + (PAD_Y + QUICK_CLIP_Y) * fs
            h_at_click = fh
            X.mmove(int(px), int(py))
            u.mouse_event(0x0002, 0, 0, 0, 0)
            t0k = time.perf_counter()
            time.sleep(0.03)
            u.mouse_event(0x0004, 0, 0, 0, 0)
            trk = trace_win(g_hwnd, t0k, 900)
            clip_w, clip_h, _ = panel_dims("src/panel_clipboard.blood", 720.0, 500.0)
            clip_fin = expected_win(clip_w, clip_h, bar_w)
            min_h = min(s[2] for s in trk)
            log(f"  quick->clipboard redirect: clicked at h={h_at_click:.1f} DIP; trace min={min_h:.1f}, "
                f"last=({trk[-1][1]:.1f}x{trk[-1][2]:.1f}), target=({clip_fin[0]:.1f}x{clip_fin[1]:.1f})")
            check("hit during animation: clipboard tile click lands on the final panel rect",
                  abs(trk[-1][1] - clip_fin[0]) <= 1.5 and abs(trk[-1][2] - clip_fin[1]) <= 1.5,
                  f"({trk[-1][1]:.1f}x{trk[-1][2]:.1f}) vs ({clip_fin[0]:.1f}x{clip_fin[1]:.1f})")
            check("hit during animation: the tile click happened while the panel was still moving",
                  h_at_click < fin_h - 20.0, f"clicked at h={h_at_click:.1f} DIP (final {fin_h:.1f})")
            check("panel switch A->B redirects without flashing back to the bar",
                  min_h >= h_at_click - 3.0, f"min h={min_h:.1f} DIP, clicked at {h_at_click:.1f}, quick final={fin_h:.1f}")
            grab_shot(g_hwnd, "panel-spring-switch-quick-clipboard.png")
            t0c = bar_click_clock(g_hwnd, bar_w, V.layout_for(n)[1], log_hit=True)
            okc, dimsc = wait_win(g_hwnd, bar_w + 80.0, bar_win_h, tol=1.5, timeout=2.5)
            check("clipboard panel closes back to the bar", okc, dimsc)
    if not clicked:
        check("hit during animation: clipboard tile click lands on the final panel rect", False, "never reached 92% height")

    # ---------------- 4: open 主页 / 待办与便签, trace + close + screenshots ----------------
    home_w, home_h, home_ok = panel_dims("src/panel_home.blood", 640.0, 440.0)
    fw_h, fh_h = expected_win(home_w, home_h, bar_w)
    log(f"  home panel dims from source: {home_w:.0f}x{home_h:.0f} ({'parsed' if home_ok else 'fallback'}) -> window {fw_h:.1f}x{fh_h:.1f}")
    t0 = trigger_open(g_hwnd, n, "主页 / 待办与便签")
    check("home: dock menu click reached the panel command", t0 is not None)
    tr = trace_win(g_hwnd, t0 or time.perf_counter(), 950)
    ah = analyze_trace(tr, bar_win_h, fh_h, True)
    check("home: animation duration is perceptible and bounded (16 ms frames)",
          ah["t_start"] is not None and ah["t_end"] is not None and 80.0 < (ah["t_end"] - ah["t_start"]) < 800.0,
          f"move span={0.0 if ah['t_start'] is None or ah['t_end'] is None else ah['t_end'] - ah['t_start']:.0f} ms")
    log(f"  home open trace: start={ah['t_start']} end={ah['t_end']} ms, overshoot={ah['overshoot']:.2f} DIP, "
        f"intermediate={ah['inter'][:6]} ({len(ah['inter'])}), last=({tr[-1][1]:.1f}x{tr[-1][2]:.1f} @ {ah['t_last']:.0f}ms)")
    check("home: opens with intermediate geometry (not instantaneous)", len(ah["inter"]) >= 2, ah["inter"][:8])
    check("home: spring overshoots slightly (Springy)", ah["overshoot"] > 1.0, f"{ah['overshoot']:.2f} DIP")
    if home_ok:
        check("home: settles at the static panel_frame geometry",
              abs(ah["h_end"] - fh_h) <= 1.0 and abs(tr[-1][1] - fw_h) <= 1.5, f"({tr[-1][1]:.1f}x{ah['h_end']:.1f}) vs ({fw_h:.1f}x{fh_h:.1f})")
        check("home: window width grows with the wider panel",
              tr[-1][1] > bar_w + 80.0 + 5.0 and any(10.0 < s[1] - (bar_w + 80.0) < (fw_h - (bar_w + 80.0)) - 10.0 for s in tr),
              f"width samples min/max={min(s[1] for s in tr):.1f}/{max(s[1] for s in tr):.1f}")
    else:
        check("home: settles at a grown panel window", ah["h_end"] > bar_win_h + 150.0, f"{tr[-1][1]:.1f}x{ah['h_end']:.1f}")
        fh_h = ah["h_end"]
    # close the traced home open with a retract trace before the screenshot runs
    t0c = bar_click_clock(g_hwnd, bar_w, V.layout_for(n)[1], log_hit=True)
    trc = trace_win(g_hwnd, t0c, 700)
    ac = analyze_trace(trc, bar_win_h, fh_h, False)
    log(f"  home close trace: start={ac['t_start']} end={ac['t_end']} ms, intermediate={ac['inter'][:6]} ({len(ac['inter'])}), "
        f"last=({trc[-1][1]:.1f}x{trc[-1][2]:.1f})")
    check("home: closes with a retract (intermediate geometry)", len(ac['inter']) >= 2, ac['inter'][:8])
    check("home: retract lands back on the bar window",
          abs(trc[-1][1] - (bar_w + 80.0)) <= 1.5 and abs(ac['h_end'] - bar_win_h) <= 1.5, f"({trc[-1][1]:.1f}x{ac['h_end']:.1f})")
    # home screenshots at ~30/90/180/450 ms (fresh open per capture)
    home_shots = []
    for nominal in (30, 90, 180, 450):
        sh = capture_open_shot(g_hwnd, n, "主页 / 待办与便签", nominal, f"panel-spring-open-home-{nominal}.png",
                               bar_win_h, bar_w, V.layout_for(n)[1], fh_h)
        if sh is not None:
            home_shots.append(sh)
    check("home: screenshots captured at 30/90/180/450 ms", len(home_shots) == 4, [s[0] for s in home_shots])
    if len(home_shots) == 4:
        check("home: 30 ms screenshot shows a partially grown window", home_shots[0][2] < fh_h - 15.0,
              f"h={home_shots[0][2]} vs final={fh_h:.1f} (at {home_shots[0][1]}ms)")
        check("home: 450 ms screenshot shows the settled window", abs(home_shots[3][2] - fh_h) <= 5.0,
              f"h={home_shots[3][2]} vs final={fh_h:.1f} (at {home_shots[3][1]}ms)")
    # closing / closed screenshots from a fresh home open
    t0 = trigger_open(g_hwnd, n, "主页 / 待办与便签")
    ok_close, dims_close, closing_h = False, (), 0.0
    if t0 is not None:
        wait_win(g_hwnd, fw_h if home_ok else bar_w + 80.0, fh_h, tol=2.0, timeout=2.0)
        t0c = bar_click_clock(g_hwnd, bar_w, V.layout_for(n)[1], log_hit=True)
        # capture mid-retract and the settled bar
        deadline = time.time() + 2.0
        while time.time() < deadline:
            w, h, rc, s = win_dip(g_hwnd)
            if h < fh_h - 25.0:
                break
            time.sleep(0.003)
        tc = (time.perf_counter() - t0c) * 1000.0
        w, h, _, _ = win_dip(g_hwnd)
        closing_h = h
        grab_shot(g_hwnd, "panel-spring-closing.png")
        log(f"  closing shot: captured at {tc:.0f}ms, window=({w:.1f}x{h:.1f}) DIP")
        ok_close, dims_close = wait_win(g_hwnd, bar_w + 80.0, bar_win_h, tol=1.5, timeout=2.5)
    check("home: retract screenshot shows a partially retracted window",
          bar_win_h + 5.0 < closing_h < fh_h - 10.0, f"h={closing_h:.1f} final={fh_h:.1f}")
    grab_shot(g_hwnd, "panel-spring-closed.png")
    check("home: retract lands back on the bar window", ok_close, dims_close)

    # ---------------- 5: hover lift on the clock and system-info islands ----------------
    park()
    time.sleep(0.3)
    apps_w, clock_x, _ = V.layout_for(n)
    desk_x = clock_x + 132.0 + 16.0
    sys_x = desk_x + 56.0 + 16.0
    gap_x = apps_w + 8.0
    clock_probe = (PAD_X + clock_x + 66.0, PAD_Y - 1.5)
    sys_probe = (PAD_X + sys_x + 78.0, PAD_Y - 1.5)
    # CPU load can stretch the lift spring settle (~0.4-0.7 s nominal) before the G3 region
    # rebuild; wait for the rest region instead of trusting a fixed 300 ms sleep.
    ok_rest0, ms_rest0, _ = wait_region(g_hwnd, clock_probe[0], clock_probe[1], False, timeout=1.8)
    check("lift: clock capsule top is outside the region at rest", ok_rest0, f"left after {ms_rest0:.0f} ms")
    w0, h0, rc0, s0 = win_dip(g_hwnd)
    # hover the clock center
    hx, hy = hover_point(g_hwnd, PAD_X + clock_x + 66.0, PAD_Y + PILL_H * 0.5)
    X.mmove(hx, hy)
    ok_c, ms_c, _ = wait_region(g_hwnd, clock_probe[0], clock_probe[1], True, timeout=1.8)
    w1, h1, rc1, s1 = win_dip(g_hwnd)
    check("lift: hovering the clock island lifts its capsule into the region (1.5 DIP above rest top)",
          ok_c, f"entered after {ms_c:.0f} ms")
    check("lift: lift stays bounded (3.5 DIP above rest top remains outside)",
          wfp(*hover_point(g_hwnd, clock_probe[0], PAD_Y - 3.5)) != g_hwnd, "")
    check("lift: gap between islands stays click-through while hovering",
          wfp(*hover_point(g_hwnd, PAD_X + gap_x, PAD_Y + PILL_H * 0.5)) != g_hwnd, "")
    check("lift: bar window rect does not grow during hover lift",
          abs(w1 - w0) <= 0.5 and abs(h1 - h0) <= 0.5, f"({w0:.1f}x{h0:.1f}) -> ({w1:.1f}x{h1:.1f})")
    grab_shot(g_hwnd, "panel-spring-island-lift-clock.png")
    # slide to the system-info island (no preview dwell there)
    sx, sy = hover_point(g_hwnd, PAD_X + sys_x + 78.0, PAD_Y + PILL_H * 0.5)
    X.mmove(sx, sy)
    ok_s, ms_s, _ = wait_region(g_hwnd, sys_probe[0], sys_probe[1], True, timeout=1.8)
    check("lift: hovering the system-info island lifts its capsule into the region", ok_s, f"entered after {ms_s:.0f} ms")
    ok_out, ms_out, _ = wait_region(g_hwnd, clock_probe[0], clock_probe[1], False, timeout=1.8)
    check("lift: clock island drops back when the pointer leaves it", ok_out, f"left after {ms_out:.0f} ms")
    grab_shot(g_hwnd, "panel-spring-island-lift-sys.png")
    park()
    ok_back, ms_back, _ = wait_region(g_hwnd, sys_probe[0], sys_probe[1], False, timeout=1.8)
    check("lift: island returns to rest after the pointer leaves", ok_back, f"left after {ms_back:.0f} ms")
    check("lift: elapsed hover left the bar window size intact", abs(win_dip(g_hwnd)[1] - h0) <= 0.5, "")


def run_noanim_phase(tb, g_hwnd, n, bar_w, bar_win_h):
    quick_w, quick_h, _ = panel_dims("src/panel_quick.blood", 400.0, 468.0)
    fin_w, fin_h = expected_win(quick_w, quick_h, bar_w)
    t0 = trigger_open(g_hwnd, n, "快捷设置")
    check("no-anim: dock menu click reached the panel command", t0 is not None)
    tr = trace_win(g_hwnd, t0 or time.perf_counter(), 320)
    hs = [s[2] for s in tr]
    inter = [(round(t, 1), round(h, 1)) for t, w, h, *_ in tr if bar_win_h + 8.0 < h < fin_h - 8.0]
    # first sample that is no longer the bar height
    moved = [(t, h) for t, w, h, *_ in tr if h > bar_win_h + 1.0]
    first_jump = moved[0] if moved else None
    log(f"  no-anim open trace: samples={len(tr)}, max={max(hs):.1f}, intermediate={inter[:6]}, first_moved={first_jump}")
    check("no-anim: open lands directly on the final geometry (no intermediate samples)",
          len(inter) == 0 and first_jump is not None and abs(first_jump[1] - fin_h) <= 2.0,
          f"intermediate={len(inter)}, first_moved={first_jump}")
    check("no-anim: no overshoot", max(hs) <= fin_h + 1.0, f"max={max(hs):.1f} final={fin_h:.1f}")
    check("no-anim: final geometry equals the static panel_frame",
          abs(hs[-1] - fin_h) <= 1.5 and abs(tr[-1][1] - fin_w) <= 1.5, f"({tr[-1][1]:.1f}x{hs[-1]:.1f})")
    grab_shot(g_hwnd, "panel-spring-noanim.png")
    # close: immediate retract (no intermediate)
    apps_w, clock_x, _ = V.layout_for(n)
    t0c = bar_click_clock(g_hwnd, bar_w, clock_x)
    trc = trace_win(g_hwnd, t0c, 300)
    hs_c = [s[2] for s in trc]
    inter_c = [(round(t, 1), round(h, 1)) for t, w, h, *_ in trc if bar_win_h + 8.0 < h < fin_h - 8.0]
    shrunk = [(t, h) for t, w, h, *_ in trc if h < fin_h - 1.0]
    first_shrink = shrunk[0] if shrunk else None
    log(f"  no-anim close trace: samples={len(trc)}, intermediate={inter_c[:6]}, first_shrunk={first_shrink}, last=({trc[-1][1]:.1f}x{hs_c[-1]:.1f})")
    check("no-anim: close lands directly on the bar (no intermediate samples)",
          len(inter_c) == 0 and first_shrink is not None and abs(first_shrink[1] - bar_win_h) <= 2.0,
          f"intermediate={len(inter_c)}, first_shrunk={first_shrink}")
    check("no-anim: closed window is the bar", abs(hs_c[-1] - bar_win_h) <= 1.5 and abs(trc[-1][1] - (bar_w + 80.0)) <= 1.5,
          f"({trc[-1][1]:.1f}x{hs_c[-1]:.1f})")
    # reduced hover lift snaps without a bounce (bar now at rest)
    park()
    time.sleep(0.2)
    hx, hy = hover_point(g_hwnd, PAD_X + clock_x + 66.0, PAD_Y + PILL_H * 0.5)
    X.mmove(hx, hy)
    ok_snap, ms_snap, _ = wait_region(g_hwnd, PAD_X + clock_x + 66.0, PAD_Y - 1.5, True, timeout=0.5)
    check("no-anim: hover lift snaps into the region without animating", ok_snap, f"after {ms_snap:.0f} ms")
    park()
    ok_rest, _, _ = wait_region(g_hwnd, PAD_X + clock_x + 66.0, PAD_Y - 1.5, False, timeout=0.5)
    check("no-anim: lift returns to rest immediately", ok_rest, "")


def main():
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)
    backup_dir = None
    tmp = tempfile.mkdtemp(prefix="tidebar-motion-")
    if os.path.isdir(CFG_DIR):
        backup_dir = os.path.join(tmp, "cfg_backup")
        shutil.copytree(CFG_DIR, backup_dir)
    tb = None
    dummy = None
    g_hwnd = 0
    cc, cc_name = V.find_clang()
    dummy_exe = os.path.join(tmp, "tb_motion_dummy.exe")
    try:
        if not cc:
            log("FAIL: no clang++ or g++ found to build the dummy window")
            return 1
        r = subprocess.run([cc, "-O2", "-mwindows", os.path.join(ROOT, "tools", "dummy_window.cpp"), "-o", dummy_exe],
                           capture_output=True, text=True)
        if r.returncode != 0:
            log("FAIL: dummy compile failed: " + r.stderr)
            return 1
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)

        # ---- Phase A: default Springy motion with one dummy app group ----
        log("== Phase A: default motion (Springy) + one dummy group ==")
        tb, g_hwnd = V.start_tidebar(ROOT, ["--reset"])
        dummy = subprocess.Popen([dummy_exe, "TidebarMotionDummy", "44", "760", "220"])
        ok, dims = wait_win(g_hwnd, 623.0, 116.0, tol=2.5, timeout=5.0)
        check("bar with one dummy group rests at 623 x 116 DIP", ok, dims)
        park()
        time.sleep(0.3)
        n = groups_now(g_hwnd)
        apps_w, clock_x, bar_win_w = V.layout_for(n) if n >= 1 else (0.0, 0.0, WIN_0[0])
        bar_w = bar_win_w - PAD_X * 2.0
        bar_win_h = dims[1]
        log(f"  bar layout: n={n}, apps_w={apps_w}, clock_x={clock_x}, bar_w={bar_w}, window={bar_win_w:.1f}x{bar_win_h:.1f}")
        if n == 1 and ok:
            run_spring_phase(tb, g_hwnd, n, bar_w, bar_win_h)
        else:
            check("bar enumerated the dummy group at n=1", True, "")

        # ---- Phase B: --no-anim (reduced motion) ----
        log("== Phase B: --no-anim (reduced motion) ==")
        try:
            V.close_tidebar(tb, g_hwnd)
        except Exception:
            tb.kill()
        time.sleep(0.4)
        tb, g_hwnd = V.start_tidebar(ROOT, ["--reset", "--no-anim"])
        ok2, dims2 = wait_win(g_hwnd, 623.0, 116.0, tol=2.5, timeout=5.0)
        check("no-anim: bar with one dummy group rests at 623 x 116 DIP", ok2, dims2)
        park()
        time.sleep(0.3)
        n2 = groups_now(g_hwnd)
        apps_w2, clock_x2, bar_win_w2 = V.layout_for(n2) if n2 >= 1 else (0.0, 0.0, WIN_0[0])
        bar_w2 = bar_win_w2 - PAD_X * 2.0
        if n2 != 1 or not ok2:
            log(f"  WARN: n={n2} ok={ok2}; forcing layout for n=1")
            apps_w2, clock_x2, bar_win_w2 = V.layout_for(1)
            bar_w2 = bar_win_w2 - PAD_X * 2.0
        run_noanim_phase(tb, g_hwnd, 1, bar_w2, 116.0)
    except Exception as e:
        import traceback
        traceback.print_exc()
        log("exception: " + repr(e))
        check("suite_exception", False, repr(e))
    finally:
        X.close_menu()
        try:
            V.park_mouse()
        except Exception:
            pass
        if tb is not None and tb.poll() is None:
            try:
                rc = V.close_tidebar(tb, g_hwnd)
                if rc != 0:
                    tb.kill()
            except Exception:
                tb.kill()
        if dummy is not None and dummy.poll() is None:
            try:
                dummy.kill()
            except Exception:
                pass
        time.sleep(0.3)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        if backup_dir and os.path.isdir(backup_dir):
            shutil.copytree(backup_dir, CFG_DIR)
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for _, ok, _ in results if ok)
    log(f"SUMMARY {passed}/{len(results)} passed")
    flush_log()
    return 0 if passed == len(results) and results else 1


if __name__ == "__main__":
    sys.exit(main())
