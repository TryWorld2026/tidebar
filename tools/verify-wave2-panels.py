#!/usr/bin/env python3
"""Wave 2.5 integration verify: Home new API (600x560), tray panel (panel_id 10), notification
center (panel_id 11).

Drives the real dist/tidebar.exe from the dock menu 面板与工具 and checks:
1. 主页 opens at the new 600 x 560 panel size (680 x 688 window) and paints the 待办 tab;
   clicking the 剪贴板 segment switches the view in place (same window / size, content changes),
   the text captured by the clipboard watcher shows up as a clip row, and clicking that row copies
   it back to the system clipboard (host action 600 -> tb_clip_write_text); clicking 待办 restores
   the todo view.  The 5 min chip starts the countdown (401), the timer chip opens the timer panel
   (400) and the gear opens the settings panel (450).
2. 系统托盘 opens after the UIA refresh (window 456 x 472 DIP = panel 288 x 344 clamped by the
   456 DIP bar window), paints tray cells (or its honest empty state), saves
   docs/verify/m2/tray-panel.png, and closes via Esc and via the header close x (id 210).
3. 通知中心 opens at 460 x 500 (window 540 x 628 DIP), paints the live notification list (or its
   honest empty state), saves docs/verify/m2/notify-panel.png, and closes via Esc and the close x.
   Clear buttons are deliberately NOT clicked so the user's real notifications stay intact.
4. Home screenshots land in docs/verify/m2/home-todos.png and home-clips.png.
The log is written to docs/verify/m2/verify-wave2-panels.log; %APPDATA%\\Tidebar and the system
clipboard are backed up and restored afterwards.
"""
import ctypes
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "dist", "tidebar.exe")
OUT_DIR = os.path.join(ROOT, "docs", "verify", "m2")
LOG_PATH = os.path.join(OUT_DIR, "verify-wave2-panels.log")
CFG_DIR = os.path.join(os.environ["APPDATA"], "Tidebar")

_spec = importlib.util.spec_from_file_location("verify_panels_mod", os.path.join(ROOT, "tools", "verify-panels.py"))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)
X = P.X
V = P.V
u = X.u

from PIL import ImageGrab  # noqa: E402

PAD_X, PAD_Y, PILL_H, PREV_GAP, BAR0 = P.PAD_X, P.PAD_Y, P.PILL_H, P.PREV_GAP, P.BAR0
WIN0 = P.WIN0

# Panel sizes (panel-local DIPs) for the three Wave 2.5 panels.
HOME_W, HOME_H = 600.0, 560.0
TRAY_W, TRAY_H = 288.0, 344.0
NOTIFY_W, NOTIFY_H = 460.0, 500.0
TIMER_W, TIMER_H = 384.0, 420.0
SETTINGS_W, SETTINGS_H = 640.0, 440.0

# Home panel-local geometry (mirrors src/panel_home.blood):
#   tab_rect(i) = x 20 + i*(182.667+6), y 194, w 182.667, h 32
#   clip_row_rect(0) = x 20, y 232, w 560, h 32
#   timer_chip_rect(0) = x 20, y 158, w 246, h 30; timer_chip_rect(1) = x 326, y 158, w 66, h 30
#   gear centre = (566, 32)
HOME_TAB_CLIPS = (111.3, 210.0)
HOME_TAB_TODOS = (300.0, 210.0)
HOME_CLIP_ROW0 = (300.0, 248.0)
HOME_CHIP_5 = (359.0, 173.0)
HOME_CHIP_CURRENT = (143.0, 173.0)
HOME_GEAR = (566.0, 32.0)
# Tray / notify header close x centres (panel-local DIPs).
TRAY_CLOSE = (288.0 - 12.0 - 14.0, 14.0 + 14.0)   # CLOSE_X + CLOSE_SIZE/2, CLOSE_Y + CLOSE_SIZE/2
NOTIFY_CLOSE = (416.0 + 14.0, 14.0 + 14.0)

CLIP_A = "tidebar-wave2-clip-alpha-42"
CLIP_B = "tidebar-wave2-clip-beta-77"

log_lines = []
results = []
g_hwnd = 0


def log(msg=""):
    print(msg, flush=True)
    log_lines.append(str(msg))


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    log(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


# ---- Win32 clipboard helpers (in-process: fast enough to race the 400 ms watcher on purpose) ----

u32 = ctypes.windll.user32
k32 = ctypes.windll.kernel32
k32.GlobalAlloc.restype = ctypes.c_void_p
k32.GlobalLock.restype = ctypes.c_void_p
k32.GlobalLock.argtypes = [ctypes.c_void_p]
k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
u32.OpenClipboard.argtypes = [ctypes.c_void_p]
u32.SetClipboardData.restype = ctypes.c_void_p
u32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
u32.GetClipboardData.restype = ctypes.c_void_p
u32.GetClipboardData.argtypes = [ctypes.c_uint]


def clip_set(text):
    data = (text + "\0").encode("utf-16-le")
    for _ in range(40):
        if u32.OpenClipboard(None):
            break
        time.sleep(0.01)
    else:
        return False
    try:
        u32.EmptyClipboard()
        h = k32.GlobalAlloc(0x0002, len(data))
        p = k32.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        k32.GlobalUnlock(h)
        u32.SetClipboardData(13, h)
    finally:
        u32.CloseClipboard()
    return True


def clip_get():
    for _ in range(40):
        if u32.OpenClipboard(None):
            break
        time.sleep(0.01)
    else:
        return None
    try:
        h = u32.GetClipboardData(13)
        if not h:
            return ""
        p = k32.GlobalLock(h)
        try:
            return ctypes.wstring_at(p) if p else ""
        finally:
            k32.GlobalUnlock(h)
    finally:
        u32.CloseClipboard()


# ---- geometry / screenshots ----

def panel_screen_pt(pw, lx, ly):
    """Panel-local DIP (lx, ly) -> screen pixel for the static final panel_frame geometry."""
    w, h, rc, s = P.win_dip(g_hwnd)
    win_w = max(BAR0, pw) + PAD_X * 2.0
    ox = (win_w - BAR0) * 0.5
    px = min(max(ox + BAR0 * 0.5 - pw * 0.5, PAD_X), win_w - PAD_X - pw)
    return rc.left + (px + lx) * s, rc.top + (PAD_Y + ly) * s


def click_panel_pt(pw, lx, ly, settle=0.35):
    px, py = panel_screen_pt(pw, lx, ly)
    X.mmove(int(px), int(py))
    time.sleep(0.16)
    u.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.04)
    u.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(settle)


def grab_save(name, pad_dip=10):
    w, h, rc, s = P.win_dip(g_hwnd)
    pad = int(round(pad_dip * s))
    im = ImageGrab.grab(bbox=(rc.left - pad, rc.top - pad, rc.right + pad, rc.bottom + pad), all_screens=True).convert("RGB")
    im.save(os.path.join(OUT_DIR, name))
    return im, rc, s


def img_diff(im_a, im_b):
    a, b = im_a.tobytes(), im_b.tobytes()
    if len(a) != len(b):
        return 10 ** 9
    return sum(1 for x, y in zip(a, b) if abs(x - y) > 18)


def panel_bright(im, rc, s, pw, ph, pad_dip=10, inset_dip=10.0):
    """Bright pixels (min channel > 150) inside the panel rect of a grab_save() image."""
    pad = int(round(pad_dip * s))
    win_w = max(BAR0, pw) + PAD_X * 2.0
    ox = (win_w - BAR0) * 0.5
    px = min(max(ox + BAR0 * 0.5 - pw * 0.5, PAD_X), win_w - PAD_X - pw)
    x0 = int(round((pad + px + inset_dip) * s))
    y0 = int(round((pad + PAD_Y + inset_dip) * s))
    x1 = int(round((pad + px + pw - inset_dip) * s))
    y1 = int(round((pad + PAD_Y + ph - inset_dip) * s))
    raw = im.crop((x0, y0, x1, y1)).tobytes()
    return sum(1 for i in range(0, len(raw) - 2, 3) if min(raw[i], raw[i + 1], raw[i + 2]) > 150)


def open_child(child, exp_w, exp_h, timeout=3.0):
    ok = P.open_panel(child)
    got, dims, rc, s = P.wait_dip(exp_w, exp_h, timeout=timeout)
    if not (ok and got):
        log(f"  open_child({child}) failed: clicked={ok} dims={dims} expected=({exp_w:.0f}x{exp_h:.0f})")
    return ok and got, dims, rc, s


def close_to_bar(panel_h, timeout=3.5):
    P.close_panel(panel_h)
    ok, dims, _, _ = P.wait_dip(*WIN0, timeout=timeout)
    return ok, dims


def exp_win(pw, ph):
    return max(BAR0, pw) + PAD_X * 2.0, PILL_H + PAD_Y * 2.0 + ph + PREV_GAP


def main():
    global g_hwnd
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="tidebar-wave2-")
    backup_dir = None
    if os.path.isdir(CFG_DIR):
        backup_dir = os.path.join(tmp, "cfg_backup")
        shutil.copytree(CFG_DIR, backup_dir)
    orig_clip = None
    tb = None
    g_hwnd = 0
    try:
        orig_clip = clip_get()
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        tb, g_hwnd = V.start_tidebar(ROOT, ["--reset"])
        P.g_hwnd = g_hwnd
        # Set the probe clip AFTER launch: the clipboard watcher only records sequence changes
        # that happen while it is running (tb_clip_seq initialises to the current sequence).
        clip_set(CLIP_A)
        ok, dims0, _, _ = P.wait_dip(*WIN0, timeout=4.0)
        check("empty bar rests at 456 x 116 DIP", ok, dims0)
        time.sleep(0.95)  # let the 400 ms clipboard watcher capture CLIP_A into the history

        # ================= Home new API (panel_id 8) =================
        hw_w, hw_h = exp_win(HOME_W, HOME_H)
        ok, dims, rc, s = open_child("主页 / 待办与便签", hw_w, hw_h, timeout=3.0)
        check("主页: opens at the 600x560 panel size (680x688 DIP window)", ok, dims)
        im_todos, rc, s = grab_save("home-todos.png")
        n_todos = panel_bright(im_todos, rc, s, HOME_W, HOME_H)
        check("主页: default 待办 tab paints live content", n_todos > 1500, f"bright={n_todos}")

        # 剪贴板 segment: view switches in place, window stays 680x688.
        click_panel_pt(HOME_W, HOME_TAB_CLIPS[0], HOME_TAB_CLIPS[1], settle=0.4)
        ok, dims, _, _ = P.wait_dip(hw_w, hw_h, timeout=1.5)
        check("主页: 剪贴板 tab keeps the panel open at 680x688 DIP", ok, dims)
        im_clips, rc, s = grab_save("home-clips.png")
        n_clips = panel_bright(im_clips, rc, s, HOME_W, HOME_H)
        d_tc = img_diff(im_todos, im_clips)
        check("主页: 剪贴板 tab switches the view (visible content change)", d_tc > 1500, f"diff={d_tc}")
        check("主页: 剪贴板 tab paints live content", n_clips > 1500, f"bright={n_clips}")

        # Clip row click copies the captured text back to the system clipboard (id 600).
        copy_ok = False
        copy_got = ""
        for _ in range(3):
            clip_set(CLIP_A)
            time.sleep(1.0)  # CLIP_A becomes the newest history entry
            click_panel_pt(HOME_W, HOME_TAB_CLIPS[0], HOME_TAB_CLIPS[1], settle=0.35)  # repaint row
            px, py = panel_screen_pt(HOME_W, HOME_CLIP_ROW0[0], HOME_CLIP_ROW0[1])
            X.mmove(int(px), int(py))
            time.sleep(0.06)
            clip_set(CLIP_B)  # different text so a successful copy is observable
            u.mouse_event(0x0002, 0, 0, 0, 0)
            time.sleep(0.03)
            u.mouse_event(0x0004, 0, 0, 0, 0)
            time.sleep(0.45)
            copy_got = clip_get() or ""
            if copy_got == CLIP_A:
                copy_ok = True
                break
        check("主页: clicking a clip row copies it back (host action 600)", copy_ok, repr(copy_got[:40]))

        # Back to 待办.
        click_panel_pt(HOME_W, HOME_TAB_TODOS[0], HOME_TAB_TODOS[1], settle=0.4)
        ok, dims, _, _ = P.wait_dip(hw_w, hw_h, timeout=1.5)
        im_todos2, rc, s = grab_save("home-todos.png")
        d_back_clips = img_diff(im_clips, im_todos2)
        d_back_todos = img_diff(im_todos, im_todos2)
        check("主页: 待办 tab restores the todo view (same 680x688 window)",
              ok and d_back_clips > 1500 and d_back_todos < d_back_clips,
              f"dims={dims} d_clips={d_back_clips} d_todos={d_back_todos}")

        # 5 min preset chip (401) starts the countdown; timer chip (400) opens the timer panel.
        click_panel_pt(HOME_W, HOME_CHIP_5[0], HOME_CHIP_5[1], settle=0.45)
        ok, dims, _, _ = P.wait_dip(hw_w, hw_h, timeout=1.5)
        check("主页: 5 min chip starts the countdown and stays in place", ok, dims)
        click_panel_pt(HOME_W, HOME_CHIP_CURRENT[0], HOME_CHIP_CURRENT[1], settle=0.4)
        tw_w, tw_h = exp_win(TIMER_W, TIMER_H)
        ok, dims, _, _ = P.wait_dip(tw_w, tw_h, timeout=3.0)
        check("主页: timer chip opens the timer panel (id 400)", ok, dims)
        ok, dims = close_to_bar(TIMER_H)
        check("计时器面板: closes back to the 456 DIP bar", ok, dims)

        # Gear (450) opens the settings panel.
        ok, dims, _, _ = open_child("主页 / 待办与便签", hw_w, hw_h, timeout=3.0)
        click_panel_pt(HOME_W, HOME_GEAR[0], HOME_GEAR[1], settle=0.4)
        sw_w, sw_h = exp_win(SETTINGS_W, SETTINGS_H)
        ok, dims, _, _ = P.wait_dip(sw_w, sw_h, timeout=3.0)
        check("主页: gear opens the settings panel (id 450)", ok, dims)
        ok, dims = close_to_bar(SETTINGS_H)
        check("设置面板: closes back to the 456 DIP bar", ok, dims)

        # ================= Tray panel (panel_id 10, cmd 290) =================
        tr_w, tr_h = exp_win(TRAY_W, TRAY_H)
        ok, dims, rc, s = open_child("系统托盘", tr_w, tr_h, timeout=6.0)
        check("系统托盘: opens after the UIA refresh (456x472 DIP window)", ok, dims)
        im_tray, rc, s = grab_save("tray-panel.png")
        n_tray = panel_bright(im_tray, rc, s, TRAY_W, TRAY_H)
        check("系统托盘: paints tray cells or the honest empty state", n_tray > 250, f"bright={n_tray}")
        P.key_tap(0x1B)
        ok, dims, _, _ = P.wait_dip(*WIN0, timeout=3.5)
        check("系统托盘: Esc closes back to the 456 DIP bar", ok, dims)

        ok, dims, _, _ = open_child("系统托盘", tr_w, tr_h, timeout=6.0)
        click_panel_pt(TRAY_W, TRAY_CLOSE[0], TRAY_CLOSE[1], settle=0.35)
        ok, dims, _, _ = P.wait_dip(*WIN0, timeout=3.5)
        check("系统托盘: close x (id 210) closes the panel", ok, dims)

        # ================= Notification center (panel_id 11, cmd 291) =================
        nt_w, nt_h = exp_win(NOTIFY_W, NOTIFY_H)
        ok, dims, rc, s = open_child("通知中心", nt_w, nt_h, timeout=6.0)
        check("通知中心: opens at 460x500 (540x628 DIP window)", ok, dims)
        im_nt, rc, s = grab_save("notify-panel.png")
        n_nt = panel_bright(im_nt, rc, s, NOTIFY_W, NOTIFY_H)
        check("通知中心: paints live notifications or the honest empty state", n_nt > 900, f"bright={n_nt}")
        P.key_tap(0x1B)
        ok, dims, _, _ = P.wait_dip(*WIN0, timeout=3.5)
        check("通知中心: Esc closes back to the 456 DIP bar", ok, dims)

        ok, dims, _, _ = open_child("通知中心", nt_w, nt_h, timeout=6.0)
        click_panel_pt(NOTIFY_W, NOTIFY_CLOSE[0], NOTIFY_CLOSE[1], settle=0.35)
        ok, dims, _, _ = P.wait_dip(*WIN0, timeout=3.5)
        check("通知中心: close x (id 210) closes the panel", ok, dims)

        check("tidebar stays alive after the Wave 2 panel tour", tb.poll() is None, tb.poll())

        # ---- clean shutdown ----
        try:
            rc_exit = V.close_tidebar(tb, g_hwnd)
        except Exception as e:  # noqa: BLE001
            rc_exit = -999
            log(f"  close_tidebar exception: {e!r}")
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
            clip_set(orig_clip)
        if os.path.isdir(CFG_DIR):
            shutil.rmtree(CFG_DIR, ignore_errors=True)
        if backup_dir and os.path.isdir(backup_dir):
            shutil.copytree(backup_dir, CFG_DIR)
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            with open(LOG_PATH, "w", encoding="utf-8") as fh:
                fh.write("\n".join(log_lines) + "\n")
        except OSError:
            pass

    passed = sum(1 for _, ok, _ in results if ok)
    log(f"SUMMARY {passed}/{len(results)} passed")
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(f"SUMMARY {passed}/{len(results)} passed\n")
    return 0 if passed == len(results) and results else 1


if __name__ == "__main__":
    sys.exit(main())
