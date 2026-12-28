// PRD-ID: E-04
// Screen capture backend for the screenshot overlay: grabs the whole virtual desktop
// (all monitors) into a top-down 32bpp BGRA DIB, serves region copies, crops + encodes
// PNG through WIC, and answers window hit-testing / bounds / title queries for the
// hover window highlight.
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include "native.h"

#include <dwmapi.h>
#include <objbase.h>
#include <wincodec.h>

#include <cstring>
#include <string>

namespace {

int g_w = 0;        // captured width in physical pixels
int g_h = 0;        // captured height in physical pixels
int g_ox = 0;       // virtual-screen origin x (may be negative)
int g_oy = 0;       // virtual-screen origin y (may be negative)
HBITMAP g_dib = nullptr;
uint8_t* g_px = nullptr; // points into g_dib's pixels (top-down BGRA, stride = g_w * 4)

void free_capture() {
    if (g_dib) {
        DeleteObject(g_dib);
        g_dib = nullptr;
    }
    g_px = nullptr;
    g_w = 0;
    g_h = 0;
    g_ox = 0;
    g_oy = 0;
}

// Intersects a region given in virtual-screen coordinates with the captured surface.
// Returns false when the result would be empty or nothing was captured.
bool clip_region(int x, int y, int w, int h, int& sx, int& sy, int& sw, int& sh) {
    if (!g_px || g_w <= 0 || g_h <= 0 || w <= 0 || h <= 0) return false;
    const long long x0 = x, y0 = y, x1 = static_cast<long long>(x) + w, y1 = static_cast<long long>(y) + h;
    long long cx0 = x0 < g_ox ? g_ox : x0;
    long long cy0 = y0 < g_oy ? g_oy : y0;
    long long cx1 = x1 > static_cast<long long>(g_ox) + g_w ? static_cast<long long>(g_ox) + g_w : x1;
    long long cy1 = y1 > static_cast<long long>(g_oy) + g_h ? static_cast<long long>(g_oy) + g_h : y1;
    if (cx1 <= cx0 || cy1 <= cy0) return false;
    sx = static_cast<int>(cx0);
    sy = static_cast<int>(cy0);
    sw = static_cast<int>(cx1 - cx0);
    sh = static_cast<int>(cy1 - cy0);
    return true;
}

template <class T>
struct Com {
    T* p = nullptr;
    ~Com() {
        if (p) p->Release();
    }
    T** put() { return &p; }
    T* get() const { return p; }
    T* operator->() const { return p; }
    explicit operator bool() const { return p != nullptr; }
};

bool utf8_to_wide(const uint8_t* data, size_t len, std::wstring& out) {
    if (!data || len == 0) return false;
    int n = MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), static_cast<int>(len), nullptr, 0);
    if (n <= 0) return false;
    out.assign(static_cast<size_t>(n), L'\0');
    return MultiByteToWideChar(CP_UTF8, 0, reinterpret_cast<const char*>(data), static_cast<int>(len), out.data(), n) == n;
}

int32_t encode_png(const uint8_t* src, int w, int h, const std::wstring& path) {
    const UINT stride = static_cast<UINT>(w) * 4;
    const UINT size = stride * static_cast<UINT>(h);
    HRESULT init = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE);
    const bool uninit = (init == S_OK || init == S_FALSE);
    int32_t ok = 0;
    {
        Com<IWICImagingFactory> fac;
        HRESULT hr = CoCreateInstance(CLSID_WICImagingFactory2, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(fac.put()));
        if (FAILED(hr)) hr = CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(fac.put()));
        if (SUCCEEDED(hr) && fac) {
            Com<IWICStream> stream;
            Com<IWICBitmapEncoder> enc;
            Com<IWICBitmapFrameEncode> frame;
            Com<IPropertyBag2> props;
            Com<IWICBitmap> bmp;
            hr = fac->CreateStream(stream.put());
            if (SUCCEEDED(hr)) hr = stream->InitializeFromFilename(path.c_str(), GENERIC_WRITE);
            if (SUCCEEDED(hr)) hr = fac->CreateEncoder(GUID_ContainerFormatPng, nullptr, enc.put());
            if (SUCCEEDED(hr)) hr = enc->Initialize(stream.get(), WICBitmapEncoderNoCache);
            if (SUCCEEDED(hr)) hr = enc->CreateNewFrame(frame.put(), props.put());
            if (SUCCEEDED(hr)) hr = frame->Initialize(props.get());
            if (SUCCEEDED(hr)) hr = frame->SetSize(static_cast<UINT>(w), static_cast<UINT>(h));
            WICPixelFormatGUID fmt = GUID_WICPixelFormat32bppBGRA;
            if (SUCCEEDED(hr)) hr = frame->SetPixelFormat(&fmt);
            if (SUCCEEDED(hr)) hr = fac->CreateBitmapFromMemory(static_cast<UINT>(w), static_cast<UINT>(h), GUID_WICPixelFormat32bppBGRA, stride, size, const_cast<BYTE*>(src), bmp.put());
            if (SUCCEEDED(hr)) hr = frame->WriteSource(bmp.get(), nullptr);
            if (SUCCEEDED(hr)) hr = frame->Commit();
            if (SUCCEEDED(hr)) hr = enc->Commit();
            if (SUCCEEDED(hr)) ok = 1;
        }
    }
    if (uninit) CoUninitialize();
    return ok;
}

} // namespace

extern "C" {

__declspec(dllexport) int32_t tb_shot_grab() {
    try {
        free_capture();
        const int ox = GetSystemMetrics(SM_XVIRTUALSCREEN);
        const int oy = GetSystemMetrics(SM_YVIRTUALSCREEN);
        const int w = GetSystemMetrics(SM_CXVIRTUALSCREEN);
        const int h = GetSystemMetrics(SM_CYVIRTUALSCREEN);
        if (w <= 0 || h <= 0) return 0;

        HDC screen = CreateDCW(L"DISPLAY", nullptr, nullptr, nullptr);
        if (!screen) return 0;

        BITMAPINFO bmi{};
        bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
        bmi.bmiHeader.biWidth = w;
        bmi.bmiHeader.biHeight = -h; // top-down
        bmi.bmiHeader.biPlanes = 1;
        bmi.bmiHeader.biBitCount = 32;
        bmi.bmiHeader.biCompression = BI_RGB;

        void* bits = nullptr;
        HBITMAP dib = CreateDIBSection(screen, &bmi, DIB_RGB_COLORS, &bits, nullptr, 0);
        if (!dib || !bits) {
            if (dib) DeleteObject(dib);
            DeleteDC(screen);
            return 0;
        }

        HDC mem = CreateCompatibleDC(screen);
        if (!mem) {
            DeleteObject(dib);
            DeleteDC(screen);
            return 0;
        }
        HGDIOBJ old = SelectObject(mem, dib);
        BOOL blt = BitBlt(mem, 0, 0, w, h, screen, ox, oy, SRCCOPY | CAPTUREBLT);
        SelectObject(mem, old);
        DeleteDC(mem);
        DeleteDC(screen);

        if (!blt) {
            DeleteObject(dib);
            return 0;
        }

        g_dib = dib;
        g_px = static_cast<uint8_t*>(bits);
        g_w = w;
        g_h = h;
        g_ox = ox;
        g_oy = oy;
        return 1;
    } catch (...) {
        free_capture();
        return 0;
    }
}

__declspec(dllexport) int32_t tb_shot_width() { return g_w; }
__declspec(dllexport) int32_t tb_shot_height() { return g_h; }
__declspec(dllexport) int32_t tb_shot_origin_x() { return g_ox; }
__declspec(dllexport) int32_t tb_shot_origin_y() { return g_oy; }

__declspec(dllexport) void tb_shot_free() { free_capture(); }

__declspec(dllexport) int32_t tb_shot_copy_region(int32_t x, int32_t y, int32_t w, int32_t h, uint8_t* out, uint64_t cap) {
    try {
        int sx = 0, sy = 0, sw = 0, sh = 0;
        if (!out || !clip_region(x, y, w, h, sx, sy, sw, sh)) return -1;
        const uint64_t need = static_cast<uint64_t>(sw) * static_cast<uint64_t>(sh) * 4ull;
        if (cap < need) return -1;
        const int src_y = sy - g_oy;
        const int src_x = sx - g_ox;
        const size_t row = static_cast<size_t>(sw) * 4u;
        for (int r = 0; r < sh; ++r) {
            const uint8_t* s = g_px + (static_cast<size_t>(src_y + r) * static_cast<size_t>(g_w) + static_cast<size_t>(src_x)) * 4u;
            std::memcpy(out + static_cast<size_t>(r) * row, s, row);
        }
        return static_cast<int32_t>(need);
    } catch (...) {
        return -1;
    }
}

// Crops the region (virtual-screen coords), then encodes it as PNG to the UTF-8 path.
// The caller is expected to have called tb_shot_grab() first.
__declspec(dllexport) int32_t tb_shot_save_png(int32_t x, int32_t y, int32_t w, int32_t h,
                                              const uint8_t* path, uint64_t path_len) {
    try {
        std::wstring wpath;
        if (!utf8_to_wide(path, static_cast<size_t>(path_len), wpath)) return 0;
        int sx = 0, sy = 0, sw = 0, sh = 0;
        if (!clip_region(x, y, w, h, sx, sy, sw, sh)) return 0;
        const size_t row = static_cast<size_t>(sw) * 4u;
        std::string crop(static_cast<size_t>(sw) * static_cast<size_t>(sh) * 4u, '\0');
        const int src_y = sy - g_oy;
        const int src_x = sx - g_ox;
        for (int r = 0; r < sh; ++r) {
            const uint8_t* s = g_px + (static_cast<size_t>(src_y + r) * static_cast<size_t>(g_w) + static_cast<size_t>(src_x)) * 4u;
            std::memcpy(crop.data() + static_cast<size_t>(r) * row, s, row);
        }
        return encode_png(reinterpret_cast<const uint8_t*>(crop.data()), sw, sh, wpath);
    } catch (...) {
        return 0;
    }
}

// Resolves the root window under a virtual-screen point, or 0 when empty or our own window.
__declspec(dllexport) int64_t tb_shot_window_at(int32_t x, int32_t y) {
    try {
        POINT pt{};
        pt.x = x;
        pt.y = y;
        HWND h = WindowFromPoint(pt);
        if (!h) return 0;
        HWND root = GetAncestor(h, GA_ROOT);
        if (root) h = root;
        DWORD pid = 0;
        GetWindowThreadProcessId(h, &pid);
        if (pid == GetCurrentProcessId()) return 0;
        return static_cast<int64_t>(reinterpret_cast<intptr_t>(h));
    } catch (...) {
        return 0;
    }
}

// Writes {x, y, w, h} in physical virtual-screen pixels to out4 (4 int32).
__declspec(dllexport) int32_t tb_shot_window_rect(int64_t hwnd, int32_t* out4, size_t cap) {
    try {
        if (!out4 || hwnd == 0 || cap < 16) return 0;
        HWND h = reinterpret_cast<HWND>(static_cast<intptr_t>(hwnd));
        if (!IsWindow(h)) return 0;
        RECT r{};
        HRESULT hr = DwmGetWindowAttribute(h, DWMWA_EXTENDED_FRAME_BOUNDS, &r, sizeof(r));
        if (FAILED(hr) || r.right <= r.left || r.bottom <= r.top) {
            if (!GetWindowRect(h, &r)) return 0;
        }
        out4[0] = static_cast<int32_t>(r.left);
        out4[1] = static_cast<int32_t>(r.top);
        out4[2] = static_cast<int32_t>(r.right - r.left);
        out4[3] = static_cast<int32_t>(r.bottom - r.top);
        return 1;
    } catch (...) {
        return 0;
    }
}

// UTF-8 window title into out (no NUL terminator). Returns bytes written; when out is
// null or cap is 0, returns the full byte length required.
__declspec(dllexport) int32_t tb_shot_window_title(int64_t hwnd, uint8_t* out, uint64_t cap) {
    try {
        if (hwnd == 0) return 0;
        HWND h = reinterpret_cast<HWND>(static_cast<intptr_t>(hwnd));
        if (!IsWindow(h)) return 0;
        int wlen = GetWindowTextLengthW(h);
        if (wlen <= 0) return 0;
        std::wstring title(static_cast<size_t>(wlen) + 1, L'\0');
        int got = GetWindowTextW(h, title.data(), wlen + 1);
        if (got <= 0) return 0;
        title.resize(static_cast<size_t>(got));
        int n = WideCharToMultiByte(CP_UTF8, 0, title.data(), got, nullptr, 0, nullptr, nullptr);
        if (n <= 0) return 0;
        if (!out || cap == 0) return n;
        std::string utf8(static_cast<size_t>(n), '\0');
        WideCharToMultiByte(CP_UTF8, 0, title.data(), got, utf8.data(), n, nullptr, nullptr);
        const uint64_t take = static_cast<uint64_t>(n) < cap ? static_cast<uint64_t>(n) : cap;
        std::memcpy(out, utf8.data(), static_cast<size_t>(take));
        return static_cast<int32_t>(take);
    } catch (...) {
        return 0;
    }
}

} // extern "C"
