// win/vdesk.cpp — PRD-ID D-01 / X-07 (S3f): read-only virtual desktop query TU.
// Self-contained Win32 C++20, pure C ABI (`tb_vd_*`), no `native.h`, no WinRT, no STL
// containers (only headers: windows.h, shobjidl.h, objbase.h, cstdint/cstddef) so the
// object stays free of MSVCP140/VCRUNTIME140 imports under Blood's link line.
//
// Uses the documented public COM interface IVirtualDesktopManager
// (CLSID_VirtualDesktopManager / __uuidof(VirtualDesktopManager), IID via
// __uuidof(IVirtualDesktopManager)). SAFETY: this TU is query-only — it calls
// IsWindowOnCurrentVirtualDesktop and NEVER creates, switches or moves desktops/windows
// (MoveWindowToDesktop is not referenced anywhere). The interface pointer is created once
// and cached for the process lifetime; old Windows or broken environments fall back to
// "unavailable" (0 / -1) without trapping.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
// IVirtualDesktopManager / CLSID_VirtualDesktopManager live behind the WINTHRESHOLD
// guard in mingw's shobjidl.h, so request the Win10 target before including any Windows
// header (same pattern as win/wallpaper.cpp).
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#ifndef NTDDI_VERSION
#define NTDDI_VERSION 0x0A000000
#endif
#include <windows.h>
#include <shobjidl.h>
#include <objbase.h>
#include <cstddef>
#include <cstdint>

namespace {

// Lazily created once for the process lifetime (UI thread calls only).
bool g_vd_tried = false;
IVirtualDesktopManager* g_vd_mgr = nullptr;

IVirtualDesktopManager* vd_manager() {
    if (g_vd_tried) return g_vd_mgr;
    g_vd_tried = true;
    // S_OK / S_FALSE / RPC_E_CHANGED_MODE are all fine: if the thread already joined a
    // different apartment, the COM activation below still works.
    const HRESULT ci = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    (void)ci;
    IVirtualDesktopManager* p = nullptr;
    const HRESULT hr = CoCreateInstance(__uuidof(VirtualDesktopManager), nullptr, CLSCTX_INPROC_SERVER,
                                        __uuidof(IVirtualDesktopManager), reinterpret_cast<void**>(&p));
    if (SUCCEEDED(hr) && p) g_vd_mgr = p;
    return g_vd_mgr;
}

} // namespace

extern "C" {

// Read-only availability probe: 1 = IVirtualDesktopManager created, 0 = unavailable
// (old Windows / COM failure). Never throws across the C boundary.
__declspec(dllexport) int32_t tb_vd_available(void) {
    try {
        return vd_manager() != nullptr ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

// Queries whether the window with HWND address `hwnd_addr` is on the current virtual
// desktop. Returns:
//   1  = on the current virtual desktop
//   0  = definitely on another virtual desktop
//  -1  = unknown (interface unavailable, null/invalid HWND, or COM call failed)
// The caller decides what to do with -1; tidebar.vdesk_filter keeps unknown windows.
__declspec(dllexport) int32_t tb_vd_is_on_current(uint64_t hwnd_addr) {
    try {
        if (hwnd_addr == 0) return -1;
        HWND h = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_addr));
        if (!IsWindow(h)) return -1;
        IVirtualDesktopManager* mgr = vd_manager();
        if (!mgr) return -1;
        BOOL on_current = FALSE;
        const HRESULT hr = mgr->IsWindowOnCurrentVirtualDesktop(h, &on_current);
        if (FAILED(hr)) return -1;
        return on_current ? 1 : 0;
    } catch (...) {
        return -1;
    }
}

} // extern "C"
