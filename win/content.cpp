// PRD-ID: A-01, E-02
#include "native.h"

#include <d2d1.h>

#include <cmath>
#include <cstring>
#include <vector>

HICON tb_get_group_icon(int index) { return tbenum::icon(index); }

namespace {

IDWriteFactory* g_dw = nullptr;
ID2D1Bitmap1* g_iconBitmap[TB_MAX_GROUPS]{};
HICON g_iconHandle[TB_MAX_GROUPS]{};

// Small cache of text formats keyed by quantized size and alignment.
struct FormatEntry {
    int key;
    IDWriteTextFormat* fmt;
};
FormatEntry g_formats[24]{};
int g_formatCount = 0;

inline D2D1_COLOR_F color_of(uint32_t argb) {
    float a = static_cast<float>((argb >> 24) & 0xFF) / 255.0f;
    float r = static_cast<float>((argb >> 16) & 0xFF) / 255.0f;
    float g = static_cast<float>((argb >> 8) & 0xFF) / 255.0f;
    float b = static_cast<float>(argb & 0xFF) / 255.0f;
    return D2D1::ColorF(r, g, b, a);
}

inline int island_for_point(float cx) {
    return (cx >= tbhost::clock_x_dip() - 8.0f) ? 1 : 0;
}

inline float local_x(int island, float x) {
    return x - (island == 0 ? TB_APP_CAP_X : tbhost::clock_x_dip());
}
inline float local_y(float y) {
    return y - TB_CAP_Y;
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
                    // Monochrome mask icons: pixels where mask==0 are foreground black, mask!=0 transparent.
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

IDWriteTextFormat* text_format(float size, int align) {
    if (!g_dw) return nullptr;
    int sizeKey = static_cast<int>(std::round(size * 10.0f));
    int key = sizeKey * 4 + (align >= 0 && align <= 2 ? align : 0);
    for (int i = 0; i < g_formatCount; ++i) {
        if (g_formats[i].key == key) return g_formats[i].fmt;
    }
    if (g_formatCount >= 24) {
        g_formats[0].fmt->Release();
        g_formats[0] = g_formats[23];
        g_formatCount = 23;
    }
    IDWriteTextFormat* fmt = nullptr;
    HRESULT hr = g_dw->CreateTextFormat(L"Segoe UI", nullptr, DWRITE_FONT_WEIGHT_SEMI_BOLD,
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
    for (int i = 0; i < 24; ++i) {
        if (g_formats[i].fmt) { g_formats[i].fmt->Release(); g_formats[i].fmt = nullptr; }
    }
    g_formatCount = 0;
    for (int i = 0; i < TB_MAX_GROUPS; ++i) {
        if (g_iconBitmap[i]) { g_iconBitmap[i]->Release(); g_iconBitmap[i] = nullptr; }
        g_iconHandle[i] = nullptr;
    }
    if (g_dw) { g_dw->Release(); g_dw = nullptr; }
}

} // namespace tbcontent

namespace {

// Maps global bar DIPs onto surface pixels inside the BeginDraw target. Composition's BeginDraw
// returns an identity-transform device context offset into a shared atlas; explicit coordinate
// mapping (without SetTransform) is verified to land on the surface at capsule-local pixel positions.
struct SurfaceMap {
    int island;
    ID2D1DeviceContext* dc = nullptr;
    ID2D1SolidColorBrush* brush = nullptr;
    float ox = 0.0f, oy = 0.0f, s = 1.0f;

    explicit SurfaceMap(int isl) : island(isl) {
        s = tbhost::scale();
        dc = tbhost::draw_context_for(island);
        if (!dc) return;
        brush = tbhost::draw_brush_for(island);
        tbhost::draw_origin(island, ox, oy);
    }
    float x(float global_dip_x) const { return ox + local_x(island, global_dip_x) * s; }
    float y(float global_dip_y) const { return oy + local_y(global_dip_y) * s; }
    D2D1_RECT_F rect(float x, float y, float w, float h) const {
        float lx = this->x(x), ly = this->y(y);
        return D2D1::RectF(lx, ly, lx + w * s, ly + h * s);
    }
};

} // namespace

namespace tbcontent {

void draw_island_sheen(int island, float x, float y, float w, float h, float r, uint32_t argb) {
    SurfaceMap m(island);
    fill_rr(m.dc, m.brush, m.x(x), m.y(y), w * m.s, h * m.s, r * m.s, argb);
}

void draw_round_rect(float x, float y, float w, float h, float radius, uint32_t argb) {
    SurfaceMap m(island_for_point(x + w * 0.5f));
    fill_rr(m.dc, m.brush, m.x(x), m.y(y), w * m.s, h * m.s, radius * m.s, argb);
}

void draw_round_stroke(float x, float y, float w, float h, float radius, float thickness, uint32_t argb) {
    if (w <= 0.0f || h <= 0.0f || thickness <= 0.0f || (argb >> 24) == 0) return;
    SurfaceMap m(island_for_point(x + w * 0.5f));
    if (!m.dc || !m.brush) return;
    m.brush->SetColor(color_of(argb));
    auto geom = D2D1::RoundedRect(m.rect(x, y, w, h), radius * m.s, radius * m.s);
    m.dc->DrawRoundedRectangle(geom, m.brush, thickness * m.s, nullptr);
}

void draw_circle(float cx, float cy, float r, uint32_t argb) {
    if (r <= 0.0f || (argb >> 24) == 0) return;
    SurfaceMap m(island_for_point(cx));
    if (!m.dc || !m.brush) return;
    m.brush->SetColor(color_of(argb));
    D2D1_ELLIPSE e = D2D1::Ellipse(D2D1::Point2F(m.x(cx), m.y(cy)), r * m.s, r * m.s);
    m.dc->FillEllipse(e, m.brush);
}

void draw_win_icon(int index, float cx, float cy, float size) {
    HICON hicon = tb_get_group_icon(index);
    if (!hicon || size <= 0.0f) return;
    SurfaceMap m(island_for_point(cx));
    if (!m.dc) return;
    ID2D1Bitmap1* bmp = cached_icon(m.dc, index, hicon);
    if (!bmp) return;
    float px = m.x(cx), py = m.y(cy), half = size * m.s * 0.5f;
    auto dst = D2D1::RectF(px - half, py - half, px + half, py + half);
    m.dc->DrawBitmap(bmp, dst, 1.0f, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, nullptr);
}

void draw_text_utf8(const uint8_t* data, size_t len, float x, float y, float w, float h,
                    float size, uint32_t argb, int align) {
    if (!data || len == 0 || size <= 0.0f || (argb >> 24) == 0) return;
    SurfaceMap m(island_for_point(x + w * 0.5f));
    if (!m.dc || !m.brush) return;

    int inLen = static_cast<int>(len > 2048 ? 2048 : len);
    int wLen = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), inLen, nullptr, 0);
    if (wLen <= 0 || wLen > 1024) return;
    wchar_t wbuf[1025]{};
    MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), inLen, wbuf, wLen);

    IDWriteTextFormat* fmt = text_format(size * m.s, align);
    if (!fmt) return;
    m.brush->SetColor(color_of(argb));
    auto rect = m.rect(x, y, w, h);
    m.dc->DrawText(wbuf, static_cast<UINT32>(wLen), fmt, &rect, m.brush, D2D1_DRAW_TEXT_OPTIONS_NONE, DWRITE_MEASURING_MODE_NATURAL);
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

__declspec(dllexport) void tb_draw_win_icon(int index, float cx, float cy, float size) {
    tbcontent::draw_win_icon(index, cx, cy, size);
}

__declspec(dllexport) void tb_draw_text(uint64_t ptr_addr, uint64_t byte_len, float x, float y, float w, float h,
                                       float size, uint32_t argb, int32_t align) {
    tbcontent::draw_text_utf8(reinterpret_cast<const uint8_t*>(ptr_addr), static_cast<size_t>(byte_len),
                              x, y, w, h, size, argb, align);
}

// Capsule glossy inner highlight: draws a subtle top half sheen on top of compositor tint.
__declspec(dllexport) void tb_draw_capsule(float x, float y, float w, float h, float radius, int32_t dark, float glow) {
    SurfaceMap m(island_for_point(x + w * 0.5f));
    ID2D1DeviceContext* dc = m.dc;
    if (!dc || w <= 4.0f || h <= 4.0f) return;

    float lx = m.x(x), ly = m.y(y), pw = w * m.s, ph = h * m.s;
    float inset = 2.0f * m.s;
    auto rect = D2D1::RectF(lx + inset, ly + inset, lx + pw - inset, ly + ph * 0.52f);
    auto gradProps = D2D1::LinearGradientBrushProperties(
        D2D1::Point2F(lx, ly), D2D1::Point2F(lx, ly + ph * 0.55f));
    D2D1_GRADIENT_STOP stops[2] = {
        {0.0f, dark ? D2D1::ColorF(1.0f, 1.0f, 1.0f, 0.14f + glow * 0.06f) : D2D1::ColorF(1.0f, 1.0f, 1.0f, 0.42f)},
        {1.0f, D2D1::ColorF(1.0f, 1.0f, 1.0f, 0.0f)},
    };
    ID2D1GradientStopCollection* sc = nullptr;
    if (SUCCEEDED(dc->CreateGradientStopCollection(stops, 2, &sc)) && sc) {
        ID2D1LinearGradientBrush* gb = nullptr;
        if (SUCCEEDED(dc->CreateLinearGradientBrush(gradProps, sc, &gb)) && gb) {
            float rr_r = (radius - 2.0f) > 0.0f ? (radius - 2.0f) * m.s : m.s;
            auto rr = D2D1::RoundedRect(rect, rr_r, rr_r);
            dc->FillRoundedRectangle(rr, gb);
            gb->Release();
        }
        sc->Release();
    }
}

} // extern "C"
