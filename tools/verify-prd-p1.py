#!/usr/bin/env python3
"""PRD Integration Pass 1 black-box verification (real dist/tidebar.exe).

Covers the six wiring points landed by this integration pass:
  1. S5 audio mixer panel (panel_id 12 / cmd 310): opens from 面板与工具 at 440x500 (window
     520x628 DIP), paints live content, Esc closes back to the 456x116 bar.
  2. S7 settings in-place editing: clicking the 玻璃强度 48% segment and the 圆角 14 段 writes
     the new values into %APPDATA%\\Tidebar\\settings.json, they stay after the 600 ms hot
     reload, and the panel closes cleanly.
  3. S3 search shortcuts: typing `timer 5` in the start menu renders the special timer row
     (row 0 changes, app rows collapse), without activating the timer; Esc closes.
  4. S2 clipboard rich session: Ctrl+P pins the selected row while keeping the panel open and
     updating its content; Ctrl+Enter copies the selected row (not the newest one) and closes
     the panel with no paste-back.
  5. B5 tray real icons: the tray panel paints real icon pixels (colour-rich cell icon crops,
     not flat monogram-only cells) and closes via Esc.
  6. S3 power menu safety: the top-level 电源 submenu lists 锁定屏幕/睡眠/重启/关机/注销;
     picking 关机 raises the native Tidebar confirmation dialog, which is cancelled with
     IDCANCEL (never IDOK) and leaves Tidebar alive.

Screenshots are written to docs/verify/m2/p1-*.png. %APPDATA%\\Tidebar and the system
clipboard are backed up and restored. Exit code 0 iff every check passes.
"""
import ctypes
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "dist", "tidebar.exe")
OUT_DIR = os.path.join(ROOT, "docs", "verify", "m2")
CFG_DIR = os.path.join(os.environ["APPDATA"], "Tidebar")
CFG_FILE = os.path.join(CFG_DIR, "settings.json")

_spec = importlib.util.spec_from_file_location("verify_panels_mod", os.path.join(ROOT, "tools", "verify-panels.py"))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)
_spec2 = importlib.util.spec_from_file_location("verify_wave2_mod", os.path.join(ROOT, "tools", "verify-wave2-panels.py"))
W = importlib.util.module_from_spec(_spec2)
_spec2.loader.exec_module(W)

X = P.X
V = P.V
u = P.u
ImageGrab = W.ImageGrab

PAD_X, PAD_Y, PILL_H, PREV_GAP, BAR0 = P.PAD_X, P.PAD_Y, P.PILL_H, P.PREV_GAP, P.BAR0
WIN0 = P.WIN0

CLIP_A = "tidebar-p1-clip-alpha-71"
CLIP_B = "tidebar-p1-clip-beta-92"

results = []
g_hwnd = 0


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


def panel_screen_pt(pw, lx, ly):
    w, h, rc, s = P.win_dip(g_hwnd)
    win_w = max(BAR0, pw) + PAD_X * 2.0
    ox = (win_w - BAR0) * 0.5
    px = min(max(ox + BAR0 * 0.5 - pw * 0.5, PAD_X), win_w - PAD_X - pw)
    return rc.left + (px + lx) * s, rc.top + (PAD_Y + ly) * s


def click_panel_pt(pw, lx, ly, settle=0.45):
    px, py = panel_screen_pt(pw, lx, ly)
    X.mmove(int(px), int(py))
    time.sleep(0.18)
    u.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.05)
    u.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(settle)


def grab(name=None):
    w, h, rc, s = P.win_dip(g_hwnd)
    pad = 24
    im = ImageGrab.grab(bbox=(rc.left - pad, rc.top - pad, rc.right + pad, rc.bottom + pad),
                        all_screens=True).convert("RGB")
    if name:
        im.save(os.path.join(OUT_DIR, name))
    return im, rc, s


def win_region(im, s, x_dip, y_dip, w_dip, h_dip, pad=24):
    x0 = int(round((pad + x_dip) * s))
    y0 = int(round((pad + y_dip) * s))
    x1 = int(round((pad + x_dip + w_dip) * s))
    y1 = int(round((pad + y_dip + h_dip) * s))
    return im.crop((x0, y0, x1, y1))


def region_bright(im, s, x_dip, y_dip, w_dip, h_dip):
    raw = win_region(im, s, x_dip, y_dip, w_dip, h_dip).tobytes()
    return sum(1 for i in range(0, len(raw) - 2, 3) if min(raw[i], raw[i + 1], raw[i + 2]) > 150)


def region_diff(a, b, s, x_dip, y_dip, w_dip, h_dip):
    ra = win_region(a, s, x_dip, y_dip, w_dip, h_dip).tobytes()
    rb = win_region(b, s, x_dip, y_dip, w_dip, h_dip).tobytes()
    if len(ra) != len(rb):
        return 10 ** 9
    return sum(1 for x, y in zip(ra, rb) if abs(x - y) > 18)


def read_cfg():
    try:
        with open(CFG_FILE, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def wait_cfg(key, exp, timeout=2.5):
    t0 = time.time()
    val = None
    while time.time() - t0 < timeout:
        val = read_cfg().get(key)
        if val == exp:
            return val
        time.sleep(0.08)
    return read_cfg().get(key)


def ctrl_tap(vk, hold=0.06, gap=0.18):
    sc = u.MapVirtualKeyW(0x11, 0) & 0xFF
    u.keybd_event(0x11, sc, 0, 0)
    time.sleep(0.07)
    P.key_tap(vk, hold=hold, gap=gap)
    u.keybd_event(0x11, sc, 2, 0)
    time.sleep(0.08)


def click_sub_label(sm, labs, label):
    hm = P.hmenu_of(sm[0])
    pos = None
    for i, l in enumerate(labs):
        if l == label:
            pos = i
            break
    if pos is None:
        return False
    ir = wintypes.RECT()
    u.GetMenuItemRect(sm[0], hm, pos, ctypes.byref(ir))
    px, py = (ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2
    X.mmove(px, py)
    time.sleep(0.28)
    X.mclick(px, py, hover=0.1)
    return True


def tray_icon_metrics(im, rc, s):
    """Colour diversity inside the real-icon square of the first four tray cells."""
    cell = 60.0
    left = 84.0  # tray panel x inside the 456 DIP window
    out = []
    for slot in range(4):
        col, row = slot % 4, slot // 4
        cx = left + 12.0 + col * (cell + 8.0) + cell * 0.5
        cy = PAD_Y + 12.0 + 32.0 + row * (cell + 8.0) + 23.0
        crop = win_region(im, s, cx - 15.0, cy - 15.0, 30.0, 30.0)
        raw = crop.tobytes()
        buckets = set()
        chroma = 0
        total = 0
        for i in range(0, len(raw) - 2, 3):
            r, g, b = raw[i], raw[i + 1], raw[i + 2]
            buckets.add((r >> 4, g >> 4, b >> 4))
            if max(r, g, b) - min(r, g, b) > 28:
                chroma += 1
            total += 1
        out.append((len(buckets), chroma, total))
    return out


def main():
    global g_hwnd
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="tidebar-p1-")
    backup_dir = None
    if os.path.isdir(CFG_DIR):
        backup_dir = os.path.join(tmp, "cfg_backup")
        shutil.copytree(CFG_DIR, backup_dir)
    orig_clip = None
    tb = None
    g_hwnd = 0
    try:
        orig_clip = W.clip_get()
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        tb, g_hwnd = V.start_tidebar(ROOT, ["--reset"])
        P.g_hwnd = g_hwnd
        ok, dims0, _, _ = P.wait_dip(*WIN0, timeout=4.0)
        check("empty bar rests at 456 x 116 DIP", ok, dims0)

        # ================= 1. S5 audio mixer panel =================
        exp_w, exp_h = max(BAR0, 440.0) + PAD_X * 2.0, PILL_H + PAD_Y * 2.0 + 500.0 + PREV_GAP
        opened = P.open_panel("音频混音器")
        ok, dims, rc, s = P.wait_dip(exp_w, exp_h, timeout=4.0)
        check("音频混音器: opens from 面板与工具 at 520x628 DIP (440x500 panel)", opened and ok, dims)
        n, im_au = P.bright_count(rc, s, exp_w, exp_h)
        im_au.save(os.path.join(OUT_DIR, "p1-audio.png"))
        check("音频混音器: paints live mixer content", n > 1000, f"bright={n}")
        P.close_panel(500.0)
        ok, dims, _, _ = P.wait_dip(*WIN0, timeout=3.0)
        check("音频混音器: closes back to the 456 DIP bar", ok, dims)

        # ================= 2. S7 settings in-place editing =================
        opened = P.open_panel("设置")
        ok, dims, rc, s = P.wait_dip(720.0, 568.0, timeout=3.0)
        check("设置: opens at 640x440 (720x568 DIP window)", opened and ok, dims)
        base_cfg = read_cfg()
        base_strength = base_cfg.get("strength", 64)
        base_radius = base_cfg.get("radius", 0)
        # 玻璃强度 row k=3, option index 1 (48%): seg_rect(3,1,5) centre ~ (433.8, 226).
        click_panel_pt(640.0, 433.8, 226.0)
        got_strength = wait_cfg("strength", 48)
        im_set, _, _ = grab("p1-settings-strength.png")
        check("设置: clicking 玻璃强度 48% writes settings.json strength=48",
              got_strength == 48, f"before={base_strength} after={got_strength}")
        # 圆角 row k=5, option index 2 (14): seg_rect(5,2,4) centre ~ (513.8, 316).
        click_panel_pt(640.0, 513.8, 316.0)
        got_radius = wait_cfg("radius", 14)
        check("设置: clicking 圆角 14 writes settings.json radius=14",
              got_radius == 14, f"before={base_radius} after={got_radius}")
        time.sleep(0.9)  # let the 600 ms settings hot reload run
        cfg_after = read_cfg()
        check("设置: edited values survive the hot reload (no revert)",
              cfg_after.get("strength") == 48 and cfg_after.get("radius") == 14,
              (cfg_after.get("strength"), cfg_after.get("radius")))
        P.close_panel(440.0)
        ok, dims, _, _ = P.wait_dip(*WIN0, timeout=3.0)
        check("设置: closes back to the 456 DIP bar", ok, dims)

        # ================= 3. S3 start-menu shortcut search =================
        opened = P.open_panel("开始菜单")
        ok, dims, rc, s = P.wait_dip(720.0, 588.0, timeout=8.0)
        check("开始菜单: opens at 640x460 (720x588 DIP window)", opened and ok, dims)
        time.sleep(0.5)
        im_base, _, _ = grab()
        px0 = 40.0  # start panel x inside the window
        base_row0 = region_bright(im_base, s, px0 + 14.0, PAD_Y + 88.0, 612.0, 40.0)
        base_rows = region_bright(im_base, s, px0 + 14.0, PAD_Y + 128.0, 612.0, 40.0 * 7.0)
        for vk in (0x54, 0x49, 0x4D, 0x45, 0x52, 0x20, 0x35):  # timer 5
            P.key_tap(vk)
        time.sleep(0.7)
        ok2, dims2, _, _ = P.wait_dip(720.0, 588.0, timeout=1.0)
        im_tm, _, _ = grab("p1-start-timer.png")
        row0 = region_bright(im_tm, s, px0 + 14.0, PAD_Y + 88.0, 612.0, 40.0)
        rows = region_bright(im_tm, s, px0 + 14.0, PAD_Y + 128.0, 612.0, 40.0 * 7.0)
        row0_diff = region_diff(im_base, im_tm, s, px0 + 14.0, PAD_Y + 88.0, 612.0, 40.0)
        check("开始菜单: timer 5 renders a special result row at row 0",
              ok2 and row0 > 180 and row0_diff > 400,
              f"row0_bright={row0} diff={row0_diff}")
        check("开始菜单: timer 5 collapses the app list below (special row only)",
              rows < max(120, base_rows * 0.65), f"apps_before={base_rows} after={rows}")
        P.key_tap(0x1B)
        ok, dims, _, _ = P.wait_dip(*WIN0, timeout=3.0)
        check("开始菜单: Esc closes without starting the timer", ok, dims)

        # ================= 4. S2 clipboard Ctrl+P / Ctrl+Enter =================
        W.clip_set(CLIP_A)
        time.sleep(1.05)  # 400 ms watcher captures CLIP_A
        opened = P.open_panel("剪贴板历史")
        ok, dims, rc, s = P.wait_dip(800.0, 628.0, timeout=3.0)
        check("剪贴板历史: opens at 720x500 (800x628 DIP window)", opened and ok, dims)
        n, im_cl0 = P.bright_count(rc, s, 800.0, 628.0)
        im_cl0.save(os.path.join(OUT_DIR, "p1-clip-open.png"))
        check("剪贴板历史: paints the captured history", n > 2000, f"bright={n}")
        cx0 = 40.0  # clipboard panel x inside the window
        ctrl_tap(0x50)  # Ctrl+P pin
        time.sleep(0.55)
        ok_p, dims_p, _, _ = P.wait_dip(800.0, 628.0, timeout=1.0)
        im_cl1, _, _ = grab("p1-clip-pinned.png")
        pin_diff = region_diff(im_cl0, im_cl1, s, cx0 + 18.0, PAD_Y + 96.0, 342.0, 356.0)
        check("剪贴板历史: Ctrl+P pins and keeps the panel open", ok_p, dims_p)
        check("剪贴板历史: Ctrl+P updates the list (pin marker / pinned group)", pin_diff > 300,
              f"diff={pin_diff}")
        ctrl_tap(0x50)  # Ctrl+P again: unpin, panel still open
        time.sleep(0.45)
        ok_u, dims_u, _, _ = P.wait_dip(800.0, 628.0, timeout=1.0)
        check("剪贴板历史: second Ctrl+P unpins and still keeps the panel open", ok_u, dims_u)
        # Now make a second clip so Ctrl+Enter must copy the selected (older) row, and prove it.
        W.clip_set(CLIP_B)
        time.sleep(0.85)  # watcher ingests CLIP_B; history is [B, A], selection stays row 0 (B)
        P.key_tap(0x28)   # Down -> select row 1 (CLIP_A)
        time.sleep(0.3)
        ctrl_tap(0x0D)    # Ctrl+Enter: copy only
        time.sleep(0.6)
        got_clip = W.clip_get()
        ok_c, dims_c, _, _ = P.wait_dip(*WIN0, timeout=3.0)
        check("剪贴板历史: Ctrl+Enter copies the selected row to the clipboard",
              got_clip == CLIP_A, repr(got_clip))
        check("剪贴板历史: Ctrl+Enter closes without paste-back (456 DIP bar)", ok_c, dims_c)

        # ================= 5. B5 tray real icons =================
        opened = P.open_panel("系统托盘")
        ok, dims, rc, s = P.wait_dip(456.0, 472.0, timeout=6.0)
        check("系统托盘: opens after the UIA refresh (456x472 DIP window)", opened and ok, dims)
        im_tr, _, _ = grab("p1-tray.png")
        n_tr = region_bright(im_tr, s, 84.0, PAD_Y, 288.0, 344.0)
        check("系统托盘: paints tray cells (or the honest empty state)", n_tr > 250, f"bright={n_tr}")
        metrics = tray_icon_metrics(im_tr, rc, s)
        rich = [m[0] for m in metrics if m[0] >= 6 and m[1] > 8]
        check("系统托盘: real icon crops are colour-rich (not flat monogram tiles)",
              len(rich) >= 2, f"cells={metrics}")
        P.key_tap(0x1B)
        ok, dims, _, _ = P.wait_dip(*WIN0, timeout=3.5)
        check("系统托盘: Esc closes back to the 456 DIP bar", ok, dims)

        # ================= 6. S3 power menu (confirm dialog cancelled) =================
        ms, labels = P.dock_menu()
        check("dock menu has the top-level 电源 submenu", bool(ms) and any("电源" in l for l in labels),
              labels[:8])
        sm, sub_labs = P.hover_sub(ms, "电源") if ms else (None, [])
        check("电源 submenu lists lock/sleep/restart/shutdown/sign-out in order",
              sub_labs == ["锁定屏幕", "睡眠", "重启", "关机", "注销"], sub_labs)
        clicked_shutdown = False
        if sm is not None and "关机" in sub_labs:
            clicked_shutdown = click_sub_label(sm, sub_labs, "关机")
        dlg = None
        if clicked_shutdown:
            dlg = X.find_dialog(tb.pid, timeout=5.0, title="Tidebar")
        dtext = X.dialog_text(dlg) if dlg else ""
        check("电源: clicking 关机 raises the native Tidebar confirmation dialog",
              dlg is not None and "确认关机" in dtext, dtext or "no dialog")
        cancelled = False
        if dlg is not None:
            cancelled = X.press(dlg, 2)  # IDCANCEL (never IDOK)
        time.sleep(0.5)
        check("电源: cancelling the dialog aborts the action and Tidebar stays alive",
              cancelled and tb.poll() is None and bool(u.IsWindow(g_hwnd)),
              f"cancelled={cancelled} alive={tb.poll() is None}")
        X.close_menu()
        time.sleep(0.3)

        # ---- clean shutdown ----
        try:
            rc_exit = V.close_tidebar(tb, g_hwnd)
        except Exception as e:  # noqa: BLE001
            rc_exit = -999
            print(f"  close_tidebar exception: {e!r}")
        check("tidebar exits cleanly with code 0", rc_exit == 0, rc_exit)
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        check("suite_exception", False, repr(e))
    finally:
        X.close_menu()
        X.V.park_mouse()
        if tb is not None and tb.poll() is None:
            try:
                if V.close_tidebar(tb, g_hwnd) != 0:
                    tb.kill()
            except Exception:  # noqa: BLE001
                tb.kill()
        time.sleep(0.3)
        if orig_clip is not None:
            W.clip_set(orig_clip)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        if backup_dir and os.path.isdir(backup_dir):
            shutil.copytree(backup_dir, CFG_DIR)
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"SUMMARY {passed}/{len(results)} passed")
    return 0 if passed == len(results) and results else 1


if __name__ == "__main__":
    sys.exit(main())
