// PRD-ID: A-01, A-02, A-06, X-02, F-04
// Windows.UI.Composition host: glass surface table, DComp materials (Live acrylic / blurred wallpaper / solid),
// per-surface content atlas, drop-shadow companion window, DPI scaling and window region.
//
// M0 gate: Tidebar.exe must import no VCRUNTIME140*.dll or MSVCP140.dll.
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
#pragma push_macro("_HAS_CXX20")
#undef _HAS_CXX20
#define _HAS_CXX20 0
#include <chrono>
#include <cwchar>
#pragma pop_macro("_HAS_CXX20")

#include "native.h"

#include <windowsx.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <d2d1.h>
#include <d2d1effects.h>
#include <wincodec.h>
#include <objbase.h>
#include <shlobj.h>
#include <shellapi.h>
#include <imm.h>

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
#include <vector>
#include <utility>
#include <cstdlib>

extern "C" {
[[noreturn]] void __cdecl crtimpl_xlength_error(const char*) { ExitProcess(3); }
[[noreturn]] void __cdecl crtimpl_xout_of_range(const char*) { ExitProcess(3); }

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

} // extern "C"
// Vectorized trivial find/search kernels the MSVC STL headers call out to (they live in
// msvcprt, which this static-CRT app does not link). Scalar fallbacks with the STL's signatures.
template <typename T>
static const void* __stdcall tb_find_trivial(const void* f, const void* l, T v) noexcept {
    const T* p = static_cast<const T*>(f);
    const T* e = static_cast<const T*>(l);
    while (p != e) { if (*p == v) return p; ++p; }
    return l;
}
template <typename T>
static const void* __stdcall tb_find_last_trivial(const void* f, const void* l, T v) noexcept {
    const T* p = static_cast<const T*>(l);
    const T* b = static_cast<const T*>(f);
    while (p != b) { --p; if (*p == v) return p; }
    return l;
}
template <typename T>
static const void* __stdcall tb_search_trivial(const void* f1, const void* l1, const void* f2, size_t n2) noexcept {
    const T* h = static_cast<const T*>(f1);
    const T* hend = static_cast<const T*>(l1);
    const T* nd = static_cast<const T*>(f2);
    if (n2 == 0) return f1;
    size_t hn = static_cast<size_t>(hend - h);
    if (n2 > hn) return l1;
    for (size_t i = 0; i + n2 <= hn; ++i) {
        size_t j = 0;
        while (j < n2 && h[i + j] == nd[j]) ++j;
        if (j == n2) return h + i;
    }
    return l1;
}

extern "C" {
const void* __stdcall __std_find_trivial_1(const void* f, const void* l, uint8_t v) noexcept { return tb_find_trivial<uint8_t>(f, l, v); }
const void* __stdcall __std_find_trivial_2(const void* f, const void* l, uint16_t v) noexcept { return tb_find_trivial<uint16_t>(f, l, v); }
const void* __stdcall __std_find_trivial_4(const void* f, const void* l, uint32_t v) noexcept { return tb_find_trivial<uint32_t>(f, l, v); }
const void* __stdcall __std_find_trivial_8(const void* f, const void* l, uint64_t v) noexcept { return tb_find_trivial<uint64_t>(f, l, v); }
const void* __stdcall __std_find_last_trivial_1(const void* f, const void* l, uint8_t v) noexcept { return tb_find_last_trivial<uint8_t>(f, l, v); }
const void* __stdcall __std_find_last_trivial_4(const void* f, const void* l, uint32_t v) noexcept { return tb_find_last_trivial<uint32_t>(f, l, v); }
const void* __stdcall __std_find_last_trivial_8(const void* f, const void* l, uint64_t v) noexcept { return tb_find_last_trivial<uint64_t>(f, l, v); }
const void* __stdcall __std_search_1(const void* f1, const void* l1, const void* f2, size_t n2) noexcept { return tb_search_trivial<uint8_t>(f1, l1, f2, n2); }
const void* __stdcall __std_search_2(const void* f1, const void* l1, const void* f2, size_t n2) noexcept { return tb_search_trivial<uint16_t>(f1, l1, f2, n2); }
const void* __stdcall __std_search_4(const void* f1, const void* l1, const void* f2, size_t n2) noexcept { return tb_search_trivial<uint32_t>(f1, l1, f2, n2); }
const void* __stdcall __std_search_8(const void* f1, const void* l1, const void* f2, size_t n2) noexcept { return tb_search_trivial<uint64_t>(f1, l1, f2, n2); }
}

namespace std {
[[noreturn]] void __cdecl _Xbad_alloc() { ExitProcess(3); }
}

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
constexpr wchar_t kBackClass[] = L"TidebarShadowWnd";
constexpr wchar_t kWndTitle[] = L"Tidebar";
constexpr int DQTYPE_THREAD_CURRENT = 2;
constexpr int DQTAT_COM_NONE = 0;

// Surface visual tree (island composition model after Smooth `compose` glass.rs, MIT/Apache-2.0):
// Live sibling-window blur comes from DWM SWCA Acrylic on the HWND (clipped to rounded surfaces by
// SetWindowRgn and hit-tested by WM_NCHITTEST); Wallpaper/Solid materials swap the backdrop brush.
// root (ContainerVisual, clipped to content of the window)
//   └── surface (ContainerVisual, per-surface visibility)
//        ├── body (ContainerVisual, GeometricClip of rounded rect geo)
//        │    ├── backdrop (SpriteVisual: transparent | blurred wallpaper | solid)
//        │    ├── tint (SpriteVisual, linear gradient)
//        │    └── content (ContainerVisual holding D2D drawing surface)
//        └── rim (ShapeVisual, 1px gradient stroke)
// Shadows live in the companion back window (behind the glass window, click-through).
struct Surface {
    ContainerVisual root{nullptr};
    ContainerVisual body{nullptr};
    ContainerVisual content{nullptr};
    CompositionRoundedRectangleGeometry geo{nullptr};
    CompositionRoundedRectangleGeometry rimGeo{nullptr};
    ShapeVisual rim{nullptr};
    CompositionSpriteShape rimShape{nullptr};
    SpriteVisual backdrop{nullptr};
    SpriteVisual tint{nullptr};
    CompositionLinearGradientBrush tintBrush{nullptr};
    CompositionLinearGradientBrush rimBrush{nullptr};
    SpriteVisual surfaceVisual{nullptr};
    CompositionDrawingSurface surf{nullptr};
    CompositionSurfaceBrush surfBrush{nullptr};
    ABI::Windows::UI::Composition::ICompositionDrawingSurfaceInterop* interop{nullptr};

    int surf_w = 16;
    int surf_h = 16;
    float draw_off_x = 0.0f;
    float draw_off_y = 0.0f;

    ID2D1DeviceContext* dc = nullptr;
    ID2D1SolidColorBrush* brush = nullptr;
    bool drawing = false;
};

bool g_inited = false;
bool g_open = false;
HWND g_hwnd = nullptr;
HWND g_back = nullptr;
int g_dpi = 96;
float g_scale = 1.0f;

float g_win_w_dip = 700.0f;
float g_win_h_dip = 170.0f;
int g_win_pos = 0; // 0 = bottom edge, 1 = top edge
float g_win_margin_dip = 12.0f;
float g_win_xoff_dip = 0.0f; // horizontal offset from the centered position (X-02 drag)
float g_win_tuck_dip = 0.0f; // vertical auto-hide slide in DIP (A-09): 0 shown, h+margin-3 hidden
// Alt+Tab switcher overlay (D-01 / B-04): when on, the main HWND is temporarily moved/resized
// to a centered overlay (surface 12) instead of the bar; place_windows/apply_surface use these.
bool g_overlay = false;
float g_ov_w_dip = 1100.0f;
float g_ov_h_dip = 720.0f;

TbSurfSpec g_spec[TB_MAX_SURFACES];
bool g_region_dirty = true;
bool g_dirty_flag = true;
// G3: optional content-mapping bounds per surface (window DIPs). While the panel glass
// (surface 11) grows out of / retracts into the bar, Blood keeps drawing the panel body at its
// final rect; those commands map to this surface through the bounds while the rounded body
// clip (and the window region) follow the animated spec rect. Draw mapping only: region,
// clipping and hit-testing keep using g_spec.
bool g_surf_bounds_on[TB_MAX_SURFACES]{};
float g_surf_bounds[TB_MAX_SURFACES][4]{};

// Style state pushed by Blood.
int g_preset = 0;
int g_dark = 1;
int g_material = 0; // 0 Live, 1 Wallpaper, 2 Solid
uint32_t g_t0 = 0x8C222A3C, g_t1 = 0x900E1420;
uint32_t g_r0 = 0x40FFFFFF, g_r1 = 0x13FFFFFF;
uint32_t g_solid = 0xE61A1B22;
uint32_t g_acrylic = 0x7818100E;
float g_shadow = 1.0f;

// Auto-hide / menu state (E-02, A-07, A-09).
bool g_bar_visible = true;
// 0 preset, 1 dark, 2 material, 3 tier, 4 pos, 5 autohide, 6 clock, 7 h24, 8 apps,
// 9 show_desk, 10 radius override DIP (0 = automatic), 11 extra icon gap DIP (F-05),
// 12 motion feel (0 springy, 1 calm), 13 speed tier (0 fast, 1 normal, 2 slow),
// 21 glass strength percent, 22 E-01 system-info island toggle.
int g_menu_state[23] = {0, 0, 0, 1, 0, 0, 1, 1, 1, 1, 0, 0, 0, 1, 0, 0x6366F1, 0, 0, 0, 0, 0, 64, 1};
// A-03/X-11: taskbar relation mode shown as a checkmark in the 安全与任务栏 submenu
// (0 coexist default, 1 replace/hidden). Never persisted: every launch starts in coexist.
int g_task_mode = 0;
// C-06 / S6e: Home card visibility mask (default 191 = all cards except weather, bit6),
// pushed by Blood via tb_set_home_cards_mask; drives the "Home 卡片显示开关" checkmarks.
int g_home_cards_mask = 191;
// Pass 2B (B-04): Start-menu custom display switches mask (bit0 显示「最近添加」,
// bit1 显示「最常用」, bit2 显示「推荐文件」; default 7 = all on), pushed via
// tb_set_start_custom_mask; drives the "开始菜单自定义" submenu checkmarks.
int g_start_custom_mask = 7;
// Pass 2B (U-09): Stash cross-restart persistence toggle (default 0 = session-only),
// pushed via tb_set_stash_persist; drives the cmd 511 checkmark in 安全与任务栏.
int g_stash_persist = 0;
// Pass 2C (C-01): central capsule menu checkmark (cmd 313; default on = event-driven mode),
// pushed via tb_set_pill_menu_checked. Kept separate from g_menu_state[23] on purpose:
// set_menu_state keeps its original 23-argument signature.
int g_pill_menu_checked = 1;
// Pass 2C (C-03/B6c): timer-finished chime menu checkmark (cmd 319; default on).
int g_sound_menu_checked = 1;

// Centered bar x on the work area plus the horizontal drag offset, clamped to the work area.
int bar_x_on_work(const RECT& work, int pw) {
    long long x = static_cast<long long>(work.left) + (static_cast<long long>(work.right - work.left) - pw) / 2 +
                  static_cast<long long>(std::lround(g_win_xoff_dip * g_scale));
    long long lo = work.left;
    long long hi = static_cast<long long>(work.right) - pw;
    if (hi < lo) hi = lo;
    if (x < lo) x = lo;
    if (x > hi) x = hi;
    return static_cast<int>(x);
}

std::wstring settings_dir() {
    std::wstring out;
    PWSTR p = nullptr;
    if (SUCCEEDED(SHGetKnownFolderPath(FOLDERID_RoamingAppData, 0, nullptr, &p)) && p) {
        out = p;
        CoTaskMemFree(p);
    }
    if (out.empty()) {
        wchar_t buf[MAX_PATH]{};
        DWORD n = GetEnvironmentVariableW(L"APPDATA", buf, MAX_PATH);
        if (n > 0) out.assign(buf, n);
    }
    if (!out.empty()) out += L"\\Tidebar";
    return out;
}

HANDLE g_single_mutex = nullptr;
HRESULT g_last_hr = S_OK;

void* g_dq = nullptr;
Compositor g_comp{nullptr};
winrt::Windows::UI::Composition::Desktop::DesktopWindowTarget g_dt{nullptr};
winrt::Windows::UI::Composition::Desktop::DesktopWindowTarget g_backDt{nullptr};
ContainerVisual g_rootVisual{nullptr};
ContainerVisual g_backRoot{nullptr};
CompositionGraphicsDevice g_gfx{nullptr};
CompositionNineGridBrush g_nineBrush{nullptr};
CompositionColorBrush g_transparentBrush{nullptr};
CompositionColorBrush g_solidBrush{nullptr};
CompositionSurfaceBrush g_wpBrush{nullptr};
SpriteVisual g_shadowVis[TB_MAX_SURFACES]{
    nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr,
    nullptr, nullptr, nullptr, nullptr, nullptr};

ID3D11Device* g_d3d = nullptr;
IDXGIDevice* g_dxgi = nullptr;
ID2D1Device* g_d2d = nullptr;
IDWriteFactory* g_dw = nullptr;

Surface g_surfaces[TB_MAX_SURFACES];

// Wallpaper sampling (48x27 blurred sample grid + a small blurred backdrop surface).
uint8_t g_wpPixels[TB_WP_W * TB_WP_H * 4]{};
bool g_wpSampled = false;
std::wstring g_wpPath;
uint64_t g_wpStamp = 0;
bool g_wpSurfReady = false;
CompositionDrawingSurface g_wpSurf{nullptr};
ABI::Windows::UI::Composition::ICompositionDrawingSurfaceInterop* g_wpInterop = nullptr;
int g_wpSurfW = 0;
int g_wpSurfH = 0;

// Hover preview cards (A-06): one DWM live thumbnail per card slot, registered on the main HWND.
constexpr int TB_PREV_SLOTS = 4;
struct PrevThumb {
    HTHUMBNAIL th = nullptr;
    HWND src = nullptr;
    int group = -1;
    int wi = -1;
    RECT rc{0, 0, 0, 0};
};
PrevThumb g_prevThumbs[TB_PREV_SLOTS];

void preview_unregister_all() {
    for (int i = 0; i < TB_PREV_SLOTS; ++i) {
        if (g_prevThumbs[i].th && g_hwnd) DwmUnregisterThumbnail(g_prevThumbs[i].th);
        g_prevThumbs[i] = PrevThumb{};
    }
}

// Alt+Tab switcher live thumbnails (D-01 / X-07): one DWM thumbnail per visible card, any HWND.
constexpr int TB_SW_SLOTS = 16;
struct SwThumb {
    HTHUMBNAIL th = nullptr;
    HWND src = nullptr;
    RECT rc{0, 0, 0, 0};
};
SwThumb g_swThumbs[TB_SW_SLOTS];

void sw_unregister_all() {
    for (int i = 0; i < TB_SW_SLOTS; ++i) {
        if (g_swThumbs[i].th && g_hwnd) DwmUnregisterThumbnail(g_swThumbs[i].th);
        g_swThumbs[i] = SwThumb{};
    }
}

inline float eff_win_w() { return g_overlay ? g_ov_w_dip : g_win_w_dip; }
inline float eff_win_h() { return g_overlay ? g_ov_h_dip : g_win_h_dip; }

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

float shadow_reach_px() {
    float r = std::round(34.0f * g_scale);
    return r < 12.0f ? 12.0f : r;
}

CompositionNineGridBrush build_shadow_brush() {
    float R = shadow_reach_px();
    float corner = std::round(22.0f * g_scale);
    int inset = static_cast<int>(std::lround(R + corner));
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
    return nine;
}

// WCA_ACCENT_POLICY (DWM attribute 19, public user32 entry point used by Explorer/WinUI):
// AccentState 4 = AcrylicBlurBehind (blurs live sibling windows AND wallpaper).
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
    uint32_t wca_color = (abgr & 0xFF00FF00u) | ((abgr & 0x000000FFu) << 16) | ((abgr >> 16) & 0x000000FFu);
    TbAccentPolicy p{accent_state, 0, accent_state == 4 ? wca_color : 0u, 0};
    TbWinCompAttrData d{19, &p, static_cast<unsigned long>(sizeof(p))};
    setWca(g_hwnd, &d);
}

// ---------- Wallpaper sampling (WIC) ----------

std::wstring query_wallpaper_path() {
    wchar_t buf[MAX_PATH * 4]{};
    if (SystemParametersInfoW(SPI_GETDESKWALLPAPER, static_cast<UINT>(MAX_PATH * 4 - 1), buf, 0) && buf[0]) {
        return buf;
    }
    return L"";
}

uint64_t file_stamp(const std::wstring& p) {
    if (p.empty()) return 0;
    WIN32_FILE_ATTRIBUTE_DATA fad{};
    if (!GetFileAttributesExW(p.c_str(), GetFileExInfoStandard, &fad)) return 0;
    uint64_t t = (static_cast<uint64_t>(fad.ftLastWriteTime.dwHighDateTime) << 32) | fad.ftLastWriteTime.dwLowDateTime;
    uint64_t s = (static_cast<uint64_t>(fad.nFileSizeHigh) << 32) | fad.nFileSizeLow;
    return t ^ (s << 7);
}

void fill_solid_wallpaper() {
    COLORREF c = GetSysColor(COLOR_DESKTOP);
    uint8_t r = static_cast<uint8_t>(GetRValue(c));
    uint8_t g = static_cast<uint8_t>(GetGValue(c));
    uint8_t b = static_cast<uint8_t>(GetBValue(c));
    if (r == 0 && g == 0 && b == 0) { r = 0x20; g = 0x26; b = 0x3a; }
    for (int i = 0; i < TB_WP_W * TB_WP_H; ++i) {
        g_wpPixels[i * 4 + 0] = r;
        g_wpPixels[i * 4 + 1] = g;
        g_wpPixels[i * 4 + 2] = b;
        g_wpPixels[i * 4 + 3] = 255;
    }
}

bool load_wallpaper_samples(const std::wstring& path) {
    if (path.empty()) return false;
    IWICImagingFactory* fac = nullptr;
    HRESULT hr = CoCreateInstance(CLSID_WICImagingFactory2, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&fac));
    if (FAILED(hr) || !fac) {
        hr = CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&fac));
    }
    if (FAILED(hr) || !fac) return false;

    bool ok = false;
    IWICBitmapDecoder* dec = nullptr;
    IWICBitmapFrameDecode* frame = nullptr;
    IWICBitmapScaler* scaler = nullptr;
    IWICFormatConverter* conv = nullptr;
    if (SUCCEEDED(fac->CreateDecoderFromFilename(path.c_str(), nullptr, GENERIC_READ,
                                                 WICDecodeMetadataCacheOnDemand, &dec)) && dec &&
        SUCCEEDED(dec->GetFrame(0, &frame)) && frame &&
        SUCCEEDED(fac->CreateBitmapScaler(&scaler)) && scaler &&
        SUCCEEDED(scaler->Initialize(frame, TB_WP_W, TB_WP_H, WICBitmapInterpolationModeFant)) &&
        SUCCEEDED(fac->CreateFormatConverter(&conv)) && conv &&
        SUCCEEDED(conv->Initialize(scaler, GUID_WICPixelFormat32bppBGRA, WICBitmapDitherTypeNone,
                                   nullptr, 0.0, WICBitmapPaletteTypeCustom))) {
        std::vector<uint8_t> tmp(static_cast<size_t>(TB_WP_W * TB_WP_H * 4), 0);
        UINT cb = static_cast<UINT>(tmp.size());
        if (SUCCEEDED(conv->CopyPixels(nullptr, TB_WP_W * 4, cb, tmp.data()))) {
            for (int i = 0; i < TB_WP_W * TB_WP_H; ++i) {
                g_wpPixels[i * 4 + 0] = tmp[i * 4 + 2];
                g_wpPixels[i * 4 + 1] = tmp[i * 4 + 1];
                g_wpPixels[i * 4 + 2] = tmp[i * 4 + 0];
                g_wpPixels[i * 4 + 3] = 255;
            }
            ok = true;
        }
    }
    if (conv) conv->Release();
    if (scaler) scaler->Release();
    if (frame) frame->Release();
    if (dec) dec->Release();
    fac->Release();
    return ok;
}

void sample_wallpaper(bool force) {
    std::wstring path = query_wallpaper_path();
    uint64_t stamp = file_stamp(path);
    if (!force && g_wpSampled && path == g_wpPath && stamp == g_wpStamp) return;
    g_wpSampled = true;
    g_wpPath = path;
    g_wpStamp = stamp;
    if (!load_wallpaper_samples(path)) fill_solid_wallpaper();
}

void refresh_wallpaper_samples() {
    sample_wallpaper(true);
}

// Separable box blur over the 48x27 sample grid; 3 passes approximate a soft gaussian.
void blur_samples(std::vector<float>& rgb) {
    const int W = TB_WP_W;
    const int H = TB_WP_H;
    const int R = 3;
    std::vector<float> tmp(rgb.size(), 0.0f);
    for (int pass = 0; pass < 3; ++pass) {
        for (int y = 0; y < H; ++y) {
            for (int x = 0; x < W; ++x) {
                float sr = 0.0f, sg = 0.0f, sb = 0.0f;
                int cnt = 0;
                for (int k = -R; k <= R; ++k) {
                    int xx = x + k;
                    if (xx < 0) xx = 0;
                    if (xx >= W) xx = W - 1;
                    size_t o = static_cast<size_t>((y * W + xx) * 3);
                    sr += rgb[o]; sg += rgb[o + 1]; sb += rgb[o + 2];
                    ++cnt;
                }
                size_t d = static_cast<size_t>((y * W + x) * 3);
                tmp[d] = sr / static_cast<float>(cnt);
                tmp[d + 1] = sg / static_cast<float>(cnt);
                tmp[d + 2] = sb / static_cast<float>(cnt);
            }
        }
        for (int y = 0; y < H; ++y) {
            for (int x = 0; x < W; ++x) {
                float sr = 0.0f, sg = 0.0f, sb = 0.0f;
                int cnt = 0;
                for (int k = -R; k <= R; ++k) {
                    int yy = y + k;
                    if (yy < 0) yy = 0;
                    if (yy >= H) yy = H - 1;
                    size_t o = static_cast<size_t>((yy * W + x) * 3);
                    sr += tmp[o]; sg += tmp[o + 1]; sb += tmp[o + 2];
                    ++cnt;
                }
                size_t d = static_cast<size_t>((y * W + x) * 3);
                rgb[d] = sr / static_cast<float>(cnt);
                rgb[d + 1] = sg / static_cast<float>(cnt);
                rgb[d + 2] = sb / static_cast<float>(cnt);
            }
        }
    }
}

void bilinear_sample(const std::vector<float>& rgb, float u, float v, float out[3]) {
    float fx = u * static_cast<float>(TB_WP_W) - 0.5f;
    float fy = v * static_cast<float>(TB_WP_H) - 0.5f;
    if (fx < 0.0f) fx = 0.0f;
    if (fy < 0.0f) fy = 0.0f;
    if (fx > TB_WP_W - 1.0f) fx = TB_WP_W - 1.0f;
    if (fy > TB_WP_H - 1.0f) fy = TB_WP_H - 1.0f;
    int x0 = static_cast<int>(fx), y0 = static_cast<int>(fy);
    int x1 = x0 + 1 < TB_WP_W ? x0 + 1 : x0;
    int y1 = y0 + 1 < TB_WP_H ? y0 + 1 : y0;
    float tx = fx - static_cast<float>(x0);
    float ty = fy - static_cast<float>(y0);
    for (int c = 0; c < 3; ++c) {
        float a = rgb[static_cast<size_t>((y0 * TB_WP_W + x0) * 3 + c)];
        float b = rgb[static_cast<size_t>((y0 * TB_WP_W + x1) * 3 + c)];
        float cc = rgb[static_cast<size_t>((y1 * TB_WP_W + x0) * 3 + c)];
        float d = rgb[static_cast<size_t>((y1 * TB_WP_W + x1) * 3 + c)];
        out[c] = (a * (1.0f - tx) + b * tx) * (1.0f - ty) + (cc * (1.0f - tx) + d * tx) * ty;
    }
}

void rebuild_wallpaper_surface() {
    if (!g_inited || !g_gfx || !g_hwnd || !g_d2d) return;
    if (!g_wpSampled) sample_wallpaper(true);
    RECT wr{};
    GetWindowRect(g_hwnd, &wr);
    int pw = wr.right - wr.left;
    int ph = wr.bottom - wr.top;
    if (pw < 16) pw = 16;
    if (ph < 16) ph = 16;

    MONITORINFO mi{};
    mi.cbSize = sizeof(mi);
    HMONITOR hm = MonitorFromWindow(g_hwnd, MONITOR_DEFAULTTOPRIMARY);
    GetMonitorInfoW(hm, &mi);
    float monW = static_cast<float>(mi.rcMonitor.right - mi.rcMonitor.left);
    float monH = static_cast<float>(mi.rcMonitor.bottom - mi.rcMonitor.top);
    if (monW < 1.0f) monW = 1.0f;
    if (monH < 1.0f) monH = 1.0f;

    int sw = pw / 3;
    int sh = ph / 3;
    if (sw < 24) sw = 24;
    if (sh < 8) sh = 8;
    if (sw > 900) sw = 900;
    if (sh > 600) sh = 600;

    if (!g_wpBrush) {
        g_wpBrush = g_comp.CreateSurfaceBrush();
        g_wpBrush.Stretch(CompositionStretch::Fill);
    }
    if (!g_wpSurfReady || sw != g_wpSurfW || sh != g_wpSurfH) {
        if (g_wpInterop) { g_wpInterop->Release(); g_wpInterop = nullptr; }
        g_wpSurf = g_gfx.CreateDrawingSurface(
            Size{static_cast<float>(sw), static_cast<float>(sh)},
            winrt::Windows::Graphics::DirectX::DirectXPixelFormat::B8G8R8A8UIntNormalized,
            winrt::Windows::Graphics::DirectX::DirectXAlphaMode::Premultiplied);
        ((::IUnknown*)winrt::get_abi(g_wpSurf))->QueryInterface(
            __uuidof(ABI::Windows::UI::Composition::ICompositionDrawingSurfaceInterop), (void**)&g_wpInterop);
        g_wpBrush.Surface(g_wpSurf);
        g_wpSurfW = sw;
        g_wpSurfH = sh;
        g_wpSurfReady = true;
    }
    if (!g_wpInterop) return;

    std::vector<float> rgb(static_cast<size_t>(TB_WP_W * TB_WP_H * 3), 0.0f);
    for (int i = 0; i < TB_WP_W * TB_WP_H; ++i) {
        rgb[i * 3 + 0] = static_cast<float>(g_wpPixels[i * 4 + 0]);
        rgb[i * 3 + 1] = static_cast<float>(g_wpPixels[i * 4 + 1]);
        rgb[i * 3 + 2] = static_cast<float>(g_wpPixels[i * 4 + 2]);
    }
    blur_samples(rgb);

    std::vector<uint32_t> px(static_cast<size_t>(sw * sh), 0xFF000000u);
    for (int y = 0; y < sh; ++y) {
        for (int x = 0; x < sw; ++x) {
            float scrX = static_cast<float>(wr.left) + (static_cast<float>(x) + 0.5f) / static_cast<float>(sw) * static_cast<float>(pw);
            float scrY = static_cast<float>(wr.top) + (static_cast<float>(y) + 0.5f) / static_cast<float>(sh) * static_cast<float>(ph);
            float u = (scrX - static_cast<float>(mi.rcMonitor.left)) / monW;
            float v = (scrY - static_cast<float>(mi.rcMonitor.top)) / monH;
            float c[3];
            bilinear_sample(rgb, u, v, c);
            auto cl = [](float f) -> uint32_t {
                int iv = static_cast<int>(f + 0.5f);
                return static_cast<uint32_t>(iv < 0 ? 0 : iv > 255 ? 255 : iv);
            };
            uint32_t r = cl(c[0]), g = cl(c[1]), b = cl(c[2]);
            // premultiplied BGRA, alpha 255
            px[static_cast<size_t>(y * sw + x)] = 0xFF000000u | (r << 16) | (g << 8) | b;
        }
    }

    ID2D1DeviceContext* dc = nullptr;
    POINT off{};
    RECT full{0, 0, sw, sh};
    if (SUCCEEDED(g_wpInterop->BeginDraw(&full, __uuidof(ID2D1DeviceContext), (void**)&dc, &off)) && dc) {
        dc->Clear(D2D1::ColorF(0, 0, 0, 0));
        auto bprops = D2D1::BitmapProperties1(
            D2D1_BITMAP_OPTIONS_NONE,
            D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED));
        ID2D1Bitmap1* bmp = nullptr;
        if (SUCCEEDED(dc->CreateBitmap(D2D1::SizeU(sw, sh), px.data(), static_cast<UINT32>(sw * 4), &bprops, &bmp)) && bmp) {
            D2D1_RECT_F dst = D2D1::RectF(static_cast<float>(off.x), static_cast<float>(off.y),
                                          static_cast<float>(off.x + sw), static_cast<float>(off.y + sh));
            dc->DrawBitmap(bmp, dst, 1.0f, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, nullptr);
            bmp->Release();
        }
        g_wpInterop->EndDraw();
        dc->Release();
    }
}

// ---------- Surface construction & geometry ----------

void resize_surface_atlas(Surface& L, float wpx, float hpx) {
    int needW = (static_cast<int>(std::ceil(wpx)) + 15) & ~15;
    int needH = (static_cast<int>(std::ceil(hpx)) + 15) & ~15;
    if (needW < 16) needW = 16;
    if (needH < 16) needH = 16;
    int tw = needW;
    int th = needH;
    // Hysteresis: grow immediately, shrink only when clearly oversized (avoids atlas churn while springs move).
    if (tw < L.surf_w && tw + 64 > L.surf_w) tw = L.surf_w;
    if (th < L.surf_h && th + 64 > L.surf_h) th = L.surf_h;
    if (tw == L.surf_w && th == L.surf_h) return;
    if (L.interop) L.interop->Resize(SIZE{tw, th});
    if (L.surfaceVisual) {
        L.surfaceVisual.Size(float2{static_cast<float>(tw), static_cast<float>(th)});
        L.content.Size(float2{static_cast<float>(tw), static_cast<float>(th)});
    }
    L.surf_w = tw;
    L.surf_h = th;
    g_dirty_flag = true;
}

void apply_surface(int i) {
    if (i < 0 || i >= TB_MAX_SURFACES) return;
    Surface& L = g_surfaces[i];
    if (!L.root || !g_comp) return;
    const TbSurfSpec& s = g_spec[i];
    float S = g_scale;
    float x = s.x * S;
    float y = s.y * S;
    float w = s.w * S;
    float h = s.h * S;
    float rr = s.r;
    if (rr > s.w * 0.5f) rr = s.w * 0.5f;
    if (rr > s.h * 0.5f) rr = s.h * 0.5f;
    float r = rr * S;
    if (r < 0.0f) r = 0.0f;
    float winW = eff_win_w() * S;
    float winH = eff_win_h() * S;
    bool vis = s.visible && s.w > 0.5f && s.h > 0.5f;

    L.root.IsVisible(vis);
    L.root.Size(float2{winW, winH});
    L.body.Size(float2{winW, winH});
    L.rim.Size(float2{winW, winH});

    L.geo.Offset(float2{x, y});
    L.geo.Size(float2{w, h});
    L.geo.CornerRadius(float2{r, r});

    L.rimGeo.Offset(float2{x + 0.5f, y + 0.5f});
    L.rimGeo.Size(float2{w > 1.0f ? w - 1.0f : 0.0f, h > 1.0f ? h - 1.0f : 0.0f});
    L.rimGeo.CornerRadius(float2{r > 0.5f ? r - 0.5f : 0.0f, r > 0.5f ? r - 0.5f : 0.0f});

    if (g_material == 0) {
        L.backdrop.Offset(float3{x, y, 0.0f});
        L.backdrop.Size(float2{w, h});
    } else {
        L.backdrop.Offset(float3{0.0f, 0.0f, 0.0f});
        L.backdrop.Size(float2{winW, winH});
    }
    L.tint.Offset(float3{x, y, 0.0f});
    L.tint.Size(float2{w, h});
    L.content.Offset(float3{x, y, 0.0f});

    if (vis) {
        // Panel reveal (G3): the atlas is pre-sized for the final content bounds plus overshoot
        // headroom and stays constant during the animation (resizing a CompositionDrawingSurface
        // every frame throttled the spring to ~11 fps).
        float atW = w;
        float atH = h;
        if (g_surf_bounds_on[i]) {
            float needW = (g_surf_bounds[i][2] + 64.0f) * S;
            float needH = (g_surf_bounds[i][3] + 64.0f) * S;
            if (needW > atW) atW = needW;
            if (needH > atH) atH = needH;
        }
        resize_surface_atlas(L, atW, atH);
    }

    SpriteVisual& sv = g_shadowVis[i];
    if (sv) {
        int R = static_cast<int>(std::lround(shadow_reach_px()));
        int DY = static_cast<int>(std::lround(static_cast<float>(R) * 0.18f));
        sv.Offset(float3{x - static_cast<float>(R), y - static_cast<float>(R) + static_cast<float>(DY), 0.0f});
        sv.Size(float2{w + 2.0f * static_cast<float>(R), h + 2.0f * static_cast<float>(R)});
        sv.Opacity(vis ? g_shadow : 0.0f);
        sv.IsVisible(vis);
    }
}

void build_surface(Surface& L, int index) {
    (void)index;
    float winW = eff_win_w() * g_scale;
    float winH = eff_win_h() * g_scale;

    L.root = g_comp.CreateContainerVisual();
    L.root.Size(float2{winW, winH});
    L.root.IsVisible(false);

    L.geo = g_comp.CreateRoundedRectangleGeometry();
    L.geo.Offset(float2{0.0f, 0.0f});
    L.geo.Size(float2{1.0f, 1.0f});
    L.geo.CornerRadius(float2{0.0f, 0.0f});

    L.body = g_comp.CreateContainerVisual();
    L.body.Size(float2{winW, winH});
    L.body.Clip(g_comp.CreateGeometricClip(L.geo));

    L.backdrop = g_comp.CreateSpriteVisual();
    L.backdrop.Brush(g_transparentBrush);
    L.backdrop.Offset(float3{0.0f, 0.0f, 0.0f});
    L.backdrop.Size(float2{1.0f, 1.0f});

    L.tint = g_comp.CreateSpriteVisual();
    L.tintBrush = g_comp.CreateLinearGradientBrush();
    L.tintBrush.StartPoint(float2{0.0f, 0.0f});
    L.tintBrush.EndPoint(float2{0.0f, 1.0f});
    L.tintBrush.ColorStops().Append(g_comp.CreateColorGradientStop(0.0f, color_of(g_t0)));
    L.tintBrush.ColorStops().Append(g_comp.CreateColorGradientStop(1.0f, color_of(g_t1)));
    L.tint.Brush(L.tintBrush);
    L.tint.Offset(float3{0.0f, 0.0f, 0.0f});
    L.tint.Size(float2{1.0f, 1.0f});

    L.content = g_comp.CreateContainerVisual();
    L.content.Offset(float3{0.0f, 0.0f, 0.0f});
    L.content.Size(float2{16.0f, 16.0f});

    L.surf = g_gfx.CreateDrawingSurface(
        Size{16.0f, 16.0f},
        winrt::Windows::Graphics::DirectX::DirectXPixelFormat::B8G8R8A8UIntNormalized,
        winrt::Windows::Graphics::DirectX::DirectXAlphaMode::Premultiplied);
    L.surfBrush = g_comp.CreateSurfaceBrush();
    L.surfBrush.Surface(L.surf);
    L.surfBrush.Stretch(CompositionStretch::None);
    L.surfBrush.HorizontalAlignmentRatio(0.0f);
    L.surfBrush.VerticalAlignmentRatio(0.0f);

    L.surfaceVisual = g_comp.CreateSpriteVisual();
    L.surfaceVisual.Offset(float3{0.0f, 0.0f, 0.0f});
    L.surfaceVisual.Size(float2{16.0f, 16.0f});
    L.surfaceVisual.Brush(L.surfBrush);
    L.content.Children().InsertAtTop(L.surfaceVisual);
    L.surf_w = 16;
    L.surf_h = 16;

    ((::IUnknown*)winrt::get_abi(L.surf))->QueryInterface(
        __uuidof(ABI::Windows::UI::Composition::ICompositionDrawingSurfaceInterop), (void**)&L.interop);

    // Order inside body bottom-to-top: backdrop, tint, content.
    L.body.Children().InsertAtTop(L.backdrop);
    L.body.Children().InsertAtTop(L.tint);
    L.body.Children().InsertAtTop(L.content);

    L.rim = g_comp.CreateShapeVisual();
    L.rim.Size(float2{winW, winH});
    L.rimGeo = g_comp.CreateRoundedRectangleGeometry();
    L.rimShape = g_comp.CreateSpriteShape(L.rimGeo);
    L.rimShape.StrokeThickness(1.0f);
    L.rimBrush = g_comp.CreateLinearGradientBrush();
    L.rimBrush.StartPoint(float2{0.0f, 0.0f});
    L.rimBrush.EndPoint(float2{0.0f, 1.0f});
    L.rimBrush.ColorStops().Append(g_comp.CreateColorGradientStop(0.0f, color_of(g_r0)));
    L.rimBrush.ColorStops().Append(g_comp.CreateColorGradientStop(1.0f, color_of(g_r1)));
    L.rimShape.StrokeBrush(L.rimBrush);
    L.rim.Shapes().Append(L.rimShape);

    // Order bottom-to-top: body, rim.
    L.root.Children().InsertAtTop(L.body);
    L.root.Children().InsertAtTop(L.rim);
    g_rootVisual.Children().InsertAtTop(L.root);
}

void apply_material() {
    if (!g_inited) return;
    if (g_material == 0) {
        set_acrylic_backdrop(4, g_acrylic);
        for (int i = 0; i < TB_MAX_SURFACES; ++i) {
            if (g_surfaces[i].backdrop) g_surfaces[i].backdrop.Brush(g_transparentBrush);
        }
    } else if (g_material == 1) {
        set_acrylic_backdrop(0, 0);
        rebuild_wallpaper_surface();
        for (int i = 0; i < TB_MAX_SURFACES; ++i) {
            if (g_surfaces[i].backdrop) g_surfaces[i].backdrop.Brush(g_wpBrush);
        }
    } else {
        set_acrylic_backdrop(0, 0);
        if (g_solidBrush) g_solidBrush.Color(color_of(g_solid));
        for (int i = 0; i < TB_MAX_SURFACES; ++i) {
            if (g_surfaces[i].backdrop) g_surfaces[i].backdrop.Brush(g_solidBrush);
        }
    }
    for (int i = 0; i < TB_MAX_SURFACES; ++i) apply_surface(i);
    g_dirty_flag = true;
}

void update_gradients() {
    for (int i = 0; i < TB_MAX_SURFACES; ++i) {
        Surface& L = g_surfaces[i];
        if (L.tintBrush) {
            auto ts = L.tintBrush.ColorStops();
            ts.GetAt(0).Color(color_of(g_t0));
            ts.GetAt(1).Color(color_of(g_t1));
        }
        if (L.rimBrush) {
            auto rs = L.rimBrush.ColorStops();
            rs.GetAt(0).Color(color_of(g_r0));
            rs.GetAt(1).Color(color_of(g_r1));
        }
    }
}

void update_shadow_visuals() {
    for (int i = 0; i < TB_MAX_SURFACES; ++i) {
        if (g_shadowVis[i]) {
            g_shadowVis[i].Opacity(g_material == 1 ? g_shadow * 0.75f : g_shadow);
        }
    }
}

// Recompute monitor placement for the configured size/position and move both windows.
void place_windows(bool rebuild_wp) {
    if (!g_hwnd) return;
    if (!g_bar_visible && !g_overlay) return;
    int pw = static_cast<int>(std::round(eff_win_w() * g_scale));
    int ph = static_cast<int>(std::round(eff_win_h() * g_scale));
    if (pw < 8) pw = 8;
    if (ph < 8) ph = 8;
    MONITORINFO mi{};
    mi.cbSize = sizeof(mi);
    HMONITOR hm = MonitorFromWindow(g_hwnd, MONITOR_DEFAULTTOPRIMARY);
    if (!hm) hm = MonitorFromPoint(POINT{0, 0}, MONITOR_DEFAULTTOPRIMARY);
    GetMonitorInfoW(hm, &mi);
    int gx = 0;
    int gy = 0;
    if (g_overlay) {
        // Centered overlay on the monitor work area (Alt+Tab switcher).
        gx = mi.rcWork.left + ((mi.rcWork.right - mi.rcWork.left) - pw) / 2;
        gy = mi.rcWork.top + ((mi.rcWork.bottom - mi.rcWork.top) - ph) / 2;
    } else {
        gx = bar_x_on_work(mi.rcWork, pw);
        int margin = static_cast<int>(std::round(g_win_margin_dip * g_scale));
        gy = (g_win_pos == 1) ? (mi.rcWork.top + margin) : (mi.rcWork.bottom - ph - margin);
        int tuck = static_cast<int>(std::lround(g_win_tuck_dip * g_scale));
        if (g_win_pos == 1) gy -= tuck; else gy += tuck;
    }

    bool moved = false;
    RECT cur{};
    if (GetWindowRect(g_hwnd, &cur)) {
        moved = cur.left != gx || cur.top != gy || (cur.right - cur.left) != pw || (cur.bottom - cur.top) != ph;
    }
    if (moved) {
        SetWindowPos(g_hwnd, HWND_TOPMOST, gx, gy, pw, ph, SWP_NOACTIVATE);
    }
    if (g_back) {
        SetWindowPos(g_back, g_hwnd, gx, gy, pw, ph, SWP_NOACTIVATE);
    }
    if (g_rootVisual) g_rootVisual.Size(float2{static_cast<float>(pw), static_cast<float>(ph)});
    if (g_backRoot) g_backRoot.Size(float2{static_cast<float>(pw), static_cast<float>(ph)});
    for (int i = 0; i < TB_MAX_SURFACES; ++i) {
        if (g_surfaces[i].root) {
            g_surfaces[i].root.Size(float2{static_cast<float>(pw), static_cast<float>(ph)});
            g_surfaces[i].body.Size(float2{static_cast<float>(pw), static_cast<float>(ph)});
            g_surfaces[i].rim.Size(float2{static_cast<float>(pw), static_cast<float>(ph)});
        }
    }
    if (moved && g_material == 1 && rebuild_wp) rebuild_wallpaper_surface();
}

} // namespace

namespace tbhost {

HWND hwnd() { return g_hwnd; }
float scale() { return g_scale; }
int dpi() { return g_dpi; }
bool is_open_flag() { return g_open; }
void set_open_flag(bool v) { g_open = v; }

int surface_at(float x, float y) {
    // G3: panel reveal mapping — commands drawn at the final panel rect belong to surface 11
    // even while its glass rect is still growing/retracting (clipped by the body clip).
    if (g_surf_bounds_on[11]) {
        const float* b = g_surf_bounds[11];
        if (x >= b[0] - 0.25f && x <= b[0] + b[2] + 0.25f && y >= b[1] - 0.25f && y <= b[1] + b[3] + 0.25f) return 11;
    }
    // Pick the visible surface containing the point (rounded-rect test, small tolerance).
    int best = -1;
    float bestArea = 0.0f;
    for (int i = 0; i < TB_MAX_SURFACES; ++i) {
        const TbSurfSpec& s = g_spec[i];
        if (!s.visible || s.w <= 0.5f || s.h <= 0.5f) continue;
        if (!tbinput::in_round_rect(x, y, s.x - 0.5f, s.y - 0.5f, s.w + 1.0f, s.h + 1.0f, s.r)) {
            // allow hover glow / ripple spill slightly beyond the capsule, clipped by the body clip
            if (!(x >= s.x - 12.0f && x <= s.x + s.w + 12.0f && y >= s.y - 12.0f && y <= s.y + s.h + 12.0f)) continue;
        }
        float area = s.w * s.h;
        if (best < 0 || area < bestArea) {
            best = i;
            bestArea = area;
        }
    }
    return best;
}

const TbSurfSpec* surface_spec(int index) {
    if (index < 0 || index >= TB_MAX_SURFACES) return nullptr;
    return &g_spec[index];
}

void apply_window_region() {
    if (!g_hwnd) return;
    auto px = [](float dip) { return static_cast<int>(std::lround(dip * g_scale)); };
    HRGN total = CreateRectRgn(0, 0, 0, 0);
    int visCount = 0;
    for (int i = 0; i < TB_MAX_SURFACES; ++i) {
        const TbSurfSpec& s = g_spec[i];
        if (!s.visible || s.w <= 0.5f || s.h <= 0.5f) continue;
        int d = px(s.r * 2.0f);
        HRGN r = CreateRoundRectRgn(px(s.x), px(s.y), px(s.x + s.w), px(s.y + s.h), d, d);
        CombineRgn(total, total, r, RGN_OR);
        DeleteObject(r);
        ++visCount;
    }
    if (visCount == 0) {
        HRGN empty = CreateRectRgn(0, 0, 0, 0);
        CombineRgn(total, total, empty, RGN_OR);
        DeleteObject(empty);
    }
    SetWindowRgn(g_hwnd, total, TRUE); // system owns `total` on success
}

void request_region_rebuild() { g_region_dirty = true; }

void reposition_window() { place_windows(true); }

void rebuild_all_surfaces() {
    for (int i = 0; i < TB_MAX_SURFACES; ++i) apply_surface(i);
    if (g_material == 1) rebuild_wallpaper_surface();
    g_region_dirty = true;
}

} // namespace tbhost

namespace {

// CompositionDrawingSurface shares a single backing ID2D1DeviceContext per graphics device:
// only ONE surface session may be open on that device at a time. Sessions are opened lazily per
// surface and closed before switching to another surface.
int g_open_surface = -1;

void end_open_surface() {
    if (g_open_surface < 0) return;
    Surface& L = g_surfaces[g_open_surface];
    g_open_surface = -1;
    if (!L.drawing) return;
    ID2D1DeviceContext* dc = L.dc;
    if (L.brush) { L.brush->Release(); L.brush = nullptr; }
    L.drawing = false;
    if (L.interop) L.interop->EndDraw();
    if (dc) dc->Release();
    L.dc = nullptr;
}

bool open_surface_session(int index) {
    if (index < 0 || index >= TB_MAX_SURFACES || !g_inited || !g_open) return false;
    end_open_surface();
    Surface& L = g_surfaces[index];
    if (!L.interop) return false;

    POINT off{0, 0};
    RECT fullRc{0, 0, L.surf_w, L.surf_h};
    HRESULT hrB = L.interop->BeginDraw(&fullRc, __uuidof(ID2D1DeviceContext), (void**)&L.dc, &off);
    if (FAILED(hrB) || !L.dc) {
        if (L.dc) { L.dc->Release(); L.dc = nullptr; }
        return false;
    }
    L.drawing = true;
    g_open_surface = index;
    L.draw_off_x = static_cast<float>(off.x);
    L.draw_off_y = static_cast<float>(off.y);
    L.brush = nullptr;
    L.dc->CreateSolidColorBrush(D2D1::ColorF(1.0f, 1.0f, 1.0f, 1.0f), &L.brush);
    L.dc->Clear(D2D1::ColorF(0.0f, 0.0f, 0.0f, 0.0f));
    return true;
}

UINT g_shellhook_msg = 0;
// Text-input panels (start menu search, notes, ...): while active the dock window accepts
// focus + keyboard, and key/char messages become ring events (kind 8 = key down, 9 = char).
bool g_key_mode = false;

LRESULT CALLBACK GlassWndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (g_key_mode) {
        if (msg == WM_KEYDOWN || msg == WM_SYSKEYDOWN) {
            bool repeat = (lp & 0x40000000) != 0;
            tbhost::push_event_pad(8, 0.0f, 0.0f, repeat ? 1 : 0, static_cast<int32_t>(wp));
            return 0;
        }
        if (msg == WM_CHAR) {
            tbhost::push_event_pad(9, 0.0f, 0.0f, static_cast<int32_t>(wp), 0);
            return 0;
        }
    }
    if (g_shellhook_msg != 0 && msg == g_shellhook_msg) { // SHELLHOOK (X-01): HSHELL_FLASH lights the amber slot until focus/destroy.
        if (wp == 0x8006) tbenum::flash_note(reinterpret_cast<HWND>(lp));
        else if (wp == 0x8004 || wp == 0x0004 || wp == 0x8007 || wp == 0x0002) tbenum::flash_clear(reinterpret_cast<HWND>(lp));
        return 0;
    }
    switch (msg) {
        case WM_NCHITTEST: {
            if (!g_open) return HTTRANSPARENT;
            POINT pt{GET_X_LPARAM(lp), GET_Y_LPARAM(lp)};
            ScreenToClient(hwnd, &pt);
            float x = static_cast<float>(pt.x) / g_scale;
            float y = static_cast<float>(pt.y) / g_scale;
            for (int i = 0; i < TB_MAX_SURFACES; ++i) {
                const TbSurfSpec& s = g_spec[i];
                if (!s.visible || s.w <= 0.5f || s.h <= 0.5f) continue;
                if (tbinput::in_round_rect(x, y, s.x, s.y, s.w, s.h, s.r)) return HTCLIENT;
            }
            return HTTRANSPARENT;
        }
        case WM_MOUSEACTIVATE:
            return g_key_mode ? MA_ACTIVATE : MA_NOACTIVATE;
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
            // Rebuild DPI-dependent shadow brush.
            if (g_gfx && g_inited) {
                g_nineBrush = build_shadow_brush();
                for (int i = 0; i < TB_MAX_SURFACES; ++i) {
                    if (g_shadowVis[i]) g_shadowVis[i].Brush(g_nineBrush);
                }
            }
            place_windows(true);
            tbhost::rebuild_all_surfaces();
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

LRESULT CALLBACK ShadowWndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
        case WM_NCHITTEST:
            return HTTRANSPARENT;
        case WM_MOUSEACTIVATE:
            return MA_NOACTIVATE;
        case WM_ERASEBKGND:
            return 1;
        case WM_PAINT: {
            PAINTSTRUCT ps{};
            BeginPaint(hwnd, &ps);
            EndPaint(hwnd, &ps);
            return 0;
        }
        default:
            return DefWindowProcW(hwnd, msg, wp, lp);
    }
}

void destroy_surface(Surface& L) {
    if (L.drawing) {
        ID2D1DeviceContext* dc = L.dc;
        if (L.brush) { L.brush->Release(); L.brush = nullptr; }
        L.drawing = false;
        if (L.interop) L.interop->EndDraw();
        if (dc) dc->Release();
        L.dc = nullptr;
    }
    if (L.interop) { L.interop->Release(); L.interop = nullptr; }
    L.surf = nullptr;
    L.surfBrush = nullptr;
    L.surfaceVisual = nullptr;
    L.tintBrush = nullptr;
    L.rimBrush = nullptr;
    L.tint = nullptr;
    L.backdrop = nullptr;
    L.rimShape = nullptr;
    L.rimGeo = nullptr;
    L.rim = nullptr;
    L.content = nullptr;
    L.body = nullptr;
    L.geo = nullptr;
    L.root = nullptr;
}

void destroy_resources() {
    for (int i = 0; i < TB_MAX_SURFACES; ++i) {
        destroy_surface(g_surfaces[i]);
        g_shadowVis[i] = nullptr;
    }
    g_nineBrush = nullptr;
    g_transparentBrush = nullptr;
    g_solidBrush = nullptr;
    g_wpBrush = nullptr;
    if (g_wpInterop) { g_wpInterop->Release(); g_wpInterop = nullptr; }
    g_wpSurf = nullptr;
    g_wpSurfReady = false;
    g_wpSurfW = 0;
    g_wpSurfH = 0;
    g_wpSampled = false;
    preview_unregister_all();
    sw_unregister_all();
    tbcontent::release_resources();
    tbenum::cleanup();
    g_backRoot = nullptr;
    g_rootVisual = nullptr;
    g_dt = nullptr;
    g_backDt = nullptr;
    g_gfx = nullptr;
    g_comp = nullptr;

    if (g_dw) { g_dw->Release(); g_dw = nullptr; }
    if (g_d2d) { g_d2d->Release(); g_d2d = nullptr; }
    if (g_dxgi) { g_dxgi->Release(); g_dxgi = nullptr; }
    if (g_d3d) { g_d3d->Release(); g_d3d = nullptr; }
    g_hwnd = nullptr;
    g_back = nullptr;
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
    if (g_inited && g_open) return 1;
    g_last_hr = S_OK;
    if (logical_w > 50.0f) g_win_w_dip = logical_w;
    if (logical_h > 50.0f) g_win_h_dip = logical_h;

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

        g_transparentBrush = g_comp.CreateColorBrush(color_of(0x00000000u));
        g_solidBrush = g_comp.CreateColorBrush(color_of(g_solid));

        WNDCLASSEXW wc{};
        wc.cbSize = sizeof(wc);
        wc.lpfnWndProc = GlassWndProc;
        wc.hInstance = GetModuleHandleW(nullptr);
        wc.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512));
        wc.hbrBackground = nullptr;
        wc.lpszClassName = kWndClass;
        RegisterClassExW(&wc);

        WNDCLASSEXW wc2{};
        wc2.cbSize = sizeof(wc2);
        wc2.lpfnWndProc = ShadowWndProc;
        wc2.hInstance = GetModuleHandleW(nullptr);
        wc2.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512));
        wc2.hbrBackground = nullptr;
        wc2.lpszClassName = kBackClass;
        RegisterClassExW(&wc2);

        int pw = static_cast<int>(std::round(g_win_w_dip * g_scale));
        int ph = static_cast<int>(std::round(g_win_h_dip * g_scale));
        if (pw < 8) pw = 8;
        if (ph < 8) ph = 8;
        MONITORINFO mi{};
        mi.cbSize = sizeof(mi);
        GetMonitorInfoW(MonitorFromPoint(POINT{0, 0}, MONITOR_DEFAULTTOPRIMARY), &mi);
        int gx = bar_x_on_work(mi.rcWork, pw);
        int margin = static_cast<int>(std::round(g_win_margin_dip * g_scale));
        int gy = (g_win_pos == 1) ? (mi.rcWork.top + margin) : (mi.rcWork.bottom - ph - margin);

        g_hwnd = CreateWindowExW(
            WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            kWndClass, kWndTitle, WS_POPUP,
            gx, gy, pw, ph,
            nullptr, nullptr, GetModuleHandleW(nullptr), nullptr);
        if (!g_hwnd) { g_last_hr = HRESULT_FROM_WIN32(GetLastError()); return fail_tb_init(-8); }
        g_shellhook_msg = RegisterWindowMessageW(L"SHELLHOOK");
        RegisterShellHookWindow(g_hwnd);

        BOOL darkAttr = TRUE;
        DwmSetWindowAttribute(g_hwnd, 20 /*DWMWA_USE_IMMERSIVE_DARK_MODE*/, &darkAttr, sizeof(darkAttr));

        ABI::Windows::UI::Composition::Desktop::ICompositorDesktopInterop* di = nullptr;
        ((::IUnknown*)winrt::get_abi(g_comp))->QueryInterface(
            __uuidof(ABI::Windows::UI::Composition::Desktop::ICompositorDesktopInterop), (void**)&di);
        if (!di) return fail_tb_init(-9);
        ABI::Windows::UI::Composition::Desktop::IDesktopWindowTarget* dtRaw = nullptr;
        g_last_hr = di->CreateDesktopWindowTarget(g_hwnd, TRUE, &dtRaw);
        if (FAILED(g_last_hr) || !dtRaw) { di->Release(); return fail_tb_init(-10); }

        g_rootVisual = g_comp.CreateContainerVisual();
        g_rootVisual.Size(float2{static_cast<float>(pw), static_cast<float>(ph)});

        ABI::Windows::UI::Composition::ICompositionTarget* rt = nullptr;
        ((::IUnknown*)dtRaw)->QueryInterface(
            __uuidof(ABI::Windows::UI::Composition::ICompositionTarget), (void**)&rt);
        g_dt = winrt::Windows::UI::Composition::Desktop::DesktopWindowTarget(reinterpret_cast<void*>(dtRaw), take_ownership_from_abi);
        if (!rt) { di->Release(); return fail_tb_init(-11); }
        rt->put_Root(reinterpret_cast<ABI::Windows::UI::Composition::IVisual*>(winrt::get_abi(g_rootVisual)));
        rt->Release();

        // Companion shadow window sits directly behind the glass window (click-through).
        g_back = CreateWindowExW(
            WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT,
            kBackClass, L"", WS_POPUP,
            gx, gy, pw, ph,
            nullptr, nullptr, GetModuleHandleW(nullptr), nullptr);
        if (g_back) {
            ABI::Windows::UI::Composition::Desktop::IDesktopWindowTarget* bdtRaw = nullptr;
            HRESULT hrB = di->CreateDesktopWindowTarget(g_back, TRUE, &bdtRaw);
            if (SUCCEEDED(hrB) && bdtRaw) {
                g_backRoot = g_comp.CreateContainerVisual();
                g_backRoot.Size(float2{static_cast<float>(pw), static_cast<float>(ph)});
                ABI::Windows::UI::Composition::ICompositionTarget* brt = nullptr;
                ((::IUnknown*)bdtRaw)->QueryInterface(
                    __uuidof(ABI::Windows::UI::Composition::ICompositionTarget), (void**)&brt);
                g_backDt = winrt::Windows::UI::Composition::Desktop::DesktopWindowTarget(reinterpret_cast<void*>(bdtRaw), take_ownership_from_abi);
                if (brt) {
                    brt->put_Root(reinterpret_cast<ABI::Windows::UI::Composition::IVisual*>(winrt::get_abi(g_backRoot)));
                    brt->Release();
                }
            }
        }
        di->Release();

        g_nineBrush = build_shadow_brush();
        if (g_backRoot) {
            for (int i = 0; i < TB_MAX_SURFACES; ++i) {
                g_shadowVis[i] = g_comp.CreateSpriteVisual();
                g_shadowVis[i].Brush(g_nineBrush);
                g_shadowVis[i].Opacity(g_shadow);
                g_shadowVis[i].IsVisible(false);
                g_backRoot.Children().InsertAtTop(g_shadowVis[i]);
            }
        }
        for (int i = 0; i < TB_MAX_SURFACES; ++i) {
            g_spec[i] = TbSurfSpec{};
            g_surf_bounds_on[i] = false;
            g_surf_bounds[i][0] = g_surf_bounds[i][1] = g_surf_bounds[i][2] = g_surf_bounds[i][3] = 0.0f;
            build_surface(g_surfaces[i], i);
        }

        tbcontent::init_resources(nullptr, g_dw);

        g_open = true;
        g_inited = true;
        g_dirty_flag = true;
        g_region_dirty = true;
        ShowWindow(g_hwnd, SW_SHOWNOACTIVATE);
        if (g_back) {
            ShowWindow(g_back, SW_SHOWNOACTIVATE);
            SetWindowPos(g_back, g_hwnd, gx, gy, pw, ph, SWP_NOACTIVATE | SWP_SHOWWINDOW);
        }
        UpdateWindow(g_hwnd);
        SetWindowPos(g_hwnd, HWND_TOPMOST, gx, gy, pw, ph, SWP_NOACTIVATE | SWP_SHOWWINDOW);
        if (g_back) SetWindowPos(g_back, g_hwnd, gx, gy, pw, ph, SWP_NOACTIVATE);
        apply_material();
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
    if (g_back) { DestroyWindow(g_back); g_back = nullptr; }
    if (g_hwnd) { DeregisterShellHookWindow(g_hwnd); DestroyWindow(g_hwnd); g_hwnd = nullptr; }
    destroy_resources();
}

__declspec(dllexport) int32_t tb_is_open() { return g_open ? 1 : 0; }

__declspec(dllexport) int32_t tb_last_error_hr() { return static_cast<int32_t>(g_last_hr); }

__declspec(dllexport) void tb_set_window(float w, float h, int32_t pos, float margin) {
    float nw = w > 50.0f ? w : g_win_w_dip;
    float nh = h > 50.0f ? h : g_win_h_dip;
    int np = pos == 1 ? 1 : 0;
    float nm = (margin >= -200.0f && margin < 400.0f) ? margin : g_win_margin_dip;
    // Called every frame by the UI loop: skip the whole relayout when nothing moved.
    if (nw == g_win_w_dip && nh == g_win_h_dip && np == g_win_pos && nm == g_win_margin_dip) return;
    g_win_w_dip = nw;
    g_win_h_dip = nh;
    g_win_pos = np;
    g_win_margin_dip = nm;
    if (!g_inited || g_overlay) return;
    // G3: animated panel open/close resizes the window every frame (~16 ms). place_windows()
    // already updates the root/body/rim sizes of every surface (and rebuilds the wallpaper
    // surface for material 1); re-applying all 16 surface specs here was redundant work on
    // every animated frame. Surface geometry itself only changes through set_surface.
    place_windows(true);
    g_region_dirty = true;
    g_dirty_flag = true;
}

// Horizontal drag offset in DIP from the centered position (X-02); clamped to +-2000.
__declspec(dllexport) void tb_set_xoff(float dip) {
    if (dip != dip) dip = 0.0f;
    if (dip < -2000.0f) dip = -2000.0f;
    if (dip > 2000.0f) dip = 2000.0f;
    if (dip == g_win_xoff_dip) return;
    g_win_xoff_dip = dip;
    if (!g_inited || g_overlay) return;
    place_windows(true);
    g_dirty_flag = true;
}

// Show desktop toggle (X-02): minimize visible group windows, or restore the ones we hid.
__declspec(dllexport) int32_t tb_show_desktop() { return tbenum::show_desktop(); }

// Vertical auto-hide tuck in DIP (A-09): slides the whole window past the screen edge
// (down for a bottom dock, up for a top dock), leaving the top/bottom 3 DIP peek strip.
__declspec(dllexport) void tb_set_tuck(float dip) {
    if (dip != dip) dip = 0.0f;
    if (dip < 0.0f) dip = 0.0f;
    float lim = g_win_h_dip + 220.0f;
    if (dip > lim) dip = lim;
    if (dip == g_win_tuck_dip) return;
    g_win_tuck_dip = dip;
    if (!g_inited || g_overlay) return;
    place_windows(false);
}

// ---- Alt+Tab switcher overlay + window list (D-01 / B-04 / X-07) ----
// Turns the main HWND into a centered overlay of size w x h DIP (on != 0), or restores the bar.
__declspec(dllexport) void tb_set_overlay(float w, float h, int32_t on) {
    const bool n_on = on != 0;
    float nw = w > 100.0f ? w : 1100.0f;
    float nh = h > 100.0f ? h : 720.0f;
    if (g_overlay == n_on && (!n_on || (g_ov_w_dip == nw && g_ov_h_dip == nh))) return;
    g_overlay = n_on;
    if (n_on) { g_ov_w_dip = nw; g_ov_h_dip = nh; }
    if (!g_inited) return;
    place_windows(true);
    tbhost::rebuild_all_surfaces();
    g_region_dirty = true;
    g_dirty_flag = true;
}

// Rescans visible top-level windows in z-order; returns the entry count.
__declspec(dllexport) int32_t tb_sw_scan() { return tbenum::sw_scan(); }
__declspec(dllexport) uint64_t tb_sw_hwnd(int32_t i) { return tbenum::sw_hwnd(i); }
__declspec(dllexport) int32_t tb_sw_title_text(int32_t i, uint8_t* out, size_t cap) {
    return tbenum::sw_title_text(i, out, cap);
}
__declspec(dllexport) int32_t tb_sw_activate(int32_t i) {
    int r = tbenum::sw_activate(i);
    g_dirty_flag = true;
    return r;
}
__declspec(dllexport) int32_t tb_sw_close(int32_t i) {
    int r = tbenum::sw_close(i);
    g_dirty_flag = true;
    return r;
}
__declspec(dllexport) int32_t tb_sw_remove(int32_t i) { return tbenum::sw_remove(i); }
// X-07 / D-01: foreground HWND bookkeeping for Esc-cancel focus restore.
__declspec(dllexport) void tb_sw_record_foreground() { tbenum::sw_record_foreground(); }
__declspec(dllexport) int32_t tb_sw_restore_foreground() {
    int r = tbenum::sw_restore_foreground();
    g_dirty_flag = true;
    return r;
}

// Registers / updates / releases one DWM live thumbnail for switcher card `slot` (0..15).
__declspec(dllexport) int32_t tb_sw_thumb(int32_t slot, uint64_t hwnd_addr, float x, float y, float w, float h) {
    if (!g_inited || !g_hwnd || slot < 0 || slot >= TB_SW_SLOTS) return 0;
    HWND src = reinterpret_cast<HWND>(static_cast<uintptr_t>(hwnd_addr));
    SwThumb& P = g_swThumbs[slot];
    if (!src || !IsWindow(src) || w <= 1.0f || h <= 1.0f) {
        if (P.th) { DwmUnregisterThumbnail(P.th); P = SwThumb{}; }
        return 0;
    }
    RECT rc{};
    rc.left = static_cast<LONG>(std::lround(x * g_scale));
    rc.top = static_cast<LONG>(std::lround(y * g_scale));
    rc.right = static_cast<LONG>(std::lround((x + w) * g_scale));
    rc.bottom = static_cast<LONG>(std::lround((y + h) * g_scale));
    if (P.th && P.src == src) {
        if (P.rc.left == rc.left && P.rc.top == rc.top && P.rc.right == rc.right && P.rc.bottom == rc.bottom) return 1;
        DWM_THUMBNAIL_PROPERTIES tp{};
        tp.dwFlags = DWM_TNP_RECTDESTINATION;
        tp.rcDestination = rc;
        DwmUpdateThumbnailProperties(P.th, &tp);
        P.rc = rc;
        return 1;
    }
    if (P.th) { DwmUnregisterThumbnail(P.th); P = SwThumb{}; }
    HTHUMBNAIL th = nullptr;
    if (FAILED(DwmRegisterThumbnail(g_hwnd, src, &th)) || !th) return 0;
    DWM_THUMBNAIL_PROPERTIES tp{};
    tp.dwFlags = DWM_TNP_RECTDESTINATION | DWM_TNP_VISIBLE | DWM_TNP_OPACITY | DWM_TNP_SOURCECLIENTAREAONLY;
    tp.rcDestination = rc;
    tp.fVisible = TRUE;
    tp.opacity = 255;
    tp.fSourceClientAreaOnly = FALSE;
    if (FAILED(DwmUpdateThumbnailProperties(th, &tp))) {
        DwmUnregisterThumbnail(th);
        return 0;
    }
    P.th = th;
    P.src = src;
    P.rc = rc;
    g_dirty_flag = true;
    return 1;
}

__declspec(dllexport) void tb_sw_clear() {
    sw_unregister_all();
    g_dirty_flag = true;
}

// Smart auto-hide probe (A-09): 1 when a maximized / near-fullscreen window covers the dock.
__declspec(dllexport) int32_t tb_dock_covered() { return tbenum::dock_covered(); }

// Atomic settings write (F-05): temp file + MoveFileExW(REPLACE_EXISTING | WRITE_THROUGH)
// so a crash mid-save never leaves a half-written settings.json.
__declspec(dllexport) int32_t tb_write_atomic(const uint8_t* path, size_t path_len, const uint8_t* data, size_t data_len) {
    if (!path || path_len == 0) return 0;
    int wlen = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(path), static_cast<int>(path_len), nullptr, 0);
    if (wlen <= 0) return 0;
    std::wstring dst(static_cast<size_t>(wlen), L'\0');
    if (MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(path), static_cast<int>(path_len), dst.data(), wlen) != wlen) return 0;
    std::wstring tmp = dst + L".tmp";
    HANDLE h = CreateFileW(tmp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return 0;
    DWORD wrote = 0;
    BOOL ok = TRUE;
    if (data_len > 0) ok = WriteFile(h, data, static_cast<DWORD>(data_len), &wrote, nullptr);
    if (ok) ok = FlushFileBuffers(h);
    CloseHandle(h);
    if (!ok || (data_len > 0 && wrote != static_cast<DWORD>(data_len))) {
        DeleteFileW(tmp.c_str());
        return 0;
    }
    if (!MoveFileExW(tmp.c_str(), dst.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DeleteFileW(tmp.c_str());
        return 0;
    }
    return 1;
}

// G3: content-mapping bounds for a surface (window DIPs). When on, drawing commands whose
// reference point lies inside these bounds map to `index` (panel modules draw at the final
// panel rect while surface 11's glass rect springs between collapsed and final). Pass on = 0
// to clear. Region / clipping / WM_NCHITTEST keep using tb_set_surface's spec rect.
__declspec(dllexport) void tb_set_surface_bounds(int32_t index, float x, float y, float w, float h, int32_t on) {
    if (index < 0 || index >= TB_MAX_SURFACES) return;
    bool n_on = on != 0 && w > 0.0f && h > 0.0f;
    float* b = g_surf_bounds[index];
    if (g_surf_bounds_on[index] == n_on &&
        (!n_on || (b[0] == x && b[1] == y && b[2] == w && b[3] == h))) return;
    g_surf_bounds_on[index] = n_on;
    if (n_on) {
        b[0] = x; b[1] = y; b[2] = w; b[3] = h;
    }
}

// Shared implementation for tb_set_surface / tb_set_surface_quiet. `mark_dirty = false` skips the
// global D2D-redraw flag: used by the hover lift, where the surface move itself carries the
// glass + its atlas content and no redraw is needed (keeps the event loop idle during lift).
void set_surface_impl(int32_t index, float x, float y, float w, float h, float r, int32_t visible, bool mark_dirty) {
    if (index < 0 || index >= TB_MAX_SURFACES) return;
    TbSurfSpec old = g_spec[index];
    TbSurfSpec ns{};
    ns.x = x; ns.y = y; ns.w = w; ns.h = h; ns.r = r; ns.visible = visible != 0;
    g_spec[index] = ns;
    if (!g_inited) return;
    bool changed = old.x != ns.x || old.y != ns.y || old.w != ns.w || old.h != ns.h ||
                   old.r != ns.r || old.visible != ns.visible;
    if (!changed) return;
    apply_surface(index);
    if (old.visible != ns.visible || old.x != ns.x || old.y != ns.y || old.w != ns.w || old.h != ns.h || old.r != ns.r) {
        g_region_dirty = true;
    }
    if (mark_dirty) g_dirty_flag = true;
}

__declspec(dllexport) void tb_set_surface(int32_t index, float x, float y, float w, float h, float r, int32_t visible) {
    set_surface_impl(index, x, y, w, h, r, visible, true);
}

// G3: lift-mode surface move: applies the spec immediately but touches neither the D2D redraw
// flag nor the window region. Rebuilding SetWindowRgn on every lift frame under a stationary
// pointer made Windows synthesise WM_MOUSEMOVE messages, which cancelled clicks (the press was
// mistaken for a bar-body drag). The caller requests one region rebuild when the lift settles.
__declspec(dllexport) void tb_set_surface_lift(int32_t index, float x, float y, float w, float h, float r, int32_t visible) {
    if (index < 0 || index >= TB_MAX_SURFACES) return;
    TbSurfSpec old = g_spec[index];
    TbSurfSpec ns{};
    ns.x = x; ns.y = y; ns.w = w; ns.h = h; ns.r = r; ns.visible = visible != 0;
    g_spec[index] = ns;
    if (!g_inited) return;
    if (old.x == ns.x && old.y == ns.y && old.w == ns.w && old.h == ns.h && old.r == ns.r && old.visible == ns.visible) return;
    apply_surface(index);
}

// Adopt the current spec table (including lift-mode moves) into the window region.
__declspec(dllexport) void tb_request_region_rebuild() {
    g_region_dirty = true;
}

__declspec(dllexport) void tb_set_style(int32_t preset, int32_t dark, int32_t material,
                                        uint32_t t0, uint32_t t1, uint32_t r0, uint32_t r1,
                                        uint32_t solid, uint32_t acrylic, float shadow) {
    if (shadow < 0.0f) shadow = 0.0f;
    if (shadow > 2.5f) shadow = 2.5f;
    bool matChanged = (material != g_material);
    g_preset = preset;
    g_dark = dark;
    g_t0 = t0; g_t1 = t1; g_r0 = r0; g_r1 = r1;
    g_solid = solid;
    g_acrylic = acrylic;
    g_shadow = shadow;
    if (!g_inited) { g_material = material; return; }
    g_material = material;
    update_gradients();
    update_shadow_visuals();
    if (matChanged) {
        apply_material();
    } else if (material == 0) {
        set_acrylic_backdrop(4, g_acrylic);
    } else if (material == 2 && g_solidBrush) {
        g_solidBrush.Color(color_of(g_solid));
    }
    g_dirty_flag = true;
}

__declspec(dllexport) int32_t tb_system_theme() {
    DWORD v = 0;
    DWORD sz = sizeof(v);
    LONG r = RegGetValueW(HKEY_CURRENT_USER,
                          L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize",
                          L"AppsUseLightTheme", RRF_RT_REG_DWORD, nullptr, &v, &sz);
    if (r != ERROR_SUCCESS) return 1;
    return v == 0 ? 1 : 0; // 0 = dark
}

__declspec(dllexport) int32_t tb_wallpaper_samples() { return TB_WP_W * TB_WP_H; }

__declspec(dllexport) uint32_t tb_wallpaper_pixel(int32_t i) {
    if (i < 0 || i >= TB_WP_W * TB_WP_H) return 0;
    const uint8_t* p = &g_wpPixels[i * 4];
    return static_cast<uint32_t>(p[0]) | (static_cast<uint32_t>(p[1]) << 8) |
           (static_cast<uint32_t>(p[2]) << 16) | (static_cast<uint32_t>(p[3]) << 24);
}

__declspec(dllexport) int32_t tb_wallpaper_sync() {
    bool had = g_wpSampled;
    std::wstring oldPath = g_wpPath;
    uint64_t oldStamp = g_wpStamp;
    sample_wallpaper(false);
    bool changed = !had || oldPath != g_wpPath || oldStamp != g_wpStamp;
    if (changed && g_inited && g_material == 1) rebuild_wallpaper_surface();
    return changed ? 1 : 0;
}

__declspec(dllexport) void tb_set_middle_mode(int32_t mode) {
    tbenum::set_middle_mode(mode);
    char buf[16]{};
    DWORD n = GetEnvironmentVariableA("TIDEBAR_MIDDLE", buf, sizeof(buf));
    if (n > 0 && n < sizeof(buf)) {
        std::string s(buf, n);
        for (auto& c : s) c = static_cast<char>(towlower(c));
        if (s == "close") tbenum::set_middle_mode(1);
        else if (s == "cycle") tbenum::set_middle_mode(2);
        else if (s == "new") tbenum::set_middle_mode(0);
    }
}

__declspec(dllexport) int32_t tb_refresh_windows() { return tbenum::refresh(); }

__declspec(dllexport) int32_t tb_group_flashing(int32_t index) { return tbenum::flashing(index); }

// F-04: follows the Windows "Show animations" accessibility setting (reduced motion when off).
__declspec(dllexport) int32_t tb_animations_enabled() {
    BOOL on = TRUE;
    if (!SystemParametersInfoW(0x1042 /* SPI_GETCLIENTAREAANIMATION */, 0, &on, 0)) return 1;
    return on ? 1 : 0;
}
__declspec(dllexport) int32_t tb_group_epoch() { return tbenum::epoch(); }
__declspec(dllexport) int32_t tb_group_flags(int32_t index) { return tbenum::flags(index); }

__declspec(dllexport) int32_t tb_group_action(int32_t index, int32_t action) {
    int r = tbenum::action(index, action);
    g_dirty_flag = true;
    return r;
}

__declspec(dllexport) int32_t tb_group_move(int32_t from, int32_t to) {
    int r = tbenum::move(from, to);
    g_dirty_flag = true;
    return r;
}

// ---- hover preview (A-06) ----
__declspec(dllexport) int32_t tb_prev_count(int32_t group) { return tbenum::window_count(group); }

// A-05 overflow island: label of any enumerated group (index into the full group list).
__declspec(dllexport) void tb_group_label(int32_t group, float x, float y, float w, float h,
                                          float size, uint32_t argb, int32_t align, int32_t weight) {
    std::wstring t = tbenum::group_label(group);
    if (t.empty()) return;
    int need = WideCharToMultiByte(CP_UTF8, 0, t.c_str(), static_cast<int>(t.size()), nullptr, 0, nullptr, nullptr);
    if (need <= 0 || need > 1024) return;
    char buf[1025]{};
    WideCharToMultiByte(CP_UTF8, 0, t.c_str(), static_cast<int>(t.size()), buf, need, nullptr, nullptr);
    tbcontent::draw_text_utf8(reinterpret_cast<const uint8_t*>(buf), static_cast<size_t>(need), x, y, w, h, size, argb, align, weight);
}

__declspec(dllexport) int32_t tb_prev_action(int32_t group, int32_t wi, int32_t act) {
    int r = tbenum::window_action(group, wi, act);
    g_dirty_flag = true;
    return r;
}

// ---- preview quick arrange + drag-out window move (A-06) ----
__declspec(dllexport) int32_t tb_group_arrange(int32_t index, int32_t mode) {
    int r = tbenum::arrange(index, mode);
    g_dirty_flag = true;
    return r;
}

__declspec(dllexport) int32_t tb_pull_start(int32_t group, int32_t wi) { return tbenum::pull_start(group, wi); }
__declspec(dllexport) int32_t tb_pull_move() { return tbenum::pull_move(); }
__declspec(dllexport) int32_t tb_pull_end(int32_t cancel) { return tbenum::pull_end(cancel != 0); }
__declspec(dllexport) int32_t tb_key_down(int32_t vk) { return (GetAsyncKeyState(vk) & 0x8000) ? 1 : 0; }

// Draws the UTF-8 window title of (group, wi) on the surface under the text rect centre.
__declspec(dllexport) void tb_prev_title(int32_t group, int32_t wi, float x, float y, float w, float h,
                                         float size, uint32_t argb, int32_t align, int32_t weight) {
    std::wstring t = tbenum::window_title(group, wi);
    if (t.empty()) return;
    int need = WideCharToMultiByte(CP_UTF8, 0, t.c_str(), static_cast<int>(t.size()), nullptr, 0, nullptr, nullptr);
    if (need <= 0 || need > 1024) return;
    char buf[1025]{};
    WideCharToMultiByte(CP_UTF8, 0, t.c_str(), static_cast<int>(t.size()), buf, need, nullptr, nullptr);
    tbcontent::draw_text_utf8(reinterpret_cast<const uint8_t*>(buf), static_cast<size_t>(need), x, y, w, h, size, argb, align, weight);
}

// Registers / updates / releases one DWM live thumbnail for preview slot `slot` (0..3).
__declspec(dllexport) int32_t tb_prev_thumb(int32_t slot, int32_t group, int32_t wi,
                                            float x, float y, float w, float h) {
    if (!g_inited || !g_hwnd || slot < 0 || slot >= TB_PREV_SLOTS) return 0;
    if (w <= 1.0f || h <= 1.0f) return 0;
    int cnt = tbenum::window_count(group);
    if (wi < 0 || wi >= cnt) return 0;
    HWND src = nullptr;
    // Fetch the HWND via a helper on the host side.
    src = tbenum::window_hwnd(group, wi);
    if (!src || !IsWindow(src)) return 0;
    RECT rc{};
    rc.left = static_cast<LONG>(std::lround(x * g_scale));
    rc.top = static_cast<LONG>(std::lround(y * g_scale));
    rc.right = static_cast<LONG>(std::lround((x + w) * g_scale));
    rc.bottom = static_cast<LONG>(std::lround((y + h) * g_scale));
    PrevThumb& P = g_prevThumbs[slot];
    bool sameRect = P.rc.left == rc.left && P.rc.top == rc.top && P.rc.right == rc.right && P.rc.bottom == rc.bottom;
    if (P.th && P.src == src && P.group == group && P.wi == wi) {
        if (sameRect) return 1;
        DWM_THUMBNAIL_PROPERTIES tp{};
        tp.dwFlags = DWM_TNP_RECTDESTINATION;
        tp.rcDestination = rc;
        DwmUpdateThumbnailProperties(P.th, &tp);
        P.rc = rc;
        return 1;
    }
    if (P.th) {
        DwmUnregisterThumbnail(P.th);
        P = PrevThumb{};
    }
    HTHUMBNAIL th = nullptr;
    if (FAILED(DwmRegisterThumbnail(g_hwnd, src, &th)) || !th) return 0;
    DWM_THUMBNAIL_PROPERTIES tp{};
    tp.dwFlags = DWM_TNP_RECTDESTINATION | DWM_TNP_VISIBLE | DWM_TNP_OPACITY | DWM_TNP_SOURCECLIENTAREAONLY;
    tp.rcDestination = rc;
    tp.fVisible = TRUE;
    tp.opacity = 255;
    tp.fSourceClientAreaOnly = FALSE;
    if (FAILED(DwmUpdateThumbnailProperties(th, &tp))) {
        DwmUnregisterThumbnail(th);
        return 0;
    }
    P.th = th;
    P.src = src;
    P.group = group;
    P.wi = wi;
    P.rc = rc;
    g_dirty_flag = true;
    return 1;
}

__declspec(dllexport) void tb_prev_clear() {
    preview_unregister_all();
    g_dirty_flag = true;
}

__declspec(dllexport) int32_t tb_group_key_hash(int32_t index) { return tbenum::key_hash(index); }
__declspec(dllexport) int32_t tb_group_hide(int32_t index) { return tbenum::hide_group(index); }
__declspec(dllexport) int32_t tb_unhide_all() { return tbenum::unhide_all(); }
__declspec(dllexport) int32_t tb_hidden_count() { return tbenum::hidden_count(); }
__declspec(dllexport) int32_t tb_group_has_custom_icon(int32_t index) { return tbenum::has_custom_icon(index); }
__declspec(dllexport) int32_t tb_group_pick_icon(int32_t index) { return tbenum::pick_icon(index); }
__declspec(dllexport) int32_t tb_group_reset_icon(int32_t index) { return tbenum::reset_icon(index); }
__declspec(dllexport) int32_t tb_group_pinned(int32_t index) { return tbenum::pinned(index); }

__declspec(dllexport) int32_t tb_group_set_pin(int32_t index, int32_t on) {
    int r = tbenum::set_pin(index, on != 0);
    g_dirty_flag = true;
    return r;
}

__declspec(dllexport) void tb_suppress_ghosts() { tbenum::suppress_ghosts(); }

// Import the Windows taskbar pinned shortcuts (X-01) as pinned dock slots; returns how many
// new pins were added. `dir` (UTF-8, len bytes) overrides the real TaskBar folder for tests.
__declspec(dllexport) int32_t tb_import_taskbar_pins(const uint8_t* dir, size_t len) {
    std::wstring override_dir;
    if (dir && len > 0) {
        int n = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(dir), static_cast<int>(len), nullptr, 0);
        if (n > 0) {
            override_dir.assign(static_cast<size_t>(n), L'\0');
            MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(dir), static_cast<int>(len), override_dir.data(), n);
        }
    }
    int r = tbenum::import_taskbar_pins(override_dir);
    g_dirty_flag = true;
    return r;
}

__declspec(dllexport) int32_t tb_open_settings_folder() {
    std::wstring d = settings_dir();
    if (d.empty()) return 0;
    CreateDirectoryW(d.c_str(), nullptr);
    HINSTANCE r = ShellExecuteW(nullptr, L"open", d.c_str(), nullptr, nullptr, SW_SHOWNORMAL);
    return reinterpret_cast<INT_PTR>(r) > 32 ? 1 : 0;
}

// 1 when the cursor is over the bar (expanded by margin_dip) or on the work-area edge
// where the bar lives; drives the Blood-side auto-hide state machine (A-09).
__declspec(dllexport) int32_t tb_autohide_probe(float margin_dip) {
    if (!g_hwnd) return 0;
    POINT pt{};
    if (!GetCursorPos(&pt)) return 0;
    RECT rc{};
    if (!GetWindowRect(g_hwnd, &rc)) return 0;
    int pad = static_cast<int>(std::lround((margin_dip > 0.0f ? margin_dip : 8.0f) * g_scale));
    if (pt.x >= rc.left - pad && pt.x <= rc.right + pad && pt.y >= rc.top - pad && pt.y <= rc.bottom + pad) return 1;
    HMONITOR hm = MonitorFromWindow(g_hwnd, MONITOR_DEFAULTTONEAREST);
    MONITORINFO mi{};
    mi.cbSize = sizeof(mi);
    if (!hm || !GetMonitorInfoW(hm, &mi)) return 0;
    int band = static_cast<int>(std::lround((g_win_margin_dip + 12.0f) * g_scale));
    if (band < 8) band = 8;
    if (pt.x < mi.rcWork.left || pt.x > mi.rcWork.right) return 0;
    if (g_win_pos == 1) return pt.y <= mi.rcWork.top + band ? 1 : 0;
    return pt.y >= mi.rcWork.bottom - band ? 1 : 0;
}

__declspec(dllexport) void tb_set_bar_visible(int32_t visible) {
    bool v = visible != 0;
    if (v == g_bar_visible) return;
    g_bar_visible = v;
    if (!g_inited || !g_hwnd) return;
    if (!v) {
        ShowWindow(g_hwnd, SW_HIDE);
        if (g_back) ShowWindow(g_back, SW_HIDE);
        g_dirty_flag = true;
        return;
    }
    place_windows(true);
    ShowWindow(g_hwnd, SW_SHOWNOACTIVATE);
    if (g_back) ShowWindow(g_back, SW_SHOWNOACTIVATE);
    SetWindowPos(g_hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW);
    if (g_back) SetWindowPos(g_back, g_hwnd, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
    g_dirty_flag = true;
}

__declspec(dllexport) int32_t tb_win_accent_color() { return tbenum::win_accent_color(); }
__declspec(dllexport) int32_t tb_pick_screen_color() { return tbenum::pick_screen_color(); }
__declspec(dllexport) int32_t tb_prompt_hex_color(int32_t initial) { return tbenum::prompt_hex_color(initial); }

__declspec(dllexport) void tb_set_menu_state(int32_t preset, int32_t dark, int32_t material, int32_t tier,
                                             int32_t pos, int32_t autohide, int32_t show_clock, int32_t h24,
                                             int32_t show_apps, int32_t show_desk, int32_t radius, int32_t gap,
                                             int32_t motion, int32_t speed, int32_t accent, int32_t accent_hex,
                                             int32_t pal0, int32_t pal1, int32_t pal2, int32_t pal3, int32_t pal4,
                                             int32_t strength_pct, int32_t show_sys) {
    g_menu_state[0] = preset;
    g_menu_state[1] = dark;
    g_menu_state[2] = material;
    g_menu_state[3] = tier;
    g_menu_state[4] = pos;
    g_menu_state[5] = autohide;
    g_menu_state[6] = show_clock;
    g_menu_state[7] = h24;
    g_menu_state[8] = show_apps;
    g_menu_state[9] = show_desk;
    g_menu_state[10] = radius;
    g_menu_state[11] = gap;
    g_menu_state[12] = motion;
    g_menu_state[13] = speed;
    g_menu_state[14] = accent;
    g_menu_state[15] = accent_hex;
    g_menu_state[16] = pal0;
    g_menu_state[17] = pal1;
    g_menu_state[18] = pal2;
    g_menu_state[19] = pal3;
    g_menu_state[20] = pal4;
    g_menu_state[21] = strength_pct;
    g_menu_state[22] = show_sys;
}

// A-03/X-11: checkmark state for the 安全与任务栏 submenu (0 coexist, 1 replace).
__declspec(dllexport) void tb_set_taskbar_mode(int32_t mode) {
    g_task_mode = mode == 1 ? 1 : 0;
}

// C-06 / S6e: mask for the "Home 卡片显示开关" submenu checkmarks (HOME_CARDS mask bits).
__declspec(dllexport) void tb_set_home_cards_mask(int32_t mask) {
    g_home_cards_mask = mask;
}

// Pass 2B (B-04): mask for the "开始菜单自定义" submenu checkmarks (bit0/bit1/bit2).
__declspec(dllexport) void tb_set_start_custom_mask(int32_t mask) {
    g_start_custom_mask = mask;
}

// Pass 2B (U-09): checkmark for the cmd 511 Stash persistence toggle (default off).
__declspec(dllexport) void tb_set_stash_persist(int32_t on) {
    g_stash_persist = on ? 1 : 0;
}

// Pass 2C (C-01): checkmark for the cmd 313 central capsule toggle.
__declspec(dllexport) void tb_set_pill_menu_checked(int32_t on) {
    g_pill_menu_checked = on ? 1 : 0;
}

// Pass 2C (C-03/B6c): checkmark for the cmd 319 timer-finished chime toggle.
__declspec(dllexport) void tb_set_sound_menu_checked(int32_t on) {
    g_sound_menu_checked = on ? 1 : 0;
}

// Pass 2C (G-03): localized menu labels pushed from Blood by tb_set_menu_labels. Rows are
// "<id>\t<label>\n" (real cmds 100..309 + pseudo ids 900..920 from src/i18n_menu.blood).
// All calls happen on the UI thread (Blood event loop -> tb_menu), so no lock is needed.
static constexpr int32_t TB_LOC_MAX = 256;
int32_t g_loc_ids[TB_LOC_MAX]{};
std::wstring g_loc_labels[TB_LOC_MAX];
int32_t g_loc_count = 0;

const std::wstring* tb_loc_find(int32_t id) {
    for (int32_t i = 0; i < g_loc_count; ++i) {
        if (g_loc_ids[i] == id) return &g_loc_labels[i];
    }
    return nullptr;
}

__declspec(dllexport) void tb_set_menu_labels(const uint8_t* data, size_t len) {
    g_loc_count = 0;
    if (!data || len == 0) return;
    size_t p = 0;
    while (p < len && g_loc_count < TB_LOC_MAX) {
        size_t eol = p;
        while (eol < len && data[eol] != '\n') ++eol;
        size_t e = eol;
        if (e > p && data[e - 1] == '\r') --e;
        size_t tab = p;
        while (tab < e && data[tab] != '\t') ++tab;
        if (tab < e && tab > p && tab + 1 < e) {
            int32_t id = 0;
            bool ok = true;
            for (size_t q = p; q < tab; ++q) {
                if (data[q] < '0' || data[q] > '9') { ok = false; break; }
                id = id * 10 + static_cast<int32_t>(data[q] - '0');
            }
            if (ok && id >= 100 && id < 4096) {
                int src_len = static_cast<int>(e - tab - 1);
                int wlen = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data + tab + 1), src_len, nullptr, 0);
                if (wlen > 0) {
                    std::wstring w(static_cast<size_t>(wlen), L'\0');
                    MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data + tab + 1), src_len, w.data(), wlen);
                    g_loc_ids[g_loc_count] = id;
                    g_loc_labels[g_loc_count] = w;
                    ++g_loc_count;
                }
            }
        }
        p = (eol < len) ? eol + 1 : len;
    }
}

// Pass 2C (G-03): preferred Windows UI languages as ';'-joined BCP-47 tags (UTF-8), most
// preferred first. Falls back to the regional locale when the UI-language list is absent.
__declspec(dllexport) int32_t tb_user_locale(uint8_t* out, size_t cap) {
    if (!out || cap < 2) return -1;
    std::wstring joined;
    wchar_t wbuf[256]{};
    ULONG nlang = 0;
    ULONG chars = 256;
    if (GetUserPreferredUILanguages(MUI_LANGUAGE_NAME, &nlang, wbuf, &chars)) {
        ULONG i = 0;
        while (i < chars && wbuf[i] != L'\0') {
            if (!joined.empty()) joined.push_back(L';');
            while (i < chars && wbuf[i] != L'\0') {
                joined.push_back(wbuf[i]);
                ++i;
            }
            ++i; // skip the NUL after this tag
        }
    }
    if (joined.empty()) {
        wchar_t loc[LOCALE_NAME_MAX_LENGTH]{};
        if (GetUserDefaultLocaleName(loc, LOCALE_NAME_MAX_LENGTH) > 0) joined = loc;
    }
    if (joined.empty()) return -1;
    int m = WideCharToMultiByte(CP_UTF8, 0, joined.c_str(), static_cast<int>(joined.size()),
                                reinterpret_cast<char*>(out), static_cast<int>(cap), nullptr, nullptr);
    return m > 0 ? m : -1;
}

// Native context menu (A-07): kind 0 = dock menu, kind 1 = app menu for group `index`.
// Returns the chosen command id (0 when dismissed). See bridge.blood / main.blood for ids.
__declspec(dllexport) int32_t tb_menu(int32_t kind, int32_t index) {
    HMENU m = CreatePopupMenu();
    if (!m) return 0;
    // Pass 2C (G-03): menu label lookups against the table pushed by Blood. Unmapped
    // commands and popup titles keep their built-in Chinese defaults (zh-CN clears the table).
    auto loc_str = [](int32_t id, const wchar_t* def) -> const wchar_t* {
        const std::wstring* s = tb_loc_find(id);
        return (s && !s->empty()) ? s->c_str() : def;
    };
    auto loc_append = [](HMENU menu, UINT flags, UINT_PTR id, const wchar_t* def) -> BOOL {
        if ((flags & MF_POPUP) == 0 && id >= 100 && id < 4096) {
            const std::wstring* s = tb_loc_find(static_cast<int32_t>(id));
            if (s && !s->empty()) return AppendMenuW(menu, flags, id, s->c_str());
        }
        return AppendMenuW(menu, flags, id, def);
    };
    if (kind == 1) {
        // Full app menu (A-07 / X-01): every entry maps to a real group/window action.
        bool pin = tbenum::pinned(index) != 0;
        loc_append(m, MF_STRING, 200, L"打开（激活 / 还原）");
        loc_append(m, MF_STRING, 201, L"新窗口");
        loc_append(m, MF_STRING, 203, L"以管理员身份运行");
        loc_append(m, MF_STRING, 211, L"打开文件所在位置");
        bool custom_ico = tbenum::has_custom_icon(index) != 0;
        loc_append(m, MF_STRING, 217, L"更改图标…");
        loc_append(m, MF_STRING | (custom_ico ? 0 : MF_GRAYED), 218, L"重置图标");
        loc_append(m, MF_STRING, 212, L"在 Bar 上隐藏此应用");
        loc_append(m, MF_SEPARATOR, 0, nullptr);
        int wc = tbenum::window_count(index);
        HMENU mw = CreatePopupMenu();
        HWND fg_now = GetForegroundWindow();
        for (int i = 0; i < wc && mw; ++i) {
            std::wstring title = tbenum::window_title(index, i);
            if (title.size() > 40) title = title.substr(0, 39) + L"…";
            HWND wh = tbenum::window_hwnd(index, i);
            UINT f = MF_STRING | ((wh && wh == fg_now) ? MF_DEFAULT : 0);
            std::wstring label = std::wstring(loc_str(920, L"切换到 — ")) + title;
            loc_append(mw, f, 300 + i, label.c_str());
        }
        if (mw) {
            if (wc > 0) loc_append(mw, MF_SEPARATOR, 0, nullptr);
            loc_append(mw, MF_STRING, 206, L"最小化全部窗口");
            loc_append(mw, MF_STRING, 207, L"关闭全部窗口");
            loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mw), loc_str(900, L"所有窗口"));
        }
        loc_append(m, MF_SEPARATOR, 0, nullptr);
        loc_append(m, MF_STRING | (pin ? MF_CHECKED : MF_UNCHECKED), 210, pin ? loc_str(915, L"取消固定") : loc_str(914, L"固定到 Bar"));
        loc_append(m, MF_STRING, 204, L"最小化");
        loc_append(m, MF_STRING, 202, L"关闭窗口");
        loc_append(m, MF_SEPARATOR, 0, nullptr);
        loc_append(m, MF_STRING, 215, L"结束任务…");
        loc_append(m, MF_STRING, 216, L"属性");
    } else {
        HMENU mp = CreatePopupMenu();
        loc_append(mp, MF_STRING | (g_menu_state[0] == 0 ? MF_CHECKED : MF_UNCHECKED), 100, L"Liquid Glass（实时模糊）");
        loc_append(mp, MF_STRING | (g_menu_state[0] == 1 ? MF_CHECKED : MF_UNCHECKED), 101, L"Calm Glass（低饱和）");
        loc_append(mp, MF_STRING | (g_menu_state[0] == 2 ? MF_CHECKED : MF_UNCHECKED), 102, L"Blood（暗红脉冲）");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mp), loc_str(901, L"预设"));
        HMENU mm = CreatePopupMenu();
        loc_append(mm, MF_STRING | (g_menu_state[2] == 0 ? MF_CHECKED : MF_UNCHECKED), 110, L"Live 实时模糊");
        loc_append(mm, MF_STRING | (g_menu_state[2] == 1 ? MF_CHECKED : MF_UNCHECKED), 111, L"Wallpaper 壁纸采样");
        loc_append(mm, MF_STRING | (g_menu_state[2] == 2 ? MF_CHECKED : MF_UNCHECKED), 112, L"Solid 纯色");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mm), loc_str(902, L"材质"));
        HMENU md = CreatePopupMenu();
        loc_append(md, MF_STRING | (g_menu_state[1] == 0 ? MF_CHECKED : MF_UNCHECKED), 125, L"跟随系统");
        loc_append(md, MF_STRING | (g_menu_state[1] == 1 ? MF_CHECKED : MF_UNCHECKED), 126, L"深色");
        loc_append(md, MF_STRING | (g_menu_state[1] == 2 ? MF_CHECKED : MF_UNCHECKED), 127, L"浅色");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(md), loc_str(903, L"外观"));
        HMENU mah = CreatePopupMenu();
        loc_append(mah, MF_STRING | (g_menu_state[5] == 0 ? MF_CHECKED : MF_UNCHECKED), 121, L"从不");
        loc_append(mah, MF_STRING | (g_menu_state[5] == 1 ? MF_CHECKED : MF_UNCHECKED), 122, L"智能（最大化时隐藏）");
        loc_append(mah, MF_STRING | (g_menu_state[5] == 2 ? MF_CHECKED : MF_UNCHECKED), 123, L"始终");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mah), loc_str(904, L"自动隐藏"));
        HMENU ms = CreatePopupMenu();
        loc_append(ms, MF_STRING | (g_menu_state[3] == 0 ? MF_CHECKED : MF_UNCHECKED), 130, L"紧凑");
        loc_append(ms, MF_STRING | (g_menu_state[3] == 1 ? MF_CHECKED : MF_UNCHECKED), 131, L"标准");
        loc_append(ms, MF_STRING | (g_menu_state[3] == 2 ? MF_CHECKED : MF_UNCHECKED), 132, L"舒展");
        loc_append(ms, MF_STRING | (g_menu_state[3] == 3 ? MF_CHECKED : MF_UNCHECKED), 133, L"大号");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(ms), loc_str(905, L"尺寸"));
        HMENU mpos = CreatePopupMenu();
        loc_append(mpos, MF_STRING | (g_menu_state[4] == 0 ? MF_CHECKED : MF_UNCHECKED), 140, L"底部");
        loc_append(mpos, MF_STRING | (g_menu_state[4] == 1 ? MF_CHECKED : MF_UNCHECKED), 141, L"顶部");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mpos), loc_str(906, L"位置"));
        loc_append(m, MF_SEPARATOR, 0, nullptr);
        // X-02/E-01: the bar-content switches live in one submenu instead of top-level rows.
        HMENU mbar = CreatePopupMenu();
        loc_append(mbar, MF_STRING | (g_menu_state[6] ? MF_CHECKED : MF_UNCHECKED), 150, L"显示时钟");
        loc_append(mbar, MF_STRING | (g_menu_state[7] ? MF_CHECKED : MF_UNCHECKED), 151, L"24 小时制");
        loc_append(mbar, MF_STRING | (g_menu_state[8] ? MF_CHECKED : MF_UNCHECKED), 152, L"显示应用岛");
        loc_append(mbar, MF_STRING | (g_menu_state[9] ? MF_CHECKED : MF_UNCHECKED), 153, L"显示桌面按钮");
        loc_append(mbar, MF_STRING | (g_menu_state[22] ? MF_CHECKED : MF_UNCHECKED), 154, L"显示系统信息");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mbar), loc_str(907, L"Bar 上显示的内容"));
        // Panels: start menu, quick settings, clipboard, timer, settings window, screenshot.
        HMENU mpn = CreatePopupMenu();
        loc_append(mpn, MF_STRING, 280, L"开始菜单");
        loc_append(mpn, MF_STRING, 281, L"快捷设置");
        loc_append(mpn, MF_STRING, 282, L"剪贴板历史");
        loc_append(mpn, MF_STRING, 283, L"计时器 / 番茄钟");
        loc_append(mpn, MF_STRING, 284, L"设置");
        loc_append(mpn, MF_STRING, 285, L"截图");
        loc_append(mpn, MF_STRING, 287, L"媒体控制");
        loc_append(mpn, MF_STRING, 288, L"主页 / 待办与便签");
        loc_append(mpn, MF_STRING, 289, L"AI 用量");
        loc_append(mpn, MF_STRING, 290, L"系统托盘");
        loc_append(mpn, MF_STRING, 291, L"通知中心");
        loc_append(mpn, MF_STRING, 310, L"音频混音器");
        loc_append(mpn, MF_STRING, 311, L"日历月视图");
        loc_append(mpn, MF_STRING, 312, L"Stash 暂存架");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mpn), L"面板与工具");
        // Pass 2B: top-level panel entries (NOT inside 面板与工具, keeping it at 14 items).
        loc_append(m, MF_STRING, 314, L"系统详情");
        loc_append(m, MF_STRING, 316, L"屏幕使用时间…");
        loc_append(m, MF_STRING, 317, L"Wi-Fi 网络…");
        // Pass 2C (C-01 / C-03): top-level toggles (NEVER inside 面板与工具, keeping it 14).
        loc_append(m, MF_STRING | (g_pill_menu_checked ? MF_CHECKED : MF_UNCHECKED), 313, L"中央液态胶囊");
        loc_append(m, MF_STRING | (g_sound_menu_checked ? MF_CHECKED : MF_UNCHECKED), 319, L"到时提示音");
        // Pass 2B (B-04): Start-menu custom display switches submenu (cmd 541..543).
        HMENU msc = CreatePopupMenu();
        loc_append(msc, MF_STRING | ((g_start_custom_mask & 1) ? MF_CHECKED : MF_UNCHECKED), 541, L"显示「最近添加」");
        loc_append(msc, MF_STRING | ((g_start_custom_mask & 2) ? MF_CHECKED : MF_UNCHECKED), 542, L"显示「最常用」");
        loc_append(msc, MF_STRING | ((g_start_custom_mask & 4) ? MF_CHECKED : MF_UNCHECKED), 543, L"显示「推荐文件」");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(msc), L"开始菜单自定义");
        // A-03/X-11: safety & taskbar replacement submenu (cmd 300..302). Default coexist;
        // hiding requires an explicit in-app confirmation and writes recovery.json first.
        HMENU mtb = CreatePopupMenu();
        loc_append(mtb, MF_STRING | (g_task_mode == 0 ? MF_CHECKED : MF_UNCHECKED), 300, L"共存模式（默认·推荐）");
        loc_append(mtb, MF_STRING | (g_task_mode == 1 ? MF_CHECKED : MF_UNCHECKED), 301, L"隐藏系统任务栏（需确认）");
        loc_append(mtb, MF_STRING, 302, L"立即恢复系统任务栏");
        loc_append(mtb, MF_SEPARATOR, 0, nullptr);
        loc_append(mtb, MF_STRING | (g_stash_persist ? MF_CHECKED : MF_UNCHECKED), 511, L"Stash 跨重启持久化");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mtb), L"安全与任务栏");
        // C-06 / S6e: Home card visibility toggles (cmd = 325 + card_id -> 326..333). Top-level
        // submenu (NOT inside 面板与工具); checked state mirrors g_home_cards_mask (bits match
        // tidebar.home_cards_cfg.card_mask: 326 week/8, 327 agenda/16, 328 list/4, 329 music/1,
        // 330 timer/2, 331 notes/32, 332 weather/64, 333 sys/128).
        {
            struct { int id; int bit; const wchar_t* name; } hc[] = {
                {326, 8,   L"日历月视图"},
                {327, 16,  L"日程列表"},
                {328, 4,   L"待办事项"},
                {329, 1,   L"媒体大卡片"},
                {330, 2,   L"番茄钟与专注"},
                {331, 32,  L"快捷笔记"},
                {332, 64,  L"天气"},
                {333, 128, L"系统状态"},
            };
            HMENU mhc = CreatePopupMenu();
            for (const auto& h : hc) {
                loc_append(mhc, MF_STRING | ((g_home_cards_mask & h.bit) ? MF_CHECKED : MF_UNCHECKED), h.id, h.name);
            }
            loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mhc), L"Home 卡片显示开关");
        }
        int hidden_n = tbenum::hidden_count();
        std::wstring hidden_label = std::wstring(loc_str(916, L"恢复隐藏的应用")) + L" (" + std::to_wstring(hidden_n) + L")";
        loc_append(m, MF_STRING | (hidden_n > 0 ? 0 : MF_GRAYED), 180, hidden_label.c_str());
        loc_append(m, MF_SEPARATOR, 0, nullptr);
        // S3: power submenu (top-level next to settings folder / quit, NOT inside 面板与工具).
        // cmd 350..354: avoids 292–309 (Hub), 310–313 (audio/calendar/stash/pill) and the
        // 300–331 window-switch ids.
        HMENU mpw = CreatePopupMenu();
        loc_append(mpw, MF_STRING, 350, L"锁定屏幕");
        loc_append(mpw, MF_STRING, 351, L"睡眠");
        loc_append(mpw, MF_STRING, 352, L"重启");
        loc_append(mpw, MF_STRING, 353, L"关机");
        loc_append(mpw, MF_STRING, 354, L"注销");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mpw), L"电源");
        loc_append(m, MF_STRING, 160, L"打开设置文件夹");
        loc_append(m, MF_STRING, 161, L"退出 Tidebar");
        loc_append(m, MF_SEPARATOR, 0, nullptr);
        HMENU mr = CreatePopupMenu();
        loc_append(mr, MF_STRING | (g_menu_state[10] == 0 ? MF_CHECKED : MF_UNCHECKED), 170, L"自动（整颗胶囊）");
        loc_append(mr, MF_STRING | (g_menu_state[10] == 8 ? MF_CHECKED : MF_UNCHECKED), 171, L"小圆角 8");
        loc_append(mr, MF_STRING | (g_menu_state[10] == 14 ? MF_CHECKED : MF_UNCHECKED), 172, L"中圆角 14");
        loc_append(mr, MF_STRING | (g_menu_state[10] == 20 ? MF_CHECKED : MF_UNCHECKED), 173, L"大圆角 20");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mr), loc_str(908, L"圆角"));
        // A-01: glass strength (tint opacity) presets, 35..92 %.
        HMENU msr = CreatePopupMenu();
        int spct = g_menu_state[21];
        auto schk = [spct](int v) { return spct == v ? MF_CHECKED : MF_UNCHECKED; };
        loc_append(msr, MF_STRING | schk(35), 260, L"轻薄 35%");
        loc_append(msr, MF_STRING | schk(48), 261, L"清透 48%");
        loc_append(msr, MF_STRING | schk(64), 262, L"标准 64%");
        loc_append(msr, MF_STRING | schk(80), 263, L"醇厚 80%");
        loc_append(msr, MF_STRING | schk(92), 264, L"浓墨 92%");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(msr), loc_str(909, L"玻璃强度"));
        HMENU mg = CreatePopupMenu();
        loc_append(mg, MF_STRING | (g_menu_state[11] == 0 ? MF_CHECKED : MF_UNCHECKED), 175, L"紧凑 0");
        loc_append(mg, MF_STRING | (g_menu_state[11] == 4 ? MF_CHECKED : MF_UNCHECKED), 176, L"标准 4");
        loc_append(mg, MF_STRING | (g_menu_state[11] == 8 ? MF_CHECKED : MF_UNCHECKED), 177, L"宽松 8");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mg), loc_str(910, L"图标间距"));
        // F-04: motion feel (Springy / Calm) and speed tier (fast / normal / slow).
        HMENU mmo = CreatePopupMenu();
        loc_append(mmo, MF_STRING | (g_menu_state[12] == 0 ? MF_CHECKED : MF_UNCHECKED), 190, L"弹跳 Springy");
        loc_append(mmo, MF_STRING | (g_menu_state[12] == 1 ? MF_CHECKED : MF_UNCHECKED), 191, L"平静 Calm");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mmo), loc_str(911, L"动效手感"));
        HMENU msp = CreatePopupMenu();
        loc_append(msp, MF_STRING | (g_menu_state[13] == 0 ? MF_CHECKED : MF_UNCHECKED), 195, L"快");
        loc_append(msp, MF_STRING | (g_menu_state[13] == 1 ? MF_CHECKED : MF_UNCHECKED), 196, L"标准");
        loc_append(msp, MF_STRING | (g_menu_state[13] == 2 ? MF_CHECKED : MF_UNCHECKED), 197, L"慢");
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(msp), loc_str(912, L"速度"));
        // F-04: accent colour sources (wallpaper / Windows / screen picker / custom hex / palette).
        HMENU mac = CreatePopupMenu();
        int amode = g_menu_state[14];
        int ahex = g_menu_state[15] & 0xFFFFFF;
        loc_append(mac, MF_STRING | (amode == 0 ? MF_CHECKED : MF_UNCHECKED), 230, L"壁纸取色（自动）");
        loc_append(mac, MF_STRING | (amode == 2 ? MF_CHECKED : MF_UNCHECKED), 231, L"跟随 Windows");
        loc_append(mac, MF_STRING | (amode == 3 ? MF_CHECKED : MF_UNCHECKED), 232, L"从屏幕取色…");
        wchar_t hexbuf[24]{};
        swprintf(hexbuf, 24, L"#%06X", static_cast<unsigned>(ahex));
        std::wstring custom_label = std::wstring(loc_str(917, L"自定义色值…")) + L"（" + hexbuf + L"）";
        loc_append(mac, MF_STRING | (amode == 4 ? MF_CHECKED : MF_UNCHECKED), 233, custom_label.c_str());
        loc_append(mac, MF_SEPARATOR, 0, nullptr);
        struct { int id; unsigned rgb; const wchar_t* name; } pals[] = {
            {240, 0x6366F1, L"靛蓝 Indigo"},
            {241, 0x14B8A6, L"青绿 Teal"},
            {242, 0xF59E0B, L"琥珀 Amber"},
            {243, 0xF43F5E, L"玫红 Rose"},
            {244, 0x8B5CF6, L"紫罗兰 Violet"},
            {245, 0x10B981, L"翡翠 Emerald"},
        };
        for (const auto& pl : pals) {
            bool on = pl.id == 240 ? (amode == 1 || (amode == 4 && ahex == 0x6366F1)) : (amode == 4 && ahex == static_cast<int>(pl.rgb));
            loc_append(mac, MF_STRING | (on ? MF_CHECKED : MF_UNCHECKED), pl.id, pl.name);
        }
        // F-04 ⑧: up to five dominant wallpaper colours (0 = no sample available).
        loc_append(mac, MF_SEPARATOR, 0, nullptr);
        for (int i = 0; i < 5; ++i) {
            int col = g_menu_state[16 + i] & 0xFFFFFF;
            wchar_t lb[64]{};
            if (col != 0) {
                wchar_t hx[16]{};
                swprintf(hx, 16, L"#%06X", static_cast<unsigned>(col));
                swprintf(lb, 64, loc_str(918, L"壁纸主色 %d（%s）"), i + 1, hx);
            } else {
                swprintf(lb, 64, loc_str(919, L"壁纸主色 %d（无采样）"), i + 1);
            }
            bool won = amode == 5 && col != 0 && ahex == col;
            loc_append(mac, MF_STRING | (won ? MF_CHECKED : MF_UNCHECKED) | (col == 0 ? MF_GRAYED : 0), 250 + i, lb);
        }
        loc_append(m, MF_POPUP | MF_STRING, reinterpret_cast<UINT_PTR>(mac), loc_str(913, L"强调色"));
    }
    HWND owner = g_hwnd;
    if (owner) {
        // Bring the owner to the foreground so the popup does not dismiss itself on the
        // first click (foreground lock workaround used by tray-icon menus).
        HWND fg = GetForegroundWindow();
        DWORD fg_tid = fg ? GetWindowThreadProcessId(fg, nullptr) : 0;
        DWORD my_tid = GetCurrentThreadId();
        bool attached = false;
        if (fg_tid && fg_tid != my_tid) attached = AttachThreadInput(my_tid, fg_tid, TRUE) != 0;
        SetForegroundWindow(owner);
        BringWindowToTop(owner);
        if (attached) AttachThreadInput(my_tid, fg_tid, FALSE);
    }
    POINT pt{};
    GetCursorPos(&pt);
    int cmd = static_cast<int>(TrackPopupMenuEx(m, TPM_RETURNCMD | TPM_RIGHTBUTTON | TPM_NONOTIFY, pt.x, pt.y, owner, nullptr));
    if (owner) PostMessageW(owner, WM_NULL, 0, 0);
    DestroyMenu(m);
    return cmd;
}


__declspec(dllexport) void tb_draw_begin() {
    end_open_surface();
    for (int i = 0; i < TB_MAX_SURFACES; ++i) {
        g_surfaces[i].dc = nullptr;
        g_surfaces[i].brush = nullptr;
        g_surfaces[i].drawing = false;
    }
}

__declspec(dllexport) void tb_draw_end() { end_open_surface(); }

// Toggle keyboard capture for text-input panels: removes WS_EX_NOACTIVATE, takes focus and
// routes WM_KEYDOWN/WM_CHAR into the event ring; restoring puts NOACTIVATE back.
__declspec(dllexport) void tb_set_key_mode(int32_t on) {
    bool want = on != 0;
    if (want == g_key_mode) return;
    g_key_mode = want;
    if (!g_hwnd) return;
    LONG_PTR ex = GetWindowLongPtrW(g_hwnd, GWL_EXSTYLE);
    if (want) {
        SetWindowLongPtrW(g_hwnd, GWL_EXSTYLE, ex & ~static_cast<LONG_PTR>(WS_EX_NOACTIVATE));
        ShowWindow(g_hwnd, SW_SHOW);
        SetWindowPos(g_hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
        // The system Chinese IME would otherwise turn every letter into VK_PROCESSKEY (229);
        // panels consume raw keys/WM_CHAR, so detach the IME while keyboard capture is on.
        ImmAssociateContextEx(g_hwnd, nullptr, 0);
        SetForegroundWindow(g_hwnd);
        SetFocus(g_hwnd);
    } else {
        ImmAssociateContextEx(g_hwnd, nullptr, IACE_DEFAULT);
        SetWindowLongPtrW(g_hwnd, GWL_EXSTYLE, ex | static_cast<LONG_PTR>(WS_EX_NOACTIVATE));
    }
}

// Absolute path of the running executable (UTF-8), used for autostart registration.
__declspec(dllexport) int32_t tb_exe_path(uint8_t* out, size_t cap) {
    wchar_t wbuf[1024];
    DWORD n = GetModuleFileNameW(nullptr, wbuf, 1024);
    if (n == 0 || n >= 1024 || !out || cap == 0) return -1;
    int m = WideCharToMultiByte(CP_UTF8, 0, wbuf, static_cast<int>(n), reinterpret_cast<char*>(out), static_cast<int>(cap), nullptr, nullptr);
    return m > 0 ? m : -1;
}

// Primary monitor work area in logical DIPs (panels clamp their height to fit above the bar).
__declspec(dllexport) float tb_work_w() {
    MONITORINFO mi{};
    mi.cbSize = sizeof(mi);
    if (!GetMonitorInfoW(MonitorFromWindow(g_hwnd, MONITOR_DEFAULTTOPRIMARY), &mi)) return 0.0f;
    return static_cast<float>(mi.rcWork.right - mi.rcWork.left) / g_scale;
}
__declspec(dllexport) float tb_work_h() {
    MONITORINFO mi{};
    mi.cbSize = sizeof(mi);
    if (!GetMonitorInfoW(MonitorFromWindow(g_hwnd, MONITOR_DEFAULTTOPRIMARY), &mi)) return 0.0f;
    return static_cast<float>(mi.rcWork.bottom - mi.rcWork.top) / g_scale;
}

__declspec(dllexport) int32_t tb_take_dirty() {
    if (g_region_dirty && g_inited && g_open) {
        g_region_dirty = false;
        tbhost::apply_window_region();
    }
    int v = g_dirty_flag ? 1 : 0;
    g_dirty_flag = false;
    return v;
}

} // extern "C"

namespace tbhost {

ID2D1DeviceContext* draw_context_for(int surface) {
    if (surface < 0 || surface >= TB_MAX_SURFACES) return nullptr;
    if (g_open_surface != surface) {
        if (!open_surface_session(surface)) return nullptr;
    }
    return g_surfaces[surface].drawing ? g_surfaces[surface].dc : nullptr;
}

ID2D1SolidColorBrush* draw_brush_for(int surface) {
    if (surface < 0 || surface >= TB_MAX_SURFACES) return nullptr;
    if (g_open_surface != surface) {
        if (!open_surface_session(surface)) return nullptr;
    }
    return g_surfaces[surface].drawing ? g_surfaces[surface].brush : nullptr;
}

void draw_origin(int surface, float& ox, float& oy) {
    if (surface < 0 || surface >= TB_MAX_SURFACES) { ox = 0.0f; oy = 0.0f; return; }
    ox = g_surfaces[surface].draw_off_x;
    oy = g_surfaces[surface].draw_off_y;
}

bool draw_session_begin() { return true; }
void draw_session_end() { end_open_surface(); }

} // namespace tbhost
