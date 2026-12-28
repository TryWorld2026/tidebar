// PRD-ID: E-04
// Image drawing for the screenshot overlay: blits a top-down 32bpp BGRA capture buffer into
// the composition surface under a window-DIP destination rect, plus convenience entry points
// that draw the current desktop capture (win/screenshot.cpp) whole or as a source sub-rect
// (bright selection region, magnifier lens). One cached ID2D1Bitmap1 is reused across frames.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include "native.h"

#include <vector>

// Capture backend (dllexport'd from win/screenshot.cpp, same binary).
extern "C" {
int32_t tb_shot_width();
int32_t tb_shot_height();
int32_t tb_shot_origin_x();
int32_t tb_shot_origin_y();
int32_t tb_shot_copy_region(int32_t x, int32_t y, int32_t w, int32_t h, uint8_t* out, uint64_t cap);
}

namespace {

struct BitmapCache {
    const uint8_t* pixels = nullptr;
    int w = 0;
    int h = 0;
    ID2D1Bitmap1* bmp = nullptr;
    ID2D1Device* device = nullptr;
};

BitmapCache g_bmp;

// Full-capture staging buffer (top-down BGRA, stride = w * 4) for tb_shot_blit*.
struct CaptureCache {
    int w = 0;
    int h = 0;
    std::vector<uint8_t> data;
};

CaptureCache g_cap;

void release_bitmap() {
    if (g_bmp.bmp) {
        g_bmp.bmp->Release();
        g_bmp.bmp = nullptr;
    }
    if (g_bmp.device) {
        g_bmp.device->Release();
        g_bmp.device = nullptr;
    }
    g_bmp.pixels = nullptr;
    g_bmp.w = 0;
    g_bmp.h = 0;
}

void release_capture() {
    std::vector<uint8_t>().swap(g_cap.data);
    g_cap.w = 0;
    g_cap.h = 0;
}

// Returns a cached bitmap for (pixels, w, h) on the device backing dc; recreates on change.
ID2D1Bitmap1* bitmap_for(ID2D1DeviceContext* dc, const uint8_t* pixels, int w, int h) {
    if (!dc || !pixels || w <= 0 || h <= 0) return nullptr;
    ID2D1Device* dev = nullptr;
    dc->GetDevice(&dev);
    if (!dev) return nullptr;
    if (g_bmp.bmp && g_bmp.pixels == pixels && g_bmp.w == w && g_bmp.h == h && g_bmp.device == dev) {
        dev->Release();
        return g_bmp.bmp;
    }
    release_bitmap();
    D2D1_BITMAP_PROPERTIES1 props = D2D1::BitmapProperties1(
        D2D1_BITMAP_OPTIONS_NONE,
        D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_IGNORE));
    ID2D1Bitmap1* bmp = nullptr;
    HRESULT hr = dc->CreateBitmap(D2D1::SizeU(static_cast<UINT32>(w), static_cast<UINT32>(h)),
                                  pixels, static_cast<UINT32>(w) * 4u, &props, &bmp);
    if (FAILED(hr) || !bmp) {
        dev->Release();
        return nullptr;
    }
    g_bmp.pixels = pixels;
    g_bmp.w = w;
    g_bmp.h = h;
    g_bmp.bmp = bmp;
    g_bmp.device = dev; // own the addref from GetDevice
    return bmp;
}

// Draws the (sx,sy,sw,sh) pixel sub-rect of the pixels buffer into the window-DIP rect
// (dx,dy,dw,dh), on the surface containing the dest rect's centre.
int32_t draw_image_src(const uint8_t* pixels, int w, int h, int sx, int sy, int sw, int sh,
                       float dx, float dy, float dw, float dh) {
    if (!pixels || w <= 0 || h <= 0 || sw <= 0 || sh <= 0) return 0;
    if (sx < 0 || sy < 0 || sx + sw > w || sy + sh > h) return 0;
    if (dw <= 0.0f || dh <= 0.0f) return 0;
    const int surface = tbhost::surface_at(dx + dw * 0.5f, dy + dh * 0.5f);
    if (surface < 0) return 0;
    const TbSurfSpec* spec = tbhost::surface_spec(surface);
    if (!spec) return 0;
    ID2D1DeviceContext* dc = tbhost::draw_context_for(surface);
    if (!dc) return 0;
    float ox = 0.0f, oy = 0.0f;
    tbhost::draw_origin(surface, ox, oy);
    float s = tbhost::scale();
    if (s <= 0.0f) s = 1.0f;
    ID2D1Bitmap1* bmp = bitmap_for(dc, pixels, w, h);
    if (!bmp) return 0;

    D2D1_RECT_F dst = D2D1::RectF(ox + (dx - spec->x) * s, oy + (dy - spec->y) * s,
                                  ox + (dx + dw - spec->x) * s, oy + (dy + dh - spec->y) * s);
    if (sx == 0 && sy == 0 && sw == w && sh == h) {
        dc->DrawBitmap(bmp, dst, 1.0f, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, nullptr);
    } else {
        D2D1_RECT_F src = D2D1::RectF(static_cast<float>(sx), static_cast<float>(sy),
                                      static_cast<float>(sx + sw), static_cast<float>(sy + sh));
        dc->DrawBitmap(bmp, dst, 1.0f, D2D1_BITMAP_INTERPOLATION_MODE_LINEAR, &src);
    }
    return 1;
}

// Makes sure g_cap holds the current desktop capture; false when nothing was captured.
bool ensure_capture() {
    const int w = tb_shot_width();
    const int h = tb_shot_height();
    if (w <= 0 || h <= 0) {
        release_capture();
        return false;
    }
    const size_t need = static_cast<size_t>(w) * static_cast<size_t>(h) * 4u;
    if (g_cap.w == w && g_cap.h == h && g_cap.data.size() == need) return true;
    release_capture();
    g_cap.data.resize(need);
    const int32_t got = tb_shot_copy_region(tb_shot_origin_x(), tb_shot_origin_y(), w, h, g_cap.data.data(), need);
    if (got <= 0) {
        release_capture();
        return false;
    }
    g_cap.w = w;
    g_cap.h = h;
    return true;
}

} // namespace

extern "C" {

// Draws a top-down 32bpp BGRA image (pixels_addr = pointer) scaled into window DIPs
// (x, y, dw, dh) on the surface containing the dest rect centre. Returns 1 on success.
__declspec(dllexport) int32_t tb_draw_image_bgra(uint64_t pixels_addr, int32_t w, int32_t h,
                                                 float x, float y, float dw, float dh) {
    try {
        const uint8_t* px = reinterpret_cast<const uint8_t*>(static_cast<uintptr_t>(pixels_addr));
        return draw_image_src(px, static_cast<int>(w), static_cast<int>(h), 0, 0,
                              static_cast<int>(w), static_cast<int>(h), x, y, dw, dh);
    } catch (...) {
        return 0;
    }
}

// Releases the cached bitmap and the staged desktop capture. Call after tb_shot_grab() /
// tb_shot_free() so the next frame picks up the new capture.
__declspec(dllexport) void tb_draw_image_reset() {
    try {
        release_bitmap();
        release_capture();
    } catch (...) {
    }
}

// Draws the current desktop capture (tb_shot_grab) into window DIPs (x, y, dw, dh).
__declspec(dllexport) int32_t tb_shot_blit(float x, float y, float dw, float dh) {
    try {
        if (!ensure_capture()) return 0;
        return draw_image_src(g_cap.data.data(), g_cap.w, g_cap.h, 0, 0, g_cap.w, g_cap.h, x, y, dw, dh);
    } catch (...) {
        return 0;
    }
}

// Draws the capture-local physical pixel rect (sx, sy, sw, sh) into the window-DIP rect
// (dx, dy, dw, dh). Sources partially outside the capture are clipped and the destination
// shrinks proportionally so the visible part stays registered.
__declspec(dllexport) int32_t tb_shot_blit_region(int32_t sx, int32_t sy, int32_t sw, int32_t sh,
                                                  float dx, float dy, float dw, float dh) {
    try {
        if (sw <= 0 || sh <= 0 || dw <= 0.0f || dh <= 0.0f) return 0;
        if (!ensure_capture()) return 0;
        const int w = g_cap.w;
        const int h = g_cap.h;
        const long long x0 = sx, y0 = sy, x1 = static_cast<long long>(sx) + sw, y1 = static_cast<long long>(sy) + sh;
        const long long cx0 = x0 < 0 ? 0 : x0;
        const long long cy0 = y0 < 0 ? 0 : y0;
        const long long cx1 = x1 > w ? w : x1;
        const long long cy1 = y1 > h ? h : y1;
        if (cx1 <= cx0 || cy1 <= cy0) return 0;
        const double fx0 = static_cast<double>(cx0 - x0) / static_cast<double>(sw);
        const double fx1 = static_cast<double>(cx1 - x0) / static_cast<double>(sw);
        const double fy0 = static_cast<double>(cy0 - y0) / static_cast<double>(sh);
        const double fy1 = static_cast<double>(cy1 - y0) / static_cast<double>(sh);
        const float ndx = dx + dw * static_cast<float>(fx0);
        const float ndy = dy + dh * static_cast<float>(fy0);
        const float ndw = dw * static_cast<float>(fx1 - fx0);
        const float ndh = dh * static_cast<float>(fy1 - fy0);
        return draw_image_src(g_cap.data.data(), w, h, static_cast<int>(cx0), static_cast<int>(cy0),
                              static_cast<int>(cx1 - cx0), static_cast<int>(cy1 - cy0), ndx, ndy, ndw, ndh);
    } catch (...) {
        return 0;
    }
}

} // extern "C"
