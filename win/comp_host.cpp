// PRD §5.2.5 / M0 gate: Tidebar.exe must import no VCRUNTIME140*.dll or MSVCP140.dll.
// PRD-ID: A-01, A-02, F-04
// MSVC headers emit /DEFAULTLIB:msvcprt.lib (dynamic C++ stdlib -> MSVCP140.dll) and
// /DEFAULTLIB:vcruntime.lib (DLL import lib -> VCRUNTIME140.dll) into .drectve.
// Suppress those two defaultlibs, provide libvcruntime.lib (pure static EH/mem runtime)
// explicitly, and implement the tiny non-header STL helpers locally. UCRT itself
// (api-ms-win-crt-* via msvcrt.lib / ucrt.lib) ships inside Windows 11.
#if defined(_WIN32)
#pragma comment(linker, "/nodefaultlib:msvcprt")
#pragma comment(linker, "/nodefaultlib:msvcprt.lib")
#pragma comment(linker, "/nodefaultlib:vcruntime")
#pragma comment(linker, "/nodefaultlib:vcruntime.lib")
#pragma comment(linker, "/DEFAULTLIB:libvcruntime.lib")
#pragma comment(linker, "/alternatename:?_Xlength_error@std@@YAXPEBD@Z=crtimpl_xlength_error")
#pragma comment(linker, "/alternatename:?_Xout_of_range@std@@YAXPEBD@Z=crtimpl_xout_of_range")
#endif

#include <cstdint>
#include <cstddef>
#include <yvals_core.h>
#include <algorithm>
#include <memory>
#include <string>
// <chrono>'s C++20 block pulls <format>/<sstream>/<locale> (and tzdb from MSVCP140.dll);
// Tidebar only uses C++17 chrono::steady_clock/time_point. Include C++20 <xutility>/<string>
// normally FIRST, then include <chrono>'s C++17 body so C++20 concept helpers exist.
#pragma push_macro("_HAS_CXX20")
#undef _HAS_CXX20
#define _HAS_CXX20 0
#include <chrono>
#pragma pop_macro("_HAS_CXX20")

#include "native.h"

#include <windowsx.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <d2d1.h>
#include <d2d1effects.h>

#include <version>
#ifdef __cpp_lib_format
#undef __cpp_lib_format
#endif
#include <winrt/base.h>
#include <dwmapi.h>
#include <sddl.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Foundation.Numerics.h>
#include <winrt/Windows.UI.h>
#include <winrt/Windows.UI.Composition.h>
#include <winrt/Windows.UI.Composition.Desktop.h>
#include <winrt/Windows.Graphics.DirectX.h>
#include <windows.ui.composition.interop.h>
#include <windows.ui.composition.h>

#include <cmath>
#include <string>
#include <vector>
#include <utility>
#include <cstdlib>

extern "C" {
[[noreturn]] void __cdecl crtimpl_xlength_error(const char*) { ExitProcess(3); }
[[noreturn]] void __cdecl crtimpl_xout_of_range(const char*) { ExitProcess(3); }

// Local scalar/wchar search primitives normally pulled from MSVCP140.dll (msvcprt.lib).
const void* __stdcall __std_find_last_trivial_2(const void* f, const void* l, uint16_t v) noexcept {
    const uint16_t* p = static_cast<const uint16_t*>(l);
    const uint16_t* b = static_cast<const uint16_t*>(f);
    while (p != b) { --p; if (*p == v) return p; }
    return l;
}
__declspec(noalias) size_t __stdcall __std_find_last_of_trivial_pos_2(
    const void* h, size_t hl, const void* n, size_t nl) noexcept {
    const uint16_t* hp = static_cast<const uint16_t*>(h);
    const uint16_t* np = static_cast<const uint16_t*>(n);
    if (nl == 0) return static_cast<size_t>(-1);
    for (size_t i = hl; i > 0; --i) {
        uint16_t c = hp[i - 1];
        for (size_t j = 0; j < nl; ++j) if (np[j] == c) return i - 1;
    }
    return static_cast<size_t>(-1);
}
}

namespace std {
[[noreturn]] void __cdecl _Xbad_alloc() { ExitProcess(3); }
}

// Manual declaration avoids <DispatcherQueue.h> IReference header collision under MinGW.
extern "C" {
struct TbDqOpts { unsigned long dwSize; int threadType; int apartmentType; };
__declspec(dllimport) long __stdcall CreateDispatcherQueueController(TbDqOpts, void**);
}

using namespace winrt;
using namespace winrt::Windows::Foundation;
using namespace winrt::Windows::Foundation::Numerics;
using namespace winrt::Windows::UI::Composition;

namespace {

constexpr wchar_t kWndClass[] = L"TidebarGlassWnd";
constexpr wchar_t kWndTitle[] = L"Tidebar";
constexpr float TB_GAP_DIP = 16.0f;
constexpr float TB_RIGHT_PAD_DIP = 24.0f;
constexpr int DQTYPE_THREAD_CURRENT = 2;
constexpr int DQTAT_COM_NONE = 0;
// Glass island visual tree (island composition model after Smooth `compose` glass.rs, MIT/Apache-2.0):
// Live sibling-window blur comes from DWM SetWindowCompositionAttribute Acrylic on the HWND
// (clipped to rounded capsules by SetWindowRgn and hit-tested by WM_NCHITTEST), because on Windows 11
// CreateHostBackdropBrush only samples the desktop wallpaper, not sibling app windows.
// root ├── shadow (CompositionNineGridBrush SpriteVisual)
//      ├── body (ContainerVisual, GeometricClip of rounded rect geometry g)
//      │    ├── backdrop (transparent SpriteVisual, lets DWM Acrylic pass through)
//      │    ├── tint (CompositionLinearGradientBrush)
//      │    └── content (ContainerVisual holding D2D drawing surface for icons/text)
//      ├── rim (ShapeVisual, 1px gradient stroke)
//      └── above (ContainerVisual)
struct Island {
    CompositionPropertySet props{nullptr};
    ContainerVisual root{nullptr};
    ContainerVisual body{nullptr};
    ContainerVisual content{nullptr};
    ContainerVisual above{nullptr};
    CompositionRoundedRectangleGeometry geo{nullptr};
    ShapeVisual rim{nullptr};
    CompositionSpriteShape rimShape{nullptr};
    SpriteVisual shadow{nullptr};
    SpriteVisual backdrop{nullptr};
    SpriteVisual tint{nullptr};
    SpriteVisual surfaceVisual{nullptr};
    CompositionLinearGradientBrush tintBrush{nullptr};
    CompositionLinearGradientBrush rimBrush{nullptr};
    CompositionDrawingSurface surf{nullptr};
    CompositionSurfaceBrush surfBrush{nullptr};
    ABI::Windows::UI::Composition::ICompositionDrawingSurfaceInterop* interop{nullptr};

    float base_w_dip = 0.0f;
    int last_surf_w = 0;
    int last_surf_h = 0;
    float draw_off_x = 0.0f;
    float draw_off_y = 0.0f;

    ID2D1DeviceContext* dc = nullptr;
    ID2D1SolidColorBrush* brush = nullptr;
    bool drawing = false;
};

bool g_inited = false;
bool g_open = false;
HWND g_hwnd = nullptr;
int g_dpi = 96;
float g_scale = 1.0f;
float g_app_w = 40.0f + 66.0f;
float g_clock_x = 40.0f + g_app_w + TB_GAP_DIP;
float g_bar_w = g_clock_x + TB_CLOCK_CAP_W + TB_RIGHT_PAD_DIP;
bool g_dirty_flag = true;
int g_use_24h = 1;
int g_cur_dark = 1;
int g_cur_preset = 0;
int g_hover_apps = -1;
int g_hover_clk = -1;
int g_last_shadow_r = -1;
HANDLE g_single_mutex = nullptr;
HRESULT g_last_hr = S_OK;

uint32_t g_pal_t0 = 0x22203048, g_pal_t1 = 0x340E1424, g_pal_r0 = 0x7CFFFFFF, g_pal_r1 = 0x2EFFFFFF;
float g_pal_sat = 1.55f;

void* g_dq = nullptr;
Compositor g_comp{nullptr};
winrt::Windows::UI::Composition::Desktop::DesktopWindowTarget g_dt{nullptr};
ContainerVisual g_rootVisual{nullptr};
CompositionGraphicsDevice g_gfx{nullptr};
CompositionNineGridBrush g_nineBrush{nullptr};

ID3D11Device* g_d3d = nullptr;
IDXGIDevice* g_dxgi = nullptr;
ID2D1Device* g_d2d = nullptr;
IDWriteFactory* g_dw = nullptr;

Island g_islands[2];

} // namespace

namespace tbinput {
bool handle_mouse(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp, float scale, int64_t now_ms);
bool in_round_rect(float x, float y, float rx, float ry, float rw, float rh, float rr);
}

namespace {

winrt::Windows::UI::Color color_of(uint32_t argb) {
    return winrt::Windows::UI::Color{
        static_cast<uint8_t>((argb >> 24) & 0xFF),
        static_cast<uint8_t>((argb >> 16) & 0xFF),
        static_cast<uint8_t>((argb >> 8) & 0xFF),
        static_cast<uint8_t>(argb & 0xFF)};
}

ExpressionAnimation make_expr(CompositionPropertySet const& props, std::wstring const& code) {
    auto ea = g_comp.CreateExpressionAnimation(hstring(code));
    ea.SetReferenceParameter(L"g", props);
    return ea;
}

void set_prop_scalar(CompositionPropertySet const& props, wchar_t const* name, float target, float damping, int period_ms, bool animate) {
    if (!props) return;
    if (animate) {
        auto sp = g_comp.CreateSpringScalarAnimation();
        sp.DampingRatio(damping);
        sp.Period(TimeSpan{static_cast<int64_t>(period_ms) * 10000LL});
        sp.FinalValue(box_value(target).as<IReference<float>>());
        props.StartAnimation(name, sp);
    } else {
        props.StopAnimation(name);
        props.InsertScalar(name, target);
    }
}

float shadow_reach_px() {
    float r = std::round(13.0f * g_scale);
    return r < 10.0f ? 10.0f : r;
}

void bind_shadow_exprs(Island& L) {
    float R = shadow_reach_px();
    int R_i = static_cast<int>(std::lround(R));
    int DY_i = static_cast<int>(std::lround(R * 0.30f));
    int twoR = R_i * 2;
    auto wi = [](int v) -> std::wstring {
        wchar_t b[24];
        int k = 0;
        unsigned int u = static_cast<unsigned int>(v < 0 ? -v : v);
        if (u == 0) b[k++] = L'0';
        wchar_t tmp[16];
        int t = 0;
        while (u > 0 && t < 16) { tmp[t++] = static_cast<wchar_t>(L'0' + (u % 10)); u /= 10; }
        if (v < 0) b[k++] = L'-';
        while (t > 0) b[k++] = tmp[--t];
        b[k] = L'\0';
        return std::wstring(b);
    };
    std::wstring offExpr = L"Vector3(g.px - g.w * g.ax - ";
    offExpr.append(wi(R_i));
    offExpr.append(L", g.py - g.h * g.ay - ");
    offExpr.append(wi(R_i));
    offExpr.append(L" + ");
    offExpr.append(wi(DY_i));
    offExpr.append(L", 0)");
    std::wstring sizeExpr = L"Vector2(g.w + ";
    sizeExpr.append(wi(twoR));
    sizeExpr.append(L", g.h + ");
    sizeExpr.append(wi(twoR));
    sizeExpr.append(L")");
    L.shadow.StartAnimation(L"Offset", make_expr(L.props, offExpr));
    L.shadow.StartAnimation(L"Size", make_expr(L.props, sizeExpr));
    if (g_nineBrush) L.shadow.Brush(g_nineBrush);
}

CompositionNineGridBrush build_shadow_brush() {
    float R = shadow_reach_px();
    float corner = std::round(10.0f * g_scale);
    int inset = static_cast<int>(R) + static_cast<int>(corner);
    int n = inset * 2 + 2;

    auto surf = g_gfx.CreateDrawingSurface(
        Size{static_cast<float>(n), static_cast<float>(n)},
        winrt::Windows::Graphics::DirectX::DirectXPixelFormat::B8G8R8A8UIntNormalized,
        winrt::Windows::Graphics::DirectX::DirectXAlphaMode::Premultiplied);
    ABI::Windows::UI::Composition::ICompositionDrawingSurfaceInterop* si = nullptr;
    ((::IUnknown*)winrt::get_abi(surf))->QueryInterface(
        __uuidof(ABI::Windows::UI::Composition::ICompositionDrawingSurfaceInterop), (void**)&si);

    if (si) {
        ID2D1DeviceContext* dc = nullptr;
        POINT off{};
        if (SUCCEEDED(si->BeginDraw(nullptr, __uuidof(ID2D1DeviceContext), (void**)&dc, &off)) && dc) {
            dc->SetDpi(96.0f, 96.0f);
            D2D1_MATRIX_3X2_F ident = {1.0f, 0.0f, 0.0f, 1.0f, static_cast<float>(off.x), static_cast<float>(off.y)};
            dc->SetTransform(&ident);
            dc->Clear(D2D1::ColorF(0, 0, 0, 0));

            std::vector<uint32_t> px(static_cast<size_t>(n * n), 0);
            float halfW = n * 0.5f - static_cast<float>(inset);
            float halfH = n * 0.5f - static_cast<float>(inset);
            for (int yy = 0; yy < n; ++yy) {
                for (int xx = 0; xx < n; ++xx) {
                    float cx = static_cast<float>(xx) + 0.5f - n * 0.5f;
                    float cy = static_cast<float>(yy) + 0.5f - n * 0.5f;
                    float qx = std::fabs(cx) - (halfW - corner);
                    float qy = std::fabs(cy) - (halfH - corner);
                    float ox = qx > 0.0f ? qx : 0.0f;
                    float oy = qy > 0.0f ? qy : 0.0f;
                    float inner = (qx < 0.0f && qy < 0.0f) ? (qx > qy ? qx : qy) : 0.0f;
                    float dist = std::sqrt(ox * ox + oy * oy) + inner - corner;
                    float dn = dist / R + 0.12f;
                    if (dn < 0.0f) dn = 0.0f;
                    if (dn > 1.0f) dn = 1.0f;
                    float soft = (1.0f - dn) * (1.0f - dn) * (1.0f - dn) * 0.62f;
                    float tn = dist / (R * 0.22f);
                    if (tn < 0.0f) tn = 0.0f;
                    if (tn > 1.0f) tn = 1.0f;
                    float tight = (1.0f - tn) * (1.0f - tn) * 0.30f;
                    float a = soft + tight;
                    if (a > 0.004f) {
                        float af = a > 1.0f ? 1.0f : a;
                        uint32_t ai = static_cast<uint32_t>(af * 255.0f + 0.5f);
                        px[static_cast<size_t>(yy * n + xx)] = (ai << 24);
                    }
                }
            }
            auto bprops = D2D1::BitmapProperties1(
                D2D1_BITMAP_OPTIONS_NONE,
                D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED));
            ID2D1Bitmap1* bmp = nullptr;
            if (SUCCEEDED(dc->CreateBitmap(D2D1::SizeU(n, n), px.data(), static_cast<UINT32>(n * 4), &bprops, &bmp)) && bmp) {
                dc->DrawBitmap(bmp, D2D1::RectF(0.0f, 0.0f, static_cast<float>(n), static_cast<float>(n)));
                bmp->Release();
            }
            si->EndDraw();
            dc->Release();
        }
        si->Release();
    }

    auto sb = g_comp.CreateSurfaceBrush();
    sb.Surface(surf);
    sb.Stretch(CompositionStretch::Fill);
    auto nine = g_comp.CreateNineGridBrush();
    nine.SetInsets(static_cast<float>(inset));
    nine.Source(sb);
    g_last_shadow_r = static_cast<int>(std::lround(R));
    return nine;
}

// WCA_ACCENT_POLICY (undocumented DWM attribute 19, public user32 entry point used by Explorer/WinUI):
// AccentState 4 = AcrylicBlurBehind (blurs live sibling windows AND wallpaper, unlike HostBackdropBrush).
struct TbAccentPolicy { int AccentState; int AccentFlags; uint32_t GradientColor; int AnimationId; };
struct TbWinCompAttrData { int Attribute; void* Data; unsigned long SizeOfData; };
typedef BOOL (WINAPI* TbSetWCA)(HWND, TbWinCompAttrData*);

void set_acrylic_backdrop(int accent_state, uint32_t abgr) {
    static TbSetWCA setWca = nullptr;
    static bool resolved = false;
    if (!resolved) {
        resolved = true;
        HMODULE u32 = GetModuleHandleW(L"user32.dll");
        if (u32) setWca = reinterpret_cast<TbSetWCA>(GetProcAddress(u32, "SetWindowCompositionAttribute"));
    }
    if (!setWca || !g_hwnd) return;
    TbAccentPolicy p{accent_state, 0, accent_state == 4 ? abgr : 0u, 0};
    TbWinCompAttrData d{19, &p, static_cast<unsigned long>(sizeof(p))};
    setWca(g_hwnd, &d);
}

void apply_accent_preset() {
    if (g_cur_dark != 0) {
        if (g_cur_preset == 1) {
            // CalmGlass dark: low-saturation cool slate frost (distinct from clear LiquidGlass).
            set_acrylic_backdrop(4, (0xAAu << 24) | (0x2Cu << 16) | (0x26u << 8) | 0x22u);
        } else if (g_cur_preset == 2) {
            // Blood dark: smoked ruby/amber warmth with deeper glass base.
            uint32_t base = (0xA6u << 24) | (0x26u << 16) | (0x14u << 8) | 0x62u;
            set_acrylic_backdrop(4, base);
        } else {
            // LiquidGlass dark (PRD §9 default): clean frosted glass with strong text legibility.
            set_acrylic_backdrop(4, (0x78u << 24) | (0x18u << 16) | (0x12u << 8) | 0x0Eu);
        }
    } else {
        if (g_cur_preset == 1) {
            set_acrylic_backdrop(4, (0x9Cu << 24) | (0xFAu << 16) | (0xF6u << 8) | 0xF4u);
        } else if (g_cur_preset == 2) {
            set_acrylic_backdrop(4, (0xA0u << 24) | (0xF0u << 16) | (0xECu << 8) | 0xFFu);
        } else {
            set_acrylic_backdrop(4, (0x98u << 24) | (0xFCu << 16) | (0xF6u << 8) | 0xF2u);
        }
    }
}

void apply_palette_values(uint32_t t0, uint32_t t1, uint32_t r0, uint32_t r1, float sat, int dark, int preset, int use_24h) {
    g_pal_t0 = t0; g_pal_t1 = t1; g_pal_r0 = r0; g_pal_r1 = r1; g_pal_sat = sat;
    g_cur_dark = dark; g_cur_preset = preset; g_use_24h = use_24h;

    for (int i = 0; i < 2; ++i) {
        Island& L = g_islands[i];
        if (!L.tintBrush || !L.rimBrush) continue;
        auto ts = L.tintBrush.ColorStops();
        ts.GetAt(0).Color(color_of(t0));
        ts.GetAt(1).Color(color_of(t1));
        auto rs = L.rimBrush.ColorStops();
        rs.GetAt(0).Color(color_of(r0));
        rs.GetAt(1).Color(color_of(r1));
    }
    apply_accent_preset();
    g_dirty_flag = true;
}

void build_island(Island& L, int index) {
    float winW = std::round(g_bar_w * g_scale);
    float winH = std::round(TB_BAR_H_DIP * g_scale);
    L.base_w_dip = (index == 0) ? g_app_w : TB_CLOCK_CAP_W;
    float centerX = (index == 0 ? (TB_APP_CAP_X + g_app_w * 0.5f) : (g_clock_x + TB_CLOCK_CAP_W * 0.5f)) * g_scale;
    float centerY = (TB_CAP_Y + TB_CAP_H * 0.5f) * g_scale;

    L.props = g_comp.CreatePropertySet();
    L.props.InsertScalar(L"px", centerX);
    L.props.InsertScalar(L"py", centerY);
    L.props.InsertScalar(L"w", L.base_w_dip * g_scale);
    L.props.InsertScalar(L"h", TB_CAP_H * g_scale);
    L.props.InsertScalar(L"r", TB_CAP_R * g_scale);
    L.props.InsertScalar(L"ax", 0.5f);
    L.props.InsertScalar(L"ay", 0.5f);

    L.root = g_comp.CreateContainerVisual();
    L.root.Size(float2{winW, winH});

    L.geo = g_comp.CreateRoundedRectangleGeometry();
    L.geo.StartAnimation(L"Offset", make_expr(L.props, L"Vector2(g.px - g.w * g.ax, g.py - g.h * g.ay)"));
    L.geo.StartAnimation(L"Size", make_expr(L.props, L"Vector2(g.w, g.h)"));
    L.geo.StartAnimation(L"CornerRadius", make_expr(L.props, L"Vector2(Min(g.r, g.h / 2), Min(g.r, g.h / 2))"));

    L.body = g_comp.CreateContainerVisual();
    L.body.Size(float2{winW, winH});
    L.body.Clip(g_comp.CreateGeometricClip(L.geo));

    L.shadow = g_comp.CreateSpriteVisual();
    L.shadow.Brush(g_nineBrush);
    bind_shadow_exprs(L);

    L.backdrop = g_comp.CreateSpriteVisual();
    L.backdrop.StartAnimation(L"Offset", make_expr(L.props, L"Vector3(g.px - g.w * g.ax, g.py - g.h * g.ay, 0)"));
    L.backdrop.StartAnimation(L"Size", make_expr(L.props, L"Vector2(g.w, g.h)"));

    L.tint = g_comp.CreateSpriteVisual();
    L.tintBrush = g_comp.CreateLinearGradientBrush();
    L.tintBrush.StartPoint(float2{0.0f, 0.0f});
    L.tintBrush.EndPoint(float2{0.0f, 1.0f});
    L.tintBrush.ColorStops().Append(g_comp.CreateColorGradientStop(0.0f, color_of(g_pal_t0)));
    L.tintBrush.ColorStops().Append(g_comp.CreateColorGradientStop(1.0f, color_of(g_pal_t1)));
    L.tint.Brush(L.tintBrush);
    L.tint.StartAnimation(L"Offset", make_expr(L.props, L"Vector3(g.px - g.w * g.ax, g.py - g.h * g.ay, 0)"));
    L.tint.StartAnimation(L"Size", make_expr(L.props, L"Vector2(g.w, g.h)"));

    L.backdrop.Brush(g_comp.CreateColorBrush(color_of(0x00000000u)));

    L.content = g_comp.CreateContainerVisual();
    L.content.StartAnimation(L"Offset", make_expr(L.props, L"Vector3(g.px - g.w * g.ax, g.py - g.h * g.ay, 0)"));

    int surfW = (static_cast<int>(std::ceil(L.base_w_dip * g_scale)) + 15) & ~15;
    int surfH = (static_cast<int>(std::ceil(TB_CAP_H * g_scale)) + 15) & ~15;
    L.surf = g_gfx.CreateDrawingSurface(
        Size{static_cast<float>(surfW), static_cast<float>(surfH)},
        winrt::Windows::Graphics::DirectX::DirectXPixelFormat::B8G8R8A8UIntNormalized,
        winrt::Windows::Graphics::DirectX::DirectXAlphaMode::Premultiplied);
    L.surfBrush = g_comp.CreateSurfaceBrush();
    L.surfBrush.Surface(L.surf);
    L.surfBrush.Stretch(CompositionStretch::None);
    L.surfBrush.HorizontalAlignmentRatio(0.0f);
    L.surfBrush.VerticalAlignmentRatio(0.0f);

    L.surfaceVisual = g_comp.CreateSpriteVisual();
    L.surfaceVisual.Offset(float3{0.0f, 0.0f, 0.0f});
    L.surfaceVisual.Size(float2{static_cast<float>(surfW), static_cast<float>(surfH)});
    L.surfaceVisual.Brush(L.surfBrush);
    L.content.Children().InsertAtTop(L.surfaceVisual);
    L.content.Size(float2{static_cast<float>(surfW), static_cast<float>(surfH)});
    L.last_surf_w = surfW;
    L.last_surf_h = surfH;

    ((::IUnknown*)winrt::get_abi(L.surf))->QueryInterface(
        __uuidof(ABI::Windows::UI::Composition::ICompositionDrawingSurfaceInterop), (void**)&L.interop);

    // Order inside body bottom-to-top: backdrop, tint, content.
    L.body.Children().InsertAtTop(L.backdrop);
    L.body.Children().InsertAtTop(L.tint);
    L.body.Children().InsertAtTop(L.content);

    L.rim = g_comp.CreateShapeVisual();
    L.rim.Size(float2{winW, winH});
    auto line = g_comp.CreateRoundedRectangleGeometry();
    line.StartAnimation(L"Offset", make_expr(L.props, L"Vector2(g.px - g.w * g.ax + 0.5, g.py - g.h * g.ay + 0.5)"));
    line.StartAnimation(L"Size", make_expr(L.props, L"Vector2(Max(g.w - 1, 0), Max(g.h - 1, 0))"));
    line.StartAnimation(L"CornerRadius", make_expr(L.props, L"Vector2(Max(Min(g.r, g.h / 2) - 0.5, 0), Max(Min(g.r, g.h / 2) - 0.5, 0))"));
    L.rimShape = g_comp.CreateSpriteShape(line);
    L.rimShape.StrokeThickness(1.0f);
    L.rimBrush = g_comp.CreateLinearGradientBrush();
    L.rimBrush.StartPoint(float2{0.0f, 0.0f});
    L.rimBrush.EndPoint(float2{0.0f, 1.0f});
    L.rimBrush.ColorStops().Append(g_comp.CreateColorGradientStop(0.0f, color_of(g_pal_r0)));
    L.rimBrush.ColorStops().Append(g_comp.CreateColorGradientStop(1.0f, color_of(g_pal_r1)));
    L.rimShape.StrokeBrush(L.rimBrush);
    L.rim.Shapes().Append(L.rimShape);

    L.above = g_comp.CreateContainerVisual();
    L.above.Size(float2{winW, winH});

    // Order bottom-to-top: shadow, body, rim, above.
    L.root.Children().InsertAtTop(L.shadow);
    L.root.Children().InsertAtTop(L.body);
    L.root.Children().InsertAtTop(L.rim);
    L.root.Children().InsertAtTop(L.above);
    L.root.IsVisible(true);

    g_rootVisual.Children().InsertAtTop(L.root);
}

void resize_island_surface(Island& L) {
    int wantW = (static_cast<int>(std::ceil(L.base_w_dip * g_scale)) + 15) & ~15;
    int wantH = (static_cast<int>(std::ceil(TB_CAP_H * g_scale)) + 15) & ~15;
    if (wantW < 8) wantW = 8;
    if (wantH < 8) wantH = 8;
    if (wantW != L.last_surf_w || wantH != L.last_surf_h) {
        if (L.interop) L.interop->Resize(SIZE{wantW, wantH});
        L.surfaceVisual.Size(float2{static_cast<float>(wantW), static_cast<float>(wantH)});
        L.content.Size(float2{static_cast<float>(wantW), static_cast<float>(wantH)});
        L.last_surf_w = wantW;
        L.last_surf_h = wantH;
        g_dirty_flag = true;
    }
}

void rebuild_island_layout(bool animate) {
    float winW = std::round(g_bar_w * g_scale);
    float winH = std::round(TB_BAR_H_DIP * g_scale);
    float R = shadow_reach_px();
    if (static_cast<int>(std::lround(R)) != g_last_shadow_r) {
        g_nineBrush = build_shadow_brush();
    }
    for (int i = 0; i < 2; ++i) {
        Island& L = g_islands[i];
        if (!L.props) continue;
        L.base_w_dip = (i == 0) ? g_app_w : TB_CLOCK_CAP_W;
        float centerX = (i == 0 ? (TB_APP_CAP_X + g_app_w * 0.5f) : (g_clock_x + TB_CLOCK_CAP_W * 0.5f)) * g_scale;
        float centerY = (TB_CAP_Y + TB_CAP_H * 0.5f) * g_scale;
        L.root.Size(float2{winW, winH});
        L.body.Size(float2{winW, winH});
        L.rim.Size(float2{winW, winH});
        L.above.Size(float2{winW, winH});
        set_prop_scalar(L.props, L"px", centerX, 0.84f, 240, animate);
        set_prop_scalar(L.props, L"w", L.base_w_dip * g_scale, 0.84f, 240, animate);
        set_prop_scalar(L.props, L"py", centerY, 0.8f, 220, false);
        set_prop_scalar(L.props, L"r", TB_CAP_R * g_scale, 0.8f, 220, false);
        bind_shadow_exprs(L);
        resize_island_surface(L);
    }
    g_hover_apps = -1;
    g_hover_clk = -1;
    g_dirty_flag = true;
}

} // namespace

namespace tbhost {

HWND hwnd() { return g_hwnd; }
float scale() { return g_scale; }
int dpi() { return g_dpi; }
float app_w_dip() { return g_app_w; }
float clock_x_dip() { return g_clock_x; }
float bar_w_dip() { return g_bar_w; }
bool is_open_flag() { return g_open; }
void set_open_flag(bool v) { g_open = v; }

void apply_window_region() {
    if (!g_hwnd) return;
    auto px = [](float dip) { return static_cast<int>(std::lround(dip * g_scale)); };
    int d = px(TB_CAP_R * 2.0f);
    // Kernel hit-test region: cross-thread WindowFromPoint and real clicks pass through gaps/margins.
    HRGN r1 = CreateRoundRectRgn(px(TB_APP_CAP_X), px(TB_CAP_Y), px(TB_APP_CAP_X + g_app_w), px(TB_CAP_Y + TB_CAP_H), d, d);
    HRGN r2 = CreateRoundRectRgn(px(g_clock_x), px(TB_CAP_Y), px(g_clock_x + TB_CLOCK_CAP_W), px(TB_CAP_Y + TB_CAP_H), d, d);
    HRGN total = CreateRectRgn(0, 0, 0, 0);
    CombineRgn(total, r1, r2, RGN_OR);
    DeleteObject(r1);
    DeleteObject(r2);
    SetWindowRgn(g_hwnd, total, FALSE); // system owns `total` on success
}

void reposition_window() {
    if (!g_hwnd) return;
    int pw = static_cast<int>(std::round(g_bar_w * g_scale));
    int ph = static_cast<int>(std::round(TB_BAR_H_DIP * g_scale));
    MONITORINFO mi{};
    mi.cbSize = sizeof(mi);
    HMONITOR hm = MonitorFromWindow(g_hwnd, MONITOR_DEFAULTTOPRIMARY);
    GetMonitorInfoW(hm, &mi);
    int workW = static_cast<int>(mi.rcWork.right - mi.rcWork.left);
    int gx = static_cast<int>(mi.rcWork.left) + (workW - pw) / 2;
    int gy = static_cast<int>(mi.rcWork.bottom) - ph - static_cast<int>(std::round(16.0f * g_scale));

    RECT cur{};
    GetWindowRect(g_hwnd, &cur);
    if (cur.left != gx || cur.top != gy || (cur.right - cur.left) != pw || (cur.bottom - cur.top) != ph) {
        SetWindowPos(g_hwnd, HWND_TOPMOST, gx, gy, pw, ph, SWP_NOACTIVATE | SWP_SHOWWINDOW);
    }
    apply_window_region();
}

// CompositionDrawingSurface shares a single backing ID2D1DeviceContext per graphics device:
// only ONE surface session may be open on that device at a time. Opening island 1 while island 0
// is inside BeginDraw returns COR_E_INVALIDOPERATION (0x80131509).
// Sessions are therefore opened lazily per island and closed before switching to another island.
static int g_open_island = -1;

void end_open_island() {
    if (g_open_island < 0) return;
    Island& L = g_islands[g_open_island];
    g_open_island = -1;
    if (!L.drawing) return;
    ID2D1DeviceContext* dc = L.dc;
    if (L.brush) { L.brush->Release(); L.brush = nullptr; }
    L.drawing = false;
    if (L.interop) L.interop->EndDraw();
    if (dc) dc->Release();
    L.dc = nullptr;
}

bool open_island_session(int island) {
    if (island < 0 || island > 1 || !g_inited || !g_open) return false;
    end_open_island();
    Island& L = g_islands[island];
    if (!L.interop) return false;

    POINT off{0, 0};
    RECT fullRc{0, 0, L.last_surf_w, L.last_surf_h};
    HRESULT hrB = L.interop->BeginDraw(&fullRc, __uuidof(ID2D1DeviceContext), (void**)&L.dc, &off);
    if (FAILED(hrB) || !L.dc) {
        if (L.dc) { L.dc->Release(); L.dc = nullptr; }
        return false;
    }
    L.drawing = true;
    g_open_island = island;
    L.draw_off_x = static_cast<float>(off.x);
    L.draw_off_y = static_cast<float>(off.y);
    // Keep BeginDraw's identity transform and 96 DPI untouched: callers map capsule-local DIPs to
    // surface pixels (local_dip * scale) and translate by draw_off_x/y via draw_origin().
    L.brush = nullptr;
    L.dc->CreateSolidColorBrush(D2D1::ColorF(1.0f, 1.0f, 1.0f, 1.0f), &L.brush);
    // Content surfaces are composited above Acrylic/tint; clear this surface's dirty rect so
    // repeated sheen fills and moving icons never accumulate into an opaque layer over glass.
    L.dc->Clear(D2D1::ColorF(0.0f, 0.0f, 0.0f, 0.0f));
    return true;
}

bool draw_session_begin() {
    end_open_island();
    for (int i = 0; i < 2; ++i) {
        g_islands[i].dc = nullptr;
        g_islands[i].brush = nullptr;
        g_islands[i].drawing = false;
    }
    return true;
}

ID2D1DeviceContext* draw_context_for(int island) {
    if (island < 0 || island > 1) return nullptr;
    if (g_open_island != island) {
        if (!open_island_session(island)) return nullptr;
    }
    return g_islands[island].drawing ? g_islands[island].dc : nullptr;
}

ID2D1SolidColorBrush* draw_brush_for(int island) {
    if (island < 0 || island > 1) return nullptr;
    if (g_open_island != island) {
        if (!open_island_session(island)) return nullptr;
    }
    return g_islands[island].drawing ? g_islands[island].brush : nullptr;
}

void draw_origin(int island, float& ox, float& oy) {
    if (island < 0 || island > 1) { ox = 0.0f; oy = 0.0f; return; }
    ox = g_islands[island].draw_off_x;
    oy = g_islands[island].draw_off_y;
}

void draw_session_end() {
    end_open_island();
}

void apply_palette(uint32_t t0, uint32_t t1, uint32_t r0, uint32_t r1, float sat, int dark) {
    apply_palette_values(t0, t1, r0, r1, sat, dark, g_cur_preset, g_use_24h);
}

void set_hover_state(int apps_hover, int clock_hover) {
    if (apps_hover == g_hover_apps && clock_hover == g_hover_clk) return;
    g_hover_apps = apps_hover;
    g_hover_clk = clock_hover;
    // Rim & tint brighten through apply_palette_values(hover=1); island geometry stays inside
    // the SetWindowRgn capsule rect so DWM Acrylic blur and hit regions never clip or bleed.
    g_dirty_flag = true;
}

} // namespace tbhost

namespace {

// PRD M0 gate probe: one complete close+reopen cycle of both glass islands (WM_APP+0x51 = 0x8051).
void cycle_islands_once() {
    if (!g_inited || !g_comp || !g_rootVisual) return;
    for (int i = 0; i < 2; ++i) {
        Island& L = g_islands[i];
        if (L.drawing) {
            ID2D1DeviceContext* dc = L.dc;
            if (L.brush) { L.brush->Release(); L.brush = nullptr; }
            L.drawing = false;
            if (L.interop) L.interop->EndDraw();
            if (dc) dc->Release();
            L.dc = nullptr;
        }
        if (L.root) {
            try { g_rootVisual.Children().Remove(L.root); } catch (...) {}
        }
        if (L.interop) { L.interop->Release(); L.interop = nullptr; }
        L = Island{};
    }
    build_island(g_islands[0], 0);
    build_island(g_islands[1], 1);
    rebuild_island_layout(false);
    apply_palette_values(g_pal_t0, g_pal_t1, g_pal_r0, g_pal_r1, g_pal_sat, g_cur_dark, g_cur_preset, g_use_24h);
    tbhost::apply_window_region();
    g_dirty_flag = true;
}

LRESULT CALLBACK WndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
        case 0x8051: // WM_APP + 0x51
            cycle_islands_once();
            return 0;
        case WM_NCHITTEST: {
            if (!g_open) return HTTRANSPARENT;
            POINT pt{GET_X_LPARAM(lp), GET_Y_LPARAM(lp)};
            ScreenToClient(hwnd, &pt);
            float x = static_cast<float>(pt.x) / g_scale;
            float y = static_cast<float>(pt.y) / g_scale;
            bool inApps = tbinput::in_round_rect(x, y, TB_APP_CAP_X, TB_CAP_Y, g_app_w, TB_CAP_H, TB_CAP_R);
            bool inClk = tbinput::in_round_rect(x, y, g_clock_x, TB_CAP_Y, TB_CLOCK_CAP_W, TB_CAP_H, TB_CAP_R);
            return (inApps || inClk) ? HTCLIENT : HTTRANSPARENT;
        }
        case WM_MOUSEACTIVATE:
            return MA_NOACTIVATE;
        case WM_SETCURSOR:
            SetCursor(LoadCursorW(nullptr, MAKEINTRESOURCEW(32512)));
            return TRUE;
        case WM_ERASEBKGND:
            return 1;
        case WM_PAINT: {
            PAINTSTRUCT ps{};
            BeginPaint(hwnd, &ps);
            EndPaint(hwnd, &ps);
            return 0;
        }
        case WM_DPICHANGED: {
            UINT nd = HIWORD(wp);
            if (nd > 0) { g_dpi = static_cast<int>(nd); g_scale = g_dpi / 96.0f; }
            tbhost::reposition_window();
            rebuild_island_layout(false);
            apply_palette_values(g_pal_t0, g_pal_t1, g_pal_r0, g_pal_r1, g_pal_sat, g_cur_dark, g_cur_preset, g_use_24h);
            return 0;
        }
        case WM_CLOSE:
            g_open = false;
            set_acrylic_backdrop(0, 0);
            DestroyWindow(hwnd);
            return 0;
        case WM_DESTROY:
            g_open = false;
            if (hwnd == g_hwnd) g_hwnd = nullptr;
            PostQuitMessage(0);
            return 0;
        default:
            if (tbinput::handle_mouse(hwnd, msg, wp, lp, g_scale, static_cast<int64_t>(GetTickCount64()))) {
                return 0;
            }
            break;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

void destroy_resources() {
    for (int i = 0; i < 2; ++i) {
        if (g_islands[i].drawing) {
            ID2D1DeviceContext* dc = g_islands[i].dc;
            if (g_islands[i].brush) { g_islands[i].brush->Release(); g_islands[i].brush = nullptr; }
            g_islands[i].drawing = false;
            if (g_islands[i].interop) g_islands[i].interop->EndDraw();
            if (dc) dc->Release();
            g_islands[i].dc = nullptr;
        }
        if (g_islands[i].interop) { g_islands[i].interop->Release(); g_islands[i].interop = nullptr; }
        g_islands[i].surf = nullptr;
        g_islands[i].surfBrush = nullptr;
        g_islands[i].surfaceVisual = nullptr;
        g_islands[i].tintBrush = nullptr;
        g_islands[i].rimBrush = nullptr;
        g_islands[i].tint = nullptr;
        g_islands[i].backdrop = nullptr;
        g_islands[i].rimShape = nullptr;
        g_islands[i].rim = nullptr;
        g_islands[i].content = nullptr;
        g_islands[i].body = nullptr;
        g_islands[i].geo = nullptr;
        g_islands[i].shadow = nullptr;
        g_islands[i].above = nullptr;
        g_islands[i].root = nullptr;
        g_islands[i].props = nullptr;
    }
    g_nineBrush = nullptr;
    tbcontent::release_resources();
    tbenum::cleanup();
    g_rootVisual = nullptr;
    g_dt = nullptr;
    g_gfx = nullptr;
    g_comp = nullptr;

    if (g_dw) { g_dw->Release(); g_dw = nullptr; }
    if (g_d2d) { g_d2d->Release(); g_d2d = nullptr; }
    if (g_dxgi) { g_dxgi->Release(); g_dxgi = nullptr; }
    if (g_d3d) { g_d3d->Release(); g_d3d = nullptr; }
    g_inited = false;
    g_open = false;
    if (g_single_mutex) {
        ReleaseMutex(g_single_mutex);
        CloseHandle(g_single_mutex);
        g_single_mutex = nullptr;
    }
}

int fail_tb_init(int code) {
    destroy_resources();
    return code;
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_init(float logical_w, float logical_h) {
    (void)logical_h;
    if (g_inited && g_open) return 1;
    g_last_hr = S_OK;

#if defined(__cpp_exceptions)
    try {
#else
    {
#endif
        SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        {
            wchar_t mname[192];
            const wchar_t mprefix[] = L"Local\\Tidebar.SingleInstance.";
            size_t mp = 0;
            while (mprefix[mp]) { mname[mp] = mprefix[mp]; ++mp; }
            HANDLE tok = nullptr;
            if (OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &tok)) {
                DWORD need = 0;
                GetTokenInformation(tok, TokenUser, nullptr, 0, &need);
                alignas(16) uint8_t tbuf[256];
                if (need > 0 && need <= sizeof(tbuf) && GetTokenInformation(tok, TokenUser, tbuf, sizeof(tbuf), &need)) {
                    auto* tu = reinterpret_cast<TOKEN_USER*>(tbuf);
                    wchar_t* sstr = nullptr;
                    if (ConvertSidToStringSidW(tu->User.Sid, &sstr) && sstr) {
                        size_t sq = 0;
                        while (sstr[sq] && mp + 1 < 192) { mname[mp++] = sstr[sq++]; }
                        LocalFree(sstr);
                    }
                }
                CloseHandle(tok);
            }
            mname[mp] = L'\0';
            g_single_mutex = CreateMutexW(nullptr, TRUE, mname);
        }
        if (!g_single_mutex || GetLastError() == ERROR_ALREADY_EXISTS) {
            if (g_single_mutex) { CloseHandle(g_single_mutex); g_single_mutex = nullptr; }
            return -12;
        }
        winrt::init_apartment(winrt::apartment_type::multi_threaded);

        TbDqOpts opts{sizeof(TbDqOpts), DQTYPE_THREAD_CURRENT, DQTAT_COM_NONE};
        g_last_hr = static_cast<HRESULT>(CreateDispatcherQueueController(opts, &g_dq));
        if (FAILED(g_last_hr)) return fail_tb_init(-1);

        g_comp = Compositor();

        UINT32 flags = D3D11_CREATE_DEVICE_BGRA_SUPPORT;
        g_last_hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, flags, nullptr, 0,
                                      D3D11_SDK_VERSION, &g_d3d, nullptr, nullptr);
        if (FAILED(g_last_hr)) {
            g_last_hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_WARP, nullptr, flags, nullptr, 0,
                                          D3D11_SDK_VERSION, &g_d3d, nullptr, nullptr);
        }
        if (FAILED(g_last_hr) || !g_d3d) return fail_tb_init(-2);

        g_last_hr = g_d3d->QueryInterface(__uuidof(IDXGIDevice), reinterpret_cast<void**>(&g_dxgi));
        if (FAILED(g_last_hr) || !g_dxgi) return fail_tb_init(-3);

        D2D1_CREATION_PROPERTIES cp{};
        cp.threadingMode = D2D1_THREADING_MODE_SINGLE_THREADED;
        cp.debugLevel = D2D1_DEBUG_LEVEL_NONE;
        cp.options = D2D1_DEVICE_CONTEXT_OPTIONS_NONE;
        g_last_hr = D2D1CreateDevice(g_dxgi, &cp, &g_d2d);
        if (FAILED(g_last_hr) || !g_d2d) return fail_tb_init(-4);

        g_last_hr = DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED, __uuidof(IDWriteFactory),
                                        reinterpret_cast<::IUnknown**>(&g_dw));
        if (FAILED(g_last_hr) || !g_dw) return fail_tb_init(-5);

        ABI::Windows::UI::Composition::ICompositorInterop* ci = nullptr;
        ((::IUnknown*)winrt::get_abi(g_comp))->QueryInterface(
            __uuidof(ABI::Windows::UI::Composition::ICompositorInterop), (void**)&ci);
        if (!ci) return fail_tb_init(-6);
        ABI::Windows::UI::Composition::ICompositionGraphicsDevice* gfxRaw = nullptr;
        g_last_hr = ci->CreateGraphicsDevice(static_cast<::IUnknown*>(g_d2d), &gfxRaw);
        ci->Release();
        if (FAILED(g_last_hr) || !gfxRaw) return fail_tb_init(-7);
        g_gfx = CompositionGraphicsDevice(reinterpret_cast<void*>(gfxRaw), take_ownership_from_abi);

        g_dpi = static_cast<int>(GetDpiForSystem());
        if (g_dpi <= 0) g_dpi = 96;
        g_scale = static_cast<float>(g_dpi) / 96.0f;

        g_bar_w = logical_w > 100.0f ? logical_w : (TB_APP_CAP_X + g_app_w + TB_GAP_DIP + TB_CLOCK_CAP_W + TB_RIGHT_PAD_DIP);
        g_clock_x = g_bar_w - TB_CLOCK_CAP_W - TB_RIGHT_PAD_DIP;
        g_app_w = g_clock_x - TB_APP_CAP_X - TB_GAP_DIP;

        WNDCLASSEXW wc{};
        wc.cbSize = sizeof(wc);
        wc.lpfnWndProc = WndProc;
        wc.hInstance = GetModuleHandleW(nullptr);
        wc.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512));
        wc.hbrBackground = nullptr;
        wc.lpszClassName = kWndClass;
        RegisterClassExW(&wc);

        int pw = static_cast<int>(std::round(g_bar_w * g_scale));
        int ph = static_cast<int>(std::round(TB_BAR_H_DIP * g_scale));
        MONITORINFO mi{};
        mi.cbSize = sizeof(mi);
        GetMonitorInfoW(MonitorFromPoint(POINT{0, 0}, MONITOR_DEFAULTTOPRIMARY), &mi);
        int gx = mi.rcWork.left + ((mi.rcWork.right - mi.rcWork.left) - pw) / 2;
        int gy = mi.rcWork.bottom - ph - static_cast<int>(std::round(16.0f * g_scale));

        // Standard redirection HWND hosts DWM SWCA Acrylic blur behind the WinRT Compositor islands.
        g_hwnd = CreateWindowExW(
            WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            kWndClass, kWndTitle, WS_POPUP,
            gx, gy, pw, ph,
            nullptr, nullptr, GetModuleHandleW(nullptr), nullptr);
        if (!g_hwnd) { g_last_hr = HRESULT_FROM_WIN32(GetLastError()); return fail_tb_init(-8); }

        BOOL darkAttr = TRUE;
        DwmSetWindowAttribute(g_hwnd, 20 /*DWMWA_USE_IMMERSIVE_DARK_MODE*/, &darkAttr, sizeof(darkAttr));

        ABI::Windows::UI::Composition::Desktop::ICompositorDesktopInterop* di = nullptr;
        ((::IUnknown*)winrt::get_abi(g_comp))->QueryInterface(
            __uuidof(ABI::Windows::UI::Composition::Desktop::ICompositorDesktopInterop), (void**)&di);
        if (!di) return fail_tb_init(-9);
        ABI::Windows::UI::Composition::Desktop::IDesktopWindowTarget* dtRaw = nullptr;
        g_last_hr = di->CreateDesktopWindowTarget(g_hwnd, TRUE, &dtRaw);
        di->Release();
        if (FAILED(g_last_hr) || !dtRaw) return fail_tb_init(-10);
        g_dt = winrt::Windows::UI::Composition::Desktop::DesktopWindowTarget(reinterpret_cast<void*>(dtRaw), take_ownership_from_abi);

        g_rootVisual = g_comp.CreateContainerVisual();
        g_rootVisual.Size(float2{static_cast<float>(pw), static_cast<float>(ph)});

        ABI::Windows::UI::Composition::ICompositionTarget* rt = nullptr;
        ((::IUnknown*)dtRaw)->QueryInterface(
            __uuidof(ABI::Windows::UI::Composition::ICompositionTarget), (void**)&rt);
        if (!rt) return fail_tb_init(-11);
        rt->put_Root(reinterpret_cast<ABI::Windows::UI::Composition::IVisual*>(winrt::get_abi(g_rootVisual)));
        rt->Release();

        g_nineBrush = build_shadow_brush();
        build_island(g_islands[0], 0);
        build_island(g_islands[1], 1);

        tbcontent::init_resources(nullptr, g_dw);

        g_open = true;
        g_inited = true;
        g_dirty_flag = true;
        ShowWindow(g_hwnd, SW_SHOWNOACTIVATE);
        UpdateWindow(g_hwnd);
        SetWindowPos(g_hwnd, HWND_TOPMOST, gx, gy, pw, ph, SWP_NOACTIVATE | SWP_SHOWWINDOW);
        tbhost::apply_window_region();
        return 1;
#if defined(__cpp_exceptions)
    } catch (winrt::hresult_error const& e) {
        g_last_hr = e.code();
        destroy_resources();
        return -100;
    } catch (...) {
        g_last_hr = E_FAIL;
        destroy_resources();
        return -101;
    }
#endif
}

__declspec(dllexport) void tb_close() {
    g_open = false;
    if (g_hwnd) {
        DestroyWindow(g_hwnd);
        g_hwnd = nullptr;
    }
    destroy_resources();
}

__declspec(dllexport) int32_t tb_is_open() { return g_open ? 1 : 0; }

__declspec(dllexport) int32_t tb_last_error_hr() { return static_cast<int32_t>(g_last_hr); }

__declspec(dllexport) void tb_sync_layout(float app_w, float clock_x, float bar_w) {
    g_app_w = app_w;
    g_clock_x = clock_x;
    g_bar_w = bar_w;
    tbhost::reposition_window();
    rebuild_island_layout(true);
    g_rootVisual.Size(float2{std::round(g_bar_w * g_scale), std::round(TB_BAR_H_DIP * g_scale)});
}

__declspec(dllexport) void tb_set_palette(int32_t preset, int32_t dark, int32_t use_24h,
                                          uint32_t t0, uint32_t t1, uint32_t r0, uint32_t r1, float sat) {
    apply_palette_values(t0, t1, r0, r1, sat, dark, preset, use_24h);
}

__declspec(dllexport) void tb_set_hover(int32_t apps_hover, int32_t clock_hover) {
    tbhost::set_hover_state(apps_hover, clock_hover);
}

__declspec(dllexport) void tb_set_middle_mode(int32_t mode) {
    tbenum::set_middle_mode(mode);
    char buf[16]{};
    // Optional env override for tests / power users without UI (TIDEBAR_MIDDLE=close|cycle|new).
    DWORD n = GetEnvironmentVariableA("TIDEBAR_MIDDLE", buf, sizeof(buf));
    if (n > 0 && n < sizeof(buf)) {
        std::string s(buf, n);
        for (auto& c : s) c = static_cast<char>(towlower(c));
        if (s == "close") tbenum::set_middle_mode(1);
        else if (s == "cycle") tbenum::set_middle_mode(2);
        else if (s == "new") tbenum::set_middle_mode(0);
    }
}

__declspec(dllexport) int32_t tb_refresh_windows() {
    return tbenum::refresh();
}

__declspec(dllexport) int32_t tb_group_epoch() {
    return tbenum::epoch();
}

__declspec(dllexport) int32_t tb_group_flags(int32_t index) {
    return tbenum::flags(index);
}

__declspec(dllexport) int32_t tb_group_action(int32_t index, int32_t action) {
    int r = tbenum::action(index, action);
    g_dirty_flag = true;
    return r;
}

__declspec(dllexport) void tb_draw_begin() {
    tbhost::draw_session_begin();
}

__declspec(dllexport) void tb_draw_end() {
    tbhost::draw_session_end();
}

__declspec(dllexport) int32_t tb_take_dirty() {
    int v = g_dirty_flag ? 1 : 0;
    g_dirty_flag = false;
    return v;
}

} // extern "C"
