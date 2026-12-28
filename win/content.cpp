// PRD-ID: A-01, A-02, E-02
#include "native.h"

#include <d2d1.h>

#include <cmath>
#include <cstring>
#include <vector>

HICON tb_get_group_icon(int index) { return tbenum::icon(index); }

// Exported by win/launcher.cpp for the Start-menu icon cache (B-01/B-02).
extern "C" int32_t tb_launch_gen();
extern "C" int64_t tb_l_hicon(int32_t index);

namespace {

IDWriteFactory* g_dw = nullptr;
ID2D1Bitmap1* g_iconBitmap[TB_MAX_GROUPS]{};
HICON g_iconHandle[TB_MAX_GROUPS]{};
// Alt+Tab switcher icons (B-04/D-01): one cache slot per visible card.
ID2D1Bitmap1* g_swIconBitmap[16]{};
HICON g_swIconHandle[16]{};
// Start-menu app icons (B-01): one slot per launcher entry; dropped whenever launcher.cpp
// reports a new scan generation (HICON indices change) or the draw context is rebuilt.
constexpr int TB_MAX_LAUNCH_ICONS = 1024;
ID2D1Bitmap1* g_launchIconBitmap[TB_MAX_LAUNCH_ICONS]{};
HICON g_launchIconHandle[TB_MAX_LAUNCH_ICONS]{};
int32_t g_launchIconGen = -1;
ID2D1DeviceContext* g_launchIconDc = nullptr;

void reset_launch_icons() {
    for (int i = 0; i < TB_MAX_LAUNCH_ICONS; ++i) {
        if (g_launchIconBitmap[i]) { g_launchIconBitmap[i]->Release(); g_launchIconBitmap[i] = nullptr; }
        g_launchIconHandle[i] = nullptr;
    }
    g_launchIconDc = nullptr;
}

// Small cache of text formats keyed by quantized size, alignment and weight.
struct FormatEntry {
    int key;
    IDWriteTextFormat* fmt;
};
FormatEntry g_formats[32]{};
int g_formatCount = 0;

inline D2D1_COLOR_F color_of(uint32_t argb) {
    float a = static_cast<float>((argb >> 24) & 0xFF) / 255.0f;
    float r = static_cast<float>((argb >> 16) & 0xFF) / 255.0f;
    float g = static_cast<float>((argb >> 8) & 0xFF) / 255.0f;
    float b = static_cast<float>(argb & 0xFF) / 255.0f;
    return D2D1::ColorF(r, g, b, a);
}

ID2D1Bitmap1* create_icon_bitmap(ID2D1DeviceContext* dc, HICON hicon) {
    if (!dc || !hicon) return nullptr;
    ICONINFO ii{};
    if (!GetIconInfo(hicon, &ii)) return nullptr;

    HBITMAP colorBmp = ii.hbmColor;
    HBITMAP maskBmp = ii.hbmMask;
    BITMAP bm{};
    if (colorBmp) GetObjectW(colorBmp, sizeof(bm), &bm);
    else if (maskBmp) GetObjectW(maskBmp, sizeof(bm), &bm);
    int w = bm.bmWidth;
    int h = bm.bmHeight;
    if (maskBmp) DeleteObject(maskBmp);

    ID2D1Bitmap1* result = nullptr;
    if (w > 0 && h > 0 && w <= 256 && h <= 256) {
        std::vector<uint32_t> bits(static_cast<size_t>(w * h), 0);
        if (colorBmp) {
            BITMAPINFO bi{};
            bi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
            bi.bmiHeader.biWidth = w;
            bi.bmiHeader.biHeight = -h;
            bi.bmiHeader.biPlanes = 1;
            bi.bmiHeader.biBitCount = 32;
            bi.bmiHeader.biCompression = BI_RGB;
            HDC screen = GetDC(nullptr);
            if (GetDIBits(screen, colorBmp, 0, h, bits.data(), &bi, DIB_RGB_COLORS) == h) {
                bool anyAlpha = false;
                for (size_t i = 0; i < bits.size(); ++i) {
                    if ((bits[i] >> 24) != 0) { anyAlpha = true; break; }
                }
                if (!anyAlpha && maskBmp) {
                    BITMAPINFO mbi{};
                    mbi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
                    mbi.bmiHeader.biWidth = w;
                    mbi.bmiHeader.biHeight = -h;
                    mbi.bmiHeader.biPlanes = 1;
                    mbi.bmiHeader.biBitCount = 32;
                    mbi.bmiHeader.biCompression = BI_RGB;
                    std::vector<uint32_t> mbits(static_cast<size_t>(w * h), 0);
                    if (GetDIBits(screen, maskBmp, 0, h, mbits.data(), &mbi, DIB_RGB_COLORS) == h) {
                        for (size_t i = 0; i < bits.size(); ++i) {
                            uint32_t a = (mbits[i] & 0xFFFFFFu) ? 0u : 255u;
                            uint32_t r = (bits[i] >> 16) & 0xFFu;
                            uint32_t g = (bits[i] >> 8) & 0xFFu;
                            uint32_t b = bits[i] & 0xFFu;
                            bits[i] = (a << 24) | ((r * a / 255) << 16) | ((g * a / 255) << 8) | (b * a / 255);
                        }
                    }
                } else {
                    for (size_t i = 0; i < bits.size(); ++i) {
                        uint32_t px = bits[i];
                        uint32_t a = anyAlpha ? (px >> 24) : 255u;
                        uint32_t r = ((px >> 16) & 0xFF) * a / 255;
                        uint32_t g = ((px >> 8) & 0xFF) * a / 255;
                        uint32_t b = (px & 0xFF) * a / 255;
                        bits[i] = (a << 24) | (r << 16) | (g << 8) | b;
                    }
                }
                auto props = D2D1::BitmapProperties1(
                    D2D1_BITMAP_OPTIONS_NONE,
                    D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED));
                D2D1_SIZE_U sz = D2D1::SizeU(w, h);
                dc->CreateBitmap(sz, bits.data(), static_cast<UINT32>(w * 4), &props, &result);
            }
            ReleaseDC(nullptr, screen);
        }
    }

    if (colorBmp) DeleteObject(colorBmp);
    return result;
}

ID2D1Bitmap1* cached_icon(ID2D1DeviceContext* dc, int index, HICON hicon) {
    if (!dc || !hicon || index < 0 || index >= TB_MAX_GROUPS) return nullptr;
    if (g_iconBitmap[index] && g_iconHandle[index] == hicon) return g_iconBitmap[index];
    if (g_iconBitmap[index]) {
        g_iconBitmap[index]->Release();
        g_iconBitmap[index] = nullptr;
        g_iconHandle[index] = nullptr;
    }
    ID2D1Bitmap1* bmp = create_icon_bitmap(dc, hicon);
    if (bmp) {
        g_iconBitmap[index] = bmp;
        g_iconHandle[index] = hicon;
    }
    return bmp;
}

IDWriteTextFormat* text_format(float size, int align, int weight) {
    if (!g_dw) return nullptr;
    int sizeKey = static_cast<int>(std::round(size * 10.0f));
    int key = (sizeKey * 4 + (align >= 0 && align <= 2 ? align : 0)) * 4 + (weight >= 0 && weight <= 2 ? weight : 0);
    for (int i = 0; i < g_formatCount; ++i) {
        if (g_formats[i].key == key) return g_formats[i].fmt;
    }
    if (g_formatCount >= 32) {
        g_formats[0].fmt->Release();
        g_formats[0] = g_formats[31];
        g_formatCount = 31;
    }
    DWRITE_FONT_WEIGHT fw = DWRITE_FONT_WEIGHT_SEMI_BOLD;
    if (weight == 0) fw = DWRITE_FONT_WEIGHT_NORMAL;
    else if (weight == 2) fw = DWRITE_FONT_WEIGHT_BOLD;
    IDWriteTextFormat* fmt = nullptr;
    HRESULT hr = g_dw->CreateTextFormat(L"Segoe UI", nullptr, fw,
                                        DWRITE_FONT_STYLE_NORMAL, DWRITE_FONT_STRETCH_NORMAL,
                                        size, L"en-US", &fmt);
    if (FAILED(hr) || !fmt) return nullptr;

    DWRITE_TEXT_ALIGNMENT ta = DWRITE_TEXT_ALIGNMENT_LEADING;
    if (align == 1) ta = DWRITE_TEXT_ALIGNMENT_CENTER;
    else if (align == 2) ta = DWRITE_TEXT_ALIGNMENT_TRAILING;
    fmt->SetTextAlignment(ta);
    fmt->SetParagraphAlignment(DWRITE_PARAGRAPH_ALIGNMENT_CENTER);
    fmt->SetWordWrapping(DWRITE_WORD_WRAPPING_NO_WRAP);

    g_formats[g_formatCount++] = FormatEntry{key, fmt};
    return fmt;
}

void fill_rr(ID2D1DeviceContext* dc, ID2D1SolidColorBrush* brush,
             float x, float y, float w, float h, float r, uint32_t argb) {
    if (!dc || !brush || w <= 0.0f || h <= 0.0f || (argb >> 24) == 0) return;
    brush->SetColor(color_of(argb));
    auto geom = D2D1::RoundedRect(D2D1::RectF(x, y, x + w, y + h), r, r);
    dc->FillRoundedRectangle(geom, brush);
}

} // namespace

namespace tbcontent {

void init_resources(ID2D1Factory1* d2d, IDWriteFactory* dw) {
    (void)d2d;
    release_resources();
    if (dw) {
        g_dw = dw;
        g_dw->AddRef();
    }
}

void release_resources() {
    for (int i = 0; i < 32; ++i) {
        if (g_formats[i].fmt) { g_formats[i].fmt->Release(); g_formats[i].fmt = nullptr; }
    }
    g_formatCount = 0;
    for (int i = 0; i < TB_MAX_GROUPS; ++i) {
        if (g_iconBitmap[i]) { g_iconBitmap[i]->Release(); g_iconBitmap[i] = nullptr; }
        g_iconHandle[i] = nullptr;
    }
    for (int i = 0; i < 16; ++i) {
        if (g_swIconBitmap[i]) { g_swIconBitmap[i]->Release(); g_swIconBitmap[i] = nullptr; }
        g_swIconHandle[i] = nullptr;
    }
    if (g_dw) { g_dw->Release(); g_dw = nullptr; }
}

} // namespace tbcontent

namespace {

// Maps window DIPs onto the atlas pixels of the surface under the reference point.
struct SurfaceMap {
    int surface = -1;
    ID2D1DeviceContext* dc = nullptr;
    ID2D1SolidColorBrush* brush = nullptr;
    float ox = 0.0f, oy = 0.0f, s = 1.0f;
    float lx = 0.0f, ly = 0.0f; // surface origin in window DIPs

    // refx/refy: a point inside the intended surface (shape center).
    explicit SurfaceMap(float refx, float refy) {
        s = tbhost::scale();
        surface = tbhost::surface_at(refx, refy);
        if (surface < 0) return;
        const TbSurfSpec* spec = tbhost::surface_spec(surface);
        if (!spec) { surface = -1; return; }
        lx = spec->x;
        ly = spec->y;
        dc = tbhost::draw_context_for(surface);
        if (!dc) { surface = -1; return; }
        brush = tbhost::draw_brush_for(surface);
        tbhost::draw_origin(surface, ox, oy);
    }
    float x(float wx) const { return ox + (wx - lx) * s; }
    float y(float wy) const { return oy + (wy - ly) * s; }
    D2D1_RECT_F rect(float rx, float ry, float rw, float rh) const {
        float px0 = x(rx), py0 = y(ry);
        return D2D1::RectF(px0, py0, px0 + rw * s, py0 + rh * s);
    }
};

} // namespace

namespace tbcontent {

void draw_round_rect(float x, float y, float w, float h, float radius, uint32_t argb) {
    if (w <= 0.0f || h <= 0.0f || (argb >> 24) == 0) return;
    SurfaceMap m(x + w * 0.5f, y + h * 0.5f);
    if (!m.dc) return;
    fill_rr(m.dc, m.brush, m.x(x), m.y(y), w * m.s, h * m.s, radius * m.s, argb);
}

void draw_round_stroke(float x, float y, float w, float h, float radius, float thickness, uint32_t argb) {
    if (w <= 0.0f || h <= 0.0f || thickness <= 0.0f || (argb >> 24) == 0) return;
    SurfaceMap m(x + w * 0.5f, y + h * 0.5f);
    if (!m.dc || !m.brush) return;
    m.brush->SetColor(color_of(argb));
    auto geom = D2D1::RoundedRect(m.rect(x, y, w, h), radius * m.s, radius * m.s);
    m.dc->DrawRoundedRectangle(geom, m.brush, thickness * m.s, nullptr);
}

void draw_circle(float cx, float cy, float r, uint32_t argb) {
    if (r <= 0.0f || (argb >> 24) == 0) return;
    SurfaceMap m(cx, cy);
    if (!m.dc || !m.brush) return;
    m.brush->SetColor(color_of(argb));
    D2D1_ELLIPSE e = D2D1::Ellipse(D2D1::Point2F(m.x(cx), m.y(cy)), r * m.s, r * m.s);
    m.dc->FillEllipse(e, m.brush);
}

// Radial glow: argb at the center fading to transparent at `radius` (ripples / liquid press pulse).
void draw_glow(float cx, float cy, float radius, uint32_t argb) {
    if (radius <= 0.5f || (argb >> 24) == 0) return;
    SurfaceMap m(cx, cy);
    if (!m.dc || !m.brush) return;
    ID2D1DeviceContext* dc = m.dc;
    D2D1_GRADIENT_STOP stops[3] = {
        {0.0f, color_of(argb)},
        {0.55f, color_of(argb & 0x40FFFFFFu)},
        {1.0f, color_of(argb & 0x00FFFFFFu)},
    };
    ID2D1GradientStopCollection* sc = nullptr;
    if (FAILED(dc->CreateGradientStopCollection(stops, 3, &sc)) || !sc) return;
    D2D1_ELLIPSE e = D2D1::Ellipse(D2D1::Point2F(m.x(cx), m.y(cy)), radius * m.s, radius * m.s);
    ID2D1RadialGradientBrush* gb = nullptr;
    D2D1_RADIAL_GRADIENT_BRUSH_PROPERTIES gp{};
    gp.center = D2D1::Point2F(m.x(cx), m.y(cy));
    gp.gradientOriginOffset = D2D1::Point2F(0.0f, 0.0f);
    gp.radiusX = radius * m.s;
    gp.radiusY = radius * m.s;
    if (SUCCEEDED(dc->CreateRadialGradientBrush(gp, sc, &gb)) && gb) {
        dc->FillEllipse(e, gb);
        gb->Release();
    }
    sc->Release();
}

void draw_win_icon(int index, float cx, float cy, float size) {
    HICON hicon = tb_get_group_icon(index);
    if (!hicon || size <= 0.0f) return;
    SurfaceMap m(cx, cy);
    if (!m.dc) return;
    ID2D1Bitmap1* bmp = cached_icon(m.dc, index, hicon);
    if (!bmp) return;
    float px = m.x(cx), py = m.y(cy), half = size * m.s * 0.5f;
    auto dst = D2D1::RectF(px - half, py - half, px + half, py + half);
    m.dc->DrawBitmap(bmp, dst, 1.0f, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, nullptr);
}

void draw_sw_icon(int slot, float cx, float cy, float size) {
    if (slot < 0 || slot >= 16 || size <= 0.0f) return;
    HICON hicon = tbenum::sw_icon(slot);
    if (!hicon) return;
    SurfaceMap m(cx, cy);
    if (!m.dc) return;
    ID2D1Bitmap1* bmp = g_swIconBitmap[slot];
    if (!bmp || g_swIconHandle[slot] != hicon) {
        if (g_swIconBitmap[slot]) { g_swIconBitmap[slot]->Release(); g_swIconBitmap[slot] = nullptr; }
        g_swIconHandle[slot] = nullptr;
        bmp = create_icon_bitmap(m.dc, hicon);
        if (bmp) { g_swIconBitmap[slot] = bmp; g_swIconHandle[slot] = hicon; }
    }
    if (!bmp) return;
    float px = m.x(cx), py = m.y(cy), half = size * m.s * 0.5f;
    auto dst = D2D1::RectF(px - half, py - half, px + half, py + half);
    m.dc->DrawBitmap(bmp, dst, 1.0f, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, nullptr);
}

void draw_text_utf8(const uint8_t* data, size_t len, float x, float y, float w, float h,
                    float size, uint32_t argb, int align, int weight) {
    if (!data || len == 0 || size <= 0.0f || (argb >> 24) == 0) return;
    SurfaceMap m(x + w * 0.5f, y + h * 0.5f);
    if (!m.dc || !m.brush) return;

    int inLen = static_cast<int>(len > 2048 ? 2048 : len);
    int wLen = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), inLen, nullptr, 0);
    if (wLen <= 0 || wLen > 1024) return;
    wchar_t wbuf[1025]{};
    MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), inLen, wbuf, wLen);

    IDWriteTextFormat* fmt = text_format(size * m.s, align, weight);
    if (!fmt) return;
    m.brush->SetColor(color_of(argb));
    auto rect = m.rect(x, y, w, h);
    m.dc->DrawText(wbuf, static_cast<UINT32>(wLen), fmt, &rect, m.brush, D2D1_DRAW_TEXT_OPTIONS_NONE, DWRITE_MEASURING_MODE_NATURAL);
}

// Start-menu entry icon: draws the real shell HICON extracted by launcher.cpp, centered at
// (cx, cy) with the given size in DIPs. Returns 1 when a bitmap was drawn, 0 when the entry
// has no icon (out of range, extraction failed, or the point is off-surface) so the caller
// can fall back to a letter tile.
int32_t draw_launch_icon(int32_t index, float cx, float cy, float size) {
    if (index < 0 || index >= TB_MAX_LAUNCH_ICONS || size <= 0.0f) return 0;
    SurfaceMap m(cx, cy);
    if (!m.dc) return 0;
    const int32_t gen = tb_launch_gen();
    if (gen != g_launchIconGen || m.dc != g_launchIconDc) {
        reset_launch_icons();
        g_launchIconGen = gen;
        g_launchIconDc = m.dc;
    }
    HICON hicon = reinterpret_cast<HICON>(static_cast<INT_PTR>(tb_l_hicon(index)));
    if (!hicon) return 0;
    ID2D1Bitmap1* bmp = g_launchIconBitmap[index];
    if (!bmp || g_launchIconHandle[index] != hicon) {
        if (g_launchIconBitmap[index]) { g_launchIconBitmap[index]->Release(); g_launchIconBitmap[index] = nullptr; }
        g_launchIconHandle[index] = nullptr;
        bmp = create_icon_bitmap(m.dc, hicon);
        if (bmp) { g_launchIconBitmap[index] = bmp; g_launchIconHandle[index] = hicon; }
    }
    if (!bmp) return 0;
    float px = m.x(cx), py = m.y(cy), half = size * m.s * 0.5f;
    auto dst = D2D1::RectF(px - half, py - half, px + half, py + half);
    m.dc->DrawBitmap(bmp, dst, 1.0f, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, nullptr);
    return 1;
}

} // namespace tbcontent

extern "C" {

__declspec(dllexport) void tb_draw_round_rect(float x, float y, float w, float h, float radius, uint32_t argb) {
    tbcontent::draw_round_rect(x, y, w, h, radius, argb);
}

__declspec(dllexport) void tb_draw_round_stroke(float x, float y, float w, float h, float radius, float thickness, uint32_t argb) {
    tbcontent::draw_round_stroke(x, y, w, h, radius, thickness, argb);
}

__declspec(dllexport) void tb_draw_circle(float cx, float cy, float r, uint32_t argb) {
    tbcontent::draw_circle(cx, cy, r, argb);
}

__declspec(dllexport) void tb_draw_glow(float cx, float cy, float radius, uint32_t argb) {
    tbcontent::draw_glow(cx, cy, radius, argb);
}

__declspec(dllexport) void tb_draw_win_icon(int index, float cx, float cy, float size) {
    tbcontent::draw_win_icon(index, cx, cy, size);
}

__declspec(dllexport) void tb_sw_icon(int32_t i, float cx, float cy, float size) {
    tbcontent::draw_sw_icon(i, cx, cy, size);
}

__declspec(dllexport) int32_t tb_l_icon(int32_t index, float cx, float cy, float size) {
    return tbcontent::draw_launch_icon(index, cx, cy, size);
}

__declspec(dllexport) void tb_draw_text(uint64_t ptr_addr, uint64_t byte_len, float x, float y, float w, float h,
                                       float size, uint32_t argb, int32_t align, int32_t weight) {
    tbcontent::draw_text_utf8(reinterpret_cast<const uint8_t*>(ptr_addr), static_cast<size_t>(byte_len),
                              x, y, w, h, size, argb, align, weight);
}

} // extern "C"

// ---------- B5: real tray icons (screen-extracted HICONs from win/tray_host.cpp) ----------
// Appended for the tray panel: one D2D bitmap per host cache slot, rebuilt whenever the
// HICON address or the tray host's icon generation changes (refresh() destroys and rebuilds
// every HICON, so addresses can be reused).
extern "C" int64_t tb_tray_hicon(int32_t index);
extern "C" int32_t tb_tray_icon_gen(void);

namespace {

constexpr int TB_MAX_TRAY_ICONS = 64;
ID2D1Bitmap1* g_trayIconBitmap[TB_MAX_TRAY_ICONS]{};
HICON g_trayIconHandle[TB_MAX_TRAY_ICONS]{};
ID2D1DeviceContext* g_trayIconDc = nullptr;
int32_t g_trayIconGen = -1;

void reset_tray_icons() {
    for (int i = 0; i < TB_MAX_TRAY_ICONS; ++i) {
        if (g_trayIconBitmap[i]) { g_trayIconBitmap[i]->Release(); g_trayIconBitmap[i] = nullptr; }
        g_trayIconHandle[i] = nullptr;
    }
    g_trayIconDc = nullptr;
}

} // namespace

namespace tbcontent {

// Draw the real tray icon `index` (HICON address from tb_tray_hicon) centred at (cx, cy),
// `size` DIPs square. Returns 1 when a bitmap was drawn, 0 when the host has no icon / the
// index is out of range / the point is off-surface (the caller keeps its monogram badge).
int32_t draw_tray_icon(int32_t index, float cx, float cy, float size) {
    if (index < 0 || index >= TB_MAX_TRAY_ICONS || size <= 0.0f) return 0;
    SurfaceMap m(cx, cy);
    if (!m.dc) return 0;
    const int32_t gen = tb_tray_icon_gen();
    if (gen != g_trayIconGen || m.dc != g_trayIconDc) {
        reset_tray_icons();
        g_trayIconGen = gen;
        g_trayIconDc = m.dc;
    }
    HICON hicon = reinterpret_cast<HICON>(static_cast<INT_PTR>(tb_tray_hicon(index)));
    if (!hicon) return 0;
    ID2D1Bitmap1* bmp = g_trayIconBitmap[index];
    if (!bmp || g_trayIconHandle[index] != hicon) {
        if (g_trayIconBitmap[index]) { g_trayIconBitmap[index]->Release(); g_trayIconBitmap[index] = nullptr; }
        g_trayIconHandle[index] = nullptr;
        bmp = create_icon_bitmap(m.dc, hicon);
        if (bmp) { g_trayIconBitmap[index] = bmp; g_trayIconHandle[index] = hicon; }
    }
    if (!bmp) return 0;
    const float px = m.x(cx), py = m.y(cy), half = size * m.s * 0.5f;
    auto dst = D2D1::RectF(px - half, py - half, px + half, py + half);
    m.dc->DrawBitmap(bmp, dst, 1.0f, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, nullptr);
    return 1;
}

} // namespace tbcontent

extern "C" __declspec(dllexport) void tb_tray_icon(int32_t index, float cx, float cy, float size) {
    tbcontent::draw_tray_icon(index, cx, cy, size);
}
