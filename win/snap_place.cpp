// PRD-ID: X-07 (blood-bar window snap: edge/corner/layout drop targets)
// S5e: physical-pixel window placement helper for the snap layout model (src/snap_layout.blood).
//
// Plain C ABI (see src/snap_place_bridge.blood), pure Win32 user32, no native.h:
//   float   tb_sp_dpi_scale(uint64_t hwnd_addr);         // GetDpiForWindow / 96, fallback system DPI
//   float   tb_sp_work_x/y/w/h(uint64_t hwnd_addr);      // monitor rcWork (physical px) of hwnd's monitor
//   float   tb_sp_cursor_x/y(void);                      // GetCursorPos (physical screen px)
//   int32_t tb_sp_place(uint64_t hwnd_addr, float x, float y, float w, float h);
//                                                        // restore if maximized/minimized, then SetWindowPos
//                                                        // with SWP_NOACTIVATE|SWP_NOZORDER; rejects w/h < 40
//   int32_t tb_sp_rect(uint64_t hwnd_addr, uint8_t* out, size_t cap);
//                                                        // GetWindowRect -> 16 bytes LE float x,y,w,h
//
// Units: everything is PHYSICAL pixels (GetMonitorInfoW rcWork / GetCursorPos / SetWindowPos).
// The snap layout model (zone_at / rect_for_zone / fill_rects) consumes these directly; callers
// that hold DIP coordinates convert with `px = dip * tb_sp_dpi_scale(hwnd)`.
// No focus is stolen: placement never activates the window.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

#include <cstdint>
#include <cstddef>
#include <cstring>

namespace {

// Per-monitor DPI of a window; falls back to the system DPI (user32 only, no gdi32 needed).
float dpi_scale_for(HWND hwnd) {
    UINT dpi = 0;
    if (hwnd) dpi = GetDpiForWindow(hwnd);
    if (dpi == 0) dpi = GetDpiForSystem();
    if (dpi == 0 || dpi < 48 || dpi > 960) dpi = 96;
    return static_cast<float>(dpi) / 96.0f;
}

// rcWork of the monitor under hwnd (or the primary monitor for hwnd == 0).
RECT work_rect_for(HWND hwnd) {
    HMONITOR mon = nullptr;
    if (hwnd) {
        mon = MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST);
    } else {
        POINT origin{0, 0};
        mon = MonitorFromPoint(origin, MONITOR_DEFAULTTOPRIMARY);
    }
    MONITORINFO mi{};
    mi.cbSize = sizeof(mi);
    if (mon && GetMonitorInfoW(mon, &mi)) return mi.rcWork;
    RECT fallback{};
    if (SystemParametersInfoW(SPI_GETWORKAREA, 0, &fallback, 0)) return fallback;
    fallback.left = 0;
    fallback.top = 0;
    fallback.right = GetSystemMetrics(SM_CXSCREEN);
    fallback.bottom = GetSystemMetrics(SM_CYSCREEN);
    return fallback;
}

int round_px(float v) {
    if (v >= 0.0f) return static_cast<int>(v + 0.5f);
    return static_cast<int>(v - 0.5f);
}

bool finite4(float a, float b, float c, float d) {
    // NaN fails the self-equality test; that plus a generous magnitude cap keeps garbage out
    // of SetWindowPos without pulling in <cmath>.
    if (a != a || b != b || c != c || d != d) return false;
    const float lim = 1000000.0f;
    if (a < -lim || a > lim || b < -lim || b > lim) return false;
    if (c < 0.0f || c > lim || d < 0.0f || d > lim) return false;
    return true;
}

} // namespace

extern "C" {

__declspec(dllexport) float tb_sp_dpi_scale(uint64_t hwnd_addr) {
    HWND hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_addr));
    if (hwnd && !IsWindow(hwnd)) hwnd = nullptr;
    return dpi_scale_for(hwnd);
}

__declspec(dllexport) float tb_sp_work_x(uint64_t hwnd_addr) {
    HWND hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_addr));
    if (hwnd && !IsWindow(hwnd)) hwnd = nullptr;
    return static_cast<float>(work_rect_for(hwnd).left);
}

__declspec(dllexport) float tb_sp_work_y(uint64_t hwnd_addr) {
    HWND hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_addr));
    if (hwnd && !IsWindow(hwnd)) hwnd = nullptr;
    return static_cast<float>(work_rect_for(hwnd).top);
}

__declspec(dllexport) float tb_sp_work_w(uint64_t hwnd_addr) {
    HWND hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_addr));
    if (hwnd && !IsWindow(hwnd)) hwnd = nullptr;
    const RECT r = work_rect_for(hwnd);
    return static_cast<float>(r.right - r.left);
}

__declspec(dllexport) float tb_sp_work_h(uint64_t hwnd_addr) {
    HWND hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_addr));
    if (hwnd && !IsWindow(hwnd)) hwnd = nullptr;
    const RECT r = work_rect_for(hwnd);
    return static_cast<float>(r.bottom - r.top);
}

__declspec(dllexport) float tb_sp_cursor_x() {
    POINT pt{};
    if (!GetCursorPos(&pt)) return 0.0f;
    return static_cast<float>(pt.x);
}

__declspec(dllexport) float tb_sp_cursor_y() {
    POINT pt{};
    if (!GetCursorPos(&pt)) return 0.0f;
    return static_cast<float>(pt.y);
}

__declspec(dllexport) int32_t tb_sp_place(uint64_t hwnd_addr, float x, float y, float w, float h) {
    HWND hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_addr));
    if (!hwnd || !IsWindow(hwnd)) return 0;
    if (!finite4(x, y, w, h)) return 0;
    if (w < 40.0f || h < 40.0f) return 0;
    // Snap targets always lay out a normal (restored) window; restoring first also clears the
    // WS_MAXIMIZE/WS_MINIMIZE state that SetWindowPos alone would leave in place.
    if (IsZoomed(hwnd) || IsIconic(hwnd)) {
        ShowWindow(hwnd, SW_RESTORE);
    }
    const BOOL ok = SetWindowPos(hwnd, nullptr, round_px(x), round_px(y), round_px(w), round_px(h),
                                 SWP_NOACTIVATE | SWP_NOZORDER);
    return ok ? 1 : 0;
}

__declspec(dllexport) int32_t tb_sp_rect(uint64_t hwnd_addr, uint8_t* out, size_t cap) {
    if (!out || cap < 16) return 0;
    HWND hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_addr));
    if (!hwnd || !IsWindow(hwnd)) return 0;
    RECT r{};
    if (!GetWindowRect(hwnd, &r)) return 0;
    float v[4];
    v[0] = static_cast<float>(r.left);
    v[1] = static_cast<float>(r.top);
    v[2] = static_cast<float>(r.right - r.left);
    v[3] = static_cast<float>(r.bottom - r.top);
    std::memcpy(out, v, 16);
    return 1;
}

} // extern "C"
