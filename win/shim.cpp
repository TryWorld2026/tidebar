// Tidebar native Win32 + DWM + DirectComposition + Direct2D/DirectWrite shim.
// Pure C ABI consumed by src/bridge.blood. Built with clang C++17 (LLVM-MinGW compatible).
// Uses direct COM C++ calls (no hand-written vtable offsets in Blood).

#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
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
#ifndef DWMWA_SYSTEMBACKDROP_TYPE
#define DWMWA_SYSTEMBACKDROP_TYPE 38
#endif
#ifndef DWMWA_USE_IMMERSIVE_DARK_MODE
#define DWMWA_USE_IMMERSIVE_DARK_MODE 20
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

static HWND g_hwnd = nullptr;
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
static TbEvent g_events[128];
static int g_ev_head = 0;
static int g_ev_count = 0;

struct FmtEntry { float size; int align; int weight; IDWriteTextFormat* fmt; };
static FmtEntry g_fmts[32];
static int g_fmt_count = 0;

template <typename T> static void safe_release(T*& p) {
    if (p) { p->Release(); p = nullptr; }
}

static void push_event(int32_t kind, float x, float y, int32_t wheel = 0) {
    if (g_ev_count >= 128) return;
    int idx = (g_ev_head + g_ev_count) % 128;
    g_events[idx] = TbEvent{kind, x, y, wheel, 0};
    g_ev_count++;
}

static D2D1_COLOR_F argb_color(uint32_t argb) {
    float a = float((argb >> 24) & 0xFFu) / 255.0f;
    float r = float((argb >> 16) & 0xFFu) / 255.0f;
    float g = float((argb >> 8) & 0xFFu) / 255.0f;
    float b = float(argb & 0xFFu) / 255.0f;
    return D2D1::ColorF(r, g, b, a);
}

static void log_step(const char* tag, long hr) {
    char buf[160];
    snprintf(buf, sizeof(buf), "[tidebar] %s hr=0x%08lX gle=%lu\n", tag, (unsigned long)hr, GetLastError());
    OutputDebugStringA(buf);
}

static void apply_dwm_styles(bool dark) {
    if (!g_hwnd) return;
    int corner = 2; // DWMWCP_ROUND
    DwmSetWindowAttribute(g_hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, &corner, sizeof(corner));
    int dark_mode = dark ? 1 : 0;
    DwmSetWindowAttribute(g_hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, &dark_mode, sizeof(dark_mode));

    // Acrylic blur-behind via SetWindowCompositionAttribute (ACCENT_ENABLE_ACRYLICBLURBEHIND=4).
    // accent_flags = 0 avoids drawing the legacy 1px border line. DWM system backdrop type is
    // explicitly disabled so DComp's premultiplied-alpha swapchain composites cleanly over the blur.
    int backdrop_type = 0; // DWMSBT_NONE
    DwmSetWindowAttribute(g_hwnd, DWMWA_SYSTEMBACKDROP_TYPE, &backdrop_type, sizeof(backdrop_type));
    HMODULE u32 = GetModuleHandleW(L"user32.dll");
    using SWCA = BOOL (WINAPI*)(HWND, TbWindowCompositionAttribData*);
    SWCA swca = u32 ? reinterpret_cast<SWCA>(GetProcAddress(u32, "SetWindowCompositionAttribute")) : nullptr;
    if (swca) {
        TbAccentPolicy policy{4, 0, dark ? 0x38243032u : 0x46EEF4FAu, 0};
        TbWindowCompositionAttribData data{WCA_ACCENT_POLICY, &policy, sizeof(policy)};
        BOOL ok = swca(g_hwnd, &data);
        if (!ok) log_step("SetWindowCompositionAttribute", (long)GetLastError());
    }
    SetWindowPos(g_hwnd, nullptr, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED);
}

static bool create_rt() {
    safe_release(g_brush);
    safe_release(g_rt);
    if (!g_swap || !g_d2d) return false;
    IDXGISurface* surf = nullptr;
    HRESULT hr = g_swap->GetBuffer(0, IID_PPV_ARGS(&surf));
    if (FAILED(hr)) return false;
    D2D1_RENDER_TARGET_PROPERTIES props = D2D1::RenderTargetProperties(
        D2D1_RENDER_TARGET_TYPE_DEFAULT,
        D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED));
    hr = g_d2d->CreateDxgiSurfaceRenderTarget(surf, &props, &g_rt);
    safe_release(surf);
    if (FAILED(hr)) return false;
    g_rt->SetDpi(96.0f, 96.0f);
    if (g_brush == nullptr) {
        hr = g_rt->CreateSolidColorBrush(D2D1::ColorF(1, 1, 1, 1), &g_brush);
    }
    return SUCCEEDED(hr);
}

static LRESULT CALLBACK wnd_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
        case WM_CREATE:
            g_open = true;
            return 0;
        case WM_MOUSEMOVE: {
            float x = float(short(LOWORD(lp)));
            float y = float(short(HIWORD(lp)));
            if (g_dpi > 0) { x = x * 96.0f / float(g_dpi); y = y * 96.0f / float(g_dpi); }
            TRACKMOUSEEVENT tme{sizeof(tme), TME_LEAVE, hwnd, 0};
            TrackMouseEvent(&tme);
            push_event(3, x, y);
            return 0;
        }
        case WM_MOUSELEAVE: {
            push_event(4, -1000.0f, -1000.0f);
            return 0;
        }
        case WM_LBUTTONDOWN: {
            SetCapture(hwnd);
            float x = float(short(LOWORD(lp))) * 96.0f / float(g_dpi);
            float y = float(short(HIWORD(lp))) * 96.0f / float(g_dpi);
            push_event(1, x, y);
            return 0;
        }
        case WM_LBUTTONUP: {
            ReleaseCapture();
            float x = float(short(LOWORD(lp))) * 96.0f / float(g_dpi);
            float y = float(short(HIWORD(lp))) * 96.0f / float(g_dpi);
            push_event(2, x, y);
            return 0;
        }
        case WM_MOUSEWHEEL:
            push_event(5, 0.0f, 0.0f, GET_WHEEL_DELTA_WPARAM(wp));
            return 0;
        case WM_KEYDOWN:
            if (wp == VK_ESCAPE) push_event(9, 0.0f, 0.0f);
            return 0;
        case WM_DPICHANGED: {
            g_dpi = HIWORD(wp);
            RECT* r = reinterpret_cast<RECT*>(lp);
            SetWindowPos(hwnd, nullptr, r->left, r->top, r->right - r->left, r->bottom - r->top, SWP_NOZORDER | SWP_NOACTIVATE);
            return 0;
        }
        case WM_CLOSE:
            g_open = false;
            DestroyWindow(hwnd);
            return 0;
        case WM_DESTROY:
            g_open = false;
            return 0;
        default:
            return DefWindowProcW(hwnd, msg, wp, lp);
    }
}

static IDWriteTextFormat* get_format(float size, int align, int weight) {
    for (int i = 0; i < g_fmt_count; i++) {
        if (g_fmts[i].size == size && g_fmts[i].align == align && g_fmts[i].weight == weight) {
            return g_fmts[i].fmt;
        }
    }
    if (g_fmt_count >= 32 || !g_dwrite) return nullptr;
    IDWriteTextFormat* fmt = nullptr;
    HRESULT hr = g_dwrite->CreateTextFormat(L"Segoe UI", nullptr,
        static_cast<DWRITE_FONT_WEIGHT>(weight), DWRITE_FONT_STYLE_NORMAL, DWRITE_FONT_STRETCH_NORMAL,
        size, L"zh-CN", &fmt);
    if (FAILED(hr) || !fmt) return nullptr;
    DWRITE_TEXT_ALIGNMENT ta = align == 1 ? DWRITE_TEXT_ALIGNMENT_CENTER : (align == 2 ? DWRITE_TEXT_ALIGNMENT_TRAILING : DWRITE_TEXT_ALIGNMENT_LEADING);
    fmt->SetTextAlignment(ta);
    fmt->SetParagraphAlignment(DWRITE_PARAGRAPH_ALIGNMENT_CENTER);
    fmt->SetWordWrapping(DWRITE_WORD_WRAPPING_NO_WRAP);
    g_fmts[g_fmt_count++] = FmtEntry{size, align, weight, fmt};
    return fmt;
}




extern "C" {

__declspec(dllexport) int32_t tb_init(float logical_w, float logical_h) {
    SetProcessDPIAware();
    WNDCLASSEXW wc{};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = wnd_proc;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = L"TidebarGlassTryWnd";
    wc.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512));
    RegisterClassExW(&wc);

    UINT dpi = 96;
    HDC dc = GetDC(nullptr);
    if (dc) { dpi = GetDeviceCaps(dc, LOGPIXELSY); ReleaseDC(nullptr, dc); }
    g_dpi = int(dpi);
    int pw = int(std::lround(logical_w * float(g_dpi) / 96.0f));
    int ph = int(std::lround(logical_h * float(g_dpi) / 96.0f));

    MONITORINFO mi{sizeof(mi)};
    GetMonitorInfoW(MonitorFromPoint(POINT{0, 0}, MONITOR_DEFAULTTOPRIMARY), &mi);
    int mx = mi.rcWork.left + ((mi.rcWork.right - mi.rcWork.left) - pw) / 2;
    int my = mi.rcWork.top + int((mi.rcWork.bottom - mi.rcWork.top) * 0.58);

    DWORD exstyle = WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOREDIRECTIONBITMAP;
    g_hwnd = CreateWindowExW(exstyle,
        wc.lpszClassName, L"Tidebar Glass Preview", WS_POPUP,
        mx, my, pw, ph, nullptr, nullptr, wc.hInstance, nullptr);
    if (!g_hwnd) return -1;

    // IMPORTANT: WS_EX_NOREDIRECTIONBITMAP with DirectComposition gives clean Acrylic backdrop.

    D3D_FEATURE_LEVEL fl = D3D_FEATURE_LEVEL_11_0;
    UINT flags = D3D11_CREATE_DEVICE_BGRA_SUPPORT;
    HRESULT hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, flags, nullptr, 0, D3D11_SDK_VERSION, &g_dev, &fl, &g_ctx);
    if (FAILED(hr)) {
        hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_WARP, nullptr, flags, nullptr, 0, D3D11_SDK_VERSION, &g_dev, &fl, &g_ctx);
    }
    if (FAILED(hr) || !g_dev) return -2;

    // Create DComp device via DXGI device
    IDXGIDevice* dxgi_dev = nullptr;
    if (SUCCEEDED(g_dev->QueryInterface(IID_PPV_ARGS(&dxgi_dev)))) {
        IDCompositionDevice* dc_dev = nullptr;
        if (SUCCEEDED(DCompositionCreateDevice(dxgi_dev, __uuidof(IDCompositionDevice), reinterpret_cast<void**>(&dc_dev)))) {
            g_dcomp = dc_dev;
        }
        safe_release(dxgi_dev);
    }
    if (!g_dcomp) return -3;

    if (FAILED(D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, __uuidof(ID2D1Factory1), nullptr, reinterpret_cast<void**>(&g_d2d))) || !g_d2d) return -4;
    if (FAILED(DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED, __uuidof(IDWriteFactory), reinterpret_cast<IUnknown**>(&g_dwrite))) || !g_dwrite) return -5;

    // Swapchain + visual target (dcomp already created)
    IDXGIDevice* dxgi_dev2 = nullptr;
    IDXGIAdapter* adapter = nullptr;
    IDXGIFactory2* factory = nullptr;
    if (SUCCEEDED(g_dev->QueryInterface(IID_PPV_ARGS(&dxgi_dev2))) && dxgi_dev2) {
        dxgi_dev2->GetAdapter(&adapter);
        safe_release(dxgi_dev2);
    }
    if (adapter) { adapter->GetParent(IID_PPV_ARGS(&factory)); safe_release(adapter); }
    if (factory) {
        DXGI_SWAP_CHAIN_DESC1 sd{};
        sd.Width = (UINT)pw;
        sd.Height = (UINT)ph;
        sd.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
        sd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
        sd.BufferCount = 2;
        sd.SwapEffect = DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL;
        sd.AlphaMode = DXGI_ALPHA_MODE_PREMULTIPLIED;
        sd.SampleDesc.Count = 1;
        hr = factory->CreateSwapChainForComposition(g_dev, &sd, nullptr, &g_swap);
        safe_release(factory);
    }
    if (FAILED(hr) || !g_swap) { log_step("CreateSwapChainForComposition", (long)hr); return -6; }
    hr = g_dcomp->CreateTargetForHwnd(g_hwnd, TRUE, &g_target);
    if (FAILED(hr)) { log_step("CreateTargetForHwnd", (long)hr); return -7; }
    hr = g_dcomp->CreateVisual(&g_visual);
    if (FAILED(hr)) { log_step("CreateVisual", (long)hr); return -8; }
    g_visual->SetContent(g_swap);
    g_target->SetRoot(g_visual);
    g_dcomp->Commit();

    if (!create_rt()) { log_step("create_rt", -1); return -9; }

    apply_dwm_styles(true);
    ShowWindow(g_hwnd, SW_SHOWNOACTIVATE);
    UpdateWindow(g_hwnd);
    return 1;
}

__declspec(dllexport) void tb_close() {
    g_open = false;
    if (g_in_draw && g_rt) { g_rt->EndDraw(); g_in_draw = false; }
    safe_release(g_brush);
    safe_release(g_rt);
    safe_release(g_target);
    safe_release(g_visual);
    safe_release(g_swap);
    safe_release(g_dcomp);
    safe_release(g_d2d);
    safe_release(g_dwrite);
    safe_release(g_ctx);
    safe_release(g_dev);
    for (int i = 0; i < g_fmt_count; i++) safe_release(g_fmts[i].fmt);
    g_fmt_count = 0;
    if (g_hwnd) { DestroyWindow(g_hwnd); g_hwnd = nullptr; }
}

__declspec(dllexport) int32_t tb_is_open() { return g_open ? 1 : 0; }

__declspec(dllexport) int32_t tb_pump() {
    MSG msg;
    while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
        if (msg.message == WM_QUIT) { g_open = false; return 0; }
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    return g_open ? 1 : 0;
}

__declspec(dllexport) int32_t tb_poll_event(TbEvent* out) {
    if (!out || g_ev_count == 0) return 0;
    *out = g_events[g_ev_head];
    g_ev_head = (g_ev_head + 1) % 128;
    g_ev_count--;
    return 1;
}

__declspec(dllexport) void tb_draw_begin() {
    if (!g_rt || !g_dcomp) return;
    // Reconcile DPI changes / size changes if swapchain buffer differs from client
    RECT cr{};
    GetClientRect(g_hwnd, &cr);
    UINT cw = UINT(cr.right - cr.left);
    UINT ch = UINT(cr.bottom - cr.top);
    DXGI_SWAP_CHAIN_DESC1 desc{};
    g_swap->GetDesc1(&desc);
    if (cw > 0 && ch > 0 && (desc.Width != cw || desc.Height != ch)) {
        if (g_in_draw) { g_rt->EndDraw(); g_in_draw = false; }
        safe_release(g_rt);
        safe_release(g_brush);
        HRESULT hr = g_swap->ResizeBuffers(2, cw, ch, DXGI_FORMAT_B8G8R8A8_UNORM, 0);
        if (SUCCEEDED(hr)) {
            // Re-fetch dpi on resize
            HDC dc = GetDC(g_hwnd);
            if (dc) { g_dpi = GetDeviceCaps(dc, LOGPIXELSY); ReleaseDC(g_hwnd, dc); }
            create_rt();
            g_dcomp->Commit();
        }
    }
    g_rt->BeginDraw();
    g_in_draw = true;
    // Clear fully transparent so DWM Acrylic backdrop shines through
    g_rt->Clear(D2D1::ColorF(0.0f, 0.0f, 0.0f, 0.0f));
    g_rt->SetTransform(D2D1::Matrix3x2F::Scale(float(g_dpi) / 96.0f, float(g_dpi) / 96.0f));
}

__declspec(dllexport) void tb_draw_round_rect(float x, float y, float w, float h, float radius, uint32_t argb) {
    if (!g_rt || !g_brush || !g_in_draw) return;
    g_brush->SetColor(argb_color(argb));
    g_rt->FillRoundedRectangle(D2D1::RoundedRect(D2D1::RectF(x, y, x + w, y + h), radius, radius), g_brush);
}

__declspec(dllexport) void tb_draw_round_stroke(float x, float y, float w, float h, float radius, float thickness, uint32_t argb) {
    if (!g_rt || !g_brush || !g_in_draw) return;
    g_brush->SetColor(argb_color(argb));
    g_rt->DrawRoundedRectangle(D2D1::RoundedRect(D2D1::RectF(x, y, x + w, y + h), radius, radius), g_brush, thickness);
}

__declspec(dllexport) void tb_draw_circle(float cx, float cy, float r, uint32_t argb) {
    if (!g_rt || !g_brush || !g_in_draw) return;
    g_brush->SetColor(argb_color(argb));
    g_rt->FillEllipse(D2D1::Ellipse(D2D1::Point2F(cx, cy), r, r), g_brush);
}

__declspec(dllexport) void tb_draw_text(const uint8_t* text, size_t text_len, float x, float y, float w, float h, float size, uint32_t argb, int32_t align) {
    if (!g_rt || !g_brush || !g_in_draw || !text || text_len == 0) return;
    int wlen = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(text), int(text_len), nullptr, 0);
    if (wlen <= 0 || wlen > 1024) return;
    wchar_t wbuf[1025];
    MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(text), int(text_len), wbuf, wlen);
    wbuf[wlen] = L'\0';
    IDWriteTextFormat* fmt = get_format(size, align, 600);
    if (!fmt) return;
    g_brush->SetColor(argb_color(argb));
    g_rt->DrawText(wbuf, UINT32(wlen), fmt, D2D1::RectF(x, y, x + w, y + h), g_brush, D2D1_DRAW_TEXT_OPTIONS_NONE);
}

// Polished vector app icons (no external icon files needed in M0):
// 0 = File Explorer (warm amber folder), 1 = Terminal (slate dark window + prompt), 2 = Edge-like wave (blue/cyan).
__declspec(dllexport) void tb_draw_app_icon(int32_t slot, float cx, float cy, float size) {
    if (!g_rt || !g_brush || !g_in_draw) return;
    float half = size * 0.5f;
    auto rr = [&](float x, float y, float w, float h, float r, uint32_t c) {
        g_brush->SetColor(argb_color(c));
        g_rt->FillRoundedRectangle(D2D1::RoundedRect(D2D1::RectF(cx + x * half, cy + y * half, cx + (x + w) * half, cy + (y + h) * half), r * half, r * half), g_brush);
    };
    if (slot == 0) {
        // Folder
        rr(-0.82f, -0.62f, 0.62f, 0.34f, 0.18f, 0xFFF5B82E);
        rr(-0.82f, -0.38f, 1.64f, 1.02f, 0.24f, 0xFFFFD15C);
        rr(-0.82f, -0.20f, 1.64f, 0.84f, 0.24f, 0xFFFFE08A);
    } else if (slot == 1) {
        rr(-0.82f, -0.72f, 1.64f, 1.44f, 0.28f, 0xFF202632);
        rr(-0.82f, -0.72f, 1.64f, 0.34f, 0.22f, 0xFF39435A);
        g_brush->SetColor(argb_color(0xFF7EE787));
        g_rt->DrawLine(D2D1::Point2F(cx - 0.46f * half, cy - 0.02f * half), D2D1::Point2F(cx - 0.14f * half, cy + 0.22f * half), g_brush, half * 0.18f);
        g_rt->DrawLine(D2D1::Point2F(cx - 0.14f * half, cy + 0.22f * half), D2D1::Point2F(cx - 0.46f * half, cy + 0.46f * half), g_brush, half * 0.18f);
        g_rt->DrawLine(D2D1::Point2F(cx + 0.06f * half, cy + 0.46f * half), D2D1::Point2F(cx + 0.48f * half, cy + 0.46f * half), g_brush, half * 0.16f);
    } else if (slot == 2) {
        g_brush->SetColor(argb_color(0xFF1D8CF8));
        g_rt->FillEllipse(D2D1::Ellipse(D2D1::Point2F(cx, cy), half * 0.86f, half * 0.86f), g_brush);
        g_brush->SetColor(argb_color(0xFF63E2C6));
        g_rt->FillEllipse(D2D1::Ellipse(D2D1::Point2F(cx - half * 0.16f, cy + half * 0.10f), half * 0.60f, half * 0.56f), g_brush);
        g_brush->SetColor(argb_color(0xFF1D8CF8));
        g_rt->FillEllipse(D2D1::Ellipse(D2D1::Point2F(cx - half * 0.06f, cy + half * 0.24f), half * 0.36f, half * 0.26f), g_brush);
    } else {
        // Fallback accent dot
        g_brush->SetColor(argb_color(0xFF62C4FF));
        g_rt->FillEllipse(D2D1::Ellipse(D2D1::Point2F(cx, cy), half * 0.8f, half * 0.8f), g_brush);
    }
}

__declspec(dllexport) void tb_draw_end() {
    if (!g_rt || !g_in_draw) return;
    HRESULT hr = g_rt->EndDraw();
    g_in_draw = false;
    if (FAILED(hr)) log_step("EndDraw", (long)hr);
    if (hr == D2DERR_RECREATE_TARGET) {
        create_rt();
        g_dcomp->Commit();
        return;
    }
    HRESULT pr = g_swap->Present(1, 0);
    if (FAILED(pr)) log_step("Present", (long)pr);
    g_dcomp->Commit();
}

__declspec(dllexport) int32_t tb_local_minutes() {
    SYSTEMTIME st{};
    GetLocalTime(&st);
    return int32_t(st.wHour) * 60 + int32_t(st.wMinute);
}

__declspec(dllexport) void tb_set_dark(int32_t dark) {
    apply_dwm_styles(dark != 0);
}

__declspec(dllexport) void tb_launch_app(int32_t slot) {
    const wchar_t* target = L"explorer.exe";
    if (slot == 1) target = L"wt.exe";
    else if (slot == 2) target = L"msedge.exe";
    HINSTANCE r = ShellExecuteW(g_hwnd, L"open", target, nullptr, nullptr, SW_SHOWNORMAL);
    if (reinterpret_cast<INT_PTR>(r) <= 32 && slot == 1) {
        ShellExecuteW(g_hwnd, L"open", L"cmd.exe", nullptr, nullptr, SW_SHOWNORMAL);
    }
}

__declspec(dllexport) void tb_sleep_ms(int32_t ms) {
    if (ms > 0) Sleep(DWORD(ms));
}

} // extern "C"
