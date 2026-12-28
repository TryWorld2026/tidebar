// PRD-ID: A-01, A-04
#include "native.h"
#include "ffi_ring.h"
#include <windowsx.h>
#include <ctime>

#include <cmath>

namespace {
TbEventRing g_ring;
bool g_tracking_leave = false;
ULONGLONG g_last_tick = 0;
}

namespace tbhost {

void push_event(int32_t kind, float x, float y, int32_t wheel) {
    g_ring.push(kind, x, y, wheel);
}

void push_event_pad(int32_t kind, float x, float y, int32_t wheel, int32_t pad) {
    g_ring.push(kind, x, y, wheel, pad);
}

} // namespace tbhost

namespace tbinput {

// Translate Win32 mouse messages into fixed POD ring events in client DIPs.
// Returns true when msg was a dock-relevant mouse message.
bool handle_mouse(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp, float scale, int64_t now_ms) {
    if (scale <= 0.0f) scale = 1.0f;

    auto dip_x = [&](LPARAM l) -> float { return static_cast<float>(GET_X_LPARAM(l)) / scale; };
    auto dip_y = [&](LPARAM l) -> float { return static_cast<float>(GET_Y_LPARAM(l)) / scale; };

    switch (msg) {
        case WM_LBUTTONDOWN: {
            int32_t idown = 0;
            SetCursor(LoadCursorW(nullptr, MAKEINTRESOURCEW(32512)));
            SetCapture(hwnd); // keep receiving WM_MOUSEMOVE outside the window while dragging
            tbhost::push_event(1, dip_x(lp), dip_y(lp), 0);
            (void)idown;
            return true;
        }
        case WM_LBUTTONUP:
            if (GetCapture() == hwnd) ReleaseCapture();
            tbhost::push_event(2, dip_x(lp), dip_y(lp), 0);
            return true;
        case WM_MBUTTONUP:
            tbhost::push_event(6, dip_x(lp), dip_y(lp), 0);
            return true;
        case WM_RBUTTONUP:
            tbhost::push_event(7, dip_x(lp), dip_y(lp), 0);
            return true;
        case WM_MOUSEMOVE: {
            if (!g_tracking_leave) {
                TRACKMOUSEEVENT tme{};
                tme.cbSize = sizeof(tme);
                tme.dwFlags = TME_LEAVE;
                tme.hwndTrack = hwnd;
                if (TrackMouseEvent(&tme)) g_tracking_leave = true;
            }
            tbhost::push_event(3, dip_x(lp), dip_y(lp), 0);
            return true;
        }
        case WM_MOUSELEAVE:
            g_tracking_leave = false;
            tbhost::push_event(4, -1000.0f, -1000.0f, 0);
            return true;
        case WM_MOUSEWHEEL: {
            POINT pt{GET_X_LPARAM(lp), GET_Y_LPARAM(lp)};
            ScreenToClient(hwnd, &pt);
            int wheel = GET_WHEEL_DELTA_WPARAM(wp);
            tbhost::push_event(5, static_cast<float>(pt.x) / scale, static_cast<float>(pt.y) / scale, wheel);
            return true;
        }
        default:
            return false;
    }
}

// Rounded-rectangle hit test for WM_NCHITTEST (physical DIP coordinates inside client area).
bool in_round_rect(float x, float y, float rx, float ry, float rw, float rh, float rr) {
    if (rw <= 0.0f || rh <= 0.0f) return false;
    if (x < rx || x > rx + rw || y < ry || y > ry + rh) return false;
    float r = rr < rw * 0.5f ? rr : rw * 0.5f;
    if (r > rh * 0.5f) r = rh * 0.5f;
    float ix0 = rx + r, ix1 = rx + rw - r;
    float iy0 = ry + r, iy1 = ry + rh - r;
    if (x >= ix0 && x <= ix1) return true;
    if (y >= iy0 && y <= iy1) return true;
    float cx = (x < ix0) ? ix0 : ix1;
    float cy = (y < iy0) ? iy0 : iy1;
    float dx = x - cx, dy = y - cy;
    return dx * dx + dy * dy <= r * r + 0.25f;
}

} // namespace tbinput

extern "C" {

__declspec(dllexport) int32_t tb_poll_event(TbEvent* out) {
    if (!out) return 0;
    return g_ring.pop(out) ? 1 : 0;
}

__declspec(dllexport) void tb_pump() {
    MSG msg;
    while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
        if (msg.message == WM_QUIT) {
            // Never let WM_QUIT kill the loop silently without marking closed.
            PostQuitMessage(static_cast<int>(msg.wParam));
            tbhost::set_open_flag(false);
            break;
        }
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
}

__declspec(dllexport) void tb_wait_event(int32_t ms) {
    if (ms < 0) ms = 0;
    if (ms > 500) ms = 500;
    // Never include QS_SENDMESSAGE or QS_RAWINPUT in a MsgWaitForMultipleObjects wake mask:
    // ordinary PeekMessageW does not clear them, so MWMO_INPUTAVAILABLE would return immediately
    // on every call and spin the idle loop at 100% CPU. Explicitly listed flags are all cleared
    // by tb_pump()'s PeekMessageW removal. Message draining happens once in tb_pump().
    const DWORD wakeMask = QS_POSTMESSAGE | QS_TIMER | QS_PAINT |
                           QS_MOUSEBUTTON | QS_MOUSEMOVE | QS_KEY;
    (void)MsgWaitForMultipleObjectsEx(0, nullptr, static_cast<DWORD>(ms), wakeMask, MWMO_INPUTAVAILABLE);
}

__declspec(dllexport) int32_t tb_frame_dt_ms() {
    ULONGLONG now = GetTickCount64();
    if (g_last_tick == 0) { g_last_tick = now; return 16; }
    ULONGLONG dt = now - g_last_tick;
    g_last_tick = now;
    if (dt > 250) dt = 250;
    return static_cast<int32_t>(dt == 0 ? 1 : dt);
}

__declspec(dllexport) int32_t tb_local_minutes() {
    SYSTEMTIME st{};
    GetLocalTime(&st);
    return static_cast<int32_t>(st.wHour) * 60 + static_cast<int32_t>(st.wMinute);
}

// Unix seconds (weather cache TTL, AI usage parsers, screenshot filenames).
__declspec(dllexport) int64_t tb_unix_now() {
    return static_cast<int64_t>(time(nullptr));
}

// Local calendar date packed as yyyymmdd (clock pill date line).
__declspec(dllexport) int32_t tb_local_date() {
    SYSTEMTIME st{};
    GetLocalTime(&st);
    return static_cast<int32_t>(st.wYear) * 10000 + static_cast<int32_t>(st.wMonth) * 100 + static_cast<int32_t>(st.wDay);
}

// Cursor x in DIP on the primary monitor (X-02): stable reference while the bar window itself
// is being dragged horizontally.
__declspec(dllexport) float tb_cursor_x() {
    POINT pt{};
    if (!GetCursorPos(&pt)) return 0.0f;
    float s = tbhost::scale();
    if (s <= 0.0f) s = 1.0f;
    return static_cast<float>(pt.x) / s;
}

} // extern "C"
