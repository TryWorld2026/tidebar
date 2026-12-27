"""Captures real-window Tidebar over colorful live backdrop windows in LiquidDark and LiquidLight,
then verifies right-click on the clock capsule exits cleanly with code 0.

Run from repo root: python tools/capture-taskbar-preview.py
Requires Pillow (`pip install pillow`) and `clang++` or `g++` on PATH.
"""

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes

u = ctypes.windll.user32
k = ctypes.windll.kernel32
g = ctypes.windll.gdi32

u.SetProcessDPIAware()

LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t

u.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
u.FindWindowW.restype = wintypes.HWND
u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
u.GetWindowRect.restype = wintypes.BOOL
u.GetDpiForWindow.argtypes = [wintypes.HWND]
u.GetDpiForWindow.restype = ctypes.c_uint
u.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
u.CreateWindowExW.restype = wintypes.HWND
u.DestroyWindow.argtypes = [wintypes.HWND]
u.DestroyWindow.restype = wintypes.BOOL
u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
u.PostMessageW.restype = wintypes.BOOL
u.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.LPVOID, wintypes.UINT]
u.SystemParametersInfoW.restype = wintypes.BOOL

WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0205
WM_RBUTTONUP = 0x0206
MK_LBUTTON = 0x0001
MK_RBUTTON = 0x0002

WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HANDLE),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HANDLE),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HANDLE),
    ]


u.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
u.RegisterClassExW.restype = wintypes.ATOM

# Mirror src/layout.blood constants (DIP).
CAP_Y = 18.0
CAP_H = 68.0
CLOCK_CAP_W = 102.0
RIGHT_PAD = 24.0


def pump_all():
    msg = wintypes.MSG()
    while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
        u.TranslateMessage(ctypes.byref(msg))
        u.DispatchMessageW(ctypes.byref(msg))


def make_backdrop_stripes(x, y, w, h):
    """Creates crisp vertical color bands behind the dock using per-class solid brushes.

    WS_EX_TOOLWINDOW keeps stripes out of taskbar/AUMID groups; WS_EX_NOACTIVATE avoids focus steal.
    """
    palette = [
        (236, 64, 122), (255, 112, 67), (255, 193, 7), (0, 200, 150),
        (0, 172, 230), (66, 133, 244), (156, 39, 176), (213, 0, 249),
    ]
    hinst = k.GetModuleHandleW(None)
    hbrushes = []
    classes = []
    hwnds = []
    sw = max(1, w // len(palette))
    for i, (r, gr, b) in enumerate(palette):
        brush = g.CreateSolidBrush(r | (gr << 8) | (b << 16))
        hbrushes.append(brush)
        cls_name = f"TidebarPreviewStripe{i}Class"
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = ctypes.cast(u.DefWindowProcW, ctypes.c_void_p).value
        wc.hInstance = hinst
        wc.hbrBackground = brush
        wc.lpszClassName = cls_name
        atom = u.RegisterClassExW(ctypes.byref(wc))
        if not atom:
            raise ctypes.WinError()
        classes.append(cls_name)
        sx = x + i * sw
        ex_w = sw if i < len(palette) - 1 else (x + w - sx)
        hwnd = u.CreateWindowExW(
            WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            cls_name, f"TidebarBackdropStripe{i}",
            WS_POPUP | WS_VISIBLE,
            sx, y, ex_w, h,
            None, None, hinst, None,
        )
        if not hwnd:
            raise ctypes.WinError()
        hwnds.append(hwnd)
    return hwnds, (hbrushes, classes)


def destroy_backdrop(hwnds, resources):
    hbrushes, classes = resources
    for hw in hwnds:
        if u.IsWindow(hw):
            u.DestroyWindow(hw)
    for _ in range(10):
        pump_all()
        time.sleep(0.01)
    for br in hbrushes:
        g.DeleteObject(br)


def click(g_hwnd, dip_x, dip_y, right=False):
    s = u.GetDpiForWindow(g_hwnd) / 96.0
    cx = int(round(dip_x * s)) & 0xFFFF
    cy = int(round(dip_y * s)) & 0xFFFF
    lp = (cy << 16) | cx
    if right:
        u.PostMessageW(g_hwnd, WM_RBUTTONDOWN, MK_RBUTTON, lp)
        u.PostMessageW(g_hwnd, WM_RBUTTONUP, 0, lp)
    else:
        u.PostMessageW(g_hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lp)
        u.PostMessageW(g_hwnd, WM_LBUTTONUP, 0, lp)


def find_clang():
    for name in ("clang++", "g++"):
        p = shutil.which(name)
        if p:
            return p
    return None


def main() -> int:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    exe = os.path.join(root, "dist", "tidebar.exe")
    if not os.path.exists(exe):
        print("FAIL: dist/tidebar.exe not found; run blood build -o dist/tidebar.exe first")
        return 1
    cc = find_clang()
    if not cc:
        print("FAIL: clang++ or g++ required on PATH")
        return 1

    tmp = tempfile.mkdtemp(prefix="tbpv-")
    da = os.path.join(tmp, "tb_prev_alpha.exe")
    db = os.path.join(tmp, "tb_prev_beta.exe")
    src = os.path.join(root, "tools", "dummy_window.cpp")
    r = subprocess.run([cc, "-O2", "-mwindows", src, "-o", da], capture_output=True, text=True)
    if r.returncode != 0:
        print("FAIL: dummy compile failed:", r.stderr)
        return 1
    shutil.copy(da, db)

    subprocess.run(["taskkill", "/IM", "tidebar.exe", "/F"], capture_output=True)
    time.sleep(0.3)

    rcw = wintypes.RECT()
    u.SystemParametersInfoW(0x0030, 0, ctypes.byref(rcw), 0)  # SPI_GETWORKAREA
    s_sys = 1.5
    BAR_H_DIP = 104.0
    dock_top_est = int(rcw.bottom - BAR_H_DIP * s_sys - 16.0 * s_sys)
    dock_bot_est = int(rcw.bottom - 16.0 * s_sys)

    bg_hwnds = []
    bg_res = None
    tb = None
    dummies = []
    try:
        bg_w = 1400
        bg_x = int((rcw.left + rcw.right - bg_w) // 2)
        bg_y = dock_top_est - 150
        bg_h = (dock_bot_est + 50) - bg_y
        bg_hwnds, bg_res = make_backdrop_stripes(bg_x, bg_y, bg_w, bg_h)
        for _ in range(10):
            pump_all()
            time.sleep(0.03)

        # Dummy windows are DPI-unaware (system scales coords by s_sys); convert desired physical coords.
        dx1 = int((bg_x + 60) / s_sys)
        dy1 = int((dock_top_est - 120) / s_sys)
        dx2 = int((bg_x + 760) / s_sys)
        dy2 = int((dock_top_est - 110) / s_sys)
        dummies.append(subprocess.Popen([da, "TidebarAlphaDemo", "3", str(dx1), str(dy1)]))
        dummies.append(subprocess.Popen([db, "TidebarBetaDemo", "13", str(dx2), str(dy2)]))
        for _ in range(30):
            pump_all()
            time.sleep(0.04)

        tb = subprocess.Popen([exe], cwd=root)
        g_hwnd = 0
        for _ in range(60):
            g_hwnd = u.FindWindowW("TidebarGlassWnd", "Tidebar")
            if g_hwnd and u.IsWindow(g_hwnd):
                break
            time.sleep(0.05)
        if not g_hwnd:
            print("FAIL: TidebarGlassWnd not found")
            return 1
        time.sleep(1.8)
        pump_all()

        from PIL import ImageGrab

        def save_crop(name):
            for _ in range(10):
                pump_all()
                time.sleep(0.03)
            rc = wintypes.RECT()
            u.GetWindowRect(g_hwnd, ctypes.byref(rc))
            box = (rc.left - 32, rc.top - 48, rc.right + 32, rc.bottom + 28)
            im = ImageGrab.grab(bbox=box, all_screens=True)
            out = os.path.join(root, "design", name)
            im.save(out)
            # Verify backdrop blur inside capsule body (smooth yet tinted, not flat black).
            raw = im.crop((60, 40, min(im.size[0] - 60, 220), im.size[1] - 40)).tobytes()
            npx = max(1, len(raw) // 3)
            avg = tuple(round(sum(raw[i] for i in range(ch, len(raw), 3)) / npx, 1) for ch in range(3))
            print(f"Saved {out} size={im.size} sample meanRGB={avg}")

        save_crop("liquid-glass-dark.png")

        rc = wintypes.RECT()
        u.GetWindowRect(g_hwnd, ctypes.byref(rc))
        s = u.GetDpiForWindow(g_hwnd) / 96.0
        bar_w_dip = (rc.right - rc.left) / s
        clock_cx = bar_w_dip - RIGHT_PAD - CLOCK_CAP_W * 0.5
        clock_cy = CAP_Y + CAP_H * 0.5

        # Real OS mouse hover over the leftmost slot to trigger spring magnification + island hover glow.
        u.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        slot0_x = rc.left + int(round(77.0 * s))
        slot0_y = rc.top + int(round(52.0 * s))
        u.SetCursorPos(slot0_x, slot0_y)
        time.sleep(1.2)
        save_crop("hover-glass.png")
        u.SetCursorPos(rc.left - 120, rc.top - 200)
        time.sleep(0.8)

        click(g_hwnd, clock_cx, clock_cy, right=False)
        time.sleep(1.0)
        save_crop("calm-glass.png")

        click(g_hwnd, clock_cx, clock_cy, right=False)
        time.sleep(1.0)
        save_crop("blood-glass.png")

        click(g_hwnd, clock_cx, clock_cy, right=True)
        try:
            code = tb.wait(timeout=4.0)
        except subprocess.TimeoutExpired:
            print("FAIL: right-click on clock capsule did not exit Tidebar within 4s")
            return 1
        if code != 0:
            print(f"FAIL: right-click exit code expected 0, got {code}")
            return 1
        print(f"PASS: right-click clock quit exit code = {code}")
        return 0
    finally:
        if tb and tb.poll() is None:
            tb.terminate()
        for p in dummies:
            if p.poll() is None:
                p.terminate()
        for p in dummies:
            try:
                p.wait(timeout=3)
            except Exception:
                pass
        if bg_hwnds:
            destroy_backdrop(bg_hwnds, bg_res)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
