// Tidebar native Win32 + DWM Acrylic + DirectComposition + Direct2D/DirectWrite shim.
// Pure C ABI consumed by src/bridge.blood. Built with clang C++17 (LLVM-MinGW compatible).

#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <windowsx.h>
#include <dwmapi.h>
#include <shellapi.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <dcomp.h>
#include <d2d1_1.h>
#include <d2d1helper.h>
#include <dwrite.h>

#include <cstdint>
#include <cmath>
#include <cstdio>
#include <cstdlib>

#ifndef WS_EX_NOREDIRECTIONBITMAP
#define WS_EX_NOREDIRECTIONBITMAP 0x00200000L
#endif
#ifndef DWMWA_WINDOW_CORNER_PREFERENCE
#define DWMWA_WINDOW_CORNER_PREFERENCE 33
#endif
#define WCA_ACCENT_POLICY 19
struct TbAccentPolicy { int accent_state; int accent_flags; uint32_t gradient_color; int animation_id; };
struct TbWindowCompositionAttribData { uint32_t attrib; void* data; size_t size_of_data; };

struct TbEvent {
    int32_t kind;
    float x;
    float y;
    int32_t wheel;
    int32_t pad;
};
static_assert(sizeof(TbEvent) == 20, "TbEvent layout must match src/bridge.blood (5 x 4 bytes)");

// Two-HWND sandwich: g_blur_hwnd supplies real Acrylic blur clipped to capsule SetWindowRgn,
// g_hwnd (stacked immediately above it) renders transparent DComp glass sheen, rim, icons, text and soft shadows.
static HWND g_hwnd = nullptr;
static HWND g_blur_hwnd = nullptr;
static ID3D11Device* g_dev = nullptr;
static ID3D11DeviceContext* g_ctx = nullptr;
static IDCompositionDevice* g_dcomp = nullptr;
static IDXGISwapChain1* g_swap = nullptr;
static IDCompositionTarget* g_target = nullptr;
static IDCompositionVisual* g_visual = nullptr;
static ID2D1Factory1* g_d2d = nullptr;
static ID2D1RenderTarget* g_rt = nullptr;
static ID2D1SolidColorBrush* g_brush = nullptr;
static IDWriteFactory* g_dwrite = nullptr;

static bool g_open = false;
static bool g_in_draw = false;
static int g_dpi = 96;
static int g_dark = 1;
static float g_mouse_x = -1000.0f;
static float g_mouse_y = -1000.0f;
static TbEvent g_events[128];
static int g_ev_head = 0;
static int g_ev_count = 0;

struct FmtEntry { float size; int align; int weight; IDWriteTextFormat* fmt; };
static FmtEntry g_fmts[32];
static int g_fmt_count = 0;

static ID2D1Bitmap* g_icons[3] = {nullptr, nullptr, nullptr};

// Capsule geometry (logical DIPs) — mirrors src/layout.blood constants.
static const float CAP_APP_X = 24.0f, CAP_APP_W = 232.0f;
static const float CAP_CLK_X = 270.0f, CAP_CLK_W = 102.0f;
static const float CAP_Y = 18.0f, CAP_H = 68.0f, CAP_R = 34.0f;

template <typename T> static void safe_release(T*& p) {
    if (p) { p->Release(); p = nullptr; }
}

static void push_event(int kind, float x, float y, int wheel = 0) {
    if (g_ev_count >= 128) return;
    int idx = (g_ev_head + g_ev_count) % 128;
    g_events[idx].kind = kind;
    g_events[idx].x = x;
    g_events[idx].y = y;
    g_events[idx].wheel = wheel;
    g_events[idx].pad = 0;
    ++g_ev_count;
}

static void clear_formats() {
    for (int i = 0; i < g_fmt_count; ++i) safe_release(g_fmts[i].fmt);
    g_fmt_count = 0;
}

static void clear_icons() {
    for (int i = 0; i < 3; ++i) safe_release(g_icons[i]);
}

static void apply_acrylic(HWND hw, int dark) {
    if (!hw) return;
    typedef BOOL (WINAPI *SWCA)(HWND, TbWindowCompositionAttribData*);
    SWCA swca = (SWCA)GetProcAddress(GetModuleHandleA("user32.dll"), "SetWindowCompositionAttribute");
    if (!swca) return;
    // GradientColor is 0xAABBGGRR: keep alpha airy so blurred app colors shine through.
    uint32_t abgr = dark ? 0x221E1610u : 0x42F8FCFFu; // dark: B=30 G=22 R=16 A=34; light: B=248 G=252 R=255 A=66
    TbAccentPolicy ap = {4, 0, abgr, 0};
    TbWindowCompositionAttribData wd = {WCA_ACCENT_POLICY, &ap, sizeof(ap)};
    swca(hw, &wd);
}

static void apply_blur_region(HWND hw) {
    if (!hw) return;
    float s = (float)g_dpi / 96.0f;
    int x1 = (int)std::round(CAP_APP_X * s), w1 = (int)std::round(CAP_APP_W * s);
    int x2 = (int)std::round(CAP_CLK_X * s), w2 = (int)std::round(CAP_CLK_W * s);
    int y0 = (int)std::round(CAP_Y * s), h0 = (int)std::round(CAP_H * s), r0 = (int)std::round(CAP_R * s);
    HRGN all = CreateRectRgn(0, 0, 0, 0);
    HRGN r1 = CreateRoundRectRgn(x1, y0, x1 + w1 + 1, y0 + h0 + 1, r0 * 2, r0 * 2);
    HRGN r2 = CreateRoundRectRgn(x2, y0, x2 + w2 + 1, y0 + h0 + 1, r0 * 2, r0 * 2);
    CombineRgn(all, r1, r2, RGN_OR);
    DeleteObject(r1);
    DeleteObject(r2);
    SetWindowRgn(hw, all, TRUE);
}

static LRESULT CALLBACK BlurWndProc(HWND hw, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_ERASEBKGND) return 1;
    if (msg == WM_CLOSE) return 0; // Front window owns lifecycle; ignore direct close on blur layer.
    return DefWindowProcW(hw, msg, wp, lp);
}

static LRESULT CALLBACK WndProc(HWND hw, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_ERASEBKGND:
        return 1;
    case WM_DPICHANGED:
        g_dpi = HIWORD(wp);
        break;
    case WM_MOUSEMOVE: {
        float sx = (float)g_dpi / 96.0f;
        int px = GET_X_LPARAM(lp), py = GET_Y_LPARAM(lp);
        float lx = px / sx, ly = py / sx;
        if (g_mouse_x < -900.0f) {
            TRACKMOUSEEVENT tme = {sizeof(tme), TME_LEAVE, hw, 0};
            TrackMouseEvent(&tme);
        }
        g_mouse_x = lx;
        g_mouse_y = ly;
        push_event(3, lx, ly);
        return 0;
    }
    case WM_MOUSELEAVE:
        g_mouse_x = -1000.0f;
        g_mouse_y = -1000.0f;
        push_event(4, -1000.0f, -1000.0f);
        return 0;
    case WM_LBUTTONDOWN: {
        float sx = (float)g_dpi / 96.0f;
        float lx = GET_X_LPARAM(lp) / sx, ly = GET_Y_LPARAM(lp) / sx;
        SetCapture(hw);
        push_event(1, lx, ly);
        return 0;
    }
    case WM_LBUTTONUP: {
        float sx = (float)g_dpi / 96.0f;
        float lx = GET_X_LPARAM(lp) / sx, ly = GET_Y_LPARAM(lp) / sx;
        ReleaseCapture();
        push_event(2, lx, ly);
        return 0;
    }
    case WM_MOUSEWHEEL: {
        int delta = GET_WHEEL_DELTA_WPARAM(wp);
        push_event(5, 0.0f, 0.0f, delta);
        return 0;
    }
    case WM_CLOSE:
        g_open = false;
        if (g_blur_hwnd) DestroyWindow(g_blur_hwnd);
        DestroyWindow(hw);
        return 0;
    case WM_DESTROY:
        g_open = false;
        return 0;
    }
    return DefWindowProcW(hw, msg, wp, lp);
}

static bool ensure_d3d() {
    if (g_dev) return true;
    UINT flags = D3D11_CREATE_DEVICE_BGRA_SUPPORT;
    D3D_FEATURE_LEVEL fl;
    HRESULT hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, flags,
                                   nullptr, 0, D3D11_SDK_VERSION, &g_dev, &fl, &g_ctx);
    if (FAILED(hr)) {
        hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_WARP, nullptr, flags,
                               nullptr, 0, D3D11_SDK_VERSION, &g_dev, &fl, &g_ctx);
    }
    return SUCCEEDED(hr) && g_dev != nullptr;
}

static bool create_rt() {
    safe_release(g_rt);
    if (!g_swap || !g_d2d) return false;
    IDXGISurface* surf = nullptr;
    HRESULT hr = g_swap->GetBuffer(0, IID_PPV_ARGS(&surf));
    if (FAILED(hr) || !surf) return false;
    D2D1_RENDER_TARGET_PROPERTIES props = D2D1::RenderTargetProperties(
        D2D1_RENDER_TARGET_TYPE_DEFAULT,
        D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED));
    hr = g_d2d->CreateDxgiSurfaceRenderTarget(surf, &props, &g_rt);
    surf->Release();
    if (SUCCEEDED(hr) && g_rt) {
        g_rt->SetDpi(96.0f, 96.0f);
        safe_release(g_brush);
        g_rt->CreateSolidColorBrush(D2D1::ColorF(1, 1, 1, 1), &g_brush);
    }
    return g_rt != nullptr;
}


static bool create_window_surface(int pw, int ph) {
    // Create DXGI 1.2 swap chain for composition on g_dcomp (IDCompositionDevice is IDXGIDevice consumer).
    IDXGIAdapter* adp = nullptr;
    IDXGIDevice* dxgi = nullptr;
    HRESULT hr = g_dev->QueryInterface(IID_PPV_ARGS(&dxgi));
    if (FAILED(hr) || !dxgi) return false;
    hr = dxgi->GetAdapter(&adp);
    IDXGIFactory2* fact = nullptr;
    if (SUCCEEDED(hr) && adp) hr = adp->GetParent(IID_PPV_ARGS(&fact));
    safe_release(adp);
    safe_release(dxgi);
    if (FAILED(hr) || !fact) return false;
    DXGI_SWAP_CHAIN_DESC1 desc = {};
    desc.Width = pw > 0 ? (UINT)pw : 16;
    desc.Height = ph > 0 ? (UINT)ph : 16;
    desc.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
    desc.SampleDesc.Count = 1;
    desc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    desc.BufferCount = 2;
    desc.SwapEffect = DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL;
    desc.AlphaMode = DXGI_ALPHA_MODE_PREMULTIPLIED;
    desc.Scaling = DXGI_SCALING_NONE;
    hr = fact->CreateSwapChainForComposition(g_dev, &desc, nullptr, &g_swap);
    safe_release(fact);
    if (FAILED(hr) || !g_swap) return false;
    // Bind swapchain to DComposition visual via IDCompositionDevice (IUnknown* surface).
    if (!g_visual) return false;
    hr = g_visual->SetContent(g_swap);
    if (FAILED(hr)) return false;
    return create_rt();
}

static ID2D1Bitmap* make_app_icon_bitmap(int slot) {
    const wchar_t* candidates[4] = {nullptr, nullptr, nullptr, nullptr};
    if (slot == 0) {
        candidates[0] = L"C:\\Windows\\explorer.exe";
    } else if (slot == 1) {
        candidates[0] = L"C:\\Program Files\\WindowsApps\\Microsoft.WindowsTerminal_";
        candidates[1] = L"C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe";
        candidates[2] = L"C:\\Windows\\System32\\cmd.exe";
    } else {
        candidates[0] = L"C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
        candidates[1] = L"C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
        candidates[2] = L"C:\\Program Files\\Mozilla Firefox\\firefox.exe";
        candidates[3] = L"C:\\Windows\\System32\\notepad.exe";
    }
    HICON hIcon = nullptr;
    const wchar_t* usedPath = nullptr;
    typedef UINT (WINAPI *PEI)(LPCWSTR, UINT, int, int, HICON*, UINT*, UINT, UINT);
    static PEI pei = (PEI)GetProcAddress(GetModuleHandleA("user32.dll"), "PrivateExtractIconsW");
    for (int i = 0; i < 4 && candidates[i]; ++i) {
        if (slot == 1 && i == 0) continue; // skip non-file prefix placeholder
        if (pei) {
            UINT got = 0;
            UINT n = pei(candidates[i], 0, 128, 128, &hIcon, &got, 1, LR_DEFAULTCOLOR);
            if (n > 0 && hIcon) { usedPath = candidates[i]; break; }
        }
        SHFILEINFOW sfi = {};
        if (SHGetFileInfoW(candidates[i], 0, &sfi, sizeof(sfi), SHGFI_ICON | SHGFI_LARGEICON) && sfi.hIcon) {
            hIcon = sfi.hIcon;
            usedPath = candidates[i];
            break;
        }
    }
    (void)usedPath;
    if (!hIcon) return nullptr;

    const int N = 128;
    BITMAPINFO bmi = {};
    bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    bmi.bmiHeader.biWidth = N;
    bmi.bmiHeader.biHeight = -N;
    bmi.bmiHeader.biPlanes = 1;
    bmi.bmiHeader.biBitCount = 32;
    bmi.bmiHeader.biCompression = BI_RGB;
    void* bits = nullptr;
    HDC hdc = CreateCompatibleDC(nullptr);
    HBITMAP hbmp = CreateDIBSection(hdc, &bmi, DIB_RGB_COLORS, &bits, nullptr, 0);
    HGDIOBJ old = SelectObject(hdc, hbmp);
    DrawIconEx(hdc, 4, 4, hIcon, 120, 120, 0, nullptr, DI_NORMAL);
    uint8_t* p = (uint8_t*)bits;
    for (int i = 0; i < N * N; ++i) {
        uint32_t a = p[i * 4 + 3];
        p[i * 4 + 0] = (uint8_t)((p[i * 4 + 0] * a) / 255);
        p[i * 4 + 1] = (uint8_t)((p[i * 4 + 1] * a) / 255);
        p[i * 4 + 2] = (uint8_t)((p[i * 4 + 2] * a) / 255);
    }
    ID2D1Bitmap* bmp = nullptr;
    if (g_rt) {
        g_rt->CreateBitmap(D2D1::SizeU(N, N), bits, N * 4,
            D2D1::BitmapProperties(D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED)), &bmp);
    }
    SelectObject(hdc, old);
    DeleteObject(hbmp); // safe AFTER CreateBitmap copied pixels
    DeleteDC(hdc);
    DestroyIcon(hIcon);
    return bmp;
}

static void set_color(D2D1::ColorF c) {
    g_brush->SetColor(c);
}

extern "C" {

__declspec(dllexport) int tb_init(float w, float h) {
    if (g_open && g_hwnd) return 1;
    CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);

    WNDCLASSEXW wc = {};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = WndProc;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = L"TidebarGlassWnd";
    wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
    RegisterClassExW(&wc);

    WNDCLASSEXW bwc = {};
    bwc.cbSize = sizeof(bwc);
    bwc.lpfnWndProc = BlurWndProc;
    bwc.hInstance = GetModuleHandleW(nullptr);
    bwc.lpszClassName = L"TidebarBlurWnd";
    bwc.hCursor = LoadCursor(nullptr, IDC_ARROW);
    RegisterClassExW(&bwc);

    HRESULT hrdf = D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, __uuidof(ID2D1Factory1), (void**)&g_d2d);
    if (FAILED(hrdf) || !g_d2d) return -2;
    DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED, __uuidof(IDWriteFactory), (IUnknown**)&g_dwrite);

    g_dpi = GetDpiForSystem();
    float scale = (float)g_dpi / 96.0f;
    int pw = (int)std::round(w * scale), ph = (int)std::round(h * scale);

    MONITORINFO mi = {sizeof(mi)};
    GetMonitorInfoW(MonitorFromPoint(POINT{0, 0}, MONITOR_DEFAULTTOPRIMARY), &mi);
    int gx = mi.rcWork.left + ((mi.rcWork.right - mi.rcWork.left) - pw) / 2;
    int gy = mi.rcWork.bottom - ph - (int)std::round(16.0f * scale);

    // 1. Back Acrylic window (receives SWCA + SetWindowRgn blur only inside capsules).
    DWORD bex = WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT;
    g_blur_hwnd = CreateWindowExW(bex, L"TidebarBlurWnd", L"TidebarBlur", WS_POPUP,
                                  gx, gy, pw, ph, nullptr, nullptr, GetModuleHandleW(nullptr), nullptr);
    if (!g_blur_hwnd) return -3;
    int cornerPref = 1;
    DwmSetWindowAttribute(g_blur_hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, &cornerPref, sizeof(cornerPref));
    apply_blur_region(g_blur_hwnd);
    apply_acrylic(g_blur_hwnd, g_dark);
    SetWindowPos(g_blur_hwnd, HWND_TOPMOST, gx, gy, pw, ph, SWP_NOACTIVATE | SWP_SHOWWINDOW);

    // 2. Front content window (transparent DComp canvas, input, soft shadows outside capsules).
    DWORD fex = WS_EX_NOREDIRECTIONBITMAP | WS_EX_TOPMOST | WS_EX_TOOLWINDOW;
    g_hwnd = CreateWindowExW(fex, L"TidebarGlassWnd", L"Tidebar", WS_POPUP,
                             gx, gy, pw, ph, nullptr, nullptr, GetModuleHandleW(nullptr), nullptr);
    if (!g_hwnd) { DestroyWindow(g_blur_hwnd); return -3; }
    DwmSetWindowAttribute(g_hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, &cornerPref, sizeof(cornerPref));

    if (!ensure_d3d()) { DestroyWindow(g_hwnd); DestroyWindow(g_blur_hwnd); return -4; }
    IDXGIDevice* dxgiDev = nullptr;
    if (FAILED(g_dev->QueryInterface(IID_PPV_ARGS(&dxgiDev))) || !dxgiDev) { DestroyWindow(g_hwnd); DestroyWindow(g_blur_hwnd); return -5; }
    HRESULT hrdc = DCompositionCreateDevice(dxgiDev, __uuidof(IDCompositionDevice), (void**)&g_dcomp);
    safe_release(dxgiDev);
    if (FAILED(hrdc) || !g_dcomp) { DestroyWindow(g_hwnd); DestroyWindow(g_blur_hwnd); return -5; }
    if (!g_dcomp) { DestroyWindow(g_hwnd); DestroyWindow(g_blur_hwnd); return -5; }
    g_dcomp->CreateTargetForHwnd(g_hwnd, true, &g_target);
    g_dcomp->CreateVisual(&g_visual);
    g_target->SetRoot(g_visual);
    if (!create_window_surface(pw, ph)) { DestroyWindow(g_hwnd); DestroyWindow(g_blur_hwnd); return -6; }
    g_dcomp->Commit();

    ShowWindow(g_hwnd, SW_SHOWNOACTIVATE);
    SetWindowPos(g_hwnd, HWND_TOPMOST, gx, gy, pw, ph, SWP_NOACTIVATE);
    // Re-assert both so g_hwnd sits directly above g_blur_hwnd.
    SetWindowPos(g_blur_hwnd, HWND_TOPMOST, gx, gy, pw, ph, SWP_NOACTIVATE | SWP_SHOWWINDOW);
    SetWindowPos(g_hwnd, HWND_TOPMOST, gx, gy, pw, ph, SWP_NOACTIVATE);

    g_open = true;
    return 1;
}

__declspec(dllexport) int tb_is_open() {
    return g_open ? 1 : 0;
}

__declspec(dllexport) void tb_close() {
    g_open = false;
    clear_formats();
    clear_icons();
    safe_release(g_rt);
    safe_release(g_brush);
    safe_release(g_visual);
    safe_release(g_target);
    safe_release(g_swap);
    safe_release(g_dcomp);
    safe_release(g_dev);
    safe_release(g_ctx);
    safe_release(g_d2d);
    safe_release(g_dwrite);
    if (g_hwnd) { DestroyWindow(g_hwnd); g_hwnd = nullptr; }
    if (g_blur_hwnd) { DestroyWindow(g_blur_hwnd); g_blur_hwnd = nullptr; }
}

__declspec(dllexport) void tb_pump() {
    MSG msg;
    while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
        if (msg.message == WM_QUIT) { g_open = false; return; }
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
}

__declspec(dllexport) int tb_poll_event(TbEvent* out) {
    if (g_ev_count == 0 || !out) return 0;
    *out = g_events[g_ev_head];
    g_ev_head = (g_ev_head + 1) % 128;
    --g_ev_count;
    return 1;
}

__declspec(dllexport) void tb_sleep_ms(int ms) {
    if (ms < 0) ms = 0;
    Sleep((DWORD)ms);
}

__declspec(dllexport) int tb_local_minutes() {
    SYSTEMTIME st;
    GetLocalTime(&st);
    return st.wHour * 60 + st.wMinute;
}

__declspec(dllexport) void tb_set_dark(int dark) {
    g_dark = dark ? 1 : 0;
    apply_acrylic(g_blur_hwnd, g_dark);
}

__declspec(dllexport) void tb_launch_app(int slot) {
    if (slot == 0) {
        ShellExecuteW(nullptr, L"open", L"explorer.exe", nullptr, nullptr, SW_SHOWNORMAL);
    } else if (slot == 1) {
        if ((INT_PTR)ShellExecuteW(nullptr, L"open", L"wt.exe", nullptr, nullptr, SW_SHOWNORMAL) <= 32) {
            ShellExecuteW(nullptr, L"open", L"powershell.exe", nullptr, nullptr, SW_SHOWNORMAL);
        }
    } else if (slot == 2) {
        ShellExecuteW(nullptr, L"open", L"https://www.bing.com", nullptr, nullptr, SW_SHOWNORMAL);
    }
}

__declspec(dllexport) void tb_draw_begin() {
    if (!g_rt || g_in_draw) return;
    g_rt->BeginDraw();
    float s = (float)g_dpi / 96.0f;
    g_rt->SetTransform(D2D1::Matrix3x2F::Scale(s, s));
    g_rt->Clear(D2D1::ColorF(0.0f, 0.0f, 0.0f, 0.0f));
    g_in_draw = true;
}

__declspec(dllexport) void tb_draw_end() {
    if (!g_in_draw) return;
    g_rt->EndDraw();
    g_swap->Present(0, 0);
    g_in_draw = false;
}

static D2D1::ColorF argb_to_d2d(uint32_t argb) {
    float a = ((argb >> 24) & 0xFF) / 255.0f;
    float r = ((argb >> 16) & 0xFF) / 255.0f;
    float g = ((argb >> 8) & 0xFF) / 255.0f;
    float b = (argb & 0xFF) / 255.0f;
    return D2D1::ColorF(r, g, b, a);
}

// Optical liquid glass body: soft 9-grid-like layered shadow halo + smoky gradient tint +
// specular top sheen + continuous gradient rim highlight + subtle hover glow.
__declspec(dllexport) void tb_draw_capsule(float x, float y, float w, float h, float radius, int dark, float glow) {
    if (!g_rt || !g_in_draw) return;

    // 1. Soft multi-ring drop shadow (alpha composes smoothly from 0.16 at edge to 0 outward).
    const int rings = 16;
    for (int k = rings; k >= 1; --k) {
        float e = (float)k * 1.05f;
        float dy = 2.0f + e * 0.34f;
        float a = 0.0115f;
        set_color(D2D1::ColorF(0.0f, 0.0f, 0.0f, a));
        g_rt->FillRoundedRectangle(D2D1::RoundedRect(D2D1::RectF(x - e, y - e * 0.45f + dy, x + w + e, y + h + e + dy), radius + e * 0.8f, radius + e * 0.8f), g_brush);
    }

    D2D1::ColorF topTint(0, 0, 0, 0), botTint(0, 0, 0, 0), sheenTop(0, 0, 0, 0);
    if (dark) {
        topTint = D2D1::ColorF(0.09f, 0.14f, 0.22f, 0.22f + glow * 0.03f);
        botTint = D2D1::ColorF(0.04f, 0.07f, 0.13f, 0.34f + glow * 0.03f);
        sheenTop = D2D1::ColorF(1.0f, 1.0f, 1.0f, 0.13f + glow * 0.05f);
    } else {
        topTint = D2D1::ColorF(1.0f, 1.0f, 1.0f, 0.36f + glow * 0.06f);
        botTint = D2D1::ColorF(0.93f, 0.96f, 1.0f, 0.22f);
        sheenTop = D2D1::ColorF(1.0f, 1.0f, 1.0f, 0.42f + glow * 0.08f);
    }

    // 2. Tint gradient (linear gradient brush).
    D2D1_GRADIENT_STOP stops[4];
    stops[0] = {0.0f, topTint};
    stops[1] = {0.42f, sheenTop};
    stops[2] = {0.55f, topTint};
    stops[3] = {1.0f, botTint};
    ID2D1GradientStopCollection* gsc = nullptr;
    g_rt->CreateGradientStopCollection(stops, 4, &gsc);
    if (gsc) {
        ID2D1LinearGradientBrush* lgb = nullptr;
        g_rt->CreateLinearGradientBrush(D2D1::LinearGradientBrushProperties(D2D1::Point2F(x, y), D2D1::Point2F(x, y + h)), gsc, &lgb);
        if (lgb) {
            g_rt->FillRoundedRectangle(D2D1::RoundedRect(D2D1::RectF(x, y, x + w, y + h), radius, radius), lgb);
            lgb->Release();
        }
        gsc->Release();
    }

    // 3. Specular top reflection band (crisp glossy highlight along top curvature).
    D2D1_GRADIENT_STOP shStops[2];
    shStops[0] = {0.0f, sheenTop};
    shStops[1] = {1.0f, D2D1::ColorF(1.0f, 1.0f, 1.0f, 0.0f)};
    ID2D1GradientStopCollection* sgsc = nullptr;
    g_rt->CreateGradientStopCollection(shStops, 2, &sgsc);
    if (sgsc) {
        ID2D1LinearGradientBrush* slgb = nullptr;
        g_rt->CreateLinearGradientBrush(D2D1::LinearGradientBrushProperties(D2D1::Point2F(x, y), D2D1::Point2F(x, y + h * 0.48f)), sgsc, &slgb);
        if (slgb) {
            g_rt->FillRoundedRectangle(D2D1::RoundedRect(D2D1::RectF(x + 1.2f, y + 1.2f, x + w - 1.2f, y + h * 0.48f), radius - 1.2f, radius - 1.2f), slgb);
            slgb->Release();
        }
        sgsc->Release();
    }

    // 4. Optical gradient rim (bright at top and lower edge, softer mid-sides).
    D2D1_GRADIENT_STOP rstops[4];
    rstops[0] = {0.0f, D2D1::ColorF(1.0f, 1.0f, 1.0f, dark ? 0.64f : 0.90f)};
    rstops[1] = {0.32f, D2D1::ColorF(1.0f, 1.0f, 1.0f, dark ? 0.16f : 0.42f)};
    rstops[2] = {0.74f, D2D1::ColorF(1.0f, 1.0f, 1.0f, dark ? 0.12f : 0.36f)};
    rstops[3] = {1.0f, D2D1::ColorF(1.0f, 1.0f, 1.0f, dark ? 0.38f : 0.72f)};
    ID2D1GradientStopCollection* rgsc = nullptr;
    g_rt->CreateGradientStopCollection(rstops, 4, &rgsc);
    if (rgsc) {
        ID2D1LinearGradientBrush* rlgb = nullptr;
        g_rt->CreateLinearGradientBrush(D2D1::LinearGradientBrushProperties(D2D1::Point2F(x, y), D2D1::Point2F(x, y + h)), rgsc, &rlgb);
        if (rlgb) {
            float inset = 0.65f;
            g_rt->DrawRoundedRectangle(D2D1::RoundedRect(D2D1::RectF(x + inset, y + inset, x + w - inset, y + h - inset), radius - inset, radius - inset), rlgb, 1.3f);
            rlgb->Release();
        }
        rgsc->Release();
    }
}

__declspec(dllexport) void tb_draw_round_rect(float x, float y, float w, float h, float radius, uint32_t argb) {
    if (!g_rt || !g_in_draw || (argb >> 24) == 0) return;
    set_color(argb_to_d2d(argb));
    g_rt->FillRoundedRectangle(D2D1::RoundedRect(D2D1::RectF(x, y, x + w, y + h), radius, radius), g_brush);
}

__declspec(dllexport) void tb_draw_round_stroke(float x, float y, float w, float h, float radius, float thickness, uint32_t argb) {
    if (!g_rt || !g_in_draw || (argb >> 24) == 0) return;
    set_color(argb_to_d2d(argb));
    g_rt->DrawRoundedRectangle(D2D1::RoundedRect(D2D1::RectF(x, y, x + w, y + h), radius, radius), g_brush, thickness);
}

__declspec(dllexport) void tb_draw_circle(float cx, float cy, float r, uint32_t argb) {
    if (!g_rt || !g_in_draw || (argb >> 24) == 0) return;
    set_color(argb_to_d2d(argb));
    g_rt->FillEllipse(D2D1::Ellipse(D2D1::Point2F(cx, cy), r, r), g_brush);
}

__declspec(dllexport) void tb_draw_app_icon(int index, float cx, float cy, float size) {
    if (!g_rt || !g_in_draw || index < 0 || index >= 3) return;
    if (!g_icons[index]) g_icons[index] = make_app_icon_bitmap(index);
    if (g_icons[index]) {
        g_rt->DrawBitmap(g_icons[index], D2D1::RectF(cx - size * 0.5f, cy - size * 0.5f, cx + size * 0.5f, cy + size * 0.5f), 1.0f, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR);
    }
}

__declspec(dllexport) void tb_draw_text(const char* utf8, float x, float y, float w, float h, float size, uint32_t argb, int align) {
    if (!g_rt || !g_in_draw || !g_dwrite || !utf8 || !g_brush) return;
    int len = MultiByteToWideChar(CP_UTF8, 0, utf8, -1, nullptr, 0);
    if (len <= 1) return;
    wchar_t wbuf[256];
    if (len > 256) len = 256;
    MultiByteToWideChar(CP_UTF8, 0, utf8, -1, wbuf, len);

    IDWriteTextFormat* fmt = nullptr;
    for (int i = 0; i < g_fmt_count; ++i) {
        if (g_fmts[i].size == size && g_fmts[i].align == align) { fmt = g_fmts[i].fmt; break; }
    }
    if (!fmt) {
        if (SUCCEEDED(g_dwrite->CreateTextFormat(L"Segoe UI", nullptr, DWRITE_FONT_WEIGHT_SEMI_BOLD, DWRITE_FONT_STYLE_NORMAL, DWRITE_FONT_STRETCH_NORMAL, size, L"zh-CN", &fmt))) {
            if (align == 1) fmt->SetTextAlignment(DWRITE_TEXT_ALIGNMENT_CENTER);
            fmt->SetParagraphAlignment(DWRITE_PARAGRAPH_ALIGNMENT_CENTER);
            fmt->SetWordWrapping(DWRITE_WORD_WRAPPING_NO_WRAP);
            if (g_fmt_count < 32) { g_fmts[g_fmt_count++] = {size, align, 600, fmt}; }
        }
    }
    if (!fmt) return;
    // Soft dark drop shadow for legibility over bright blurred wallpaper, then crisp glyph.
    set_color(D2D1::ColorF(0.0f, 0.0f, 0.0f, 0.42f));
    g_rt->DrawText(wbuf, (UINT32)(len - 1), fmt, D2D1::RectF(x, y + 1.2f, x + w, y + h + 1.2f), g_brush);
    set_color(argb_to_d2d(argb));
    g_rt->DrawText(wbuf, (UINT32)(len - 1), fmt, D2D1::RectF(x, y, x + w, y + h), g_brush);
}

} // extern "C"
