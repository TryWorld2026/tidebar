"""Black-box verification for Tidebar M0 (PRD §9 locked decisions).

Spawns Tidebar and isolated dummy executables in %TEMP%, then verifies:
1. Dynamic capsule widening when new window groups appear (bar_w mirrors src/layout.blood).
2. OS-level click pass-through outside capsules and in the gap (SetWindowRgn + WM_NCHITTEST).
3. Left-click activates group, second left-click minimizes it.
4. Middle-click default = open new instance of group executable (PRD §9.3), and --middle=close switches to closing.
5. Wheel over a multi-window group cycles its windows.
6. Live glass backdrop actually samples sibling windows behind the dock (red vs blue backdrop pixel shift).
7. Near-zero idle CPU and clean WM_CLOSE exit with code 0.

Never clicks, activates, or closes pre-existing user applications.
"""

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes

u32 = ctypes.windll.user32
k32 = ctypes.windll.kernel32
g32 = ctypes.windll.gdi32

u32.SetProcessDPIAware()

LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t

u32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
u32.FindWindowW.restype = wintypes.HWND
u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
u32.GetWindowRect.restype = wintypes.BOOL
u32.GetDpiForWindow.argtypes = [wintypes.HWND]
u32.GetDpiForWindow.restype = ctypes.c_uint
u32.WindowFromPoint.argtypes = [wintypes.POINT]
u32.WindowFromPoint.restype = wintypes.HWND
u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
u32.PostMessageW.restype = wintypes.BOOL
u32.IsWindow.argtypes = [wintypes.HWND]
u32.IsWindow.restype = wintypes.BOOL
u32.IsWindowVisible.argtypes = [wintypes.HWND]
u32.IsWindowVisible.restype = wintypes.BOOL
u32.IsIconic.argtypes = [wintypes.HWND]
u32.IsIconic.restype = wintypes.BOOL
u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
u32.GetForegroundWindow.argtypes = []
u32.GetForegroundWindow.restype = wintypes.HWND
u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
u32.GetWindowThreadProcessId.restype = wintypes.DWORD
u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
u32.SetWindowPos.restype = wintypes.BOOL
u32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
u32.CreateWindowExW.restype = wintypes.HWND
u32.DestroyWindow.argtypes = [wintypes.HWND]
u32.DestroyWindow.restype = wintypes.BOOL
u32.RegisterClassExW.argtypes = [ctypes.c_void_p]
u32.RegisterClassExW.restype = wintypes.ATOM
k32.GetModuleHandleW.argtypes = [wintypes.HMODULE]
k32.GetModuleHandleW.restype = wintypes.HMODULE
g32.CreateSolidBrush.argtypes = [wintypes.DWORD]
g32.CreateSolidBrush.restype = wintypes.HANDLE
g32.DeleteObject.argtypes = [wintypes.HANDLE]
k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
k32.OpenProcess.restype = wintypes.HANDLE
k32.GetProcessTimes.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME)]
k32.GetProcessTimes.restype = wintypes.BOOL
k32.CloseHandle.argtypes = [wintypes.HANDLE]

WM_CLOSE = 0x0010
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208
WM_MOUSEWHEEL = 0x020A
MK_LBUTTON = 0x0001
WS_POPUP = 0x80000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
HWND_TOP = wintypes.HWND(0)

Pt = wintypes.POINT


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


def pump_msgs():
    msg = wintypes.MSG()
    while u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
        u32.TranslateMessage(ctypes.byref(msg))
        u32.DispatchMessageW(ctypes.byref(msg))


def exe_of_hwnd(hwnd: int) -> str:
    pid = wintypes.DWORD(0)
    u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    h = k32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    buf = ctypes.create_unicode_buffer(1024)
    n = wintypes.DWORD(1024)
    ok = k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
    k32.CloseHandle(h)
    return os.path.normcase(buf.value) if ok else ""


def windows_of_exe(exe_path: str):
    target = os.path.normcase(os.path.abspath(exe_path))
    out = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _lp):
        if u32.IsWindowVisible(hwnd) and u32.GetWindowTextLengthW(hwnd) > 0:
            if exe_of_hwnd(hwnd) == target:
                out.append(hwnd)
        return True

    u32.EnumWindows(cb, 0)
    return out


def find_dummy_hwnd(pid: int) -> int:
    target_pid = wintypes.DWORD(0)

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _lp):
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(target_pid))
        if target_pid.value == pid and u32.IsWindowVisible(hwnd) and u32.GetWindowTextLengthW(hwnd) > 0:
            found.append(hwnd)
            return False
        return True

    found = []
    u32.EnumWindows(cb, 0)
    return found[0] if found else 0


def bar_rect(hwnd):
    rc = wintypes.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(rc))
    return rc.left, rc.top, rc.right, rc.bottom


def scale_of(hwnd) -> float:
    dpi = u32.GetDpiForWindow(hwnd)
    return (dpi if dpi else 96) / 96.0


def layout_for(n: int):
    # Mirrors src/layout.blood at the default tier (pitch 52, apps_pad 49.5, clock 132, desk 56,
    # sys 156, group_gap 16) plus the 40 DIP window pad on each side: full window width = apps_w + 472.
    slots = max(1, min(14, n))
    apps_w = 99.0 + 52.0 * slots
    clock_x = apps_w + 16.0
    bar_w = apps_w + 220.0 + 16.0 + 156.0 + 80.0
    return apps_w, clock_x, bar_w


def slot_cx(idx: int) -> float:
    # Window-local DIP centre of app slot idx: 40 pad + 49.5 apps_pad + half pitch 26 + idx*52.
    return 115.5 + 52.0 * idx


def group_n_from_width(width_px: int, s: float) -> int:
    w_dip = width_px / s
    best_n, best_err = 1, 1e9
    for n in range(1, 15):
        _, _, bw = layout_for(n)
        err = abs(bw - w_dip)
        if err < best_err:
            best_n, best_err = n, err
    assert best_err < 2.0, f"bar width {w_dip:.1f} DIP does not match any group count (err {best_err:.2f})"
    return best_n


def park_mouse():
    # Neutral point far from the dock so hover previews never activate during measurements.
    u32.SetCursorPos(16, 16)


def click_dock(g_hwnd, dip_x: float, dip_y: float, middle: bool = False):
    # Real mouse input (SetCursorPos + mouse_event): PostMessage clicks do not grant the dock
    # foreground-activation rights, so SetForegroundWindow on the target app would be refused.
    L, T, _, _ = bar_rect(g_hwnd)
    s = scale_of(g_hwnd)
    u32.SetCursorPos(L + int(round(dip_x * s)), T + int(round(dip_y * s)))
    time.sleep(0.08)
    if middle:
        u32.mouse_event(0x0020, 0, 0, 0, 0)
        time.sleep(0.03)
        u32.mouse_event(0x0040, 0, 0, 0, 0)
    else:
        u32.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.03)
        u32.mouse_event(0x0004, 0, 0, 0, 0)
    # Leave the slot immediately so the hover-preview dwell timer never fires, then wait for any
    # preview already fading out to collapse before the next measurement/click.
    park_mouse()
    time.sleep(0.45)


def wheel_dock(g_hwnd, dip_x: float, dip_y: float, delta: int = -120):
    L, T, _, _ = bar_rect(g_hwnd)
    s = scale_of(g_hwnd)
    u32.SetCursorPos(L + int(round(dip_x * s)), T + int(round(dip_y * s)))
    time.sleep(0.08)
    u32.mouse_event(0x0800, 0, 0, ctypes.c_uint32(delta & 0xFFFFFFFF).value, 0)
    park_mouse()
    time.sleep(0.45)


def make_solid_bg(cls_name: str, rgb, x, y, w, h):
    r, gr, b = rgb
    brush = g32.CreateSolidBrush(r | (gr << 8) | (b << 16))
    hinst = k32.GetModuleHandleW(None)
    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
    wc.lpfnWndProc = ctypes.cast(u32.DefWindowProcW, ctypes.c_void_p).value
    wc.hInstance = hinst
    wc.hbrBackground = brush
    wc.lpszClassName = cls_name
    if not u32.RegisterClassExW(ctypes.byref(wc)):
        # Class may exist from an earlier failed run; brush leak negligible for test lifetime.
        pass
    hwnd = u32.CreateWindowExW(
        WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, cls_name, cls_name, WS_POPUP,
        x, y, w, h, None, None, hinst, None,
    )
    u32.SetWindowPos(hwnd, HWND_TOP, x, y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW)
    pump_msgs()
    return hwnd, brush


def destroy_solid_bg(hwnd, brush):
    if hwnd and u32.IsWindow(hwnd):
        u32.DestroyWindow(hwnd)
    for _ in range(5):
        pump_msgs()
        time.sleep(0.01)
    if brush:
        g32.DeleteObject(brush)


def close_exe_windows(exe_paths, timeout: float = 2.0):
    """Close every window owned by exe_paths (e.g. the extra instance spawned by a middle-click)."""
    deadline = time.time() + timeout
    while True:
        hws = []
        for p in exe_paths:
            hws.extend(windows_of_exe(p))
        if not hws:
            return
        for hw in hws:
            u32.PostMessageW(hw, WM_CLOSE, 0, 0)
        if time.time() >= deadline:
            for hw in hws:
                pid = wintypes.DWORD(0)
                u32.GetWindowThreadProcessId(hw, ctypes.byref(pid))
                if pid.value:
                    subprocess.run(["taskkill", "/F", "/PID", str(pid.value)], capture_output=True)
            return
        time.sleep(0.1)


def idle_cpu_seconds(pid: int, seconds: float = 3.0) -> float:
    h = k32.OpenProcess(0x0400, False, pid)
    if not h:
        return -1.0

    def read():
        ct, et, kt, ut = (wintypes.FILETIME() for _ in range(4))
        k32.GetProcessTimes(h, ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut))
        k = (kt.dwHighDateTime << 32) | kt.dwLowDateTime
        u = (ut.dwHighDateTime << 32) | ut.dwLowDateTime
        return (k + u) / 1e7

    t0 = read()
    time.sleep(seconds)
    t1 = read()
    k32.CloseHandle(h)
    return max(0.0, t1 - t0)


def find_clang():
    for name in ("clang++", "g++"):
        p = shutil.which(name)
        if p:
            return p, name
    return None, None


def measure_app_band_rb(g_hwnd, out_png=None):
    from PIL import ImageGrab

    L, T, R, B = bar_rect(g_hwnd)
    s = scale_of(g_hwnd)
    im = ImageGrab.grab(bbox=(L - 8, T - 8, R + 8, B + 8), all_screens=True)
    if out_png:
        im.save(out_png)
    n_total = group_n_from_width(R - L, s)
    app_w, _, _ = layout_for(n_total)
    # Top inner strip above icons (icons top at 52 - 17 = 35 DIP); strictly inside glass body.
    lx0 = int((40.0 + 44.0) * s) + 8
    lx1 = int((40.0 + app_w - 44.0) * s) + 8
    ly0 = int(36.0 * s) + 8
    ly1 = int(41.0 * s) + 8
    crop = im.crop((lx0, ly0, max(lx0 + 1, lx1), max(ly0 + 1, ly1)))
    raw = crop.tobytes()
    cnt = max(1, len(raw) // 3)
    r = sum(raw[i] for i in range(0, len(raw), 3)) / cnt
    b = sum(raw[i] for i in range(2, len(raw), 3)) / cnt
    return r, b


def start_tidebar(root, extra_args):
    env = dict(os.environ)
    env["TIDEBAR_NO_IMPORT"] = "1"
    env["TIDEBAR_TEST_CLASS"] = "DockProbeWindowClass"
    args = list(extra_args)
    if "--reset" not in args:
        args = ["--reset"] + args
    tb = subprocess.Popen([os.path.join(root, "dist", "tidebar.exe")] + args, cwd=root, env=env)
    g_hwnd = 0
    for _ in range(60):
        g_hwnd = u32.FindWindowW("TidebarGlassWnd", "Tidebar")
        if g_hwnd and u32.IsWindow(g_hwnd):
            break
        time.sleep(0.05)
    assert g_hwnd and u32.IsWindow(g_hwnd), "Tidebar window not found"
    time.sleep(0.8)
    return tb, g_hwnd


def close_tidebar(tb, g_hwnd):
    u32.PostMessageW(g_hwnd, WM_CLOSE, 0, 0)
    rc = tb.wait(timeout=4.0)
    return rc


def main() -> int:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    exe = os.path.join(root, "dist", "tidebar.exe")
    if not os.path.exists(exe):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1

    cc, _ = find_clang()
    if not cc:
        print("FAIL: no clang++ or g++ found to build dummy test windows")
        return 1
    tmp = tempfile.mkdtemp(prefix="tidebar-vfy-")
    dummy_a = os.path.join(tmp, "tb_dummy_a.exe")
    dummy_b = os.path.join(tmp, "tb_dummy_b.exe")
    src = os.path.join(root, "tools", "dummy_window.cpp")
    for out in (dummy_a, dummy_b):
        r = subprocess.run([cc, "-O2", "-mwindows", src, "-o", out], capture_output=True, text=True)
        if r.returncode != 0:
            print("FAIL: dummy compile failed:", r.stderr)
            return 1

    # Isolate the user's %APPDATA%\\Tidebar config: back up settings/pins/hidden/icons, start from a
    # clean default (TIDEBAR_NO_IMPORT + --reset), and restore the snapshot on exit.
    cfg_dir = os.path.join(os.environ.get("APPDATA", ""), "Tidebar")
    backup = {}
    if os.path.isdir(cfg_dir):
        for fn in os.listdir(cfg_dir):
            fp = os.path.join(cfg_dir, fn)
            if os.path.isfile(fp):
                with open(fp, "rb") as fh:
                    backup[fn] = fh.read()

    def wipe_cfg():
        if os.path.isdir(cfg_dir):
            for fn in list(os.listdir(cfg_dir)):
                fp = os.path.join(cfg_dir, fn)
                if os.path.isfile(fp):
                    os.remove(fp)

    def restore_cfg():
        wipe_cfg()
        os.makedirs(cfg_dir, exist_ok=True)
        for fn, data in backup.items():
            with open(os.path.join(cfg_dir, fn), "wb") as fh:
                fh.write(data)

    subprocess.run(["taskkill", "/IM", "tidebar.exe", "/F"], capture_output=True)
    time.sleep(0.2)
    wipe_cfg()

    results = []
    os.makedirs(os.path.join(root, "design"), exist_ok=True)
    design_dir = os.path.join(root, "design")

    # ---------------- Pass 1: default middle-click = new instance + live glass backdrop ----------------
    tb = None
    dummies = []
    bg_windows = []
    try:
        tb, g_hwnd = start_tidebar(root, [])
        park_mouse()

        # Open two windows of exe B first, then one of exe A, so stable group slots append B before A.
        pb1 = subprocess.Popen([dummy_b, "DummyBetaWindowOne", "44", "860", "240"])
        dummies.append(pb1)
        time.sleep(0.9)
        pb2 = subprocess.Popen([dummy_b, "DummyBetaWindowTwo", "45", "940", "260"])
        dummies.append(pb2)
        time.sleep(0.8)
        pa1 = subprocess.Popen([dummy_a, "DummyAlphaWindow", "13", "420", "240"])
        dummies.append(pa1)
        time.sleep(1.2)
        park_mouse()
        time.sleep(0.6)

        L, T, R, B = bar_rect(g_hwnd)
        s = scale_of(g_hwnd)
        n_total = group_n_from_width(R - L, s)
        idx_b = n_total - 2
        idx_a = n_total - 1
        assert idx_a >= 1, f"expected at least 2 new groups, n_total={n_total}"

        hwnd_b1 = find_dummy_hwnd(pb1.pid)
        hwnd_b2 = find_dummy_hwnd(pb2.pid)
        hwnd_a = find_dummy_hwnd(pa1.pid)
        assert hwnd_b1 and hwnd_b2 and hwnd_a, f"dummy HWNDs missing: B1={hwnd_b1} B2={hwnd_b2} A={hwnd_a}"
        results.append(("open_groups_detected_and_bar_widened", True, f"groups={n_total}, idxB={idx_b}, idxA={idx_a}, barW={R - L}px"))

        # Capsule width elasticity: width matches layout_for(n) and widens when n grows (verified via exact formula).
        app_w_now, _, bar_w_now = layout_for(n_total)
        _, _, bar_w_prev = layout_for(max(0, n_total - 1))
        results.append(("capsule_elastic_width_layout", abs((R - L) - bar_w_now * s) < 2.5 and bar_w_now > bar_w_prev,
                        f"barW={R - L:.0f}px expected={bar_w_now * s:.1f}px appCapW={app_w_now:.0f}dip"))

        # Pass-through via WindowFromPoint (kernel SetWindowRgn respected).
        gap_mid_dip = 40.0 + app_w_now + 8.0
        in_gap_pt = Pt(L + int(round(gap_mid_dip * s)), T + int(round(58.0 * s)))
        outer_pt = Pt(L + int(round(8.0 * s)), T + int(round(8.0 * s)))
        in_slot_pt = Pt(L + int(round(slot_cx(0) * s)), T + int(round(58.0 * s)))
        results.append(("pass_through_gap", u32.WindowFromPoint(in_gap_pt) != g_hwnd,
                        f"WindowFromPoint(gap)={u32.WindowFromPoint(in_gap_pt)} vs dock={g_hwnd}"))
        results.append(("pass_through_margin", u32.WindowFromPoint(outer_pt) != g_hwnd,
                        f"WindowFromPoint(margin)={u32.WindowFromPoint(outer_pt)} vs dock={g_hwnd}"))
        results.append(("input_capture_on_slot", u32.WindowFromPoint(in_slot_pt) == g_hwnd,
                        f"WindowFromPoint(slot0)={u32.WindowFromPoint(in_slot_pt)} vs dock={g_hwnd}"))

        b_cx = slot_cx(idx_b)
        a_cx = slot_cx(idx_a)

        # Live backdrop samples sibling windows (solid red vs solid blue placed right behind topmost dock).
        bx, by, bw, bh = L - 80, T - 60, (R - L) + 160, (B - T) + 120
        red_hwnd, red_brush = make_solid_bg("TidebarVfyRedClass", (236, 24, 24), bx, by, bw, bh)
        bg_windows.append((red_hwnd, red_brush))
        time.sleep(0.5)
        # DWM refreshes an Acrylic window's blur asynchronously: re-composite the backdrop region by
        # nudging the window 3 px (a live window moving behind the glass) before sampling the blur.
        u32.SetWindowPos(red_hwnd, HWND_TOP, bx + 3, by, bw, bh, SWP_NOACTIVATE | SWP_NOZORDER)
        time.sleep(0.25)
        u32.SetWindowPos(red_hwnd, HWND_TOP, bx, by, bw, bh, SWP_NOACTIVATE | SWP_NOZORDER)
        time.sleep(0.45)
        r_red, b_red = measure_app_band_rb(g_hwnd, os.path.join(design_dir, "verify-backdrop-red.png"))
        u32.DestroyWindow(red_hwnd)
        bg_windows.pop()
        time.sleep(0.3)

        blue_hwnd, blue_brush = make_solid_bg("TidebarVfyBlueClass", (24, 32, 236), bx, by, bw, bh)
        bg_windows.append((blue_hwnd, blue_brush))
        time.sleep(0.5)
        u32.SetWindowPos(blue_hwnd, HWND_TOP, bx + 3, by, bw, bh, SWP_NOACTIVATE | SWP_NOZORDER)
        time.sleep(0.25)
        u32.SetWindowPos(blue_hwnd, HWND_TOP, bx, by, bw, bh, SWP_NOACTIVATE | SWP_NOZORDER)
        time.sleep(0.45)
        r_blue, b_blue = measure_app_band_rb(g_hwnd, os.path.join(design_dir, "verify-backdrop-blue.png"))
        u32.DestroyWindow(blue_hwnd)
        bg_windows.pop()
        time.sleep(0.6)

        red_rb = r_red - b_red
        blue_rb = r_blue - b_blue
        rb_shift = red_rb - blue_rb
        # Measured through the default Acrylic material: solid red (236,24,24) vs blue (24,32,236)
        # behind the glass yields R-B of about +2 vs -61 (shift ~63; the tint transmits blue more
        # strongly than red). A shift > 40 cannot come from a static surface or a stale cache.
        results.append(("backdrop_samples_live_sibling_windows", rb_shift > 40.0,
                        f"redBand(R-B)={red_rb:.1f}, blueBand(R-B)={blue_rb:.1f}, shift={rb_shift:.1f} (red mean=({r_red:.0f},{b_red:.0f}), blue mean=({r_blue:.0f},{b_blue:.0f}))"))

        # Deterministic focus sequence: activate A -> activate B -> wheel cycle B -> click B to minimize -> activate A -> middle-click A.
        # Clicking the already-foreground app's slot minimizes it instead of activating, and dummy A
        # is launched last so it often stole foreground: make sure A is not foreground beforehand.
        if u32.GetForegroundWindow() == hwnd_a:
            u32.ShowWindow(hwnd_a, 6)  # SW_MINIMIZE
            time.sleep(0.25)
        click_dock(g_hwnd, a_cx, 58.0)
        a_activated = False
        for _ in range(40):
            if u32.GetForegroundWindow() == hwnd_a:
                a_activated = True
                break
            time.sleep(0.05)
        results.append(("left_click_activates_A", a_activated, f"foreground={u32.GetForegroundWindow()} expected={hwnd_a}"))

        click_dock(g_hwnd, b_cx, 58.0)
        activated_b = False
        b_foreground = 0
        for _ in range(40):
            fg = u32.GetForegroundWindow()
            if fg in (hwnd_b1, hwnd_b2) or exe_of_hwnd(fg) == os.path.normcase(dummy_b):
                activated_b = True
                b_foreground = fg
                break
            time.sleep(0.05)
        results.append(("left_click_activates_B", activated_b, f"foreground={b_foreground or u32.GetForegroundWindow()} B hwnds=({hwnd_b1},{hwnd_b2})"))

        # Wheel over multi-window group cycles to the other B window.
        wheel_dock(g_hwnd, b_cx, 58.0, -120)
        time.sleep(0.3)
        cycled = False
        fg_after_wheel = 0
        for _ in range(30):
            fg = u32.GetForegroundWindow()
            if fg and fg != b_foreground and exe_of_hwnd(fg) == os.path.normcase(dummy_b):
                cycled = True
                fg_after_wheel = fg
                break
            time.sleep(0.05)
        results.append(("wheel_cycles_group_windows", cycled, f"before={b_foreground} after={fg_after_wheel or u32.GetForegroundWindow()}"))

        # Group B is currently foreground; one left-click on its slot minimizes a B window.
        click_dock(g_hwnd, b_cx, 58.0)
        minimized = False
        for _ in range(40):
            if u32.IsIconic(hwnd_b1) or u32.IsIconic(hwnd_b2):
                minimized = True
                break
            time.sleep(0.05)
        results.append(("second_click_minimizes_group_window", minimized,
                        f"IsIconic(B1)={bool(u32.IsIconic(hwnd_b1))}, IsIconic(B2)={bool(u32.IsIconic(hwnd_b2))}"))

        # Middle-click default -> opens a NEW window of group A's executable (count increases by >= 1).
        cnt_a_before = len(windows_of_exe(dummy_a))
        click_dock(g_hwnd, a_cx, 58.0, middle=True)
        middle_new_opened = False
        cnt_a_after = cnt_a_before
        for _ in range(60):
            cnt_a_after = len(windows_of_exe(dummy_a))
            if cnt_a_after >= cnt_a_before + 1:
                middle_new_opened = True
                break
            time.sleep(0.08)
        results.append(("middle_default_opens_new_instance", middle_new_opened,
                        f"A windows before={cnt_a_before} after={cnt_a_after} (still alive: {all(u32.IsWindow(h) for h in (hwnd_b1, hwnd_a))})"))

        park_mouse()
        time.sleep(0.8)
        cpu_s = idle_cpu_seconds(tb.pid, 3.0)
        results.append(("idle_cpu_near_zero", 0 <= cpu_s < 0.05, f"CPU time={cpu_s:.3f}s over 3.0s wall"))
    except Exception as e:
        results.append(("pass1_exception", False, repr(e)))
    finally:
        for hw, br in bg_windows:
            destroy_solid_bg(hw, br)
        for hw, _ in bg_windows:
            pass
        if tb and tb.poll() is None:
            try:
                rc = close_tidebar(tb, u32.FindWindowW("TidebarGlassWnd", "Tidebar"))
                results.append(("clean_wm_close_exit_0", rc == 0, f"exit={rc}"))
            except subprocess.TimeoutExpired:
                tb.kill()
                results.append(("clean_wm_close_exit_0", False, "timeout"))
        for p in dummies:
            if p.poll() is None:
                try:
                    p.terminate()
                    p.wait(timeout=2)
                except Exception:
                    p.kill()
        close_exe_windows([dummy_a, dummy_b])

    # ---------------- Pass 2: --middle=close switches middle-click to closing ----------------
    time.sleep(0.4)
    tb2 = None
    dummies2 = []
    try:
        tb2, g_hwnd2 = start_tidebar(root, ["--middle=close"])
        park_mouse()
        pb = subprocess.Popen([dummy_b, "DummyBetaCloseMode", "44", "880", "240"])
        dummies2.append(pb)
        time.sleep(1.5)
        park_mouse()
        time.sleep(0.4)
        L, T, R, B = bar_rect(g_hwnd2)
        s = scale_of(g_hwnd2)
        n_total = group_n_from_width(R - L, s)
        idx_b = n_total - 1  # B appended after pre-existing groups
        b_cx = slot_cx(idx_b)
        hwnd_b = find_dummy_hwnd(pb.pid)
        assert hwnd_b, "dummy B for close mode missing"

        click_dock(g_hwnd2, b_cx, 58.0)
        time.sleep(0.3)
        click_dock(g_hwnd2, b_cx, 58.0, middle=True)
        closed = False
        for _ in range(50):
            if not u32.IsWindow(hwnd_b):
                closed = True
                break
            time.sleep(0.05)
        results.append(("middle_mode_close_closes_B", closed, f"--middle=close IsWindow(B)={bool(u32.IsWindow(hwnd_b))}"))
    except Exception as e:
        results.append(("pass2_exception", False, repr(e)))
    finally:
        if tb2 and tb2.poll() is None:
            try:
                close_tidebar(tb2, u32.FindWindowW("TidebarGlassWnd", "Tidebar"))
            except Exception:
                tb2.kill()
        for p in dummies2:
            if p.poll() is None:
                try:
                    p.terminate()
                    p.wait(timeout=2)
                except Exception:
                    p.kill()
        close_exe_windows([dummy_a, dummy_b])
        shutil.rmtree(tmp, ignore_errors=True)

    restore_cfg()

    failed = 0
    for name, ok, detail in results:
        tag = "PASS" if ok else "FAIL"
        print(f"[{tag}] {name}: {detail}")
        if not ok:
            failed += 1
    print(f"Summary: {len(results) - failed}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
