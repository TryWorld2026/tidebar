// PRD-ID: A-11, X-02, A-09
// Monitor enumeration + placement helpers for Tidebar (service tidebar.bridge_mon.Native,
// src/monitor_bridge.blood). Plain C ABI (tb_mon_*), Win32 user32 ONLY: package.blood does
// not link shcore/gdi32 for this, so DPI comes from GetDpiForWindow / GetDpiForSystem.
//
// Enumeration is read-only: tb_mon_refresh() snapshots every monitor from
// EnumDisplayMonitors() into a cached vector sorted deterministically (primary first, then
// left, top, right, bottom) and fills:
//   * rcMonitor / rcWork in physical pixels (the host is PerMonitorV2-aware in comp_host;
//     call after Win.init() so coordinates are physical on mixed-DPI setups);
//   * primary flag from MONITORINFOF_PRIMARY;
//   * scale = GetDpiForWindow(window at the monitor center) -> Tidebar's own window if it is
//     on that monitor -> GetDpiForSystem(); clamped to >= 1.0 (96 DPI = 1.0). Without
//     shcore's GetDpiForMonitor this is exact whenever any visible window sits on the
//     monitor (e.g. the desktop, Explorer, or Tidebar itself) and falls back to the system
//     DPI otherwise; documented in CONTRACT-MONITORS.md.
//
// Exported:
//   int32_t tb_mon_refresh(void)            re-enumerate; returns cached count (0 on none)
//   int32_t tb_mon_count(void)              cached count (0 before refresh)
//   float   tb_mon_x/y/w/h(i)               rcMonitor physical pixels (virtual coords, x may be negative)
//   float   tb_mon_work_x/y/w/h(i)          rcWork physical pixels (taskbar excluded)
//   int32_t tb_mon_is_primary(i)            1 for the primary monitor, else 0
//   float   tb_mon_scale(i)                 DPI scale (1.0 = 96 DPI, 1.25 = 120, 1.5 = 144)
//   int32_t tb_mon_index_for_point(px, py)  cached index of the monitor at screen px, -1 outside
//   int32_t tb_mon_current_index(void)      cached index holding Tidebar's main window center, -1 none
//   int32_t tb_mon_move_window(x, y, w, h)  EXPLICIT host action only: SetWindowPos on
//                                           TidebarGlassWnd + TidebarShadowWnd (physical px);
//                                           never called by the probe; returns 1 ok / 0 fail.
// All out-of-range getters return 0.0f / 0 without touching any pointer or index.
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00 // GetDpiForWindow / GetDpiForSystem (Win10 1607+)
#endif
#ifndef WINVER
#define WINVER 0x0A00
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace {

constexpr wchar_t kTidebarClass[] = L"TidebarGlassWnd";
constexpr wchar_t kTidebarTitle[] = L"Tidebar";
constexpr wchar_t kTidebarShadowClass[] = L"TidebarShadowWnd";

struct MonEntry {
    HMONITOR hmon = nullptr;
    RECT rc{};
    RECT work{};
    bool primary = false;
    float scale = 1.0f;
};

SRWLOCK g_lock = SRWLOCK_INIT;
std::vector<MonEntry> g_mons;

bool rect_has_point(const RECT& r, long x, long y) {
    return x >= r.left && x < r.right && y >= r.top && y < r.bottom;
}

// Per-monitor DPI scale without shcore: ask a visible window sitting on the monitor; then
// Tidebar's own window if it is there; then the system DPI. Never returns < 1.0.
float monitor_scale_for(const RECT& rc) {
    int dpi = 0;
    const POINT c{rc.left + (rc.right - rc.left) / 2, rc.top + (rc.bottom - rc.top) / 2};
    HWND w = WindowFromPoint(c);
    if (w) dpi = static_cast<int>(GetDpiForWindow(w));
    if (dpi <= 0) {
        HWND tb = FindWindowW(kTidebarClass, kTidebarTitle);
        if (tb) {
            RECT wr{};
            if (GetWindowRect(tb, &wr)) {
                const POINT wc{wr.left + (wr.right - wr.left) / 2, wr.top + (wr.bottom - wr.top) / 2};
                if (rect_has_point(rc, wc.x, wc.y)) dpi = static_cast<int>(GetDpiForWindow(tb));
            }
        }
    }
    if (dpi <= 0) dpi = static_cast<int>(GetDpiForSystem());
    if (dpi < 96) dpi = 96;
    return static_cast<float>(dpi) / 96.0f;
}

BOOL CALLBACK enum_proc(HMONITOR hmon, HDC, LPRECT, LPARAM lp) {
    auto* out = reinterpret_cast<std::vector<MonEntry>*>(lp);
    MONITORINFOEXW mi{};
    mi.cbSize = sizeof(mi);
    if (!GetMonitorInfoW(hmon, &mi)) return TRUE;
    MonEntry e{};
    e.hmon = hmon;
    e.rc = mi.rcMonitor;
    e.work = mi.rcWork;
    e.primary = (mi.dwFlags & MONITORINFOF_PRIMARY) != 0;
    e.scale = monitor_scale_for(mi.rcMonitor);
    out->push_back(e);
    return TRUE;
}

bool get_entry(int32_t i, MonEntry* out) {
    if (!out) return false;
    AcquireSRWLockShared(&g_lock);
    const bool ok = i >= 0 && static_cast<size_t>(i) < g_mons.size();
    if (ok) *out = g_mons[static_cast<size_t>(i)];
    ReleaseSRWLockShared(&g_lock);
    return ok;
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_mon_refresh(void) {
    std::vector<MonEntry> list;
    EnumDisplayMonitors(nullptr, nullptr, &enum_proc, reinterpret_cast<LPARAM>(&list));
    std::sort(list.begin(), list.end(), [](const MonEntry& a, const MonEntry& b) {
        if (a.primary != b.primary) return a.primary;
        if (a.rc.left != b.rc.left) return a.rc.left < b.rc.left;
        if (a.rc.top != b.rc.top) return a.rc.top < b.rc.top;
        if (a.rc.right != b.rc.right) return a.rc.right < b.rc.right;
        return a.rc.bottom < b.rc.bottom;
    });
    AcquireSRWLockExclusive(&g_lock);
    g_mons.swap(list);
    const int32_t n = static_cast<int32_t>(g_mons.size());
    ReleaseSRWLockExclusive(&g_lock);
    return n;
}

__declspec(dllexport) int32_t tb_mon_count(void) {
    AcquireSRWLockShared(&g_lock);
    const int32_t n = static_cast<int32_t>(g_mons.size());
    ReleaseSRWLockShared(&g_lock);
    return n;
}

__declspec(dllexport) float tb_mon_x(int32_t i) {
    MonEntry e{};
    return get_entry(i, &e) ? static_cast<float>(e.rc.left) : 0.0f;
}

__declspec(dllexport) float tb_mon_y(int32_t i) {
    MonEntry e{};
    return get_entry(i, &e) ? static_cast<float>(e.rc.top) : 0.0f;
}

__declspec(dllexport) float tb_mon_w(int32_t i) {
    MonEntry e{};
    return get_entry(i, &e) ? static_cast<float>(e.rc.right - e.rc.left) : 0.0f;
}

__declspec(dllexport) float tb_mon_h(int32_t i) {
    MonEntry e{};
    return get_entry(i, &e) ? static_cast<float>(e.rc.bottom - e.rc.top) : 0.0f;
}

__declspec(dllexport) float tb_mon_work_x(int32_t i) {
    MonEntry e{};
    return get_entry(i, &e) ? static_cast<float>(e.work.left) : 0.0f;
}

__declspec(dllexport) float tb_mon_work_y(int32_t i) {
    MonEntry e{};
    return get_entry(i, &e) ? static_cast<float>(e.work.top) : 0.0f;
}

__declspec(dllexport) float tb_mon_work_w(int32_t i) {
    MonEntry e{};
    return get_entry(i, &e) ? static_cast<float>(e.work.right - e.work.left) : 0.0f;
}

__declspec(dllexport) float tb_mon_work_h(int32_t i) {
    MonEntry e{};
    return get_entry(i, &e) ? static_cast<float>(e.work.bottom - e.work.top) : 0.0f;
}

__declspec(dllexport) int32_t tb_mon_is_primary(int32_t i) {
    MonEntry e{};
    return (get_entry(i, &e) && e.primary) ? 1 : 0;
}

__declspec(dllexport) float tb_mon_scale(int32_t i) {
    MonEntry e{};
    return get_entry(i, &e) ? e.scale : 0.0f;
}

__declspec(dllexport) int32_t tb_mon_index_for_point(int32_t px, int32_t py) {
    const POINT pt{px, py};
    HMONITOR hm = MonitorFromPoint(pt, MONITOR_DEFAULTTONULL);
    if (!hm) return -1; // outside the virtual desktop (e.g. far negative coordinates)
    AcquireSRWLockShared(&g_lock);
    int32_t found = -1;
    for (size_t i = 0; i < g_mons.size(); ++i) {
        if (g_mons[i].hmon == hm) {
            found = static_cast<int32_t>(i);
            break;
        }
    }
    if (found < 0) {
        for (size_t i = 0; i < g_mons.size(); ++i) {
            if (rect_has_point(g_mons[i].rc, px, py)) {
                found = static_cast<int32_t>(i);
                break;
            }
        }
    }
    ReleaseSRWLockShared(&g_lock);
    return found;
}

__declspec(dllexport) int32_t tb_mon_current_index(void) {
    HWND tb = FindWindowW(kTidebarClass, kTidebarTitle);
    if (!tb) return -1;
    RECT wr{};
    if (!GetWindowRect(tb, &wr)) return -1;
    return tb_mon_index_for_point(wr.left + (wr.right - wr.left) / 2, wr.top + (wr.bottom - wr.top) / 2);
}

// Explicit host action (A-11 "move to next monitor"): moves Tidebar's own windows to the
// physical-pixel rectangle computed by tidebar.monitor_policy.dock_rect_for_monitor().
// Both the glass window and its shadow companion are moved so the shadow never stays on the
// old monitor; the next comp_host place_windows() call follows MonitorFromWindow(g_hwnd)
// and keeps laying out on the new monitor (WM_DPICHANGED updates the scale on mixed DPI).
__declspec(dllexport) int32_t tb_mon_move_window(float x, float y, float w, float h) {
    if (!(x == x) || !(y == y) || !(w == w) || !(h == h)) return 0; // reject NaN
    if (w < 8.0f || h < 8.0f) return 0;
    HWND tb = FindWindowW(kTidebarClass, kTidebarTitle);
    if (!tb) return 0;
    const LONG lx = static_cast<LONG>(std::lround(x));
    const LONG ly = static_cast<LONG>(std::lround(y));
    const LONG lw = static_cast<LONG>(std::lround(w));
    const LONG lh = static_cast<LONG>(std::lround(h));
    if (lw < 8 || lh < 8) return 0;
    if (!SetWindowPos(tb, HWND_TOPMOST, lx, ly, lw, lh, SWP_NOACTIVATE)) return 0;
    HWND shadow = FindWindowW(kTidebarShadowClass, nullptr);
    if (shadow) SetWindowPos(shadow, tb, lx, ly, lw, lh, SWP_NOACTIVATE);
    return 1;
}

} // extern "C"
