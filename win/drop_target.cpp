// PRD-ID: C-09, X-05
// Non-destructive WM_DROPFILES receiver for Tidebar's main window. Plain C ABI (tb_dt_*),
// service tidebar.bridge_dt.Native (src/drop_target_bridge.blood).
//
// Why subclassing instead of touching comp_host: the dock window is created by
// win/comp_host.cpp (class "TidebarGlassWnd", title "Tidebar"); this TU subclasses its WndProc
// with SetWindowLongPtrW(GWLP_WNDPROC) + CallWindowProcW so no shared file needs editing.
// Only WM_DROPFILES is consumed; every other message is forwarded to the original proc. The
// original proc pointer is restored on tb_dt_detach() and cleared automatically on
// WM_NCDESTROY so a destroyed window can never call a stale pointer.
//
// Drop protocol:
//   * tb_dt_attach(hwnd) / tb_dt_attach_found(): subclass, DragAcceptFiles(hwnd, TRUE), and
//     allow WM_DROPFILES + WM_COPYGLOBALDATA (0x0049) through UIPI via
//     ChangeWindowMessageFilterEx (failures are ignored; never fatal).
//   * WM_DROPFILES: wParam is an HDROP (DROPFILES header + double-NUL UTF-16 path list). We
//     read the count and every path with DragQueryFileW, read the drop point with
//     DragQueryPoint (screen physical pixels, same value as DROPFILES.pt), release the handle
//     with DragFinish, cache the batch as UTF-8 and bump the sequence counter.
//   * The host polls tb_dt_seq(); when it changes it reads tb_dt_count()/tb_dt_path(i) and
//     tb_dt_x()/tb_dt_y(). The cached batch survives until the next drop.
//   * Lifetime: single attached window; attach is idempotent on the same HWND; detach is
//     idempotent and returns 1. No threads, no windows, no clipboard, no file access.
//
// Exports:
//   int32_t tb_dt_attach(uint64_t hwnd_addr)  1 ok / already attached, 0 invalid/failed
//   int32_t tb_dt_attach_found(void)          find "TidebarGlassWnd"/"Tidebar" and attach
//   int32_t tb_dt_detach(uint64_t hwnd_addr)  restore original WndProc + DragAcceptFiles OFF
//   int32_t tb_dt_seq(void)                   batch counter (increments once per non-empty drop)
//   int32_t tb_dt_count(void)                 paths in the latest batch
//   int32_t tb_dt_path(int32_t i, uint8_t* out, size_t cap)  UTF-8 bytes, -1 invalid/short
//   float   tb_dt_x(void), tb_dt_y(void)      drop point in screen physical pixels
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <shellapi.h>

#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

namespace {

constexpr wchar_t kTidebarClass[] = L"TidebarGlassWnd";
constexpr wchar_t kTidebarTitle[] = L"Tidebar";
constexpr UINT kMsgCopyGlobalData = 0x0049; // WM_COPYGLOBALDATA (drag & drop UIPI filter)

SRWLOCK g_lock = SRWLOCK_INIT; // guards g_paths / g_x / g_y
std::vector<std::string> g_paths; // latest batch, UTF-8, in drop order
float g_x = 0.0f;                 // screen physical pixels (DragQueryPoint / DROPFILES.pt)
float g_y = 0.0f;
LONG g_seq = 0;                   // Interlocked counter

HWND g_attached = nullptr;
WNDPROC g_old_proc = nullptr;

std::string to_utf8(const wchar_t* w, int len) {
    if (!w || len <= 0) return {};
    const int n = WideCharToMultiByte(CP_UTF8, 0, w, len, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string s(static_cast<size_t>(n), '\0');
    if (WideCharToMultiByte(CP_UTF8, 0, w, len, s.data(), n, nullptr, nullptr) != n) return {};
    return s;
}

// Reads the HDROP batch, always DragFinish()es it, then publishes the cache under g_lock.
void handle_drop(HDROP hd) {
    if (!hd) return;
    const UINT count = DragQueryFileW(hd, 0xFFFFFFFFu, nullptr, 0);
    POINT pt{};
    DragQueryPoint(hd, &pt);

    std::vector<std::string> paths;
    if (count > 0 && count <= 4096) paths.reserve(count);
    for (UINT i = 0; i < count; ++i) {
        const UINT len = DragQueryFileW(hd, i, nullptr, 0);
        if (len == 0 || len > 32768) continue;
        std::wstring wide(static_cast<size_t>(len) + 1, L'\0');
        const UINT got = DragQueryFileW(hd, i, wide.data(), static_cast<UINT>(wide.size()));
        if (got == 0) continue;
        std::string u = to_utf8(wide.data(), static_cast<int>(got));
        if (!u.empty()) paths.push_back(std::move(u));
    }
    DragFinish(hd);
    if (paths.empty()) return;

    AcquireSRWLockExclusive(&g_lock);
    g_paths.swap(paths);
    g_x = static_cast<float>(pt.x);
    g_y = static_cast<float>(pt.y);
    ReleaseSRWLockExclusive(&g_lock);
    InterlockedIncrement(&g_seq);
}

LRESULT CALLBACK dt_proc(HWND hwnd, UINT msg, WPARAM w, LPARAM l) {
    if (msg == WM_DROPFILES) {
        handle_drop(reinterpret_cast<HDROP>(w));
        return 0;
    }
    if (msg == WM_NCDESTROY) {
        WNDPROC old = nullptr;
        if (hwnd == g_attached) {
            old = g_old_proc;
            g_old_proc = nullptr;
            g_attached = nullptr;
        }
        if (old) return CallWindowProcW(old, hwnd, msg, w, l);
        return DefWindowProcW(hwnd, msg, w, l);
    }
    if (g_old_proc) return CallWindowProcW(g_old_proc, hwnd, msg, w, l);
    return DefWindowProcW(hwnd, msg, w, l);
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_dt_detach(uint64_t hwnd_addr);

__declspec(dllexport) int32_t tb_dt_attach(uint64_t hwnd_addr) {
    HWND hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_addr));
    if (!hwnd || !IsWindow(hwnd)) return 0;
    if (g_attached == hwnd && g_old_proc != nullptr) return 1; // already attached: idempotent
    if (g_attached != nullptr && g_attached != hwnd && IsWindow(g_attached)) {
        (void)tb_dt_detach(static_cast<uint64_t>(reinterpret_cast<uintptr_t>(g_attached)));
    }
    SetLastError(0);
    const LONG_PTR prev = SetWindowLongPtrW(hwnd, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(&dt_proc));
    if (prev == 0 && GetLastError() != 0) return 0;
    g_old_proc = reinterpret_cast<WNDPROC>(prev);
    g_attached = hwnd;

    DragAcceptFiles(hwnd, TRUE);
    // Let drops from elevated processes through UIPI; failure is harmless (same integrity).
    ChangeWindowMessageFilterEx(hwnd, WM_DROPFILES, MSGFLT_ALLOW, nullptr);
    ChangeWindowMessageFilterEx(hwnd, kMsgCopyGlobalData, MSGFLT_ALLOW, nullptr);
    return 1;
}

__declspec(dllexport) int32_t tb_dt_attach_found(void) {
    HWND hwnd = FindWindowW(kTidebarClass, kTidebarTitle);
    if (!hwnd) hwnd = FindWindowW(kTidebarClass, nullptr);
    if (!hwnd) return 0;
    return tb_dt_attach(static_cast<uint64_t>(reinterpret_cast<uintptr_t>(hwnd)));
}

__declspec(dllexport) int32_t tb_dt_detach(uint64_t hwnd_addr) {
    HWND hwnd = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_addr));
    if (!hwnd) return 1;
    if (g_attached == hwnd && g_old_proc != nullptr) {
        SetWindowLongPtrW(hwnd, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(g_old_proc));
        g_old_proc = nullptr;
        g_attached = nullptr;
        DragAcceptFiles(hwnd, FALSE);
    }
    return 1;
}

__declspec(dllexport) int32_t tb_dt_seq(void) {
    return static_cast<int32_t>(InterlockedCompareExchange(&g_seq, 0, 0));
}

__declspec(dllexport) int32_t tb_dt_count(void) {
    AcquireSRWLockShared(&g_lock);
    const int32_t n = static_cast<int32_t>(g_paths.size());
    ReleaseSRWLockShared(&g_lock);
    return n;
}

__declspec(dllexport) int32_t tb_dt_path(int32_t i, uint8_t* out, size_t cap) {
    AcquireSRWLockShared(&g_lock);
    if (i < 0 || static_cast<size_t>(i) >= g_paths.size()) {
        ReleaseSRWLockShared(&g_lock);
        return -1;
    }
    const std::string& p = g_paths[static_cast<size_t>(i)];
    int32_t rc = -1;
    if (out && cap >= p.size()) {
        if (!p.empty()) std::memcpy(out, p.data(), p.size());
        rc = static_cast<int32_t>(p.size());
    }
    ReleaseSRWLockShared(&g_lock);
    return rc;
}

__declspec(dllexport) float tb_dt_x(void) {
    AcquireSRWLockShared(&g_lock);
    const float x = g_x;
    ReleaseSRWLockShared(&g_lock);
    return x;
}

__declspec(dllexport) float tb_dt_y(void) {
    AcquireSRWLockShared(&g_lock);
    const float y = g_y;
    ReleaseSRWLockShared(&g_lock);
    return y;
}

} // extern "C"
